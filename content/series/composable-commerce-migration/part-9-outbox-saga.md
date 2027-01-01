---
title: "Part 9: Transactional Outbox & Sagas for Event Delivery"
date: 2026-06-05T10:00:00+07:00
lastmod: "2027-01-01T17:00:00+07:00"
author: "Lê Tuấn Anh"
description: "How the Checkout to Order to Payment saga works: a PostgreSQL transactional outbox with SKIP LOCKED, saga choreography, Redis Lua stock fencing, idempotency keys, and circuit breakers."
categories: ["Series", "Software Engineering", "Distributed Systems"]
tags: ["Transactional Outbox", "Saga Pattern", "Distributed Systems", "Dapr", "Golang", "Microservices"]
series: ["composable-commerce-migration"]
weight: 10
slug: "part-9-outbox-saga"
canonicalURL: "https://tanhdev.com/series/composable-commerce-migration/part-9-outbox-saga/"
ShowToc: true
TocOpen: true
draft: false
cover:
  image: "/images/posts/default-post.png"
  alt: "Part 9: Transactional Outbox & Distributed Sagas in Composable Commerce"
  relative: false
keywords: ["transactional outbox pattern", "saga choreography ecommerce", "distributed transactions golang", "redis lua stock reservation"]
mermaid: true
---

[← Previous Chapter: Part 8: Phase 3 — Full Cutover Zero Downtime](/series/composable-commerce-migration/part-8-phase3-full-cutover/) | [Series Hub](/series/composable-commerce-migration/) | [Next Chapter: Part 10: 24 Architecture Decisions (ADRs) →](/series/composable-commerce-migration/part-10-adr-walkthrough/)

---

> **Answer-first:** Reliable checkout processing across Cart, Order, Warehouse, and Payment services pairs a PostgreSQL transactional outbox with choreography-based Sagas over Dapr PubSub. Writing state and events inside one transaction eliminates phantom publishes, while SKIP LOCKED polling, Redis Lua fencing, idempotency keys, circuit breakers, and compensating refunds prevent double charges and stuck orders across failures.

> **Prerequisite:** Readers should understand database-per-service isolation from [Part 1](/series/composable-commerce-migration/part-1-ddd-decomposition/), Go 1.25 database transactions, Dapr PubSub at-least-once semantics, and basic Redis scripting.

---

When a customer clicks **Place Order** on the Composable Commerce platform, up to seven state transitions ripple across independent services: Order created, Payment authorized, Stock reserved, Fulfillment scheduled, Notification sent, Loyalty points awarded, and Shipping label generated. Any link can fail: network partitions, database failovers, or third-party payment gateway timeouts.

Without durable delivery and compensation, even a 2% step failure rate strands 2% of orders in inconsistent half-paid states requiring manual ops cleanup. Pairing a **Transactional Outbox** with **Saga Choreography** guarantees eventual consistency across all services without introducing a global two-phase commit lock.

For the broader domain layout governing these bounded contexts, see [Architecting a 21-Service E-Commerce Platform with Golang and DDD](/posts/architecting-21-service-ecommerce-golang-ddd/).

## 1. Choreography vs. Orchestration Trade-offs

Two models dominate distributed Saga design:

- **Orchestration:** A central coordinator sends sequential commands (`ReserveStock`, `ChargeCard`, `CreateShipment`) and drives rollback steps itself. It centralizes debugging and workflow state, at the cost of a single coordination service (or durable workflow engine such as Temporal) that teams must operate.
- **Choreography:** Each service emits domain events (`orders.order.created`, `warehouse.stock.reserved`, `payment.captured`) and interested consumers react independently without tight coupling.

This platform chooses **choreography** for core checkout for three practical reasons:

1. **No single runtime coordinator bottleneck** for simple 3-to-4-step purchase flows.
2. **Loose service coupling:** Order Service does not call Loyalty or Notification synchronously and survives their outages effortlessly.
3. **Independent retry policies:** Payment retries and circuit breakers evolve without redeploying Order Service.

