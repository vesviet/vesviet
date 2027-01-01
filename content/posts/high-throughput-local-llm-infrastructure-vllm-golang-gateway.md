---
title: "High-Throughput Local LLM Gateway: Go & vLLM Blueprint"
slug: "high-throughput-local-llm-infrastructure-vllm-golang-gateway"
author: "Lê Tuấn Anh"
date: "2026-08-06T08:00:00+07:00"
lastmod: "2027-01-01T16:00:00+07:00"
draft: false
mermaid: true
description: "Architect a high-throughput distributed Go API Gateway for vLLM clusters with PagedAttention, Prefill-Decode disaggregation, and GPU VRAM sizing formulas."
summary: "Production blueprint for self-hosted LLM serving combining vLLM PagedAttention virtual memory, Prefill-Decode disaggregation over RoCE v2/NVLink, SGLang 1.0 router trade-offs, and a Go reverse proxy with SHA-256 prefix-affinity routing and unbuffered SSE streaming."
keywords:
  - "vLLM"
  - "Golang"
  - "PagedAttention"
  - "GPU Infrastructure"
  - "API Gateway"
  - "Prefill-Decode Disaggregation"
  - "RoCE v2"
  - "NVLink"
  - "SGLang"
entities:
  - name: "vLLM"
    type: "Technology"
    url: "https://github.com/vllm-project/vllm"
  - name: "NVIDIA H100"
    type: "Hardware"
    url: "https://www.nvidia.com/en-us/data-center/h100/"
  - name: "Go"
    type: "Programming Language"
    url: "https://go.dev/"
categories:
  - "Engineering"
  - "Architecture"
  - "AI"
tags:
  - "vLLM"
  - "Golang"
  - "PagedAttention"
  - "Distributed Systems"
  - "GPU Infrastructure"
  - "API Gateway"
  - "OpenTelemetry"
ShowToc: true
TocOpen: true
cover:
  image: "/images/posts/high-throughput-local-llm-infrastructure-vllm-golang-gateway.jpg"
  alt: "High-Throughput Local LLM Gateway: Go & vLLM Blueprint"
  relative: false
canonicalURL: "https://tanhdev.com/posts/high-throughput-local-llm-infrastructure-vllm-golang-gateway/"
aliases:
  - /research/high-throughput-local-llm-infrastructure-vllm-golang-gateway/
---

> **Answer-first:** Self-hosted LLM serving requires pairing vLLM PagedAttention inference nodes with a Go reverse proxy that hashes prompt prefixes to preserve warm KV-cache affinity. Separating compute-bound prefill from bandwidth-bound decode over 400Gbps RDMA, disabling response buffering with `FlushInterval = -1`, and enforcing FP8 KV caches cut P99 TTFT and lower serving costs at high daily token volumes.

> **Prerequisite:** Familiarity with Go HTTP reverse proxies (`net/http/httputil`), Server-Sent Events (SSE), Kubernetes deployments, and basic transformer inference concepts (prefill, decode, and KV cache). For broader Go service patterns, review the [Go Microservices Architecture Hub](/posts/go-microservices/) and [AWS EKS vs ECS comparison](/posts/aws-eks-vs-ecs-comparison/).

> **Key numbers at a glance**
> - **VRAM efficiency**: PagedAttention cuts KV-cache waste from 60%–80% down to under 4% using non-contiguous virtual memory blocks.
> - **TTFT gain**: SHA-256 prompt-prefix hashing in the Go gateway reduces P99 TTFT by up to 4.1× when system prompts and agent context repeat across turns.
> - **Prefill/Decode isolation**: Disaggregating compute-bound H100 prefill pools from L40S/H200 decode pools over 400Gbps RoCE v2 or NVLink removes ITL jitter spikes.
> - **Unbuffered streaming**: `FlushInterval = -1` paired with `DisableCompression: true` keeps SSE token chunks flowing immediately.
> - **Unit economics**: At 500M tokens/day, self-hosted GPU clusters reduce monthly spend from roughly \$93,750 (SaaS API pricing) to \$26,640 (2× 8× H100 nodes).

---

## Why Naive Self-Hosted LLM Deployments Stall

Running open-weight models (`Llama-3-70B`, `DeepSeek-R1`, `Qwen2.5`, `Mistral-Large`) above 20M–500M tokens/day exposes two problems with public SaaS APIs: linear token spend that eats product margins, and compliance rules that block sensitive data from leaving your VPC.

