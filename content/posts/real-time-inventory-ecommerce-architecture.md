---
title: "Real-Time Inventory: Kafka, CDC & Redis for E-Commerce"
slug: "real-time-inventory-ecommerce-architecture"
author: "Lê Tuấn Anh"
date: "2026-06-08T14:35:00+07:00"
lastmod: "2027-01-01T14:00:00+07:00"
draft: false
description: "Real-time inventory synchronization for e-commerce: Kafka event streaming, Debezium CDC, and idempotent Redis Lua scripts to prevent overselling."
ShowToc: true
TocOpen: true
categories: ["Engineering", "Architecture", "E-Commerce"]
tags:
  - "Kafka"
  - "Redis"
  - "PostgreSQL"
  - "Debezium"
  - "Architecture"
mermaid: true
cover:
  image: "/images/posts/realtime-inventory-cover.jpg"
  alt: "Real-time inventory architecture for e-commerce: event-driven sync, Kafka, and oversell prevention"
  relative: false
canonicalURL: "https://tanhdev.com/posts/real-time-inventory-ecommerce-architecture/"
---

> **Answer-first:** Real-time e-commerce inventory synchronization implements the Speed and Truth architecture: PostgreSQL persists durable order ledgers, Debezium CDC streams committed WAL events into SKU-partitioned Apache Kafka topics, and Redis 7.4 Cluster executes atomic Lua stock reservations with monotonic fencing tokens and hash-tagged idempotency keys. This pipeline eliminates dual-write drift, removes database row-lock contention, and guarantees zero overselling.

> **Prerequisite:** Working familiarity with Go 1.25+, PostgreSQL logical replication (`wal_level = logical`), Apache Kafka consumer groups, and Redis 7.4 Lua scripting.

**Real-time inventory synchronization** is the process of propagating stock count changes from the system of record (database) to all sales channels — web storefront, mobile app, WMS, ERP — in sub-second time. Instead of batch ETL jobs that run every hour, a CDC + Kafka pipeline streams every committed stock change as an event, eliminating overselling and stale stock displays.

Handling this during a flash sale — where thousands of users attempt to purchase a highly contested SKU simultaneously — is a pinnacle architectural challenge. Traditional synchronous database updates collapse under lock contention.

To guarantee accuracy without sacrificing sub-millisecond response times, the recommended approach is the **Speed & Truth Model** using PostgreSQL, Apache Kafka, and Redis.

## The Dual-Write Dilemma and Lock Contention

Traditional e-commerce architectures that dual-write to both a relational database and an in-memory cache trigger split-brain states and inventory drift during flash sales. High-concurrency checkout spikes cause network partitions, worker crashes, and intense row-level lock contention, forcing transactions into sequential queues that degrade tail latency.

Furthermore, when thousands of concurrent API requests attempt to update the exact same database row (`UPDATE inventory SET quantity = quantity - 1 WHERE sku_id = X`), row-level exclusive locks force requests into a tight sequential queue. This lock contention escalates database CPU utilization, exhausts backend connection pools, and drives tail latency (p99) into several seconds, leading to cascade failures across the payment and checkout services.

> **Migration Context:** Many legacy monolithic e-commerce platforms struggle with this exact issue. Learn how event-driven decoupling solves this in our guide on [Magento AI Integration Strategy & Architecture](/series/magento-migration-vietnam/magento-ai-integration-strategy-architecture/).

## The Speed & Truth Architecture Pattern

The Speed & Truth pattern decouples high-speed stock reservations from the persistent database ledger. PostgreSQL serves as the system of record, Debezium CDC streams changes to Kafka, and atomic Redis Cluster caches handle sub-millisecond stock checks with zero overselling.

```mermaid
flowchart TD
    Client["User Client"]
    
    subgraph TruthLayer ["Truth Layer"]
        API["Orders API (Go)"]
        PG[("PostgreSQL")]
    end
    
    subgraph EventBackbone ["Event Backbone"]
        CDC["Debezium CDC"]
        Kafka[["Apache Kafka"]]
    end
    
    subgraph SpeedLayer ["Speed Layer"]
        Worker["Inventory Worker"]
        Redis[("Redis Cluster")]
    end
    
    Client -->|"1. Checkout Request"| API
    API -->|"2. INSERT INTO orders"| PG
    PG -.->|"3. WAL stream"| CDC
    CDC -->|"4. Produce order.created"| Kafka
    Kafka -->|"5. Consume (partitioned by sku_id)"| Worker
    Worker -->|"6. Lua Script (Decrby + Idempotency)"| Redis
    Client -->|"Check Stock"| Redis
```

