---
title: "Part 2: Rush Monorepo — Managing 21 Go & 2 Next.js Apps"
date: 2026-04-10T10:00:00+07:00
lastmod: "2027-01-01T17:00:00+07:00"
author: "Lê Tuấn Anh"
description: "Why Rush beats Nx and Turborepo for a Go + Next.js monorepo: strict dependency governance, incremental builds, and auto-generated TypeScript SDKs."
categories: ["Series", "Software Engineering", "Backend Architecture"]
tags: ["Golang", "Next.js", "Protobuf", "Rush Monorepo", "pnpm"]
series: ["composable-commerce-migration"]
weight: 3
slug: "part-2-rush-monorepo"
canonicalURL: "https://tanhdev.com/series/composable-commerce-migration/part-2-rush-monorepo/"
ShowToc: true
TocOpen: true
draft: false
cover:
  image: "/images/posts/default-post.png"
  alt: "Part 2: Rush Monorepo — Managing 21 Go & 2 Next.js Microservices"
  relative: false
keywords: ["rush monorepo golang", "polyglot monorepo pnpm", "buf protobuf monorepo", "composable commerce rush"]
mermaid: true
---

[← Previous Chapter: Part 1: Decomposing Magento into 21 Services with DDD](/series/composable-commerce-migration/part-1-ddd-bounded-contexts/) | [Series Hub](/series/composable-commerce-migration/) | [Next Chapter: Part 3: Go + Kratos v2 Framework Deep Dive →](/series/composable-commerce-migration/part-3-golang-kratos/)

---

> **Answer-first:** Governing a polyglot monorepo containing 21 Go microservices and 2 Next.js frontends with Microsoft Rush enforces single-version dependency governance, eliminates phantom packages through strict pnpm isolation, enables selective incremental CI builds, and automates TypeScript SDK generation directly from Protocol Buffers contracts so backend and frontend teams never drift apart during rapid parallel delivery.

> **Prerequisite:** Familiarity with [Part 1: DDD Bounded Contexts](/series/composable-commerce-migration/part-1-ddd-bounded-contexts/), Node.js package managers (`pnpm`), Go modules (`go.mod` / `go.work`), and CI pipeline dependency graphs.

---

When you own 21 Go microservices and two production frontend applications, the first infrastructure decision is not Kubernetes or service mesh tuning—it is **how you organize and govern the source code itself**.

Two naive layouts break almost immediately:

- **Polyrepo (23+ separate Git repositories):** Updating a single field on `CreateOrderRequest` forces coordinated pull requests across `order-service`, `checkout-service`, `api-client`, `storefront`, and `admin-dashboard`. Version drift turns routine feature releases into integration archaeology.
- **Unstructured monorepo:** Dumping everything into one folder without strict isolation lets packages import undeclared transitive dependencies. Builds pass on a senior engineer's laptop because a package happened to sit inside the root `node_modules`, then fail mysteriously inside a clean CI container.

Microsoft Rush paired with `pnpm` and Go workspaces solves both problems without forcing Go services to pretend they are npm packages. For the surrounding platform architecture, revisit [architecting a 21-service e-commerce platform with Go and DDD](/posts/architecting-21-service-ecommerce-golang-ddd/) and our [Go microservices guide](/posts/go-microservices/).

<!--more-->

> **Scope note:** Rush strictly governs the TypeScript and Next.js dependency graph. Go microservices keep independent `go.mod` modules linked locally via `go.work` and orchestrated in CI through Rush bulk commands.

## 1. Why Rush Beats Nx and Turborepo at Enterprise Scale

Evaluating monorepo tools requires weighing governance strictness against setup ergonomics:

| Capability | Microsoft Rush | Nx | Turborepo |
| :--- | :--- | :--- | :--- |
| **Global dependency governance** | Enforced via `common-versions.json` | Optional / per-project rules | Optional / per-project rules |
| **Phantom dependency prevention** | Strict `pnpm` symlink isolation | Configurable | Strict with `pnpm` |
| **Polyglot (Go + TypeScript)** | Native custom bulk commands | Plugin-based executors | JS/TS-first (custom wrappers) |
| **Internal package publishing** | First-class `rush publish` workflow | Plugin required | Manual tooling |
| **Remote build cache** | Built-in (`build-cache.json`) | Nx Cloud (commercial/self-host) | Vercel Remote Cache |
| **Learning curve** | Steeper initial setup | Moderate | Low |

Two concrete requirements drove our decision:

