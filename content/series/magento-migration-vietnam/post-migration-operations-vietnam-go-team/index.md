---
title: "Post-Migration Operations: Managing Vietnam Go Team (2027 Day-2 SRE Playbook)"
slug: "post-migration-operations-vietnam-go-team"
author: "Lê Tuấn Anh"
date: "2026-07-11T08:00:00+07:00"
lastmod: "2027-01-01T17:00:00+07:00"
draft: false
weight: 15
series: ["magento-migration-vietnam"]
tags: ["Magento", "Golang", "SRE", "Operations", "Kubernetes", "Observability", "FinOps"]
categories: ["Engineering Management", "Operations"]
description: "Production Day-2 engineering playbook: SLO hierarchy, OpenTelemetry observability, automated on-call runbooks, Go readiness probes, and Graviton FinOps with a Vietnam Go SRE squad."
ShowToc: true
TocOpen: true
cover:
  image: "/images/posts/post-migration-operations-vietnam-cover.jpg"
  alt: "Day-2 production operations with a dedicated Vietnam Go SRE team"
mermaid: true
canonicalURL: "https://tanhdev.com/series/magento-migration-vietnam/post-migration-operations-vietnam-go-team/"
---

> **Prerequisite:** Read [Part 13 — Magento Migration Cost Model](/series/magento-migration-vietnam/magento-migration-cost-vietnam-vs-us-eu/), [Part 14 — Managing Vietnam Engineers](/series/magento-migration-vietnam/remote-team-vietnam-magento-migration/), and our [AWS EKS vs ECS Comparison](/posts/aws-eks-vs-ecs-comparison/) before setting up Day-2 on-call governance.

> **Answer-first:** Operating Go microservices after decommissioning Magento 2 shifts engineering effort from PHP memory leaks and EAV locks to Kubernetes capacity, Kafka lag, and distributed tracing. Turn your Vietnam migration squad into an autonomous Day-2 SRE unit governed by explicit SLO error budgets, OpenTelemetry pipelines, deterministic runbooks, continuous profiling, and monthly Graviton FinOps audits.

---

Shutting down the legacy Adobe Commerce / Magento 2 cluster feels like crossing the finish line, yet production risk changes shape rather than disappearing. PHP-FPM memory leaks, `setup:di:compile` bottlenecks, and 30-table EAV deadlocks fade away, replaced by distributed failure modes: transient DNS stalls inside CoreDNS, noisy-neighbor pod evictions during flash sales, PgBouncer pool exhaustion, and silent Apache Kafka consumer lag that skews warehouse inventory counts for twenty minutes before customer support notices.

Teams that dissolve their Vietnam migration squad right after cutover usually rediscover those failures the hard way. The strongest operating model converts the engineers who extracted the services into a permanent Day-2 Site Reliability Engineering (SRE) and platform unit. They already understand the edge cases hidden in the legacy MySQL 8.4 reconciliation scripts and the exact failure thresholds of every Go 1.25 service.

---

## 1. Day-2 Kubernetes Observability & Telemetry Architecture

Post-migration reliability starts with a single telemetry ingestion contract across all extracted services. Every Go service emits OTLP traces, Prometheus-compatible RED metrics (Rate, Errors, Duration), and structured JSON logs carrying `trace_id`, `order_id`, and `tenant_id` fields without leaking customer PII.

```mermaid
flowchart TD
    subgraph K8s_Cluster ["Production Kubernetes Cluster (EKS Graviton)"]
        Ingress["Envoy Gateway Ingress Controller"] --> Services["Go 1.25 Microservices (Cart, Catalog, Checkout, Order)"]
        Services --> DB_Pool["PgBouncer Transaction Pooler"]
        DB_Pool --> Aurora["PostgreSQL Aurora Primary & Readers"]
        Services --> Kafka_Cluster["Apache Kafka Cluster (Orders & Stock Topics)"]
        Services --> Redis_Cluster["Redis 7.4 / Valkey Cluster (Reservations)"]
    end

    subgraph Telemetry_Stack ["OpenTelemetry Pipeline & Storage"]
        Services -. "OTLP gRPC / Metrics" .-> OTel["OpenTelemetry Collector DaemonSet"]
        OTel --> Mimir["Grafana Mimir / Prometheus (Metrics)"]
        OTel --> Tempo["Grafana Tempo (Tail-Sampled Traces)"]
        OTel --> Loki["Grafana Loki (Structured JSON Logs)"]
        Mimir --> Alertmanager["Alertmanager & PagerDuty Routing"]
    end

    Alertmanager --> SRE_VN["Vietnam SRE On-Call Squad (Follow-The-Sun)"]
```

