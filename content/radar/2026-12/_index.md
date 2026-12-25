---
title: "Tech Radar Dec 2026: SGLang 1.0, K8s 1.38 & Go 1.27.5"
date: "2026-12-04T09:00:00+07:00"
lastmod: "2026-12-25T11:50:00+07:00"
author: "Lê Tuấn Anh"
draft: false
mermaid: true
ShowToc: true
TocOpen: true
categories: ["Tech Radar"]
tags: ["Tech Radar", "SGLang 1.0", "AWS re:Invent 2026", "Kubernetes 1.38", "Cilium 1.19", "EU AI Act", "C2PA", "Cloudflare Agents", "Go 1.27.5", "UUIDv7"]
cover:
  image: "/images/posts/default-post-14.jpg"
  alt: "Tech Radar December 2026: SGLang 1.0, K8s 1.38, AWS re:Invent and Go 1.27.5"
  relative: false
description: "December 2026 Tech Radar: SGLang 1.0 Rust router, AWS re:Invent Nitro Sandboxes, Kubernetes 1.38 GA, EU AI Act C2PA, Cloudflare Agents, and Go 1.27.5."
canonicalURL: "https://tanhdev.com/radar/2026-12/"
keywords: ["tech radar december 2026", "sglang 1.0 vs vllm", "aws reinvent 2026 nitro sandboxes", "kubernetes 1.38 upgrade", "eu ai act c2pa cloudflare", "go 1.27.5 govulncheck x/net"]
---

> **Answer-First:** The December 2026 Tech Radar synthesizes five production shifts closing out the year: SGLang 1.0 Rust sgl-router disaggregation, AWS re:Invent Nitro Sandboxes and Aurora Branching, Kubernetes v1.38 GA with Cilium 1.19 local-cluster enforcement, EU AI Act C2PA provenance with Cloudflare Agent Search, and Go 1.27.5 security hardening alongside stdlib uuid.NewV7.

---

## December 2026 ThoughtWorks Radar Matrix

The strategic adoption taxonomy across AI inference serving, cloud-native isolation, Kubernetes control planes, regulatory provenance, and Go runtime security for December 2026 is mapped below:

```mermaid
flowchart TD
    subgraph ADOPT["ADOPT (Production Baseline)"]
        A1["Go 1.27.5 / 1.26.12 + x/net v0.64.0 + govulncheck"]
        A2["EU AI Act Art. 50 + Dec 2 C2PA & OWASP AST10"]
        A3["MCP 2026-07-28 Stateless HTTP Core"]
        A4["K8s 1.38 Pod-Level Resources, kuberc & DRA GA"]
        A5["SGLang --admin-api-key Split & Prefix Routing"]
    end
    subgraph TRIAL["TRIAL (Validated Staging Clusters)"]
        T1["Rust sgl-router v0.1.0 + PD Disaggregation"]
        T2["AWS Nitro Sandboxes & Aurora PG17+ Branching"]
        T3["K8s 1.38 Gang Scheduling Beta & Cilium 1.19"]
        T4["Cloudflare /.well-known/search & Stdlib uuid.NewV7"]
    end
    subgraph ASSESS["ASSESS (Time-Bounded POCs)"]
        AS1["TorchTPU Serving (2027-03-31)"]
        AS2["EvictionRequest API (2027-04-30)"]
        AS3["Cloudflare Clef 2 (2027-05-31)"]
        AS4["IAM for Agents, Greenlight & crypto/mldsa (2027-06-30)"]
    end
    subgraph CAUTION["CAUTION (Requires Tech Lead Sign-Off)"]
        C1["Legacy sgl-model-gateway & Shared Admin Tokens"]
        C2["Pinned Removed --feature-gates & cgroup v1"]
        C3["Waived govulncheck / Unpinned Agent Skills"]
    end
```

---

## December 2026 Flagship Tech Radar Editions

| Date | Edition & Architectural Focus | Core Ring Highlights | Knowledge Card |
| :---: | :--- | :--- | :--- |
| `2026-12-04` | **[SGLang 1.0 Rust Router vs vLLM: Agentic Serving Guide](/radar/2026-12/radar-2026-12-04-sglang-1-0-rust-router-vs-vllm/)** | `Adopt` RadixAttention & `--admin-api-key` split · `Trial` Rust `sgl-router` PD (`+59%` DeepSeek-V4.1-Flash) · `Assess` TorchTPU (`2027-03-31`) | `sglang-1-0-rust-router-kv-cache` |
| `2026-12-06` | **[AWS re:Invent 2026: Nitro Sandboxes, EKS/ECS & Agents](/radar/2026-12/radar-2026-12-06-aws-reinvent-2026-eks-ecs-agent-infra/)** | `Adopt` `AWS Context` GA · `Trial` Nitro Sandboxes (`$0` surcharge) & Aurora PG17+ Branching · `Assess` IAM for Agents, Greenlight, Bedrock Gateway (`2027-06-30`) | `aws-reinvent-2026-agentic-sandbox` |
| `2026-12-11` | **[Kubernetes 1.38 GA, DRA & Cilium 1.19 Upgrade Guide](/radar/2026-12/radar-2026-12-11-kubernetes-1-38-rc1-ga-dra-cilium-1-19/)** | `Adopt` `KEP-2837`, `kuberc`, DRA Stable, `cgroup v2` · `Trial` Gang Scheduling Beta & Cilium 1.19 `local-cluster` · `Caution` removed `--feature-gates` | `kubernetes-1-38-dra-cilium-1-19` |
| `2026-12-12` | **[EU AI Act C2PA, MCP Roadmap & Cloudflare Agent Search](/radar/2026-12/radar-2026-12-12-eu-ai-act-c2pa-mcp-roadmap-cf-agents/)** | `Adopt` EU AI Act Dec 2 C2PA + MCP `2026-07-28` + `AST10` · `Trial` `/.well-known/search` Markdown · `Assess` Clef 2 (`2027-05-31`) | `eu-ai-act-c2pa-cloudflare-agents` |
| `2026-12-13` | **[Go 1.27.5 Security Hardening, x/net v0.64 & UUIDv7](/radar/2026-12/radar-2026-12-13-go-1-27-5-security-hardening-stdlib-uuidv7/)** | `Adopt` Go `1.27.5`/`1.26.12` + `x/net v0.64.0` (`GO-2026-7052`) · `Trial` `uuid.NewV7`, Generic Methods, `json/v2` · `Assess` `crypto/mldsa` (`2027-06-30`) | `go-1-27-hardening-stdlib-uuidv7` |
| `2026-12-25` | **[AI Exploit Chains, 30h Secrets Breach, MCP Drift & JWT](/radar/2026-12/radar-2026-12-25-ai-exploit-chains-secrets-breach-mcp-jwt-hardening/)** | `Adopt` short-lived OIDC/STS + CDN JWKS + PaperCut isolation · `Trial` native API Gateway JWT + MCP prober + gVisor `runsc` · `Caution` global semantic cache | `ai-exploit-chains-secrets-mcp-jwt` |

---

## Core Architecture Pillars Connected in December 2026

- [Go Microservices Production Playbook](/posts/go-microservices/)
- [AWS EKS vs ECS Fargate Decision Matrix](/posts/aws-eks-vs-ecs-comparison/)
- [Zero-Trust Service Mesh Security with SPIFFE/SPIRE](/posts/zero-trust-service-mesh-security-spiffe-spire-istio-golang/)
- [Deploying Astro on Cloudflare: Full-Stack Edge Architecture](/posts/deploying-astro-on-cloudflare-full-stack-edge-architecture/)
- [Systems Architecture Reading Map](/reading-map/)
