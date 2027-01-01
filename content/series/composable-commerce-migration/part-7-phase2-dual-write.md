---
title: "Part 7: Phase 2 — Dual-Write with Dapr PubSub"
date: 2026-05-20T10:00:00+07:00
lastmod: "2027-01-01T17:00:00+07:00"
author: "Lê Tuấn Anh"
description: "Enable write APIs on Go microservices while Magento runs live: event-driven dual-write via Dapr PubSub, Transactional Outbox, echo-loop fencing, and conflict resolution."
categories: ["Series", "Software Engineering", "Data Architecture"]
tags: ["Debezium", "CDC", "Dapr", "MySQL", "PostgreSQL", "Transactional Outbox"]
series: ["composable-commerce-migration"]
weight: 8
slug: "part-7-phase2-dual-write"
canonicalURL: "https://tanhdev.com/series/composable-commerce-migration/part-7-phase2-dual-write/"
ShowToc: true
TocOpen: true
draft: false
cover:
  image: "/images/posts/default-post.png"
  alt: "Part 7: Phase 2 — Dual-Write: CDC & Event Synchronization"
  relative: false
keywords: ["event driven dual write", "dapr pubsub migration", "data reconciliation microservices", "echo loop prevention cdc"]
mermaid: true
---

[← Previous Chapter: Part 6: Phase 1 — Strangler Fig Read-Only](/series/composable-commerce-migration/part-6-phase1-strangler-fig/) | [Series Table of Contents](/series/composable-commerce-migration/) | [Next Chapter: Part 8: Phase 3 — Full Cutover Zero Downtime →](/series/composable-commerce-migration/part-8-phase3-full-cutover/)

---

> **Answer-first:** Phase 2 activates microservice write APIs beside a live Magento monolith using event-driven dual-write backed by a PostgreSQL transactional outbox rather than synchronous dual database calls. A dedicated reverse-sync adapter replays domain events to Magento through Dapr PubSub with echo-loop fencing, a five-rule conflict resolution matrix, zero-tolerance DLQ monitoring, and staggered risk-ordered service rollouts.

> **Prerequisite:** Complete [Part 6: Phase 1 Strangler Fig](/series/composable-commerce-migration/part-6-phase1-strangler-fig/) with stable Debezium CDC lag under two seconds, and review PostgreSQL transaction isolation, Dapr PubSub subscriptions, and idempotent consumer design.

---

In Phase 1, both stacks ran side by side while only Magento accepted writes. In Phase 2, both systems mutate data concurrently. This is the hardest stage of a live monolith migration because bidirectional sync introduces partial failures, silent divergence, and infinite echo loops if you lack strict ownership rules and fencing.

Treat Phase 2 as a controlled authority handoff, not a shortcut. Each service graduates to write authority one domain at a time — starting with Customer (lowest financial blast radius), moving to Catalog, and ending with Order (highest risk, requiring backup verification and tighter fallback intervals).

## 1. Why Raw Dual-Write Breaks in Production

Synchronous dual-write calls both databases directly inside a single HTTP handler:

```go
// Anti-pattern: raw dual-write creates unrecoverable silent drift
func (h *CustomerHandler) CreateCustomer(ctx context.Context, req *Request) (*Response, error) {
	customer, err := h.customerRepo.Create(ctx, req)
	if err != nil {
		return nil, err
	}
	// If Magento stalls for 200ms or returns 502, PostgreSQL already committed
	if _, err := h.magentoClient.CreateCustomer(ctx, customer); err != nil {
		return nil, err
	}
	return customer, nil
}
```

No single atomic transaction spans PostgreSQL and Magento's REST API. Whenever Magento times out, restarts a PHP-FPM worker, or drops a packet after the PostgreSQL `COMMIT`, the two systems diverge silently. Worse, a reverse failure (writing to Magento first, then losing PostgreSQL) creates phantom accounts inside Magento that microservice checkout calls cannot resolve.

Instead, every service must commit business state and an outbox record inside one local ACID transaction, then propagate changes asynchronously. For the full outbox relay design, see [Part 9: Transactional Outbox and Sagas](/series/composable-commerce-migration/part-9-outbox-saga/) and the [21-Service Golang DDD Architecture Blueprint](/posts/architecting-21-service-ecommerce-golang-ddd/).

