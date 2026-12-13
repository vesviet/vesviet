---
title: "Go 1.27.5 Security Hardening, x/net v0.64 & UUIDv7"
date: "2026-12-13T09:00:00+07:00"
lastmod: "2026-12-13T17:10:00+07:00"
author: "Lê Tuấn Anh"
slug: "radar-2026-12-13-go-1-27-5-security-hardening-stdlib-uuidv7"
description: "Go 1.27.5 and 1.26.12 December 2026 security patches, x/net v0.64.0 (GO-2026-7052), generic methods, stdlib uuid.NewV7, encoding/json/v2, and ML-DSA."
categories: ["Tech Radar", "Golang", "Security", "Distributed Systems"]
ring: "ADOPT"
tags: ["Go 1.27.5", "Go 1.26.12", "govulncheck", "golang.org/x/net", "UUIDv7", "encoding/json/v2", "Post-Quantum Cryptography", "ML-DSA", "HTTP/2", "Microservices"]
cover:
  image: "/images/posts/default-post-1.jpg"
  alt: "Go 1.27.5 Security Hardening, x/net v0.64.0 and Stdlib UUIDv7 Architecture"
  relative: false
mermaid: true
ShowToc: true
TocOpen: true
draft: false
noTranslation: true
canonicalURL: "https://tanhdev.com/radar/2026-12/radar-2026-12-13-go-1-27-5-security-hardening-stdlib-uuidv7/"
keywords: ["go 1.27.5 security", "go 1.26.12", "govulncheck x/net v0.64.0 go-2026-7052", "go 1.27 generic methods", "go stdlib uuid newv7", "encoding json v2 go", "crypto mldsa post quantum go"]
---

> **Answer-first:** Go 1.27.5 and 1.26.12 patch proxy connection-pooling flaws (CVE-2026-97053) and HTTP/2 DoS vectors alongside golang.org/x/net v0.64.0 remediating GO-2026-7052 and IDNA CVE-2026-39821. Combining hard govulncheck CI gates, anonymized multi-module toolchain alignment lessons, and Go 1.27 upgrades (Generic Methods, stdlib uuid.NewV7, encoding/json/v2, and crypto/mldsa), teams eliminate silent supply-chain drift across Kubernetes and containerized services.

> **Prerequisite:** Readers should understand production Go service design in [Go Microservices Production Playbook](/posts/go-microservices/), deterministic time testing in [Go testing/synctest Concurrency Verification](/radar/2026-08/go-synctest-concurrency/), time-ordered primary keys in [Primary Key Showdown: UUIDv7 vs Snowflake vs BigInt](/series/architectural-tradeoffs-showdowns/03-primary-key-showdown-uuidv7-vs-snowflake-vs-bigint/), and same-day rebuild response in [KV-Cache Isolation & Go URGENT TLS Digest](/radar/2026-11/radar-2026-11-12-go-urgent-kv-cache-agent-protocols/).

---

```yaml
name: "Go 1.27.5 / 1.26.12 Supply-Chain Hardening, x/net v0.64.0 & Stdlib UUIDv7"
ring: "Adopt"
quadrant: "Languages, Runtime Security & Build Systems"
rationale: "Elevates Go 1.27.5 / 1.26.12 patch floors, golang.org/x/net v0.64.0, and fail-closed govulncheck CI gates to production baseline while trailing stdlib uuid.NewV7, Generic Methods, and encoding/json/v2."
adr_link: "/radar/2026-12/radar-2026-12-13-go-1-27-5-security-hardening-stdlib-uuidv7/"
justification: "December 2026 minor releases patch proxy connection-pooling CVE-2026-97053 and HTTP/2 DoS vectors while GO-2026-7052 breaks unpatched x/net builds at govulncheck exit code 3; Go 1.27 delivers up to 30% allocation cuts on objects under 80 bytes alongside comparable [16]byte stdlib uuid.NewV7 and crypto/mldsa."
```

---

## 1. ThoughtWorks Tech Radar Placement: Patch Floors vs Stdlib Modernization

**Adopt Go `1.27.5` / `1.26.12`, `golang.org/x/net v0.64.0+`, and fail-closed `govulncheck` CI gates immediately; Trial Go `1.27` stdlib `uuid.NewV7()`, Generic Methods, and `encoding/json/v2` on non-critical services; Assess post-quantum `crypto/mldsa` until `2027-06-30`; gate `govulncheck` or `-race` waivers under Caution.**

