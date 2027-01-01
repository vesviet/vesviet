---
title: "Mastering Event-Driven Architecture with Dapr Pub/Sub"
slug: "mastering-event-driven-architecture-dapr"
author: "Lê Tuấn Anh"
date: "2026-04-12T09:05:00+07:00"
lastmod: "2027-01-01T16:00:00+07:00"
draft: false
mermaid: true
tags: ["Event-Driven", "Dapr", "Golang", "Go", "Architecture", "Microservices", "Kafka", "Saga"]
description: "Decouple a 21+ microservice ecosystem using Event-Driven Architecture. Ensure data consistency via Sagas, Dead Letter Queues, and Idempotent handlers."
categories: ["Architecture", "Engineering"]
ShowToc: true
TocOpen: true
cover:
  image: "/images/posts/radar-22-07-event-driven-agentic-sagas-dapr-workflows-go.jpg"
  alt: "Mastering event-driven architecture with Dapr: pub/sub, bindings, and actor model in Go microservices"
  relative: false
canonicalURL: "https://tanhdev.com/posts/mastering-event-driven-architecture-dapr/"
---

> **Answer-first:** Event-driven architecture with Dapr Pub/Sub decouples Go microservices behind a localhost sidecar so teams swap brokers (Redis, Kafka, RabbitMQ) through YAML rather than application rewrites. Combining the transactional outbox pattern, `{service}.{entity}.{action}` event naming, idempotent consumers, and dead-letter topics keeps distributed workflows reliable under at-least-once delivery and partial outages.

> **Prerequisite:** Working knowledge of Go HTTP/gRPC services, SQL transactions, Kubernetes Pod sidecars, and basic message-broker concepts (consumer groups, partitions, retries, and dead-letter queues).

Splitting a monolith into strict **Domain-Driven Design (DDD)** bounded contexts lets teams deploy independently, yet turning one database into 20 isolated PostgreSQL instances raises a hard question: **how do we keep data consistent across disconnected services without cascading outages?**

**Event-Driven Architecture (EDA)** addresses this by replacing blocking HTTP chains with asynchronous domain events emitted through a broker. When the Notification service slows down, checkout still completes.

This guide walks through implementing EDA in Go using **Dapr v1.14–v1.15**: sidecar pub/sub setup, event naming, choreography vs. orchestration Sagas, idempotent handlers, DLQ routing, and five production pitfalls worth catching early.

---

## Dapr Pub/Sub Architecture for Go Microservices

**Dapr is NOT a message broker; it is a sidecar abstraction layer running as a separate process next to every service. Your Go code calls `dapr.PublishEvent(ctx, "pubsub", "orders", payload)` where `"pubsub"` is a component name in YAML rather than hardcoded Kafka config. Swap from Redis (local dev) to Kafka (production) by changing one YAML field, with zero Go code changes. The sidecar adds ~1ms localhost latency per hop.**

Before writing a single `PublishEvent` call, you need to understand what Dapr actually is, because most tutorials misrepresent it.

**Dapr (Distributed Application Runtime)** is not a message broker. It is an **abstraction layer** that runs as a sidecar process next to every service in your Kubernetes cluster. Your Go service never talks directly to Kafka, RabbitMQ, or Redis. It talks to the local Dapr sidecar via HTTP or gRPC (over localhost), and the sidecar handles all the broker-specific communication.

```mermaid
flowchart LR
    App["Go Service (:8080)"] <-->|"localhost HTTP/gRPC (sub-ms)"| Sidecar["Dapr Sidecar (:3500 / :50001)"]
    Sidecar <-->|"Component YAML"| Broker["Kafka / RabbitMQ / Redis"]
```

### Why This Matters for Go Engineers

**Infrastructure portability:** Your Go service calls `dapr.PublishEvent(ctx, "pubsub", "orders", payload)`. That `"pubsub"` is the component name defined in a YAML file, not hardcoded Kafka config. Switching from Redis (local development) to Kafka (production) means changing a YAML file, not rewriting service code.

**No broker SDK sprawl:** Without Dapr, every service imports `sarama` (Kafka) or `amqp` (RabbitMQ), each with its own connection management, offset handling, and error semantics. With Dapr, your Go code uses a single, uniform `go-sdk` API regardless of the underlying broker.

