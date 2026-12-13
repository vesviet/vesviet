---
title: "AWS re:Invent 2026: Nitro Sandboxes, EKS/ECS & Agents"
date: "2026-12-06T09:00:00+07:00"
lastmod: "2026-12-13T16:40:00+07:00"
author: "Lê Tuấn Anh"
slug: "radar-2026-12-06-aws-reinvent-2026-eks-ecs-agent-infra"
description: "AWS re:Invent 2026 architecture analysis: Nitro Sandboxes for EKS/ECS, IAM for Agents, AWS Greenlight, Bedrock Gateway, and Aurora Database Branching."
categories: ["Tech Radar", "Cloud Native", "AI & Agentic Systems", "DevOps"]
ring: "TRIAL"
tags: ["AWS re:Invent 2026", "AWS Nitro Sandboxes", "Amazon EKS", "Amazon ECS", "IAM for Agents", "AWS Greenlight", "Bedrock Gateway", "Aurora Branching", "DuckDB", "Golang"]
cover:
  image: "/images/posts/default-post-1.jpg"
  alt: "AWS re:Invent 2026: Nitro Sandboxes, EKS/ECS and Autonomous AI Agent Infrastructure"
  relative: false
mermaid: true
ShowToc: true
TocOpen: true
draft: false
noTranslation: true
canonicalURL: "https://tanhdev.com/radar/2026-12/radar-2026-12-06-aws-reinvent-2026-eks-ecs-agent-infra/"
keywords: ["aws reinvent 2026 eks ecs agents", "aws nitro sandboxes", "aws iam for agents", "aws greenlight automated reasoning", "amazon bedrock gateway smart routing", "aurora postgresql database branching", "athena duckdb", "eks vs ecs 2026"]
---

> **Answer-first:** AWS re:Invent 2026 (Nov 30–Dec 4) shifts agent infrastructure from raw containers to hardware-isolated Nitro Sandboxes on EKS and ECS with zero surcharge beyond compute. Paired with IAM for Agents (Preview), AWS Greenlight automated reasoning, Bedrock Gateway spend caps, and Aurora PostgreSQL 17+ Database Branching, engineering teams get concrete isolation without abandoning EKS or ECS control planes.

> **Prerequisite:** Readers should understand the core [AWS EKS vs ECS Fargate Decision Matrix](/posts/aws-eks-vs-ecs-comparison/), dynamic microservice service boundaries in [Architecting a 21-Service E-Commerce Ecosystem in Go](/posts/architecting-21-service-ecommerce-golang-ddd/), cryptographic SPIFFE workload identity in [Zero-Trust Service Mesh Security with SPIFFE/SPIRE](/posts/zero-trust-service-mesh-security-spiffe-spire-istio-golang/), and production resilience patterns in [Go Microservices Production Playbook](/posts/go-microservices/).

---

```yaml
name: "AWS re:Invent 2026 Agentic Infrastructure: Nitro Sandboxes, IAM for Agents & Aurora Branching"
ring: "Trial"
quadrant: "Cloud Infrastructure & Platform Engineering"
rationale: "Moves untrusted LLM-generated code execution off shared Linux kernels onto Nitro hardware isolation while classifying IAM for Agents, Greenlight, and Bedrock Gateway under strict Preview evaluation gates."
adr_link: "/radar/2026-12/radar-2026-12-06-aws-reinvent-2026-eks-ecs-agent-infra/"
justification: "Verified AWS re:Invent 2026 announcements (Nov 30–Dec 4, 2026) introduce isolated per-pod/per-task Nitro micro-VMs at no added fee beyond EC2/EKS/ECS compute alongside copy-on-write Aurora PostgreSQL 17+ Branching, short-lived SPIFFE/OIDC agent identity, and mathematically backed AWS Greenlight policy checks."
```

---

## 1. ThoughtWorks Tech Radar Placement: GA Capabilities vs Preview Gates