## 2. Event-Driven Dual-Write and Echo-Loop Prevention

When two sync pipelines run simultaneously — Debezium pulling from Magento into microservices, and `magento-sync-adapter` pushing from microservices back to Magento — you immediately risk an **infinite echo loop**:

1. Microservice updates Customer X and emits `customer.updated` (`origin=microservices`).
2. `magento-sync-adapter` writes Customer X into Magento MySQL.
3. Debezium captures that row change in Magento's binlog and emits `migration.customer.changed`.
4. Customer Service applies the event and emits `customer.updated` again — looping forever and melting both databases.

Prevent echo loops with **explicit origin tagging plus a Redis fence key** (or dedicated `sync_origin` shadow column in MySQL/PostgreSQL). Every write executed by `magento-sync-adapter` stamps a short-lived marker before calling Magento, and Debezium's sync consumer checks the marker (or skips rows whose `updated_by_sync` column matches `microservice-sync`).

```mermaid
sequenceDiagram
    participant Client as Client App
    participant CS as Customer Service (Go)
    participant PG as Customer PostgreSQL
    participant Dapr as Dapr PubSub
    participant Adapter as magento-sync-adapter
    participant Redis as Redis Echo Fence
    participant Mag as Magento MySQL 8.4
    participant CDC as Debezium CDC

    Client->>CS: PUT /api/v1/customers/{id}
    CS->>PG: BEGIN: UPDATE customer + INSERT outbox_events
    PG-->>CS: COMMIT
    CS-->>Client: 200 OK
    PG->>Dapr: OutboxProcessor publishes customer.updated (origin=microservices)
    Dapr->>Adapter: Deliver event
    Adapter->>Redis: SETEX echo:customer:{id}:{ver} 120 "ms"
    Adapter->>Mag: REST PUT /V1/customers/{id} (version header)
    alt Magento returns 2xx
        Mag->>CDC: Binlog ROW change
        CDC->>Redis: Check echo:customer:{id}:{ver}
        Redis-->>CDC: HIT -> drop echo event!
    else Magento returns 5xx / timeout
        Adapter-->>Dapr: Retry with exponential backoff
        Dapr->>Dapr: Exhausted -> route to migration.dlq
    end
```

### Transactional Write Inside the Go Microservice

```go
// customer-service/internal/biz/customer_usecase.go
package biz

import (
	"context"
	"database/sql"
	"encoding/json"
	"fmt"
	"time"
)

func (uc *CustomerUseCase) UpdateCustomer(ctx context.Context, c *Customer) (*Customer, error) {
	var updated *Customer
	err := uc.tx.Execute(ctx, func(tx *sql.Tx) error {
		var txErr error
		c.Version++
		c.UpdatedAt = time.Now().UTC()
		c.OriginSource = "microservices"

		updated, txErr = uc.repo.UpdateWithTx(ctx, tx, c)
		if txErr != nil {
			return fmt.Errorf("update customer %s: %w", c.ID, txErr)
		}

		payload, txErr := json.Marshal(updated)
		if txErr != nil {
			return fmt.Errorf("marshal customer %s: %w", c.ID, txErr)
		}

		return uc.outbox.InsertWithTx(ctx, tx, OutboxEvent{
			Topic:         "customer.updated",
			CorrelationID: updated.RequestID,
			Payload:       payload,
			OriginSource:  "microservices",
			Version:       updated.Version,
		})
	})
	if err != nil {
		return nil, err
	}
	return updated, nil
}
```

## 3. Deploying `magento-sync-adapter` with Dapr Subscriptions

`magento-sync-adapter` isolates all legacy REST API quirks, rate limits, and token refresh logic in one replaceable deployment. When Magento is decommissioned in Phase 3, you delete one Kubernetes deployment instead of ripping legacy client code out of 21 services.

