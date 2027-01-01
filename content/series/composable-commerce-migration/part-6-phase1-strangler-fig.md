---
title: "Part 6: Phase 1 — Strangler Fig: Read-Only Migration"
date: 2026-05-12T10:00:00+07:00
lastmod: "2027-01-01T17:00:00+07:00"
author: "Lê Tuấn Anh"
description: "Magento migration Phase 1 (Strangler Fig): Go microservices in read-only mode, Debezium CDC syncing MySQL 8.4 without Kafka, Envoy canary routing, and automatic fallback."
categories: ["Series", "Software Engineering", "Architecture"]
tags: ["Strangler Fig", "Debezium", "CDC", "Redis", "Golang", "Microservices"]
series: ["composable-commerce-migration"]
weight: 7
slug: "part-6-phase1-strangler-fig"
canonicalURL: "https://tanhdev.com/series/composable-commerce-migration/part-6-phase1-strangler-fig/"
ShowToc: true
TocOpen: true
draft: false
cover:
  image: "/images/posts/default-post.png"
  alt: "Part 6: Phase 1 — Strangler Fig: Offloading the Product Catalog"
  relative: false
keywords: ["strangler fig pattern ecommerce", "debezium cdc mysql 8.4", "catalog offloading magento", "zero downtime migration"]
mermaid: true
---

[← Previous Chapter: Part 5: Migrating the Magento EAV Schema](/series/composable-commerce-migration/part-5-eav-schema-migration/) | [Series Table of Contents](/series/composable-commerce-migration/) | [Next Chapter: Part 7: Phase 2 — Dual-Write with Dapr PubSub →](/series/composable-commerce-migration/part-7-phase2-dual-write/)

---

> **Answer-first:** Phase 1 of the Strangler Fig migration isolates read-only catalog, customer, and search queries on Go microservices while Magento retains exclusive write ownership. Embedded Debezium CDC streams MySQL 8.4 row-level binlog changes through Dapr PubSub and Redis Streams, keeping replication lag under two seconds with feature-flag routing and automatic fallback after three consecutive failures.

> **Prerequisite:** Readers should understand Magento EAV flattening from [Part 5](/series/composable-commerce-migration/part-5-eav-schema-migration/), basic Go 1.25 service wiring with Dapr PubSub, MySQL 8.4 row-based binary logging, and Kubernetes ConfigMap rollouts.

---

Phase 1 is the lowest-risk stage of the migration by design. No write request touches the new Go services. Magento remains the sole source of truth for every `INSERT`, `UPDATE`, and `DELETE`, while the new microservices prove they can serve `GET` traffic faster, cheaper, and more reliably under live production load.

If a microservice stalls, throws 5xx responses, or lags behind Magento's writes, the API Gateway flips traffic back to Magento in seconds. You gain production latency and cache-hit benchmarks on real catalog traffic before risking a single customer order.

## 1. Phase 1 Read-Only Architecture

The core invariant is absolute: **zero write traffic enters the microservices during Phase 1**. Every `POST`, `PUT`, `PATCH`, and `DELETE` goes directly to Magento regardless of feature-flag state. Only idempotent read endpoints (`GET /products/*`, `GET /categories/*`, `GET /customers/me`, and read-only order history) are eligible for offloading.

```mermaid
flowchart LR
    Client["Client Apps (Web and Mobile)"] --> GW["API Gateway (:8000)"]
    GW -->|"POST, PUT, DELETE (100%)"| MagentoAPI["Magento API (Write Authority)"]
    GW -->|"GET when flag ON + healthy"| CatalogSvc["Catalog Service (:8005)"]
    GW -->|"GET fallback (flag OFF or 3 fails)"| MagentoAPI
    MagentoAPI --> MagentoDB[("Magento MySQL 8.4 (Binlog ROW)")]
    CatalogSvc --> ReadDB[("Catalog PostgreSQL (Read Model)")]
    MagentoDB -->|"Binlog Stream"| Debezium["Embedded Debezium + Go Sync"]
    Debezium -->|"Dapr PubSub (Redis Streams)"| CatalogSvc
```

Separating the read and write planes lets teams tune connection pools, Redis caching, and pod autoscaling on the read side independently. During seasonal spikes where catalog browsing outnumbers checkouts by 40:1, offloading `GET` traffic immediately trims PHP-FPM worker exhaustion on Magento before you even touch checkout.

