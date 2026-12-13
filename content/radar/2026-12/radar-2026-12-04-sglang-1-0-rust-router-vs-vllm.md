---
title: "SGLang 1.0 Rust Router vs vLLM: Agentic Serving Guide"
date: "2026-12-04T09:00:00+07:00"
lastmod: "2026-12-13T16:40:00+07:00"
author: "Lê Tuấn Anh"
slug: "radar-2026-12-04-sglang-1-0-rust-router-vs-vllm"
description: "SGLang 1.0 GA (Dec 4, 2026) ships Rust sgl-router, RadixAttention fleet caching, PD disaggregation, and --admin-api-key vs vLLM v0.32/v0.33."
categories: ["Tech Radar", "AI & Agentic Systems", "Cloud Native", "Distributed Systems"]
ring: "ADOPT"
tags: ["SGLang 1.0", "sgl-router", "RadixAttention", "vLLM", "Prefill Decode Disaggregation", "KV Cache", "LLM Serving", "Rust", "Golang", "Kubernetes"]
cover:
  image: "/images/posts/default-post-1.jpg"
  alt: "SGLang 1.0 Rust Router vs vLLM: Agentic LLM Serving Architecture"
  relative: false
mermaid: true
ShowToc: true
TocOpen: true
draft: false
noTranslation: true
canonicalURL: "https://tanhdev.com/radar/2026-12/radar-2026-12-04-sglang-1-0-rust-router-vs-vllm/"
keywords: ["sglang 1.0 vs vllm", "sgl-router rust", "radixattention prefix caching", "prefill decode disaggregation", "sglang admin api key", "vllm 0.32 vs sglang 1.0", "agentic llm serving architecture", "torchtpu llm serving"]
---

> **Answer-first:** SGLang 1.0 GA (Dec 4, 2026) replaces Python gateways with a Rust sgl-router that distributes fleet-wide RadixAttention prefix caches across disaggregated prefill-decode workers, raising DeepSeek-V4.1-Flash throughput up to 59% per GPU. Paired with strict startup failures, --admin-api-key route isolation, and vLLM v0.32/v0.33 multi-LoRA comparison, this playbook defines production LLM serving and TorchTPU evaluation.

> **Prerequisite:** Readers should understand paged KV-cache memory allocation and cross-request isolation invariants covered in [vLLM v1 Production Engine & KV-Cache Optimization](/radar/2026-09/vllm-v1-production-kv-cache/), [Disaggregated Prefill-Decode Architecture](/radar/2026-09/disaggregated-prefill-decode/), [AI Data Engineering Pipeline Part 8: vLLM Inference Optimization](/series/ai-data-engineering-pipeline/part-8-inference-optimization-vllm/), and November's [KV-Cache Isolation & Go Hardening Digest](/radar/2026-11/radar-2026-11-12-go-urgent-kv-cache-agent-protocols/), alongside production service reliability in [Go Microservices Production Playbook](/posts/go-microservices/).

---

```yaml
name: "SGLang 1.0 GA (Rust sgl-router + PD Disaggregation) vs vLLM v0.32/v0.33"
ring: "Adopt"
quadrant: "AI Inference & Distributed Systems"
rationale: "Promotes fleet-wide RadixAttention prefix-aware routing and strict --admin-api-key / fail-fast config contracts while matching vLLM v0.32/v0.33 for broad accelerator ecosystems and multi-LoRA workloads."
adr_link: "/radar/2026-12/radar-2026-12-04-sglang-1-0-rust-router-vs-vllm/"
justification: "Verified SGLang 1.0 GA (Dec 4, 2026) removes silent config overrides, replaces legacy Python gateways with Rust sgl-router v0.1.0, secures control planes with SGLANG_ADMIN_API_KEY HTTP 403 gating, and achieves up to 59% higher throughput/GPU on disaggregated DeepSeek-V4.1-Flash serving."
```

---

## 1. Tech Radar Assessment: Ring Placement & Governance Gates

**Adopt prefix-aware RadixAttention routing and strict `--admin-api-key` separation immediately; trial Rust `sgl-router` disaggregated serving on dedicated staging fleets, assess TorchTPU through `2027-03-31`, and gate legacy `sgl-model-gateway` under Caution sign-off.**