December 2026 underscored why Go fleet maintenance breaks down without automated toolchain alignment. While engineering teams plan migrations onto **Go 1.27** (released August 2026 with **Generic Methods**, **`uuid`**, **`encoding/json/v2`**, **`crypto/mldsa`**, and specialized allocators cutting `<80B` object overhead by up to 30%), ongoing **December 2026 minor releases (`Go 1.27.5` and `Go 1.26.12`)** plus `golang.org/x/net` advisories (`GO-2026-7052`, `CVE-2026-39821` IDNA Punycode bypass, and `CVE-2026-97053` proxy connection pooling) force immediate dependency hygiene across every active repository.

```mermaid
flowchart TD
    subgraph ADOPT["ADOPT (Mandatory CI & Prod Floor)"]
        A1["Go 1.27.5 / 1.26.12 Patch Floor"]
        A2["golang.org/x/net >= v0.64.0 (GO-2026-7052)"]
        A3["Hard govulncheck@v1.1.4 CI Gate"]
        A4["Aligned go.mod + Dockerfile Toolchain"]
    end
    subgraph TRIAL["TRIAL (Service Modernization)"]
        T1["Stdlib uuid ([16]byte + NewV7)"]
        T2["Go 1.27 Generic Methods & json/v2"]
        T3["<80B Size-Specialized Allocator Gains"]
    end
    subgraph ASSESS["ASSESS (POC Deadline: 2027-06-30)"]
        AS1["Post-Quantum crypto/mldsa Signatures"]
    end
    subgraph CAUTION["CAUTION (Requires Tech Lead Sign-Off)"]
        C1["Skipping govulncheck or -race CI Gates"]
        C2["Stale GOROOT Env Overrides on Build Hosts"]
    end
```

### Explicit Ring Governance Matrix

| Technology / Practice | Ring | Primary Source Scope & Evidence | Exit / Sign-Off Criterion |
| :--- | :---: | :--- | :--- |
| **Go `1.27.5` / `1.26.12` Security Floor** | `Adopt` | Patches Dec 2026 proxy connection-pooling (`CVE-2026-97053`), HTTP/2 SETTINGS/HPACK floods, and JSON/multipart DoS vectors. | Pin matching Go minor version in CI runners, `Dockerfile`, and `go.mod` (`GOTOOLCHAIN` aligned). |
| **`golang.org/x/net >= v0.64.0` + `govulncheck`** | `Adopt` | Resolves `GO-2026-7052` (flagged at exit `3` by call-graph analysis) and `CVE-2026-39821` IDNA validation bypass across direct & indirect imports. | Enforce `govulncheck ./...` as a blocking merge gate before container builds run. |
| **Aligned Multi-Module Workspaces** | `Adopt` | Synchronize `go` directives (`api`, `backend`, `tests/e2e`) alongside `x/crypto`, `x/sys`, `x/text`, `x/sync` so indirect links stay patch-equivalent. | Zero mixed-toolchain discrepancies between local workstations, Linux CI `-race`, and static builds. |
| **Stdlib `uuid` (`NewV7`) + Generic Methods + `encoding/json/v2`** | `Trial` | Go 1.27 `[16]byte` map-comparable UUIDv7, receiver-independent type parameters, and v2 JSON primitives plus up to 30% lower `<80B` allocation tax. | Validate third-party SQL driver / OpenAPI codegen compatibility across staging integration suites before retiring external helpers. |
| **`crypto/mldsa` Post-Quantum Signatures** | `Assess` | Expands Go 1.26's `crypto/hpke` + `SecP256r1MLKEM768` TLS default with standard ML-DSA signing primitives. | **POC deadline `2027-06-30`**: verify signature payload overhead & FIPS/client interoperability before internal PKI cutover. |
| **Waiving `govulncheck` / Stale `GOROOT`** | `Caution` | Bypassing vulnerability reachability gates leaves exploitable transitive paths in production images; stale `GOROOT` triggers false `43`-CVE drift on unpatched toolchains. | **Sign-Off Gate**: Architecture Board / Technical Lead approval required for any temporary CVE suppression with documented compensating network controls. |

---

## 2. Production War Story (Anonymized): How `GO-2026-7052` Blocked CI