**Adopt hardware-isolated execution and short-lived credentials immediately; Trial Nitro Sandboxes and Aurora PostgreSQL 17+ Branching on isolated sandboxes; Assess IAM for Agents, AWS Greenlight, Bedrock Gateway, Amazon Ergo, Athena DuckDB, and EC2 P7/Graviton5 until `2027-06-30`; gate static API keys or shared-kernel coding agents under Caution.**

AWS re:Invent 2026 (Las Vegas, **November 30 – December 4, 2026**) marked an architectural pivot away from experimental model demos toward infrastructure controls designed for running untrusted autonomous agents cleanly in regulated environments. Crucially, platform teams must separate **shipping capabilities** (`AWS Context` GA, Nitro Sandboxes deployment model) from **Preview / Gated Preview launches** (`IAM for Agents`, `AWS Greenlight`, `Bedrock Gateway`, `Claude Managed Agents`, `Aurora Database Branching`, `Athena DuckDB`) before touching production architectures.

```mermaid
flowchart TD
    subgraph ADOPT["ADOPT (Mandatory Baseline)"]
        A1["Hardware-Isolated Agent Code Sandboxes"]
        A2["Short-Lived OIDC / SPIFFE Workload Tokens"]
        A3["Read-Only RootFS + Dropped Linux Caps"]
    end
    subgraph TRIAL["TRIAL (Controlled Non-Prod / Canary)"]
        T1["AWS Nitro Sandboxes (EKS Pods & ECS Tasks)"]
        T2["Aurora PostgreSQL 17+ Database Branching"]
        T3["AWS Context Enterprise Grounding (GA)"]
    end
    subgraph ASSESS["ASSESS (POC Deadline: 2027-06-30)"]
        AS1["IAM for Agents & AWS Greenlight"]
        AS2["Amazon Bedrock Gateway (Gated Preview)"]
        AS3["Amazon Ergo, Athena DuckDB & EC2 P7/Graviton5"]
    end
    subgraph CAUTION["CAUTION (Requires Tech Lead Sign-Off)"]
        C1["Shared-Kernel Containers Running LLM Code"]
        C2["Static Long-Lived IAM Keys Inside Agents"]
    end
```

### Explicit Release Status & Ring Governance Matrix

| Announcement (re:Invent 2026) | Status (Dec 2026) | Ring | Measurable Trade-Off & Governance Gate |
| :--- | :---: | :---: | :--- |
| **AWS Nitro Sandboxes** | Announced / Rollout | `Trial` | Per-pod/per-task lightweight micro-VM isolation sharing a parent EC2 host (`Isolated` and attestation-backed `Confidential` modes) at **zero additional charge** beyond EC2/EKS/ECS compute; validate cold-start P95 before replacing Kata/Firecracker pools. |
| **Aurora Database Branching** | **Preview** | `Trial` | Copy-on-write writable clones of Aurora PostgreSQL `17+` inheriting encryption, IAM roles, and dynamic data masking with scale-to-zero compute; verify branch quota cleanup & mask parity on non-prod pipelines first. |
| **AWS Context** | **Generally Available** | `Adopt` | Shared enterprise grounding store connecting existing corporate data stores into agent loops with centralized ACL respect; avoid custom brittle sync crons. |
| **AWS IAM for Agents** | **Preview** | `Assess` | SPIFFE/OIDC cryptographically attested short-lived identity per agent/sub-agent pairing with Bedrock AgentCore Gateway so agents never read raw downstream secrets (**POC deadline `2027-06-30`**). |
| **AWS Greenlight** | **Preview** | `Assess` | Combines formal automated reasoning proofs with LLMs to verify execution paths externally against plain-language compliance rules (**POC deadline `2027-06-30`**; measure false-deny latency). |
| **Amazon Bedrock Gateway** | **Gated Preview** | `Assess` | Central Okta/Entra/IAM authentication, per-group dollar spend caps, CloudTrail/S3 telemetry, and smart routing across Bedrock and external providers (**POC deadline `2027-06-30`**). |
| **Amazon Ergo / Claude Managed Agents / Athena DuckDB / EC2 P7 & Graviton5** | Announced / Preview | `Assess` | Evaluate **Amazon Ergo** (open coding/agentic model), **Athena DuckDB**, and **EC2 P7 (NVIDIA Rubin)** / **Graviton5** capacity tiers against regional availability (`2027-06-30`). |
| **Shared-Kernel LLM Code Execution / Static Keys** | Legacy Pattern | `Caution` | High kernel-escape & blast-radius exposure when agents generate arbitrary shell/Python code; requires explicit **Architecture Board / Technical Lead sign-off** to waive micro-VM sandboxing. |