**Built-in resilience:** Dapr handles retries, circuit breaking, dead-letter routing, and mTLS between services, configured via YAML rather than coded into every service individually.

### Dapr vs. Kafka Directly: When to Choose Which

This is the question every Go team asks. They are not competing technologies; Dapr can use Kafka as its backend. The decision is about the abstraction:

| Use Dapr Pub/Sub when... | Use Kafka directly when... |
|---|---|
| Polyglot services (Go, Python, Node.js) | You need Kafka Streams / ksqlDB for stream processing |
| You may swap brokers in the future | Latency budget is extremely tight (< 1ms per hop) |
| You want built-in retries and DLQ via YAML | Your team has deep Kafka expertise and no need for portability |
| Rapid development is the priority | You need granular partition management / offset control |

The Dapr sidecar adds approximately **sub-millisecond to ~1ms latency per hop** via the localhost loopback. For the vast majority of e-commerce and fintech workloads, this is an acceptable tradeoff for the developer velocity gains.

> [!NOTE]
> Do not run Dapr and Istio mTLS simultaneously without disabling one of them: the double sidecar overhead compounds and you end up with redundant mTLS on the same traffic path.

---

## Setting Up Dapr Pub/Sub in Go

**Four-step Dapr setup in Go: (1) define a `Component` YAML with `type: pubsub.kafka` and broker address; (2) publish with a single `client.PublishEvent(ctx, "pubsub", "checkout.order.created", event)` call; (3) subscribe by registering an HTTP route handler via `s.AddTopicEventHandler`; (4) for background workers without HTTP servers, use the v1.14 streaming subscription (`client.Subscribe`) with `msg.Success()` / `msg.Fail()` acks.**

### Step 1: Define the Pub/Sub Component

Dapr configures message channels via declarative YAML components. This manifest configures Kafka as the underlying broker while exposing a uniform `pubsub` reference name:

```yaml
# components/pubsub.yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: pubsub          # This name is what your Go code references
  namespace: default
spec:
  type: pubsub.kafka    # Use pubsub.redis for local development
  version: v1
  metadata:
  - name: brokers
    value: "kafka-broker:9092"
  - name: consumerGroup
    value: "orders-consumer-group"
  - name: authType
    value: "none"       # Use certificate for production
```

No Go code changes: only the YAML changes between environments. Your service always calls `"pubsub"` by component name.

### Event Naming Conventions

Event-driven systems become hard to trace quickly without strict naming. A practical 3-segment convention is:

`{service}.{entity}.{action}`

For example:
* `orders.order.status_changed`
* `pricing.price.updated`
* `warehouse.inventory.stock_changed`

The prefix identifies the owning service, the middle segment names the entity, and the past-participle action describes the lifecycle transition. It also keeps DLQ routing predictable.

### Step 2: Publishing Events from Go

Install the Dapr Go SDK:

```bash
go get github.com/dapr/go-sdk
```

Publishing events through Dapr requires only the lightweight Go SDK client:

```go
package checkout

import (
    "context"
    "fmt"

    dapr "github.com/dapr/go-sdk/client"
)

type OrderCreatedEvent struct {
    EventID   string  `json:"event_id"`    // Idempotency key
    OrderID   string  `json:"order_id"`
    UserID    string  `json:"user_id"`
    TotalAmt  float64 `json:"total_amount"`
}

func PublishOrderCreated(ctx context.Context, order *Order) error {
    client, err := dapr.NewClient()
    if err != nil {
        return fmt.Errorf("dapr client init: %w", err)
    }
    defer client.Close()

    event := OrderCreatedEvent{
        EventID:  generateUUID(), // Critical: unique idempotency key per event
        OrderID:  order.ID,
        UserID:   order.UserID,
        TotalAmt: order.Total,
    }

    if err := client.PublishEvent(
        ctx,
        "pubsub",           // Component name from YAML
        "checkout.order.created",  // Topic — follows our naming convention
        event,
    ); err != nil {
        return fmt.Errorf("publish order.created: %w", err)
    }
    return nil
}
```

### Step 3: Subscribing in Go (Push Model)

In the push model, Dapr invokes HTTP or gRPC routes on your service upon message delivery:

```go
package warehouse

import (
    "context"
    "log"

    "github.com/dapr/go-sdk/service/common"
    daprd "github.com/dapr/go-sdk/service/grpc"
)

func main() {
    s, err := daprd.NewService(":50051")
    if err != nil {
        log.Fatal(err)
    }

    // Register subscription handler
    if err := s.AddTopicEventHandler(&common.Subscription{
        PubsubName: "pubsub",
        Topic:      "checkout.order.created",
        Route:      "/reserve-stock",  // HTTP path for push-based delivery
    }, handleOrderCreated); err != nil {
        log.Fatal(err)
    }

    log.Println("Warehouse service listening on :50051")
    if err := s.Start(); err != nil {
        log.Fatal(err)
    }
}

func handleOrderCreated(ctx context.Context, e *common.TopicEvent) (bool, error) {
    var event OrderCreatedEvent
    if err := e.DataAs(&event); err != nil {
        return false, err // Return error → Dapr retries
    }

    // Idempotency check before processing
    if alreadyProcessed(ctx, event.EventID) {
        log.Printf("Duplicate event %s — skipping", event.EventID)
        return false, nil // Acknowledge without processing
    }

    if err := reserveStock(ctx, event.OrderID); err != nil {
        return true, err // true = retry; false = send to DLQ
    }

    markProcessed(ctx, event.EventID) // Record for idempotency
    return false, nil
}
```

### Step 4: Streaming Subscriptions (Dapr v1.14 Preview)

For background workers where opening inbound HTTP/gRPC ports is undesirable, Dapr v1.14 introduced streaming subscriptions:

```go
package warehouse

import (
    "context"
    "fmt"
    "log"

    dapr "github.com/dapr/go-sdk/client"
)

func RunStreamingConsumer(ctx context.Context) error {
    client, err := dapr.NewClient()
    if err != nil {
        return fmt.Errorf("dapr client: %w", err)
    }
    defer client.Close()

    // Open persistent stream — no inbound ports needed
    sub, err := client.Subscribe(ctx, dapr.SubscriptionOptions{
        PubsubName: "pubsub",
        Topic:      "checkout.order.created",
    })
    if err != nil {
        return fmt.Errorf("subscribe: %w", err)
    }
    defer sub.Close()

    log.Println("Streaming subscription open — waiting for events")

    for {
        msg, err := sub.Receive()
        if err != nil {
            return fmt.Errorf("receive: %w", err)
        }

        if err := processEvent(ctx, msg.RawData); err != nil {
            // Negative acknowledgment → triggers retry + eventual DLQ routing
            msg.Fail()
            continue
        }

        msg.Success() // Positive ack — advances the offset
    }
}
```

**When to prefer streaming:** Background workers, batch processors, or Kubernetes jobs where you do not want to open an HTTP server or expose inbound ports. The persistent gRPC connection also provides better flow control and backpressure than push-based delivery.