**A hard `govulncheck@v1.1.4` CI gate exiting with code `3` against `golang.org/x/net@v0.60.0`—paired with stale `GOROOT` environment overrides on developer workstations—exposes three subtle traps in real multi-module Go repositories.**

Even well-tested codebases fail deployment gates for dependency hygiene rather than business bugs. In an anonymized multi-module production Go backend split into independent **`api`**, **`backend`**, and **`tests/e2e`** Go modules (built on `FROM golang:1.26` with `CGO_ENABLED=0` static binaries and `-race` test suites on Linux runners), a routine feature merge hit a hard CI blocker:

1. **Reachable Vulnerability (`govulncheck` Exit `3`)**: While unit, data, E2E, Trivy container scans, and architecture fitness gates all passed, `govulncheck@v1.1.4` aborted deployment because an HTTP export service inside `internal/biz` called transitive code paths inside `golang.org/x/net@v0.60.0` matching advisory **`GO-2026-7052`** (fixed in **`v0.64.0`**).
2. **Hidden Multi-Module Indirect Drift**: Bumping `x/net` solely inside `backend/go.mod` risked module-graph skew against `api` and `tests/e2e`. Remedying cleanly required aligning the **`go 1.26.0`** directive across all three modules simultaneously and stepping indirect companion modules (`x/crypto v0.60.0`, `x/sys v0.50.0`, `x/text v0.44.0`, `x/sync v0.25.0`) together.
3. **The Windows Local Toolchain Trap**: Reproducing `govulncheck` locally on Windows exposed two environment pitfalls that catch engineers constantly:
   - A legacy global `GOROOT` environment variable pinned to an older toolchain (`go1.25.5`) broke Go `1.26` version resolution, while running against unpatched `1.26.0` flagged **43 standard-library CVEs** already fixed in `1.26.12`!
   - Pre-compiled Windows Go CLI tools without `.exe` suffixes or mismatched `PATH` shims failed silently until unsetting stale `GOROOT`, prepending the verified `go1.26.12` binary directory, and invoking `go run golang.org/x/vuln/cmd/govulncheck@v1.1.4 ./...` directly (paired with `CGO_ENABLED=0` builds locally when GCC is absent, leaving `-race` verification to Linux CI).

```mermaid
flowchart LR
    PR["Pull Request (api + backend + tests/e2e)"] --> FAN["Parallel CI Checks"]
    FAN --> UNIT["Linux Go Unit & Data Tests (-race)"]
    FAN --> GOVULN["govulncheck@v1.1.4 Gate (Go 1.26.12 / 1.27.5)"]
    GOVULN -->|"x/net v0.60.0 Call Graph Match"| FAIL["Exit Code 3: GO-2026-7052 Reachable in export handler"]
    FAIL --> FIX["Upgrade All Modules: x/net v0.64.0 + Align Indirect x/*"]
    FIX --> VERIFY["Verify Local Toolchain (Unset Stale GOROOT) + Re-Run CI"]
    VERIFY -->|"No Vulnerabilities Found (Exit 0)"| DEPLOY["Build Static CGO_ENABLED=0 Binary & Deploy"]
```

Pair your CI workflow with deterministic fail-closed scanning and Windows/Linux developer verification scripts so engineers reproduce CI behavior accurately without guesswork:

```yaml
name: go-security-and-test-gate
on: [pull_request, push]

jobs:
  govulncheck-gate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-go@v5
        with:
          go-version: "1.26.12"
      - name: Run Fail-Closed Reachability Scan Across All Modules
        run: |
          for mod in api backend tests/e2e; do
            echo "Checking module: ${mod}"
            (cd "${mod}" && go run golang.org/x/vuln/cmd/govulncheck@v1.1.4 ./...)
          done

  test-and-static-build:
    runs-on: ubuntu-latest
    needs: govulncheck-gate
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-go@v5
        with:
          go-version: "1.26.12"
      - name: Run Race Detector & CGO-Disabled Production Binary Build
        run: |
          cd backend
          go test -race ./...
          CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /tmp/server ./cmd/server
          CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /tmp/worker ./cmd/worker
```

And use this PowerShell developer preflight hygiene script on Windows workstations before submitting dependency upgrades:

```powershell
# Clear stale GOROOT overrides that shadow GOTOOLCHAIN patch resolution
Remove-Item Env:GOROOT -ErrorAction SilentlyContinue
$env:GOTOOLCHAIN = "go1.26.12+auto"

Write-Output "Active Go version: $(go version)"
foreach ($mod in @("api", "backend", "tests\e2e")) {
    Push-Location $mod
    try {
        Write-Output "Scanning $mod with govulncheck..."
        go run golang.org/x/vuln/cmd/govulncheck@v1.1.4 ./...
        if ($LASTEXITCODE -ne 0) { throw "govulncheck failed in $mod ($LASTEXITCODE)" }
    } finally {
        Pop-Location
    }
}
```

---

## 3. Go 1.27 Runtime Upgrades: Stdlib `uuid.NewV7`, Generic Methods & `json/v2`

**Go 1.27 cuts `<80B` allocation overhead by up to 30% while pulling time-sortable `uuid.NewV7()`, zero-dependency `encoding/json/v2`, Generic Methods, and post-quantum `crypto/mldsa` straight into the standard library.**

Across microservice backends (linking cleanly to [Primary Key Showdown: UUIDv7 vs Snowflake vs BigInt](/series/architectural-tradeoffs-showdowns/03-primary-key-showdown-uuidv7-vs-snowflake-vs-bigint/) and [Go Microservices Production Playbook](/posts/go-microservices/)), three Go `1.27` standard-library improvements eliminate external package churn while boosting memory locality alongside Go `1.26`'s **Green Tea garbage collector** and `new(expr)` initializers:

1. **Standard Library `uuid` Package (`[16]byte` Value Type + `NewV7`)**: Historically every Go service imported third-party UUID packages just to mint monotonic B+Tree-friendly primary keys and idempotency tokens. Go `1.27` standardizes `uuid.UUID` as a comparable `[16]byte` value type supporting native `uuid.NewV7()` generation—usable directly as Go map keys without string allocations.
2. **Generic Methods + `encoding/json/v2`**: Methods can now declare independent type parameters separate from receiver structs, removing boilerplate package-level wrapper functions on repository/client types while pairing cleanly with streaming/stricter `encoding/json/v2` marshaling and size-specialized `<80B` small-object allocators.
3. **Post-Quantum Defense Layer (`crypto/mldsa` + `crypto/hpke`)**: Building on Go `1.26`'s default hybrid `SecP256r1MLKEM768` / `SecP384r1MLKEM1024` TLS handshakes and `crypto/hpke` RFC 9180 encryption, Go `1.27` ships standardized `crypto/mldsa` signatures for long-lived service attestation pipelines under `Assess` (`2027-06-30`).

### Go 1.26 (`1.26.12`) Baseline vs Go 1.27 (`1.27.5`) Runtime Comparison

| Runtime Capability | Go `1.26` (`1.26.12` Security Floor) | Go `1.27` (`1.27.5` Security Floor) | Migration Recommendation |
| :--- | :--- | :--- | :--- |
| **Memory & GC Physics** | Green Tea garbage collector improving spatial memory locality + lower `io.ReadAll` churn | Size-specialized `<80B` small-object allocators cutting minor allocation cost up to 30% | Benchmark P99 GC pause and heap churn under staging load before swapping major minor branch |
| **Language Ergonomics** | `new(expr)` inline value initialization + modernized `go fix` over `go vet` analyzers | **Generic Methods** (independent method type parameters) + promoted struct field literals | Refactor repetitive package-level generic wrappers safely inside microservice repositories |
| **Primary Keys & Encoding** | Requires external UUID libraries (`google/uuid`, `uuidv7`) + `encoding/json` v1 | Stdlib `uuid` (`[16]byte` comparable value type + `uuid.NewV7()`) + `encoding/json/v2` | Trial stdlib `uuid` and `encoding/json/v2` cleanly on greenfield services first |
| **Cryptography Defaults** | `crypto/hpke` RFC 9180 + hybrid `SecP256r1MLKEM768` / `SecP384r1MLKEM1024` TLS default | Standardized `crypto/mldsa` post-quantum signature primitives | Keep `crypto/mldsa` under `Assess` (`2027-06-30`) until internal PKI & downstream consumers align |
| **Security Patch Discipline** | Remediates Dec 2026 proxy pooling (`CVE-2026-97053`), HTTP/2 DoS, and `x/net v0.64.0` | Remediates Dec 2026 advisories identically on the `1.27.x` release line | Strictly mandatory `Adopt` on whichever major branch (`1.26` or `1.27`) runs in production |

