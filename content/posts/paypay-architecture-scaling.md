---
title: "PayPay Architecture: Scaling Payments to 70M Users"
slug: "paypay-architecture-scaling"
author: "Lê Tuấn Anh"
date: "2026-06-01T10:00:00+07:00"
lastmod: "2027-01-01T14:00:00+07:00"
draft: false
mermaid: true
categories:
  - "Engineering"
  - "Architecture"
  - "Payments"
tags:
  - "PayPay"
  - "TiDB"
  - "Kafka"
  - "Kubernetes"
  - "GitOps"
  - "Chaos Engineering"
  - "Fintech"
description: "In-depth look at PayPay's engineering stack: handling 70M users and 7.8B transactions/year using TiDB, Kafka event sourcing, and chaos engineering."
ShowToc: true
TocOpen: true
cover:
  image: "/images/posts/paypay-scaling-cover.jpg"
  alt: "PayPay architecture and scaling: distributed payment system engineering in Japan"
  relative: false
canonicalURL: "https://tanhdev.com/posts/paypay-architecture-scaling/"
---

> **Answer-first:** PayPay scales to 70 million registered users, 7.8 billion annual transactions, and 100k+ peak TPS by standardizing 200+ Kubernetes microservices under ArgoCD GitOps, partitioning Kafka payment events by user ID, enforcing atomic Redis 7.4 Lua idempotency guards, and running double-entry ledgers on TiDB NewSQL with Raft replication, Percolator transactions, and TiFlash HTAP fraud analytics.

> **Prerequisite:** Experience with Go 1.25+, Kubernetes GitOps workflows, Apache Kafka consumer partitioning, Redis Lua scripting, and ACID relational database isolation fundamentals (`SELECT ... FOR UPDATE`, double-entry bookkeeping, and distributed transactions).

PayPay launched in October 2018 and grew to 10 million users in just three months, a pace no Japanese fintech had seen before. By 2025, the platform had crossed 70 million registered users and processed 7.8 billion payments per year. Behind that growth sits an engineering organization that scaled both its distributed infrastructure and its operational discipline: service standardization, GitOps deployments, chaos engineering GameDays, and low-latency fraud scoring.

This engineering analysis examines PayPay's architecture based on their publicly shared technical blog posts and conference talks. It covers Kubernetes-first microservices, Kafka-driven event sourcing, TiDB's role in replacing the relational ledger bottleneck, production Go 1.25+ idempotency and sharded ledger patterns, SRE practices, and preparation protocols for high-concurrency campaigns such as the "10 Billion Yen Giveaway."

For the complete technical series on PayPay's architecture, see the [Full PayPay Architecture Series](/series/paypay-architecture/).

---

## PayPay's Hyper-Growth: 70 Million Users and 7.8B Transactions/Year

The "10 Billion Yen Giveaway" campaign in December 2018, offering cashback up to ¥1,000 per transaction, drew 1 million new users in a single day and triggered the platform's first major outage under load. That incident forced a complete architectural rethink.

The choices made across 2019 and 2020 (Kubernetes containerization, Kafka event sourcing, TiDB for the payment ledger, and disciplined SRE testing) explain how PayPay sustained 7.8 billion annual transactions without repeating that meltdown.

### The Scale Numbers

| Metric | 2019 (Post-launch) | 2025 |
| :--- | :--- | :--- |
| Registered users | 5 million | 70+ million |
| Annual transactions | ~200 million | 7.8 billion |
| Daily peak TPS | ~1,000 | ~100,000+ |
| Kubernetes clusters | 2 | 20+ |
| Microservices | ~30 | 200+ |

---

## Microservices on Kubernetes: Standardization and GitOps Deployment Flows

PayPay runs 200+ microservices across multiple Kubernetes clusters. Every large microservices organization faces the same operational problem: how do you maintain consistency and reliability across dozens of autonomous teams?

### Service Standardization

PayPay enforces mandatory standards for every microservice before production promotion:

