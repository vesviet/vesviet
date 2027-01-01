---
title: "Kubernetes In-Place Pod Resizing: No-Restart Scaling"
slug: "kubernetes-in-place-pod-resizing-guide"
author: "Lê Tuấn Anh"
date: "2026-06-12T14:00:00+07:00"
lastmod: "2027-01-01T14:00:00+07:00"
draft: false
description: "Scale CPU and memory live with Kubernetes In-Place Pod Resizing (v1.35 GA) and K8s 1.38 KEP-2837 pod-level budgets, VPA InPlace, and safe Go patching."
ShowToc: true
TocOpen: true
mermaid: true
categories:
  - "Engineering"
  - "Architecture"
  - "DevOps"
tags:
  - "Kubernetes"
  - "AI Inference"
  - "Cost Optimization"
cover:
  image: "/images/posts/kubernetes-pod-resize-cover.jpg"
  alt: "Kubernetes in-place pod resizing: scale CPU and memory resources without restarting pods"
  relative: false
canonicalURL: "https://tanhdev.com/posts/kubernetes-in-place-pod-resizing-guide/"
---

> **Answer-first:** Kubernetes In-Place Pod Resizing, GA since Kubernetes v1.35 and complemented by KEP-2837 pod-level resources in v1.38 GA, mutates container CPU and memory limits live through Linux cgroups v2 without restarting pods. Combined with VPA `updateMode: "InPlace"` and explicit `resizePolicy` rules, it eliminates cold-start downtime for AI inference, stateful databases, and long-running batch workloads.

> **Prerequisite:** Working knowledge of Kubernetes Pod specs, Linux cgroups v2 basics, QoS classes (`Guaranteed`, `Burstable`), Vertical Pod Autoscaler concepts, and CRI runtimes (`containerd` >= 1.6.9 or `CRI-O` >= 1.25).

Historically, changing a container's CPU or memory requests meant deleting and recreating the pod. For a database holding thousands of client connections, an LLM inference pod with 70 GB of weights mapped into memory, or a four-hour batch ETL job nearing completion, a forced restart drops in-flight work and causes severe cold-start latency.

In-Place Pod Resizing decouples resource allocation from pod lifecycle. With **Kubernetes v1.35** graduating the feature to **Stable (GA)** in December 2025, and **Kubernetes v1.38 GA** (December 2026) stabilizing `KEP-2837` **Pod-Level Resources** alongside Dynamic Resource Allocation (DRA), platform teams can now tune both individual containers and shared sidecar budgets cleanly without disruptive evictions. For broader deployment automation, pair this with our [GitOps at scale with Kubernetes and Argo CD](/posts/gitops-at-scale-kubernetes-argocd-microservices/) guide and evaluate managed control planes in [AWS EKS vs ECS comparison](/posts/aws-eks-vs-ecs-comparison/).

---

## Why In-Place Resizing Matters (And How v1.38 Expands It)

Traditional scaling trades downtime for capacity. In-place resizing updates Linux cgroup limits directly on the running container, keeping TCP sockets, mmap weights, and warm caches intact.

| Scenario | Legacy Evict & Recreate | In-Place Pod Resizing (v1.35+ GA) |
| :--- | :--- | :--- |
| **LLM inference peak burst** | Evict pod, reload 30 to 140 GB weights (45s to 5m) | Patch `/resize` live in under 1 second |
| **Database batch CPU burst** | Failover or dropped TCP connections | Scale CPU live via `cpu.max` |
| **Sidecar burst (Envoy / OTel / SPIRE)** | Fixed per-container OOM or throttling | Pair with K8s 1.38 `KEP-2837` pod-level shared budget |
| **Long-running Go ETL job** | Abort job and re-run from checkpoint | Increase memory limit mid-run with zero progress loss |
| **VPC IP exhaustion** | Temporary double-IP during handover | Retains single pod IP address |

### Release Maturity Timeline