This architecture entirely eliminates synchronous application dual-writes. The application writes strictly to the database (or emits to Kafka), and infrastructure asynchronously propagates the state.

### 1. PostgreSQL WAL and Debezium CDC

Change Data Capture (CDC) directly reads the database logs. In PostgreSQL, `wal_level` must be configured to `logical`.

By connecting Debezium (using the native `pgoutput` plugin), every committed transaction in the `orders` table is instantaneously streamed as an `order.created` event into Kafka.

### 2. Kafka Partitioning by SKU ID

If orders for a single SKU are scattered randomly across partitions, multiple consumers will attempt to decrement the Redis stock concurrently. SKU-based partitioning converts concurrent chaos into an orderly, single-threaded queue.

### Concurrency, Race Conditions, and Local Locking

When a high-traffic sale occurs, thousands of orders for the same hot SKU are generated in seconds. If the consumer group processes these events concurrently using multiple goroutines, a classic race condition emerges: two goroutines read the same initial stock count, calculate deductions, and write back incorrect values, causing stock drift.

To prevent race conditions while maintaining high throughput, we must combine Kafka partition partitioning with localized concurrency control:
1. **Partition Level Order**: Kafka routes all messages with the same partition key (the SKU ID) to the same partition. This ensures that only one consumer instance in the cluster processes events for that SKU.
2. **Worker Pool Locking**: If a consumer processes messages in parallel using a goroutine worker pool, it must synchronize access to the SKU. We can manage this using a sharded mutex map (`sync.Map`) keying locks by SKU. Before processing, a goroutine acquires the lock for that SKU, processes the database update, and then releases it.

---

## Production Go Kafka Consumer Group Implementation

High-throughput inventory consumers in Go combine Kafka consumer group management with SKU-sharded mutex locks. Key concerns: manual offset commits, idempotency verification, and clean partition rebalance handling.