- **Language:** Primarily Kotlin (JVM) and Go for latency-sensitive or memory-constrained services (see [Building Production Go Microservices](/posts/go-microservices/)).
- **Observability:** Structured JSON logs carrying `trace_id`, Prometheus metrics on `/metrics`, and health checks on `/health`.
- **Resource management:** Explicit CPU and memory requests and limits on every deployment manifest; missing specs fail CI/CD.
- **Circuit breakers:** All inter-service HTTP and gRPC calls wrapped with Resilience4j (JVM) or Go circuit breakers with bounded timeouts.

Teams that miss these gates cannot ship to production. Automated policy checks enforce compliance directly inside the deployment pipeline.

### GitOps with ArgoCD

Every Kubernetes resource (Deployments, ConfigMaps, SealedSecrets, NetworkPolicies) is version-controlled in Git. ArgoCD continuously reconciles live cluster state with the Git-declared desired state:

```mermaid
graph LR
    DEV["Developer"] -->|"git push"| GIT["GitHub: service-configs"]
    GIT -->|"webhook trigger"| CI["CI Pipeline: lint, test, build image"]
    CI -->|"update image tag"| GIT
    GIT --> ARGOCD["ArgoCD"]
    ARGOCD -->|"sync"| K8S["Kubernetes Clusters"]
    K8S -->|"health status"| ARGOCD
```

This GitOps loop gives PayPay three concrete advantages:
- **Audit trail:** Every change maps to a reviewed, revertible Git commit.
- **Drift detection:** ArgoCD flags manual `kubectl apply` drift immediately.
- **Multi-cluster promotion:** Identical manifests promote from `dev` to `staging` to `production` through reviewed branch merges.

For a deeper look at this deployment pattern, see [GitOps at Scale: Kubernetes & ArgoCD for Microservices](/posts/gitops-at-scale-kubernetes-argocd-microservices/).

---

## Event-Driven Messaging: Kafka for Idempotent Financial Processing

### The Idempotency Problem in Financial Kafka Consumers

Kafka broker elections and consumer group rebalances guarantee at-least-once delivery, meaning duplicate messages happen routinely. For financial payment events, processing a duplicate authorization twice creates real balance discrepancies.

PayPay prevents double processing with an **idempotency key guard** at the consumer edge:

```mermaid
sequenceDiagram
    participant KAFKA as Kafka Topic: payment-events
    participant CONSUMER as Payment Consumer
    participant REDIS as Redis 7.4: idempotency-keys
    participant DB as TiDB: ledger_transactions

    KAFKA->>CONSUMER: PaymentEvent {id: "PAY-001", type: "AUTHORIZED", amount: 1500}
    CONSUMER->>REDIS: Lua Script: SET NX PX 24h (state + payload hash)
    alt Key already exists (duplicate or in-flight)
        REDIS-->>CONSUMER: IN_FLIGHT or COMPLETED
        CONSUMER->>KAFKA: ACK (skip duplicate side effect)
    else Key is newly acquired
        REDIS-->>CONSUMER: ACQUIRED
        CONSUMER->>DB: INSERT balanced ledger entries (ACID)
        DB-->>CONSUMER: Success
        CONSUMER->>REDIS: Mark COMPLETED + cache response
        CONSUMER->>KAFKA: ACK
    end
```

### Kafka Topic Design for Payment Events

Payment topics are partitioned by `user_id` (or its hash) so every state transition for a single customer lands on the same consumer in strict order. A refund can never overtake the capture event that precedes it.

Core topics in the payment pipeline:
- `payment-initiated`: User confirmed the payment request.
- `payment-authorized`: Issuing bank or card rail authorized funds.
- `payment-captured`: Funds captured (T+0 direct debit or T+1 card settlement).
- `payment-settled`: Net merchant settlement finalized.
- `payment-reversed`: Refund or chargeback posted as a compensating entry.

This event-sourced log reconstructs any transaction's exact lifecycle on demand, satisfying financial audit requirements in Japan. For a comparable Go implementation using Dapr Pub/Sub, see [Mastering Event-Driven Architecture with Dapr](/posts/mastering-event-driven-architecture-dapr/).

---

## Database Scaling: Why TiDB Replaced Sharded MySQL

A payment ledger demands simultaneous high write throughput, strict zero-sum consistency ($\sum \text{Debits} \equiv \sum \text{Credits}$), multi-row ACID commits, and historical queryability. PayPay's initial MySQL setup hit write saturation during peak campaigns, and application-level MySQL sharding made cross-shard transfers brittle.

