---
title: "Part 3: Go + Kratos v2 — Microservice Framework Deep Dive"
date: 2026-04-20T10:00:00+07:00
lastmod: "2027-01-01T17:00:00+07:00"
author: "Lê Tuấn Anh"
description: "Production-grade Go microservices with Kratos v2: a strict 5-layer layout, Wire compile-time DI, dual HTTP + gRPC transport, and a shared common library."
categories: ["Series", "Software Engineering", "Backend Architecture"]
tags: ["Golang", "Kratos", "Clean Architecture", "Microservices", "Wire DI"]
series: ["composable-commerce-migration"]
weight: 4
slug: "part-3-golang-kratos"
canonicalURL: "https://tanhdev.com/series/composable-commerce-migration/part-3-golang-kratos/"
ShowToc: true
TocOpen: true
draft: false
cover:
  image: "/images/posts/default-post.png"
  alt: "Part 3: Go + Kratos v2 Framework Deep Dive: Microservice Anatomy"
  relative: false
keywords: ["golang kratos v2", "clean architecture golang", "google wire dependency injection", "kratos microservices"]
mermaid: true
---

[← Previous Chapter: Part 2: Rush Monorepo for 21 Go & Next.js Apps](/series/composable-commerce-migration/part-2-rush-monorepo/) | [Series Hub](/series/composable-commerce-migration/) | [Next Chapter: Part 4: gRPC Internal + REST Gateway →](/series/composable-commerce-migration/part-4-grpc-rest-gateway/)

---

> **Answer-first:** Every Go microservice on this platform runs Kratos v2 on Go 1.25 with a strict five-layer folder layout, compile-time dependency injection through Google Wire, parallel HTTP and gRPC servers inside one process on predictable 8xxx/9xxx ports, and a shared common library eliminating 4,150 lines of duplicate outbox, single-flight cache, logging, and telemetry boilerplate across all 21 services.

> **Prerequisite:** Completion of [Part 2: Rush Monorepo](/series/composable-commerce-migration/part-2-rush-monorepo/), working experience with Go interfaces and context cancellation, and basic familiarity with clean architecture layering.

---

For engineers transitioning from Magento PHP, moving to Go microservices is less about syntax and far more about architectural discipline. Magento spreads business behavior across controllers, models, resource models, blocks, helpers, XML plugins, and event observers. Kratos v2 (paired with Go 1.25) enforces a rigid, predictable five-layer layout so any engineer joining a new service finds every rule, query, and transport handler within seconds. For a broader look at production Go microservice patterns, visit our [Go microservices anchor hub](/posts/go-microservices/).

<!--more-->

## 1. The 5-Layer Kratos v2 Folder Layout

Every one of our 21 services follows the exact same directory structure:

```text
order-service/
├── api/order/v1/
│   ├── order.proto               # gRPC + HTTP transport contract
│   ├── order_types.proto         # Shared domain enums & value messages
│   └── order_errors.proto        # Machine-readable error reasons
├── cmd/order-service/
│   ├── main.go                   # Bootstrap & graceful shutdown (< 50 lines)
│   ├── wire.go                   # Wire DI graph declaration (build tag)
│   └── wire_gen.go               # Generated compile-time wiring
├── internal/
│   ├── biz/                      # Pure domain entities, invariants & repo interfaces
│   │   ├── order.go
│   │   ├── order_usecase.go
│   │   └── order_repo.go
│   ├── data/                     # PostgreSQL repos, Redis cache & Dapr publishers
│   │   ├── data.go
│   │   ├── order_repo.go
│   │   └── order_cache.go
│   ├── service/                  # Proto-to-biz transport adapters
│   │   └── order.go
│   └── server/                   # Dual HTTP (:8001) & gRPC (:9001) server builders
│       ├── grpc.go
│       └── http.go
├── configs/config.yaml           # Base YAML config (secrets via env/K8s)
├── migrations/
│   └── 00001_create_orders.sql   # Goose SQL migrations
└── go.mod                        # gitlab.com/ta-microservices/order-service
```

