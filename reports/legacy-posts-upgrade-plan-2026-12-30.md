# Master Technical Upgrade Plan — 2027 SOTA Corpus Prioritization & Execution Roadmap

> **Epoch:** 2027-01-01T12:40:00+07:00  
> **Domain:** `vesviet` — English Flagship (`https://tanhdev.com/`)  
> **Scope:** Standalone Posts **70/70 COMPLETED** (Batches 9–17 + Wave A1 done; 0 remaining `<7/7`), 25 Technical Series (226 Chapters), and Tech Radar Triage (46 EN / 82 VI Editions)  
> **Audit Reference:** `reports/posts-corpus-audit-2026-12-30.md` (supersedes `reports/archive/historical-audits/legacy-posts-upgrade-plan-2026-10-05.md`)  
> **Knowledge Base Reference:** `reports/KNOWLEDGE_INDEX.md` (43 Knowledge Cards, 100% SHA-256 twin parity)

---

## 1. Executive Summary & Live Baseline (2027-01-01)

With all **10/10 Anchor Pillar Hubs** certified and **70/70 standalone posts (100.0%)** passing strict 7/7 2027 SOTA gates across both repositories (Batches 9–17 + Wave A1 complete; editorial disposition: **`editorial_approved`**, release/commit pending user confirmation), the entire standalone portfolio is complete and focus shifts solely to series label/diagram hygiene and Tech Radar lifecycle triage.

| Corpus Segment | Total Assets | `vesviet` Strict 7/7 | `learn` Strict 7/7 | Strategic Priority |
| :--- | :---: | :---: | :---: | :--- |
| **Standalone Posts** | 70 (100% twin parity) | **70/70 (100.0%)** | **70/70 (100.0%)** | **COMPLETED ✅** — Batches 9–17 + Wave A1 done (0 remaining `<7/7`) |
| **Anchor Pillar Hubs** | 10 (8 posts + 2 root) | **10/10 (100.0%)** | **10/10 (100.0%)** | Maintain & protect backbone equity |
| **Technical Series** | 25 series / 226 ch | **162/226 (71.7%)** | **130/226 (57.5%)** | **P1/P2** — 2 legacy baselines + fast G2/G3/G4/G6/G7 sweep |
| **Tech Radar** | 46 EN / 82 VI editions | **27/46 (58.7%)** | **27/82 (32.9%)** | **Maintain** — 100% of `2026-09`–`2026-12` at 7/7; archive `04`–`07` |

**Standalone Post Gate Breakdown (`vesviet` 70 posts):** G1 Depth `70/70` · G2 Answer-First `70/70` · G3 Prerequisite `70/70` · G4 Mermaid `70/70` · G5 FAQ `70/70` · G6 Code Realism `70/70` · G7 Authority/Topology `70/70`.

---

## 2. 100-Point Composite Scoring Rubric

All remaining assets are sequenced using five orthogonal evaluation dimensions totaling 100 points:

```mermaid
flowchart LR
    A["Composite Priority Score (100 pts)"] --> B["C1: GSC Search Demand & Click Equity (25 pts)"]
    A --> C["C2: Pillar-Hub Topology Equity (25 pts)"]
    A --> D["C3: SOTA 2027 Quality Gap (20 pts)"]
    A --> E["C4: 2026-2027 Tech Horizon Modernity (15 pts)"]
    A --> F["C5: Engineering E-E-A-T & Authority (15 pts)"]
```

| Dimension | Weight | Evaluation Criteria |
| :--- | :---: | :--- |
| **C1: GSC Search Demand** | 25 pts | Clicks, impressions, and striking-distance queries (positions 4–20) ready for Answer-First & FAQ rich snippets. |
| **C2: Pillar-Hub Topology** | 25 pts | Direct spoke equity linking to ≥ 1 of the 10 Anchor Pillar Hubs and topic clusters (`reading-map.md`). |
| **C3: SOTA 2027 Quality Gap** | 20 pts | ROI of fixing missing gates (quick-win G3/G7 fixes on 25–35 KB posts first, followed by full depth expansions). |
| **C4: Tech Horizon Modernity** | 15 pts | Alignment with 2026–2027 production stack (Go 1.25+/1.27, K8s 1.38, Cilium 1.19, Redis 7.4, MySQL 8.4/PG 19, MCP 2026-07-28, A2A v1.0.1). |
| **C5: Engineering E-E-A-T** | 15 pts | Real-world benchmarks, failure modes, DDL/YAML/Go code realism, and verifiable production trade-offs. |