### Cardinality Controls & Retention Economics

Uncontrolled Prometheus labels routinely inflate observability bills higher than the compute running checkout. Enforce strict label allowlists directly inside the OpenTelemetry Collector processor pipeline so pods never publish raw `user_id`, `sku`, or `cart_id` as metric labels:

| Signal Type | Storage Backend | Sampling / Retention Policy | Cardinality Guardrail | Monthly Budget Target |
| :--- | :--- | :--- | :--- | :--- |
| **Metrics (RED + Runtime)** | Grafana Mimir | 15s scrape, 13 months downsampled | Max 120 active series per service route | < 6% of total cloud bill |
| **Distributed Traces** | Grafana Tempo | 100% errors & >150ms; 5% baseline; 30d | Tail-based sampling at OTel Gateway | < 4% of total cloud bill |
| **Structured Logs** | Grafana Loki | `INFO` 14d, `ERROR`/`AUDIT` 90d in S3 | Drop `/healthz` & static asset logs at edge | < 3% of total cloud bill |
| **Continuous Profiles** | Grafana Pyroscope | 10s CPU & heap alloc snapshot, 30d | Sample only production deployment versions | < 1.5% of total cloud bill |

When a Vietnam SRE investigates a checkout latency spike, the exact `trace_id` from Grafana Tempo pivots straight into Loki logs and Pyroscope flamegraphs for the same 30-second window. Debugging mean time drops sharply because engineers stop SSHing into containers or tailing interleaved stdout buffers.

---

## 2. SLO / SLA Hierarchy & Error Budget Governance

Service Level Objectives (SLOs) turn subjective arguments between onshore product managers and offshore engineers into clear release rules. Rather than debating whether an engineer should pause feature tickets to fix a flaky database retry, both sides inspect the remaining 30-day error budget.

| Microservice | Primary SLI Definition | Tier-1 Critical Target | Tier-2 Warning | 30-Day Error Budget |
| :--- | :--- | :--- | :--- | :--- |
| **Checkout Service** | `POST /v1/checkout` P99 latency & non-5xx | **< 45 ms / 99.99%** | > 80 ms / 99.97% | 4.32 minutes downtime eq. |
| **Cart Service** | `POST /v1/cart/items` P99 latency & non-5xx | **< 25 ms / 99.95%** | > 50 ms / 99.92% | 21.6 minutes downtime eq. |
| **Catalog Query** | `GET /v1/products/:id` P95 latency | **< 15 ms / 99.90%** | > 35 ms / 99.85% | 43.2 minutes downtime eq. |
| **Order CDC Stream** | Outbox-to-Kafka end-to-end lag | **< 200 ms** | > 1,500 ms | Max 100 uncommitted msgs |
| **Payment Webhook** | Idempotency & zero dropped captures | **0.00% drop rate** | > 0.001% retry | 0 unhandled webhook drops |

```mermaid
stateDiagram-v2
    [*] --> Healthy
    Healthy --> Warning : "Burn rate > 2x over 6h"
    Warning --> Healthy : "Error rate returns under budget"
    Warning --> CriticalFreeze : "Burn rate > 10x over 1h or budget < 20%"
    Healthy --> CriticalFreeze : "Sev-1 outage exhausts > 25% budget"
    CriticalFreeze --> Remediation : "Feature deploys halted; SRE + devs fix root cause"
    Remediation --> PostMortem : "SLO green for 48 consecutive hours"
    PostMortem --> Healthy : "Action items & runbook PR merged"
```

### Multi-Window Multi-Burn-Rate PrometheusRule Manifest