The real cost of choreography is observability. Once a saga spans five services, debugging via plain logs fails. Propagating a single `correlation_id` inside OpenTelemetry trace context and Dapr event metadata stitches every asynchronous hop back into one timeline.

## 2. The Order Saga Flow (Happy Path and Compensation)

```mermaid
sequenceDiagram
    participant Checkout as Checkout Service
    participant Order as Order Service (PG)
    participant Dapr as Dapr PubSub
    participant WH as Warehouse Service
    participant Pay as Payment Service
    participant Fulfill as Fulfillment Service

    Checkout->>Order: gRPC CreateOrder (request_id)
    Order->>Order: BEGIN: INSERT order + outbox_events -> COMMIT
    Order-->>Dapr: OutboxProcessor emits orders.order.created
    par Parallel reactions
        Dapr->>WH: orders.order.created
        WH->>WH: Redis Lua atomic hold (15m TTL + fence)
    and
        Dapr->>Pay: orders.order.created
        Pay->>Pay: Dedup check + capture charge
    end
    alt Stock reserved AND payment captured
        WH-->>Dapr: warehouse.stock.reserved
        Pay-->>Dapr: payment.captured
        Dapr->>Order: Confirm order -> CONFIRMED
        Order-->>Dapr: orders.order.confirmed
        Dapr->>Fulfill: Create picking slip (idempotent)
    else Stock insufficient (Compensation)
        WH-->>Dapr: warehouse.stock.insufficient
        Dapr->>Order: Update status -> CANCELLED + outbox
        Order-->>Dapr: orders.order.cancelled
        Dapr->>Pay: Issue automatic refund -> payment.refunded
    end
```

## 3. PostgreSQL Transactional Outbox Schema and State Machine

This platform maintains a lightweight, explicit `outbox_events` table inside each service's PostgreSQL database rather than coupling to Dapr's actor-backed outbox state store. Ops engineers can inspect stuck events with a single SQL query and replay safely.

```sql
-- migrations/00005_create_outbox_events.sql
CREATE TABLE outbox_events (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    topic           VARCHAR(256) NOT NULL,
    payload         JSONB NOT NULL,
    status          VARCHAR(32) NOT NULL DEFAULT 'PENDING',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    next_retry_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    processed_at    TIMESTAMPTZ,
    retry_count     INT NOT NULL DEFAULT 0,
    last_error      TEXT,
    correlation_id  UUID NOT NULL,
    CONSTRAINT outbox_status_check CHECK (status IN ('PENDING', 'DELIVERED', 'FAILED'))
);

CREATE INDEX idx_outbox_pollable
    ON outbox_events (next_retry_at, created_at)
    WHERE status = 'PENDING';
```

```mermaid
stateDiagram-v2
    [*] --> PENDING: INSERT inside business tx
    PENDING --> DELIVERED: Dapr PublishEvent OK
    PENDING --> PENDING: Transient error (retry_count < max, backoff)
    PENDING --> FAILED: retry_count >= max_retries (alert ops)
    FAILED --> PENDING: Manual replay after root-cause fix
    DELIVERED --> [*]
```

Every state mutation writes both the aggregate table and `outbox_events` inside one transaction:

```go
// order-service/internal/biz/order_usecase.go
package biz

import (
	"context"
	"database/sql"
	"encoding/json"
	"fmt"
)

func (uc *OrderUseCase) CreateOrder(ctx context.Context, order *Order) (*Order, error) {
	var created *Order
	err := uc.db.WithTx(ctx, func(tx *sql.Tx) error {
		var txErr error
		created, txErr = uc.repo.CreateWithTx(ctx, tx, order)
		if txErr != nil {
			return fmt.Errorf("create order: %w", txErr)
		}

		payload, txErr := json.Marshal(map[string]any{
			"order_id":    created.ID,
			"customer_id": created.CustomerID,
			"items":       created.Items,
			"total":       created.Total,
			"created_at":  created.CreatedAt,
		})
		if txErr != nil {
			return fmt.Errorf("marshal order.created payload: %w", txErr)
		}

		return uc.outbox.InsertWithTx(ctx, tx, OutboxEvent{
			Topic:         "orders.order.created",
			CorrelationID: order.RequestID,
			Payload:       payload,
		})
	})
	if err != nil {
		return nil, err
	}
	return created, nil
}
```