---

## 3. Prioritized Standalone Posts Roadmap (Batches 9–17 · All 44 Completed ✅ · 0 Remaining)

### Batch 9 — Tier 1: Quick-Win Near-SOTA Polish (6 Posts · ✅ COMPLETED 2026-12-30)

All 6 posts reached **7/7 Twin SOTA** on both `vesviet` and `learn` (12 markdown files updated).

| Post Filename | EN Score | VI Score | EN Missing | VI Missing | Target Knowledge Cards | Remediation Actions |
| :--- | :---: | :---: | :--- | :--- | :--- | :--- |
| `deploying-autonomous-ai-swarm-openclaw-litellm.md` | **7/7** ✅ | **7/7** ✅ | — | — | `autonomous-agent-swarms-litellm`, `agent-skills-architecture` | Added G3 Prerequisite EN/VI & G7 Anchor link EN. |
| `mysql-horizontal-scaling.md` | **7/7** ✅ | **7/7** ✅ | — | — | `mysql-sharding-vs-tidb-newsql` | Added G3 Prerequisite EN/VI & G7 Anchor links EN. |
| `golang-pprof-profiling-memory-cpu-tutorial.md` | **7/7** ✅ | **7/7** ✅ | — | — | `go-1-27-hardening-stdlib-uuidv7` | Added G3 Prerequisite EN, standardized `Điều kiện tiên quyết:` VI & G7 Anchor link EN. |
| `urban-canyon-gps-multipath-map-matching-architecture.md` | **7/7** ✅ | **7/7** ✅ | — | — | `urban-canyon-gps-kalman-filtering` | Added G3 Prerequisite EN/VI & G7 Anchor links EN. |
| `graphrag-vs-naive-rag-enterprise-guide.md` | **7/7** ✅ | **7/7** ✅ | — | — | `vector-database-hnsw-search`, `agentic-memory-consolidation-architecture` | Converted EN Answer-first to 51w blockquote; added G3 Prerequisite EN/VI. |
| `beyond-quick-commerce-15-second-customer-intelligence-architecture.md` | **7/7** ✅ | **7/7** ✅ | — | — | `order-allocation-fulfillment`, `cart-checkout-redis-lua` | Added G3 EN/VI & G7 Anchor links EN; replaced `timeline` Mermaid with `flowchart LR` VI. |

### Batch 10 — Tier 2: AI Infrastructure & Agentic Observability (5 Posts · ✅ COMPLETED 2026-12-30)

All 5 posts reached **7/7 Twin SOTA** on both `vesviet` and `learn` (10 markdown files updated, anti-AI-style editorial cleanup applied, both untranslated `learn` bodies fully localized to Vietnamese).

| Post Filename | EN Score | VI Score | EN Missing | VI Missing | Target Knowledge Cards | Remediation Actions |
| :--- | :---: | :---: | :--- | :--- | :--- | :--- |
| `high-throughput-local-llm-infrastructure-vllm-golang-gateway.md` | **7/7** ✅ | **7/7** ✅ | — | — | `vllm-v1-kv-cache-optimization`, `sglang-1-0-rust-router-kv-cache` | Added G2/G3, 3 Mermaids, SGLang 1.0 matrix & Anchor links; translated full VI twin; removed robotic headings/ASCII art. |
| `production-ai-observability-opentelemetry-golang-llm-tracing.md` | **7/7** ✅ | **7/7** ✅ | — | — | `agent-skills-architecture`, `cilium-tetragon-ebpf-ai-agent-security` | Added G2/G3, 2 Mermaids, Go 1.25+ & eBPF/Tetragon notes, Anchor links; translated full VI twin; fixed unused Go imports. |
| `go-mcp-server-development-production-guide.md` | **7/7** ✅ | **7/7** ✅ | — | — | `mcp-stateless-http-a2a-v1-wire-protocol`, `mcp-stream-transport-generative-ui` | Added MCP Stateless HTTP `2026-07-28`, Go middleware, policy gate YAML, 2nd Mermaid & 5 `{{< faq >}}`; removed duplicate VI headings & clickbait block. |
| `agentic-ecommerce-search-golang-vector-databases.md` | **7/7** ✅ | **7/7** ✅ | — | — | `vector-database-hnsw-search`, `composable-ecommerce-microservices` | Expanded EN & VI >20.9 KB / >2,800w with Go Qdrant gRPC, `errgroup`, RRF, Redis ID-only cache & HNSW RAM math; trimmed VI AF to 54w; scrubbed slop. |
| `slm-fine-tune-vs-prompt-engineering.md` | **7/7** ✅ | **7/7** ✅ | — | — | `slm-hybrid-distillation-deepseek-r1` | Expanded EN & VI >20.7 KB / >2,749w with DeepSeek-R1 QLoRA pipeline, DPO/KTO/GRPO, Go hybrid router & eval checklist; deleted duplicate VI FAQ block. |

