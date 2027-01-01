---
title: "GitOps at Scale: Kubernetes & ArgoCD for Microservices"
slug: "gitops-at-scale-kubernetes-argocd-microservices"
author: "Lê Tuấn Anh"
date: "2026-04-12T07:00:00+07:00"
lastmod: "2027-01-01T14:00:00+07:00"
draft: false
mermaid: true
tags: ["GitOps", "Kubernetes", "ArgoCD", "DevOps", "Microservices"]
description: "Automate 21 Go microservices on Kubernetes with split-repo GitOps, Argo CD ApplicationSets, Kustomize overlays, Argo Rollouts, and git revert rollbacks."
categories: ["DevOps", "Engineering"]
ShowToc: true
TocOpen: true
cover:
  image: "/images/posts/gitops-at-scale-kubernetes-argocd-microservices.jpg"
  alt: "GitOps at scale with Kubernetes and Argo CD: multi-cluster microservices deployment architecture"
  relative: false
canonicalURL: "https://tanhdev.com/posts/gitops-at-scale-kubernetes-argocd-microservices/"
---

> **Answer-first:** Scaling GitOps across 21 Go microservices eliminates manual `kubectl apply` deployments by splitting application code from a declarative manifest repository reconciled by Argo CD. Combining ApplicationSet Git generators, Kustomize base-and-overlay patching, Prometheus-gated Argo Rollouts canaries, and secret operators enforces strict audit trails and enables cluster-credential-free production rollbacks via `git revert` in under five minutes.

> **Prerequisite:** Familiarity with Kubernetes Deployments, Services, HorizontalPodAutoscalers, Git pull-request workflows, and basic Kustomize overlays before adopting automated Argo CD self-healing in production.

Shipping 21 well-factored Go microservices breaks down fast if release day still depends on an engineer running `kubectl apply` from a laptop on Friday afternoon. Manual cluster writes introduce three structural failure modes that compound with every new service:

1. **Silent configuration drift:** An on-call patch applied directly with `kubectl edit` fixes an outage at 2 a.m., then gets wiped out days later by a routine CI deploy because it never entered version control.
2. **Over-privileged CI runners:** Push-based pipelines require broad cluster-admin `kubeconfig` credentials inside external runners. Any compromised dependency or CI script gains direct write access to production.
3. **Broken audit trails:** Without immutable Git commits recording image digests, replica counts, and approvals, post-incident reviews cannot quickly answer what changed or which state was last known good.

When designing our [21-service composable e-commerce platform in Go](/posts/architecting-21-service-ecommerce-golang-ddd/), we adopted a single hard boundary from day one: **no human and no CI runner writes directly to production Kubernetes.** Every change flows through a pull request in Git, and Argo CD reconciles the cluster continuously. Selecting EKS over ECS unlocked this declarative control plane; see the full cost and SRE staffing comparison in [AWS EKS vs ECS comparison](/posts/aws-eks-vs-ecs-comparison/).

---

## The Pull-Based GitOps Mental Model

In GitOps, a Git repository stores the declarative desired state of every cluster resource, while the Argo CD controller running inside Kubernetes continuously pulls from Git and reconciles live drift.

```mermaid
flowchart LR
    subgraph CI ["CI Pipeline (Code Repo)"]
        DEV["Developer"] -->|"git push"| APP["Go Service Repo"]
        APP -->|"Build & Test"| REG[("Container Registry")]
    end

    subgraph GitOps ["CD Pipeline (Manifest Repo)"]
        REG -->|"Open Tag PR"| MAN["Manifest Repo (Kustomize)"]
        ARGO["Argo CD Controller"] -->|"Watch & Reconcile"| MAN
    end

    subgraph K8s ["Production Cluster"]
        ARGO -->|"Apply Diff (Self-Heal)"| API["Kubernetes API Server"]
        API --> PODS["21 Microservices Pods"]
    end
```

The flow separates build responsibilities from deployment authority:

1. **CI builds immutable artifacts:** Pushing Go source code triggers automated tests, compiles the binary, pushes an immutable digest-tagged container image to the registry, and opens a pull request updating only the tag inside the separate Manifest Repository.
2. **CD enforces reviewed state:** Merging that PR updates Git. Argo CD detects the revision delta, applies server-side diffs against Kubernetes, and reports health back to commit statuses and Slack or Teams alerts.

No engineer needs `kubectl` write access for normal releases, and no external CI runner stores production cluster credentials.

---

## Split-Repository Structure

We isolate application source code from Kubernetes manifests using a **split-repo GitOps** layout:

- **21 application repositories** hold Go code, unit/integration tests, Dockerfiles, and CI workflows.
- **1 central manifest repository** holds shared Kustomize bases, environment overlays (`dev`, `staging`, `prod`), RBAC `AppProject` definitions, and Argo CD ApplicationSets. Branch protection requires peer review before merging to `main`.

Instead of an unstructured pile of duplicated YAML, every service follows one predictable directory hierarchy:

```mermaid
flowchart TD
    ROOT["manifest-repo/"] --> APPS["apps/"]
    ROOT --> ARGO["argocd/"]
    ROOT --> CLUSTERS["clusters/"]

    APPS --> ORD["order-service/"]
    APPS --> CHK["checkout-service/"]
    ORD --> BASE["base/ (deployment, service, kustomization)"]
    ORD --> OV["overlays/"]
    OV --> DEV["dev/ (1 replica, debug logs)"]
    OV --> STG["staging/ (mirror prod sizing)"]
    OV --> PRD["prod/ (rollout, hpa, strict limits)"]

    ARGO --> ROOTAPP["root-app.yaml (App-of-Apps bootstrap)"]
    ARGO --> APPSET["applicationset-ecommerce.yaml"]
    ARGO --> PROJ["appprojects-rbac.yaml"]
    ARGO --> ANL["analysis-templates.yaml"]

    CLUSTERS --> SG["prod-singapore/"]
    CLUSTERS --> TY["prod-tokyo/"]
```

| Path Pattern | Owner | Purpose |
| :--- | :--- | :--- |
| `apps/<service>/base/` | Service team | Shared Deployment, Service, probes, and non-root security context |
| `apps/<service>/overlays/{dev,staging,prod}/` | Service team + SRE | Environment-only patches: tags, replicas, HPA, secrets refs, rollouts |
| `argocd/applicationset-*.yaml` | Platform team | Declarative generators that discover services and clusters automatically |
| `argocd/analysis-templates.yaml` | SRE team | Shared Prometheus canary verification queries for Argo Rollouts |
| `clusters/<region>/` | Platform team | Cluster-scoped add-ons, Cilium policies, and ingress controllers |

Every deployment maps to one Git commit containing timestamp, author, reviewer approval, and image tag.

---

## From App-of-Apps to ApplicationSet Generators

A single Argo CD `Application` CRD wires one manifest path to one target namespace. The classic **App-of-Apps** pattern introduces a root `Application` pointing at `argocd/` so new child Applications register automatically when merged.

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: ecommerce-platform-root
  namespace: argocd
spec:
  project: platform-bootstrap
  source:
    repoURL: https://github.com/your-org/manifest-repo.git
    targetRevision: main
    path: argocd/
  destination:
    server: https://kubernetes.default.svc
    namespace: argocd
  syncPolicy:
    automated:
      prune: true
      selfHeal: true