```yaml
# k8s/magento-sync-adapter.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: magento-sync-adapter
  namespace: migration
spec:
  replicas: 2
  template:
    metadata:
      annotations:
        dapr.io/enabled: "true"
        dapr.io/app-id: "magento-sync-adapter"
        dapr.io/app-port: "8080"
    spec:
      containers:
        - name: magento-sync-adapter
          image: registry.internal/magento-sync-adapter:v1.2.0
          env:
            - name: MAGENTO_BASE_URL
              value: "https://magento.internal"
            - name: MAGENTO_TOKEN
              valueFrom:
                secretKeyRef:
                  name: magento-api-creds
                  key: token
            - name: REDIS_ADDR
              value: "redis-master.platform.svc.cluster.local:6379"
            - name: MAGENTO_RATE_LIMIT_RPS
              value: "40"
          resources:
            requests:
              cpu: "100m"
              memory: "128Mi"
            limits:
              cpu: "500m"
              memory: "256Mi"
```

```yaml
# k8s/dapr-subscriptions.yaml
apiVersion: dapr.io/v2alpha1
kind: Subscription
metadata:
  name: reverse-sync-customer
  namespace: migration
spec:
  pubsubname: pubsub
  topic: customer.updated
  routes:
    default: /reverse-sync/customer
  deadLetterTopic: migration.dlq
  scopes:
    - magento-sync-adapter
---
apiVersion: dapr.io/v2alpha1
kind: Subscription
metadata:
  name: reverse-sync-order
  namespace: migration
spec:
  pubsubname: pubsub
  topic: order.placed
  routes:
    default: /reverse-sync/order
  deadLetterTopic: migration.dlq
  scopes:
    - magento-sync-adapter
```

Set `MAGENTO_RATE_LIMIT_RPS` deliberately below Magento's PHP-FPM ceiling. During bulk promotion updates, an unthrottled adapter replay can saturate legacy web workers and cause storefront timeouts.

## 4. The Five-Rule Conflict Resolution Matrix

When both systems legitimately accept edits during Phase 2, ambiguous overwrite rules destroy trust in the data. Enforce one explicit resolution policy per entity:

| Entity | Conflict Policy | Authoritative Writer | Operational Trade-off |
| :--- | :--- | :--- | :--- |
| **Customer profile** (name, email, phone) | Last-write-wins (UTC timestamp + tie-break version) | Both (flagged domains) | Rare same-millisecond overwrites on non-financial fields |
| **Order status** | Microservices win unconditionally | Order Service | Legacy admin edits must route through Go API |
| **Stock quantity** | Microservices win unconditionally | Warehouse Service | Zero overselling; Magento reads pre-synced count |
| **Product price** | Pricing Service wins (single writer) | Pricing Service | Disables direct Magento price edits during window |
| **Coupon usage count** | Monotonic `MAX` / sum-and-reconcile | Both + nightly audit | Prevents double-redemption; slight conservative overcount possible |

```mermaid
flowchart TD
    Evt["Incoming Sync Event"] --> CheckOrigin{"Echo Fence Hit?"}
    CheckOrigin -->|"Yes"| Drop["Drop Event (Prevent Loop)"]
    CheckOrigin -->|"No"| Entity{"Entity Type?"}
    Entity -->|"Customer Profile"| LWW["Compare UTC updated_at + version"]
    LWW -->|"Magento Newer"| WritePG["Upsert Microservice PG"]
    LWW -->|"Microservice Newer"| WriteMag["Push to Magento REST API"]
    LWW -->|"Equal"| Noop["No-Op (Idempotent)"]
    Entity -->|"Order / Stock"| MSWin["Microservice Wins Always"]
    MSWin --> WriteMag
    Entity -->|"Coupon Usage"| MaxCount["Take max(magento, microservice) + Audit"]
    MaxCount --> Both["Sync Both Stores"]
```

### Hardened Go 1.25 Conflict Resolver with Echo Fencing