```mermaid
flowchart TD
    CMD["cmd/ (main.go + Wire DI)"] --> SRV["internal/server/ (HTTP :8001 & gRPC :9001)"]
    API["api/ (.proto Contracts)"] --> SVC["internal/service/ (Transport Adapter)"]
    SRV --> SVC
    SVC --> BIZ["internal/biz/ (Entities, Rules, Interfaces)"]
    DATA["internal/data/ (PostgreSQL, Redis 7.4, Dapr Outbox)"] -.->|"Implements interfaces"| BIZ
    CMD --> DATA
```

Notice the dependency arrow direction: **`internal/biz/` never imports `internal/data/`, `internal/service/`, `database/sql`, or HTTP/gRPC libraries**. You can run unit tests against every business invariant in milliseconds without spinning up Docker or mocking network sockets.

## 2. Wire: Compile-Time Dependency Injection

Magento resolves object graphs at runtime from `di.xml` files. A missing constructor dependency often compiles cleanly and blows up during traffic or cache rebuilds. Google Wire shifts that verification strictly to **compile time** with zero reflection overhead:

```go
// cmd/order-service/wire.go
//go:build wireinject

package main

import (
	"github.com/go-kratos/kratos/v2"
	"github.com/go-kratos/kratos/v2/log"
	"github.com/google/wire"

	"gitlab.com/ta-microservices/order-service/internal/biz"
	"gitlab.com/ta-microservices/order-service/internal/conf"
	"gitlab.com/ta-microservices/order-service/internal/data"
	"gitlab.com/ta-microservices/order-service/internal/server"
	"gitlab.com/ta-microservices/order-service/internal/service"
)

func initApp(logger log.Logger, bc *conf.Bootstrap) (*kratos.App, func(), error) {
	panic(wire.Build(
		data.ProviderSet,
		biz.ProviderSet,
		service.ProviderSet,
		server.ProviderSet,
		newApp,
	))
}
```

Running `wire ./cmd/order-service/` generates plain Go initialization code with reverse-order resource cleanup:

```go
// cmd/order-service/wire_gen.go (generated illustration)
func initApp(logger log.Logger, bc *conf.Bootstrap) (*kratos.App, func(), error) {
	db, cleanupDB, err := data.NewDatabase(bc.Data, logger)
	if err != nil {
		return nil, nil, err
	}
	redisClient, cleanupRedis, err := data.NewRedisClient(bc.Data, logger)
	if err != nil {
		cleanupDB()
		return nil, nil, err
	}

	orderRepo := data.NewOrderRepository(db, redisClient)
	outboxPub := data.NewOutboxPublisher(db)
	orderUC := biz.NewOrderUseCase(orderRepo, outboxPub, logger)
	orderSvc := service.NewOrderService(orderUC)

	grpcSrv := server.NewGRPCServer(bc.Server, orderSvc, logger)
	httpSrv := server.NewHTTPServer(bc.Server, orderSvc, logger)

	app, cleanupApp, err := newApp(logger, grpcSrv, httpSrv)
	if err != nil {
		cleanupRedis()
		cleanupDB()
		return nil, nil, err
	}
	return app, func() {
		cleanupApp()
		cleanupRedis()
		cleanupDB()
	}, nil
}
```

If someone adds a new parameter to `NewOrderUseCase` and forgets to register its provider, `go build` fails instantly before a container image is ever built. Notice also how cleanup functions unwind strictly in LIFO order even when a later constructor returns an error—preventing leaked database pools and open file descriptors during partial startup failures.

## 3. Dual Transport: HTTP and gRPC in One Process

Each microservice listens on two predictable ports inside the same binary:
- **HTTP/REST:** `8xxx` (Order = `:8001`, Payment = `:8003`, Catalog = `:8005`)
- **gRPC:** `9xxx` (Order = `:9001`, Payment = `:9003`, Catalog = `:9005`)

If you know a service's HTTP port, add 1,000 to locate its internal gRPC port.