### Sharded MySQL (Vitess) vs. TiDB Distributed NewSQL

| Dimension | Application Sharding / Vitess | TiDB Distributed NewSQL |
| :--- | :--- | :--- |
| **Cross-Shard Transactions** | Complex, slower (app-level 2PC) | **Transparent distributed 2PC (Percolator)** |
| **Schema Resharding** | High-risk manual cutovers | **Automatic background 96 MB Region splits** |
| **Cross-Table Joins** | Heavily restricted or banned | **Supported natively via TiDB SQL engine** |
| **Single-Row Latency** | Ultra-fast single shard (< 2ms) | Slightly higher Raft overhead (3–6ms) |
| **Real-Time Fraud HTAP** | Requires separate CDC warehouse | **Built-in TiFlash columnar replicas** |

TiDB also speaks the MySQL wire protocol, allowing PayPay's Kotlin services to retain existing JDBC drivers and MyBatis mappers during the migration.

### Zero-Downtime Dual-Write Migration

PayPay moved from MySQL to TiDB across six weeks using dual writes:
1. Mirror every new transaction to both MySQL and TiDB simultaneously.
2. Run continuous reconciliation jobs comparing row counts and account balances.
3. Shift read traffic gradually to TiDB (replicas first, then primary reads).
4. After 30 days of zero-drift reconciliation, flip off the MySQL write path behind a feature-flag kill switch.

For a deeper architectural comparison across NewSQL engines, see [MySQL Database Scaling: Sharding and TiDB Architecture](/posts/mysql-scaling-sharding-tidb-architecture/) and [Alipay Double 11: 544,000 TPS Architecture Explained](/posts/alipay-double-11-architecture-tps/). For domain boundary decomposition patterns in regulated fintech platforms, see [Banking Microservices in Go: Saga & Event Sourcing](/posts/banking-microservices-architecture/).

---

## Production Implementation: Atomic Idempotency & Sharded Double-Entry Ledger

### TiDB / MySQL 8.4 Hot-Account Sub-Ledger Schema

Mega-merchant settlement accounts and campaign cashback pools become severe lock convoys when modeled as single rows. Partitioning hot accounts into $N=16$ virtual sub-ledger buckets keyed by `(account_id, bucket_id)` keeps concurrent writes spread across disjoint row locks while preserving exact zero-sum accounting in minor currency units (`BIGINT`):

```sql
CREATE TABLE account_sub_buckets (
    account_id      VARBINARY(16) NOT NULL, -- Monotonic UUIDv7
    bucket_id       TINYINT UNSIGNED NOT NULL, -- 0..15 virtual shards
    currency        CHAR(3) NOT NULL,
    available_minor BIGINT NOT NULL DEFAULT 0,
    posted_minor    BIGINT NOT NULL DEFAULT 0,
    version         BIGINT NOT NULL DEFAULT 1,
    updated_at      TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    PRIMARY KEY (account_id, bucket_id),
    CHECK (bucket_id < 16),
    CHECK (available_minor >= 0)
) ENGINE=InnoDB;

CREATE TABLE ledger_transactions (
    transaction_id  VARBINARY(16) PRIMARY KEY,
    idempotency_key VARCHAR(64) NOT NULL UNIQUE,
    currency        CHAR(3) NOT NULL,
    total_minor     BIGINT NOT NULL CHECK (total_minor > 0),
    payload_hash    VARBINARY(32) NOT NULL,
    status          VARCHAR(16) NOT NULL,
    created_at      TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3)
) ENGINE=InnoDB;

CREATE TABLE journal_entries (
    entry_id        VARBINARY(16) PRIMARY KEY,
    transaction_id  VARBINARY(16) NOT NULL,
    account_id      VARBINARY(16) NOT NULL,
    bucket_id       TINYINT UNSIGNED NOT NULL,
    direction       CHAR(6) NOT NULL CHECK (direction IN ('DEBIT', 'CREDIT')),
    amount_minor    BIGINT NOT NULL CHECK (amount_minor > 0),
    created_at      TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    INDEX idx_journal_tx (transaction_id),
    INDEX idx_journal_acct_bucket (account_id, bucket_id)
) ENGINE=InnoDB;
```