### Batch 11 — Tier 2: Go Runtime, Concurrency & gRPC (5 Posts · ✅ COMPLETED 2026-12-30)

All 5 posts reached **7/7 Twin SOTA** on both `vesviet` and `learn` (10 markdown files updated with full anti-AI-style editorial cleanup and rewritten Vietnamese Go 1.26 prose).

| Post Filename | EN Score | VI Score | EN Missing | VI Missing | Target Knowledge Cards | Remediation Actions |
| :--- | :---: | :---: | :--- | :--- | :--- | :--- |
| `goroutine-leak-detection-production-golang.md` | **7/7** ✅ | **7/7** ✅ | — | — | `go-1-27-hardening-stdlib-uuidv7` | Updated `testing/synctest` to Go 1.25+, added Go 1.26–1.27/`govulncheck` notes, G2/G3 EN/VI, 2nd Mermaid VI & scrubbed clichés/emojis. |
| `modern-golang-123-124-high-performance-zero-alloc-gc-tuning.md` | **7/7** ✅ | **7/7** ✅ | — | — | `go-1-27-hardening-stdlib-uuidv7` | Removed robotic `Section N` headings, ASCII box-art & unused `"fmt"`; fixed K8s env flags; added Go 1.25–1.27 trajectory, G2/G3 & Anchor EN. |
| `go-126-green-tea-gc-cgo-performance-guide.md` | **7/7** ✅ | **7/7** ✅ | — | — | `go-1-27-hardening-stdlib-uuidv7` | Expanded EN to `22.05 KB / 3,224w` with `benchstat`, `runtime/metrics`, batched CGO & Go 1.27 hardening; rewrote corrupted VI slang; 2 Mermaids & 6 FAQs. |
| `high-throughput-go-framework-benchmarks-gin-fiber-kratos.md` | **7/7** ✅ | **7/7** ✅ | — | — | `kratos-dapr-microservices-resilience` | Added Kratos v2.9 + Dapr 1.15 section, 2nd Mermaid, error check in `BenchmarkFiber`, G3 EN/VI; translated 9 EN-only VI headings. |
| `golang-grpc-microservices-production-guide.md` | **7/7** ✅ | **7/7** ✅ | — | — | `grpc-protobuf-vs-http-rest` | Added `mermaid: true`, 2 Mermaids, G2/G3, `grpc-protobuf-vs-http-rest` telemetry, `golang:1.26-alpine`, K8s 1.27 GA probe note; fixed empty VI FAQ layout & 6 FAQs. |

### Batch 12 — Tier 2: Event-Driven, Dapr & Modular Monolith (5 Posts · ✅ COMPLETED 2026-12-30)

All 5 posts reached **7/7 Twin SOTA** on both `vesviet` and `learn` (10 markdown files updated with `lastmod`, bug fixes, and anti-AI-style editorial cleanup).