Separating primary release facts from architectural recommendations prevents hype-driven migrations across GPU clusters. SGLang v1.0.0 reached General Availability on **December 4, 2026**, establishing stable 1.x interface compatibility contracts after years of rapid `v0.5.x` iteration. Concurrently, **vLLM** maintains steady iteration through **`v0.32.0`** and late-year release candidates (**`v0.33.0rc3`**), preserving clear leadership where multi-vendor hardware plugins, Anthropic Messages API compatibility, and dynamic multi-LoRA adapter swapping dominate cluster workloads.

```mermaid
flowchart TD
    subgraph ADOPT["ADOPT (Production Standard)"]
        A1["Prefix-Aware RadixAttention Routing"]
        A2["Strict --admin-api-key vs --api-key Split"]
        A3["Fail-Fast Startup Config Validation"]
        A4["vLLM v0.32+ Multi-LoRA & PagedAttention"]
    end
    subgraph TRIAL["TRIAL (Validated Staging Clusters)"]
        T1["Rust sgl-router v0.1.0 Gateway"]
        T2["Disaggregated Prefill-Decode (PD) Pools"]
    end
    subgraph ASSESS["ASSESS (Deadline: 2027-03-31)"]
        AS1["vLLM-TorchTPU & SGLang-TorchTPU"]
    end
    subgraph CAUTION["CAUTION (Requires Tech Lead Sign-Off)"]
        C1["Legacy sgl-model-gateway (Removed)"]
        C2["Shared Inference/Admin Bearer Tokens"]
    end
```

### Explicit Ring Governance Table

| Technology / Practice | Ring | Production Evidence vs Scope Note | Exit / Governance Criterion |
| :--- | :---: | :--- | :--- |
| **Prefix-Aware RadixAttention Routing** | `Adopt` | Proven in multi-turn agent loops sharing 8K–64K token system prompts and tool catalogs; skips redundant prefill math. | Mandatory `enable_prefix_caching` / cache-aware routing for agentic loops, paired with tenant isolation keys. |
| **Dedicated `--admin-api-key` Control Plane** | `Adopt` | Verified in SGLang 1.0: blocks standard `--api-key` callers (`HTTP 403`) from `/flush_cache`, `POST /workers`, and weight updates. | Zero admin routes exposed on public ingress; enforce separate Kubernetes Secrets & NetworkPolicy rules. |
| **Fail-Fast Config Validation** | `Adopt` | SGLang 1.0 halts startup or returns `4xx` instead of silently overriding conflicting engine flags. | Run smoke dry-runs in CI manifests before promoting container tags across rolling GPU deployments. |
| **Rust `sgl-router` + PD Disaggregation** | `Trial` | Up to 59% higher throughput per GPU reported on DeepSeek-V4.1-Flash PD disaggregation with prefix-tree approximation. | Trial 14 days on canary clusters tracking KV transfer P99 stall rate and prefix hit-rate recovery after pod scale-in. |
| **vLLM `v0.32` / `v0.33rc` Heterogeneous Serving** | `Adopt` | Broadest accelerator plugin coverage (GPUs, TPUs, Gaudi), Anthropic Messages API parity, and low VRAM fragmentation. | Standardize on vLLM where heterogeneous hardware or hundreds of hot-swapped LoRA adapters run concurrently. |
| **vLLM-TorchTPU & SGLang-TorchTPU** | `Assess` | Native PyTorch execution path on Cloud TPUs bypassing XLA graph compilation stalls for long agent contexts. | **POC Deadline `2027-03-31`**: achieve `< 40 ms` TPOT P95 parity and `< 0.5%` perplexity drift on 64K-token eval suite. |
| **Legacy `sgl-model-gateway` & Unpinned `v0.5` Flags** | `Caution` | Removed in SGLang 1.0 GA; deprecated flags trigger immediate boot crash-loops in strict 1.0 containers. | **Sign-Off Gate**: Architecture Board / Technical Lead approval required to keep any `v0.5` pin past `2027-01-31`. |

---

## 2. What Changed in SGLang 1.0 GA: Architecture Inside `sgl-router`

**Replacing the Python `sgl-model-gateway` with `sgl-router` (`v0.1.0` in Rust) moves radix-tree prefix tracking into a lock-light control plane that coordinates both cache-aware routing and prefill-decode KV transfers.**

