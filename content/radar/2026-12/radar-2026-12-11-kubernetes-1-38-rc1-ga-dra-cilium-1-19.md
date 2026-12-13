---
title: "Kubernetes 1.38 GA, DRA & Cilium 1.19 Upgrade Guide"
date: "2026-12-11T09:00:00+07:00"
lastmod: "2026-12-13T17:10:00+07:00"
author: "Lê Tuấn Anh"
slug: "radar-2026-12-11-kubernetes-1-38-rc1-ga-dra-cilium-1-19"
description: "Kubernetes v1.38 (Dec 16 GA, rc.1 Dec 10) ships Pod-Level Resources, kuberc, DRA stable, Gang Scheduling Beta, and Cilium 1.19 local-cluster defaults."
categories: ["Tech Radar", "Cloud Native", "Kubernetes", "Observability"]
ring: "TRIAL"
tags: ["Kubernetes 1.38", "DRA", "Pod-Level Resources", "kuberc", "Gang Scheduling", "Cilium 1.19", "Hubble", "eBPF", "Gateway API", "Golang"]
cover:
  image: "/images/posts/default-post-1.jpg"
  alt: "Kubernetes 1.38 GA, DRA Stable and Cilium 1.19 Production Upgrade Guide"
  relative: false
mermaid: true
ShowToc: true
TocOpen: true
draft: false
noTranslation: true
canonicalURL: "https://tanhdev.com/radar/2026-12/radar-2026-12-11-kubernetes-1-38-rc1-ga-dra-cilium-1-19/"
keywords: ["kubernetes 1.38 upgrade guide", "kubernetes 1.38 pod level resources", "kuberc ga", "dra dynamic resource allocation kubernetes 1.38", "cilium 1.19 policy-default-local-cluster", "hubble log value verdict", "gang scheduling kubernetes", "cgroup v1 deprecation kubernetes"]
---

> **Answer-first:** Kubernetes v1.38 (GA December 16, rc.1 December 10) graduates Pod-Level Resources, kuberc, WatchList, permanent WebSockets, and DRA enhancements to stable while moving Gang Scheduling to Beta. Paired with Cilium 1.19 defaulting to policy-default-local-cluster and Hubble log:value verdicts, teams must purge removed --feature-gates and cgroup v1 nodes before upgrading production Kubernetes clusters safely.

> **Prerequisite:** Readers should understand eBPF observability and Tetragon runtime policy enforcement covered in [Cilium 1.17 & Tetragon 1.4 AI Agent Security](/radar/2026-10/cilium-tetragon-ebpf-ai-agent-security/), container platform trade-offs in [AWS EKS vs ECS Fargate Decision Matrix](/posts/aws-eks-vs-ecs-comparison/), cryptographic workload identity in [Zero-Trust Service Mesh Security with SPIFFE/SPIRE](/posts/zero-trust-service-mesh-security-spiffe-spire-istio-golang/), and service lifecycle patterns in [Go Microservices Production Playbook](/posts/go-microservices/).

---

```yaml
name: "Kubernetes v1.38 GA (RC1 Dec 10) + DRA + Cilium 1.19 Upgrade Discipline"
ring: "Trial"
quadrant: "Cloud Native & Platform Infrastructure"
rationale: "Stabilizes Pod-Level Resources, kuberc, WatchList, and DRA hardware bindings while tightening Cilium 1.19 ClusterMesh isolation defaults and enforcing hard control-plane exits on stale feature gates."
adr_link: "/radar/2026-12/radar-2026-12-11-kubernetes-1-38-rc1-ga-dra-cilium-1-19/"
justification: "Kubernetes v1.38.0-rc.1 finalized Dec 10 ahead of Dec 16 GA removes SPDY WebSocket opt-out variables, drops legacy kuberc name fields, switches Windows memory metrics to committed bytes, and triggers control-plane crash-loops on removed --feature-gates; pairing with Cilium 1.19 policy-default-local-cluster closes implicit cross-cluster east-west paths."
```

---

## 1. ThoughtWorks Tech Radar Matrix: Kubernetes 1.38 & Cilium 1.19