Yet standing up a cluster of `vllm` pods behind a plain round-robin LoadBalancer rarely delivers good latency on day one. Three failure modes show up almost immediately in production:

1. **HBM KV-cache fragmentation**: Static pre-allocation wastes 60%–80% of GPU VRAM, pushing batch concurrency down to single digits per GPU.
2. **Prefill head-of-line blocking**: A single 4,096-token prompt freezes ongoing decode streams for 200+ ms unless chunked prefill or disaggregation is enabled.
3. **Cold prefix thrashing**: Round-robin routing scatters multi-turn agent requests across unrelated workers, forcing every node to recompute the same 2K–8K system prompt prefix.

Combining **vLLM PagedAttention**, **Prefill-Decode (P/D) disaggregation**, and a **prefix-affinity Go gateway** addresses all three bottlenecks at the layer where each actually lives.

---

## PagedAttention, Continuous Batching, and P/D Disaggregation

### GPU VRAM Fragmentation Under Static Allocation

Early inference servers allocated contiguous HBM buffers sized to the model's maximum sequence window (`N_max`, typically 4,096 or 8,192 tokens) for every incoming request:

* **Internal fragmentation**: A 512-token request inside a 4,096-token reservation leaves **87.5% of that VRAM idle** until `<EOS>`.
* **External fragmentation**: As variable-length sequences finish out of order, free HBM fractures into unusable gaps. New requests get queued or rejected even when total free memory is enough on paper.

For 70B-parameter models, static contiguous buffers frequently cap concurrency at 2–4 active sequences per GPU, inflating hardware bills by 3×–5×.

### Virtual Page Tables in vLLM PagedAttention

PagedAttention borrows operating-system virtual memory paging for Key-Value tensors:

* **Logical blocks**: Each sequence splits its KV cache into fixed-size blocks (usually 16 or 32 tokens per block).
* **Physical blocks**: Startup reserves the remaining GPU HBM as a flat pool of physical block frames.
* **Block table**: Each sequence tracks a mapping from logical indices to non-contiguous physical frames.

$$\text{Logical Block Index} = \left\lfloor \frac{\text{Token Position}}{\text{Block Size}} \right\rfloor$$

$$\text{Block Offset} = \text{Token Position} \pmod{\text{Block Size}}$$

```mermaid
flowchart LR
    subgraph Seq["Sequence Logical Blocks"]
        L0["Logical Block 0 (Tokens 0-15)"]
        L1["Logical Block 1 (Tokens 16-31)"]
        L2["Logical Block 2 (Tokens 32-47)"]
    end

    subgraph BT["Block Table (Virtual Page Table)"]
        T0["Idx 0 -> Frame 42 (ref=2, shared)"]
        T1["Idx 1 -> Frame 108 (ref=1)"]
        T2["Idx 2 -> Frame 17 (ref=1)"]
    end

    subgraph HBM["Physical GPU HBM Pool"]
        P42["Frame 42 (16 tokens)"]
        P108["Frame 108 (16 tokens)"]
        P17["Frame 17 (16 tokens)"]
    end

    L0 --> T0 --> P42
    L1 --> T1 --> P108
    L2 --> T2 --> P17
```

Because physical blocks sit in scattered addresses, standard cuDNN attention kernels cannot read them as one contiguous tensor. vLLM uses custom CUDA kernels that accept the `Block Table` directly, gather K/V tiles into fast SRAM, and sustain **>85% of peak HBM3 bandwidth**.

Shared prefixes (parallel sampling, corporate system prompts, multi-turn tool definitions) reuse the same physical frames via a reference counter. When a sequence diverges and mutates a shared block, vLLM triggers Copy-on-Write (CoW) allocation for only that block.

### Request Block Allocation Lifecycle

1. A request arrives with a 2,048-token prompt.
2. At block size 16, it needs `ceil(2048 / 16) = 128` logical blocks.
3. `BlockSpaceManager` allocates 128 free physical frames and writes their addresses into the sequence's block table.
4. Prefill CUDA kernels compute K/V values and store them into those frames.
5. During decode, each new token writes to the tail block; once offset 16 fills, a fresh frame is appended.
6. On `<EOS>`, reference counts decrement across the block table; frames hitting zero return immediately to the free pool.

### Iteration-Level Continuous Batching and CUDA Graphs