### Redis 7.4 Lua Idempotency Guard & Canonical Lock-Ordered Posting (Go 1.25+)

The Go implementation below combines two non-negotiable invariants: an atomic Redis Lua state machine rejecting payload-tampered duplicate keys, and deterministic lexicographical lock sorting `(account_id ASC, bucket_id ASC)` to eliminate AB-BA deadlocks during multi-leg postings:

```go
package paymentledger

import (
	"bytes"
	"context"
	"crypto/sha256"
	"database/sql"
	"encoding/hex"
	"errors"
	"fmt"
	"hash/fnv"
	"slices"
	"time"

	"github.com/google/uuid"
	"github.com/redis/go-redis/v9"
)

var (
	ErrDuplicateInFlight = errors.New("payment already in flight")
	ErrPayloadMismatch   = errors.New("idempotency key reused with different payload")
	ErrImbalancedJournal = errors.New("zero-sum invariant violated: debits != credits")
)

var acquireIdempotencyLua = redis.NewScript(`
local key = KEYS[1]
local reqHash = ARGV[1]
local ttlMs = tonumber(ARGV[2])

local current = redis.call('GET', key)
if not current then
	redis.call('SET', key, 'IN_FLIGHT:' .. reqHash, 'PX', ttlMs)
	return {1, 'ACQUIRED'}
end

local sep = string.find(current, ':')
if not sep then
	return {0, 'CORRUPTED'}
end

local state = string.sub(current, 1, sep - 1)
local storedHash = string.sub(current, sep + 1)
if storedHash ~= reqHash then
	return {0, 'PAYLOAD_MISMATCH'}
end
if state == 'IN_FLIGHT' then
	return {0, 'IN_FLIGHT'}