---

## 2. How AWS re:Invent 2026 Changes the EKS vs ECS Decision Tree

**Nitro Sandboxes bring hardware-level micro-VM isolation symmetrically to both Amazon EKS pods and Amazon ECS tasks, shifting the EKS vs ECS decision back to Kubernetes ecosystem leverage vs ECS operational simplicity.**

Historically, engineers choosing between Amazon ECS and Amazon EKS for AI agent workloads faced an asymmetric security gap (see [AWS EKS vs ECS Fargate Decision Matrix](/posts/aws-eks-vs-ecs-comparison/)). On EKS, teams could deploy Firecracker/Kata Containers via custom Karpenter node classes (`RuntimeClass`) to keep untrusted LLM code off shared host Linux kernels, whereas ECS EC2 teams struggled without writing custom AMI orchestration—pushing teams onto expensive per-task Fargate billing solely for VM boundary separation.

**AWS Nitro Sandboxes** closes that kernel-sharing divide across EKS, ECS, and raw EC2 workloads:

- **Shared Host Efficiency + Per-Workload Kernel**: A single parent EC2 instance hosts dozens of individual EKS pods or ECS tasks, while each workload runs inside its own lightweight Nitro-backed virtual machine with an isolated kernel, memory space, and optional **Zero Operator Access** guarantee (`Confidential` mode with cryptographic attestation).
- **Zero Control-Plane Surcharge**: AWS charges no per-sandbox surcharge beyond standard underlying EC2, EKS, or ECS compute pricing—removing the pure security tax that previously pushed lightweight microservice teams off EC2-backed fleets.
- **Updated Architectural Decision Rule**: Do **not** migrate ECS teams to EKS solely for untrusted AI sandbox isolation anymore. Choose **EKS** when workloads need **Karpenter**, **ArgoCD**, **Cilium eBPF**, or Kubernetes **Gateway API / NetworkPolicy** enforcement (pairing cleanly with our [21-Service Go/DDD E-Commerce Architecture](/posts/architecting-21-service-ecommerce-golang-ddd/)); choose **ECS** (Managed Instances or Fargate + Nitro Sandboxes) when tiny platform teams want AWS-native IAM/ALB simplicity without managing Kubernetes control planes.

```mermaid
flowchart LR
    U["AI Coding Agent Prompt"] --> BG["Amazon Bedrock Gateway (Okta/IAM + Dollar Cap)"]
    BG -->|"Smart Routing"| M["Amazon Ergo / Claude Managed Agents"]
    M -->|"Tool Execution Request"| GL["AWS Greenlight (Automated Reasoning Guardrail)"]
    GL -->|"Allowed + Attested"| EXC["Execution Router"]
    EXC -->|"EKS Workload"| EKS["EKS Pod in Nitro Sandbox (Isolated Kernel)"]
    EXC -->|"ECS Workload"| ECS["ECS Task in Nitro Sandbox (Isolated Kernel)"]
    EKS & ECS -->|"Short-Lived SPIFFE / OIDC Token"| IAM["IAM for Agents (Zero Raw Secrets)"]
    IAM -->|"Injected Scoped Creds"| AUR["Aurora PostgreSQL 17+ Branch (Copy-on-Write Clone)"]
```