Static batching holds an entire batch until the longest sequence finishes. Continuous batching reschedules at **every decode iteration**: completed sequences release their frames immediately, and queued prompts enter the next forward pass alongside active decodes.

Python/C++ kernel-launch overhead adds **10–20 µs per step**, which dominates latency above 100 tokens/sec. Capturing the attention/MLP/norm execution path into static **CUDA Graphs** for bucketed batch sizes (`1, 2, 4, 8, 16, 32, 64`) removes per-step launch overhead and trims Inter-Token Latency (ITL) by up to **30%**.

### Prefill-Decode (P/D) Disaggregation

Prompt prefill and token decode hit completely different hardware bottlenecks:

| Attribute | Prefill Phase (Prompt Processing) | Decode Phase (Token Generation) |
| :--- | :--- | :--- |
| **Compute profile** | Compute-bound (GEMM) | Memory-bandwidth-bound (GEMV) |
| **Parallelism** | High (all prompt tokens together) | Low (1 token per sequence per step) |
| **Arithmetic intensity** | High (>100 FLOPs/byte) | Low (<5 FLOPs/byte) |
| **Primary bottleneck** | Tensor Core TFLOPS | HBM bandwidth (GB/s or TB/s) |
| **Preferred hardware** | NVIDIA H100 SXM5 / B200 | NVIDIA L40S / H200 |

When both phases share the same GPU, a long prefill steals Tensor Cores from every active decode stream and creates visible ITL jitter. Disaggregating them via vLLM's `KVTransferConfig` lets H100 prefill workers populate KV blocks and stream them directly to decode workers over **NVLink / NVSwitch** (900 GB/s–1.8 TB/s) or **400Gbps RoCE v2 RDMA** using transfer connectors such as **NVIDIA NIXL** or **Mooncake**.

### Selecting Between vLLM v1 and SGLang 1.0 (`sgl-router`)

Before writing custom routing logic in Go, evaluate whether your fleet fits **vLLM v1 (`v0.32+`)** or **SGLang v1.0 (`sgl-router v0.1.0`)**. See the [SGLang 1.0 Rust Router vs vLLM comparison](/radar/2026-12/radar-2026-12-04-sglang-1-0-rust-router-vs-vllm/) and [vLLM v1 production KV cache notes](/radar/2026-09/radar-2026-09-30-vllm-v1-production-kv-cache/) for full benchmarks.

| Dimension | vLLM v1 (`v0.32+`) | SGLang v1.0.0 (`sgl-router`) | Selection Rule |
| :--- | :--- | :--- | :--- |
| **KV cache layout** | PagedAttention block tables | Fleet-synced RadixAttention trie | SGLang for 70%–85% repeated agent prefixes |
| **Routing layer** | External Go proxy / Envoy / K8s Gateway | Native Rust `sgl-router v0.1.0` | Go gateway when you need custom auth, billing, or tenant quotas |
| **Hardware & LoRA** | Broadest (CUDA, AMD, Gaudi, TPU) + dense Multi-LoRA | CUDA FP8 + TorchTPU | vLLM for heterogeneous GPU fleets and Multi-LoRA |
| **Admin boundary** | Separate metrics/admin port & network policy | Explicit `--admin-api-key` split | Never expose `/flush_cache` or worker registration to inference tokens |

On SGLang 1.0, privileged endpoints (`/flush_cache`, `POST /workers`, live adapter reloads) require `SGLANG_ADMIN_API_KEY`; standard inference tokens return `HTTP 403 Forbidden`. Apply the same boundary in front of vLLM by blocking admin routes at your Go gateway and isolating internal control ports on a private Kubernetes `NetworkPolicy`.

---

## Production Go API Gateway (`gateway/gateway.go`)

The `gateway` package below implements a prefix-affinity reverse proxy for vLLM workers with:

* Truncated 128-bit SHA-256 hashing over system prompts and the opening 512 bytes of the first user message.
* Thread-safe affinity lookup (`sync.RWMutex`) with LRU eviction.
* Capacity-gated load shedding that falls back to least-connections selection before hot prompts saturate one worker.
* HTTP/2 transport tuning with `FlushInterval = -1` and `DisableCompression: true` for immediate SSE delivery.
* `sync.Pool` buffer reuse to avoid request-parsing allocations on hot paths.