1. **Strict version pinning via `common-versions.json`:** When both `apps/storefront` and `apps/admin-dashboard` consume `@composable/ui-components` and `@composable/api-client`, allowing one app to silently drift onto a mismatched React or TanStack Query major version creates duplicate runtime contexts and hydration failures. Rush rejects mismatched versions automatically during `rush add` and `rush install`.
2. **Eliminating phantom dependencies:** Magento's PHP ecosystem already taught our team the cost of implicit coupling—extensions relying on packages pulled transitively by another vendor module. Rush's strict `pnpm` isolation guarantees that a package can import **only** dependencies explicitly listed in its own `package.json`.

## 2. Repository Layout and Dependency Graph

```text
composable-commerce/
├── rush.json                        # Rush version, pnpm version, project registry
├── go.work                          # Local Go 1.25 workspace linking all 21 services
├── buf.yaml                         # Protobuf lint & breaking-change rules
├── buf.gen.yaml                     # Codegen config: Go + TypeScript ConnectRPC SDK
├── common/                          # Rush-managed config (do not edit temp/ by hand)
│   ├── config/rush/
│   │   ├── common-versions.json     # Pinned shared dependency versions
│   │   ├── command-line.json        # Custom bulk/global commands (build:go, test:go)
│   │   └── build-cache.json         # S3/GCS remote build cache config
│   └── temp/                        # Ephemeral Rush state (gitignored)
├── apps/
│   ├── storefront/                  # Next.js 15 App Router SSR storefront
│   └── admin-dashboard/             # React internal operations console
├── packages/
│   ├── ui-components/               # Shared Radix + Tailwind component library
│   ├── api-client/                  # Auto-generated TypeScript SDK from .proto files
│   │   └── generated/               # Read-only codegen output (checked in CI)
│   └── utils/                       # Currency, date, and validation helpers
└── services/
    ├── order-service/               # Independent go.mod (Kratos v2)
    ├── catalog-service/             # Independent go.mod (Kratos v2)
    ├── pricing-service/             # Independent go.mod (Kratos v2)
    └── ...                          # 21 total bounded-context Go services
```

The dependency graph below makes clear which edges trigger rebuilds when a pull request lands:

```mermaid
flowchart TD
    PROTO["Protobuf Contracts (services/*/api/**/*.proto)"]
    BUF["buf generate (buf.gen.yaml)"]
    SDK["@composable/api-client"]
    UTILS["@composable/utils"]
    UI["@composable/ui-components"]
    SF["@composable/storefront (Next.js)"]
    ADM["@composable/admin-dashboard (React)"]
    GOWORK["go.work (21 Go 1.25 Modules)"]
    GOSVC["Compiled Go Binaries (order, catalog, payment...)"]

    PROTO --> BUF
    BUF --> SDK
    PROTO -->|"protoc-gen-go / kratos"| GOSVC
    UTILS --> SDK
    UTILS --> UI
    SDK --> SF
    SDK --> ADM
    UI --> SF
    UI --> ADM
    GOWORK --> GOSVC
```

A change inside `packages/ui-components/Button.tsx` rebuilds `ui-components`, `storefront`, and `admin-dashboard`—never `api-client` and never any of the 21 Go services.

## 3. Core Configuration Files

### `rush.json` and `command-line.json`

`rush.json` registers only packages carrying a `package.json`:

```json
{
  "$schema": "https://developer.microsoft.com/json-schemas/rush/v5/rush.schema.json",
  "rushVersion": "5.150.0",
  "pnpmVersion": "11.0.0",
  "nodeSupportedVersionRange": ">=20.18.0 <24.0.0",
  "projects": [
    { "packageName": "@composable/storefront", "projectFolder": "apps/storefront" },
    { "packageName": "@composable/admin-dashboard", "projectFolder": "apps/admin-dashboard" },
    { "packageName": "@composable/ui-components", "projectFolder": "packages/ui-components" },
    { "packageName": "@composable/api-client", "projectFolder": "packages/api-client" },
    { "packageName": "@composable/utils", "projectFolder": "packages/utils" }
  ]
}
```

Go services are orchestrated cleanly through `common/config/rush/command-line.json` as parallel global or bulk commands:

```json
{
  "$schema": "https://developer.microsoft.com/json-schemas/rush/v5/command-line.schema.json",
  "commands": [
    {
      "commandKind": "global",
      "name": "build:go",
      "summary": "Compile all 21 Go microservices",
      "safeForSimultaneousRushProcesses": true,
      "shellCommand": "go build ./services/..."
    },
    {
      "commandKind": "global",
      "name": "test:go",
      "summary": "Run Go unit tests with race detector",
      "safeForSimultaneousRushProcesses": true,
      "shellCommand": "go test -race -count=1 ./services/..."
    },
    {
      "commandKind": "global",
      "name": "proto:check",
      "summary": "Lint protos and fail if generated SDK drifts",
      "safeForSimultaneousRushProcesses": true,
      "shellCommand": "buf lint && buf generate && git diff --exit-code packages/api-client/generated"
    }
  ]
}
```