In high-concurrency agent workflows—such as autonomous coding agents, multi-step retrieval planners, and ReAct tool loops—up to 85% of input tokens remain identical across turns: system prompts, OpenAPI/MCP tool schemas, and accumulated repository summaries. Standard round-robin or least-connections load balancers destroy prefix reuse by scattering consecutive agent turns across distinct GPU replicas, forcing each replica to recompute full prefill attention matrices from scratch.

SGLang 1.0 attacks this fleet-level waste directly through three verified architectural changes:

1. **Pure Rust Gateway Plane (`sgl-router v0.1.0`)**: Removes `sgl-model-gateway` completely. Written in Rust, `sgl-router` eliminates Python GIL contention during JSON tokenization inspection and high-QPS SSE chunk multiplexing, while supporting lightweight mini-LB modes for deterministic debugging.
2. **Fleet-Wide Approximate Radix Tree Synchronization**: Each worker node manages local KV blocks using RadixAttention inside GPU HBM. `sgl-router` maintains lightweight approximate mirrors of every active worker's prefix tree and scores candidate backends by overlapping prefix depth multiplied against live queue depth. Multi-turn follow-up calls gravitate toward the worker holding warm KV pages unless queue saturation breaches eviction thresholds.
3. **Native Prefill-Decode (PD) Disaggregation Orchestration**: Because prompt ingestion (prefill) is compute-bound (saturated tensor cores) while autoregressive token generation (decode) is memory-bandwidth-bound, mixing both on identical GPUs causes severe Time-Per-Output-Token (TPOT) jitter whenever an agent submits a 60K-token codebase diff. `sgl-router` schedules prompts first onto dedicated Prefill pools, orchestrates zero-copy RDMA/NVLink/Mooncake KV handoff, and streams decoded tokens from dedicated Decode pools—delivering up to **59% higher throughput per GPU** in disaggregated DeepSeek-V4.1-Flash benchmarks.

```mermaid
flowchart LR
    C["Agent Gateway / Go Client"] -->|"HTTPS + Bearer --api-key"| R["sgl-router v0.1.0 (Rust)"]
    O["Platform Ops / Control Plane"] -->|"mTLS + --admin-api-key"| ADM["Admin API (/workers, /flush_cache)"]
    ADM --> R
    R -->|"1. Prefix Trie Lookup & Queue Score"| RT["Approximate Fleet Radix Tree"]
    R -->|"2. Compute-Bound Prompt Ingest"| P1["Prefill Pool Worker A (Compute Saturated)"]
    R -->|"2b. Cache Hit Fallback"| P2["Prefill Pool Worker B"]
    P1 -->|"3. Disaggregated KV Transfer + Checksum"| D1["Decode Pool Worker X (HBM Bandwidth)"]
    P2 -->|"3. Disaggregated KV Transfer + Checksum"| D2["Decode Pool Worker Y"]
    D1 -->|"4. Token SSE Stream"| R
    D2 -->|"4. Token SSE Stream"| R
    R -->|"5. Low-Jitter TTFT & TPOT Stream"| C
```

### Experience-Driven Operational Caution: Prefill Stalls & Checksums