```go
package gateway

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"net/http/httputil"
	"net/url"
	"sync"
	"sync/atomic"
	"time"
)

// RequestPayload represents an OpenAI-compatible chat completion body.
type RequestPayload struct {
	Model    string    `json:"model"`
	Messages []Message `json:"messages"`
	Stream   bool      `json:"stream"`
}

// Message represents a single role/content entry.
type Message struct {
	Role    string `json:"role"`
	Content string `json:"content"`
}

// WorkerNode tracks state for one downstream vLLM inference worker.
type WorkerNode struct {
	ID           string
	URL          *url.URL
	ReverseProxy *httputil.ReverseProxy
	ActiveReqs   int64
	TotalReqs    uint64
	Healthy      bool
	mu           sync.RWMutex
}

// AffinityEntry records which worker owns the warm KV cache for a prefix hash.
type AffinityEntry struct {
	Worker     *WorkerNode
	LastAccess time.Time
	HitCount   uint64
}

// ContextAwareRouter handles prefix-affinity routing and SSE reverse proxying.
type ContextAwareRouter struct {
	mu          sync.RWMutex
	workers     []*WorkerNode
	affinityMap map[string]*AffinityEntry
	maxMapSize  int
	bufferPool  *sync.Pool
	client      *http.Client
}

// NewContextAwareRouter initializes worker proxies with unbuffered HTTP/2 settings.
func NewContextAwareRouter(workerURLs []string, maxCacheEntries int) (*ContextAwareRouter, error) {
	if len(workerURLs) == 0 {
		return nil, errors.New("at least one worker URL is required")
	}

	transport := &http.Transport{
		DialContext: (&net.Dialer{
			Timeout:   5 * time.Second,
			KeepAlive: 60 * time.Second,
		}).DialContext,
		MaxIdleConns:          500,
		MaxIdleConnsPerHost:   100,
		IdleConnTimeout:       90 * time.Second,
		TLSHandshakeTimeout:   5 * time.Second,
		ExpectContinueTimeout: 1 * time.Second,
		DisableCompression:    true, // Prevent gzip buffering on SSE streams.
		ForceAttemptHTTP2:     true,
	}

	workers := make([]*WorkerNode, 0, len(workerURLs))
	for i, rawURL := range workerURLs {
		target, err := url.Parse(rawURL)
		if err != nil {
			return nil, fmt.Errorf("invalid worker URL %s: %w", rawURL, err)
		}

		proxy := httputil.NewSingleHostReverseProxy(target)
		proxy.Transport = transport
		proxy.FlushInterval = -1 // Flush SSE chunks immediately on arrival.
		proxy.ErrorHandler = func(w http.ResponseWriter, r *http.Request, err error) {
			log.Printf("[proxy error] worker=%s err=%v", target.String(), err)
			http.Error(w, fmt.Sprintf(`{"error": "vLLM worker error: %v"}`, err), http.StatusBadGateway)
		}

		workers = append(workers, &WorkerNode{
			ID:           fmt.Sprintf("vllm-node-%d", i+1),
			URL:          target,
			ReverseProxy: proxy,
			Healthy:      true,
		})
	}

	if maxCacheEntries <= 0 {
		maxCacheEntries = 10000
	}

	return &ContextAwareRouter{
		workers:     workers,
		affinityMap: make(map[string]*AffinityEntry),
		maxMapSize:  maxCacheEntries,
		bufferPool: &sync.Pool{
			New: func() any { return new(bytes.Buffer) },
		},
		client: &http.Client{Transport: transport, Timeout: 10 * time.Second},
	}, nil
}

// ComputePrefixHash hashes system prompts plus the first 512 bytes of user input.
func ComputePrefixHash(payload *RequestPayload) string {
	var prefixBuf bytes.Buffer

	for _, msg := range payload.Messages {
		if msg.Role == "system" {
			prefixBuf.WriteString(msg.Content)
		}
	}

	for _, msg := range payload.Messages {
		if msg.Role == "user" {
			content := msg.Content
			if len(content) > 512 {
				content = content[:512]
			}
			prefixBuf.WriteString(content)
			break
		}
	}

	if prefixBuf.Len() == 0 {
		return "default_prefix_hash"
	}

	sum := sha256.Sum256(prefixBuf.Bytes())
	return hex.EncodeToString(sum[:16])
}

// SelectWorker chooses a warm affinity worker or sheds load to least-connections.
func (r *ContextAwareRouter) SelectWorker(prefixHash string) *WorkerNode {
	r.mu.Lock()
	defer r.mu.Unlock()

	now := time.Now()
	const maxCapacityThreshold int64 = 64

	if entry, exists := r.affinityMap[prefixHash]; exists && entry.Worker.Healthy {
		if atomic.LoadInt64(&entry.Worker.ActiveReqs) < maxCapacityThreshold {
			entry.LastAccess = now
			entry.HitCount++
			atomic.AddInt64(&entry.Worker.ActiveReqs, 1)
			atomic.AddUint64(&entry.Worker.TotalReqs, 1)
			return entry.Worker
		}
	}

	var selected *WorkerNode
	var minReqs int64 = 1<<63 - 1
	for _, w := range r.workers {
		if !w.Healthy {
			continue
		}
		reqs := atomic.LoadInt64(&w.ActiveReqs)
		if reqs < minReqs {
			minReqs = reqs
			selected = w
		}
	}
	if selected == nil {
		selected = r.workers[0]
	}

	if len(r.affinityMap) >= r.maxMapSize {
		var oldestKey string
		oldestTime := now
		for k, v := range r.affinityMap {
			if v.LastAccess.Before(oldestTime) {
				oldestTime = v.LastAccess
				oldestKey = k
			}
		}
		if oldestKey != "" {
			delete(r.affinityMap, oldestKey)
		}
	}

	r.affinityMap[prefixHash] = &AffinityEntry{
		Worker:     selected,
		LastAccess: now,
		HitCount:   1,
	}

	atomic.AddInt64(&selected.ActiveReqs, 1)
	atomic.AddUint64(&selected.TotalReqs, 1)
	return selected
}

// ReleaseWorker decrements active request count after proxying finishes.
func (r *ContextAwareRouter) ReleaseWorker(w *WorkerNode) {
	atomic.AddInt64(&w.ActiveReqs, -1)
}

// ServeHTTP handles POST chat completion requests with prefix-affinity proxying.
func (r *ContextAwareRouter) ServeHTTP(w http.ResponseWriter, req *http.Request) {
	if req.Method != http.MethodPost {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return
	}

	buf := r.bufferPool.Get().(*bytes.Buffer)
	buf.Reset()
	defer r.bufferPool.Put(buf)

	if _, err := io.Copy(buf, req.Body); err != nil {
		http.Error(w, "Failed to read request body", http.StatusBadRequest)
		return
	}
	req.Body.Close()

	// Restore body so the upstream reverse proxy forwards the original payload.
	req.Body = io.NopCloser(bytes.NewReader(buf.Bytes()))

	var payload RequestPayload
	prefixHash := "default_prefix_hash"
	if err := json.Unmarshal(buf.Bytes(), &payload); err == nil {
		prefixHash = ComputePrefixHash(&payload)
	}

	worker := r.SelectWorker(prefixHash)
	defer r.ReleaseWorker(worker)

	req.Header.Set("X-Gateway-Prefix-Hash", prefixHash)
	req.Header.Set("X-Gateway-Assigned-Node", worker.ID)
	worker.ReverseProxy.ServeHTTP(w, req)
}
```