For deeper context on how this fits into the full 21-service decomposition, see [Architecting a 21-Service E-Commerce Platform with Golang and DDD](/posts/architecting-21-service-ecommerce-golang-ddd/).

## 2. Why Not Poll the `updated_at` Column?

Every team's first instinct when syncing legacy MySQL data is a cron loop polling `updated_at`:

```sql
-- Anti-pattern: misses DELETEs, vulnerable to clock skew, hammers production indexes
SELECT entity_id
FROM catalog_product_entity
WHERE updated_at > :last_check_time
ORDER BY updated_at ASC
LIMIT 1000;
```

Timestamp polling fails in production for three concrete reasons:

1. **Deletes are invisible.** A hard-deleted product or disabled EAV row leaves no trace in `updated_at`. Your read model serves ghost SKUs until a full reconciliation job sweeps the table.
2. **Clock skew and duplicate timestamps.** MySQL `DATETIME` or `TIMESTAMP` values written within the same second collide across concurrent workers. Using `>` skips sibling rows committed inside the same second; using `>=` reprocesses them forever.
3. **Read contention under load.** Repeated range scans contend with Magento indexers and checkout writes, pushing buffer-pool churn onto the primary database during peak hours.

Log-based Change Data Capture (CDC) reads MySQL's binary log sequentially instead of querying live tables. Every committed row modification appears in exact commit order with both `before` and `after` images, including deletes.

## 3. Enabling MySQL 8.4 Binlog and Embedded Debezium CDC

### Step 1: Configure MySQL 8.4 Binary Logging

Add the following parameters in `/etc/mysql/conf.d/binlog.cnf` on the Magento primary (or dedicated CDC replica) and verify no `sql_log_bin=0` overrides exist in deployment scripts:

```ini
[mysqld]
log_bin                      = mysql-bin
binlog_format                = ROW
binlog_row_image             = FULL
binlog_expire_logs_seconds   = 604800
server_id                    = 1
gtid_mode                    = ON
enforce_gtid_consistency     = ON
```

Note the MySQL 8.4 change: `expire_logs_days` was deprecated and removed in favor of `binlog_expire_logs_seconds` (`604800` seconds equals 7 days). Enabling GTID (`gtid_mode = ON`) also lets Debezium resume cleanly after a primary failover without recalculating raw binlog file offsets.

Create a least-privilege replication account for Debezium:

```sql
CREATE USER 'debezium'@'10.0.%' IDENTIFIED BY '${DEBEZIUM_PASSWORD}';
GRANT SELECT, RELOAD, SHOW DATABASES, REPLICATION SLAVE, REPLICATION CLIENT
  ON *.* TO 'debezium'@'10.0.%';
FLUSH PRIVILEGES;

-- Verify live binlog configuration before starting the connector
SHOW VARIABLES WHERE Variable_name IN (
  'log_bin',
  'binlog_format',
  'binlog_row_image',
  'binlog_expire_logs_seconds',
  'gtid_mode'
);
```

### Step 2: Connector Configuration (Embedded Engine Mode)

Instead of operating a separate Kafka Connect cluster with JVM heap tuning and ZooKeeper/KRaft management, this platform runs Debezium in embedded engine mode alongside the sync consumer. When evaluating broker overhead at mid-market scale (under 50K events/sec), NATS JetStream or Redis Streams backed by Dapr keeps baseline cluster RAM under 200 MB rather than the 8–16 GB baseline typical of Kafka KRaft clusters.

```json
{
  "connector.class": "io.debezium.connector.mysql.MySqlConnector",
  "database.hostname": "${MAGENTO_DB_HOST}",
  "database.port": "3306",
  "database.user": "debezium",
  "database.password": "${DEBEZIUM_PASSWORD}",
  "database.server.id": "184054",
  "topic.prefix": "magento",
  "database.include.list": "${MAGENTO_DB_NAME}",
  "table.include.list": "${MAGENTO_DB_NAME}.customer_entity,${MAGENTO_DB_NAME}.customer_address_entity,${MAGENTO_DB_NAME}.catalog_product_entity,${MAGENTO_DB_NAME}.catalog_product_entity_varchar,${MAGENTO_DB_NAME}.catalog_product_entity_decimal,${MAGENTO_DB_NAME}.catalog_product_entity_int,${MAGENTO_DB_NAME}.sales_order,${MAGENTO_DB_NAME}.cataloginventory_stock_item",
  "snapshot.mode": "initial",
  "snapshot.locking.mode": "none",
  "max.batch.size": "2048",
  "include.schema.changes": "false",
  "offset.storage": "org.apache.kafka.connect.storage.FileOffsetBackingStore",
  "offset.storage.file.filename": "/var/debezium/offsets/offsets.dat",
  "offset.flush.interval.ms": "1000"
}
```