Single-threshold CPU alerts create alert fatigue that destroys retention in a remote Vietnam team within three months. Deploy multi-window burn-rate rules as GitOps manifests alongside each Go service chart so PagerDuty wakes an engineer only when customer-visible reliability is actually decaying:

```yaml
apiVersion: monitoring.coreos.com/v1
kind: PrometheusRule
metadata:
  name: checkout-slo-burn-rate
  namespace: production
  labels:
    release: kube-prometheus-stack
    service: checkout
spec:
  groups:
    - name: checkout.slo.rules
      interval: 30s
      rules:
        - record: service:http_error_ratio:rate5m
          expr: |
            sum(rate(http_server_request_duration_seconds_count{service="checkout",http_response_status_code=~"5.."}[5m]))
            /
            clamp_min(sum(rate(http_server_request_duration_seconds_count{service="checkout"}[5m])), 1)
        - record: service:http_error_ratio:rate1h
          expr: |
            sum(rate(http_server_request_duration_seconds_count{service="checkout",http_response_status_code=~"5.."}[1h]))
            /
            clamp_min(sum(rate(http_server_request_duration_seconds_count{service="checkout"}[1h])), 1)
        - alert: CheckoutErrorBudgetFastBurn
          expr: |
            service:http_error_ratio:rate5m > (14.4 * 0.0001)
            and
            service:http_error_ratio:rate1h > (14.4 * 0.0001)
          for: 2m
          labels:
            severity: critical
            page: vietnam-sre-primary
          annotations:
            summary: "Checkout burning 2% of 30-day error budget per hour"
            runbook_url: "https://internal.runbooks.local/sre-101-checkout-burn"
```

---

## 3. High-Severity Incident Response & Follow-The-Sun Handoff

A major operational advantage of anchoring Day-2 SRE in Vietnam (GMT+7) alongside US or EU product engineering is predictable coverage of off-hours incidents without burning out onshore developers. Define explicit handoff windows and incident roles so nobody wastes fifteen minutes deciding who owns the Slack bridge.

```mermaid
sequenceDiagram
    autonumber
    participant Alert as Prometheus / Alertmanager
    participant Pager as PagerDuty Schedule
    participant SRE as Vietnam SRE On-Call
    participant Runbook as Automated Diagnostic Runbook
    participant Bridge as Incident Bridge (Slack)

    Alert->>Pager: P1 Trigger: Checkout Error Budget Burn Rate > 14x
    Pager->>SRE: Page Primary On-Call (ACK SLA under 5 minutes)
    SRE->>Pager: Acknowledge alert and assign Incident Commander role
    SRE->>Bridge: Open #inc-checkout-p1 and post initial blast radius
    SRE->>Runbook: Run 'sre-cli diagnose checkout --window=15m'
    Runbook-->>SRE: Finding: PgBouncer saturation (200/200 server conns)
    SRE->>Runbook: Scale PgBouncer pool and roll blocked worker pods
    Runbook-->>SRE: Pool back to 38% utilization; 5xx ratio drops to 0.002%
    SRE->>Bridge: Confirm mitigation and schedule 48-hour blameless review
```

### Follow-The-Sun On-Call Shift Matrix

| Window (GMT+7 Vietnam) | US Pacific (PT) | Central Europe (CET) | Primary PagerDuty Owner | Escalation Target |
| :--- | :--- | :--- | :--- | :--- |
| **08:00 – 17:00** | 18:00 – 03:00 (prev/same) | 02:00 – 11:00 | Vietnam SRE Pod A | VN Staff Engineer |
| **17:00 – 22:00** | 03:00 – 08:00 | 11:00 – 16:00 | Vietnam SRE Pod B (Overlap) | EU Backend On-Call |
| **22:00 – 08:00** | 08:00 – 18:00 | 16:00 – 02:00 | US / EU Onshore Pod | VN Incident Backup (Sev-1) |

Every shift transition ends with a five-minute written handoff note pinned inside `#ops-handoff` containing: open warning alerts, active deploys in canary, current Kafka consumer lag on `orders.events.v1`, and any error budget spent during the shift.

---

## 4. Automated Production Runbooks & Go 1.25 Readiness Probes