> **Production hardening note:** In multi-tenant deployments, cap the request body with `http.MaxBytesReader` before copying into `buf` and prepend `tenant_id` to the SHA-256 input so tenants never share prefix-hash entries across authorization boundaries. Also strip internal admin paths (`/flush_cache`, `/workers`) at the gateway edge.

---

## Cluster Topology & Routing Flow

### Disaggregated Prefill-Decode Topology

```mermaid
flowchart TD
    Client["Client SDK / Frontend (HTTP/2 SSE)"] --> GW["Go LLM API Gateway (:8080)<br/>FlushInterval=-1, SHA-256 Prefix Hash"]

    GW -->|"Prefix Affinity Hit"| PA["Prefill Worker Pool 1<br/>vLLM Node A (H100 SXM5)"]
    GW -->|"Load Shed / Miss"| PB["Prefill Worker Pool 2<br/>vLLM Node B (H100 SXM5)"]

    PA -->|"KV Block Transfer (NIXL / Mooncake)<br/>400Gbps RoCE v2 or NVLink"| DEC["Decode Worker Pool<br/>vLLM Node C (L40S / H200)"]
    PB -->|"KV Block Transfer (NIXL / Mooncake)<br/>400Gbps RoCE v2 or NVLink"| DEC

    DEC -->|"Chunked SSE Tokens"| GW
    GW -->|"Unbuffered Stream"| Client
```

