---
title: "Part 10: ADR Walkthrough — 24 Architecture Decisions"
date: 2026-06-15T10:00:00+07:00
lastmod: "2027-01-01T17:00:00+07:00"
author: "Lê Tuấn Anh"
description: "A recap of 24 core architecture decision records behind Composable Commerce: Dapr vs raw Redis/Kafka, Kustomize vs Helm, go-kratos v2 vs Gin, Goose vs golang-migrate, and ADR-024 inventory ownership."
categories: ["Series", "Software Engineering", "Architecture"]
tags: ["Microservices", "Golang", "System Design", "ADR", "Dapr", "Kubernetes"]
series: ["composable-commerce-migration"]
weight: 11
slug: "part-10-adr-walkthrough"
canonicalURL: "https://tanhdev.com/series/composable-commerce-migration/part-10-adr-walkthrough/"
ShowToc: true
TocOpen: true
draft: false
cover:
  image: "/images/posts/default-post.png"
  alt: "Part 10: ADR Walkthrough — 24 Architecture Decisions"
  relative: false
keywords: ["architecture decision records", "24 adr walkthrough", "dapr vs kafka", "goose vs golang migrate"]
mermaid: true
---

[← Previous Chapter: Part 9: Transactional Outbox & Saga Pattern](/series/composable-commerce-migration/part-9-outbox-saga/) | [Series Hub](/series/composable-commerce-migration/)

---

> **Answer-first:** Twenty-four Architecture Decision Records document the trade-offs behind this 21-service Go commerce migration, written between November 2025 and March 2026. Key choices favor portability, explicitness, and fault isolation over short-term convenience: Dapr PubSub over raw Redis Streams, Kratos v2 dual transport over Gin, Kustomize over Helm, Goose transactional migrations, and Warehouse-owned inventory decoupled from Catalog reads.

> **Prerequisite:** Read the series overview in [Part 0](/series/composable-commerce-migration/part-0-executive-summary/) or skim [Part 9](/series/composable-commerce-migration/part-9-outbox-saga/) to see how event-driven constraints shape these decisions in practice.

---

21 services. 24 recorded decisions. Three and a half months of architectural trade-offs captured in concise Architecture Decision Records (ADRs).

An ADR answers one question plainly: why commit to option X when options Y and Z looked credible? Without written ADRs, design rationale walks out the door whenever a senior engineer changes teams. The next cohort inevitably re-implements rejected patterns and pays the exact same tuition twice.

## 1. The Decision Timeline and Dependency Graph

```mermaid
flowchart LR
    A1["2025-11-17: ADR-001 (Event-Driven First)"] --> A2["2026-02-03: ADR-002..020 (19 Core Alignment ADRs)"]
    A2 --> A21["2026-02-12: ADR-021 (Price and Stock Ownership)"]
    A21 --> A22["2026-03-02: ADR-022..024 (EAV, Cache, Inventory)"]
    A1 -.->|"Drives"| Dapr["Dapr PubSub (ADR-003)"]
    A1 -.->|"Drives"| Outbox["Outbox + Sagas (Part 9)"]
    A22 -.->|"Revealed by spike"| Fix["Hardcoded EAV ID Ban"]
```

**ADR-001 stands alone three months ahead of every other decision.** Committing to event-driven communication in November 2025 shaped everything downstream: Dapr PubSub (ADR-003), event-driven dual-write (Part 7), Transactional Outbox + Sagas (Part 9), and read-model projections for inventory (ADR-024).

The cluster of 19 ADRs on February 3, 2026 came from a formal alignment review committing informal agreements to paper. The final three (ADR-022 through ADR-024) emerged directly from integration-test friction during EAV extraction — proof that real implementation pressure surfaces ownership gaps upfront diagrams miss.

## 2. Group 1: Architecture & Design (ADR-001 to ADR-004)

### ADR-001: Event-Driven Architecture (2025-11-17)
**Decision:** Use Dapr PubSub backed by Redis Streams for all transactional domain events.

