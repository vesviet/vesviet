---
title: "Part 8: Phase 3 — Full Cutover and Zero-Downtime Migration"
date: 2026-05-28T10:00:00+07:00
lastmod: "2027-01-01T17:00:00+07:00"
author: "Lê Tuấn Anh"
description: "Shift 25% to 100% of order traffic to Go microservices, keep Magento on a 30-day read-only hot standby, reconcile MySQL 8.4 ledgers, and automate deployments with ArgoCD GitOps."
categories: ["Series", "Software Engineering", "DevOps"]
tags: ["DevOps", "Microservices", "ArgoCD", "GitOps", "Kubernetes", "Zero Downtime"]
series: ["composable-commerce-migration"]
weight: 9
slug: "part-8-phase3-full-cutover"
canonicalURL: "https://tanhdev.com/series/composable-commerce-migration/part-8-phase3-full-cutover/"
ShowToc: true
TocOpen: true
draft: false
cover:
  image: "/images/posts/default-post.png"
  alt: "Part 8: Phase 3 — Full Cutover & Decommissioning the Monolith"
  relative: false
keywords: ["monolith decommissioning", "cutover runbook ecommerce", "zero downtime cutover", "argocd gitops kustomize"]
mermaid: true
---

[← Previous Chapter: Part 7: Phase 2 — Dual-Write Dapr PubSub](/series/composable-commerce-migration/part-7-phase2-dual-write/) | [Series Hub](/series/composable-commerce-migration/) | [Next Chapter: Part 9: Transactional Outbox & Saga Pattern →](/series/composable-commerce-migration/part-9-outbox-saga/)

---

> **Answer-first:** Phase 3 completes the Magento exit by moving Customer and Catalog directly to microservices, ramping Order traffic from 25% to 100% via deterministic customer-ID hashing over ten days, and retiring PHP from critical paths. Magento stays on a 30-day read-only hot standby fed hourly while ArgoCD, Kustomize overlays, and Sync Waves enforce reproducible GitOps deployments.

> **Prerequisite:** Finish [Part 7: Phase 2 Dual-Write](/series/composable-commerce-migration/part-7-phase2-dual-write/) with zero unresolved `migration.dlq` messages, verified financial reconciliation, and working ArgoCD access on Kubernetes (see [AWS EKS vs ECS Fargate](/posts/aws-eks-vs-ecs-comparison/) if evaluating container orchestration).

---

Phase 3 turns the new Go platform into the sole system of record. Reverse sync stops, Magento drops to a passive read-only archive, and deployments move fully into GitOps with ArgoCD and Kustomize. Every critical request path runs PHP-free, removing legacy license renewals and eliminating manual SSH or ad-hoc `kubectl apply` changes.

## 1. The 6-Week Cutover Calendar

Avoid big-bang cutover weekends. Stagger domains so each completed cutover gives your on-call team clean observability signals before raising the stakes:

```mermaid
flowchart LR
    W1["Weeks 1-2: Customer 100%"] --> W3["Weeks 3-4: Catalog 100%"]
    W3 --> R25["Day 1: Order 25%"]
    R25 --> R50["Day 4: Order 50%"]
    R50 --> R75["Day 7: Order 75%"]
    R75 --> R100["Day 10: Order 100%"]
    R100 --> SB["Days 11-40: 30-Day Hot Standby"]
    SB --> DC["Day 40+: Magento Decommission"]
```

By Week 5, Customer and Catalog have already logged three or more weeks of authoritative production traffic. Debezium connectors for those domains are shut off. Only Order Service uses a graduated canary ramp because payment capture and order state carry direct financial and regulatory liability.

## 2. Customer and Catalog: Full Cutover and Hourly Archival

Once Customer and Catalog pass Phase 2 acceptance criteria, switch off reverse sync and promote the Go databases to sole authority:

```bash
#!/bin/bash
# scripts/week-1-customer-cutover.sh
set -euo pipefail

echo "Week 1: Full cutover for Customer Service"

# Disable bidirectional sync from microservice back to Magento
kubectl patch configmap feature-flags -n production \
  --patch '{"data": {"customer_magento_sync": "false"}}'

# Promote Go Customer Service to 100% authoritative read/write
kubectl patch configmap feature-flags -n production \
  --patch '{"data": {"customer_write": "true", "customer_read": "true", "customer_cutover": "true"}}'

# Enable one-way hourly archive writer for 30-day standby compliance
curl -sf -X POST "http://archive-service.production.svc.cluster.local:8080/api/v1/start-archive" \
  -H "Content-Type: application/json" \
  -d '{"domain": "customer", "interval_seconds": 3600}'

./scripts/monitor-cutover.sh --service=customer --duration=604800
```

`archive-service` performs a **one-way, read-only archival copy** from PostgreSQL to Magento every hour, compressing historical JSON snapshots with gzip for audit retention. Magento admin users have write privileges revoked on migrated entities so nobody can accidentally mutate stale legacy tables.

## 3. Order Service: Deterministic Canary Ramp (25% to 100%)

Do not use random coin flips when splitting order traffic. If a shopper hits the Go checkout for one order and Magento for the next, order history, cancellation flows, and loyalty point calculations fragment across two databases. Use deterministic hashing over `customer_id` (`fnv.New32a`) so every buyer remains pinned to one system throughout the ramp.

```go
// gateway-service/internal/router/order_router.go
package router

import (
	"fmt"
	"hash/fnv"
	"net/http"

	"github.com/gin-gonic/gin"
)

type CutoverFlag struct {
	Enabled    bool
	Percentage uint32
}

func RouteOrderRequest(c *gin.Context, clients *ServiceClients, flags FlagStore) error {
	flag, err := flags.GetCutover(c.Request.Context(), "order_cutover")
	if err != nil {
		// Fail closed to Phase 2 dual-write mode rather than dropping an order
		return handleOrderViaMicroservice(c, clients.Order, true)
	}
	if !flag.Enabled || flag.Percentage == 0 {
		return handleOrderViaMicroservice(c, clients.Order, true)
	}

	customerID := c.GetHeader("X-Customer-ID")
	if customerID == "" {
		return handleOrderViaMicroservice(c, clients.Order, true)
	}

	hasher := fnv.New32a()
	if _, err := hasher.Write([]byte(customerID)); err != nil {
		return fmt.Errorf("hash customer id for cutover routing: %w", err)
	}
	bucket := hasher.Sum32() % 100

	if bucket < flag.Percentage {
		// Cutover cohort: Go Order Service owns this customer without reverse sync
		return handleOrderViaMicroservice(c, clients.Order, false)
	}

	// Remaining cohort stays on Magento path until next ramp step
	if err := proxyToMagento(c); err != nil {
		c.AbortWithStatusJSON(http.StatusBadGateway, gin.H{"error": "legacy checkout unavailable"})
		return fmt.Errorf("proxy order to magento: %w", err)
	}
	return nil
}
```

At the infrastructure edge, you can also mirror canary percentages with Envoy Gateway `HTTPRoute` weights for canary deploys after cutover:

```yaml
# k8s/order-service-canary-route.yaml
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata:
  name: order-service-canary
  namespace: production
spec:
  parentRefs:
    - name: edge-gateway
  hostnames:
    - "api.platform.com"
  rules:
    - matches:
        - path:
            type: PathPrefix
            value: /api/v1/orders
          headers:
            - name: X-Cutover-Cohort
              value: "go-primary"
      backendRefs:
        - name: order-service
          port: 8001
          weight: 100
    - matches:
        - path:
            type: PathPrefix
            value: /api/v1/orders
      backendRefs:
        - name: order-service
          port: 8001
          weight: 75
        - name: magento-api-svc
          port: 80
          weight: 25
```