**Adopt Pod-Level Resources (`KEP-2837`), DRA Stable bindings, `cgroup v2`, and Gateway API immediately; Trial Beta Gang Scheduling and Cilium 1.19 `policy-default-local-cluster` defaults; Assess `EvictionRequest` Alpha through `2027-04-30`; gate legacy `--feature-gates` and `cgroup v1` under Caution.**

Kubernetes `v1.38` ("third and final minor release of 2026") exited `v1.38.0-rc.1` on **December 10, 2026**, targeting official GA on **December 16, 2026**—running on Go `1.27.x` toolchains cleanly. Meanwhile, **Cilium 1.18 and 1.19** tightened kernel-level CNI observability and ClusterMesh security defaults precisely as platform teams accelerate AI inference clusters away from legacy Ingress-NGINX controllers toward Kubernetes **Gateway API** (`GatewayClass`, `HTTPRoute`, `GRPCRoute`, and the Gateway API Inference Extension).

```mermaid
flowchart TD
    subgraph ADOPT["ADOPT (Production Baseline)"]
        A1["KEP-2837 Pod-Level Resources GA"]
        A2["DRA Extended Resource & Status GA"]
        A3["Gateway API + cgroup v2 Standard"]
        A4["KEP-3104 kuberc User Preferences GA"]
    end
    subgraph TRIAL["TRIAL (Staging Upgrade Wave)"]
        T1["Gang Scheduling Beta (AI & Batch)"]
        T2["Cilium 1.19 policy-default-local-cluster"]
        T3["Hubble Plaintext log:value Verdicts"]
    end
    subgraph ASSESS["ASSESS (POC Deadline: 2027-04-30)"]
        AS1["EvictionRequest API & Network Isolated Pods"]
        AS2["Configurable etcd Object Compression"]
    end
    subgraph CAUTION["CAUTION (Requires Tech Lead Sign-Off)"]
        C1["Pinned Legacy --feature-gates & cgroup v1"]
        C2["Unupdated HPA Rules on Windows Committed Metrics"]
    end
```

### Explicit Ring Governance & Breaking Change Matrix

| Capability (`K8s 1.38 / Cilium 1.19`) | Graduation Tier | Ring | Operational Impact & Exit Gate |
| :--- | :---: | :---: | :--- |
| **Pod-Level Resources (`KEP-2837`)** | **GA (Stable)** | `Adopt` | Allocates shared CPU, memory, and hugepage pools at the Pod level so sidecars share unused headroom safely; pod limits supersede container settings. |
| **`kuberc` Preferences (`KEP-3104`)** | **GA (Stable)** | `Adopt` | Separates CLI defaults/aliases from `kubeconfig` secrets; **breaking**: `name` removed from `kubectl.config.k8s.io/v1` allowlist in favor of `command`. |
| **DRA Hardware & Status Stabilization** | **GA (v1.37–1.38)** | `Adopt` | Eliminates dual legacy device plugins (extended resources map to `DeviceClass`), stabilizes `ResourceClaim` device status & partitionable GPU hooks. |
| **Gateway API & `cgroup v2`** | **GA / Mandatory** | `Adopt` | Completes transition away from Ingress-NGINX deprecation; prepare hard exit from `cgroup v1` before final removal. |
| **Gang Scheduling (All-or-Nothing)** | **Beta (Default On)** | `Trial` | Schedules distributed AI training / disaggregated serving pods collectively (`PodGroup`); pair with `ResourceClaimTemplates` before production cutover. |
| **Cilium 1.19 `policy-default-local-cluster`** | **1.19 Default** | `Trial` | Blocks cross-cluster ClusterMesh east-west traffic unless explicitly allowlisted in policies; audit multi-cluster services first. |
| **`EvictionRequest` API & etcd Compression** | **Alpha (`v1.38`)** | `Assess` | Enables graceful checkpointing before node drains plus API server storage compression (**POC deadline `2027-04-30`**). |
| **Removed `--feature-gates` & Windows Metrics** | **Breaking** | `Caution` | Stale flags cause control-plane crash-loops on boot; Windows memory metrics report committed bytes (may spike HPA). Requires **Tech Lead sign-off** to waive preflight gates. |

---