---

## 3. Deep Dive: IAM for Agents, Greenlight & Sandbox Hardening

**Even with hardware micro-VMs (`Nitro Sandboxes`) isolating host kernels, lateral credential theft inside HTTP tool calls still breaks multi-tenant boundaries unless workload identity (`IAM for Agents`) and formal policy checks (`AWS Greenlight`) remove raw secrets from the agent prompt loop.**

Running untrusted code inside a VM stops kernel container escapes, yet most agentic breaches in 2026 exploit **authorized outbound calls**: prompt injection instructs an agent holding a database DSN or Stripe token to exfiltrate customer rows cleanly over HTTPS (OWASP `ASI01` Goal Hijack + `AST03` Lethal Trifecta). **IAM for Agents** (Preview) addresses this architectural flaw directly by binding short-lived, cryptographically attested **SPIFFE/OIDC identities** per individual agent invocation rather than injecting static instance roles or `.env` secrets.

```mermaid
sequenceDiagram
    autonumber
    participant User as Engineer / Ticket Trigger
    participant Agent as Sandboxed Agent (Nitro Micro-VM)
    participant IdP as AWS IAM for Agents (SPIFFE / OIDC)
    participant GL as AWS Greenlight Policy Engine
    participant GW as Bedrock AgentCore / Tool Gateway
    participant DB as Aurora PG17+ CoW Branch

    User->>Agent: "Run migration #418 on staging branch"
    Agent->>IdP: Present Attested Workload Identity Assertion
    IdP-->>Agent: Issue 5-Minute Scoped Agent Token (Zero Static Secrets)
    Agent->>GL: Propose DDL Plan + Target Branch ID
    GL->>GL: Run Automated Reasoning Compliance Proof
    GL-->>Agent: Policy Verdict: PASS (Branch Scope Only, No Prod ARN)
    Agent->>GW: Invoke DB Tool with Attested Agent Token
    GW->>GW: Inject Ephemeral Branch Credential Downstream
    GW->>DB: Execute Migration on Isolated CoW Clone
    DB-->>User: Return Schema Diff & Benchmark Report
```

Even while `IAM for Agents` and `AWS Greenlight` remain in **Preview**, platform teams can enforce **defense-in-depth container hardening** right now on EKS (`RuntimeClass`) and ECS (`TaskDefinition`)—avoiding both shared-kernel risks and over-privileged agent IAM roles:

```yaml
apiVersion: node.k8s.io/v1
kind: RuntimeClass
metadata:
  name: nitro-sandbox-isolated
handler: nitro-sandbox
scheduling:
  nodeSelector:
    eks.amazonaws.com/nitro-sandbox: "enabled"
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: coding-agent-worker
  namespace: agent-sandboxes
spec:
  replicas: 4
  selector:
    matchLabels:
      app: coding-agent-worker
  template:
    metadata:
      labels:
        app: coding-agent-worker
    spec:
      runtimeClassName: nitro-sandbox-isolated
      serviceAccountName: coding-agent-ephemeral-sa
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: sandbox-runner
          image: 123456789012.dkr.ecr.ap-southeast-1.amazonaws.com/agent-runner:2026.12.1
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities:
              drop: ["ALL"]
          resources:
            requests:
              cpu: "1000m"
              memory: "2Gi"
            limits:
              cpu: "2000m"
              memory: "4Gi"
          volumeMounts:
            - name: ephemeral-workspace
              mountPath: /workspace
      volumes:
        - name: ephemeral-workspace
          emptyDir:
            sizeLimit: 1Gi
```