Anonymized production telemetry from running multi-tenant disaggregated inference pools confirms two non-obvious failure modes that must accompany any `sgl-router` Trial:
- **Unbounded KV Transfer Queues**: If prefill workers outpace decode cluster capacity during bursty code-indexing runs, in-flight KV buffers inflate host pinned RAM until OOM-kills cascade across nodes. Always enforce strict prefill admission backpressure and KV checksum verification (pairing with November's Mooncake CVE-2026-94627 transfer-ID hardening).
- **Sticky Cache Hotspotting**: Pure greedy prefix affinity can overload a single worker when 500 concurrent sub-agents invoke an identical 32K system prompt. Effective cache-aware policies must cap per-worker active weight so overflow traffic replicates the shared prefix onto warm neighbor nodes cleanly.

---

## 3. Strict Contracts & Security Hardening (`--admin-api-key` & Fail-Fast Boot)

**SGLang 1.0 eliminates silent flag coercion and isolates administrative routes (`HTTP 403` without `--admin-api-key`), converting previous runtime surprises into explicit CI/startup checks.**

Many production outages in earlier open-source serving frameworks stemmed from permissive startup behavior: passing conflicting tensor-parallelism settings, deprecated environment variables from `v0.5.x`, or unsupported quantization flags logged a warning buried in container stderr while silently falling back to slower or unguarded modes. SGLang 1.0 enforces zero silent overrides—invalid configurations halt initialization immediately or reject requests with explicit `4xx` responses.

Equally critical is control-plane privilege separation:
- Standard clients authenticate with `--api-key` (`OPENAI_API_KEY`) strictly for `/v1/chat/completions` and `/v1/completions`.
- Sensitive mutating routes—including `/flush_cache`, dynamic worker registration (`POST /workers`), routing policy overrides, profiling triggers, and live LoRA/weight updates—now require an explicit `--admin-api-key` (or `SGLANG_ADMIN_API_KEY`). Calling any admin endpoint with a regular inference key returns **HTTP 403 Forbidden** rather than executing state mutations.

```mermaid
sequenceDiagram
    autonumber
    participant Client as Agent Worker (--api-key)
    participant Ops as Platform Controller (--admin-api-key)
    participant Router as sgl-router (Rust Gateway)
    participant Worker as Prefill/Decode Pool

    Ops->>Router: POST /workers (Bearer SGLANG_ADMIN_API_KEY)
    Router->>Router: Verify Admin Key == Validated Hash
    Router-->>Ops: 200 OK (Worker Registered in Radix Map)

    Client->>Router: POST /flush_cache (Bearer standard --api-key)
    Router->>Router: Reject Standard Token on Admin Path
    Router-->>Client: 403 Forbidden (Privilege Boundary Enforced)

    Client->>Router: POST /v1/chat/completions (Turn 4, 28K Shared Prefix)
    Router->>Worker: Route to Warm Radix Branch Node
    Worker-->>Router: Reused KV Blocks (TTFT < 35ms)
    Router-->>Client: Streamed SSE Completion
```

Below is a production launch blueprint separating disaggregated Prefill/Decode pools and hardened `sgl-router` control-plane credentials using explicit SGLang 1.0 flags (zero deprecated `v0.5` environment variables):

```bash
#!/usr/bin/env bash
set -euo pipefail

# Strict separation: standard client key vs privileged cluster admin key
: "${INFERENCE_API_KEY:?Must inject runtime inference bearer token}"
: "${SGLANG_ADMIN_API_KEY:?Must inject admin key from Secrets Manager / Vault}"

# 1. Dedicated Prefill Pool (Tensor Core Saturated, Explicit Failure on Bad Flags)
python3 -m sglang.launch_server \
  --model-path /models/deepseek-v4.1-flash-fp8 \
  --host 10.20.1.10 --port 30001 \
  --disaggregation-mode prefill \
  --disaggregation-ib-device mlx5_0 \
  --kv-cache-dtype fp8_e4m3 \
  --enable-metrics \
  --api-key "${INFERENCE_API_KEY}" \
  --admin-api-key "${SGLANG_ADMIN_API_KEY}" &

# 2. Dedicated Decode Pool (HBM Bandwidth Saturated, Strict Memory Guard)
python3 -m sglang.launch_server \
  --model-path /models/deepseek-v4.1-flash-fp8 \
  --host 10.20.1.11 --port 30002 \
  --disaggregation-mode decode \
  --disaggregation-ib-device mlx5_0 \
  --kv-cache-dtype fp8_e4m3 \
  --mem-fraction-static 0.88 \
  --enable-metrics \
  --api-key "${INFERENCE_API_KEY}" \
  --admin-api-key "${SGLANG_ADMIN_API_KEY}" &

# 3. Rust sgl-router v0.1.0 Control & Cache-Aware Proxy Plane
exec python3 -m sglang_router.launch_router \
  --pd-disaggregation \
  --prefill http://10.20.1.10:30001 \
  --decode http://10.20.1.11:30002 \
  --policy cache_aware \
  --cache-threshold 0.55 \
  --balance-abs-threshold 32 \
  --balance-rel-threshold 1.25 \
  --api-key "${INFERENCE_API_KEY}" \
  --admin-api-key "${SGLANG_ADMIN_API_KEY}" \
  --host 0.0.0.0 --port 8000
```

---

## 4. Production Comparison: SGLang 1.0 vs vLLM `v0.32` / `v0.33rc`

**Choose SGLang 1.0 when agentic loops demand fleet-wide RadixAttention prefix routing and PD disaggregation; choose vLLM `v0.32+` when heterogeneous hardware plugins, multi-LoRA density, or Anthropic Messages API parity govern operations.**

| Architecture Dimension | SGLang v1.0.0 (`sgl-router`) | vLLM (`v0.32.0` / `v0.33.0rc3`) | Platform Selection Rule |
| :--- | :--- | :--- | :--- |
| **Core KV Architecture** | RadixAttention prefix trie managed end-to-end across scheduler + Rust router | PagedAttention fixed/virtual KV block tables + automatic prefix caching | Agent loops with deep shared trees favor SGLang; arbitrary varied batches perform cleanly on both |
| **Gateway & Control Plane** | Native Rust `sgl-router` (`v0.1.0`) with approximate tree state & mini-LB | External Kubernetes/Go/Envoy L7 proxies or vLLM Production Stack router | SGLang lowers operational hops for single-stack deployments; vLLM integrates smoothly with Envoy Gateway API |
| **Disaggregated PD Serving** | First-class `--pd-disaggregation` coordination inside `sgl-router` | Modular KV connectors (e.g., Nixl/Mooncake; verify CVE-2026-94627 patches) | Pin PD checksums and transfer IDs regardless of engine; run canary backpressure tests before GA |
| **Security & Strictness** | Separate `--admin-api-key` (`HTTP 403` guard) & zero silent config overrides | Standard API key middleware; requires L7 ingress path blocking for metrics/admin | Prefer explicit path splitting in Kubernetes `NetworkPolicy` alongside `--admin-api-key` |
| **Hardware & API Ecosystem** | Deep CUDA/FP8 optimization + TorchTPU support | Broadest plugins (NVIDIA, AMD ROCm, Intel Gaudi, Cloud TPU TorchTPU) + Anthropic Messages API + Multi-LoRA | Multi-accelerator fleets and dense LoRA fine-tuning platforms default to vLLM |

From a Kubernetes deployment standpoint, `sgl-router` must NEVER share the same L7 ingress path without stripping `/flush_cache` and `/workers` externally. Even with `--admin-api-key` enforced inside SGLang 1.0, defense-in-depth requires Kubernetes `NetworkPolicy` separation between agent pods and router admin interfaces:

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: sglang-rust-router
  namespace: ai-inference
spec:
  replicas: 2
  selector:
    matchLabels:
      app: sglang-rust-router
  template:
    metadata:
      labels:
        app: sglang-rust-router
    spec:
      containers:
        - name: sgl-router
          image: lmsysorg/sglang:v1.0.0-cu126
          command: ["python3", "-m", "sglang_router.launch_router"]
          args:
            - "--pd-disaggregation"
            - "--policy"
            - "cache_aware"
            - "--host"
            - "0.0.0.0"
            - "--port"
            - "8000"
          env:
            - name: SGLANG_API_KEY
              valueFrom:
                secretKeyRef:
                  name: inference-client-secrets
                  key: bearer-token
            - name: SGLANG_ADMIN_API_KEY
              valueFrom:
                secretKeyRef:
                  name: inference-admin-secrets
                  key: admin-token
          ports:
            - containerPort: 8000
          resources:
            requests:
              cpu: "2"
              memory: "2Gi"
            limits:
              cpu: "4"
              memory: "4Gi"
          readinessProbe:
            httpGet:
              path: /health
              port: 8000
            initialDelaySeconds: 10
            periodSeconds: 5
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: isolate-inference-pools
  namespace: ai-inference
spec:
  podSelector:
    matchLabels:
      role: sglang-worker
  policyTypes:
    - Ingress
  ingress:
    - from:
        - podSelector:
            matchLabels:
              app: sglang-rust-router
      ports:
        - protocol: TCP
          port: 30001
        - protocol: TCP
          port: 30002
```

---

## 5. Production Go Gateway Pattern & Prometheus Alerting Rules

**Go microservice gateways fronting `sgl-router` or vLLM must attach deterministic tenant-scoped prefix hashes, separate inference vs admin clients, and trigger alerts on config-mismatch `4xx` spikes or KV-transfer stalls.**

For teams writing agent orchestrators in Go (see [Go Microservices Production Playbook](/posts/go-microservices/)), preserving prefix cache locality starts at the HTTP client layer. Never embed volatile timestamps or uncached request UUIDs ahead of the shared system prompt—hash the immutable system prompt prefix paired with an isolated `tenant_id` header so cross-tenant KV reuse bugs (seen in November's GLM-5.3 and vLLM incidents) remain mathematically partitioned even before hitting GPU workers.

```go
package inference

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"time"
)