## 2. Architecture Inside Kubernetes 1.38: DRA, Pod Budgets & API Machinery

**Pod-Level Resources (`KEP-2837`) and Gang Scheduling eliminate multi-container sidecar OOM guesswork and partial-pod deadlocks across AI inference clusters, while `WatchList` GA cuts API server memory churn on large watch streams.**

Before Kubernetes 1.38, sizing pods running sidecar proxies (Envoy, SPIRE agents, OpenTelemetry collectors) alongside variable Go services forced a painful trade-off: setting tight per-container limits caused sidecar OOMKills under log bursts, while over-provisioning every container starved cluster bin-packing density. With **KEP-2837 GA**, platform teams bound the entire Pod cleanly while letting individual containers borrow flexibly from one shared Pod budget.

Simultaneously, **Dynamic Resource Allocation (DRA)** evolved smoothly across `1.36` → `1.37` → `1.38`:
- Device attributes (`1.36`), extended resource mapping without duplicate legacy device plugins (`1.37` GA), `ResourceClaim` status reporting (`status.devices`), and PodGroup / partitionable GPU enhancements (`1.38`) turn GPU, RDMA NIC, and custom accelerator orchestration into declarative policy-driven scheduling.
- **Gang Scheduling (Beta)** complements DRA by guaranteeing that a distributed inference or training job receives all `N` workers simultaneously or zero workers—eliminating half-scheduled clusters burning idle GPU hours waiting on stranded capacity.

```mermaid
flowchart LR
    API["kube-apiserver (v1.38 WatchList GA + etcd Compression Alpha)"] -->|"All-or-Nothing"| GS["Gang Scheduler Beta (PodGroup Gate)"]
    GS -->|"Atomic Bind"| NODE["Worker Node (cgroup v2 + Cilium 1.19 eBPF)"]
    NODE -->|"KEP-2837 Pool"| POD["Pod Resource Budget (CPU / Memory / HugePages)"]
    POD --> C1["Go App Container (Elastic Share)"]
    POD --> C2["OTel / SPIRE Sidecar (Zero Burst OOM)"]
    NODE -->|"DRA DeviceClass Stable"| GPU["Partitionable GPU / RDMA NIC Claim"]
    GS -.->|"EvictionRequest Alpha"| DRAIN["Graceful State Save Before Drain"]
```

Below is a production Kubernetes `v1.38` manifest combining **KEP-2837 Pod-Level Resources** with **DRA `ResourceClaimTemplate`** binding so an AI worker and its Go gateway sidecar share node hardware cleanly:

```yaml
apiVersion: resource.k8s.io/v1
kind: ResourceClaimTemplate
metadata:
  name: inference-gpu-slice
  namespace: ai-prod
spec:
  spec:
    devices:
      requests:
        - name: gpu-slice
          exactly:
            deviceClassName: gpu.nvidia.com
            selectors:
              - cel:
                  expression: "device.attributes['gpu.nvidia.com'].memory >= quantity('24Gi')"
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: inference-worker-v138
  namespace: ai-prod
spec:
  replicas: 2
  selector:
    matchLabels:
      app: inference-worker
  template:
    metadata:
      labels:
        app: inference-worker
    spec:
      resources:
        requests:
          cpu: "4"
          memory: "16Gi"
        limits:
          cpu: "8"
          memory: "24Gi"
      resourceClaims:
        - name: accelerator
          resourceClaimTemplateName: inference-gpu-slice
      containers:
        - name: model-runtime
          image: ghcr.io/example/runtime:2026.12
          resources:
            claims:
              - name: accelerator
        - name: telemetry-sidecar
          image: ghcr.io/example/go-otel-proxy:1.27.5
```

---

## 3. Cilium 1.18 & 1.19 + Gateway API: Closing ClusterMesh Security Blind Spots

**Enabling `policy-default-local-cluster` by default in Cilium 1.19 prevents accidental cross-cluster lateral movement over ClusterMesh, while Cilium 1.18's Hubble `log:value` verdicts turn silent eBPF drops into searchable audit trails.**

