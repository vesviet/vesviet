# AWS re:Invent 2026 Agentic Sandbox, Identity & Aurora Branching

> **Domain:** Cloud Infrastructure & Resilience | **Complexity:** Level 5/5 | **Status:** 2027 Production SOTA  
> **Key Anchors:** `AWS Nitro Sandboxes`, `IAM for Agents (SPIFFE/OIDC)`, `AWS Greenlight`, `Aurora PostgreSQL 17+ Branching`, `Bedrock Gateway`

---

## 1. Problem Statement & Operational Context
Running autonomous AI coding and operations agents inside shared-kernel Kubernetes/ECS containers exposes host nodes to kernel escapes, while embedding long-lived IAM/API keys inside agent containers turns prompt injection into immediate credential exfiltration. Simultaneously, parallel agent PR testing saturates shared staging databases.

## 2. Core Architectural Invariants (`AWS re:Invent`, Nov 30–Dec 4, 2026)
1. **Symmetric Micro-VM Isolation (`Nitro Sandboxes`)**: Individual EKS pods, ECS tasks, and EC2 workloads execute inside isolated Nitro micro-VMs with dedicated kernels (`Isolated` and attestation-backed `Confidential` Zero-Operator-Access modes) at **zero extra surcharge** beyond base compute.
2. **No Secret Exposure (`IAM for Agents` Preview + `AWS Greenlight` Preview)**: Attested short-lived SPIFFE/OIDC agent tokens authorize tool execution through gateways that inject downstream credentials externally, while AWS Greenlight applies formal automated reasoning checks over execution plans.
3. **Copy-on-Write Test Isolation (`Aurora Database Branching` Preview)**: Aurora PostgreSQL `17+` spins up isolated writable branches inheriting parent encryption, IAM roles, and dynamic data masking with scale-to-zero idle compute.
4. **FinOps Control (`Amazon Bedrock Gateway` Gated Preview)**: Centralizes Okta/Entra/IAM auth, dollar spend caps per group, and smart routing across Bedrock and external models (`AWS Context` is GA).

## 3. Updated EKS vs ECS & Maturity Guardrails

| Component | Release State (Dec 2026) | ThoughtWorks Ring | Decision Rule |
| :--- | :---: | :---: | :--- |
| **AWS Context** | **GA** | `Adopt` | Ground enterprise agents over existing ACL stores |
| **Nitro Sandboxes** | Announced / Rollout | `Trial` | Do not move small ECS teams to EKS solely for kernel isolation |
| **Aurora PG17+ Branching** | **Preview** | `Trial` | Enforce strict `trap` teardown + PII masking verification in CI |
| **IAM for Agents / Greenlight / Bedrock Gateway / Ergo / Athena DuckDB / EC2 P7** | **Preview / Gated** | `Assess` | Keep behind non-prod POC gates (**deadline `2027-06-30`**) |

## 4. Agent Retrieval Guidance
- **Apply When:** Designing sandboxed AI coding agents on AWS EKS/ECS, reviewing IAM least-privilege boundaries, or choosing Aurora branching CI workflows.
- **Related Articles:** `/radar/2026-12/radar-2026-12-06-aws-reinvent-2026-eks-ecs-agent-infra/`, `/posts/aws-eks-vs-ecs-comparison/`.