| Post Filename | EN Score | VI Score | EN Missing | VI Missing | Target Knowledge Cards | Remediation Actions |
| :--- | :---: | :---: | :--- | :--- | :--- | :--- |
| `building-high-throughput-event-driven-microservices-go-nats-jetstream-cqrs.md` | **7/7** ✅ | **7/7** ✅ | — | — | `kafka-vs-nats-jetstream-event-mesh` | Added G2/G3, 3 Mermaids, `go-redis/v9`; translated all English prose bleed-through in VI; removed duplicate FAQ & `Section N` headings. |
| `dapr-workflow-saga-orchestration-guide.md` | **7/7** ✅ | **7/7** ✅ | — | — | `kratos-dapr-microservices-resilience`, `distributed-saga-reconciliation` | Fixed out-of-scope `err` bug & `ticker.Stop()`, added G2/G3 & 5 FAQs EN, comparison table EN, smoothed VI translation. |
| `dapr-state-store-consistency-tradeoffs.md` | **7/7** ✅ | **7/7** ✅ | — | — | `redis-state-vs-dapr-virtual-actors` | Added Go 1.25+ OCC retry loop EN, decision Mermaid, 5 FAQs EN, fixed unused imports & ASCII matrix VI, added hot-key section VI. |
| `mastering-event-driven-architecture-dapr.md` | **7/7** ✅ | **7/7** ✅ | — | — | `kratos-dapr-microservices-resilience` | Fixed invalid `secretKeyRef` YAML VI, unused imports, replaced ASCII diagram, converted 5 FAQs EN, scrubbed hype & standardized author. |
| `microservices-delusion-why-golang-modular-monolith-is-the-destination.md` | **7/7** ✅ | **7/7** ✅ | — | — | `modular-monolith-vs-microservices` | Fixed broken migration-playbook link & duplicate Related Reading, added SpinKube note, fixed unused `"errors"` VI, scrubbed hype & updated G2/G3. |

### Batch 13 — Tier 3: E-Commerce & Database Scale (5 Posts · ✅ COMPLETED 2027-01-01)

| Post Filename | EN Score | VI Score | EN Missing | VI Missing | Target Knowledge Cards | Remediation Actions |
| :--- | :---: | :---: | :--- | :--- | :--- | :--- |
| `mysql-scalability-guide.md` | 5/7 | 5/7 | G3, G4 | G2, G3 | `mysql-sharding-vs-tidb-newsql`, `aws-mysql-8-eol-magento-upgrade` | Add G3 & ≥2 Mermaids EN; tune G2 & G3 VI. |
| `order-fulfillment-algorithm-warehouse-last-mile.md` | 5/7 | 4/7 | G2, G3 | G2, G3, G4 | `order-allocation-fulfillment` | Tune G2 & G3 EN/VI; add ≥2 Mermaids VI. |
| `real-time-inventory-ecommerce-architecture.md` | 2/7 | 5/7 | G1, G2, G3, G4, G5 | G2, G3 | `shopee-flash-sale-architecture`, `cart-checkout-redis-lua` | Expand EN depth >20.5 KB / ≥2,500w; add G2–G5 EN, G2/G3 VI. |
| `serverless-ecommerce-cloudflare-d1.md` | 5/7 | 4/7 | G1, G4 | G2, G3, G4 | `cloudflare-astro-edge-fullstack`, `cart-checkout-redis-lua` | Expand EN depth; add ≥2 Mermaids EN/VI; add G2/G3 VI. |
| `cloudflare-zero-devops-ecommerce.md` | 3/7 | 5/7 | G2, G3, G4, G5 | G2, G3 | `cloudflare-astro-edge-fullstack` | Add G2–G5 EN; tune G2 & G3 VI. |

### Batch 14 — Tier 3: Geospatial, Ride-Hailing & FinTech (5 Posts · ✅ COMPLETED 2027-01-01)