Paired with tight IAM Trust Policies enforcing `sts:TagSession` scoped branch/tenant tags and explicit `Condition` boundaries so no sandboxed agent can pivot beyond its assigned Aurora branch ARN:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "DenyAllProductionDatabasesAndSecrets",
      "Effect": "Deny",
      "Action": [
        "rds-db:connect",
        "secretsmanager:GetSecretValue",
        "kms:Decrypt"
      ],
      "Resource": "*",
      "Condition": {
        "StringNotEquals": {
          "aws:ResourceTag/Environment": "ephemeral-agent-branch",
          "aws:PrincipalTag/AgentTaskId": "${aws:ResourceTag/OwnerTaskId}"
        }
      }
    },
    {
      "Sid": "AllowScopedAuroraBranchExecution",
      "Effect": "Allow",
      "Action": [
        "rds-data:ExecuteStatement",
        "rds-data:BeginTransaction",
        "rds-data:CommitTransaction"
      ],
      "Resource": "arn:aws:rds:ap-southeast-1:123456789012:cluster:app-branch-*",
      "Condition": {
        "StringEquals": {
          "aws:ResourceTag/ManagedBy": "aurora-branch-ci"
        }
      }
    }
  ]
}
```

---

## 4. Data & FinOps Plane: Aurora Branching, Athena DuckDB & Bedrock Gateway

**Aurora PostgreSQL `17+` Database Branching eliminates shared-staging contention for parallel coding agents, while Amazon Bedrock Gateway and Athena DuckDB cut FinOps token and ETL sprawl.**

In anonymized multi-agent engineering benchmarks, database migration verification becomes the tightest bottleneck as soon as more than 3 coding agents open concurrent pull requests: either they serialize around one shared staging RDS cluster (corrupting test fixtures) or CI waits 18–30 minutes restoring RDS snapshots. **Aurora Database Branching** (Preview for PostgreSQL `17+`) introduces **copy-on-write storage branches** inheriting parent cluster encryption, IAM roles, and dynamic data masking rules while scaling idle branch compute automatically down to zero.

Equally impactful for data analytics and LLM cost governance:
- **Athena Powered by DuckDB (Preview) & EMR DuckDB**: Accelerates ad-hoc analytical queries over open Iceberg/Parquet table formats without warming massive Spark executor pools for sub-terabyte agent queries.
- **Amazon Bedrock Gateway (Gated Preview)**: Centralizes Okta/Entra/IAM identity, exports CloudTrail/S3 token metrics, enforces hard per-user/team dollar ceilings, and routes simple summarization steps away from frontier models via **smart routing** (while dedicated AWS AI Factories enable sovereign in-datacenter deployments for regulated enterprises).

Below is an automated CI/CD PR lifecycle workflow managing ephemeral Aurora PostgreSQL `17+` branches cleanly without orphan billing drift:

```bash
#!/usr/bin/env bash
set -euo pipefail

PARENT_CLUSTER="${AURORA_STAGING_PARENT_ARN:?Set masked staging snapshot/parent ARN}"
PR_ID="${CI_MERGE_REQUEST_IID:?PR identifier required}"
BRANCH_ID="pr-agent-${PR_ID}-$(date +%s)"

echo "Creating copy-on-write Aurora PostgreSQL 17+ branch: ${BRANCH_ID}"
aws rds create-db-branch \
  --source-db-cluster-identifier "${PARENT_CLUSTER}" \
  --target-db-branch-identifier "${BRANCH_ID}" \
  --serverless-v2-scaling-configuration MinCapacity=0,MaxCapacity=4 \
  --tags Key=Environment,Value=ephemeral-agent-branch Key=ManagedBy,Value=aurora-branch-ci Key=PR,Value="${PR_ID}"

aws rds wait db-cluster-available --db-cluster-identifier "${BRANCH_ID}"
trap 'aws rds delete-db-cluster --db-cluster-identifier "${BRANCH_ID}" --skip-final-snapshot >/dev/null 2>&1 || true' EXIT