## 4. Production Go 1.25 `OutboxProcessor` with `SKIP LOCKED`

Multiple service replicas safely poll the same `outbox_events` table without distributed locks by claiming disjoint rows with `FOR UPDATE SKIP LOCKED`. Notice proper transaction management (`defer tx.Rollback()`), `rows.Close()`, explicit error returns on every `ExecContext`, and exponential backoff written directly to `next_retry_at`:

```go
// common/worker/outbox_processor.go
package worker

import (
	"context"
	"database/sql"
	"fmt"
	"log/slog"
	"time"

	dapr "github.com/dapr/go-sdk/client"
)

type OutboxConfig struct {
	PollInterval time.Duration
	BatchSize    int
	MaxRetries   int
	BaseBackoff  time.Duration
}

type OutboxRow struct {
	ID            string
	Topic         string
	Payload       []byte
	CorrelationID string
	RetryCount    int
}

type OutboxProcessor struct {
	db         *sql.DB
	daprClient dapr.Client
	cfg        OutboxConfig
}

func (p *OutboxProcessor) ProcessBatch(ctx context.Context) error {
	tx, err := p.db.BeginTx(ctx, &sql.TxOptions{Isolation: sql.LevelReadCommitted})
	if err != nil {
		return fmt.Errorf("begin outbox tx: %w", err)
	}
	defer func() {
		if rbErr := tx.Rollback(); rbErr != nil && rbErr != sql.ErrTxDone {
			slog.Error("outbox rollback failed", "err", rbErr)
		}
	}()

	rows, err := tx.QueryContext(ctx, `
		SELECT id, topic, payload, correlation_id, retry_count
		FROM outbox_events
		WHERE status = 'PENDING' AND next_retry_at <= NOW()
		ORDER BY created_at ASC
		LIMIT $1
		FOR UPDATE SKIP LOCKED
	`, p.cfg.BatchSize)
	if err != nil {
		return fmt.Errorf("select pending outbox events: %w", err)
	}

	var batch []OutboxRow
	for rows.Next() {
		var r OutboxRow
		if scanErr := rows.Scan(&r.ID, &r.Topic, &r.Payload, &r.CorrelationID, &r.RetryCount); scanErr != nil {
			_ = rows.Close()
			return fmt.Errorf("scan outbox row: %w", scanErr)
		}
		batch = append(batch, r)
	}
	if err := rows.Err(); err != nil {
		_ = rows.Close()
		return fmt.Errorf("iterate outbox rows: %w", err)
	}
	if err := rows.Close(); err != nil {
		return fmt.Errorf("close outbox rows: %w", err)
	}
	if len(batch) == 0 {
		return tx.Commit()
	}

	for _, ev := range batch {
		pubErr := p.daprClient.PublishEvent(
			ctx,
			"pubsub",
			ev.Topic,
			ev.Payload,
			dapr.PublishEventWithMetadata(map[string]string{
				"correlationId": ev.CorrelationID,
			}),
		)
		if pubErr != nil {
			nextRetries := ev.RetryCount + 1
			status := "PENDING"
			if nextRetries >= p.cfg.MaxRetries {
				status = "FAILED"
			}
			delay := p.cfg.BaseBackoff * (1 << min(nextRetries-1, 5))
			nextAt := time.Now().UTC().Add(delay)
			if _, execErr := tx.ExecContext(ctx, `
				UPDATE outbox_events
				SET retry_count = $2,
				    last_error = $3,
				    status = $4,
				    next_retry_at = $5
				WHERE id = $1
			`, ev.ID, nextRetries, pubErr.Error(), status, nextAt); execErr != nil {
				return fmt.Errorf("mark outbox retry %s: %w", ev.ID, execErr)
			}
			continue
		}

		if _, execErr := tx.ExecContext(ctx, `
			UPDATE outbox_events
			SET status = 'DELIVERED', processed_at = NOW(), last_error = NULL
			WHERE id = $1
		`, ev.ID); execErr != nil {
			return fmt.Errorf("mark outbox delivered %s: %w", ev.ID, execErr)
		}
	}

	return tx.Commit()
}
```