| Release | Status & Production Implications |
| :--- | :--- |
| **Kubernetes v1.33 to v1.34** | Beta maturity with refined `status.resize` condition tracking and VPA testing. |
| **Kubernetes v1.35 (Dec 2025)** | **Stable (GA)** enabled by default on compliant clusters with `containerd` >= 1.6.9 or `CRI-O` >= 1.25. |
| **Kubernetes v1.38 GA (Dec 2026)** | Adds **GA `KEP-2837` Pod-Level Resources** (total CPU/memory/hugepage caps shared across sidecars and app containers), **DRA Stable** for accelerator bindings, **Gang Scheduling Beta**, and tighter `cgroup v1` deprecation forcing production nodes onto `cgroup v2`. |

> **Kubernetes 1.38 Preflight Note:** Before upgrading node pools to v1.38, remove deprecated `--feature-gates` flags (which now hard-exit `kube-apiserver`), verify every node runs `cgroup v2`, and check Cilium 1.19 `policy-default-local-cluster` allowlists if running cross-cluster workloads.

If you run Envoy, OpenTelemetry Collector, or SPIRE agents alongside your [Go microservices](/posts/go-microservices/) and [zero-trust SPIFFE/SPIRE service mesh](/posts/zero-trust-service-mesh-security-spiffe-spire-istio-golang/), `KEP-2837` pod-level budgets prevent a busy sidecar from starving or OOM-killing while idle capacity sits unused in the primary application container. Combining that with [Go 1.26 Green Tea GC improvements](/posts/go-126-green-tea-gc-cgo-performance-guide/) gives tight memory efficiency across dense nodes.

---

## Requirements and Managed Provider Checks

Before rolling out live resizing across production namespaces, confirm every layer in the node stack:

| Component | Requirement | Verification Step |
| :--- | :--- | :--- |
| **Control plane** | Kubernetes v1.35+ (v1.38+ for `KEP-2837` pod-level caps) | Confirm API server serves the `pods/resize` subresource |
| **Container runtime** | `containerd` >= 1.6.9 or `CRI-O` >= 1.25 | Confirm CRI `UpdateContainerResources` works without restart |
| **Kernel cgroups** | `cgroup v2` (required for v1.38 hardening) | Check `/sys/fs/cgroup/cgroup.controllers` on node pool |
| **VPA Controller** | VPA release supporting `updateMode: "InPlace"` | Validate in staging before enabling on stateful workloads |

Managed Kubernetes providers (EKS, GKE, AKS, K3s) vary on node image rollout timing and default VPA versions. Always run a staging smoke test patching `pods/resize` on the exact AMI or COS image version running in production.

---

## How Resize Policy, CRI, and cgroups v2 Cooperate

When a client or VPA patches a pod's `/resize` subresource, the control plane validates the request against `LimitRange`, `ResourceQuota`, and QoS immutability before handing execution off to the node kubelet.

```mermaid
sequenceDiagram
    participant Client as kubectl / VPA / Go Controller
    participant API as Kubernetes API Server
    participant Kubelet as Node Kubelet
    participant CRI as containerd / CRI-O
    participant Kernel as Linux Kernel (cgroups v2)

    Client->>API: PATCH /api/v1/namespaces/ns/pods/name/resize
    API->>API: Validate LimitRange, Quota, and QoS class
    API->>Kubelet: Watch delivers updated spec.resources
    Kubelet->>Kubelet: Check node allocatable headroom
    alt Insufficient node capacity
        Kubelet->>API: Set status.resize = Deferred
    else Capacity available
        Kubelet->>API: Set status.resize = InProgress
        Kubelet->>CRI: UpdateContainerResources(containerID, newLimits)
        CRI->>Kernel: Write cgroup cpu.max and memory.max
        Kernel-->>CRI: Applied live (no SIGTERM)
        CRI-->>Kubelet: Success
        Kubelet->>API: Update containerStatuses[].resources
        Kubelet->>API: Clear status.resize (complete)
    end
```

Inside Linux `cgroups v2`:

- **CPU (`cpu.max`):** Contains `quota` and `period` (typically `100000` microseconds). Doubling CPU writes a larger quota value immediately picked up by the scheduler on the next slice.
- **Memory (`memory.max`):** Raising memory raises the OOM threshold cleanly. Lowering memory below current Resident Set Size (RSS) forces kernel page reclamation and risks an immediate OOM kill if anonymous heap cannot shrink.