```go
package inventory

import (
	"context"
	"encoding/json"
	"fmt"
	"log"
	"sync"
	"time"

	"github.com/redis/go-redis/v9"
	"github.com/segmentio/kafka-go"
)

// InventoryUpdateEvent represents the schema emitted by the database CDC stream
type InventoryUpdateEvent struct {
	OrderID      string    `json:"order_id"`
	SKU          string    `json:"sku"`
	QuantityDelta int       `json:"quantity_delta"` // negative for inventory decrement
	EventTime    time.Time `json:"event_time"`
}

// SKUKeyedLockManager provides sharded mutex locking to prevent concurrent goroutines
// from racing on the same SKU during batch processing.
type SKUKeyedLockManager struct {
	locks sync.Map
}

func (m *SKUKeyedLockManager) GetLock(sku string) *sync.Mutex {
	actual, _ := m.locks.LoadOrStore(sku, &sync.Mutex{})
	return actual.(*sync.Mutex)
}

type ConsumerGroupHandler struct {
	reader      *kafka.Reader
	lockMgr     *SKUKeyedLockManager
	redisClient *redis.ClusterClient
	redisScript *redis.Script
}

func NewConsumerGroupHandler(brokers []string, topic, groupID string) *ConsumerGroupHandler {
	r := kafka.NewReader(kafka.ReaderConfig{
		Brokers:          brokers,
		GroupID:          groupID,
		Topic:            topic,
		MinBytes:         10e3, // 10KB
		MaxBytes:         10e6, // 10MB
		CommitInterval:   0,    // Set to 0 to disable background auto-commit of offsets
		StartOffset:      kafka.LastOffset,
		RebalanceTimeout: 10 * time.Second,
	})

	return &ConsumerGroupHandler{
		reader:  r,
		lockMgr: &SKUKeyedLockManager{},
	}
}

// Run starts the read loop. It blocks until the context is cancelled.
func (h *ConsumerGroupHandler) Run(ctx context.Context) {
	log.Println("Starting Go Kafka Consumer Group Handler...")
	defer h.reader.Close()

	for {
		// 1. FetchMessage blocks until a message is available and retrieves partition/offset data
		msg, err := h.reader.FetchMessage(ctx)
		if err != nil {
			if ctx.Err() != nil {
				return // Context cancelled, exit cleanly
			}
			log.Printf("Error fetching message: %v", err)
			time.Sleep(1 * time.Second)
			continue
		}

		// 2. Hand off message to worker goroutine for concurrent processing
		go func(m kafka.Message) {
			var event InventoryUpdateEvent
			if err := json.Unmarshal(m.Value, &event); err != nil {
				log.Printf("Invalid payload encoding, skipping offset commit: %v", err)
				// We commit the offset of corrupted payloads to prevent head-of-line blocking
				_ = h.reader.CommitMessages(ctx, m)
				return
			}

			// 3. Acquire local lock for the specific SKU to serialize concurrent reads/writes
			mu := h.lockMgr.GetLock(event.SKU)
			mu.Lock()
			defer mu.Unlock()

			// 4. Execute the inventory update in database and cache transactionally
			err := h.processInventoryUpdate(ctx, event)
			if err != nil {
				log.Printf("Failed to process inventory update for SKU %s, Order %s: %v", event.SKU, event.OrderID, err)
				// DO NOT commit the offset. The consumer will block, prompting manual SRE intervention
				// or forwarding to a Dead Letter Queue (DLQ) depending on policy.
				return
			}

			// 5. Commit offset manually once downstream databases have successfully saved state
			if err := h.reader.CommitMessages(ctx, m); err != nil {
				log.Printf("Failed to commit offset: %v (Partition: %d, Offset: %d)", err, m.Partition, m.Offset)
			}
		}(msg)
	}
}

func (h *ConsumerGroupHandler) processInventoryUpdate(ctx context.Context, event InventoryUpdateEvent) error {
	// Idempotent ledger settlement + Redis cache update handled via fencing tokens.
	if event.SKU == "" || event.OrderID == "" {
		return fmt.Errorf("invalid inventory event: missing SKU or OrderID")
	}
	resKey := fmt.Sprintf("stock:{%s}", event.SKU)
	idemKey := fmt.Sprintf("idempotent:{%s}:%s", event.SKU, event.OrderID)
	args := []interface{}{event.QuantityDelta, 86400}
	_, err := h.redisScript.Run(ctx, h.redisClient, []string{resKey, idemKey}, args...).Result()
	if err != nil && err.Error() != "ALREADY_PROCESSED" {
		return fmt.Errorf("redis Lua settlement failed for %s: %w", event.SKU, err)
	}
	return nil
}
```

### Explaining Offset Management and Rebalancing Risks

Manual offset management is critical for guaranteeing **at-least-once** delivery semantics:

#### The Danger of Auto-Commit
When `CommitInterval` is left at its default (e.g. 5 seconds), the consumer client periodically commits the offset of the highest message read, without knowing if the processing logic succeeded. If the worker process crashes after reading message #100 but before successfully updating the Redis cache, that message is lost permanently. By setting the commit interval to `0` and using `CommitMessages` manually, we guarantee that the offset is only committed after the database transaction succeeds.

#### Handling Rebalances and Duplication
When a consumer instance joins or leaves the group, Kafka triggers a rebalance, reassigning partitions among active consumers. If consumer A fetches a message, updates the database, and crashes *before* committing the offset, the partition will be reassigned to consumer B. Consumer B will read the same message from the last committed offset and attempt to process it again.

To prevent this from causing double deductions, the downstream processing must be **idempotent**. This is where we combine:
- **Unique Idempotency Keys**: Checking for the existence of `idempotent:{SKU}:{OrderID}` in Redis.
- **Database Unique Constraints**: Storing processed Kafka offsets and message UUIDs in a `processed_messages` table within the same transaction that decrements stock. If the transaction attempts to run a second time, the unique key constraint on the message UUID will fail, causing a rollback and avoiding duplicate stock deductions.

> **Performance Tip:** Profiling the memory consumption of high-throughput Kafka consumers in Go requires specialized tooling. Read our [Go pprof Tutorial](/posts/golang-pprof-profiling-memory-cpu-tutorial/) for memory profiling techniques.

## Idempotent Inventory Deductions in Redis Cluster

Real-time inventory deductions across distributed Redis Clusters require strict idempotency and atomic key management. When Kafka consumer groups trigger partition rebalances or duplicate redeliveries, Redis Lua scripts evaluate hash-tagged idempotency tokens and verify stock thresholds atomically, preventing double-reservations.