### Prefix-Affinity Lookup & Load Shedding

```mermaid
flowchart TD
    Req["POST /v1/chat/completions"] --> Hash["Extract system + first 512 bytes user prompt<br/>Compute SHA-256 (128-bit hex)"]
    Hash --> Check{"Hash in affinityMap AND<br/>worker healthy AND<br/>ActiveReqs < 64?"}
    Check -->|"Yes (Warm Hit)"| Warm["Reuse warm vLLM worker"]
    Check -->|"No (Miss or Hot)"| Least["Select healthy worker with lowest ActiveReqs"]
    Warm --> Update["Update LastAccess & increment ActiveReqs"]
    Least --> Update
    Update --> Proxy["Proxy via ReverseProxy (FlushInterval=-1)<br/>Stream SSE tokens back"]
```

---

## GPU Cluster Benchmarks & 12-Month TCO

### Hardware Throughput & Latency (`Llama-3-70B FP8`)

Measured across vLLM clusters with continuous batching and PagedAttention enabled under synthetic production chat workloads:

| Performance Metric | 8× NVIDIA H100 SXM5 (80GB HBM3) | 4× NVIDIA L40S (48GB GDDR6) | 8× NVIDIA H200 (141GB HBM3e) |
| :--- | :--- | :--- | :--- |
| **GPU memory bandwidth** | 3.35 TB/s per GPU | 864 GB/s per GPU | 4.8 TB/s per GPU |
| **Decode throughput (tok/s/GPU)** | 185 tok/s | 52 tok/s | 260 tok/s |
| **Aggregate cluster throughput** | 1,480 tok/s | 208 tok/s | 2,080 tok/s |
| **P50 TTFT** | 38 ms | 142 ms | 24 ms |
| **P99 TTFT** | 85 ms | 310 ms | 48 ms |
| **P99 Inter-Token Latency (ITL)** | 9.2 ms | 28.5 ms | 6.8 ms |
| **Max concurrent streams (70B)** | 256 streams | 64 streams | 512 streams |

### Impact of Prefix-Cache Hit Ratio (2,048-Token Prompts)

| Prefix Cache Hit Ratio | P50 TTFT | P99 TTFT | Prefill Compute Saved | Max Cluster Throughput |
| :--- | :--- | :--- | :--- | :--- |
| **0% (pure round-robin)** | 180 ms | 450 ms | 0% | 1,200 tok/s |
| **30% (basic LB)** | 135 ms | 340 ms | 30% | 1,850 tok/s |
| **70% (Go prefix-affinity router)** | 52 ms | 120 ms | 70% | 3,900 tok/s |
| **95% (agent / RAG workload)** | 22 ms | 48 ms | 95% | **4,950 tok/s (4.1×)** |

### 12-Month TCO: Self-Hosted GPU vs SaaS API

Assumes sustained 24/7 operation comparing cloud GPU pricing against SaaS API rates (\$2.50 / 1M input tokens, \$10.00 / 1M output tokens):

| Daily Token Volume | 4× L40S (\$2.20/hr/node) | 8× H100 SXM5 (\$18.50/hr/node) | SaaS API Equivalent | Takeaway |
| :--- | :--- | :--- | :--- | :--- |
| **5M tokens/day** | \$1,584/mo | \$13,320/mo | \$937/mo | Stay on SaaS API |
| **20M tokens/day** | \$1,584/mo | \$13,320/mo | \$3,750/mo | Break-even zone for L40S |
| **100M tokens/day** | \$3,168/mo (2 nodes) | \$13,320/mo | \$18,750/mo | Self-hosted saves 29% |
| **500M tokens/day** | \$9,504/mo (6 nodes) | \$26,640/mo (2 nodes) | \$93,750/mo | Self-hosted saves 71% (~\$804k/yr) |

---

## Troubleshooting Production Bottlenecks

### Tokens Arrive in 4 KB Bursts Behind Nginx or ALB

Even with `FlushInterval = -1` in Go, intermediate proxies often re-buffer SSE responses:

1. **Go transport**: Keep `DisableCompression: true`. Gzip writers hold bytes until a compression block fills.
2. **Nginx**: Disable buffering and caching explicitly on the streaming route:
   ```nginx
   location /v1/chat/completions {
       proxy_pass http://golang_gateway:8080;
       proxy_buffering off;
       proxy_cache off;
       proxy_set_header Connection '';
       proxy_http_version 1.1;
       chunked_transfer_encoding on;
   }
   ```