end
local cached = redis.call('GET', key .. ':result')
return {2, cached or ''}
`)

type PostingLeg struct {
	AccountID  uuid.UUID
	ShardCount uint8 // 1 for normal users, 16 for hot merchant/clearing accounts
	Direction  string
	Amount     int64 // Minor currency units (JPY, cents)
}

type bucketTarget struct {
	AccountID uuid.UUID
	BucketID  uint8
	Direction string
	Amount    int64
}

func AcquireIdempotency(ctx context.Context, rdb *redis.Client, key string, payload []byte, ttl time.Duration) (cached string, acquired bool, err error) {
	sum := sha256.Sum256(payload)
	reqHash := hex.EncodeToString(sum[:])

	raw, err := acquireIdempotencyLua.Run(ctx, rdb, []string{"pay:idemp:" + key}, reqHash, ttl.Milliseconds()).Result()
	if err != nil {
		return "", false, fmt.Errorf("redis idempotency script: %w", err)
	}
	res := raw.([]any)
	code, msg := res[0].(int64), res[1].(string)
	switch code {
	case 1:
		return "", true, nil
	case 2:
		return msg, false, nil
	default:
		if msg == "PAYLOAD_MISMATCH" {
			return "", false, ErrPayloadMismatch
		}
		return "", false, ErrDuplicateInFlight
	}
}

func PostBalancedTransfer(ctx context.Context, db *sql.DB, idempKey, currency string, legs []PostingLeg) (uuid.UUID, error) {
	var debits, credits int64
	targets := make([]bucketTarget, len(legs))

	for i, leg := range legs {
		if leg.Amount <= 0 {
			return uuid.Nil, errors.New("leg amount must be positive")
		}
		if leg.Direction == "DEBIT" {
			debits += leg.Amount
		} else {
			credits += leg.Amount
		}
		var bucket uint8
		if leg.ShardCount > 1 {
			h := fnv.New64a()
			if _, err := h.Write([]byte(idempKey)); err != nil {
				return uuid.Nil, fmt.Errorf("failed to hash idempotency key: %w", err)
			}
			if _, err := h.Write(leg.AccountID[:]); err != nil {
				return uuid.Nil, fmt.Errorf("failed to hash account ID: %w", err)
			}
			bucket = uint8(h.Sum64() % uint64(leg.ShardCount))
		}
		targets[i] = bucketTarget{AccountID: leg.AccountID, BucketID: bucket, Direction: leg.Direction, Amount: leg.Amount}
	}
	if debits == 0 || debits != credits {
		return uuid.Nil, ErrImbalancedJournal
	}

	// Sort composite lock targets canonically to prevent AB-BA deadlocks.
	slices.SortFunc(targets, func(a, b bucketTarget) int {
		if c := bytes.Compare(a.AccountID[:], b.AccountID[:]); c != 0 {
			return c
		}
		return int(a.BucketID) - int(b.BucketID)
	})

	tx, err := db.BeginTx(ctx, &sql.TxOptions{Isolation: sql.LevelReadCommitted})
	if err != nil {
		return uuid.Nil, err
	}
	defer func() { _ = tx.Rollback() }()

	txID, err := uuid.NewV7()
	if err != nil {
		return uuid.Nil, err
	}
	payloadHash := sha256.Sum256(fmt.Appendf(nil, "%s|%s|%d", idempKey, currency, debits))

	if _, err := tx.ExecContext(ctx, `
		INSERT INTO ledger_transactions (transaction_id, idempotency_key, currency, total_minor, payload_hash, status)
		VALUES (?, ?, ?, ?, ?, 'POSTED')
	`, txID[:], idempKey, currency, debits, payloadHash[:]); err != nil {
		return uuid.Nil, fmt.Errorf("insert ledger tx: %w", err)
	}

	for _, t := range targets {
		delta := t.Amount
		if t.Direction == "DEBIT" {
			delta = -t.Amount
		}
		var current int64
		if err := tx.QueryRowContext(ctx, `
			SELECT available_minor FROM account_sub_buckets
			WHERE account_id = ? AND bucket_id = ? FOR UPDATE
		`, t.AccountID[:], t.BucketID).Scan(&current); err != nil {
			return uuid.Nil, fmt.Errorf("lock bucket: %w", err)
		}
		if current+delta < 0 {
			return uuid.Nil, errors.New("insufficient bucket balance")
		}
		if _, err := tx.ExecContext(ctx, `
			UPDATE account_sub_buckets
			SET available_minor = available_minor + ?, posted_minor = posted_minor + ?, version = version + 1
			WHERE account_id = ? AND bucket_id = ?
		`, delta, delta, t.AccountID[:], t.BucketID); err != nil {
			return uuid.Nil, fmt.Errorf("update bucket: %w", err)
		}
		entryID, _ := uuid.NewV7()
		if _, err := tx.ExecContext(ctx, `
			INSERT INTO journal_entries (entry_id, transaction_id, account_id, bucket_id, direction, amount_minor)
			VALUES (?, ?, ?, ?, ?, ?)
		`, entryID[:], txID[:], t.AccountID[:], t.BucketID, t.Direction, t.Amount); err != nil {
			return uuid.Nil, fmt.Errorf("insert journal entry: %w", err)
		}
	}

	return txID, tx.Commit()
}
```

---

## SRE and Chaos Engineering: Simulating Infrastructure Failures Safely

### Failure Injection Scenarios

PayPay uses Litmus Chaos (CNCF-graduated) on Kubernetes to validate resilience against real failure modes:

- **Pod Kill:** Terminate random pods to confirm fast replacement and graceful degradation.
- **Network Latency:** Inject 500ms to 2,000ms latency between service pairs to verify timeouts and circuit breaker trips.
- **Node Drain:** Evict all pods from a worker node to test `PodDisruptionBudgets` and multi-zone failover.
- **Kafka Broker Failure:** Drop a broker to verify producers survive leader election delays without data loss.

### The GameDay Model

Rather than leaving destructive experiments running continuously on live traffic, PayPay schedules quarterly two-hour GameDays:
1. **Announce:** Notify stakeholders 48 hours ahead.
2. **Inject:** Trigger a pre-approved fault scenario.
3. **Observe:** Verify alerts fire inside SLA thresholds.
4. **Respond:** On-call engineers execute runbooks independently.
5. **Retrospect:** Convert monitoring or runbook gaps into next-sprint work.

Across 20+ GameDays since 2020, this loop systematically retired hidden failure paths before real peaks hit them.

---