# Execute agent schema migration + Go integration verification against isolated branch
BRANCH_ENDPOINT="$(aws rds describe-db-clusters --db-cluster-identifier "${BRANCH_ID}" --query 'DBClusters[0].Endpoint' --output text)"
DATABASE_URL="postgres://ci_agent@${BRANCH_ENDPOINT}:5432/appdb?sslmode=verify-full" \
  go test -count=1 ./internal/data/... ./tests/integration/...
```

Pair that CI pipeline with a Go gateway client wrapping budget headers and exponential jitter backoff toward `Bedrock Gateway` / model routers, ensuring zero static keys live inside agent containers (reinforcing [Zero-Trust Service Mesh Security with SPIFFE/SPIRE](/posts/zero-trust-service-mesh-security-spiffe-spire-istio-golang/)):

```go
package agentgateway

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"time"
)

// GatewayConfig binds ephemeral STS/OIDC identity tokens and hard dollar-spend policies.
type GatewayConfig struct {
	Endpoint      string
	TokenProvider func(ctx context.Context) (string, error)
	BudgetScope   string
	HTTPClient    *http.Client
}

type InferencePayload struct {
	ModelTierHint string `json:"model_tier_hint"` // "smart_auto" routes lightweight steps cleanly
	MaxCostUSD    string `json:"max_cost_usd"`
	Prompt        string `json:"prompt"`
	AgentTaskID   string `json:"agent_task_id"`
}