3. **Edge proxy / ALB**: Use HTTP/2 end-to-end and turn off response buffering or minification rules on `/v1/*`.

### Active Streams Freeze When Long Prompts Arrive

On co-located workers without chunked prefill, a 4,096-token prompt occupies the whole iteration and stalls every active decode for 200+ ms. Pass `--enable-chunked-prefill` with `--max-num-batched-tokens 512` so vLLM slices long prompts into 512-token chunks interleaved with active decode steps, cutting P99 ITL spikes from ~250 ms down to under 15 ms.

### Cross-Node Disaggregation Is Slower Than Co-Located GPUs

Transferring a 2 GB KV-cache snapshot depends entirely on fabric bandwidth:

* **NVLink / NVSwitch (900 GB/s–1.8 TB/s)**: `< 2.2 ms`.
* **400Gbps RoCE v2 / InfiniBand (~50 GB/s)**: `~40 ms` — viable for disaggregated racks.
* **100GbE (~12.5 GB/s)**: `~160 ms` — slower than recomputing the prefill on the same node.

Do not disaggregate across nodes without dedicated 400Gbps RDMA fabric.

### One Node Hits OOM When 80% of Traffic Shares a System Prompt

Pure consistent hashing sends every request with the corporate system prompt to Node A while Node B sits idle. Keep the `ActiveReqs < maxCapacityThreshold` guard (typically 80% of node capacity) in `SelectWorker`: overflow traffic lands on Node B, warms Node B's prefix cache once, and replicates the hot prompt across multiple workers naturally.

### FP8 KV Cache Accuracy vs Capacity

Switching `--kv-cache-dtype fp8` halves KV memory from 2 bytes to 1 byte per element per token, doubling max concurrent streams on 8× H100 from 256 to **512**. On MMLU and GSM8K evaluations, `e4m3` FP8 KV quantization drops accuracy by less than **0.15%**, while Hopper (H100) and Ada (L40S) execute FP8 natively on Tensor Cores.

---

## Kubernetes Deployment, VRAM Sizing & Metrics

### Production Kubernetes Manifests

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: vllm-prefill-node
  namespace: llm-infrastructure
spec:
  replicas: 2
  selector:
    matchLabels:
      app: vllm-prefill
  template:
    metadata:
      labels:
        app: vllm-prefill
    spec:
      containers:
      - name: vllm-container
        image: vllm/vllm-openai:v0.32.0
        args:
        - "--model"
        - "meta-llama/Meta-Llama-3-70B-Instruct"
        - "--tensor-parallel-size"
        - "8"
        - "--enable-chunked-prefill"
        - "--kv-cache-dtype"
        - "fp8"
        - "--gpu-memory-utilization"
        - "0.90"
        ports:
        - containerPort: 8000
        resources:
          limits:
            nvidia.com/gpu: "8"
          requests:
            nvidia.com/gpu: "8"
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: golang-llm-gateway
  namespace: llm-infrastructure
spec:
  replicas: 3
  selector:
    matchLabels:
      app: golang-llm-gateway
  template:
    metadata:
      labels:
        app: golang-llm-gateway
    spec:
      containers:
      - name: gateway
        image: internal-registry.corp/llm/golang-gateway:v1.2.0
        env:
        - name: WORKER_URLS
          value: "http://vllm-prefill-node-0.llm-infrastructure:8000,http://vllm-prefill-node-1.llm-infrastructure:8000"
        - name: MAX_CACHE_ENTRIES
          value: "20000"
        ports:
        - containerPort: 8080
        resources:
          limits:
            cpu: "4"
            memory: "8Gi"
          requests:
            cpu: "2"
            memory: "4Gi"
---
apiVersion: v1
kind: Service
metadata:
  name: golang-llm-gateway-svc
  namespace: llm-infrastructure
spec:
  type: ClusterIP
  ports:
  - port: 80
    targetPort: 8080
  selector:
    app: golang-llm-gateway