| Post Filename | EN Score | VI Score | EN Missing | VI Missing | Target Knowledge Cards | Remediation Actions |
| :--- | :---: | :---: | :--- | :--- | :--- | :--- |
| `graphhopper-kubernetes-self-hosting-osm.md` | 5/7 | 5/7 | G1, G3 | G2, G3 | `graphhopper-mld-distance-matrix` | Expand EN >20.5 KB / ≥2,500w; inject G3 EN/VI; tune G2 VI. |
| `surge-pricing-optimization-architecture.md` | 4/7 | 5/7 | G1, G3, G4 | G2, G3 | `dispatch-matching-surge-pricing`, `h3-geospatial-indexing-uber-grab` | Expand EN depth; add G3 & ≥2 Mermaids EN; tune G2/G3 VI. |
| `real-time-ride-hailing-architecture.md` | 1/7 | 5/7 | G1, G2, G3, G5, G6, G7 | G2, G3 | `realtime-push-ramen-architecture`, `h3-geospatial-indexing-uber-grab` | Full EN SOTA rewrite (G1–G3, G5–G7 incl. replacing pseudocode); tune G2/G3 VI. |
| `paypay-architecture-scaling.md` | 2/7 | 5/7 | G1, G2, G3, G5, G6 | G2, G3 | `mysql-sharding-vs-tidb-newsql`, `composable-banking-hot-account-ledger-sharding` | Expand EN depth; remove pseudocode marker; add G2, G3, G5 EN; G2/G3 VI. |
| `deconstructing-microfinance-core-banking-architecture.md` | 2/7 | 5/7 | G1, G2, G3, G4, G5 | G2, G3 | `microfinance-event-sourcing`, `core-banking-double-entry-ledger` | Expand EN depth; add G2–G5 EN; tune G2/G3 VI. |

### Batch 15 — Tier 3: Cloud Native, K8s & Distributed Tracing (5 Posts · ✅ COMPLETED 2027-01-01)

| Post Filename | EN Score | VI Score | EN Missing | VI Missing | Target Knowledge Cards | Remediation Actions |
| :--- | :---: | :---: | :--- | :--- | :--- | :--- |
| `kubernetes-in-place-pod-resizing-guide.md` | 3/7 | 5/7 | G2, G3, G5, G7 | G2, G3 | `kubernetes-1-38-dra-cilium-1-19`, `aws-eks-vs-ecs-architectural-decision` | Refresh for K8s 1.38 GA; add G2, G3, G5, G7 EN; G2/G3 VI. |
| `go-microservices-distributed-tracing-architecture.md` | 3/7 | 5/7 | G2, G3, G4, G5 | G2, G3 | `zero-trust-spiffe-spire-istio-golang` | Upgrade Go <1.24 refs; add G2–G5 EN; G2/G3 VI. |
| `multi-region-geo-distributed-api-routing.md` | 3/7 | 5/7 | G2, G3, G4, G5 | G2, G3 | `envoy-gateway-vs-cilium-ebpf-service-mesh` | Add G2–G5 EN; tune G2/G3 VI. |
| `gitops-at-scale-kubernetes-argocd-microservices.md` | 2/7 | 5/7 | G1, G2, G3, G4, G5 | G2, G3 | `aws-eks-vs-ecs-architectural-decision` | Expand EN depth; add G2–G5 EN; tune G2/G3 VI. |
| `argo-cd-updates-2026.md` | 2/7 | 5/7 | G1, G2, G3, G4, G5 | G2, G3 | `kubernetes-1-38-dra-cilium-1-19` | Expand EN depth; consolidate 2026 updates; add G2–G5 EN; G2/G3 VI. |

### Batch 16 — Tier 4: AI Engineering & Web Frontier (4 Posts · ✅ COMPLETED 2027-01-01)

| Post Filename | EN Score | VI Score | EN Missing | VI Missing | Target Knowledge Cards | Remediation Actions |
| :--- | :---: | :---: | :--- | :--- | :--- | :--- |
| `vibe-coding-and-ai-code-review-future.md` | 2/7 | 5/7 | G1, G2, G3, G5, G7 | G2, G3 | `agent-skills-architecture` | Expand EN depth; link to `ai-code-review-vibe-coding` series; add G2, G3, G5, G7 EN. |
| `ai-native-frontend-architecture-predictions-2028.md` | 3/7 | 5/7 | G1, G2, G3, G5 | G2, G3 | `generative-ui-edge-architecture`, `eu-ai-act-c2pa-cloudflare-agents` | Expand EN depth; add G2, G3, G5 EN; tune G2/G3 VI. |
| `production-ai-apis-oauth-versioning-meta-predictions.md` | 2/7 | 5/7 | G2, G3, G4, G5, G7 | G2, G3 | `mcp-stateless-http-a2a-v1-wire-protocol` | Add G2–G5 & G7 EN; tune G2/G3 VI. |
| `architecting-an-autonomous-hybrid-ai-content-pipeline.md` | 2/7 | 4/7 | G1, G2, G3, G5, G7 | G2, G3, G6 | `autonomous-agent-swarms-litellm` | Expand EN depth; remove VI pseudocode marker (G6); add G2, G3, G5, G7 EN. |