```go
// magento-sync-adapter/internal/resolver/customer_resolver.go
package resolver

import (
	"context"
	"errors"
	"fmt"
	"time"
)

var ErrNotFound = errors.New("record not found")

type EchoFence interface {
	MarkMicroserviceWrite(ctx context.Context, entity, id string, version int64, ttl time.Duration) error
	IsEcho(ctx context.Context, entity, id string, version int64) (bool, error)
}

func (r *ConflictResolver) ResolveCustomerChange(ctx context.Context, event MigrationEvent) error {
	if event.OriginSource == "magento" {
		isEcho, err := r.fence.IsEcho(ctx, "customer", event.EntityID, event.Version)
		if err != nil {
			return fmt.Errorf("check echo fence for customer %s: %w", event.EntityID, err)
		}
		if isEcho {
			return nil
		}
	}

	current, err := r.customerRepo.FindByMagentoID(ctx, event.MagentoID)
	if err != nil && !errors.Is(err, ErrNotFound) {
		return fmt.Errorf("fetch current customer %d: %w", event.MagentoID, err)
	}

	if current == nil {
		return r.customerRepo.UpsertFromEvent(ctx, event)
	}

	magTS := event.UpdatedAt.UTC()
	msTS := current.UpdatedAt.UTC()

	switch {
	case magTS.After(msTS):
		return r.customerRepo.UpsertFromEvent(ctx, event)
	case msTS.After(magTS), msTS.Equal(magTS) && current.Version > event.Version:
		if err := r.fence.MarkMicroserviceWrite(ctx, "customer", current.ID, current.Version, 2*time.Minute); err != nil {
			return fmt.Errorf("set echo fence for customer %s: %w", current.ID, err)
		}
		return r.magentoAdapter.UpdateCustomer(ctx, current)
	default:
		return nil
	}
}
```

### Safe Coupon Usage Reconciliation

Avoid blind type assertions (`event.Data["times_used"].(int64)`) in Go workers; JSON decoding yields `float64` or `json.Number`, which panics under load. Parse defensively and clamp with `max`:

```go
// magento-sync-adapter/internal/resolver/coupon_resolver.go
func (r *ConflictResolver) ResolveCouponUsage(ctx context.Context, event MigrationEvent) error {
	magentoCount, err := parseNonNegativeInt64(event.Data, "times_used")
	if err != nil {
		return fmt.Errorf("invalid times_used for coupon %s: %w", event.CouponCode, err)
	}

	microCount, err := r.promotionRepo.GetUsageCount(ctx, event.CouponCode)
	if err != nil {
		return fmt.Errorf("fetch microservice coupon count %s: %w", event.CouponCode, err)
	}

	reconciled := max(magentoCount, microCount)
	if err := r.promotionRepo.SetUsageCount(ctx, event.CouponCode, reconciled); err != nil {
		return fmt.Errorf("update microservice coupon %s: %w", event.CouponCode, err)
	}
	if err := r.magentoAdapter.UpdateCouponUsage(ctx, event.CouponCode, reconciled); err != nil {
		return fmt.Errorf("update magento coupon %s: %w", event.CouponCode, err)
	}
	return nil
}
```

### Redis Echo-Fence Implementation and Shadow Column Option

Use a minimal Redis-backed fence with bounded TTL so crashed writes never suppress legitimate future Magento admin edits:

```go
// magento-sync-adapter/internal/fence/redis_fence.go
package fence

import (
	"context"
	"fmt"
	"time"

	"github.com/redis/go-redis/v9"
)

type RedisEchoFence struct {
	client *redis.Client
}

func NewRedisEchoFence(client *redis.Client) *RedisEchoFence {
	return &RedisEchoFence{client: client}
}

func fenceKey(entity, id string, version int64) string {
	return fmt.Sprintf("echo:%s:%s:%d", entity, id, version)
}

func (f *RedisEchoFence) MarkMicroserviceWrite(ctx context.Context, entity, id string, version int64, ttl time.Duration) error {
	if ttl <= 0 {
		ttl = 2 * time.Minute
	}
	if err := f.client.Set(ctx, fenceKey(entity, id, version), "ms", ttl).Err(); err != nil {
		return fmt.Errorf("set echo fence %s/%s: %w", entity, id, err)
	}
	return nil
}

func (f *RedisEchoFence) IsEcho(ctx context.Context, entity, id string, version int64) (bool, error) {
	exists, err := f.client.Exists(ctx, fenceKey(entity, id, version)).Result()
	if err != nil {
		return false, fmt.Errorf("check echo fence %s/%s: %w", entity, id, err)
	}
	return exists > 0, nil
}
```