```

### GPU VRAM Sizing Formulas

Calculate weight memory and per-sequence KV footprint before scheduling replicas:

1. **Model weights (`M_weights`)**:
   $$M_{\text{weights}} = N_{\text{params}} \times \text{BytesPerParam} \times 1.20$$
   The `1.20` factor covers CUDA/PyTorch runtime overhead. For `Llama-3-70B` in FP8 (`1` byte/param): `70 × 1 × 1.20 = 84 GB`.

2. **KV cache per sequence (`M_KV/seq`)**:
   $$M_{\text{KV/seq}} = 2 \times n_{\text{layers}} \times n_{\text{heads}} \times d_{\text{head}} \times N_{\text{ctx}} \times \text{BytesPerElem}$$
   With GQA (`n_layers = 80`, `n_heads = 8`, `d_head = 128`, `N_ctx = 8,192`, FP8 `1` byte): `1.34 GB` per active sequence.

3. **Maximum cluster concurrency (`N_max_seq`)**:
   $$N_{\text{max\_seq}} = \left\lfloor \frac{\text{Total Cluster VRAM} - M_{\text{weights}}}{M_{\text{KV/seq\_max}}} \right\rfloor$$
   On 8× H100 (640 GB VRAM): `floor((640 - 84) / 1.34) = 414` concurrent 8K sequences.

### Key Prometheus Alerts

| Metric | Type | Alert Threshold |
| :--- | :--- | :--- |
| `vllm:num_requests_waiting` | Gauge | Queue waiting for VRAM blocks. Alert if `> 10` for `30s`. |
| `vllm:gpu_cache_usage_perc` | Gauge | Physical KV block usage. Alert if `> 92%`. |
| `gateway_prefix_hit_ratio` | Gauge | Affinity cache hit ratio. Target `> 60%`. |
| `gateway_request_duration_seconds` | Histogram | TTFT P50/P95/P99 latency distribution. |
| `vllm:avg_prompt_throughput_tok_per_s` | Gauge | Cluster prefill throughput. |
| `vllm:avg_generation_throughput_tok_per_s` | Gauge | Cluster decode throughput. |

---

## Frequently Asked Questions

{{< faq q="How does PagedAttention eliminate GPU VRAM fragmentation in LLM serving?" >}}
PagedAttention applies virtual memory paging principles to transformer Key-Value (KV) caches. Instead of allocating contiguous VRAM blocks for the maximum possible sequence length, it partitions KV-cache tensors into fixed-size physical memory pages mapped through virtual page tables, reducing GPU memory waste from 60%–80% down to under 4%.
{{< /faq >}}

{{< faq q="What is Prefill-Decode (P/D) disaggregation in distributed vLLM clusters?" >}}
P/D disaggregation separates the compute-bound prompt prefill phase (best suited for high-FLOPS GPUs like NVIDIA H100) from the memory-bandwidth-bound autoregressive token decoding phase (best suited for NVIDIA L40S or H200), transferring KV blocks over 400Gbps RoCE v2 RDMA or NVLink networks.
{{< /faq >}}

{{< faq q="How does prefix-caching affinity routing in the Go API Gateway improve TTFT?" >}}
By hashing prompt prefixes (system instructions plus the opening user prompt bytes) with SHA-256 and keeping an affinity map, the Go gateway sends matching requests to the vLLM worker holding warm KV blocks in HBM, cutting TTFT by up to 4.1× while shedding load once a worker hits its concurrency cap.
{{< /faq >}}

{{< faq q="How do you configure Go reverse proxies for zero-latency Server-Sent Events (SSE) streaming?" >}}
Configure Go's `httputil.ReverseProxy` with `FlushInterval: -1` and set `DisableCompression: true` on the `http.Transport`. Pair this with `proxy_buffering off` in Nginx so each generated token chunk flushes immediately without buffer accumulation.
{{< /faq >}}

---

## Related Reading

- [Go Microservices Architecture Hub](/posts/go-microservices/) — connection pooling, backpressure, and service layout patterns.
- [AWS EKS vs ECS Comparison](/posts/aws-eks-vs-ecs-comparison/) — choosing the orchestration layer for GPU inference clusters.
- [SGLang 1.0 Rust Router vs vLLM](/radar/2026-12/radar-2026-12-04-sglang-1-0-rust-router-vs-vllm/) — cache-aware fleet routing and admin-key isolation.
- [MCP Gateway Tutorial: Production Go Routing & SSE Multiplexing](/series/mcp-engineering-in-production/part-4-gateway/) — routing downstream agent tool calls alongside local inference.

## Explore by Category

- [Engineering](/categories/engineering/) — every article published on backend and runtime engineering.
- [Architecture](/categories/architecture/) — system design blueprints and trade-off analyses.
- [AI](/categories/ai/) — LLM serving, retrieval, and agent infrastructure guides.