| Ramp Day | Cutover % | Mandatory Gate Before Increasing |
| :--- | :--- | :--- |
| Day 1 (Monday) | 25% | Pre-warm pods 5 min prior; verify connection pool saturation < 60% |
| Day 4 (Thursday) | 50% | `DLQ = 0`, write p99 `< 200ms`, zero rounding drift in settlement |
| Day 7 (Sunday) | 75% | Full payment-gateway reconciliation + zero support escalations |
| Day 10 (Wednesday) | 100% | Final audit sign-off; remove Magento route from active ingress |

## 4. Cutover Financial Reconciliation SQL

Before promoting each ramp cohort from 25% to 50%, 75%, and 100%, run paired MySQL 8.4 and PostgreSQL checks. Revenue, tax, discount, and orphan-payment totals must match to the cent:

```sql
-- Magento MySQL 8.4: check non-cutover order ledger and detect unexpected writes
SELECT
  DATE(created_at) AS order_date,
  COUNT(*) AS magento_orders,
  ROUND(SUM(grand_total), 2) AS gross_total,
  ROUND(SUM(tax_amount), 2) AS tax_total,
  ROUND(SUM(discount_amount), 2) AS discount_total
FROM sales_order
WHERE created_at >= NOW() - INTERVAL 72 HOUR
GROUP BY order_date
ORDER BY order_date DESC;

-- Detect any rogue Magento admin updates on migrated read-only products after Catalog cutover
SELECT entity_id, sku, updated_at
FROM catalog_product_entity
WHERE updated_at > '2026-06-01 00:00:00'
LIMIT 20;
```

On the Go Order Service PostgreSQL database, cross-check for missing payment references or stuck `PENDING` orders older than 15 minutes:

```sql
-- PostgreSQL: find stuck checkout sagas or orphan orders exceeding SLA
SELECT id, customer_id, status, grand_total, created_at
FROM orders
WHERE status = 'PENDING_PAYMENT'
  AND created_at < NOW() - INTERVAL '15 minutes'
ORDER BY created_at ASC
LIMIT 50;
```

## 5. ArgoCD GitOps, Kustomize Overlays, and Sync Waves

After Magento leaves the request path, every cluster change is traced to a Git commit. Manual `kubectl edit` hotfixes get overwritten automatically by ArgoCD's reconciliation loop (every 3 minutes), closing configuration drift across all 21 Go services.

```mermaid
sequenceDiagram
    participant Dev as Developer
    participant CI as GitLab CI
    participant Git as GitOps Repo (Kustomize)
    participant Argo as ArgoCD Controller
    participant K8s as Production EKS Cluster

    Dev->>CI: Merge PR to main
    CI->>CI: Test + build order-service:v1.2.3
    CI->>Git: Commit newTag v1.2.3 in production overlay
    Argo->>Git: Poll / webhook detects commit
    Argo->>K8s: Apply Wave 0 (PostgreSQL)
    Argo->>K8s: Apply Wave 1 (Dapr components)
    Argo->>K8s: Apply Wave 2 (Go microservices)
    Argo->>K8s: Apply Wave 3 (API Gateway / HTTPRoute)
    alt Health check fails
        Dev->>Git: git revert HEAD
        Argo->>K8s: Auto-restore previous ReplicaSet
    end
```

```yaml
# gitops/apps/order-service/overlays/production/kustomization.yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
  - ../../base
patches:
  - path: patch-replicas.yaml
images:
  - name: registry.internal/order-service
    newTag: v1.2.3
```

```yaml
# gitops/apps/order-service/base/deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: order-service
  annotations:
    argocd.argoproj.io/sync-wave: "2"
spec:
  template:
    spec:
      containers:
        - name: order-service
          image: registry.internal/order-service
          ports:
            - containerPort: 8001
            - containerPort: 9001
          livenessProbe:
            grpc:
              port: 9001
            initialDelaySeconds: 10
            periodSeconds: 30
          readinessProbe:
            httpGet:
              path: /health
              port: 8001
            initialDelaySeconds: 5
            periodSeconds: 10
          resources:
            requests:
              memory: "128Mi"
              cpu: "100m"
            limits:
              memory: "512Mi"
              cpu: "500m"
```