### `go.work` for Independent Go Modules

Using `go.work` lets engineers refactor the shared `common` library and test `order-service` against it immediately on disk without pushing temporary Git tags:

```text
// go.work
go 1.25.0

use (
	./services/common
	./services/gateway-service
	./services/catalog-service
	./services/pricing-service
	./services/promotion-service
	./services/checkout-service
	./services/order-service
	./services/payment-service
	./services/warehouse-service
)
```

> **CI invariant:** Always commit `go.work` only for local developer ergonomics (or verify CI builds each service with `GOWORK=off` inside its own folder). Building with `GOWORK=off` ensures every microservice's `go.mod` and `go.sum` stay 100% self-contained and reproducibly deployable into its own Docker image.

### `common/config/rush/common-versions.json`

```json
{
  "preferredVersions": {
    "typescript": "~5.7.0",
    "react": "^19.0.0",
    "react-dom": "^19.0.0",
    "next": "^15.2.0",
    "@tanstack/react-query": "^5.66.0",
    "zod": "^3.24.0",
    "tailwindcss": "^3.4.17",
    "@radix-ui/react-dialog": "^1.1.6"
  },
  "allowedAlternativeVersions": {}
}
```

When a developer runs `rush add -p react@18.3.1` in `apps/admin-dashboard`, Rush blocks the install until the version aligns with `preferredVersions` or receives explicit architectural approval inside `allowedAlternativeVersions`.

## 4. The `api-client` Bridge: Go Protobuf → TypeScript SDK

The highest-leverage invariant in the entire repository is **single-source contract generation**. Engineers never hand-write TypeScript request/response interfaces duplicating Go structs:

```yaml
# buf.gen.yaml
version: v2
plugins:
  - local: protoc-gen-es
    out: packages/api-client/generated
    opt: target=ts
  - local: protoc-gen-connect-es
    out: packages/api-client/generated
    opt: target=ts
inputs:
  - directory: services
    paths:
      - "order-service/api"
      - "catalog-service/api"
      - "pricing-service/api"
      - "checkout-service/api"
```

When the backend adds a required `idempotencyKey` field or modifies a `Money` payload, running `buf generate` updates `packages/api-client/generated/` immediately. TypeScript fails to compile anywhere the storefront forgets to handle the new field:

```typescript
// apps/storefront/src/lib/place-order.ts
import { createClient } from "@connectrpc/connect";
import { createConnectTransport } from "@connectrpc/connect-web";
import { OrderService, type CreateOrderRequest } from "@composable/api-client/order/v1";

const transport = createConnectTransport({
  baseUrl: process.env.NEXT_PUBLIC_GATEWAY_URL ?? "https://api.example.com",
});

export const orderClient = createClient(OrderService, transport);

export async function submitOrder(
  customerId: string,
  items: Array<{ productId: string; quantity: number; currency: string; units: bigint; nanos: number }>,
  shippingAddressId: string,
) {
  const payload: CreateOrderRequest = {
    customerId,
    shippingAddressId,
    requestId: crypto.randomUUID(),
    items: items.map((item) => ({
      productId: item.productId,
      quantity: item.quantity,
      unitPrice: {
        currencyCode: item.currency,
        units: item.units,
        nanos: item.nanos,
      },
    })),
  };

  return orderClient.createOrder(payload);
}
```

### Automating Proto Drift Detection in Go (CI Guard)

Rather than trusting shell hooks alone, teams can run a small Go verifier inside CI that validates every `services/*/go.mod` stays isolated from sibling service internals (preventing accidental cross-service Go imports that break bounded-context decoupling):