> **Operational note on `snapshot.mode: initial`:** On first boot, Debezium reads every row of the included tables inside a `REPEATABLE READ` consistent snapshot. On a Magento catalog with 2M+ EAV rows, this backfill takes 15–60 minutes and drives sustained sequential disk I/O. Run it against a read replica or during off-peak hours while throttling `max.batch.size`, and mount `/var/debezium/offsets` on a PersistentVolumeClaim (`ReadWriteOnce`) so pod restarts never re-trigger a full table snapshot.

## 4. The CDC-to-Dapr Pipeline and Production Go 1.25 Consumer

Every binlog event flows through one deterministic pipeline before touching any microservice database:

```mermaid
sequenceDiagram
    participant MySQL as Magento MySQL 8.4
    participant Deb as Debezium Embedded
    participant Sync as Go Sync Consumer
    participant Map as magento_id_map (PG)
    participant Dapr as Dapr PubSub (Redis Streams)
    participant Cat as Catalog Service

    MySQL->>Deb: Binlog ROW event (op: c/u/d)
    Deb->>Sync: ChangeEvent JSON (before/after)
    Sync->>Map: Lookup or create UUID for entity_id
    Map-->>Sync: Platform UUID
    alt op == "d" (Delete)
        Sync->>Dapr: Publish migration.product.deleted
    else op == "c" or "u"
        Sync->>MySQL: Pivot EAV rows (varchar/int/decimal)
        MySQL-->>Sync: Flattened Product DTO
        Sync->>Dapr: Publish migration.product.changed (source_ts, version)
    end
    Dapr->>Cat: At-least-once delivery
    Cat->>Cat: Idempotent upsert (ignore stale source_ts)
```

| Topic | Publisher | Consumer | Retention / DLQ |
| :--- | :--- | :--- | :--- |
| `migration.customer.changed` | Sync Service | Customer Service | 7d / `migration.dlq` |
| `migration.product.changed` | Sync Service | Catalog Service | 7d / `migration.dlq` |
| `migration.product.deleted` | Sync Service | Catalog Service | 7d / `migration.dlq` |
| `migration.order.changed` | Sync Service | Order Service | 14d / `migration.dlq` |
| `migration.stock.changed` | Sync Service | Warehouse Service | 7d / `migration.dlq` |
| `migration.dlq` | Dapr (auto) | Ops DLQ Handler | 30d + Slack alert |

Below is the hardened Go 1.25 consumer handler. Note explicit handling for deletes, safe type assertions, `json.Marshal` error checks, correlation metadata, and zero discarded errors:

```go
// sync-service/internal/consumer/product_consumer.go
package consumer

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"strconv"
	"time"

	dapr "github.com/dapr/go-sdk/client"
)

type ChangeEvent struct {
	Table       string         `json:"table"`
	Op          string         `json:"op"` // "c", "u", "d", "r"
	SourceTSMS  int64          `json:"ts_ms"`
	BinlogPos   string         `json:"binlog_pos"`
	Before      map[string]any `json:"before"`
	After       map[string]any `json:"after"`
}

type ProductConsumer struct {
	idMapper   IDMapper
	extractor  EAVExtractor
	daprClient dapr.Client
}

func (c *ProductConsumer) HandleChange(ctx context.Context, event ChangeEvent) error {
	if event.Table != "catalog_product_entity" {
		return nil
	}

	rawRow := event.After
	if event.Op == "d" {
		rawRow = event.Before
	}
	magentoID, err := extractInt64(rawRow, "entity_id")
	if err != nil {
		return fmt.Errorf("invalid entity_id in op=%s pos=%s: %w", event.Op, event.BinlogPos, err)
	}

	productUUID, err := c.idMapper.GetOrCreate(ctx, "product", magentoID)
	if err != nil {
		return fmt.Errorf("id mapping failed for product %d: %w", magentoID, err)
	}

	metadata := map[string]string{
		"correlationId": fmt.Sprintf("cdc-product-%d-%s", magentoID, event.BinlogPos),
		"sourceTsMs":    strconv.FormatInt(event.SourceTSMS, 10),
		"originSource":  "magento",
	}

	if event.Op == "d" {
		tombstone := map[string]any{
			"id":            productUUID,
			"magento_id":    magentoID,
			"deleted_at_ms": event.SourceTSMS,
		}
		payload, err := json.Marshal(tombstone)
		if err != nil {
			return fmt.Errorf("marshal delete tombstone for product %d: %w", magentoID, err)
		}
		if err := c.daprClient.PublishEvent(ctx, "pubsub", "migration.product.deleted", payload, dapr.PublishEventWithMetadata(metadata)); err != nil {
			return fmt.Errorf("publish delete event for product %d: %w", magentoID, err)
		}
		return nil
	}

	product, err := c.extractor.ExtractProduct(ctx, magentoID)
	if err != nil {
		return fmt.Errorf("EAV extraction failed for product %d: %w", magentoID, err)
	}
	product.ID = productUUID
	product.SourceTSMS = event.SourceTSMS
	product.SyncedAt = time.Now().UTC()

	payload, err := json.Marshal(product)
	if err != nil {
		return fmt.Errorf("marshal product %d: %w", magentoID, err)
	}
	if err := c.daprClient.PublishEvent(ctx, "pubsub", "migration.product.changed", payload, dapr.PublishEventWithMetadata(metadata)); err != nil {
		return fmt.Errorf("publish change event for product %d: %w", magentoID, err)
	}
	return nil
}

func extractInt64(row map[string]any, key string) (int64, error) {
	if row == nil {
		return 0, errors.New("row map is nil")
	}
	v, ok := row[key]
	if !ok {
		return 0, fmt.Errorf("missing key %q", key)
	}
	switch n := v.(type) {
	case int64:
		return n, nil
	case float64:
		return int64(n), nil
	case json.Number:
		return n.Int64()
	case string:
		return strconv.ParseInt(n, 10, 64)
	default:
		return 0, fmt.Errorf("unsupported type %T for key %q", v, key)
	}
}
```

Every downstream consumer enforces idempotency using `source_ts_ms`: if a replayed event carries an older timestamp than the row currently stored in PostgreSQL, the consumer discards it and acknowledges the message. This eliminates out-of-order overwrites caused by retries or snapshot overlap.

## 5. Edge and Gateway Routing with Envoy HTTPRoute and Feature Flags

At the ingress layer, Envoy Gateway (Gateway API) cleanly enforces the read-only boundary before traffic even enters the Go gateway pods:

```yaml
# k8s/envoy-phase1-catalog-route.yaml
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata:
  name: catalog-strangler-phase1
  namespace: production
spec:
  parentRefs:
    - name: edge-gateway
  hostnames:
    - "api.platform.com"
  rules:
    # Rule 1: ALL write verbs bypass microservices unconditionally
    - matches:
        - path:
            type: PathPrefix
            value: /api/v1/products
          method: POST
        - path:
            type: PathPrefix
            value: /api/v1/products
          method: PUT
        - path:
            type: PathPrefix
            value: /api/v1/products
          method: DELETE
      backendRefs:
        - name: magento-api-svc
          port: 80
    # Rule 2: Canary 10% of read GET traffic to Go Catalog Service
    - matches:
        - path:
            type: PathPrefix
            value: /api/v1/products
          method: GET
      backendRefs:
        - name: catalog-service
          port: 8005
          weight: 10
        - name: magento-api-svc
          port: 80
          weight: 90
```

Inside the Go gateway, per-domain feature flags add fine-grained control and automatic circuit-breaking fallback:

```go
// gateway-service/internal/health/monitor.go
package health

import (
	"context"
	"fmt"
	"log/slog"
	"sync"
	"sync/atomic"
)

type FlagStore interface {
	Disable(ctx context.Context, flagName string) error
}

type Alerter interface {
	Send(ctx context.Context, msg string) error
}

type HealthMonitor struct {
	failureCounts sync.Map // domain -> *atomic.Int64
	flagStore     FlagStore
	alerter       Alerter
	threshold     int64
}

func NewHealthMonitor(store FlagStore, alerter Alerter, threshold int64) *HealthMonitor {
	if threshold <= 0 {
		threshold = 3
	}
	return &HealthMonitor{
		flagStore: store,
		alerter:   alerter,
		threshold: threshold,
	}
}

func (m *HealthMonitor) RecordFailure(ctx context.Context, domain string) error {
	val, loaded := m.failureCounts.Load(domain)
	if !loaded {
		counter := &atomic.Int64{}
		val, _ = m.failureCounts.LoadOrStore(domain, counter)
	}
	newCount := val.(*atomic.Int64).Add(1)
	if newCount < m.threshold {
		return nil
	}

	flagName := fmt.Sprintf("%s_read", domain)
	if err := m.flagStore.Disable(ctx, flagName); err != nil {
		return fmt.Errorf("disable flag %s after %d failures: %w", flagName, newCount, err)
	}
	slog.Warn("auto-disabled read flag", "flag", flagName, "consecutive_failures", newCount)
	if err := m.alerter.Send(ctx, fmt.Sprintf("ALERT: %s auto-disabled after %d consecutive failures", flagName, newCount)); err != nil {
		return fmt.Errorf("send alert for %s: %w", flagName, err)
	}
	return nil
}

func (m *HealthMonitor) RecordSuccess(domain string) {
	if val, ok := m.failureCounts.Load(domain); ok {
		val.(*atomic.Int64).Store(0)
	}
}
```

Crucial design choice: **auto-disabled flags never auto-re-enable**. An on-call engineer must inspect pod logs, confirm healthy metrics, and manually flip the ConfigMap back to `"true"`. That prevents a flapping downstream pod from repeatedly dragging live shoppers through error spikes.

```yaml
# configmap/feature-flags.yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: feature-flags
  namespace: production
data:
  catalog_read: "true"
  customer_read: "false"
  order_read: "false"
```

## 6. Operational Failure Modes and Rollback Runbook

Real-world CDC pipelines break in predictable ways. Keep these failure modes and mitigations rehearsed before enabling traffic:

| Failure Mode | Symptom | Root Cause | Mitigation / Recovery |
| :--- | :--- | :--- | :--- |
| **Binlog purged before resume** | Connector fails with `Could not find first log file` | Sync consumer down longer than 7 days (`binlog_expire_logs_seconds`) | Stop consumer, delete corrupt offset file, re-run snapshot against replica |
| **Corrupted offset file** | Duplicate replay or stuck offset at boot | Unclean pod eviction during flush without fsync | Keep `/var/debezium/offsets` on persistent storage; rely on `source_ts_ms` idempotency |
| **EAV attribute drift** | Missing or null fields on flattened product | New attribute added in Magento Admin after extraction map loaded | Cache attribute map with 5-minute TTL reload; alert on unknown `attribute_id` |
| **Redis Streams memory spike** | Dapr `PublishEvent` latency jumps > 500ms | Slow consumer builds backlog inside stream | Configure `maxLenApprox` plus consumer group lag alert; scale consumer replicas |
| **Stale read after write** | Shopper edits profile and sees old value on refresh | Async CDC lag (1–2s) exceeds UX expectation | Set short cookie `x-read-primary=1` (TTL 5s) on mutating responses to pin reads to Magento |

**Sub-10-Second Rollback Procedure (Read Path):**

1. Flip the domain flag to `"false"` via GitOps commit or emergency ConfigMap patch: `kubectl patch configmap feature-flags -n production --patch '{"data": {"catalog_read": "false"}}'`.
2. If Envoy HTTPRoute canary weights are active, restore `catalog-service` weight to `0` and `magento-api-svc` weight to `100`.
3. Confirm Magento PHP-FPM queue depth and DB CPU stay under 70% while investigating the Go service logs and Jaeger traces.
4. Keep Debezium running even while reads fall back to Magento so the PostgreSQL read model stays warm for retry without another initial snapshot.

## 7. Phase 1 Acceptance Criteria and Verification Queries

Check replication lag and row parity continuously before advancing to Phase 2:

```sql
-- Run on Magento MySQL 8.4 to verify active binlog dump threads and GTID progression
SHOW BINARY LOG STATUS;
SHOW PROCESSLIST;
-- Confirm the 'debezium' user is in state 'Source has sent all binlog to replica'

-- Sample recent updates in the last 10 minutes for parity comparison
SELECT entity_id, sku, updated_at, UNIX_TIMESTAMP(updated_at) AS updated_epoch
FROM catalog_product_entity
WHERE updated_at >= NOW() - INTERVAL 10 MINUTE
ORDER BY updated_at DESC
LIMIT 100;
```

| Metric | Target SLA | Verification Method |
| :--- | :--- | :--- |
| End-to-end CDC sync lag | `< 2s` p99 | Compare `source_ts_ms` vs PostgreSQL `synced_at` in Prometheus |
| Read fallback activation | `< 5s` | Chaos drill: delete Catalog pod during synthetic load |
| Read endpoint p99 latency | `< 200ms` | Prometheus `http_request_duration_seconds_bucket` |
| Read availability | `> 99.9%` | Gateway error budget across 7-day soak |
| Write errors routed to Go | `0` | Assert zero `POST/PUT/DELETE` hits reach Go pods |
| Random sample parity | `1,000 / 1,000` match | Hourly consistency script comparing hashes across MySQL and PG |

## Next Steps

Once all domains run cleanly for 7 consecutive days with zero automatic flag trips and `< 2s` CDC lag, you are ready to flip write authority. Continue to [Part 7: Phase 2 — Dual-Write with Dapr PubSub](/series/composable-commerce-migration/part-7-phase2-dual-write/), where microservices start accepting writes while reverse-syncing changes back to Magento through a Transactional Outbox and conflict resolver.

## Frequently Asked Questions

{{< faq question="How does embedded Debezium differ from a standalone Kafka Connect cluster?" >}}
Debezium is the CDC connector library that reads MySQL binary logs and emits row-level change events. Kafka Connect is a separate distributed runtime used to host connectors at massive scale. Running Debezium in embedded engine mode eliminates JVM Connect cluster operations and reduces RAM footprint dramatically, trading away multi-worker active-active failover. Because our sync consumer runs idempotent upserts keyed by source_ts_ms with persistent offsets, a single-pod restart resumes cleanly without corrupting catalog data.
{{< /faq >}}

{{< faq question="How do you prevent read-after-write anomalies when CDC lag is 1 to 2 seconds?" >}}
During Phase 1, mutations go to Magento while reads may hit the Go microservice read model. If a user updates an address or admin edits a product price and immediately reloads the page, a 1.5-second CDC delay can show stale data. The pragmatic fix is a session cookie or short-lived header such as x-read-primary set for 5 seconds after any write response. The API Gateway routes requests carrying that marker straight to Magento, preserving strong user-perceived consistency without slowing down anonymous catalog traffic.
{{< /faq >}}

{{< faq question="Does Debezium initial snapshot lock production Magento MySQL tables?" >}}
No, when snapshot.mode is initial and snapshot.locking.mode is set to none on MySQL 8.4 InnoDB tables (or with a read-only replica), Debezium uses a consistent REPEATABLE READ transaction without holding long-lived write locks. However, reading millions of EAV rows sequentially consumes substantial disk I/O and buffer pool memory. Always throttle max.batch.size, run the first backfill off-peak or against a replica, and alert if MySQL read latency spikes past your storefront SLA.
{{< /faq >}}

{{< faq question="When should you roll back Phase 1 instead of patching forward?" >}}
Roll back immediately if CDC replication lag climbs past 30 seconds for more than 5 minutes, if read-model parity checks detect missing deletes or silent price mismatches, or if automatic flag disabling trips twice within 24 hours. Switching the ConfigMap flag back to false takes under 30 seconds and restores 100% Magento read routing with zero downtime. Fix the root cause offline while Debezium keeps the replica warm, then re-enter canary at 10% traffic.
{{< /faq >}}

---

*This article is part of the [Composable Commerce Migration Series](/series/composable-commerce-migration/). See the full table of contents or explore the [Architecture Reading Map](/reading-map/).*

*Planning a live monolith migration and want an independent risk review? [Book a 1:1 Architecture Consultation](/hire/).*