```

App-of-Apps works cleanly for 5 to 10 services, but across 21 services and 3 environments it still requires maintaining 63 near-identical `Application` YAML files. **Argo CD ApplicationSet** removes that boilerplate with a Git Directory Generator. One manifest discovers every directory under `apps/*` and generates its production `Application` automatically:

```yaml
apiVersion: argoproj.io/v1alpha1
kind: ApplicationSet
metadata:
  name: ecommerce-microservices-prod
  namespace: argocd
spec:
  generators:
    - git:
        repoURL: https://github.com/your-org/manifest-repo.git
        revision: main
        directories:
          - path: apps/*
  template:
    metadata:
      name: "prod-{{path.basename}}"
      namespace: argocd
      labels:
        environment: production
        service: "{{path.basename}}"
    spec:
      project: ecommerce-prod
      source:
        repoURL: https://github.com/your-org/manifest-repo.git
        targetRevision: main
        path: "{{path}}/overlays/prod"
      destination:
        server: https://kubernetes.default.svc
        namespace: production
      syncPolicy:
        automated:
          prune: true
          selfHeal: true
        syncOptions:
          - CreateNamespace=true
          - ServerSideApply=true
          - ApplyOutOfSyncOnly=true
        retry:
          limit: 3
          backoff:
            duration: 30s
            factor: 2
            maxDuration: 5m
      ignoreDifferences:
        - group: apps
          kind: Deployment
          jsonPointers:
            - /spec/replicas
```

Two production fields matter most here:

- **`selfHeal: true`** ensures any manual `kubectl` patch on a managed object is reconciled back to Git within minutes. During a P1 incident where an SRE genuinely must freeze drift, use Argo CD 3.4 Cluster Pause instead of toggling `selfHeal` off service by service.
- **`ignoreDifferences` on `/spec/replicas`** stops Argo CD from fighting HorizontalPodAutoscalers that dynamically adjust replica counts under traffic spikes.

Adding a 22nd microservice requires only creating `apps/recommendation-service/` with its base and overlays and merging the PR. Note that on Argo CD 3.4+, cluster generators enforce strict SemVer (`vMajor.Minor.Patch`) strings; see [Argo CD 3.4 & 3.3 upgrades and breaking changes](/posts/argo-cd-updates-2026/) for pre-upgrade checks.

---

## Taming YAML Drift with Kustomize Base and Overlays

Managing 21 services across 3 environments creates 63 deployment targets. Kustomize prevents copy-paste drift by keeping environment-agnostic defaults in `base/` and declaring only deltas in `overlays/`.

### Base Deployment (`apps/order-service/base/deployment.yaml`)

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: order-service
  labels:
    app.kubernetes.io/name: order-service
    app.kubernetes.io/part-of: ecommerce-platform
spec:
  replicas: 2
  selector:
    matchLabels:
      app: order-service
  template:
    metadata:
      labels:
        app: order-service
    spec:
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        fsGroup: 10001
      containers:
        - name: order-service
          image: registry.example.com/order-service:latest
          securityContext:
            readOnlyRootFilesystem: true
            allowPrivilegeEscalation: false
            capabilities:
              drop: ["ALL"]
          ports:
            - name: http
              containerPort: 8080
            - name: grpc
              containerPort: 9090
          resources:
            requests:
              cpu: "250m"
              memory: "256Mi"
            limits:
              cpu: "1000m"
              memory: "1Gi"
          readinessProbe:
            httpGet:
              path: /health/ready
              port: 8080
            initialDelaySeconds: 5
            periodSeconds: 5
          livenessProbe:
            httpGet:
              path: /health/live
              port: 8080
            initialDelaySeconds: 20
            periodSeconds: 15
```

### Production Overlay (`apps/order-service/overlays/prod/kustomization.yaml`)

```yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
namespace: production

resources:
  - ../../base
  - hpa.yaml
  - external-secret.yaml

images:
  - name: registry.example.com/order-service
    newTag: "v1.47.2"

patches:
  - target:
      kind: Deployment
      name: order-service
    patch: |-
      apiVersion: apps/v1
      kind: Deployment
      metadata:
        name: order-service
      spec:
        replicas: 4
        template:
          spec:
            containers:
              - name: order-service
                resources:
                  requests:
                    cpu: "500m"
                    memory: "512Mi"
                  limits:
                    cpu: "2000m"
                    memory: "2Gi"
                env:
                  - name: DB_HOST
                    valueFrom:
                      secretKeyRef:
                        name: order-service-prod-db
                        key: host
```

Keep `image` tags pinned to immutable releases or SHA digests in production overlays. Avoid legacy `patchesStrategicMerge`, which Kustomize deprecated in favor of the unified `patches` list above.

```yaml
# apps/order-service/overlays/prod/hpa.yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: order-service-hpa
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: order-service
  minReplicas: 4
  maxReplicas: 20
  metrics:
    - type: Resource
      resource:
        name: cpu
        target:
          type: Utilization
          averageUtilization: 70
```

---

## Progressive Delivery with Argo Rollouts and Prometheus Gates

For revenue-critical services such as `checkout-service` and `payment-service`, standard Kubernetes Rolling Updates can still replace healthy pods before an elevated 5xx error rate trips alerts. Pairing Argo CD with **Argo Rollouts** turns every release into an automated canary checked by Prometheus metrics:

```mermaid
flowchart TD
    START["Git Commit Updates Tag to v1.47.2"] --> W10["Step 1: Route 10% Traffic to Canary"]
    W10 --> CHECK1{"Prometheus AnalysisTemplate<br/>5xx Rate <= 0.5% and P99 < 150ms?"}
    CHECK1 -- "Pass" --> W50["Step 2: Shift 50% Traffic (Pause 5m)"]
    CHECK1 -- "Fail" --> ABORT["Abort Canary Immediately<br/>100% Traffic Back to Stable"]
    W50 --> CHECK2{"Re-verify SLO Metrics"}
    CHECK2 -- "Pass" --> FULL["Promote to 100% Stable"]
    CHECK2 -- "Fail" --> ABORT
```

```yaml
apiVersion: argoproj.io/v1alpha1
kind: AnalysisTemplate
metadata:
  name: http-error-rate-gate
  namespace: production
spec:
  metrics:
    - name: five-xx-ratio
      interval: 30s
      successCondition: result[0] <= 0.005
      failureLimit: 3
      provider:
        prometheus:
          address: http://prometheus-k8s.monitoring.svc:9090
          query: |
            sum(rate(http_requests_total{service="order-service-canary",status=~"5.."}[2m]))
            /
            sum(rate(http_requests_total{service="order-service-canary"}[2m]))
```

Notice we avoid hard-coding arbitrary secrets in Git. Sensitive credentials arrive through **External Secrets Operator** syncing from AWS Secrets Manager or HashiCorp Vault, keeping the manifest repository safe for broad engineering read access and SOC2 audits.

```yaml
apiVersion: external-secrets.io/v1beta1
kind: ExternalSecret
metadata:
  name: order-service-prod-db
  namespace: production
spec:
  refreshInterval: 15m
  secretStoreRef:
    name: aws-secrets-manager
    kind: ClusterSecretStore
  target:
    name: order-service-prod-db
    creationPolicy: Owner
  data:
    - secretKey: host
      remoteRef:
        key: prod/ecommerce/order-service/db
        property: host
```

### Ordering Migrations and Services with Sync Waves

When a release changes both database schemas and Go microservice binaries, apply ordering explicitly with `argocd.argoproj.io/sync-wave` annotations rather than relying on fragile rollout timing:

- **Wave `-2`:** Namespace quotas, `ExternalSecret` objects, and ConfigMaps so dependent pods never crash-loop on missing config.
- **Wave `-1`:** Idempotent schema migration Jobs annotated with `argocd.argoproj.io/hook: PreSync` and `activeDeadlineSeconds: 300`.
- **Wave `0`:** Deployments, Argo Rollouts, Services, and HorizontalPodAutoscalers.
- **Wave `1`:** Post-deployment smoke checks or cache warmers.

### Sharding the Application Controller Beyond 20 Services

As fleets grow from 21 microservices in one cluster to hundreds across multiple regions, a single `argocd-application-controller` pod eventually spends too much CPU hashing manifests and handling watch events. Enable horizontal controller sharding (`--sharding-method=round-robin` or `consistent-hashing`) alongside shallow cloning (`repository.git.shallow.clone: "true"`) on `argocd-repo-server`, and set `ApplyOutOfSyncOnly=true` so unchanged resources do not generate wasted API server patches.

---

## Multi-Cluster Security, RBAC, and Kubernetes 1.38 Notes

As your Argo CD instance scales beyond one cluster, lock down tenant boundaries with `AppProject` RBAC so commerce teams cannot deploy cluster-scoped objects or overwrite payment namespaces:

```yaml
apiVersion: argoproj.io/v1alpha1
kind: AppProject
metadata:
  name: ecommerce-prod
  namespace: argocd
spec:
  description: Production boundary for Go commerce microservices
  sourceRepos:
    - https://github.com/your-org/manifest-repo.git
  destinations:
    - namespace: production
      server: https://kubernetes.default.svc
  clusterResourceWhitelist: []
  namespaceResourceWhitelist:
    - group: apps
      kind: Deployment
    - group: ""
      kind: Service
    - group: ""
      kind: ConfigMap
    - group: autoscaling
      kind: HorizontalPodAutoscaler
    - group: argoproj.io
      kind: Rollout
    - group: external-secrets.io
      kind: ExternalSecret
```

When reconciling remote clusters running **Kubernetes v1.38 GA** and **Cilium 1.19**:

- Enable explicit `io.cilium.k8s.policy.cluster` selectors in CiliumNetworkPolicies so Cilium 1.19's `policy-default-local-cluster` setting does not drop Argo CD hub-to-spoke or ClusterMesh traffic.
- Benefit from GA `WatchList` API streaming in Kubernetes 1.38, which reduces API server memory pressure during large controller reconnects.
- Keep `kuberc` credential allowlists updated to use `command` instead of deprecated `name` fields for operator CLI tooling.

For deeper patterns on the runtime services deployed by this pipeline, review our [Go microservices production guide](/posts/go-microservices/) and [distributed tracing architecture in Go](/posts/go-microservices-distributed-tracing-architecture/).

---

## Fast Rollbacks: `git revert` Without Cluster Credentials

When a faulty release hits production, rollback requires four standard Git steps instead of digging through CI build logs or requesting emergency `kubectl` access:

```bash
# 1. Inspect recent manifest commits for the impacted service
git log --oneline -n 10 apps/checkout-service/overlays/prod/kustomization.yaml

# 2. Revert the bad commit cleanly
git revert <bad-commit-hash> --no-edit

# 3. Push to main so Argo CD detects the revert
git push origin main

# 4. Watch sync status (read-only) until pods converge
argocd app wait prod-checkout-service --sync --health
```

Unlike clicking Rollback in the Argo CD UI, which temporarily pauses auto-sync and introduces drift against `main`, `git revert` records a forward commit preserving full audit history and leaving auto-sync intact. Within roughly three to five minutes, the fleet converges back on the previous immutable image tag.

---

## Comparison: Push CI/CD vs. App-of-Apps vs. ApplicationSet

| Criterion | Traditional Push CI/CD | Manual App-of-Apps | ApplicationSet + Argo Rollouts |
| :--- | :--- | :--- | :--- |
| **Cluster credentials in CI** | Broad `kubeconfig` secrets | None required | None required |
| **Onboarding service #22** | Duplicate CI deploy job | Copy child `Application` YAML | Create `apps/<name>/` directory only |
| **Configuration drift** | Persists silently | Auto-reverted (`selfHeal`) | Auto-reverted (`selfHeal`) |
| **Canary verification** | Custom scripts | Standard Rolling Update | Native Prometheus AnalysisTemplate |
| **Rollback MTTR** | 20 to 45 minutes | 5 to 10 minutes | Under 5 minutes via `git revert` |
| **Auditability (SOC2/ISO)** | Fragmented across runners | Immutable Git log | Full PR + Git + AppProject RBAC trail |

---

## Frequently Asked Questions

{{< faq q="Why is running kubectl apply directly considered an anti-pattern in production GitOps?" >}}
Direct `kubectl apply` bypasses version control, creating silent drift between Git and live cluster state. It also forces organizations to distribute cluster write credentials to laptops or CI runners, breaking least-privilege security and making reliable rollbacks or SOC2 change audits difficult during outages.
{{< /faq >}}

{{< faq q="When should teams switch from Argo CD App-of-Apps to ApplicationSet?" >}}
App-of-Apps works well for small clusters with a handful of services. Once you manage dozens of microservices across multiple environments or regions, maintaining repetitive child Application manifests becomes error-prone. ApplicationSet Git or Cluster generators replace those copies with a single templated spec that automatically discovers new service directories.
{{< /faq >}}

{{< faq q="How should secrets be stored when using a GitOps manifest repository?" >}}
Never commit plaintext or base64-encoded Secrets to Git. Store only encrypted references or ExternalSecret CRDs managed by External Secrets Operator (backed by AWS Secrets Manager, GCP Secret Manager, or HashiCorp Vault) or Bitnami Sealed Secrets so decryption keys remain strictly inside the target cluster.
{{< /faq >}}

{{< faq q="Why is git revert better than clicking Rollback in the Argo CD UI?" >}}
The UI rollback button pauses auto-sync and leaves the live cluster running an older revision than Git `main`, creating deliberate drift that conflicts with subsequent merges. Running `git revert` creates a new audited commit on `main`, keeps auto-sync healthy, and records who rolled back, when, and why.
{{< /faq >}}

{{< faq q="How does AppProject RBAC prevent one team from impacting another team's services?" >}}
Each team receives an isolated `AppProject` restricting allowed `sourceRepos`, target cluster/namespace `destinations`, and permitted Kubernetes resource kinds. Cluster-scoped objects stay blocked via an empty `clusterResourceWhitelist`, preventing application developers from mutating ClusterRoles, namespaces, or node policies.
{{< /faq >}}

## Related Reading

- [Argo CD 3.4 & 3.3 Guide: Cluster Pause & Upgrades](/posts/argo-cd-updates-2026/) for upgrading controllers safely and checking SemVer generators.
- [AWS EKS vs ECS Comparison](/posts/aws-eks-vs-ecs-comparison/) for weighing Kubernetes operational cost against managed ECS Fargate.
- [Architecting a 21-Service E-Commerce Platform in Go](/posts/architecting-21-service-ecommerce-golang-ddd/) for the service boundaries managed by this GitOps repository.
- [Go Microservices Production Guide](/posts/go-microservices/) for the runtime architecture running inside these pods.

{{< author-cta >}}

## Explore by Category

- [DevOps](/categories/devops/) — every in-depth article published on this topic.
- [Engineering](/categories/engineering/) — every in-depth article published on this topic.