// RouterClient enforces strict key separation between inference and cluster admin operations.
type RouterClient struct {
	baseURL      string
	inferenceKey string
	httpClient   *http.Client
}

type CompletionRequest struct {
	Model          string    `json:"model"`
	Messages       []Message `json:"messages"`
	MaxTokens      int       `json:"max_tokens"`
	Temperature    float64   `json:"temperature"`
	Stream         bool      `json:"stream"`
	TenantID       string    `json:"-"`
	SystemPromptID string    `json:"-"`
}

type Message struct {
	Role    string `json:"role"`
	Content string `json:"content"`
}

func NewRouterClient(baseURL, inferenceKey string) *RouterClient {
	return &RouterClient{
		baseURL:      baseURL,
		inferenceKey: inferenceKey,
		httpClient: &http.Client{
			Timeout: 90 * time.Second,
			Transport: &http.Transport{
				MaxIdleConnsPerHost: 128,
				IdleConnTimeout:     90 * time.Second,
			},
		},
	}
}

// ComputeTenantPrefixKey binds prefix locality strictly within a tenant boundary.
func ComputeTenantPrefixKey(tenantID, systemPromptVersion string) string {
	sum := sha256.Sum256([]byte(tenantID + "::" + systemPromptVersion))
	return hex.EncodeToString(sum[:16])
}