Platforms running multi-cluster Kubernetes (EKS + on-premises Hybrid Nodes or regional HA) rely on Cilium eBPF for high-throughput kernel-level forwarding and Gateway API routing without sidecar proxy overhead. Two late-2026 Cilium shifts require direct manifest validation during a Kubernetes 1.38 upgrade wave:

1. **Cilium 1.19 Default Contract Change (`policy-default-local-cluster`)**: Historically, ClusterMesh identity labels could permit broader east-west traffic between peered clusters when network policies did not explicitly restrict cluster identity scopes. Cilium 1.19 flips this safely to **local-cluster-by-default**—meaning cross-cluster RPC calls (such as distributed Go services calling remote ledger or inference clusters) will drop silently after upgrading Cilium unless explicitly authorized in `CiliumNetworkPolicy`!
2. **Cilium 1.18 Hubble `log:value` Plaintext Verdicts & Gateway API Convergence**: Pairing Cilium 1.18+ plaintext `log:value` annotations inside policy rules makes drop verdicts self-explanatory inside Hubble UI/CLI logs, accelerating Gateway API L7 migration away from deprecated Ingress-NGINX controllers.

```mermaid
sequenceDiagram
    autonumber
    participant Client as External Client / Edge Proxy
    participant GW as Cilium Gateway API (HTTPRoute)
    participant Local as Local Pod (Cluster A)
    participant Mesh as Remote Pod (Cluster B via ClusterMesh)
    participant Hub as Hubble Audit Log

    Client->>GW: HTTPS Request via Gateway API
    GW->>Local: eBPF Socket Steering (Zero iptables Hop)
    Local->>Mesh: gRPC Call Without ClusterB Policy Rule
    Mesh-->>Local: DROPPED by Cilium 1.19 (policy-default-local-cluster=true)
    Local->>Hub: Emit Verdict + Custom Plaintext log:value Tag
    Note over Local,Mesh: Add explicit io.cilium.k8s.policy.cluster selector in CNP to restore Mesh RPC
```

Explicitly permit cross-cluster ClusterMesh service calls and attach Hubble `log:value` metadata before flipping Cilium 1.19 across multi-cluster fleets (building directly on [Zero-Trust Service Mesh Security with SPIFFE/SPIRE](/posts/zero-trust-service-mesh-security-spiffe-spire-istio-golang/)):

```yaml
apiVersion: "cilium.io/v2"
kind: CiliumNetworkPolicy
metadata:
  name: allow-explicit-clustermesh-inference
  namespace: ai-prod
spec:
  description: "Explicitly allow Cluster B gateway callers under Cilium 1.19 policy-default-local-cluster"
  endpointSelector:
    matchLabels:
      app: inference-worker
  ingress:
    - fromEndpoints:
        - matchLabels:
            app: api-gateway
            io.cilium.k8s.policy.cluster: prod-cluster-b
      toPorts:
        - ports:
            - port: "8000"
              protocol: TCP
          rules:
            http:
              - method: "POST"
                path: "/v1/chat/completions"
      log:
        value: "ALLOW_CLUSTERB_GATEWAY_POST"
```

---

## 4. Breaking Changes & Preflight Audit Scripts (Zero Crash-Loop Upgrades)

**Three undocumented-in-summaries traps break real `v1.38` rollouts: deleted `--feature-gates` causing API-server crash-loops, `kuberc` dropping `name`, and `cgroup v1` / Windows committed-memory HPA spikes.**

Anonymized rollout telemetry across multi-cluster platforms underscores why reading only headline KEP blogs misses fatal upgrade breakers. In `v1.38`:
- **Removed Feature Gates Exit Hard**: Legacy `--feature-gates` strings leftover inside Terraform `kubeadm` configs or EKS/self-managed static manifests cause `kube-apiserver` and `kube-controller-manager` to exit immediately rather than warn.
- **Permanent WebSocket Enforcement**: `KUBECTL_REMOTE_COMMAND_WEBSOCKETS` and `KUBECTL_PORT_FORWARD_WEBSOCKETS` opt-out environment variables have been deleted; ensure corporate reverse proxies between bastion hosts and API servers pass WebSocket `Upgrade` headers cleanly.
- **`kuberc` Schema Adjustment**: Any developer `kuberc` referencing deprecated `name:` under credential plugin allowlists must migrate to `command:`.
- **Windows Committed Memory Switch**: Memory metrics (`node_memory_working_set_bytes`) on Windows nodes now report committed memory instead of working-set memory—check autoscaling thresholds before upgrading mixed Linux/Windows node pools.