```go
// tools/checkboundaries/main.go
package main

import (
	"bufio"
	"errors"
	"fmt"
	"io/fs"
	"os"
	"path/filepath"
	"strings"
)

const (
	modulePrefix = "gitlab.com/ta-microservices/"
	commonModule = "gitlab.com/ta-microservices/common"
)

func main() {
	if err := run("services"); err != nil {
		fmt.Fprintf(os.Stderr, "boundary check failed: %v\n", err)
		os.Exit(1)
	}
	fmt.Println("boundary check passed: zero forbidden cross-service Go imports")
}

func run(root string) error {
	var violations []string
	err := filepath.WalkDir(root, func(path string, d fs.DirEntry, walkErr error) error {
		if walkErr != nil {
			return walkErr
		}
		if d.IsDir() || d.Name() != "go.mod" {
			return nil
		}
		found, err := inspectGoMod(path)
		if err != nil {
			return fmt.Errorf("inspect %s: %w", path, err)
		}
		violations = append(violations, found...)
		return nil
	})
	if err != nil {
		return err
	}
	if len(violations) > 0 {
		return errors.New(strings.Join(violations, "\n"))
	}
	return nil
}

func inspectGoMod(modPath string) ([]string, error) {
	f, err := os.Open(modPath)
	if err != nil {
		return nil, err
	}
	defer func() {
		if closeErr := f.Close(); closeErr != nil {
			fmt.Fprintf(os.Stderr, "close %s: %v\n", modPath, closeErr)
		}
	}()

	var currentModule string
	var violations []string
	scanner := bufio.NewScanner(f)
	for scanner.Scan() {
		line := strings.TrimSpace(scanner.Text())
		if strings.HasPrefix(line, "module ") {
			currentModule = strings.TrimSpace(strings.TrimPrefix(line, "module "))
			continue
		}
		if strings.Contains(line, modulePrefix) && !strings.HasPrefix(line, "module ") {
			fields := strings.Fields(line)
			for _, field := range fields {
				if strings.HasPrefix(field, modulePrefix) && field != commonModule && field != currentModule {
					violations = append(violations, fmt.Sprintf("%s imports forbidden sibling module %s", modPath, field))
				}
			}
		}
	}
	if err := scanner.Err(); err != nil {
		return nil, err
	}
	return violations, nil
}
```

## 5. Selective Incremental Builds and Remote Caching in CI

Monorepos pay off when CI rebuilds only the subgraph touched by a pull request:

| Change Scenario | Packages Rebuilt | Typical Cold CI Time | With Rush Selective + Cache |
| :--- | :--- | :--- | :--- |
| Edit `packages/ui-components/Button.tsx` | 3 (`ui-components`, `storefront`, `admin`) | ~6m 40s | **~1m 15s** |
| Edit `services/order-service/internal/biz/order.go` | 1 (`order-service`) | ~8m 10s | **~48s** |
| Edit `order.proto` (contract change) | `order-service`, `api-client`, 2 frontends | ~8m 10s | **~2m 05s** |
| Edit `packages/utils/src/money.ts` | 4 JS/TS packages | ~6m 40s | **~1m 30s** |

```bash
# Build everything on main branch releases
rush build

# Build only storefront and its upstream dependencies
rush build --to @composable/storefront

# Build api-client and every downstream app consuming it
rush build --from @composable/api-client

# Execute only tests affected by changes since origin/main
rush test --impacted-by origin/main
```

## 6. Strangler Fig Routing at the Frontend Layer

The Rush monorepo mirrors backend Strangler Fig phases on the web tier as well. During Phase 1 (read-only cutover), the CDN and Next.js proxy split routes cleanly:

```mermaid
flowchart LR
    USER["Browser / Mobile Web"] --> CDN["Edge CDN / WAF"]
    CDN -->|"GET /products/*, /categories/*"| NEXT["Next.js Storefront (apps/storefront)"]
    CDN -->|"GET /checkout/*, POST /*"| MAG["Legacy Magento 2 Frontend"]
    NEXT -->|"Unmigrated Fallback Rewrite"| MAG
    NEXT -->|"ConnectRPC / REST"| GW["API Gateway (:8000)"]
```

```typescript
// apps/storefront/next.config.ts
import type { NextConfig } from "next";

const magentoOrigin = process.env.MAGENTO_URL;
if (!magentoOrigin) {
  throw new Error("MAGENTO_URL must be configured for Phase 1-2 Strangler Fig fallback rewrites");
}

const nextConfig: NextConfig = {
  async rewrites() {
    return {
      fallback: [
        {
          source: "/:path*",
          destination: `${magentoOrigin}/:path*`,
        },
      ],
    };
  },
};

export default nextConfig;
```

As each page moves into Next.js during Phase 2 and Phase 3, it automatically supersedes the fallback rule without requiring coordinated downtime or manual Apache/Nginx vhost surgery.

## 7. Production Docker Slicing and Remote Build Cache

Copying an entire monorepo into a container image bloats build contexts past 2 GB and invalidates layer caching on every unrelated commit. Instead, combine Rush's built-in S3-compatible remote build cache with `rush deploy` to isolate minimal runtime bundles per frontend app.