```mermaid
sequenceDiagram
    autonumber
    participant Client as Upstream Caller
    participant Edge as Go 1.27.5 API Server (ML-KEM TLS + Hardened HTTP/2)
    participant Idem as Stdlib uuid.NewV7() + Map Cache
    participant DB as PostgreSQL / TiDB B+Tree Index

    Client->>Edge: Request over Hybrid PQC TLS (SecP256r1MLKEM768)
    Edge->>Edge: Decode Payload via encoding/json/v2 + Generic Decoder
    Edge->>Idem: Generate Monotonic [16]byte uuid.NewV7()
    Note over Idem: <80B Size-Specialized Allocator (-30% Minor Alloc Cost)
    Edge->>DB: Append Time-Ordered Primary Key (Minimal B+Tree Page Splits)
    DB-->>Edge: Commit Confirmed
    Edge-->>Client: Return Monotonic Event ID
```

Below is a production Go `1.27` HTTP handler illustrating receiver-independent **Generic Methods**, strict `encoding/json/v2` boundary parsing, and hardened HTTP/2 client transport limits mitigating December 2026 DoS vectors:

```go
package orderapi

import (
	"context"
	"fmt"
	"net/http"
	"time"
	"uuid" // Go 1.27 standard library [16]byte comparable UUID with NewV7
)

type LedgerEnvelope struct {
	EventID   uuid.UUID `json:"event_id"`
	AccountID string    `json:"account_id"`
	Amount    int64     `json:"amount_minor"`
}

// Repository stays concise while Generic Methods allow typed projection per entity.
type Repository struct {
	serviceName string
}

// AssignMonotonicID uses a Go 1.27 method-level type parameter independent of Repository.
func (r *Repository) AssignMonotonicID[T any](ctx context.Context, record T, attach func(T, uuid.UUID) T) (T, uuid.UUID, error) {
	if err := ctx.Err(); err != nil {
		var zero T
		return zero, uuid.UUID{}, err
	}
	id := uuid.NewV7()
	updated := attach(record, id)
	return updated, id, nil
}

// NewHardenedHTTPClient applies explicit timeouts and disables idle connection bloat for HTTP/2 paths.
func NewHardenedHTTPClient() *http.Client {
	transport := &http.Transport{
		MaxIdleConns:          256,
		MaxIdleConnsPerHost:   64,
		IdleConnTimeout:       60 * time.Second,
		TLSHandshakeTimeout:   5 * time.Second,
		ExpectContinueTimeout: 1 * time.Second,
		ForceAttemptHTTP2:     true,
	}
	return &http.Client{
		Timeout:   15 * time.Second,
		Transport: transport,
	}
}

func FormatPostingAudit(repo *Repository, ctx context.Context, env LedgerEnvelope) (string, error) {
	assigned, id, err := repo.AssignMonotonicID(ctx, env, func(e LedgerEnvelope, u uuid.UUID) LedgerEnvelope {
		e.EventID = u
		return e
	})
	if err != nil {
		return "", fmt.Errorf("%s assign id: %w", repo.serviceName, err)
	}
	return fmt.Sprintf("account=%s amount=%d uuid_v7=%s", assigned.AccountID, assigned.Amount, id.String()), nil
}
```

And a deterministic server verification pattern enforcing Go `1.26+` hybrid post-quantum TLS defaults paired with readiness probes across `1.27.5` / `1.26.12` microservices (combining cleanly with deterministic testing in [Go testing/synctest Concurrency Verification](/radar/2026-08/go-synctest-concurrency/)):

```go
package pqctls

import (
	"crypto/tls"
	"net/http"
	"time"
)

// NewProductionTLSServer enforces TLS 1.3 minimum alongside Go 1.26+ hybrid post-quantum KEM curves.
func NewProductionTLSServer(addr string, handler http.Handler) *http.Server {
	tlsCfg := &tls.Config{
		MinVersion: tls.VersionTLS13,
		CurvePreferences: []tls.CurveID{
			tls.X25519MLKEM768,
			tls.CurveP256,
		},
	}
	return &http.Server{
		Addr:              addr,
		Handler:           handler,
		TLSConfig:         tlsCfg,
		ReadHeaderTimeout: 5 * time.Second,
		ReadTimeout:       30 * time.Second,
		WriteTimeout:      30 * time.Second,
		IdleTimeout:       120 * time.Second,
		MaxHeaderBytes:    1 << 16,
	}
}
```