### `resizePolicy` Options

Declare restart behavior explicitly on every container:

```yaml
resizePolicy:
  - resourceName: cpu
    restartPolicy: NotRequired
  - resourceName: memory
    restartPolicy: RestartContainer
```

| Policy | Runtime Behavior | Recommended Use |
| :--- | :--- | :--- |
| `NotRequired` | Live cgroup update with zero restart | CPU increases/decreases; memory increases on elastic runtimes |
| `RestartContainer` | Graceful container restart after update | Memory decreases or apps reading fixed limits at startup (PostgreSQL `shared_buffers`, JVM `-Xmx`) |

### Interpreting `status.resize`

| Value | Meaning | Operator Action |
| :--- | :--- | :--- |
| `""` (empty) | Resize finished or no mutation pending | Healthy steady state |
| `Proposed` | Accepted by API server; kubelet has not acted yet | Normal transient state (< 1s) |
| `InProgress` | Kubelet is invoking CRI `UpdateContainerResources` | Wait for completion |
| `Deferred` | Node lacks allocatable headroom right now | Alert if stuck > 10m; trigger node autoscaling |
| `Infeasible` | Requested allocation exceeds total node capacity | Move pod to a larger instance class |

---

## Production YAML Manifests

### AI Inference Pod with Live Scaling

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: llm-inference
  namespace: ai-inference
  labels:
    app: llm-inference
spec:
  containers:
    - name: inference
      image: vllm/vllm-openai:v0.6.2
      resources:
        requests:
          cpu: "4"
          memory: "32Gi"
        limits:
          cpu: "8"
          memory: "64Gi"
      resizePolicy:
        - resourceName: cpu
          restartPolicy: NotRequired
        - resourceName: memory
          restartPolicy: NotRequired
      ports:
        - containerPort: 8000
      readinessProbe:
        httpGet:
          path: /health
          port: 8000
        periodSeconds: 5
```

Patch CPU live during peak demand windows using the `resize` subresource:

```bash
kubectl -n ai-inference patch pod llm-inference --subresource resize --type merge -p \
  '{"spec":{"containers":[{"name":"inference","resources":{"requests":{"cpu":"8"},"limits":{"cpu":"16"}}}]}}'
```

### Database Pod: Live CPU, Safe Restart for Memory

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: postgres-primary
spec:
  containers:
    - name: postgres
      image: postgres:16
      resources:
        requests:
          cpu: "2"
          memory: "4Gi"
        limits:
          cpu: "4"
          memory: "8Gi"
      resizePolicy:
        - resourceName: cpu
          restartPolicy: NotRequired
        - resourceName: memory
          restartPolicy: RestartContainer
      env:
        - name: POSTGRES_SHARED_BUFFERS
          value: "2GB"
```

### VPA Integration (`updateMode: "InPlace"`)

```yaml
apiVersion: autoscaling.k8s.io/v1
kind: VerticalPodAutoscaler
metadata:
  name: llm-inference-vpa
  namespace: ai-inference
spec:
  targetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: llm-inference
  updatePolicy:
    updateMode: "InPlace"
  resourcePolicy:
    containerPolicies:
      - containerName: inference
        minAllowed:
          cpu: "4"
          memory: "24Gi"
        maxAllowed:
          cpu: "32"
          memory: "128Gi"
        controlledResources: ["cpu", "memory"]
        controlledValues: RequestsAndLimits
```

```mermaid
flowchart TD
    VPA["VPA Recommender"] -->|"Analyzes usage history"| REC["Recommend CPU 8 to 16"]
    REC --> UPD["VPA Updater"]
    UPD --> MODE{"updateMode == InPlace?"}
    MODE -- "Yes" --> PATCH["PATCH pods/resize subresource"]
    MODE -- "No" --> EVICT["Evict and recreate pod"]
    PATCH --> KUB["Kubelet updates cgroups v2"]
    KUB --> OK["Running pod scaled with zero downtime"]
```