### Batch 17 — Tier 4: Reference, Case Study & Ecosystem (4 Posts · ✅ COMPLETED 2027-01-01)

| Post Filename | EN Score | VI Score | EN Missing | VI Missing | Target Knowledge Cards | Remediation Actions |
| :--- | :---: | :---: | :--- | :--- | :--- | :--- |
| `linux-commands-cheat-sheet.md` | 2/7 | 3/7 | G1, G2, G3, G4, G7 | G1, G2, G3, G4 | `ai-accelerated-vulnerability-sre-remediation` | Expand depth >20.5 KB, add AF, G3, 2 Mermaid troubleshooting flows & Anchor link. |
| `leaseinvietnam-ai-powered-expat-rental-intelligence-system.md` | 4/7 | 5/7 | G2, G3, G5 | G2, G3 | `cloudflare-astro-edge-fullstack` | Keep recent Dec 19 Go/DDL fixes; add AF, G3, ≥3 FAQs EN & G2/G3 VI. |
| `database-impact-on-programming-languages.md` | 3/7 | 5/7 | G1, G2, G3, G7 | G2, G3 | `primary-key-uuidv7-snowflake-bigint` | Expand EN depth; add G2, G3, G7 EN; tune G2/G3 VI. |
| `the-future-of-laravel-development-in-ai-era.md` | 2/7 | 5/7 | G1, G2, G3, G5, G7 | G2, G3 | `modular-monolith-vs-microservices` | Expand EN depth; add G2, G3, G5, G7 EN; tune G2/G3 VI. |

---

## 4. Series Corpus 2027 SOTA Remediation Plan (25 Series / 226 Chapters)

Live 2026-12-30 strict 7-gate audit shows **162/226 EN** and **130/226 VI** chapters already pass every single gate. **9 series are 100% 7/7 Twin SOTA** (`agentic-system-architecture`, `ai-data-engineering-pipeline`, `core-banking-architecture`, `cornerstone-technologies`, `generative-ui-architecture`, `paypay-architecture`, `ride-hailing-realtime-architecture`, `shopee-architecture`, `system-design`).

### Phase S1 — Legacy Baseline Full SOTA Upgrades (3 Series)
1. **`composable-commerce-migration` (11 ch · EN `0/11`, VI `0/11`)**: True legacy baseline missing G1 depth (8 EN / 3 VI), G2 AF, G3 Prerequisite, G4 Mermaids, G5 FAQs (all 11 ch), and G6 code realism (2 ch). Upgrade in 2 sub-batches aligned with `composable-ecommerce-microservices`.
2. **`magento-migration-vietnam` (15 ch · EN `0/15`, VI `0/15`)**: Missing G1 depth (6 EN / 4 VI), G2 AF (13 EN / 12 VI), G3 Prerequisite (11 EN / 14 VI), G4 Mermaids (3 ch), G6 code (2 ch), G7 Anchor (11 EN). Upgrade in 3 sub-batches aligned with `aws-mysql-8-eol-magento-upgrade`.
3. **`modular-monolith-architecture` (9 ch · EN `8/9`, VI `0/9`)**: Already strong content — only needs 1 G2 tuning on EN and 9 `> **Điều kiện tiên quyết:**` callout injections on VI.

### Phase S2 — Fast Gate-Compliance Sweep (13 Partial Series)