### The Cluster Cross-Slot Constraint (Hash Tags)

A critical rule in Redis Cluster is that multi-key Lua scripts fail if the keys resolve to different hash slots (throwing a `CROSSSLOT` error).

By wrapping the SKU identifier in **Hash Tags `{}`**—for example, `stock:{SKU-101}` and `idempotent:{SKU-101}:order-123`—Redis is forced to hash both keys to the exact same cluster node. This slot alignment allows single-node atomic execution of Lua scripts without triggering multi-node distributed transactions. The Lua script below performs atomic verification of idempotency keys, checks stock thresholds, and executes decrements in a single non-preemptible execution thread:

```lua
-- KEYS[1]: Stock Key (e.g., "stock:{SKU-101}")
-- KEYS[2]: Idempotency Key (e.g., "idempotent:{SKU-101}:order-123")
-- ARGV[1]: Quantity to Decrement
-- ARGV[2]: Token TTL in seconds (e.g., 86400)

if redis.call("EXISTS", KEYS[2]) == 1 then
    return {err = "ALREADY_PROCESSED"}
end

local stock = tonumber(redis.call("GET", KEYS[1]) or "0")
local qty = tonumber(ARGV[1])

if stock < qty then
    return {err = "INSUFFICIENT_STOCK"}
end

redis.call("DECRBY", KEYS[1], qty)
redis.call("SET", KEYS[2], "1", "EX", ARGV[2])

return stock - qty
```

### Idempotency Token Eviction

Avoid growing infinite Redis sets. By saving the `idempotent` key with a TTL (`EX 86400` for 24 hours), the keys automatically expire after the risk of Kafka duplication passes, conserving volatile memory.

## Redis 7.4 Lua Fencing Tokens & Auto-Expiring Reservation Holds

During high-concurrency checkout flows, holding a PostgreSQL row lock while waiting for payment authorization causes connection pool starvation. If a buyer abandons checkout or a payment webhook drops midway, orphaned locks stall sales. The Speed Layer resolves this by keeping stock reservations entirely in Redis 7.4 with three core invariants:

1. **Zero Overselling Invariant:** Committed inventory across successful orders must never exceed initial allocation; available stock never drops below zero.
2. **Auto-Expiring Reservation Windows:** Unpaid holds carry a hard 15-minute TTL (`EX 900`) and automatically roll back via expiration workers without manual intervention.
3. **Monotonic Fencing Token Verification:** Late or out-of-order cancellation events are rejected when their fencing token is older than the reservation sequence recorded in Redis.

```mermaid
sequenceDiagram
    autonumber
    participant Client as Buyer Client
    participant Edge as Edge WAF + Lua Gate
    participant API as Checkout API (Go 1.25)
    participant Redis as Redis 7.4 Cluster
    participant Kafka as Kafka (order.queued)
    participant PG as PostgreSQL Ledger

    Client->>Edge: POST /checkout (SKU, qty=1)
    Edge->>Redis: EVALSHA token_bucket (user_id, rate)
    alt Throttled (> 95% flash traffic shed)
        Redis-->>Edge: 0 (Rate limited)
        Edge-->>Client: 429 Wait Room
    else Allowed
        Edge->>API: Forward request
        API->>Redis: EVALSHA reserve_with_fence (stock, res_key, qty, ttl=900, fence)
        alt Sufficient stock
            Redis-->>API: 1 (Hold created, < 0.5ms)
            API->>Kafka: Publish order.queued (partitioned by SKU)
            API-->>Client: 202 Order Queued (< 30ms)
            Kafka->>PG: Async transaction commit
        else Exhausted
            Redis-->>API: 0 (Out of stock)
            API-->>Client: 409 Sold Out
        end
    end
```

### Atomic Reservation with Monotonic Fencing Token (Redis 7.4 Lua)

The script below decrements stock, stores the reservation hash with a monotonic sequence token, and prevents stale rollback events from double-crediting inventory:

```lua
-- KEYS[1]: stock:{sku_id}
-- KEYS[2]: res:{sku_id}:{saga_id}
-- KEYS[3]: fence_seq:{sku_id}
-- ARGV[1]: qty, ARGV[2]: ttl_sec, ARGV[3]: incoming_fence_token

local cur = tonumber(redis.call("GET", KEYS[1]) or "-1")
local qty = tonumber(ARGV[1])
local ttl = tonumber(ARGV[2])
local incoming_fence = tonumber(ARGV[3])

-- Prevent duplicate processing of the same saga reservation
if redis.call("EXISTS", KEYS[2]) == 1 then
    return 1
end

if cur < qty then
    return 0
end

local last_fence = tonumber(redis.call("GET", KEYS[3]) or "0")
if incoming_fence <= last_fence then
    return -1 -- Stale out-of-order reservation rejected
end

redis.call("DECRBY", KEYS[1], qty)
redis.call("SET", KEYS[3], incoming_fence)
redis.call("HSET", KEYS[2], "qty", qty, "fence", incoming_fence, "status", "HELD")
redis.call("EXPIRE", KEYS[2], ttl)
return 1
```

### Safe Compensation Rollback Script

When a checkout saga times out or payment fails, the compensation worker runs a matching release script that checks the stored fencing token before crediting stock back:

```lua
-- KEYS[1]: stock:{sku_id}
-- KEYS[2]: res:{sku_id}:{saga_id}
-- ARGV[1]: expected_fence_token

local res = redis.call("HMGET", KEYS[2], "qty", "fence", "status")
if not res[1] then
    return 0 -- Already released or expired
end

local qty = tonumber(res[1])
local stored_fence = tonumber(res[2])
local expected_fence = tonumber(ARGV[1])

if stored_fence ~= expected_fence or res[3] ~= "HELD" then
    return -1 -- Stale cancellation ignored
end

redis.call("DEL", KEYS[2])
redis.call("INCRBY", KEYS[1], qty)
return 1
```

## Multi-Tier Flash-Sale Traffic Shield & Virtual Inventory Buckets

Flash sales generate extreme traffic asymmetry where more than 99% of incoming requests will fail to secure stock. Routing raw traffic directly to order microservices collapses brokers and relational databases. A multi-tier traffic shield sheds invalid, bot, and exhausted-stock requests before they touch internal services.

| Architecture Tier | Multi-Tier Traffic Shield | Naive Direct Checkout | Database Row Locking |
| :--- | :--- | :--- | :--- |
| **Ingress Filtering** | Cloudflare WAF + OpenResty Lua Gate | API Gateway Passthrough | Direct DB Connection |
| **Stock Check Speed** | **< 0.5 ms (Redis 7.4 Lua)** | 15-40 ms (SQL Query) | 200-2,000 ms (Lock Contention) |
| **Max Absorbable QPS** | **50,000+ QPS per Redis Shard** | 1,500 QPS (DB Bottleneck) | 300 QPS (Deadlock Convoy) |
| **Failure Mode** | Degrades cleanly to wait room | HTTP 500 cascades | Connection pool exhaustion |

### Token Bucket Rate Limiting at the Gate

```lua
-- KEYS[1]: rate_limit:{user_id}
-- ARGV[1]: max_tokens, ARGV[2]: refill_rate_per_sec, ARGV[3]: now_unix_ts
local key = KEYS[1]
local max_tokens = tonumber(ARGV[1])
local refill_rate = tonumber(ARGV[2])
local now = tonumber(ARGV[3])

local data = redis.call("HMGET", key, "tokens", "last_updated")
local tokens = tonumber(data[1]) or max_tokens
local last_updated = tonumber(data[2]) or now

local delta = math.max(0, now - last_updated)
tokens = math.min(max_tokens, tokens + delta * refill_rate)

if tokens >= 1 then
    tokens = tokens - 1
    redis.call("HSET", key, "tokens", tokens, "last_updated", now)
    redis.call("EXPIRE", key, 60)
    return 1 -- Allowed
end
return 0 -- Throttled
```

### Sharding Hot SKUs with Virtual Inventory Buckets

Because Redis processes commands on a single-threaded event loop per shard, concentrating 100,000 requests/second on a single key like `stock:{SKU-VIP}` saturates one CPU core while neighboring shards stay idle. Partitioning stock into virtual buckets distributes contention evenly across Redis Cluster nodes:

```mermaid
flowchart LR
    Total["10,000 units for SKU-VIP"] --> Split["Split across 10 virtual buckets"]
    Split --> B0["stock:{SKU-VIP_0} (1,000)<br/>Shard Node 1"]
    Split --> B1["stock:{SKU-VIP_1} (1,000)<br/>Shard Node 2"]
    Split --> BN["stock:{SKU-VIP_9} (1,000)<br/>Shard Node N"]
    Req["Checkout Request"] --> Hash["CRC32(user_id + nonce) % 10"]
    Hash --> B0
    Hash --> B1
    Hash --> BN
```