Every meaningful state transition — order created, payment captured, stock reserved, customer updated — publishes a versioned event contract. Synchronous gRPC calls stay restricted to user-facing latency-sensitive reads or command intake. Treating events as public contracts forces backward-compatible schema evolution across downstream subscribers.

### ADR-002: Microservices Architecture
**Decision:** Decompose commerce into 21 services across bounded contexts aligned to team ownership.

Following Conway's Law (`services ≈ teams × 2–3`), 21 services fit a multi-squad retail engineering org. For a 5-person startup, a **Go modular monolith** with clean package boundaries beats 21 services on every operational metric:

| Dimension | Go Modular Monolith | 21 Microservices (K8s) | SpinKube WebAssembly |
| :--- | :--- | :--- | :--- |
| **Operational Overhead** | Lowest (single binary) | Highest (cluster SRE needed) | Medium (Wasm runtime) |
| **Inter-Module Latency** | `< 10 ns` (function call) | `2–15 ms` (gRPC hop) | `< 0.1 ms` (component model) |
| **Cold Start** | ~50 ms | 2–8 seconds (pod init) | `< 1 ms` |
| **RAM Baseline** | 40–80 MB total | 1.2–3.5 GB aggregate | ~5 MB/component |

### ADR-003: Dapr Abstraction Over Raw Redis Streams
**Counter-intuitive decision.** Rather than calling `go-redis` `XAdd` directly inside every service, publishers call Dapr:

```go
// Portable broker call: swap Redis Streams for NATS JetStream or Kafka via YAML manifest
err := daprClient.PublishEvent(ctx, "pubsub", "orders.order.created", payload,
	dapr.PublishEventWithMetadata(map[string]string{
		"correlationId": correlationID,
	}),
)
if err != nil {
	return fmt.Errorf("publish orders.order.created: %w", err)
}
```

| Broker Metric | Apache Kafka (KRaft) | NATS JetStream (Go) | Redis Streams (via Dapr) |
| :--- | :--- | :--- | :--- |
| **Runtime** | JVM / Scala | Single Go binary (`< 30 MB`) | C in-memory store |
| **3-Node Baseline RAM** | 8–16 GB | `< 200 MB` | Variable by retention |
| **End-to-End Latency** | 5–15 ms | `< 1 ms` | `< 1–3 ms` |
| **Operational Burden** | High (dedicated ops) | Low (single binary) | Low (existing Redis) |

**Trade-off paid:** Dapr injects a sidecar costing ~64 MB RAM per pod (~1.3 GB across 21 services). In return, migrating from Redis Streams to NATS JetStream or cloud-managed queues requires only a component YAML swap, not a 21-repo rewrite.

### ADR-004: Database-per-Service
**Decision:** Every service owns an isolated PostgreSQL database; cross-database SQL `JOIN`s are forbidden.

This rule forced the dynamic EAV flattening pipeline in [Part 5](/series/composable-commerce-migration/part-5-eav-schema-migration/). Services needing foreign data either invoke a synchronous gRPC query or maintain an event-fed read model.

## 3. Group 2: Technology Ecosystem (ADR-005 to ADR-007)

### ADR-005: Go 1.25 + go-kratos v2
| Framework | Strengths | Rejected Because |
| :--- | :--- | :--- |
| **Gin** | Fast, massive ecosystem | No native gRPC transport; duplicates handler wiring |
| **Echo** | Clean middleware API | Same dual-transport gap as Gin |
| **go-kratos v2 (v2.9)** | DDD layout, Protobuf-generated HTTP+gRPC, Wire DI, clean Go 1.25 support | Steeper onboarding curve |

ADR-002 mandated dual HTTP+gRPC endpoints per service. Kratos v2 generates both transports from a single `.proto` definition and leverages Go 1.25 container-aware `GOMAXPROCS` defaults.

### ADR-006: Consul Alongside Kubernetes DNS
Use K8s DNS for intra-cluster service discovery and Consul for cross-cluster failover and legacy external endpoints where K8s DNS cannot span clusters.