| Priority | Series Slug | Failing Gates (`vesviet` / `learn`) | Fix Pattern |
| :---: | :--- | :--- | :--- |
| 1 | `core-banking-developer` (9 ch) | EN: None · VI: `G2:9` | Normalize `> **Trả lời nhanh (Answer-first):**` → `> **Answer-first:**` (instant 9/9 VI). |
| 2 | `ai-driven-playbook` (14 ch) | EN: `G1:1, G4:1` · VI: `G2:11` | Normalize VI G2 label + expand 1 EN ch & add 1 Mermaid. |
| 3 | `mcp-engineering-in-production` (8 ch) | EN: `G3:3` · VI: `G3:8` | Inject strict G3 Prerequisite block across 11 files. |
| 4 | `slm-playbook` (7 ch) | EN: `G7:7` · VI: `G3:7` | Add Anchor Pillar link EN; inject strict G3 label VI. |
| 5 | `routing-geospatial-architecture` (9 ch) | EN: `G2:4, G3:9, G7:6` · VI: `G2:9, G3:9` | Normalize G2/G3 labels + add 6 Anchor links EN. |
| 6 | `agentic-ecommerce-search` (7 ch) | EN: `G4:2` · VI: `G1:1, G3:7, G4:2` | Replace unsupported `pie`/`gantt` Mermaid with `flowchart`/`xychart-beta`; inject VI G3; expand 1 VI ch. |
| 7 | `ai-code-review-vibe-coding` (7 ch) | EN: `G4:1, G6:3` · VI: None | Replace prose `pseudo-code` mentions / fix 1 Mermaid EN. |
| 8 | `alipay-double-11` (8 ch) | EN: `G4:2, G6:1` · VI: `G4:2, G6:6` | Fix 2 Mermaids + remove prose `pseudo-code` markers. |
| 9 | `ai-driven-engineer` (11 ch) | EN: `G4:2` · VI: `G4:2` | Fix 2 Mermaid headers/types EN/VI. |
| 10 | `ecommerce-order-allocation` (11 ch) | EN: `G1:2, G4:2` · VI: `G4:2` | Fix 2 Mermaids + expand 2 EN chapters slightly above 20.5 KB / 2,500w. |
| 11 | `high-concurrency-systems` (10 ch) | EN: `G6:1` · VI: None | Remove 1 `pseudo-code` marker EN. |
| 12 | `architectural-tradeoffs-showdowns` (11 ch) | EN: `G4:1` · VI: None | Fix 1 Mermaid block EN. |
| 13 | `prompt-standard` (10 ch) | EN: `G4:1` · VI: None | Fix 1 Mermaid block EN. |

---

## 5. Tech Radar Triage Policy (46 EN / 82 VI Editions)

1. **Flagship Tier (`2026-09` → `2026-12` + all 2027 editions):** Strictly maintain **7/7 Twin SOTA** at publication time (currently **22/22 = 100%** on both repos).
2. **Recent August Tier (`2026-08`):** Polish the remaining **2/7** editions to reach 100% H2-2026 compliance.
3. **Historical Archive Tier (`2026-04` → `2026-07` · 17 EN / 53 VI editions):** **Do NOT spend full 100-round rewrites** on dated news digests. Classify as **Preserve / Historical Archive**, and only promote timeless insights into evergreen standalone posts or Knowledge Cards.

---

## 6. 2027 SOTA Execution SOP & Automated Verification Gate

For every batch (Batches 9–17 and Phases S1–S2):
1. **Consult Knowledge Base:** Read targeted cards from `reports/KNOWLEDGE_INDEX.md` before authoring.
2. **Upgrade Twin Pair (1:1 Parity):** Update EN (`vesviet`) and VI (`learn`) together; satisfy all 7 gates (G1 >20.5 KB & ≥2,500w, G2 single-line `> **Answer-first:**` 48–62w, G3 exact `> **Prerequisite:**` / `> **Điều kiện tiên quyết:**`, G4 `mermaid: true` + ≥2 valid diagrams, G5 ≥3 `{{< faq >}}`, G6 real code / 0 pseudocode markers, G7 One-Way Authority).
3. **Refresh Audit & Indexes:** Run `python learn/tests/audit_all_posts.py --write --strict-4` and update both `CONTENT_INDEX.md` files (syncing `learn/plan/CONTENT_INDEX.md`).
4. **Mandatory Local Verification Pass (Exit Code 0):**
   - `python learn/tests/verify_knowledge_base_sota.py`
   - `python vesviet/tests/test_redirects_oracle.py`
   - `python learn/tests/verify_gsc_remediation.py --skip-build`
   - `python learn/tests/verify_sprint1_master.py` & `verify_sprint2_master.py`
   - `python learn/tests/verify_radar_2027_sota.py` & `verify_target_posts_sota.py`
   - `hugo --minify --source vesviet` & `hugo --minify --source learn`
5. **Commit Gate:** Never commit or push without explicit user confirmation.