### Batch ETL Job: Mid-Run Memory Expansion

Long-running ETL workers often hit memory spikes only during join or aggregation stages. Declaring `NotRequired` on both CPU and memory lets an external monitor or VPA expand headroom mid-flight without losing hours of progress:

```yaml
apiVersion: batch/v1
kind: Job
metadata:
  name: ledger-reconciliation-etl
  namespace: data-platform
spec:
  template:
    spec:
      restartPolicy: Never
      containers:
        - name: etl-runner
          image: ghcr.io/yourorg/etl-runner:v3.2.0
          resources:
            requests:
              cpu: "2"
              memory: "8Gi"
            limits:
              cpu: "8"
              memory: "32Gi"
          resizePolicy:
            - resourceName: cpu
              restartPolicy: NotRequired
            - resourceName: memory
              restartPolicy: NotRequired
```

### Time-Based Resizing for Predictable AI Traffic

Internal copilots and regional checkout assistants often peak sharply during business hours and sit idle overnight. Scheduled `CronJob` resizes keep weights warm in memory while trimming excess CPU reservation during off-peak windows:

```yaml
apiVersion: batch/v1
kind: CronJob
metadata:
  name: inference-scaleup
  namespace: ai-inference
spec:
  schedule: "0 8 * * 1-5"
  jobTemplate:
    spec:
      template:
        spec:
          serviceAccountName: pod-resizer-sa
          restartPolicy: OnFailure
          containers:
            - name: resizer
              image: bitnami/kubectl:1.35
              command:
                - /bin/sh
                - -c
                - |
                  kubectl -n ai-inference get pods -l app=llm-inference -o name | while read -r pod; do
                    kubectl -n ai-inference patch "$pod" --subresource resize --type merge -p \
                      '{"spec":{"containers":[{"name":"inference","resources":{"requests":{"cpu":"16","memory":"64Gi"},"limits":{"cpu":"32","memory":"128Gi"}}}]}}'
                  done
---
apiVersion: batch/v1
kind: CronJob
metadata:
  name: inference-scaledown
  namespace: ai-inference
spec:
  schedule: "0 22 * * 1-5"
  jobTemplate:
    spec:
      template:
        spec:
          serviceAccountName: pod-resizer-sa
          restartPolicy: OnFailure
          containers:
            - name: resizer
              image: bitnami/kubectl:1.35
              command:
                - /bin/sh
                - -c
                - |
                  kubectl -n ai-inference get pods -l app=llm-inference -o name | while read -r pod; do
                    kubectl -n ai-inference patch "$pod" --subresource resize --type merge -p \
                      '{"spec":{"containers":[{"name":"inference","resources":{"requests":{"cpu":"4","memory":"32Gi"},"limits":{"cpu":"8","memory":"64Gi"}}}]}}'
                  done
```

Grant `pod-resizer-sa` minimal RBAC targeting only the `pods/resize` subresource in the `ai-inference` namespace rather than cluster-wide pod write access. Remember also that shrinking pod requests frees allocatable slots on the existing node; actual cloud spend only drops when Karpenter or Cluster Autoscaler consolidates fewer nodes or packs additional replicas onto those freed slots.

### Accelerator Scheduling in Kubernetes 1.38 (`DRA` and Gang Scheduling)

For multi-GPU inference clusters, Kubernetes v1.38 stabilizes **Dynamic Resource Allocation (DRA)** (`ResourceClaim` device status and extended resource mapping without legacy duplicate device plugins) alongside **Gang Scheduling Beta** for atomic multi-pod scheduling. In-place resizing still handles host CPU and system RAM elasticity cleanly, while DRA manages GPU slicing and hardware bindings.

---

## Programmatic Resizing in Go (`client-go`)

Automated platform operators can trigger in-place mutations directly via `k8s.io/client-go` using the `"resize"` subresource argument and poll `status.resize` cleanly until convergence:

```go
package resizer

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"time"

	corev1 "k8s.io/api/core/v1"
	"k8s.io/apimachinery/pkg/api/resource"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/apimachinery/pkg/types"
	"k8s.io/client-go/kubernetes"
)

var (
	ErrResizeDeferred   = errors.New("pod resize deferred: insufficient node headroom")
	ErrResizeInfeasible = errors.New("pod resize infeasible: exceeds node capacity")
)

type Target struct {
	Container  string
	CPURequest string
	CPULimit   string
	MemRequest string
	MemLimit   string
}

func PatchPodResources(ctx context.Context, client kubernetes.Interface, ns, name string, t Target) error {
	ctx, cancel := context.WithTimeout(ctx, 45*time.Second)
	defer cancel()

	payload, err := json.Marshal(map[string]any{
		"spec": map[string]any{
			"containers": []map[string]any{{
				"name": t.Container,
				"resources": map[string]any{
					"requests": map[string]string{"cpu": t.CPURequest, "memory": t.MemRequest},
					"limits":   map[string]string{"cpu": t.CPULimit, "memory": t.MemLimit},
				},
			}},
		},
	})
	if err != nil {
		return fmt.Errorf("marshal resize patch: %w", err)
	}

	if _, err := client.CoreV1().Pods(ns).Patch(
		ctx,
		name,
		types.MergePatchType,
		payload,
		metav1.PatchOptions{FieldManager: "capacity-controller"},
		"resize",
	); err != nil {
		return fmt.Errorf("patch pods/resize: %w", err)
	}

	wantCPU := resource.MustParse(t.CPULimit)
	wantMem := resource.MustParse(t.MemLimit)
	ticker := time.NewTicker(500 * time.Millisecond)
	defer ticker.Stop()

	for {
		select {
		case <-ctx.Done():
			return fmt.Errorf("wait for resize completion: %w", ctx.Err())
		case <-ticker.C:
			pod, err := client.CoreV1().Pods(ns).Get(ctx, name, metav1.GetOptions{})
			if err != nil {
				continue
			}
			switch pod.Status.Resize {
			case corev1.PodResizeStatusDeferred:
				return ErrResizeDeferred
			case corev1.PodResizeStatusInfeasible:
				return ErrResizeInfeasible
			}
			for _, cs := range pod.Status.ContainerStatuses {
				if cs.Name != t.Container {
					continue
				}
				gotCPU := cs.Resources.Limits[corev1.ResourceCPU]
				gotMem := cs.Resources.Limits[corev1.ResourceMemory]
				if gotCPU.Cmp(wantCPU) == 0 && gotMem.Cmp(wantMem) == 0 && pod.Status.Resize == "" {
					return nil
				}
			}
		}
	}
}
```

---

## Operational Limitations and Monitoring

Keep four hard constraints in mind during production rollouts:

| Constraint | Impact | Mitigation |
| :--- | :--- | :--- |
| **QoS immutability** | Cannot change `Guaranteed` (`requests == limits`) into `Burstable` (`requests < limits`) | Design target QoS class upfront |
| **Memory decrease OOM risk** | Setting `memory.max` below live RSS triggers OOM kill | Use `RestartContainer` for shrink windows or cap heap flags (`-Xmx`, `GOMEMLIMIT`) |
| **Deployment rollout overwrite** | Rolling a new ReplicaSet resets resources back to `spec.template` | Reconcile updated values back into GitOps manifests |
| **Stale `Deferred` state** | Full nodes silently postpone resizes indefinitely | Alert when `kube_pod_status_resize{resize="Deferred"} > 0` for > 10 minutes |

Track resize drift and capacity headroom using `kube-state-metrics` v2.13+ in Prometheus:

```promql
# Alert on pods stuck waiting for node capacity
kube_pod_status_resize{resize="Deferred"} > 0

# Node CPU headroom remaining before scheduling/resize stalls
sum(kube_node_status_allocatable{resource="cpu"}) - sum(kube_pod_resource_request{resource="cpu"})

# Effective cgroup CPU quota vs working-set memory
container_spec_cpu_quota / container_spec_cpu_period
container_memory_working_set_bytes
```

### Recommended Grafana Dashboard Panels