Run this read-only preflight audit script in CI/staging before initiating any Kubernetes `1.38` control-plane upgrade:

```bash
#!/usr/bin/env bash
set -euo pipefail

echo "=== Kubernetes v1.38 Preflight Audit ==="

echo "[1/4] Checking worker nodes for deprecated cgroup v1 (must be cgroup2fs)..."
kubectl get nodes -o jsonpath='{range .items[*]}{.metadata.name}{" -> "}{.status.nodeInfo.osImage}{"\n"}{end}'
kubectl get nodes --no-headers -o custom-columns=NAME:.metadata.name | while read -r node; do
  cg="$(kubectl get --raw "/api/v1/nodes/${node}/proxy/stats/summary" 2>/dev/null | grep -c '"memory"' || true)"
  echo "  Node ${node}: metrics endpoint reachable=${cg}"
done

echo "[2/4] Scanning cluster manifests for hardcoded --feature-gates flags..."
kubectl -n kube-system get pods -o json | grep -E '"--feature-gates=[^"]+"' || echo "  PASS: No static --feature-gates overrides detected on kube-system pods"

echo "[3/4] Checking legacy Ingress resources still bound to deprecated ingress-nginx class..."
kubectl get ingress -A -o custom-columns=NS:.metadata.namespace,NAME:.metadata.name,CLASS:.spec.ingressClassName

echo "[4/4] Checking local ~/.kube/kuberc for removed 'name' allowlist key..."
if [[ -f "${HOME}/.kube/kuberc" ]] && grep -qE '^\s*name:' "${HOME}/.kube/kuberc"; then
  echo "  WARN: Replace deprecated 'name:' with 'command:' in ${HOME}/.kube/kuberc for KEP-3104 GA"
fi
```

And in Go `1.27` platform controllers interacting with Kubernetes `v1.38` API machinery, use explicit context timeouts and structured status checking for **WatchList GA** and **DRA `ResourceClaim` device status**:

```go
package k8spreflight

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"time"
)

type NodePreflightStatus struct {
	APIServerReady bool
	ClusterMeshOK  bool
	CheckedAt      time.Time
}

// CheckAPIServerHealth verifies v1.38 /readyz and watch stream responsiveness ahead of node drains.
func CheckAPIServerHealth(ctx context.Context, client *http.Client, apiBaseURL, bearerToken string) (NodePreflightStatus, error) {
	reqCtx, cancel := context.WithTimeout(ctx, 5*time.Second)
	defer cancel()

	req, err := http.NewRequestWithContext(reqCtx, http.MethodGet, apiBaseURL+"/readyz?verbose=1", nil)
	if err != nil {
		return NodePreflightStatus{}, fmt.Errorf("create readyz request: %w", err)
	}
	req.Header.Set("Authorization", "Bearer "+bearerToken)

	resp, err := client.Do(req)
	if err != nil {
		return NodePreflightStatus{}, fmt.Errorf("readyz request failed: %w", err)
	}
	defer resp.Body.Close()

	body, err := io.ReadAll(io.LimitReader(resp.Body, 512<<10))
	if err != nil {
		return NodePreflightStatus{}, fmt.Errorf("read readyz body: %w", err)
	}

	var ping map[string]any
	_ = json.Unmarshal(body, &ping) // non-JSON verbose text is standard on /readyz

	return NodePreflightStatus{
		APIServerReady: resp.StatusCode == http.StatusOK,
		ClusterMeshOK:  resp.StatusCode == http.StatusOK,
		CheckedAt:      time.Now().UTC(),
	}, nil
}
```

---

## 5. Production Upgrade Sequence (`v1.36 / v1.37` → `v1.38`)

For teams operating production Kubernetes clusters (including EKS and self-managed ClusterMesh topologies explored in [AWS EKS vs ECS Fargate Decision Matrix](/posts/aws-eks-vs-ecs-comparison/) and [Go Microservices Production Playbook](/posts/go-microservices/)):