When Redis eviction risk cannot be ruled out or legacy Magento plugins update rows without incrementing a version number, add a nullable `sync_origin VARCHAR(32)` column on Magento staging tables so Debezium filters `after.sync_origin == "microservices"` deterministically directly from the binlog payload. Remember to configure the echo Redis instance with `maxmemory-policy noeviction` and alert at 75% memory consumption; losing active fence keys during a bulk catalog sync triggers a temporary echo storm.

## 5. Risk-Ordered Service Rollout and Guardrails

Never flip every write flag on the same afternoon. Sequence domains by financial blast radius with mandatory soak intervals:

1. **Customer Service (Week 1 — Low Risk):** Profile updates are recoverable and easy to verify. Enable `customer_write=true`, watch write p99 `< 500ms`, sync lag `< 5s`, and DLQ `= 0`. Hold for 72 hours before moving on.
2. **Catalog Service (Week 2 — Medium Risk):** Product descriptions and attributes have low direct financial exposure once Pricing stays single-writer. Lock down direct Magento admin price edits before enabling `catalog_write=true`.
3. **Order Service (Weeks 3–4 — Highest Risk):** Require a fresh verified database backup within 30 minutes, CTO/Tech Lead sign-off, and shorten health-check intervals from 30s to 10s so fallback trips quickly.

```bash
#!/bin/bash
# scripts/enable-order-dual-write.sh
set -euo pipefail

read -r -p "Verified Magento DB backup taken within 30 minutes? [yes/no]: " CONFIRM
if [[ "$CONFIRM" != "yes" ]]; then
  echo "Aborting: complete backup verification before enabling order_write."
  exit 1
fi

DLQ_COUNT=$(curl -sf "http://dlq-monitor.migration.svc.cluster.local:8080/stats/count")
if [[ "$DLQ_COUNT" -ne 0 ]]; then
  echo "Aborting: migration.dlq contains ${DLQ_COUNT} unresolved messages."
  exit 1
fi

kubectl patch configmap feature-flags -n production \
  --patch '{"data": {"order_write": "true", "order_health_check_interval": "10", "order_strict_validation": "true"}}'

./scripts/monitor-dual-write.sh --service=order --duration=3600
./scripts/validate-dual-write.sh --service=order --sample=1000
```

## 6. Reconciliation SQL and Zero-Tolerance DLQ Runbook

Run parity checks on Magento MySQL 8.4 every 15 minutes during Phase 2. Any discrepancy in row counts or checksums blocks advancing to the next domain:

```sql
-- MySQL 8.4 reconciliation query: verify recent order count and revenue match PostgreSQL export
SELECT
  DATE_FORMAT(created_at, '%Y-%m-%d %H:00:00') AS hour_bucket,
  COUNT(*) AS order_count,
  ROUND(SUM(grand_total), 2) AS gross_revenue,
  SUM(CASE WHEN status IN ('canceled', 'closed') THEN 1 ELSE 0 END) AS cancelled_count
FROM sales_order
WHERE created_at >= NOW() - INTERVAL 24 HOUR
GROUP BY hour_bucket
ORDER BY hour_bucket DESC;
```

Treat `migration.dlq` as a **zero-tolerance zone**. Every message stuck in the DLQ represents an active divergence between PostgreSQL and Magento:

| DLQ Failure Pattern | Likely Cause | Action / Replay Runbook |
| :--- | :--- | :--- |
| HTTP `429` or `503` from Magento | Reverse-sync burst exhausted PHP-FPM | Lower `MAGENTO_RATE_LIMIT_RPS`, wait for queue drain, replay batch with 200ms pacing |
| HTTP `400` validation error | Field length/enum mismatch (e.g., UTF-8mb4 emoji in address) | Patch transformer validation, re-run single message ID from DLQ archive |
| Timeout > 10s on order write | Magento indexer lock on `sales_order_grid` | Pause non-critical Magento cron indexers, verify lock release, replay idempotently |
| Duplicate key / stale version | Out-of-order retry raced newer update | Inspect target row `updated_at`; if target is newer, safely archive DLQ entry as superseded |