Every PagerDuty alert must link to an executable runbook tested against staging during the preceding quarter. Ambiguous advice such as "check database health" stalls junior on-call engineers at 02:00.

### Runbook SRE-104: Kafka Consumer Lag Diagnostic & Scaling Script

```bash
#!/usr/bin/env bash
# SRE-104: Diagnose and safely scale order-inventory-projector on Kafka lag
set -euo pipefail

CONSUMER_GROUP="${CONSUMER_GROUP:-order-inventory-projector}"
BOOTSTRAP_SERVER="${KAFKA_BOOTSTRAP:-kafka.production.svc.cluster.local:9092}"
NAMESPACE="${K8S_NAMESPACE:-production}"
DEPLOYMENT="${K8S_DEPLOYMENT:-order-inventory-worker}"
THRESHOLD_LAG="${THRESHOLD_LAG:-1000}"
MAX_REPLICAS="${MAX_REPLICAS:-16}"
DRY_RUN="${DRY_RUN:-false}"

echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] Inspecting lag for group=${CONSUMER_GROUP}"
RAW_LAG="$(kafka-consumer-groups.sh --bootstrap-server "${BOOTSTRAP_SERVER}" \
  --describe --group "${CONSUMER_GROUP}" 2>/dev/null \
  | awk 'NR>1 && $6 ~ /^[0-9]+$/ {sum += $6} END {print sum+0}')"

echo "Total uncommitted lag: ${RAW_LAG} messages (threshold=${THRESHOLD_LAG})"

if [ "${RAW_LAG}" -le "${THRESHOLD_LAG}" ]; then
  echo "OK: Consumer lag within normal envelope."
  exit 0
fi

CURRENT_REPLICAS="$(kubectl get deployment "${DEPLOYMENT}" -n "${NAMESPACE}" \
  -o jsonpath='{.spec.replicas}')"
echo "Current replicas=${CURRENT_REPLICAS}, max=${MAX_REPLICAS}"

if [ "${CURRENT_REPLICAS}" -lt "${MAX_REPLICAS}" ]; then
  TARGET_REPLICAS=$((CURRENT_REPLICAS * 2))
  if [ "${TARGET_REPLICAS}" -gt "${MAX_REPLICAS}" ]; then
    TARGET_REPLICAS="${MAX_REPLICAS}"
  fi
  if [ "${DRY_RUN}" = "true" ]; then
    echo "DRY_RUN: would scale ${DEPLOYMENT} to ${TARGET_REPLICAS} replicas"
    exit 0
  fi
  kubectl scale deployment "${DEPLOYMENT}" --replicas="${TARGET_REPLICAS}" -n "${NAMESPACE}"
  kubectl rollout status deployment/"${DEPLOYMENT}" -n "${NAMESPACE}" --timeout=120s
  echo "Scaled ${DEPLOYMENT} -> ${TARGET_REPLICAS}. Re-check lag in 180s."
else
  echo "CRITICAL: At max replicas (${MAX_REPLICAS}). Checking database lock/timeout logs:"
  kubectl logs -n "${NAMESPACE}" -l app="${DEPLOYMENT}" --tail=80 \
    | grep -E -i "deadlock|lock wait|context deadline exceeded|timeout" || true
  exit 2
fi
```

### Go 1.25 Dependency-Aware Readiness Handler

Kubernetes restarts pods blindly when liveness probes check downstream databases, turning a brief Aurora failover into a cluster-wide restart storm. Separate `/livez` (process responsiveness only) from `/readyz` (load-balancer traffic eligibility) with strict timeouts and explicit error handling:

```go
package opshealth

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"time"
)

// ReadinessChecker validates downstream dependencies before Envoy routes traffic.
type ReadinessChecker struct {
	DB              *sql.DB
	MaxOpenDBRatio  float64
	CheckTimeout    time.Duration
	RedisPingFunc   func(ctx context.Context) error
	MaxKafkaLagFunc func(ctx context.Context) (int64, error)
	LagCeiling      int64
}

type CheckReport struct {
	Status     string            `json:"status"`
	DBOpenPct  float64           `json:"db_open_pct"`
	KafkaLag   int64             `json:"kafka_lag"`
	Components map[string]string `json:"components"`
}

func (rc *ReadinessChecker) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	timeout := rc.CheckTimeout
	if timeout <= 0 {
		timeout = 1500 * time.Millisecond
	}
	ctx, cancel := context.WithTimeout(r.Context(), timeout)
	defer cancel()

	report := CheckReport{
		Status:     "ready",
		Components: make(map[string]string, 3),
	}
	var errs []error

	if err := rc.DB.PingContext(ctx); err != nil {
		report.Components["postgres"] = "down"
		errs = append(errs, fmt.Errorf("postgres ping: %w", err))
	} else {
		stats := rc.DB.Stats()
		maxOpen := stats.MaxOpenConnections
		if maxOpen > 0 {
			report.DBOpenPct = float64(stats.OpenConnections) / float64(maxOpen)
		}
		if rc.MaxOpenDBRatio > 0 && report.DBOpenPct >= rc.MaxOpenDBRatio {
			report.Components["postgres"] = "pool_saturated"
			errs = append(errs, fmt.Errorf("db pool saturated: %.2f", report.DBOpenPct))
		} else {
			report.Components["postgres"] = "ok"
		}
	}

	if rc.RedisPingFunc != nil {
		if err := rc.RedisPingFunc(ctx); err != nil {
			report.Components["redis"] = "down"
			errs = append(errs, fmt.Errorf("redis ping: %w", err))
		} else {
			report.Components["redis"] = "ok"
		}
	}

	if rc.MaxKafkaLagFunc != nil {
		lag, err := rc.MaxKafkaLagFunc(ctx)
		if err != nil {
			report.Components["kafka"] = "unreachable"
			errs = append(errs, fmt.Errorf("kafka lag check: %w", err))
		} else {
			report.KafkaLag = lag
			if rc.LagCeiling > 0 && lag > rc.LagCeiling {
				report.Components["kafka"] = "lag_exceeded"
			} else {
				report.Components["kafka"] = "ok"
			}
		}
	}

	w.Header().Set("Content-Type", "application/json")
	if len(errs) > 0 || errors.Is(ctx.Err(), context.DeadlineExceeded) {
		report.Status = "not_ready"
		w.WriteHeader(http.StatusServiceUnavailable)
	} else {
		w.WriteHeader(http.StatusOK)
	}

	if err := json.NewEncoder(w).Encode(report); err != nil {
		http.Error(w, fmt.Sprintf("encode readiness report: %v", err), http.StatusInternalServerError)
	}
}
```

---

## 5. Database Reliability, Nightly Audits & Residual Reconciliation

Even after Magento stops serving storefront traffic, finance teams and ERP connectors may run legacy reconciliation reports for six to twelve months. Nightly automated audits executed by the Vietnam SRE squad catch slow queries, dead-tuple bloat, and missing outbox projections before morning business hours.

```sql
-- 1. Top 10 highest total-time queries in PostgreSQL requiring index review
SELECT
    queryid,
    calls,
    ROUND(total_exec_time::numeric, 2) AS total_ms,
    ROUND(mean_exec_time::numeric, 2) AS mean_ms,
    rows,
    LEFT(REGEXP_REPLACE(query, '\s+', ' ', 'g'), 140) AS normalized_sql
FROM pg_stat_statements
WHERE mean_exec_time > 20
ORDER BY total_exec_time DESC
LIMIT 10;

-- 2. Detect stuck transactional outbox rows older than 5 minutes
SELECT
    topic,
    status,
    COUNT(*) AS pending_count,
    MIN(created_at) AS oldest_event_at,
    EXTRACT(EPOCH FROM (NOW() - MIN(created_at)))::bigint AS max_age_seconds
FROM outbox_events
WHERE status IN ('PENDING', 'RETRY')
  AND created_at < NOW() - INTERVAL '5 minutes'
GROUP BY topic, status
ORDER BY max_age_seconds DESC;

-- 3. Spot high dead-tuple ratios needing autovacuum threshold tuning
SELECT
    relname AS table_name,
    n_live_tup,
    n_dead_tup,
    ROUND((n_dead_tup::numeric / GREATEST(n_live_tup + n_dead_tup, 1)) * 100, 2) AS dead_pct,
    last_autovacuum
FROM pg_stat_user_tables
WHERE n_dead_tup > 50000
ORDER BY dead_pct DESC
LIMIT 10;
```