func (c *RouterClient) SendCompletion(ctx context.Context, req CompletionRequest) ([]byte, error) {
	if req.TenantID == "" {
		return nil, fmt.Errorf("tenant_id is mandatory to prevent cross-tenant prefix collision")
	}

	payload, err := json.Marshal(req)
	if err != nil {
		return nil, fmt.Errorf("marshal completion payload: %w", err)
	}

	httpReq, err := http.NewRequestWithContext(ctx, http.MethodPost, c.baseURL+"/v1/chat/completions", bytes.NewReader(payload))
	if err != nil {
		return nil, fmt.Errorf("build completion request: %w", err)
	}

	httpReq.Header.Set("Content-Type", "application/json")
	httpReq.Header.Set("Authorization", "Bearer "+c.inferenceKey)
	httpReq.Header.Set("X-Session-Affinity", ComputeTenantPrefixKey(req.TenantID, req.SystemPromptID))

	resp, err := c.httpClient.Do(httpReq)
	if err != nil {
		return nil, fmt.Errorf("execute completion request: %w", err)
	}
	defer resp.Body.Close()

	body, err := io.ReadAll(io.LimitReader(resp.Body, 4<<20))
	if err != nil {
		return nil, fmt.Errorf("read completion response: %w", err)
	}

	if resp.StatusCode == http.StatusForbidden {
		return nil, fmt.Errorf("unauthorized route access (HTTP 403): verify inference vs admin key scope")
	}
	if resp.StatusCode >= 400 {
		return nil, fmt.Errorf("sglang 1.0 strict rejection (%d): %s", resp.StatusCode, string(body))
	}
	return body, nil
}
```

Pair your Go gateway telemetry with Prometheus alerts catching SGLang 1.0's stricter contract failures, admin probe attempts, and disaggregated KV-cache degradation early:

```yaml
groups:
  - name: sglang-v1-production-alerts
    rules:
      - alert: SGLangStrictConfigOrClient4xxSpike
        expr: sum(rate(http_requests_total{service="sglang-router",status=~"4.."}[5m])) > 5
        for: 3m
        labels:
          severity: warning
        annotations:
          summary: "Elevated 4xx rate from strict SGLang 1.0 validation or unauthorized /admin calls"
      - alert: SGLangRadixPrefixHitRateCollapse
        expr: avg(sglang_cache_hit_rate{cluster=~"prod-.*"}) < 0.35
        for: 10m
        labels:
          severity: critical
        annotations:
          summary: "Fleet RadixAttention hit rate fell below 35%; inspect router affinity thresholds or pod churn"
      - alert: SGLangPDKVTransferStall
        expr: histogram_quantile(0.99, sum(rate(sglang_kv_transfer_duration_seconds_bucket[5m])) by (le)) > 0.25
        for: 5m
        labels:
          severity: critical
        annotations:
          summary: "Prefill-to-Decode KV transfer P99 exceeded 250ms; check RDMA link health or decode saturation"