> **⚠️ Preview API Notice:** The streaming subscription API (`client.Subscribe`) was introduced as a **preview feature in Dapr v1.14**. The struct name `dapr.SubscriptionOptions` and the exact method signatures may have evolved in subsequent releases. Always verify the exact API against the official [Dapr Go SDK releases page](https://github.com/dapr/go-sdk/releases) before using this pattern in production. Do not use preview APIs without pinning to a specific SDK version in your `go.mod`.

---

## Surviving Failure: The Saga Pattern

**Dapr choreography Saga: Checkout publishes `checkout.order.created` → Warehouse reserves stock and publishes `warehouse.inventory.reserved` → Payment charges and publishes result. On payment failure, a `payments.payment.failed` event triggers Warehouse to compensate (rollback stock). There is no central coordinator; each service knows its role. Use this pattern for 2–4 step Sagas; switch to Dapr Workflow Orchestration for 4+ steps with complex branching.**

You can no longer execute a simple `BEGIN ... COMMIT` SQL block to save an order, reserve inventory, and capture a payment. Maintaining data consistency across autonomous microservice databases requires saga workflows:

```mermaid
sequenceDiagram
    participant C as Checkout Service
    participant D as Dapr Pub/Sub
    participant W as Warehouse Service
    participant P as Payment Service
    
    C->>D: Publish checkout.order.created
    D-->>W: Receive event
    W->>W: Reserve Stock
    W->>D: Publish warehouse.inventory.reserved
    
    D-->>P: Receive event
    P->>P: Charge Credit Card
    
    alt Card Declined
        P->>D: Publish payments.payment.failed
        D-->>W: Receive event
        W->>W: Compensation (Rollback Stock)
    end
```

A Saga is an orchestrated sequence of local transactions. The Checkout service publishes `checkout.order.created`. The Warehouse service catches this event, reserves stock, and reacts based on success. If a subsequent step fails (e.g., the Payment service declines the card via a `payments.payment.failed` event), the Saga triggers **Compensating Transactions**, broadcasting reverse events to un-reserve the stock and fail the order.

### Choreography vs. Orchestration

The diagram above shows **Choreography**: each service knows its role and reacts to events independently. No central coordinator exists.

For complex sagas with many conditional branches, consider **Dapr Workflow** (orchestration): a durable workflow engine where a single orchestrator function defines the entire saga steps, handles state persistence (for state storage nuances, see [Dapr State Store Consistency Trade-offs](/posts/dapr-state-store-consistency-tradeoffs/)), and manages retries and compensation automatically. The tradeoff is coupling - the orchestrator knows about every participant.

**Rule of thumb:** Use choreography for 2–4 step sagas. Switch to Dapr Workflow when compensating transaction logic becomes complex enough that a single developer cannot reason about the entire flow at a glance.

---

## Designing Idempotent Consumers & DLQs

**Every event payload must include a unique `EventID`. Before processing, check `alreadyProcessed(ctx, event.EventID)`; if true, acknowledge and skip instead of re-processing. For poison messages, configure `deadLetterTopic: "dlq.checkout.order.created"` in `resiliency.yaml` with `maxRetries: 5` and exponential backoff. After 5 failures, the event routes to the DLQ instead of looping forever and blocking the partition.**

The network is notoriously unreliable. Dapr guarantees *At-Least-Once* delivery, meaning your service **will** receive duplicate events occasionally during retry storms.

Every event payload should include a unique `EventID`. Consumer handlers check whether that ID was already processed before mutating state, skipping duplicates cleanly without returning an error.

### Configuring Retries and DLQ in `resiliency.yaml`

What if a message consistently crashes the processor because of a logical defect? Without explicit DLQ configuration, the message loops in the retry queue forever, blocking processing of subsequent events in the same partition.

To handle poison messages gracefully, Dapr manages retries and dead-letter routing declaratively:

```yaml
# components/resiliency.yaml
apiVersion: dapr.io/v1alpha1
kind: Resiliency
metadata:
  name: order-resiliency
  namespace: default
spec:
  policies:
    retries:
      pubsubRetry:
        policy: exponential   # exponential backoff
        maxInterval: 60s
        maxRetries: 5         # After 5 failures → route to DLQ
  targets:
    components:
      pubsub:                 # Matches the component name in pubsub.yaml
        inbound:
          retry: pubsubRetry
          deadLetterTopic: "dlq.checkout.order.created"  # Naming convention
```

Following our naming convention, a failing `checkout.order.created` event routes to `dlq.checkout.order.created`, allowing teams to replay messages after deploying a fix instead of dropping them silently.

### DLQ Subscriber: Inspecting and Replaying Poison Messages

When retries are exhausted, Dapr routes poison events to the dead-letter topic. A DLQ handler logs them for inspection:

```go
package dlq

import (
    "context"
    "encoding/json"
    "log"

    "github.com/dapr/go-sdk/service/common"
)

// DLQ handler — wired to "dlq.checkout.order.created" topic
func HandlePoisonMessage(ctx context.Context, e *common.TopicEvent) (bool, error) {
    log.Printf("[DLQ] Received poison message: topic=%s, data=%s",
        e.Topic, string(e.RawData))

    var event map[string]interface{}
    if err := json.Unmarshal(e.RawData, &event); err != nil {
        log.Printf("[DLQ] Cannot parse message — archiving for manual review")
        archiveForManualReview(ctx, e.RawData)
        return false, nil // Acknowledge — don't re-loop
    }

    // After deploying a hotfix, replay by re-publishing to original topic
    if shouldReplay(ctx, event) {
        replayToOriginalTopic(ctx, "checkout.order.created", event)
    }

    return false, nil
}
```

The DLQ pattern converts permanent failures from silent data loss into **observable, recoverable engineering events**.

---

## Production Pitfalls to Avoid

**Five pitfalls that only production reveals: (1) Double-write: a crash between `db.Update` and `PublishEvent` creates a permanently stuck Saga; fix with the Transactional Outbox Pattern (write event to `outbox` table in the same DB transaction, CDC publishes it). (2) Schema evolution: renaming an event field silently breaks all consumers; use Protobuf or a Schema Registry. (3) Ordering: use `partitionKey: order.ID` so all events for the same order route to the same Kafka partition. (4) SIGTERM mid-message: finish the current message before stopping. (5) Dapr + Istio double mTLS: disable one.**

These are the failure modes that production experience reveals, and that tutorials skip.

### 1. The Double-Write Problem

**The bug:** Your Go handler writes payment state to PostgreSQL and then calls `dapr.PublishEvent`. If the pod stops between those two lines, the payment row exists locally while Warehouse never receives `payments.payment.completed`. Stock is never released and the Saga stalls silently.

**The fix:** **Transactional Outbox Pattern**. Write the event record into an `outbox` table in the *same database transaction* as the state change. A separate CDC process (Debezium or TiCDC) reads the outbox table and publishes to Dapr/Kafka. Either both the state change and the event emission happen, or neither does.

Write events to an `outbox` table in the same transaction as the state change:

```sql
BEGIN;
-- 1. Business state change
UPDATE orders SET status = 'confirmed' WHERE id = $1;

-- 2. Outbox record — same transaction
INSERT INTO event_outbox (topic, payload, created_at)
VALUES ('checkout.order.created', $2, NOW());

COMMIT;
-- CDC process handles publishing — no dual-write risk
```

For a deep-dive on how PayPay implements this at 7.8 billion transactions/year, see the [Kafka idempotency and Outbox Pattern in production](/series/paypay-architecture/part-2-event-driven-kafka/) post.

### 2. Schema Evolution: Events Are Public APIs

When you change an event's field names, add required fields, or remove fields, you are changing a public API that every subscriber depends on. Unlike HTTP APIs where you can version a single endpoint, changing an event schema silently breaks all existing consumers on the next deploy.

**The fix:** Treat event schemas like public API contracts.
- Use **Protocol Buffers (Protobuf)** for event serialization, where the compiler enforces backward compatibility.
- If using JSON, maintain a **Schema Registry** and version your events explicitly (`"schema_version": "v2"`).
- Never remove or rename a field in a breaking release; add new fields alongside existing ones.

### 3. Message Ordering Guarantees

Dapr (and Kafka) do not guarantee global ordering across all partitions. If `orders.order.status_changed` for the same order ID arrives on two different partitions, the consumer might process the `cancelled` event before the `confirmed` event.

**The fix:** Use a consistent partition key (e.g., `order_id`) so all events for a single order are routed to the same Kafka partition. Within a single partition, ordering is guaranteed.

Kafka maintains strict message ordering exclusively within a single partition, requiring explicit routing keys for stateful operations. The code snippet below attaches an explicit `partitionKey` metadata attribute to guarantee all events for a given order land on the same broker partition:

```go
// Publish with explicit partition key
if err := client.PublishEvent(ctx, "pubsub", "orders.order.status_changed", event,
    dapr.PublishEventWithMetadata(map[string]string{
        "partitionKey": order.ID, // All events for same order → same partition
    }),
); err != nil {
    return fmt.Errorf("publish order status changed: %w", err)
}
```

### 4. Graceful Shutdown: Do Not Kill Mid-Message

If your Go service receives SIGTERM (Kubernetes pod termination) while processing a message, the default behavior kills the process immediately, leaving the message partially processed. Dapr will redeliver it, but your handler may have already committed a side effect (e.g., partially updated the database).

**The fix:** Listen for shutdown signals and finish the current message before stopping:

Abrupt process termination during active message processing risks leaving downstream services in partially executed states. The snippet below intercepts OS termination signals in Go, allowing current event handlers to complete execution before releasing Dapr resources:

```go
func main() {
    ctx, cancel := context.WithCancel(context.Background())

    // Intercept SIGTERM / SIGINT
    sigCh := make(chan os.Signal, 1)
    signal.Notify(sigCh, syscall.SIGTERM, syscall.SIGINT)

    go func() {
        <-sigCh
        log.Println("Shutdown signal received — finishing current message...")
        cancel() // Signal consumers to stop after current message
    }()

    runConsumer(ctx) // Consumer checks ctx.Done() between messages
    log.Println("Clean shutdown complete")
}
```

### 5. Avoid Dapr + Istio mTLS Double Overhead

If you run both Dapr and Istio (or Linkerd) in the same cluster, you may end up with mTLS enforced at both the Dapr sidecar layer and the service mesh layer, encrypting the same traffic twice and adding double overhead with zero security benefit.

**The fix:** Choose one for mTLS. Use the service mesh for cluster-wide network security, and disable Dapr's mTLS (`daprsystem` config: `mtls.enabled: false`). Or use Dapr mTLS only and disable the service mesh's traffic interception for Dapr-annotated pods.

---

## Architectural Summary & Production Checklist

Event-driven architecture depends on defensive design habits: consistent topic naming, Saga compensation for cross-boundary flows, idempotent handlers, transactional outbox publishing, DLQ replay workflows, and graceful SIGTERM handling. Together they separate prototypes from systems that recover cleanly during peak traffic or broker blips.

**Where to go next:**

- For the full DDD architecture that this EDA layer builds on, see [Architecting a 21-Service E-commerce Ecosystem with Golang & DDD](/posts/architecting-21-service-ecommerce-golang-ddd/).
- For how PayPay implements Kafka-native idempotency at 7.8 billion transactions/year (without Dapr's abstraction layer), see [Part 2 — Handling the Surge: Event-Driven & Kafka](/series/paypay-architecture/part-2-event-driven-kafka/).
- For high concurrency event-driven scaling patterns using these concepts, see the [High Concurrency Systems](/series/high-concurrency-systems/) series.
- For deploying these Go microservices on Kubernetes with GitOps, see [GitOps at Scale with Argo CD](/posts/gitops-at-scale-kubernetes-argocd-microservices/).
- For W3C trace context propagation and tail-based sampling across Dapr sidecars, see [Go Microservices Distributed Tracing Architecture](/posts/go-microservices-distributed-tracing-architecture/).

## Frequently Asked Questions

{{< faq q="What is the Transactional Outbox pattern and why is it essential with Dapr Pub/Sub?" >}}
The Transactional Outbox pattern prevents partial failures between database updates and event publishing. Instead of calling Dapr `PublishEvent` after committing a transaction, save event payloads to an `outbox` table inside the same SQL transaction. A separate relay or CDC process then dispatches those rows to Dapr, closing the dual-write crash window.
{{< /faq >}}

{{< faq q="When should you use Saga Choreography versus Dapr Workflow Orchestration?" >}}
Saga Choreography works well for 2-to-4 step workflows where services react independently to domain events. Once compensation logic spans 4+ steps with conditional branches, switch to Dapr Workflow Orchestration so a single durable function owns state history, retries, and rollback order.
{{< /faq >}}

{{< faq q="What are the main tradeoffs between using Dapr Pub/Sub and direct Kafka SDKs?" >}}
Dapr Pub/Sub simplifies polyglot fleets with uniform APIs, YAML-configurable brokers, and declarative retry/DLQ policies. Direct Kafka SDKs fit teams that need Kafka Streams, ksqlDB, granular partition assignment, or minimal latency without sidecar loopback hops.
{{< /faq >}}

{{< faq q="Why should you disable duplicate mTLS when running Dapr alongside Istio or Linkerd?" >}}
Enabling mTLS in both the service mesh and Dapr sidecars encrypts the same intra-cluster payload twice, adding CPU overhead and complicating certificate rotation with no extra security benefit. Enforce mTLS at one layer only.
{{< /faq >}}

{{< faq q="How does Dapr handle poison messages that crash consumers repeatedly?" >}}
Configure `deadLetterTopic` and a bounded `maxRetries` exponential backoff policy in `resiliency.yaml`. After exhausting retries, Dapr moves the failing message off the main topic into the DLQ so subsequent events continue processing while engineers inspect and replay the message post-fix.
{{< /faq >}}

{{< author-cta >}}

## Explore by Category

- [Architecture](/categories/architecture/): every in-depth article I have published on this topic.
- [Engineering](/categories/engineering/): every in-depth article I have published on this topic.