```go
// internal/server/grpc.go
package server

import (
	"github.com/go-kratos/kratos/v2/log"
	"github.com/go-kratos/kratos/v2/middleware/logging"
	"github.com/go-kratos/kratos/v2/middleware/recovery"
	"github.com/go-kratos/kratos/v2/middleware/tracing"
	"github.com/go-kratos/kratos/v2/middleware/validate"
	"github.com/go-kratos/kratos/v2/transport/grpc"

	orderv1 "gitlab.com/ta-microservices/order-service/api/order/v1"
	"gitlab.com/ta-microservices/order-service/internal/conf"
	"gitlab.com/ta-microservices/order-service/internal/service"
)

// NewGRPCServer configures the internal gRPC listener with proto validation and tracing.
func NewGRPCServer(c *conf.Server, os *service.OrderService, logger log.Logger) *grpc.Server {
	srv := grpc.NewServer(
		grpc.Address(c.Grpc.Addr),
		grpc.Timeout(c.Grpc.Timeout.AsDuration()),
		grpc.Middleware(
			recovery.Recovery(),
			tracing.Server(),
			logging.Server(logger),
			validate.Validator(),
		),
	)
	orderv1.RegisterOrderServiceServer(srv, os)
	return srv
}
```

```go
// internal/server/http.go
package server

import (
	"github.com/go-kratos/kratos/v2/log"
	"github.com/go-kratos/kratos/v2/middleware/auth/jwt"
	"github.com/go-kratos/kratos/v2/middleware/logging"
	"github.com/go-kratos/kratos/v2/middleware/recovery"
	"github.com/go-kratos/kratos/v2/middleware/tracing"
	"github.com/go-kratos/kratos/v2/middleware/validate"
	"github.com/go-kratos/kratos/v2/transport/http"
	jwtv5 "github.com/golang-jwt/jwt/v5"

	orderv1 "gitlab.com/ta-microservices/order-service/api/order/v1"
	"gitlab.com/ta-microservices/order-service/internal/conf"
	"gitlab.com/ta-microservices/order-service/internal/service"
)

// NewHTTPServer exposes REST endpoints transcoded from the same proto contract.
func NewHTTPServer(c *conf.Server, os *service.OrderService, keyFunc jwtv5.Keyfunc, logger log.Logger) *http.Server {
	srv := http.NewServer(
		http.Address(c.Http.Addr),
		http.Timeout(c.Http.Timeout.AsDuration()),
		http.Middleware(
			recovery.Recovery(),
			tracing.Server(),
			logging.Server(logger),
			validate.Validator(),
			jwt.Server(keyFunc),
		),
	)
	orderv1.RegisterOrderServiceHTTPServer(srv, os)
	return srv
}
```

Both servers mount inside `kratos.Server(gs, hs)` and share the same `OrderUseCase`, database pool, and Redis client—eliminating an extra network hop while giving internal callers binary HTTP/2 speed and external tools clean REST JSON.

## 4. The `biz` Layer: Pure Business Invariants

In Magento terms, `internal/biz/` replaces business logic formerly scattered across service contracts, models, and plugins—without allowing any direct I/O imports:

```go
// internal/biz/order_usecase.go
package biz

import (
	"context"
	"fmt"
	"time"

	"github.com/go-kratos/kratos/v2/errors"
	"github.com/go-kratos/kratos/v2/log"
)

// OrderStatus represents allowed lifecycle states.
type OrderStatus string

const (
	OrderStatusPending   OrderStatus = "PENDING_PAYMENT"
	OrderStatusConfirmed OrderStatus = "CONFIRMED"
	OrderStatusCancelled OrderStatus = "CANCELLED"
)

// Order is a pure domain struct carrying zero ORM or proto tags.
type Order struct {
	ID         string
	CustomerID string
	Status     OrderStatus
	TotalUnits int64
	Currency   string
	CreatedAt  time.Time
}

// OutboxEvent captures a domain event committed atomically alongside the order row.
type OutboxEvent struct {
	Topic       string
	AggregateID string
	Payload     []byte
}

// OrderRepository defines persistence boundaries implemented in internal/data/.
type OrderRepository interface {
	CountUnpaidByCustomer(ctx context.Context, customerID string) (int, error)
	CreateWithOutbox(ctx context.Context, order *Order, evt OutboxEvent) (*Order, error)
}

// OrderUseCase orchestrates order domain rules.
type OrderUseCase struct {
	repo OrderRepository
	log  *log.Helper
}

// NewOrderUseCase constructs an OrderUseCase.
func NewOrderUseCase(repo OrderRepository, logger log.Logger) *OrderUseCase {
	return &OrderUseCase{
		repo: repo,
		log:  log.NewHelper(logger),
	}
}

// CreateOrder enforces unpaid-order limits and commits the order plus outbox event atomically.
func (uc *OrderUseCase) CreateOrder(ctx context.Context, order *Order, evt OutboxEvent) (*Order, error) {
	unpaidCount, err := uc.repo.CountUnpaidByCustomer(ctx, order.CustomerID)
	if err != nil {
		return nil, fmt.Errorf("count unpaid orders for customer %s: %w", order.CustomerID, err)
	}
	if unpaidCount >= 3 {
		return nil, errors.BadRequest(
			"TOO_MANY_UNPAID_ORDERS",
			"customer %s already has %d unpaid orders",
			order.CustomerID, unpaidCount,
		)
	}

	created, err := uc.repo.CreateWithOutbox(ctx, order, evt)
	if err != nil {
		return nil, fmt.Errorf("create order with outbox: %w", err)
	}

	uc.log.WithContext(ctx).Infow(
		"msg", "order created",
		"order_id", created.ID,
		"customer_id", created.CustomerID,
	)
	return created, nil
}
```

Notice how `CreateWithOutbox` guarantees that either **both** the order row and its `outbox_events` record commit inside one PostgreSQL transaction or **neither** does—preventing ghost orders that never trigger payment authorization.

## 5. The Shared `common` Library (`v1.9.5`)

Across 21 services, copy-pasting retry loops, structured log setup, or cache stampede guards guarantees drift. Our shared module (`gitlab.com/ta-microservices/common v1.9.5`) eliminated **4,150 lines of duplicate boilerplate** recorded in ADR-023:

| Package | Responsibility | Failure Mode Prevented |
| :--- | :--- | :--- |
| `common/cache` | Redis 7.4 cache-aside with `singleflight` | Flash-sale cache stampede / DB collapse |
| `common/worker` | Outbox poller + RedLock distributed cron | Lost events & duplicate hourly cleanup jobs |
| `common/database` | `pgxpool` tuning + Goose migration helpers | Unbounded connection exhaustion |
| `common/events` | Dapr PubSub CloudEvent envelope wrapper | Missing correlation/trace IDs across services |
| `common/middleware` | Auth, structured logging, Prometheus metrics | Inconsistent telemetry & blind spots |
| `common/errors` | Standardized HTTP/gRPC error catalog | Ad-hoc status code mismatches |

```mermaid
sequenceDiagram
    autonumber
    participant R1 as "1,000 Concurrent Readers"
    participant SF as "common/cache (singleflight)"
    participant RED as "Redis 7.4"
    participant PG as "PostgreSQL"

    R1->>SF: "GetOrFetch('product:SKU-42')"
    SF->>RED: "GET product:SKU-42"
    RED-->>SF: "MISS (TTL expired)"
    SF->>PG: "EXACTLY 1 SELECT query"
    PG-->>SF: "Product row"
    SF->>RED: "SET product:SKU-42 TTL 1h"
    SF-->>R1: "Shared result returned to all 1,000 callers"
```

```go
// internal/data/order_cache.go
package data

import (
	"context"
	"fmt"
	"time"

	"gitlab.com/ta-microservices/common/cache"
	"gitlab.com/ta-microservices/order-service/internal/biz"
)

func (r *orderRepo) FindProductSnapshot(ctx context.Context, productID string) (*biz.Order, error) {
	val, err := cache.GetOrFetch(ctx, cache.Key("product", productID), func() (*biz.Order, error) {
		return r.loadFromDB(ctx, productID)
	}, cache.TTL(1*time.Hour))
	if err != nil {
		return nil, fmt.Errorf("fetch product snapshot %s: %w", productID, err)
	}
	return val, nil
}
```