## High-Concurrency Campaigns: Preparing for "10 Billion Yen Giveaways"

Major cashback campaigns produce traffic spikes resembling Alipay's Double 11. Before each launch, PayPay runs a five-step readiness protocol:

1. **Traffic forecast modeling:** Convert expected participation into peak TPS using historical funnel conversion rates.
2. **Capacity testing:** Load-test production-identical staging at 150% of projected peak and scale any saturating tier.
3. **Graceful degradation testing:** Inject artificial latency into non-critical features (loyalty points, search history) and confirm clean fallback UIs.
4. **Rate limit tuning:** Recalibrate per-user and per-IP throttles for campaign burst behavior.
5. **Rollback preparation:** Verify feature-flag kill switches disable campaign logic within 60 seconds.

Campaign quota tracking relies on atomic Redis decrements, following the same edge protection pattern detailed in [Shopee Flash Sale Architecture: Rate Limiting & Redis](/posts/shopee-flash-sale-architecture/): pre-populate a quota key, decrement atomically with `DECRBY` in Lua, reject when below zero, and settle eligibility asynchronously into TiDB.

---

## AI and PayPay's Real-Time Fraud Systems

PayPay evaluates every payment in under 10ms using an XGBoost gradient boosting service fed by five feature families:
- **Velocity features:** Transaction counts over rolling 1-hour, 6-hour, and 24-hour windows.
- **Amount anomaly:** Deviation from the user's historical spend distribution.
- **Device fingerprint:** Newly seen devices or fingerprints shared across accounts.
- **Merchant category:** Departure from usual spending categories.
- **Network signals:** Known VPN, proxy, or datacenter IP ranges.

Kafka Streams computes rolling aggregations into a low-latency Redis feature store, while TiFlash supplies analytical history without stealing CPU from OLTP ledger writes.

---

## Frequently Asked Questions

{{< faq q="What database does PayPay use for its payment transaction ledger?" >}}
PayPay migrated from MySQL to TiDB for its payment transaction ledger. TiDB provides horizontal scaling with distributed ACID transactions via Percolator two-phase commit, MySQL wire-protocol compatibility for minimal application changes, and HTAP analytics via TiFlash columnar replicas isolated from OLTP writes.
{{< /faq >}}

{{< faq q="How does PayPay guarantee transaction idempotency with Kafka?" >}}
Consumers execute an atomic Redis Lua script that sets an idempotency key with a 24-hour TTL and stores a SHA-256 hash of the request payload. Duplicate keys in `IN_FLIGHT` or `COMPLETED` states skip re-execution, while mismatched payload hashes fail immediately to prevent tampering or silent corruption during Kafka rebalances.
{{< /faq >}}

{{< faq q="How do hot-account sub-ledger buckets prevent database lock convoys during campaigns?" >}}
High-velocity merchant settlement or cashback pool accounts are partitioned into 16 virtual `(account_id, bucket_id)` rows. Inflows hash deterministically across buckets, while multi-leg transactions acquire row locks in strict ascending `(account_id, bucket_id)` order, cutting lock contention and eliminating AB-BA deadlocks without breaking zero-sum double-entry accounting.
{{< /faq >}}

{{< faq q="How does PayPay scale during high-concurrency marketing campaigns?" >}}
Teams run capacity tests at 150% of forecast peak TPS, keep 60-second feature-flag kill switches ready, throttle non-critical UI surfaces gracefully, and absorb quota spikes with atomic Redis `DECRBY` counters before asynchronously settling eligible rewards into TiDB.
{{< /faq >}}

---

For a community-banking perspective applying the same double-entry ledger and batch invariants, see [Microfinance Core Banking System: Architecture & Engineering Guide](/posts/deconstructing-microfinance-core-banking-architecture/). For the broader architecture path across ISO standards and composable cores, explore the [Core Banking Architecture series](/series/core-banking-architecture/) and the [Learning Path to Core Banking Developer](/series/core-banking-developer/).

{{< author-cta >}}

## Explore by Category

- [Engineering](/categories/engineering/) — every in-depth article I have published on this topic.
- [Architecture](/categories/architecture/) — every in-depth article I have published on this topic.
- [Payments](/categories/payments/) — every in-depth article I have published on this topic.