Sync Wave ordering guarantees dependency readiness during disaster recovery rebuilds: `Databases (0) -> Dapr components (1) -> Services (2) -> Gateway (3)`. Combined with [Go Microservices Production Patterns](/posts/go-microservices/), every release stays reproducible across dev, staging, and production.

## 6. Archive Service, 10x Load Testing, and Hot-Standby Failure Modes

### Prometheus Alerting Rules During Cutover

Wire automated alerts before raising Order cutover beyond 25%. Humans watching Grafana dashboards miss brief 5xx bursts or lagging archive crons during peak shopping hours:

```yaml
# gitops/infrastructure/monitoring/cutover-alerts.yaml
apiVersion: monitoring.coreos.com/v1
kind: PrometheusRule
metadata:
  name: composable-cutover-alerts
  namespace: monitoring
spec:
  groups:
    - name: cutover.guardrails
      rules:
        - alert: CutoverOrderLatencyHigh
          expr: histogram_quantile(0.99, sum(rate(http_request_duration_seconds_bucket{service="order-service",route="/api/v1/orders"}[5m])) by (le)) > 0.2
          for: 3m
          labels:
            severity: critical
          annotations:
            summary: "Order Service p99 latency breached 200ms SLA during cutover"
        - alert: CutoverOrderErrorRateHigh
          expr: sum(rate(http_requests_total{service="order-service",status=~"5.."}[5m])) / sum(rate(http_requests_total{service="order-service"}[5m])) > 0.001
          for: 2m
          labels:
            severity: critical
          annotations:
            summary: "Order Service 5xx error ratio exceeded 0.1% threshold"
        - alert: CutoverDLQNonEmpty
          expr: dapr_pubsub_dlq_messages{topic="migration.dlq"} > 0
          for: 1m
          labels:
            severity: warning
          annotations:
            summary: "Unresolved events detected in migration.dlq"
        - alert: ArchiveSyncStale
          expr: (time() - archive_last_success_timestamp_seconds) > 7200
          for: 5m
          labels:
            severity: warning
          annotations:
            summary: "Hourly Magento standby archive has not succeeded in 2 hours"
```

### Multi-Service Cutover Readiness Matrix

| Domain | Reverse Sync Disabled | Active Archive | Primary Verification Metric | Legacy Exit Gate |
| :--- | :--- | :--- | :--- | :--- |
| **Customer** | Week 1 Day 1 | Hourly gzip to MySQL | Profile edit round-trip + login JWT rate | 14 days zero rollbacks |
| **Catalog** | Week 3 Day 1 | Hourly gzip to MySQL | Search index lag `< 5s` + PDP p99 `< 120ms` | 14 days zero missing SKUs |
| **Order** | Progressive (25%→100%) | Hourly ledger copy | Settlement parity to `$0.01` + `DLQ = 0` | 10 days at 100% + k6 10x |
| **Inventory** | Week 5 Day 10 | Hourly stock snapshot | Zero oversells during flash load | Warehouse match `100%` |

### Hidden Decommission Gotchas Beyond the Main App

Teams frequently shut down Magento pods only to discover overlooked external dependencies hours later. Audit these four areas before running `kubectl delete namespace magento`:

1. **Payment gateway IPN/webhook URLs:** Old pending bank transfers or delayed chargeback notices can still target legacy Magento webhook paths for up to 90 days. Keep a lightweight redirect/shim handler mapping legacy order references into the Go Payment Service.
2. **ERP and accounting exports:** Scheduled SFTP CSV pulls or nightly billing queries may still authenticate against the Magento read replica. Migrate downstream finance jobs onto PostgreSQL reporting views during Week 4.
3. **Email deep links and order-tracking URLs:** Transactional emails sent prior to cutover contain links pointing to legacy Magento routes. Preserve ingress rewrite rules forwarding `/sales/order/view/order_id/*` to the new storefront resolver using `magento_id_map`.
4. **DNS TTL reduction:** Lower API and storefront DNS TTLs from `3600s` to `60s` at least 48 hours before cutover so edge routing adjustments converge globally within minutes rather than hours.