### PgBouncer & Connection Pool Tuning Guidelines

1. **Use Transaction Pooling for Go Services**: Configure `pool_mode = transaction` and avoid session-scoped advisory locks or prepared-statement collisions across pooled connections (`prefer_simple_protocol` or PgBouncer protocol-level prepared statements).
2. **Bound Per-Pod Pool Sizes**: With 24 Checkout pods and 12 Order pods, setting `SetMaxOpenConns(25)` wastes 900 connections. Target `SetMaxOpenConns(8)` to `SetMaxOpenConns(12)` per pod behind PgBouncer multiplexing down to 120–180 Aurora server connections.
3. **Always Set Statement & Lock Timeouts**: Apply `statement_timeout = '3000ms'` and `lock_timeout = '500ms'` on OLTP database roles so one unindexed query cannot stall checkout traffic behind a metadata lock queue.

---

## 6. FinOps, AWS Graviton Right-Sizing & Continuous Profiling

Legacy Magento hosting relies on reactive vertical scaling: operators buy oversized `c5.4xlarge` instances to absorb unpredictable PHP garbage-collection spikes and full-page cache flushes. Compiled Go 1.25 binaries shift cost physics dramatically—typical pod working-set memory sits between **24 MB and 68 MB**—so Day-2 teams can schedule dense bin-packed workloads on ARM64 AWS Graviton (`c7g.xlarge`, `c7g.2xlarge`) managed by Karpenter.

| Cost Category (Monthly, 1.2M Orders/Mo) | Legacy Magento 2 EC2 Cluster | Go Microservices on EKS Graviton | Primary Optimization Lever |
| :--- | :--- | :--- | :--- |
| **App Compute** | $6,800 (`c5.4xlarge` + varnish) | $1,950 (`c7g.xlarge` Karpenter + Spot) | 65% Spot for stateless workers |
| **Database & Caching** | $4,900 (RDS MySQL + ElastiCache) | $3,200 (Aurora Serverless v2 + Valkey) | Read/write split + right-sized ACU |
| **Event Streaming & Logs** | $1,100 (RabbitMQ + CloudWatch) | $1,350 (MSK Kafka + Mimir/Loki/Tempo) | Tail-sampling + S3 lifecycle rules |
| **Cost per Completed Checkout** | **$0.0107 / order** | **$0.0054 / order** | Continuous Pyroscope CPU tuning |

### Monthly FinOps Audit Routine

On the first Tuesday of every month, the Vietnam SRE lead publishes a concise FinOps scorecard covering:
- **Unit Cost Trend**: Total production AWS bill divided by completed checkout transactions (target ceiling: **< $0.008 / order**).
- **Idle Request Waste**: Services where P95 CPU usage falls below 25% of Kubernetes `requests.cpu`, automatically flagged for VPA recommendation PRs.
- **Hot Allocation Flamegraphs**: Top three Go functions by bytes allocated per second in Pyroscope—fixing JSON reflection overhead in the Catalog serializer commonly frees 18–25% of pod CPU in a single PR.
- **Abandoned Migration Assets**: Audit EBS snapshots, leftover MySQL 8.0 read replicas, and unused staging NAT gateways left behind after the 30-day Magento hot-standby window closes.

---

## 7. Chaos Drills, Security Hygiene & Knowledge Retention

Remote SRE teams fail silently when tribal knowledge lives inside two senior engineers' heads. Build retention and security directly into the weekly rhythm:

1. **Everything as Code**: Terraform modules, Helm values, Envoy routing policies, `PrometheusRule` alerts, and PagerDuty escalation schedules live strictly in Git. Manual console edits trigger drift alerts inside Slack within thirty minutes.
2. **Mandatory Post-Mortem-to-Runbook Rule**: No Sev-1 or Sev-2 blameless post-mortem closes until an engineer merges a pull request updating an automated diagnostic script, dashboard annotation, or synthetic regression test.
3. **Quarterly Staging GameDays**: Once per quarter, the Vietnam squad runs a scheduled failure drill in staging—dropping a Kafka broker, throttling PgBouncer to 30 connections, injecting 400ms latency on the payment webhook mock—and grades incoming rotation engineers against MTTA (< 5 min) and MTTR (< 20 min) targets before granting production on-call authority.
4. **Automated Secret & Dependency Hygiene**: Enforce short-lived AWS IAM Roles for Service Accounts (IRSA), automatic rotation for PostgreSQL credentials every 60 days, and weekly CI scans (`govulncheck`, container SBOM checks) blocking deployments with critical CVEs.

For a deeper look at structuring the initial extraction architecture before entering Day-2 operations, revisit our [Go Microservices Hub](/posts/go-microservices/) and [21-Service E-Commerce Golang DDD Architecture](/posts/architecting-21-service-ecommerce-golang-ddd/).

---

## Frequently Asked Questions (FAQ)

{{< faq question="How does the Vietnam SRE team collaborate with onshore product teams during Day-2 operations?" >}}
Collaboration runs on objective error budgets rather than subjective status meetings. While a service stays inside its 30-day error budget (for example above 99.95% availability), product teams ship features freely through CI/CD. When reliability burns past the budget threshold, non-security feature deploys pause automatically and the Vietnam SRE pod pairs with feature engineers until stability recovers. Weekly async scorecards track SLO curves, open post-mortem actions, and cloud unit economics.
{{< /faq >}}

{{< faq question="What SLA guarantees can a remote Vietnam engineering squad deliver for 24/7 on-call coverage?" >}}
A mature Vietnam Go SRE squad typically commits to a 5-minute Mean Time to Acknowledge (MTTA) for Sev-1 incidents and a 20-minute Mean Time to Mitigate (MTTR) when paired with deterministic automated runbooks. Combining a Follow-The-Sun handoff with onshore daytime coverage prevents overnight fatigue and protects retention across multi-year operations.
{{< /faq >}}

{{< faq question="How do you prevent knowledge loss when engineers in the Vietnam SRE squad rotate?" >}}
Enforce three rules: (1) all infrastructure, alerts, and routing rules live in Git via Terraform and Helm; (2) no incident post-mortem closes without updating an automated runbook or regression check; and (3) every new rotation engineer completes two weeks of shadowing plus a graded staging chaos drill before taking primary PagerDuty shifts.
{{< /faq >}}

{{< faq question="Why should Go services separate /livez and /readyz endpoints in Kubernetes?" >}}
Wiring downstream database or Redis pings into /livez triggers cascading pod restarts whenever Aurora fails over or latency spikes briefly. Keeping /livez focused strictly on local process health while checking database pool saturation and dependencies inside /readyz lets Envoy remove degraded pods from rotation cleanly without killing healthy containers or worsening cold-start storms.
{{< /faq >}}

{{< faq question="When should you decommission the legacy Magento hot-standby infrastructure after cutover?" >}}
Retain Magento read-only hot standby for 30 days after reaching 100% production traffic on Go microservices so finance can close one full monthly reconciliation cycle and SREs keep an emergency rollback path. Before deleting resources, verify zero residual ERP/WMS API calls, archive compressed SQL dumps to cold S3 storage for compliance retention, and remove leftover NAT gateways and read replicas to stop idle cloud spend.
{{< /faq >}}

---

### Related Deep Dives & Series
- [Part 14 — Managing Vietnam Engineers Through a Magento Migration](/series/magento-migration-vietnam/remote-team-vietnam-magento-migration/)
- [Part 13 — Magento Migration Cost Model: Vietnam vs US/EU](/series/magento-migration-vietnam/magento-migration-cost-vietnam-vs-us-eu/)
- [Moving from Magento to Microservices (Zero-Downtime Blueprint)](/series/magento-migration-vietnam/moving-from-magento-to-microservices/)
- [Platform Architecture Reading Map](/reading-map/)

{{< author-cta >}}