## 6. Standardized Errors and Config Loading

Kratos errors unify HTTP status codes, gRPC status codes, and machine-readable `reason` constants so web frontends and automated clients can branch reliably without regex-parsing English error strings:

```go
errors.NotFound("ORDER_NOT_FOUND", "order %s not found", orderID)
// HTTP 404 | gRPC NOT_FOUND | {"code":404,"reason":"ORDER_NOT_FOUND","message":"..."}

errors.BadRequest("INSUFFICIENT_STOCK", "sku %s has insufficient stock", sku)
// HTTP 400 | gRPC INVALID_ARGUMENT

errors.Forbidden("PERMISSION_DENIED", "requires orders:delete scope")
// HTTP 403 | gRPC PERMISSION_DENIED
```

Configuration merges base YAML files, Kubernetes environment variables, and Dapr Configuration flags cleanly inside `main.go` with explicit error handling:

```go
// cmd/order-service/main.go
package main

import (
	"fmt"
	"os"

	"github.com/go-kratos/kratos/v2/config"
	"github.com/go-kratos/kratos/v2/config/env"
	"github.com/go-kratos/kratos/v2/config/file"
	"github.com/go-kratos/kratos/v2/log"

	"gitlab.com/ta-microservices/order-service/internal/conf"
)

func main() {
	logger := log.With(log.NewStdLogger(os.Stdout), "service", "order-service")

	c := config.New(
		config.WithSource(
			file.NewSource("configs/config.yaml"),
			env.NewSource("APP_"),
		),
	)
	defer func() {
		if err := c.Close(); err != nil {
			fmt.Fprintf(os.Stderr, "close config: %v\n", err)
		}
	}()

	if err := c.Load(); err != nil {
		fmt.Fprintf(os.Stderr, "load config failed: %v\n", err)
		os.Exit(1)
	}

	var bc conf.Bootstrap
	if err := c.Scan(&bc); err != nil {
		fmt.Fprintf(os.Stderr, "scan bootstrap config failed: %v\n", err)
		os.Exit(1)
	}

	app, cleanup, err := initApp(logger, &bc)
	if err != nil {
		fmt.Fprintf(os.Stderr, "initialize app failed: %v\n", err)
		os.Exit(1)
	}
	defer cleanup()

	if err := app.Run(); err != nil {
		fmt.Fprintf(os.Stderr, "server exited with error: %v\n", err)
		os.Exit(1)
	}
}
```

## 7. Production Config YAML and Distributed Worker Patterns

Each service reads layered configuration from `configs/config.yaml`, Kubernetes environment secrets prefixed with `APP_`, and runtime feature flags from Dapr Configuration. Database pool sizing stays conservative per pod so 40 autoscaled replicas never exhaust PostgreSQL `max_connections`:

```yaml
# configs/config.yaml
server:
  http:
    addr: ":8001"
    timeout: 30s
  grpc:
    addr: ":9001"
    timeout: 10s
data:
  database:
    source: "postgres://order_svc:${APP_DB_PASS}@${APP_DB_HOST}:5432/order_db?sslmode=require"
    max_open_conns: 15
    max_idle_conns: 5
  redis:
    addr: "${APP_REDIS_ADDR}"
    db: 1
```

Background reliability relies on `common/worker` rather than ad-hoc goroutines. The outbox poller claims rows using `FOR UPDATE SKIP LOCKED` so multiple pods drain events concurrently without duplicates, while the distributed cron runner acquires a RedLock lease so hourly jobs execute on exactly one replica:

```go
// cmd/order-service/worker.go
package main

import (
	"context"
	"fmt"
	"time"

	"github.com/go-kratos/kratos/v2/log"
	"gitlab.com/ta-microservices/common/worker"
)

func startBackgroundWorkers(
	ctx context.Context,
	poller *worker.OutboxProcessor,
	cron *worker.DistributedCron,
	cleanupExpired func(context.Context, time.Duration) error,
	logger log.Logger,
) error {
	helper := log.NewHelper(logger)

	if err := poller.Start(ctx); err != nil {
		return fmt.Errorf("start outbox processor: %w", err)
	}

	err := cron.Schedule("0 * * * *", "cleanup-expired-drafts", func(jobCtx context.Context) error {
		if cleanupErr := cleanupExpired(jobCtx, 24*time.Hour); cleanupErr != nil {
			helper.WithContext(jobCtx).Errorw("msg", "draft cleanup failed", "error", cleanupErr)
			return cleanupErr
		}
		return nil
	})
	if err != nil {
		return fmt.Errorf("register distributed cron job: %w", err)
	}
	return nil
}
```

Kubernetes readiness and liveness probes stay separate: `/health/live` verifies only that the HTTP server loop responds, whereas `/health/ready` checks PostgreSQL connectivity and Redis ping latency so transient DB hiccups drain traffic cleanly without forcing unnecessary pod crash loops.

## 8. Four Magento Habits to Unlearn

| Magento 2 Mental Model | Kratos v2 Mental Model |
| :--- | :--- |
| Runtime DI parsed from `di.xml` | Compile-time code generation via Google Wire |
| Controllers mixing HTTP parsing and domain logic | `service/` handles transport; `biz/` owns pure rules |
| Models executing direct SQL queries | `biz/` imports zero database drivers; `data/` implements interfaces |
| Runtime `Plugin/Around` monkey-patching | Explicit middleware chains declared in `internal/server/` |

The strictness feels restrictive during Week 1 and pays back every week after: onboarding engineers trace any production bug from route → `service/` → `biz/` → `data/` without hunting across four framework folders and hidden interceptor XML files.

## Next Steps

Next, [Part 4: gRPC Internal + REST Gateway Architecture](/series/composable-commerce-migration/part-4-grpc-rest-gateway/) explains how these 21 services define `.proto` contracts safely—enforcing integer `Money` types, keyset cursor pagination, and zero-hop Gateway routing.

## Frequently Asked Questions

{{< faq question="How does Kratos v2 compare to Gin in production latency?" >}}
Gin posts slightly lower synthetic HTTP routing overhead (often 15-20% faster in hello-world microbenchmarks). In real e-commerce services, PostgreSQL queries, Redis calls, and network hops dominate response time, making that delta irrelevant. Kratos v2 wins on architecture by generating both HTTP and gRPC endpoints plus validation middleware from one proto contract instead of maintaining duplicate handler codebases.
{{< /faq >}}

{{< faq question="Why use Google Wire compile-time DI instead of runtime containers like Spring or Magento?" >}}
Wire generates explicit Go function calls at compile time with zero reflection and zero runtime XML parsing. If a developer adds a constructor dependency and forgets to wire its provider, go build fails immediately inside CI rather than throwing a startup exception in production.
{{< /faq >}}

{{< faq question="Can one Kratos v2 binary serve both REST JSON and internal gRPC safely?" >}}
Yes. Registering both servers with kratos.Server(gs, hs) runs them as concurrent goroutines inside a single process sharing the same biz layer, connection pools, and graceful shutdown lifecycle. Internal callers hit gRPC on port 9xxx while HTTP/REST traffic uses port 8xxx.
{{< /faq >}}

{{< faq question="How does common/cache prevent flash-sale database collapses?" >}}
It wraps Redis 7.4 cache-aside lookups with Go singleflight deduplication. When a hot product key expires and 1,000 requests arrive simultaneously, exactly one goroutine queries PostgreSQL and repopulates Redis while the remaining 999 wait and share that single result—stopping thundering herds cold.
{{< /faq >}}

---

*This article is part of the **[Composable Commerce Migration Series](/series/composable-commerce-migration/)**. Need a review of your Go microservice architecture? [Book a 1:1 architecture consultation](/hire/).*

[← Previous Chapter: Part 2: Rush Monorepo for 21 Go & Next.js Apps](/series/composable-commerce-migration/part-2-rush-monorepo/) | [Series Hub](/series/composable-commerce-migration/) | [Next Chapter: Part 4: gRPC Internal + REST Gateway →](/series/composable-commerce-migration/part-4-grpc-rest-gateway/)