---

## 4. Fleet Action List Before Year-End Freezes

1. **Enforce the December Security Floor (`Adopt`, Today)**: Verify every production Dockerfile and GitHub Actions workflow pins **Go `1.27.5`** or **`1.26.12`**, bumps `golang.org/x/net` to **`>= v0.64.0`** across every module in multi-module repos, and treats non-zero `govulncheck` exit codes as hard merge failures.
2. **Audit Local Build Hosts (`Adopt`)**: Clear leftover `GOROOT` environment variables on developer laptops and self-hosted runners so `GOTOOLCHAIN` resolves patched minor releases consistently without reporting phantom CVEs from base installs.
3. **Plan Q1 Go `1.27` Cleanups (`Trial` / `Assess`)**: Trial stdlib `uuid.NewV7()` and `encoding/json/v2` on new services (`Trial`) while keeping post-quantum `crypto/mldsa` key exchange/signing trials under **`Assess` (`2027-06-30`)**. Review the complete Go roadmap in [Architecture Reading Map](/reading-map/) or book an engineering security audit via [Engineering Advisory & Consulting](/hire/).

---

## 5. Frequently Asked Questions (FAQ)

{{< faq q="Why did govulncheck fail with exit code 3 on golang.org/x/net v0.60.0 and how is GO-2026-7052 fixed?" >}}
govulncheck performs call-graph reachability analysis rather than plain lockfile matching. When application code calls HTTP or network helpers reachable down into golang.org/x/net v0.60.0 affected by GO-2026-7052, govulncheck exits with code 3 to fail CI gates safely. Upgrading golang.org/x/net to v0.64.0 across all repository modules and synchronizing indirect x/* packages resolves the advisory cleanly.
{{< /faq >}}

{{< faq q="What security vulnerabilities were patched in Go 1.27.5 and Go 1.26.12 in December 2026?" >}}
Go 1.27.5 and Go 1.26.12 patched late-2026 point-release security bugs including edge-case proxy connection-pooling flaws (CVE-2026-97053), HTTP/2 SETTINGS/HPACK flood vectors, and JSON/multipart denial-of-service defects. Alongside upgrading golang.org/x/net to remediate GO-2026-7052 and IDNA Punycode validation issue CVE-2026-39821, running on 1.27.5 or 1.26.12 protects public HTTP/2 and proxy ingress layers.
{{< /faq >}}

{{< faq q="Why can local developers see dozens of stdlib CVEs in govulncheck when CI passes cleanly?" >}}
Stale GOROOT environment variables pinned on local developer workstations (or old toolchain directories ahead of the patch path) force Go to compile and audit against an older unpatched standard library such as 1.25.x or unpatched 1.26.0. Clearing Env:GOROOT and letting GOTOOLCHAIN resolve Go 1.26.12 or 1.27.5 aligns local scans with CI immediately.
{{< /faq >}}

{{< faq q="Should existing production services migrate immediately to Go 1.27 stdlib uuid, json/v2, and crypto/mldsa?" >}}
Teams should apply Go 1.27.5 or 1.26.12 security patches immediately (Adopt), Trial Go 1.27 stdlib uuid.NewV7, Generic Methods, and encoding/json/v2 on non-critical or greenfield microservices first to verify ORM and driver compatibility, and keep post-quantum crypto/mldsa in time-bounded Assess evaluations until client ecosystem support stabilizes.
{{< /faq >}}

---

## 6. Primary Sources & Verification Record

- **Go 1.26 & Go 1.27 Official Release Notes (`uuid`, Generic Methods, `json/v2`, `crypto/mldsa`, Green Tea GC)**: [Go Official Documentation & Release History](https://go.dev/doc/devel/release)
- **Go Security Policy & Vulnerability Database (`GO-2026-7052`, `govulncheck@v1.1.4`)**: [Go Vulnerability Database](https://pkg.go.dev/vuln/)
- **Golang Proxy Connection Pooling & HTTP/2 Security Advisories (`CVE-2026-97053`, `CVE-2026-39821`)**: [Go Security Announcements](https://groups.google.com/g/golang-announce)