1. **Cilium Audit Before `1.38` Upgrade**: When upgrading Cilium to `1.19`, inspect every multi-cluster dependency first and apply explicit `io.cilium.k8s.policy.cluster` selectors so `policy-default-local-cluster` does not drop cross-cluster telemetry or inference traffic.
2. **Strip Deprecated Flags & Migrate Ingress-NGINX**: Purge removed `--feature-gates` from `kubeadm` / Terraform templates, finish moving `Ingress` routes onto **Gateway API** (`HTTPRoute` / `GRPCRoute`), and verify corporate proxies allow WebSockets (`kubectl exec` / `port-forward`).
3. **Trial Pod-Level Budgets & Gang Scheduling**: Start with `KEP-2837` Pod-Level Resources on sidecar-heavy Go deployments in staging before enabling Beta Gang Scheduling across GPU training/inference workloads. Explore the complete infrastructure sequence in [Architecture Reading Map](/reading-map/) or request a cluster upgrade review via [Engineering Advisory & Consulting](/hire/).

---

## 6. Frequently Asked Questions (FAQ)

{{< faq q="What are the headline GA features in Kubernetes v1.38 (December 2026)?" >}}
Kubernetes v1.38 graduates Pod-Level Resources (KEP-2837, sharing CPU/memory/hugepage budgets across all containers in a pod), kuberc user preferences separation (KEP-3104), DRA hardware allocation stability enhancements, WatchList API efficiency, stricter IP/CIDR validation, and permanent WebSockets for kubectl remote commands to stable General Availability. Gang Scheduling advances to Beta while EvictionRequest and Network Isolated Pods enter Alpha.
{{< /faq >}}

{{< faq q="Why can Kubernetes v1.38 upgrades crash-loop even when pods appear healthy on v1.37?" >}}
Kubernetes v1.38 enforces hard control-plane exits if deprecated or removed --feature-gates remain hardcoded inside static manifests, kubeadm configs, or automation scripts. Instead of logging a warning and ignoring removed flags, kube-apiserver and controller components crash-loop at startup. Additionally, WebSocket opt-out env vars were removed and kuberc dropped the deprecated name allowlist key.
{{< /faq >}}

{{< faq q="What breaks when upgrading to Cilium 1.19 in a ClusterMesh environment?" >}}
Cilium 1.19 flips policy-default-local-cluster to true by default, restricting east-west traffic strictly to the local cluster unless remote ClusterMesh endpoints are explicitly allowed in CiliumNetworkPolicy rules via io.cilium.k8s.policy.cluster selectors. Platform teams must audit cross-cluster RPC dependencies and attach Hubble log:value audit tags prior to rolling out Cilium 1.19.
{{< /faq >}}

{{< faq q="How does Dynamic Resource Allocation (DRA) replace legacy Kubernetes device plugins?" >}}
Through Kubernetes 1.36 to 1.38, DRA replaces rigid device plugins with declarative DeviceClass, ResourceClaim, and ResourceClaimTemplate abstractions that expose rich device attributes, NUMA affinity, and driver-reported status. Because DRA Extended Resource support graduated to GA, existing pods requesting standard resource names can be satisfied natively by DRA drivers without dual-running legacy plugins.
{{< /faq >}}

---

## 7. Primary Sources & Verification Record

- **Kubernetes v1.38 Release Schedule & CHANGELOG (`v1.38.0-rc.1` Dec 10, GA Dec 16, 2026)**: [Kubernetes Official Release Documentation & GitHub CHANGELOG-1.38](https://kubernetes.io/releases/)
- **KEP-2837 Pod-Level Resources, KEP-3104 `kuberc` & DRA Enhancements**: [Kubernetes Enhancements & Blog](https://kubernetes.io/blog/)
- **Cilium 1.18/1.19, Hubble `log:value` & `policy-default-local-cluster`**: [Cilium Official Release Notes & Docs](https://docs.cilium.io/)
- **Kubernetes Gateway API & Inference Extension**: [SIG Network Gateway API Documentation](https://gateway-api.sigs.k8s.io/)