### ADR-007: Multi-Stage Docker + Distroless Images
```dockerfile
FROM golang:1.25-alpine AS builder
WORKDIR /app
COPY go.mod go.sum ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 GOOS=linux go build -trimpath -ldflags="-s -w" -o /app/service ./cmd/order-service

FROM gcr.io/distroless/static-debian12:nonroot
COPY --from=builder /app/service /service
USER nonroot:nonroot
ENTRYPOINT ["/service"]
```

Distroless strips shells, package managers, and `curl`, shrinking the CVE surface dramatically. Debugging relies on ephemeral containers (`kubectl debug`) rather than shelling directly into production pods.

## 4. Group 3: Deployment & Operations (ADR-008 to ADR-010)

### ADR-008: GitLab CI Reusable Templates
Standardized `.gitlab-ci.yml` includes propagate linting, vulnerability scans, Docker builds, and GitOps image tag bumps across all 21 repositories from one central template.

### ADR-009: ArgoCD + Kustomize Over Helm
| Criterion | Helm | Kustomize |
| :--- | :--- | :--- |
| **Templating** | Nested Go templates (`{{ }}`) | Pure YAML strategic merge patches |
| **Diff Review** | Requires `helm template` rendering | Directly readable in PR diffs |
| **Drift Protection** | Manual unless paired with ArgoCD | Native ArgoCD reconciliation |

For internal platform services with uniform deployment shapes, Kustomize overlays (`base` + `dev`/`staging`/`production`) avoid turning deployment YAML into a secondary programming language.

### ADR-010: Prometheus, Grafana, and Jaeger (OpenTelemetry)
Embedding OpenTelemetry instrumentation inside the shared `common/metrics` package grants every importing service unified RED metrics and trace propagation automatically.

## 5. Group 4: API & Integration (ADR-011 to ADR-013)

- **ADR-011 (Dual Protocol):** Single Protobuf contracts expose REST via `google/api/annotations.proto` for browsers/mobile and gRPC for low-latency service-to-service hops.
- **ADR-012 (Elasticsearch for Search):** Chosen over Meilisearch, Typesense, and PostgreSQL full-text search for Vietnamese diacritic analyzers and complex EAV faceted aggregations across 10,000+ SKUs.
- **ADR-013 (JWT + RBAC):** Auth Service mints signed JWTs verified at the edge gateway; role-based permissions (`orders:create`, `products:edit`) keep authorization policies auditable without ABAC rule sprawl.

## 6. Group 5: Configuration & Data (ADR-014 to ADR-015)

- **ADR-014 (Layered Config):** Non-secret defaults in Git (`configs/config.yaml`), environment overrides in K8s ConfigMaps, credentials injected via Vault/SOPS-backed Secrets.
- **ADR-015 (Goose Over golang-migrate and Atlas):** Goose wraps each SQL migration in an explicit transaction (`BEGIN; ... COMMIT;`), preventing half-applied schema breakage on PostgreSQL financial tables.

## 7. Group 6: Frontend & Developer Experience (ADR-016 to ADR-020)

- **ADR-016 (React 19 + Next.js 15):** App Router SSR and React Server Components protect organic storefront SEO while React Compiler removes boilerplate memoization; internal admin dashboards stay lightweight CSR.
- **ADR-017 (Shared Common Library):** Centralizing logging, auth middleware, cache stampede guards, and outbox workers in `common v1.9.5` deleted 4,150 duplicated lines across 19 repos.
- **ADR-018 (K3d + Tilt Local Clusters):** Replaces Docker Compose so developers test real Dapr sidecar injection, ConfigMap mounts, and resource limits locally on an 8 GB RAM laptop.
- **ADR-019 (Structured Logs with Correlation IDs):** Every log line carries `service`, `trace_id`, `correlation_id`, `user_id`, and `request_id` for instant cross-service filtering in Loki.
- **ADR-020 (Circuit Breaker + Retry Standard):** Trips after 5 consecutive failures, stays open 30–60s, tests 5 half-open probes, and uses jittered exponential backoff (`1s -> 2s -> 4s -> 8s -> 16s`).