1. **Resize events timeline:** Correlate patch timestamps with P99 latency and CPU throttling drops (`container_cpu_cfs_throttled_periods_total`).
2. **Spec vs. allocated drift:** Compare `spec.resources` against `status.containerStatuses[].resources` to spot delayed kubelet updates.
3. **Deferred and Infeasible counters:** Surface node pools hitting capacity ceilings before peak traffic arrives.
4. **Node consolidation ratio:** Track actual node count reduction after off-peak scale-down windows so finops savings reflect real billing rather than theoretical request deltas.

### Pre-Rollout Validation Checklist

- Verify `pods/resize` works in staging using the exact production AMI, kernel, and `containerd`/`CRI-O` version.
- Confirm every pod keeps the same QoS class across minimum and maximum resize boundaries.
- Confirm GitOps controllers ignore or sync back mutated resource fields intentionally so `selfHeal: true` does not immediately revert automated VPA patches.
- Set alerts on `status.resize == "Deferred"` lasting longer than 10 minutes.

Resizing pods buys temporary breathing room during leaks, though it never substitutes for diagnosing the root cause. See [goroutine leak detection in production Go](/posts/goroutine-leak-detection-production-golang/) if pod RSS climbs continuously.

---

## Frequently Asked Questions

{{< faq q="When did Kubernetes In-Place Pod Resizing reach GA?" >}}
In-Place Pod Resizing reached Stable (GA) in Kubernetes v1.35 (December 2025), enabled by default on clusters with CRI runtimes supporting `UpdateContainerResources` (`containerd` >= 1.6.9 or `CRI-O` >= 1.25). Kubernetes v1.38 GA (December 2026) adds complementary `KEP-2837` pod-level resource budgets for sidecar sharing.
{{< /faq >}}

{{< faq q="Does in-place resizing require restarting the container?" >}}
It depends on `resizePolicy`. Setting `restartPolicy: NotRequired` updates Linux cgroups v2 (`cpu.max` and `memory.max`) live without sending SIGTERM. Setting `restartPolicy: RestartContainer` triggers a clean restart after updating limits, which is safer for memory decreases or databases reading limits once at startup.
{{< /faq >}}

{{< faq q="What happens when a node lacks free capacity for an in-place resize?" >}}
The kubelet leaves the pod running at its current allocation and sets `status.resize` to `Deferred`, retrying automatically when other pods release capacity on the node. If the request exceeds the node's total physical capacity, the status transitions to `Infeasible`.
{{< /faq >}}

{{< faq q="How does KEP-2837 in Kubernetes 1.38 relate to in-place pod resizing?" >}}
In-place pod resizing mutates per-container requests and limits without restarts. `KEP-2837` Pod-Level Resources lets you define total CPU, memory, and hugepage caps shared across all containers in a pod, allowing Envoy, OpenTelemetry, or SPIRE sidecars to borrow unused slack from the main app container without triggering premature OOMs.
{{< /faq >}}

{{< faq q="Why is lowering memory limits riskier than raising CPU limits?" >}}
Lowering CPU quota simply throttles scheduler time slices cleanly. Lowering `memory.max` below the process's active resident set size forces kernel page reclaim and can immediately invoke the Linux OOM killer if heap memory cannot be released in time.
{{< /faq >}}

## Related Reading

- [GitOps at Scale with Kubernetes & Argo CD](/posts/gitops-at-scale-kubernetes-argocd-microservices/) for reconciling persistent resource updates back into Git.
- [AWS EKS vs ECS Comparison](/posts/aws-eks-vs-ecs-comparison/) for managed control-plane trade-offs and Karpenter scaling.
- [Go Microservices Production Guide](/posts/go-microservices/) for sizing stateless and stateful Go services.
- [Zero-Trust Service Mesh Security with SPIFFE/SPIRE](/posts/zero-trust-service-mesh-security-spiffe-spire-istio-golang/) for managing sidecar budgets safely.

{{< author-cta >}}

## Explore by Category

- [Engineering](/categories/engineering/) — every in-depth article published on this topic.
- [Architecture](/categories/architecture/) — every in-depth article published on this topic.
- [DevOps](/categories/devops/) — every in-depth article published on this topic.