> **Delivery note:** Because `PublishEvent` runs inside the DB commit window, if the pod dies strictly between `PublishEvent` succeeding and `tx.Commit()`, the event will publish twice once the row lock releases. That guarantees **at-least-once delivery** — consumers must always enforce idempotency.

## 5. Sub-Millisecond Stock Fencing with Redis Lua and Idempotency Keys

Holding row locks on relational inventory tables during checkout authorization stalls worker pools when shoppers abandon payment. Instead, Warehouse Service reserves inventory atomically inside single-threaded Redis Lua in under `0.2ms` with a monotonic fencing token and automatic 15-minute expiry:

```lua
-- warehouse-service/scripts/reserve_stock.lua
-- KEYS[1]: stock:{sku_id}
-- KEYS[2]: res:{order_id}:{sku_id}
-- ARGV[1]: quantity, ARGV[2]: ttl_seconds, ARGV[3]: fence_token
if redis.call('EXISTS', KEYS[2]) == 1 then
    return 2 -- Already reserved (idempotent replay)
end
local cur = tonumber(redis.call('GET', KEYS[1]) or '-1')
local qty = tonumber(ARGV[1])
if cur >= qty and qty > 0 then
    redis.call('DECRBY', KEYS[1], qty)
    redis.call('HSET', KEYS[2], 'qty', qty, 'fence', ARGV[3])
    redis.call('EXPIRE', KEYS[2], tonumber(ARGV[2]))
    return 1 -- Reserved
end
return 0 -- Insufficient stock
```

Returning `2` when the reservation key already exists turns duplicate `orders.order.created` deliveries into safe no-ops without double-deducting inventory.

In PostgreSQL consumers, persist idempotency keys atomically using `INSERT ... ON CONFLICT DO NOTHING`:

```sql
-- migrations/00006_create_processed_events.sql
CREATE TABLE processed_events (
    dedup_key     VARCHAR(256) PRIMARY KEY,
    processed_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at    TIMESTAMPTZ NOT NULL
);

CREATE INDEX idx_processed_events_expiry ON processed_events (expires_at);
```

Here is the concrete Go 1.25 `ClaimOnce` implementation guarding consumer handlers against concurrent duplicate deliveries:

```go
// common/idempotency/pg_store.go
package idempotency

import (
	"context"
	"database/sql"
	"fmt"
	"time"
)

type PGStore struct {
	db *sql.DB
}

func NewPGStore(db *sql.DB) *PGStore {
	return &PGStore{db: db}
}

// ClaimOnce atomically reserves dedupKey; returns false if already processed.
func (s *PGStore) ClaimOnce(ctx context.Context, dedupKey string, ttl time.Duration) (bool, error) {
	if ttl <= 0 {
		ttl = 7 * 24 * time.Hour
	}
	res, err := s.db.ExecContext(ctx, `
		INSERT INTO processed_events (dedup_key, expires_at)
		VALUES ($1, $2)
		ON CONFLICT (dedup_key) DO NOTHING
	`, dedupKey, time.Now().UTC().Add(ttl))
	if err != nil {
		return false, fmt.Errorf("insert dedup key %s: %w", dedupKey, err)
	}
	affected, err := res.RowsAffected()
	if err != nil {
		return false, fmt.Errorf("rows affected for dedup key %s: %w", dedupKey, err)
	}
	return affected == 1, nil
}
```

### Operational Failure Modes and Replay Queries

| Failure Mode | Impact | Preventive Control |
| :--- | :--- | :--- |
| **Poison-pill payload in outbox** | Blocks worker retries until `MaxRetries` reached | Cap backoff at 32x base delay; transition to `FAILED` and alert on-call |
| **Out-of-order cancel arrives before reserve** | Late cancellation leaves orphaned Redis stock hold | Monotonic fencing tokens reject stale cancels; 15m TTL auto-expires orphan holds |
| **Redis LRU evicts active hold key** | Oversell window opens during flash-sale RAM spike | Enforce `maxmemory-policy noeviction` on reservation Redis shard |
| **Bloat in `outbox_events` table** | Polling query slows under millions of `DELIVERED` rows | Partial index on `status = 'PENDING'` + nightly batched purge of rows older than 14 days |