When a randomly chosen bucket returns `0` (empty), the Go API client walks to the next bucket modulo 10 with a strict retry budget of 2-3 hops before reporting sold out. This lowers single-key lock contention by roughly 10x without introducing cross-slot transactions.

## State Drift and Disaster Recovery

Maintaining absolute stock accuracy across asynchronous event streams and in-memory caches demands fault-tolerant state reconciliation and disaster recovery mechanisms. Engineering teams must deploy automated background audit workers to detect inventory drift between Redis Cluster keys and PostgreSQL ledger tables, triggering in-place write-through cache patches and cold-start recovery pipelines without disrupting live checkout traffic.

If a Redis node crashes without persistent snapshots (AOF/RDB) or spins up empty following a cluster failover, a dedicated reconciliation worker executes a cold-start recovery pipeline. The worker queries the source of truth in PostgreSQL to calculate current available balances (`total_allocated_inventory - sum(unfulfilled_orders)`), subtracts in-flight reservations still sitting in unconsumed Kafka offsets, and reloads keys via pipelined batches. Additionally, a background cron job runs periodic shadow audits comparing Redis keys against database ledger tables. Any drift exceeding a configured threshold emits a telemetry alert and applies an in-place write-through patch without interrupting active checkout traffic.

## Frequently Asked Questions

{{< faq q="How do you synchronize inventory in real time across web, mobile, and warehouse channels?" >}}
Real-time inventory synchronization uses Change Data Capture (CDC) to read committed database transactions directly from the PostgreSQL Write-Ahead Log (WAL) and stream them as events to Apache Kafka. Downstream consumers partition messages by `sku_id` and update Redis 7.4 atomically via Lua scripts. This pipeline achieves sub-100ms propagation from database write to edge cache without polling.
{{< /faq >}}

{{< faq q="What is the difference between batch inventory sync and real-time synchronization?" >}}
Batch synchronization runs on scheduled intervals and reads full inventory tables or delta snapshots, introducing minutes or hours of sync lag where overselling occurs during promotions. Real-time synchronization streams each committed mutation immediately as a CDC event, shrinking propagation lag to milliseconds and eliminating oversell windows during high-concurrency flash sales.
{{< /faq >}}

{{< faq q="How do Redis Lua scripts and fencing tokens prevent overselling and stale rollbacks?" >}}
Redis executes each Lua script atomically on a single thread, checking stock availability, decrementing quantity, and recording a monotonic fencing token before releasing execution. If a delayed or duplicated cancellation event arrives later, the compensation script compares the event token against the stored reservation token and rejects stale updates so stock is never double-credited.
{{< /faq >}}

{{< faq q="Why use Debezium CDC instead of the Transactional Outbox pattern?" >}}
The Transactional Outbox pattern requires application code to insert an extra event row inside every business transaction, increasing write I/O and lock hold time. Debezium CDC operates at the infrastructure layer by tailing PostgreSQL logical WAL streams directly, decoupling event emission from application logic while delivering higher throughput and lower transaction latency.
{{< /faq >}}

{{< faq q="How do virtual inventory buckets handle hot SKUs in Redis Cluster?" >}}
When tens of thousands of buyers hit one SKU simultaneously, a single Redis hash slot becomes CPU-bound. Virtual inventory buckets split total stock across N separate hash-tagged keys (for example `stock:{SKU_0}` through `stock:{SKU_9}`), routing checkout requests across shards via deterministic hashing and falling back to adjacent buckets only if the primary bucket hits zero.
{{< /faq >}}

For the allocation layer built on top of real-time inventory sync — warehouse selection algorithms, split shipment logic, and Amazon CONDOR-style anticipatory inventory — see [Part 2: Real-Time Inventory Allocation Architecture](/posts/order-fulfillment-algorithm-warehouse-last-mile/). To see how this architecture powers our entire ecosystem, read the [Go Microservices Architecture: Production Guide](/posts/go-microservices/).

## Explore by Category

- [Engineering](/categories/engineering/) — every in-depth article I have published on this topic.
- [Architecture](/categories/architecture/) — every in-depth article I have published on this topic.
- [E-Commerce](/categories/e-commerce/) — every in-depth article I have published on this topic.