```yaml
# k8s/archive-service.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: archive-service
  namespace: production
spec:
  replicas: 2
  template:
    spec:
      containers:
        - name: archive-service
          image: registry.internal/archive-service:v1.0.0
          args: ["--final-sync", "--compress"]
          env:
            - name: MICRO_DB_HOST
              value: "platform-db.production.svc.cluster.local"
            - name: MAGENTO_DB_HOST
              value: "magento-db.production.svc.cluster.local"
            - name: ARCHIVE_INTERVAL
              value: "3600"
            - name: ARCHIVE_DOMAINS
              value: "customer,catalog,order,inventory"
```

Before signing off Phase 3, execute a 10x peak load test with k6 targeting checkout and order creation during an off-peak maintenance window:

```javascript
// tests/load/phase3-validation.js
import http from 'k6/http';
import { check } from 'k6';

export const options = {
  stages: [
    { duration: '5m', target: 100 },
    { duration: '10m', target: 1000 },
    { duration: '5m', target: 0 },
  ],
  thresholds: {
    http_req_duration: ['p99<200'],
    http_req_failed: ['rate<0.001'],
  },
};

export default function () {
  const res = http.post(
    'https://api.platform.com/api/v1/orders',
    JSON.stringify({
      customer_id: randomCustomerID(),
      items: [{ product_id: randomProductID(), quantity: 1 }],
      shipping_address: testAddress(),
      request_id: crypto.randomUUID(),
    }),
    { headers: { 'Content-Type': 'application/json' } }
  );

  check(res, { 'order created': (r) => r.status === 201 });
}
```

### Hot-Standby Failure Modes and Emergency Rollback Runbook (RTO < 5 min)

| Risk | Operational Symptom | Preventive Control |
| :--- | :--- | :--- |
| **Warm-up latency spike** | p99 jumps 15–20% right after raising canary % | Pre-warm pods and HTTP/DB pools 5 min before shift |
| **Accidental Magento Admin edit** | Ghost row appears inside legacy MySQL | Revoke `INSERT/UPDATE/DELETE` grants on Magento DB user for web tier |
| **Stale archive job** | `archive_last_success_ts` > 2 hours old | Alert on missed hourly cron; retain gzip backups in S3 Object Lock |
| **Split order history** | Buyer sees partial history across systems | Enforce deterministic `fnv.New32a(customerID)` bucketing |

**Day-0 Rollback Runbook (if critical checkout regression hits at 25–75%):**
1. Set `order_cutover.percentage` to `0` and re-enable `order_magento_sync="true"` (restores Phase 2 dual-write mode inside 30 seconds).
2. If an entire Go release regresses, execute `git revert HEAD` on the GitOps repo and trigger an immediate ArgoCD sync.
3. Run the pending-order SQL check above to confirm zero orders remain stranded in `PENDING_PAYMENT`.
4. Hold traffic on Magento/dual-write until the post-incident fix passes the k6 threshold gate (`p99 < 200ms`, errors `< 0.1%`).

## 7. Day-30 Magento Decommission

After 30 clean hot-standby days without invoking rollback:

```bash
#!/bin/bash
# scripts/day-30-decommission.sh
set -euo pipefail

TIMESTAMP=$(date -u +%Y%m%dT%H%M%SZ)
BACKUP_FILE="/backup/magento-final-${TIMESTAMP}.sql.gz"

echo "Day 30: Decommissioning Magento hot standby"

kubectl delete deployment archive-service -n production
kubectl delete deployment sync-service -n migration --ignore-not-found

mysqldump --single-transaction --routines --triggers --all-databases | gzip > "${BACKUP_FILE}"
sha256sum "${BACKUP_FILE}" > "${BACKUP_FILE}.sha256"

# Retain encrypted cold archive for 90+ days before permanent deletion
aws s3 cp "${BACKUP_FILE}" "s3://platform-compliance-archive/magento/${TIMESTAMP}/" --sse aws:kms
aws s3 cp "${BACKUP_FILE}.sha256" "s3://platform-compliance-archive/magento/${TIMESTAMP}/" --sse aws:kms

kubectl delete namespace magento
kubectl patch configmap feature-flags -n production --type=json \
  -p='[{"op":"remove","path":"/data/catalog_read"},{"op":"remove","path":"/data/customer_read"},{"op":"remove","path":"/data/order_read"}]'

echo "Magento decommission complete. Final checksum archived."
```

## Phase 3 Completion Checklist

- [ ] Customer, Catalog, and Order running at 100% for 10+ consecutive days with zero rollbacks
- [ ] Payment reconciliation matches ledger totals across PostgreSQL and legacy archives to `$0.01`
- [ ] `migration.dlq` stayed at `0` messages throughout the cutover ramp
- [ ] 10x k6 load test passed (`p99 < 200ms`, error rate `< 0.1%`)
- [ ] Encrypted final MySQL 8.4 dump and SHA-256 checksum stored in cold storage (90-day retention)
- [ ] Legacy Magento license auto-renewal cancelled

## Next Steps

Every phase of the migration relies on rock-solid asynchronous message delivery. Continue to [Part 9: Transactional Outbox and Sagas for Event Delivery](/series/composable-commerce-migration/part-9-outbox-saga/) to examine how PostgreSQL `FOR UPDATE SKIP LOCKED`, idempotency keys, and compensating refunds keep checkout consistent under partial failures.

## Frequently Asked Questions

{{< faq question="Why use ArgoCD GitOps with Kustomize instead of Helm or manual kubectl?" >}}
Manual kubectl commands bypass peer review and cause silent cluster drift between environments. Helm excels at templating third-party charts, yet nested Go templates turn simple replica or env patches into hard-to-debug debt across 21 services. ArgoCD continuously reconciles Git desired state against cluster actual state every 3 minutes and auto-reverts unapproved hotfixes, while Kustomize overlays keep every manifest readable pure YAML.
{{< /faq >}}

{{< faq question="What does zero-downtime cutover actually guarantee and what can still fluctuate?" >}}
Zero-downtime means zero HTTP 5xx errors during traffic shifts, zero dropped checkout requests, and no maintenance page. It does not guarantee flat latency during the exact minute of cutover: freshly scaled pods experience a 10 to 20 percent p99 latency bump while warming Go runtime memory and database connection pools. Pre-warming pods five minutes ahead of each ramp increment flattens that spike.
{{< /faq >}}

{{< faq question="Why hash customer_id instead of using random percentage routing during the Order ramp?" >}}
Random sampling can place a single shopper's checkout on Go and their order-cancellation or reorder request minutes later on Magento, fragmenting state across systems. Deterministic FNV-32a hashing of customer_id modulo 100 pins every shopper inside one cohort for the entire 10-day ramp, keeping customer support debugging and ledger reconciliation straightforward.
{{< /faq >}}

{{< faq question="How long should Magento remain on hot standby before permanent deletion?" >}}
Keep Magento running in read-only archival standby for at least 30 days after reaching 100% Order cutover. That covers one full monthly billing cycle, chargeback and support disputes referencing legacy order IDs, and rare edge-case audits. Once Day 30 passes cleanly, shut down the application tier and retain an encrypted mysqldump archive with SHA-256 verification in cold object storage for at least 90 additional days.
{{< /faq >}}

---

*This article is part of the [Composable Commerce Migration Series](/series/composable-commerce-migration/). Explore related deep dives in the [Architecture Reading Map](/reading-map/).*

*Preparing a production cutover runbook? [Book a 1:1 Architecture Consultation](/hire/).*