```json
// common/config/rush/build-cache.json
{
  "$schema": "https://developer.microsoft.com/json-schemas/rush/v5/build-cache.schema.json",
  "buildCacheEnabled": true,
  "cacheProvider": "amazon-s3",
  "s3Configuration": {
    "s3Region": "ap-southeast-1",
    "s3Bucket": "composable-rush-build-cache",
    "s3Prefix": "v1/",
    "isCacheWriteAllowed": false
  }
}
```

CI enables `RUSH_BUILD_CACHE_WRITE_ALLOWED=1` solely on protected `main` branch builds so developer laptops and pull requests pull trusted artifacts without poisoning shared cache entries.

```dockerfile
# apps/storefront/Dockerfile (minimal rush deploy multi-stage image)
FROM node:22-alpine AS builder
WORKDIR /repo
COPY . .
RUN npm install -g @microsoft/rush@5.150.0 \
 && rush install --purge \
 && rush build --to @composable/storefront \
 && rush deploy --project @composable/storefront --overwrite --target-folder /deploy

FROM node:22-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production
COPY --from=builder /deploy ./
USER node
EXPOSE 3000
CMD ["node", "apps/storefront/server.js"]
```

## 8. Operational Pitfalls to Watch

1. **Checking out `node_modules` drift in Docker builds:** Always use `rush deploy --project @composable/storefront` inside Dockerfiles instead of copying the entire workspace tree; `rush deploy` slices a minimal production bundle containing only declared runtime dependencies.
2. **Forgetting `GOWORK=off` in container builds:** If a developer modifies `services/common` locally without publishing a tagged release, `go build` succeeds locally via `go.work` and then fails inside CI. Run `GOWORK=off go build ./...` per service as a mandatory pull-request gate.
3. **Commit conflicts on generated SDK files:** Never allow manual edits inside `packages/api-client/generated/`. Enforce `buf generate && git diff --exit-code` so the contract remains strictly one-way from `.proto` to TypeScript.

## Next Steps

With repository structure and cross-language contract generation locked down, [Part 3: Go + Kratos v2 Framework Deep Dive](/series/composable-commerce-migration/part-3-golang-kratos/) opens up the anatomy of a single microservice—its 5-layer layout, compile-time Wire DI, dual HTTP/gRPC transports, and the shared `common` library that removed over 4,150 lines of boilerplate across the fleet.

## Frequently Asked Questions

{{< faq question="When is Microsoft Rush better than plain pnpm workspaces?" >}}
Plain pnpm workspaces work well when you maintain four or fewer packages and have minimal version governance friction. Rush earns its steeper setup cost at five or more packages, where global pinning via common-versions.json, strict phantom-dependency isolation, rush deploy container slicing, and S3-backed remote build caching prevent entire classes of production mismatch bugs.
{{< /faq >}}

{{< faq question="Are the 21 Go microservices part of Rush's dependency graph?" >}}
No. Rush only builds dependency graphs for projects containing a package.json file. Go microservices stay independent inside services/ with their own go.mod and go.sum files, linked locally via go.work and triggered from CI through Rush global commands such as rush build:go and rush test:go.
{{< /faq >}}

{{< faq question="What happens if an engineer edits a .proto file and skips running buf generate?" >}}
The generated TypeScript SDK inside packages/api-client/generated/ becomes stale relative to the Go service contract. Our CI proto:check gate runs buf lint, buf generate, and git diff --exit-code, failing the pull request immediately so frontend apps can never deploy against mismatched API schemas.
{{< /faq >}}

{{< faq question="Why should CI run go build with GOWORK=off when go.work exists in the repository root?" >}}
Local go.work files resolve sibling modules from your working tree, masking missing version tags or broken go.sum entries. Building each microservice in CI with GOWORK=off guarantees that every service remains independently versioned and reproducibly compiles inside its standalone Docker build stage.
{{< /faq >}}

---

*This article is part of the **[Composable Commerce Migration Series](/series/composable-commerce-migration/)**. Need a review of your monorepo or migration pipeline? [Book a 1:1 architecture consultation](/hire/).*

[← Previous Chapter: Part 1: Decomposing Magento into 21 Services with DDD](/series/composable-commerce-migration/part-1-ddd-bounded-contexts/) | [Series Hub](/series/composable-commerce-migration/) | [Next Chapter: Part 3: Go + Kratos v2 Framework Deep Dive →](/series/composable-commerce-migration/part-3-golang-kratos/)