## 8. Group 7: Data Ownership & Caching (ADR-021 to ADR-024)

- **ADR-021 (Price & Stock Ownership):** Breaks Magento's coupled product model into three bounded authorities: Pricing owns prices, Warehouse owns quantities, Promotion owns discounts.
- **ADR-022 (Dynamic EAV SQL Pivoting):** Forbids hardcoded Magento `attribute_id` integers after early extraction spikes broke across staging and production environments; requires lookup by `eav_attribute.attribute_code`.
- **ADR-023 (Single-Flight Cache + Distributed Worker Standard):** Unifies 10 drifting custom outbox/cache snippets into one audited module using `golang.org/x/sync/singleflight` and Redis fencing:

```go
// common/cache/singleflight_loader.go
package cache

import (
	"context"
	"fmt"
	"time"

	"golang.org/x/sync/singleflight"
)

type Store interface {
	Get(ctx context.Context, key string) ([]byte, bool, error)
	Set(ctx context.Context, key string, value []byte, ttl time.Duration) error
}

type Loader struct {
	group singleflight.Group
	store Store
	ttl   time.Duration
}

func (l *Loader) GetOrLoad(ctx context.Context, key string, fetch func(context.Context) ([]byte, error)) ([]byte, error) {
	if cached, hit, err := l.store.Get(ctx, key); err == nil && hit {
		return cached, nil
	}

	val, err, _ := l.group.Do(key, func() (any, error) {
		data, fetchErr := fetch(ctx)
		if fetchErr != nil {
			return nil, fmt.Errorf("fetch key %s: %w", key, fetchErr)
		}
		if setErr := l.store.Set(ctx, key, data, l.ttl); setErr != nil {
			return nil, fmt.Errorf("cache key %s: %w", key, setErr)
		}
		return data, nil
	})
	if err != nil {
		return nil, err
	}
	return val.([]byte), nil
}
```

### ADR-024: Inventory Data Ownership (The 17 KB Debate)

ADR-024 consumed 3x the length of any other decision record because it settled the toughest boundary dispute: should Catalog query Warehouse synchronously on every product view, or own stock directly?

```mermaid
flowchart TD
    subgraph Rejected["Rejected: Sync gRPC Coupling"]
        U1["Shopper Loads PDP"] --> C1["Catalog Service"]
        C1 -->|"Sync gRPC (Latency + Outage Risk)"| W1["Warehouse Service"]
    end
    subgraph Accepted["Accepted: Event-Driven Projection (ADR-024)"]
        W2["Warehouse Service (Source of Truth)"] -->|"warehouse.stock.changed"| D2["Dapr PubSub"]
        D2 --> C2["Catalog Read Model (in_stock bool)"]
        U2["Shopper Loads PDP"] --> C2
    end
```

**Final ruling:** Warehouse Service owns authoritative stock counts and reservations. Catalog Service stores only a pre-computed read-only indicator (`in_stock: true/false`) updated via `warehouse.stock.changed` events. If Warehouse suffers a total outage, shoppers continue browsing the storefront without interruption and checkout guards stock accurately during reservation.

## 9. Complete 24-ADR Quick Reference Matrix

Use this table as an engineering audit checklist when adapting these choices to your own platform:

| ADR | Date | Decision | Primary Rejected Option | Key Trade-off Accepted |
| :--- | :--- | :--- | :--- | :--- |
| ADR-001 | 2025-11-17 | Event-driven architecture first | Sync REST mesh | Higher tracing complexity for loose coupling |
| ADR-002 | 2026-02-03 | 21 services by bounded context | Single monolith | Operational overhead balanced by multi-team autonomy |
| ADR-003 | 2026-02-03 | Dapr PubSub abstraction | Direct Redis Streams SDK | ~64 MB sidecar RAM per pod for broker portability |
| ADR-004 | 2026-02-03 | Database-per-service (PG) | Shared MySQL schema | No cross-DB joins; explicit read models required |
| ADR-005 | 2026-02-03 | Go 1.25 + go-kratos v2 | Gin / Echo | Steeper DDD onboarding for dual HTTP+gRPC generation |
| ADR-006 | 2026-02-03 | Consul + K8s DNS | K8s DNS only | Extra control plane for future multi-cluster failover |
| ADR-007 | 2026-02-03 | Multi-stage Distroless images | Alpine runtime | No interactive shell; rely on ephemeral debug containers |
| ADR-008 | 2026-02-03 | GitLab CI shared templates | GitHub Actions | Aligned with existing Git hosting and runner fleet |
| ADR-009 | 2026-02-03 | ArgoCD + Kustomize | Helm charts | Less third-party templating power for cleaner YAML diffs |
| ADR-010 | 2026-02-03 | Prometheus + Grafana + Jaeger | Vendor SaaS APM | Self-hosted storage ops for predictable cost at scale |
| ADR-011 | 2026-02-03 | Dual gRPC + REST via Protobuf | REST-only JSON | Protobuf compile step for faster internal RPCs |
| ADR-012 | 2026-02-03 | Elasticsearch for search | PostgreSQL FTS / Meilisearch | JVM cluster memory for Vietnamese analyzers and facets |
| ADR-013 | 2026-02-03 | JWT + RBAC at gateway | ABAC policy engine | Simpler auditability; coarse-grained role design |
| ADR-014 | 2026-02-03 | Kratos YAML + K8s ConfigMap | Env-only 12-factor | Extra layering discipline for clean secret separation |
| ADR-015 | 2026-02-03 | Goose transactional migrations | golang-migrate / Atlas | Explicit SQL authoring over automatic schema diffs |
| ADR-016 | 2026-02-03 | React 19 + Next.js 15 App Router | Pure CSR SPA | SSR runtime cost to preserve organic storefront SEO |
| ADR-017 | 2026-02-03 | Shared `common v1.9.5` library | Per-repo copy-paste | Coordinated library releases to eliminate 4,150 dup lines |
| ADR-018 | 2026-02-03 | K3d + Tilt local dev | Docker Compose | Higher laptop RAM (8 GB) for real Dapr parity |
| ADR-019 | 2026-02-03 | Structured JSON logs + corr ID | Unstructured text logs | Log volume management for instant cross-service search |
| ADR-020 | 2026-02-03 | Circuit breaker + jittered retry | Bare HTTP timeouts | Slightly more client config to stop cascading outages |
| ADR-021 | 2026-02-12 | Split Price, Stock, Promo owners | Coupled product record | Extra cross-service events to prevent team contention |
| ADR-022 | 2026-03-02 | Dynamic EAV SQL pivoting | Hardcoded `attribute_id` | Slight extraction overhead for env-safe migrations |
| ADR-023 | 2026-03-02 | Shared singleflight + worker kit | Custom per-service workers | Central review bottleneck for consistent retry semantics |
| ADR-024 | 2026-03-02 | Warehouse owns stock + projection | Sync Catalog-to-Warehouse RPC | Eventual `in_stock` display for catalog outage immunity |

## 10. Five Most Counter-Intuitive Decisions

| Decision | Industry Default | Platform Choice | Primary Rationale |
| :--- | :--- | :--- | :--- |
| Event messaging | Raw Redis Streams | Dapr PubSub | Broker portability without rewriting 21 services |
| Go framework | Gin or Echo | go-kratos v2 | Native dual HTTP+gRPC generation + Wire DI |
| K8s manifests | Helm | Kustomize | Readable pure-YAML overlays without template debt |
| Schema migrations | golang-migrate | Goose | Transactional DDL rollback safety on PostgreSQL |
| Inventory ownership | Embedded in Catalog | Split to Warehouse + projection | Prevents Warehouse outages from breaking PDP browsing |

## 11. ADR Sunset Triggers: When to Revisit These Choices

Every decision record should include explicit conditions that invalidate its assumptions. Here are the concrete thresholds for revisiting this architecture:

- **Revisit ADR-003 (Redis Streams under Dapr)** when sustained throughput exceeds `50,000 events/sec` or analytics teams need multi-month replayable event lakes — swap the Dapr component manifest to NATS JetStream or Kafka KRaft.
- **Revisit ADR-002 (21 Microservices)** if total engineering headcount shrinks below 10 developers — consolidate tightly coupled domains (such as Notification, Review, and Loyalty) back into fewer deployable units to reclaim maintenance bandwidth.
- **Revisit ADR-012 (Elasticsearch)** when Vietnamese facet workloads stabilize under 5,000 SKUs and cluster bills exceed compute budgets — benchmark Typesense or OpenSearch to trim RAM and licensing overhead.
- **Revisit ADR-013 (RBAC)** once B2B enterprise accounts demand tenant-scoped, attribute-driven approval chains — layer Open Policy Agent (OPA) or Cedar behind the gateway without rewriting service handlers.
- **Revisit ADR-024 (`in_stock` boolean projection)** if flash-sale shoppers complain about clicking "Add to Cart" on depleted limited-edition drops — stream approximate tier buckets (`available`, `low_stock`, `sold_out`) and enforce hard Lua reservation checks at cart add.

## Final Reflection

Twenty-four accepted decisions with zero marked `Superseded` looks suspiciously tidy on paper. In reality, ADR-022 through ADR-024 prove that architecture evolves through real friction — recording revisions transparently beats hiding them inside Slack threads. If you are planning your own legacy exit, start with the [series hub](/series/composable-commerce-migration/) and revisit the key principles whenever scale forces a new trade-off.

### Related Deep Dives

- [Architecting a 21-Service E-Commerce Platform with Golang and DDD](/posts/architecting-21-service-ecommerce-golang-ddd/)
- [Go Microservices Production Guide](/posts/go-microservices/)
- [AWS EKS vs ECS Fargate: Architectural Comparison](/posts/aws-eks-vs-ecs-comparison/)
- [Complete Architecture Reading Map](/reading-map/)

## Frequently Asked Questions

{{< faq question="Why choose Dapr PubSub over raw Redis Streams or Apache Kafka?" >}}
Dapr wraps the broker behind a thin sidecar API so services publish CloudEvents without hardcoding vendor SDKs. Using Redis Streams beneath Dapr avoids running an 8 to 16 GB Kafka KRaft cluster when throughput sits below tens of thousands of events per second, while letting you migrate later to NATS JetStream or managed cloud queues via a YAML component change.
{{< /faq >}}

{{< faq question="When should a team build a Go modular monolith instead of 21 microservices?" >}}
Follow Conway's Law: microservices pay off only when multiple independent teams suffer release contention and need isolated scaling. Teams under eight engineers ship dramatically faster with a Go modular monolith featuring strict internal package boundaries, under-10-nanosecond in-process calls, and a single 80 MB binary before paying Kubernetes multi-service overhead.
{{< /faq >}}

{{< faq question="Why did ADR-024 reject synchronous gRPC calls from Catalog to Warehouse?" >}}
Synchronous stock lookups tie product-page availability and p99 latency directly to Warehouse Service health. During flash sales or Warehouse restarts, every catalog page view cascades into timeouts and takes the storefront offline. Storing an event-fed in_stock boolean inside Catalog decouples browsing availability while Warehouse remains authoritative during checkout reservation.
{{< /faq >}}

{{< faq question="What makes Goose safer than golang-migrate for PostgreSQL commerce schemas?" >}}
Goose wraps migrations inside explicit transactions by default, rolling back the entire file automatically if a constraint or syntax error fails halfway through. That prevents leaving order or ledger tables stranded in dirty half-migrated states requiring manual repair during production rollouts.
{{< /faq >}}

---

*This article concludes the [Composable Commerce Migration Series](/series/composable-commerce-migration/). Planning a legacy monolith exit? [Book a 1:1 Architecture Consultation](/hire/).*