**Phase 2 Rollback Runbook:**
1. Patch the affected domain flag back to `"false"` (for example `order_write="false"`) so new writes route solely to Magento.
2. Keep `magento-sync-adapter` running until in-flight outbox rows drain completely (`SELECT COUNT(*) FROM outbox_events WHERE status = 'PENDING'` returns `0`).
3. Reconcile any records modified during the active window using the hourly MySQL/PostgreSQL bucket diff query above before declaring the rollback closed.

## 7. Phase 2 Acceptance Criteria

| Metric | Target | Verification Window |
| :--- | :--- | :--- |
| Microservice write latency | `< 500ms` p99 | Continuous Prometheus scrape |
| Reverse-sync lag | `< 5s` for orders, `< 15s` for catalog | 15-minute reconciliation job |
| Unresolved `migration.dlq` messages | `0` | Checked before every shift and rollout step |
| Automatic fallback latency | `< 10s` | Pre-cutover chaos rehearsal |
| Echo-loop detections per hour | `0` re-emitted loops | Counter `cdc_echo_dropped_total` plateaus with writes |
| Financial bucket parity | Exact match down to `$0.01` | Hourly revenue diff across 10 consecutive days |

## Next Steps

Once all write paths run through Go microservices with clean DLQ metrics and verified financial parity, Magento is effectively a passive replica. Continue to [Part 8: Phase 3 — Full Cutover and Zero-Downtime Migration](/series/composable-commerce-migration/part-8-phase3-full-cutover/) to disable reverse sync, ramp Order traffic to 100%, hold Magento on a 30-day hot standby, and manage deployments through ArgoCD GitOps.

## Frequently Asked Questions

{{< faq question="What is the biggest technical risk in dual-write and how does the outbox prevent it?" >}}
The biggest risk is partial failure: one datastore commits while the second write drops due to a timeout or crash, leaving silent data drift. The Transactional Outbox removes that gap by storing the domain event in the same PostgreSQL ACID transaction as the business entity. Either both commit or both roll back. A background worker relays committed events asynchronously with retries and routes stubborn failures to migration.dlq so nothing disappears silently.
{{< /faq >}}

{{< faq question="How do you stop Debezium and magento-sync-adapter from creating an infinite echo loop?" >}}
Stamp every reverse-sync write with a short-lived Redis echo fence key containing entity type, ID, and version before calling Magento, or write a dedicated origin marker column in MySQL. When Debezium reads that resulting binlog event seconds later, the sync consumer checks the fence key, recognizes its own write, and drops it instead of re-emitting it to the microservice. Without echo fencing, bidirectional sync amplifies writes until broker queues saturate.
{{< /faq >}}

{{< faq question="Why does Order status use microservices-win while Customer profiles use last-write-wins?" >}}
Shoppers legitimately update profile fields such as phone numbers or shipping addresses from legacy storefront pages while mobile APIs hit the Go Customer Service, so timestamp-based last-write-wins with version tie-breaking resolves edits gracefully. Orders carry strict state-machine and financial invariants. Once Order Service owns an order, allowing Magento to overwrite status risks regressing paid or shipped orders back to pending, so microservices win unconditionally.
{{< /faq >}}

{{< faq question="How much calendar time should you budget for Phase 2 before starting Phase 3?" >}}
Budget at least three to four weeks in production: one week for Customer Service, one week for Catalog Service, and ten to fourteen days for Order Service. Compressing Phase 2 into a single weekend hides rare concurrency bugs such as coupon over-redemption, UTF-8 truncation in legacy MySQL columns, and cron indexer locks. The soak window lets real traffic expose edge cases while rollback remains a single flag flip.
{{< /faq >}}

---

*This article is part of the [Composable Commerce Migration Series](/series/composable-commerce-migration/). Review the complete roadmap in the [Architecture Reading Map](/reading-map/).*

*Need a second pair of eyes on your dual-write conflict matrix before flipping write flags? [Book a 1:1 Architecture Consultation](/hire/).*