Inspect stuck events and safely requeue them after deploying a downstream fix:

```sql
-- Audit FAILED outbox rows grouped by topic and error snippet
SELECT topic, LEFT(last_error, 80) AS err_prefix, COUNT(*) AS failed_count, MIN(created_at) AS oldest
FROM outbox_events
WHERE status = 'FAILED'
GROUP BY topic, err_prefix
ORDER BY failed_count DESC;

-- Requeue verified transient failures for immediate pickup
UPDATE outbox_events
SET status = 'PENDING', retry_count = 0, next_retry_at = NOW()
WHERE status = 'FAILED'
  AND topic = 'orders.order.created'
  AND created_at >= NOW() - INTERVAL '6 hours';
```

```go
// warehouse-service/internal/biz/stock_usecase.go
package biz

import (
	"context"
	"fmt"
	"time"
)

func (uc *StockUseCase) HandleOrderCreated(ctx context.Context, event *OrderCreated) error {
	dedupKey := fmt.Sprintf("%s:stock-reserve", event.OrderID)
	claimed, err := uc.dedup.ClaimOnce(ctx, dedupKey, 7*24*time.Hour)
	if err != nil {
		return fmt.Errorf("claim dedup key %s: %w", dedupKey, err)
	}
	if !claimed {
		return nil // Duplicate delivery safely ignored
	}

	var reserved []OrderItem
	for _, item := range event.Items {
		ok, err := uc.ReserveStockLua(ctx, event.OrderID, item.ProductID, item.Quantity, event.FenceToken)
		if err != nil {
			// Roll back partial holds before returning retryable error
			if relErr := uc.releaseReserved(ctx, event.OrderID, reserved, event.FenceToken); relErr != nil {
				return fmt.Errorf("reserve %s failed (%w) and release failed: %w", item.ProductID, err, relErr)
			}
			return fmt.Errorf("reserve stock for %s: %w", item.ProductID, err)
		}
		if !ok {
			if relErr := uc.releaseReserved(ctx, event.OrderID, reserved, event.FenceToken); relErr != nil {
				return fmt.Errorf("release partial holds for order %s: %w", event.OrderID, relErr)
			}
			return uc.emitStockInsufficient(ctx, event, item)
		}
		reserved = append(reserved, item)
	}

	return uc.emitStockReserved(ctx, event)
}
```

## 6. Compensating Transactions and Circuit Breakers

When Warehouse emits `warehouse.stock.insufficient` after Payment has already captured funds, Order Service cancels the order and writes `orders.order.cancelled` into its outbox in one transaction. Payment Service consumes that cancellation event, issues a full refund with idempotency key `{order_id}:refund`, and publishes `payment.refunded`.

To keep slow external payment gateways from tying up goroutines, every outbound RPC uses `gobreaker` plus jittered exponential backoff (locked in by ADR-020):

```go
// common/client/resilience.go
package client

import (
	"time"

	"github.com/sony/gobreaker/v2"
)

func NewPaymentBreaker(name string) *gobreaker.CircuitBreaker[[]byte] {
	return gobreaker.NewCircuitBreaker[[]byte](gobreaker.Settings{
		Name:        name,
		MaxRequests: 5,
		Interval:    60 * time.Second,
		Timeout:     30 * time.Second,
		ReadyToTrip: func(counts gobreaker.Counts) bool {
			return counts.ConsecutiveFailures >= 5
		},
	})
}
```

Once five consecutive calls fail, the breaker opens for 30 seconds, failing fast in sub-millisecond time so the checkout saga triggers compensation immediately instead of stacking 30-second timeouts across pods.

## 7. Distributed Tracing and Broker Comparison

Every message carries `correlation_id`, allowing engineers to reconstruct the full timeline inside Jaeger:

```text
Trace: order-saga-correlation-id-xyz
  [0ms]   Checkout Service: gRPC CreateOrder
  [12ms]  Order Service: PostgreSQL order + outbox COMMIT
  [14ms]  OutboxProcessor: publish orders.order.created
  [20ms]  Warehouse Service: Redis Lua atomic reserve
  [25ms]  Payment Service: dedup claim + charge request
  [180ms] Payment Service: gateway response + payment.captured
  [210ms] Order Service: CONFIRMED + outbox COMMIT
  [230ms] Fulfillment Service: idempotent picking manifest created
```

| Outbox Relay Approach | Operational Overhead | Cluster RAM Baseline | End-to-End Relay Lag | Best Fit |
| :--- | :--- | :--- | :--- | :--- |
| **PostgreSQL Polling + SKIP LOCKED** | Lowest (in-service Go worker) | 0 extra infra | 100–500 ms | Under 10K events/sec, small SRE team |
| **Dapr Native Outbox** | Low (tied to actor state store) | ~64 MB/sidecar | 10–50 ms | Teams already using Dapr State Stores |
| **Debezium CDC + NATS JetStream** | Medium (single Go binary broker) | `< 200 MB` (3-node) | `< 5 ms` | Real-time event mesh, low-latency edges |
| **Debezium CDC + Kafka KRaft** | High (Connect + KRaft ops) | 8–16 GB (3-node) | 5–15 ms | High-volume analytics lakes and multi-team CDC |

## Next Steps

Every pattern in this migration — Dapr PubSub, Kratos v2, Kustomize, Goose migrations, and Warehouse-owned stock — was recorded deliberately as an Architecture Decision Record. Continue to [Part 10: ADR Walkthrough — 24 Architecture Decisions](/series/composable-commerce-migration/part-10-adr-walkthrough/) for the complete decision log and trade-off analysis.

## Frequently Asked Questions

{{< faq question="When should you choose a Saga over two-phase commit (2PC)?" >}}
Two-phase commit holds distributed locks across every participant until a coordinator finishes voting, sacrificing throughput and availability whenever one service stalls or dies. Sagas achieve eventual consistency with local ACID transactions and explicit compensating actions, keeping services independently deployable. For high-throughput e-commerce checkouts targeting sub-200ms p99 latency, Sagas are the practical default.
{{< /faq >}}

{{< faq question="How is the Transactional Outbox different from Event Sourcing?" >}}
Event Sourcing replaces mutable entity tables with an append-only event log and reconstructs current state by replaying history. The Transactional Outbox keeps normal relational tables such as orders and customers as the source of truth, attaching an outbox_events table solely to guarantee atomic event publication alongside state updates. You get reliable messaging without rewriting every query around event replay.
{{< /faq >}}

{{< faq question="Why use PostgreSQL FOR UPDATE SKIP LOCKED instead of Debezium CDC for the outbox?" >}}
Polling with SKIP LOCKED requires zero extra infrastructure such as Kafka Connect clusters and lets on-call engineers inspect or replay FAILED events using plain SQL. It comfortably handles thousands of events per second across multiple Go replicas without row contention. Move to log-based CDC when polling queries add measurable database CPU load or when downstream consumers demand sub-10ms relay latency.
{{< /faq >}}

{{< faq question="How do idempotency keys and Redis Lua fencing stop double charges and overselling?" >}}
Every CreateOrder call carries a client-generated UUID request_id that threads through correlation_id and consumer dedup keys formatted as order_id:handler_name. Payment checks and claims that key inside PostgreSQL before calling the gateway, preventing duplicate charges on retries. Meanwhile, Warehouse executes stock reservation inside single-threaded Redis Lua with a monotonic fencing token so stale cancellations arriving out of order cannot return already-allocated stock.
{{< /faq >}}

---

*This article is part of the [Composable Commerce Migration Series](/series/composable-commerce-migration/). Browse related distributed systems guides in the [Architecture Reading Map](/reading-map/).*

*Designing resilient checkout sagas for high-volume retail? [Book a 1:1 Architecture Consultation](/hire/).*
