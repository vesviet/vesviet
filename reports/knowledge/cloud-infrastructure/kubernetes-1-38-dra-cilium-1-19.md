# Kubernetes v1.38 GA, DRA Hardware Bindings & Cilium 1.19 Defaults

> **Domain:** Cloud Infrastructure & Resilience | **Complexity:** Level 4/5 | **Status:** 2027 Production SOTA  
> **Key Anchors:** `KEP-2837 Pod-Level Resources`, `KEP-3104 kuberc`, `DRA Stable`, `Gang Scheduling Beta`, `Cilium 1.19 policy-default-local-cluster`

---

## 1. Problem Statement & Operational Context
Kubernetes sidecar pods (Envoy, OTel, SPIRE) hit noisy OOM/throttling imbalances under rigid per-container limits, while `v1.38.0-rc.1` (Dec 10, GA Dec 16, 2026) introduces hard control-plane exits on removed `--feature-gates` and Cilium 1.19 shifts ClusterMesh cross-cluster defaults.

## 2. Core Upgrade & Networking Invariants
1. **Graduated GA Controls (`v1.38`)**: `KEP-2837` Pod-Level Resources enforce total CPU/memory/hugepage caps with intra-pod sharing; `KEP-3104 kuberc` replaces credential plugin allowlist `name` with `command`; `WatchList` and permanent WebSockets (`kubectl`) reach GA with opt-out env vars removed.
2. **Accelerator Scheduling (`DRA` + `Gang Scheduling Beta`)**: DRA stabilizes `ResourceClaim` device status and extended resource mapping without duplicate legacy device plugins; Gang Scheduling binds multi-pod AI workloads atomically.
3. **Hard-Exit Preflight Traps**: Removed `--feature-gates` crash-loop `kube-apiserver`, `cgroup v1` deprecation tightens, and Windows node metrics switch to committed memory.
4. **Cilium 1.18/1.19 Security Contract**: Hubble plaintext `log:value` (1.18) aids policy triage while Cilium 1.19 enables `policy-default-local-cluster` by default, dropping cross-cluster RPCs unless `io.cilium.k8s.policy.cluster` selectors are explicitly added.

## 3. Ring Decision Summary
- **Adopt:** `KEP-2837`, `kuberc`, `DRA`, `cgroup v2`, Gateway API.
- **Trial:** Gang Scheduling Beta, Cilium 1.19 ClusterMesh allowlists.
- **Assess (`2027-04-30`):** `EvictionRequest` API & etcd object compression.
- **Caution:** Stale `--feature-gates` & `cgroup v1` nodes.

## 4. Agent Retrieval Guidance
- **Related Articles:** `/radar/2026-12/radar-2026-12-11-kubernetes-1-38-rc1-ga-dra-cilium-1-19/`, `/posts/aws-eks-vs-ecs-comparison/`.