```

---

## 6. Upgrade & Migration Checklist: `v0.5.x` → SGLang 1.0 GA vs vLLM `v0.33rc`

Before swapping container tags across production Kubernetes namespaces, follow this verified three-step checklist:

1. **Purge Deprecated `v0.5` Arguments**: Audit every Helm chart, Kustomize overlay, and Docker entrypoint against SGLang 1.0 release notes. Because 1.0 halts startup rather than ignoring deprecated flags, uncleaned manifests will `CrashLoopBackOff` immediately upon rollout.
2. **Audit Admin Callers & CI Smoke Pipelines**: Inventory all scripts hitting `/flush_cache`, worker registration, or dynamic LoRA swaps. Rotate into `SGLANG_ADMIN_API_KEY` (`--admin-api-key`), leaving public inference pods solely on `--api-key`.
3. **Choose Target Engine by Hardware & Workload**: Keep multi-tenant coding agents with deep shared context on SGLang 1.0 Trial → Adopt waves; keep multi-LoRA fine-tuned model registries and non-CUDA accelerator pools (AMD/Gaudi/mixed Cloud TPUs until TorchTPU finishes assessment by `2027-03-31`) on pinned vLLM `v0.32.0+`. For broader architecture guidance across your agent ecosystem, revisit our [Architecture Reading Map](/reading-map/) or book an infrastructure review via [Engineering Advisory & Consulting](/hire/).

---

## 7. Frequently Asked Questions (FAQ)

{{< faq q="What replaces sgl-model-gateway in SGLang v1.0.0?" >}}
SGLang v1.0.0 officially removes the legacy Python sgl-model-gateway and replaces it with sgl-router (v0.1.0), written natively in Rust. sgl-router approximates each worker's RadixAttention prefix tree in memory, performs cache-aware load balancing across replicas, coordinates disaggregated prefill-decode worker pools, and includes a lightweight mini-LB mode for debugging.
{{< /faq >}}

{{< faq q="How does --admin-api-key harden SGLang 1.0 compared to standard --api-key authentication?" >}}
In SGLang 1.0, --api-key authenticates standard LLM inference routes such as chat completions, while --admin-api-key (or SGLANG_ADMIN_API_KEY) isolates privileged operational endpoints including /flush_cache, POST /workers worker registration, routing table mutations, and live LoRA or weight updates. Requests hitting admin routes with only a standard inference bearer token immediately receive HTTP 403 Forbidden.
{{< /faq >}}

{{< faq q="When should teams still choose vLLM v0.32/v0.33 over SGLang 1.0?" >}}
Teams should prioritize vLLM v0.32.0 or v0.33rc when operating heterogeneous accelerator fleets (such as AMD, Intel Gaudi, or Google Cloud TPU integrations), serving hundreds of dynamic multi-LoRA adapters concurrently, or requiring drop-in Anthropic Messages API compatibility alongside broad Kubernetes PagedAttention tooling. SGLang 1.0 leads when deep multi-turn agent loops depend heavily on fleet-wide RadixAttention prefix reuse and disaggregated prefill-decode throughput.
{{< /faq >}}

{{< faq q="Why do legacy SGLang v0.5 Helm manifests fail on SGLang 1.0 upgrade?" >}}
SGLang 1.0 enforces strict startup and runtime configuration contracts with zero silent overrides. Deprecated CLI flags, legacy environment variables from v0.5, and unsupported parameter combinations now cause immediate process startup failure or return HTTP 4xx errors instead of logging a warning and continuing. Staging dry-runs against the v1.0.0 image catch these removed flags prior to rollout.
{{< /faq >}}

---

## 8. Primary Sources & Verification Record

- **SGLang v1.0.0 Release Notes & Migration Guide (Dec 4, 2026)**: [LMSYS / SGLang Official Documentation & GitHub Releases](https://github.com/sgl-project/sglang/releases)
- **Rust `sgl-router` Cache-Aware & PD Disaggregation Design**: [LMSYS `sgl-router` Architecture & Admin Auth Spec](https://lmsys.org/)
- **vLLM PagedAttention, v0.32/v0.33 & Multi-Accelerator Ecosystem**: [vLLM Project Documentation](https://docs.vllm.ai/)
- **TorchTPU Serving Execution Paths for vLLM & SGLang**: [Google Cloud / OpenXLA TorchTPU Technical Overview](https://cloud.google.com/tpu)