func InvokeWithSpendGuard(ctx context.Context, cfg GatewayConfig, req InferencePayload) ([]byte, error) {
	if req.AgentTaskID == "" || cfg.TokenProvider == nil {
		return nil, errors.New("agent_task_id and short-lived TokenProvider are mandatory")
	}

	raw, err := json.Marshal(req)
	if err != nil {
		return nil, fmt.Errorf("marshal gateway payload: %w", err)
	}

	var lastErr error
	for attempt := 0; attempt < 3; attempt++ {
		if err := ctx.Err(); err != nil {
			return nil, err
		}

		token, err := cfg.TokenProvider(ctx)
		if err != nil {
			return nil, fmt.Errorf("acquire short-lived agent token: %w", err)
		}

		httpReq, err := http.NewRequestWithContext(ctx, http.MethodPost, cfg.Endpoint+"/v1/route", bytes.NewReader(raw))
		if err != nil {
			return nil, fmt.Errorf("build request: %w", err)
		}
		httpReq.Header.Set("Content-Type", "application/json")
		httpReq.Header.Set("Authorization", "Bearer "+token)
		httpReq.Header.Set("X-Agent-Budget-Group", cfg.BudgetScope)
		httpReq.Header.Set("X-Agent-Task-Id", req.AgentTaskID)

		resp, err := cfg.HTTPClient.Do(httpReq)
		if err != nil {
			lastErr = err
			time.Sleep(time.Duration(1<<attempt) * 200 * time.Millisecond)
			continue
		}

		body, readErr := io.ReadAll(io.LimitReader(resp.Body, 2<<20))
		resp.Body.Close()
		if readErr != nil {
			return nil, fmt.Errorf("read gateway response: %w", readErr)
		}

		if resp.StatusCode == http.StatusPaymentRequired || resp.StatusCode == http.StatusForbidden {
			return nil, fmt.Errorf("policy or spend cap denied request (%d): %s", resp.StatusCode, string(body))
		}
		if resp.StatusCode >= 200 && resp.StatusCode < 300 {
			return body, nil
		}
		lastErr = fmt.Errorf("gateway status %d: %s", resp.StatusCode, string(body))
		time.Sleep(time.Duration(1<<attempt) * 250 * time.Millisecond)
	}
	return nil, lastErr
}
```

---

## 5. 90-Day Adoption Playbook for AWS Platform Teams

Before rewiring Terraform/OpenTofu modules across production VPCs, sequence adoption conservatively around GA vs Preview maturity:

1. **Immediate Action (`Adopt`, Weeks 1–2)**: Strip all long-lived IAM access keys and shared Docker socket mounts from CI coding agents; migrate every worker pool onto `readOnlyRootFilesystem: true`, `cap_drop: ALL`, and short-lived EKS Pod Identity / ECS Task Role tokens.
2. **Staged Trial (`Trial`, Weeks 3–6)**: Provision a dedicated non-production Karpenter node class or ECS capacity provider with **Nitro Sandboxes** enabled; benchmark boot overhead and validate **Aurora PostgreSQL `17+` Database Branching** with strict `trap` teardown and dynamic data masking verified against PII columns.
3. **Structured Assess (`Assess`, Deadline `2027-06-30`)**: Track regional GA dates for **IAM for Agents**, **AWS Greenlight**, **Bedrock Gateway**, **Athena DuckDB**, and **EC2 P7 (Rubin) / Graviton5**. Maintain an open architectural decision log anchored on [Architecture Reading Map](/reading-map/) or engage an architecture review via [Engineering Advisory & Consulting](/hire/).

---

## 6. Frequently Asked Questions (FAQ)

{{< faq q="Do AWS Nitro Sandboxes eliminate the security reason to pick EKS over ECS for AI agents?" >}}
Yes, partially. Nitro Sandboxes extend hardware-backed per-workload micro-VM kernel isolation equally to EKS pods, ECS tasks, and EC2 workloads at zero extra fee beyond base compute. Engineering teams no longer have to adopt Kubernetes solely to avoid shared-kernel container escapes when executing untrusted LLM-generated code, though EKS still leads when Karpenter, ArgoCD GitOps, Cilium eBPF, or cross-cloud portability are required.
{{< /faq >}}

{{< faq q="Which AWS re:Invent 2026 agent services are ready for production vs still in Preview?" >}}
As of December 2026, AWS Context (enterprise agent data grounding) reached General Availability and Nitro Sandboxes carry zero extra software surcharges across EKS, ECS, and EC2. Conversely, IAM for Agents, AWS Greenlight automated-reasoning guardrails, Amazon Bedrock Gateway (gated preview), Claude Managed Agents, Athena DuckDB, and Aurora Database Branching launched in Preview—requiring non-production Trial/Assess gates before production dependency.
{{< /faq >}}

{{< faq q="How does Aurora Database Branching keep AI coding agents safe near production schemas?" >}}
Aurora Database Branching creates rapid copy-on-write writable database clones on Aurora PostgreSQL 17+ that automatically inherit parent encryption keys, RBAC roles, and dynamic data masking policies while scaling idle compute down to zero. Each autonomous agent PR executes schema migrations and integration suites against isolated branch ARNs without blocking teammates or touching live customer rows.
{{< /faq >}}

{{< faq q="Why pair Nitro Sandboxes with IAM for Agents instead of standard EC2 instance roles?" >}}
Nitro Sandboxes block host-level container escapes via isolated micro-VM kernels, but an agent inside a VM can still abuse static API keys or broad EC2 instance IAM roles over allowed outbound HTTP endpoints. IAM for Agents assigns cryptographically attested, short-lived SPIFFE/OIDC identities per task while injecting downstream tool credentials at the gateway layer so agents never read raw secrets directly.
{{< /faq >}}

---

## 7. Primary Sources & Verification Record

- **AWS re:Invent 2026 Official Keynote & Launch Archive (Nov 30–Dec 4, 2026)**: [Amazon Web Services Official Blog & Press Center](https://aws.amazon.com/blogs/aws/)
- **AWS Nitro Sandboxes & Confidential Pod/Task Isolation**: [AWS Containers & Compute Security Announcements](https://aws.amazon.com/containers/)
- **IAM for Agents, AWS Greenlight & Bedrock Gateway**: [AWS Security & Generative AI Documentation](https://aws.amazon.com/bedrock/)
- **Amazon Aurora PostgreSQL `17+` Database Branching & Athena DuckDB**: [AWS Database Blog](https://aws.amazon.com/blogs/database/)
