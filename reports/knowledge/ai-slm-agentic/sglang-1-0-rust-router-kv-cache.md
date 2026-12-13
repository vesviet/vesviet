# SGLang v1.0.0 Rust `sgl-router` & Disaggregated Serving vs vLLM

> **Domain:** AI, SLM & Agentic Systems | **Complexity:** Level 5/5 | **Status:** 2027 Production SOTA  
> **Key Anchors:** `sgl-router v0.1.0 (Rust)`, `RadixAttention Fleet Routing`, `PD Disaggregation`, `--admin-api-key`

---

## 1. Problem Statement & Operational Context
Multi-turn AI agent loops repeat 70–85% of system prompt, MCP schema, and repository prefix tokens across turns. Legacy Python proxies (`sgl-model-gateway`) hit GIL contention under high SSE fan-out and round-robin balancing scattered consecutive agent turns across disjoint GPUs, triggering redundant prefill computation and permissive flag misconfigurations.

## 2. Core Architectural Invariants (`SGLang 1.0 GA`, Dec 4, 2026)
1. **Rust Control & Cache-Aware Proxy Plane (`sgl-router v0.1.0`)**: Replaces `sgl-model-gateway`; maintains approximate mirrors of active worker RadixAttention prefix trees and scores routes by overlapping prefix depth against queue depth (`cache-threshold`, `balance-rel-threshold`).
2. **Prefill-Decode (PD) Disaggregation Orchestration**: Separates compute-bound prompt ingestion from HBM-bandwidth-bound autoregressive decoding (`--pd-disaggregation`), raising throughput/GPU up to 59% on DeepSeek-V4.1-Flash while preventing prefill spikes from causing decode TPOT jitter.
3. **Privilege Boundary (`--admin-api-key`)**: `/flush_cache`, `POST /workers`, and live LoRA/weight updates require `SGLANG_ADMIN_API_KEY`; standard inference tokens (`--api-key`) receive `HTTP 403 Forbidden`.
4. **Fail-Fast Config Validation**: Deprecated `v0.5` flags and unhonored options immediately halt startup or return `4xx` instead of silent overrides.

## 3. Selection Matrix (`SGLang 1.0` vs `vLLM v0.32/v0.33rc`)

| Dimension | SGLang v1.0.0 (`sgl-router`) | vLLM (`v0.32.0` / `v0.33.0rc3`) | Selection Rule |
| :--- | :--- | :--- | :--- |
| **KV Strategy** | Fleet-synced RadixAttention trie | PagedAttention block tables | SGLang for deep agent shared prefixes |
| **Proxy Layer** | Native Rust `sgl-router v0.1.0` | Envoy / K8s Gateway / Go Proxy | Both enforce tenant prefix partitioning |
| **Hardware & LoRA** | CUDA FP8 + TorchTPU | Broadest (AMD, Gaudi, TPU) + Multi-LoRA + Anthropic API | vLLM for heterogeneous fleets & dense LoRA |
| **Ring Status** | `Trial` (`sgl-router` PD) / `Adopt` (Admin Split) | `Adopt` (Multi-LoRA / Heterogeneous) | Assess TorchTPU until `2027-03-31` |

## 4. Agent Retrieval Guidance
- **Apply When:** Designing LLM serving clusters for multi-turn AI agents, migrating from SGLang `v0.5.x`, or choosing between SGLang 1.0 and vLLM `v0.32+`.
- **Related Articles:** `/radar/2026-12/radar-2026-12-04-sglang-1-0-rust-router-vs-vllm/`, `/radar/2026-09/disaggregated-prefill-decode/`.
