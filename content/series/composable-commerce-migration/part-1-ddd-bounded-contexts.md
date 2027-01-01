---
title: "Part 1: DDD Bounded Contexts — Decomposing Magento Modules"
date: 2026-04-05T10:00:00+07:00
lastmod: "2027-01-01T17:00:00+07:00"
author: "Lê Tuấn Anh"
description: "How to map 240 Magento 2 modules into 21 Go microservices with DDD: splitting Checkout from Order, Pricing from Promotion, and enforcing aggregate invariants."
categories: ["Series", "Software Engineering", "Backend Architecture"]
tags: ["DDD", "Bounded Context", "Microservices", "Golang", "Magento Migration", "Kratos"]
series: ["composable-commerce-migration"]
weight: 2
slug: "part-1-ddd-bounded-contexts"
canonicalURL: "https://tanhdev.com/series/composable-commerce-migration/part-1-ddd-bounded-contexts/"
ShowToc: true
TocOpen: true
draft: false
cover:
  image: "/images/posts/default-post.png"
  alt: "Part 1: DDD Bounded Contexts — Decomposing Magento Modules"
  relative: false
keywords: ["domain driven design ecommerce", "bounded contexts microservices", "magento decomposition golang", "kratos microservices"]
mermaid: true
---

[← Previous Chapter: Part 0: Avoiding the $200K/Year Magento Trap](/series/composable-commerce-migration/part-0-executive-summary/) | [Series Hub](/series/composable-commerce-migration/) | [Next Chapter: Part 2: Rush Monorepo for 21 Go & Next.js Apps →](/series/composable-commerce-migration/part-2-rush-monorepo/)

---

> **Answer-first:** Decomposing more than 240 Magento 2 modules into 21 Go microservices requires Domain-Driven Design boundaries anchored in business invariants, independent scaling profiles, and team ownership rather than database tables, explicitly splitting ephemeral Checkout from immutable Order state and cached Pricing from transactional Promotion rules while enforcing database-per-service isolation through asynchronous Dapr CloudEvents and anti-corruption layers.

> **Prerequisite:** Completion of [Part 0: Executive Summary](/series/composable-commerce-migration/part-0-executive-summary/) plus foundational understanding of Domain-Driven Design (aggregates, bounded contexts, ubiquitous language), relational database isolation, and event-driven messaging.

---

Every Magento engineering team planning a move to microservices asks the same opening question: **how many services should we build?** Generic blog posts answer "four to six." That number looks tidy on a whiteboard, but for a multi-warehouse retailer running dynamic promotions, local payment wallets, RMA workflows, and 10,000+ daily orders, cramming everything into five coarse services simply creates a **distributed monolith** with network latency bolted on top.

The Composable Commerce platform documented in this series splits roughly 240 Magento 2 modules into **21 independent Go services** organized across six domain groups. That exact count is not magic—it emerges from team boundaries, read/write scaling asymmetry, and transactional invariants. For the broader architectural context, compare our blueprint in [architecting a 21-service e-commerce platform with Go and DDD](/posts/architecting-21-service-ecommerce-golang-ddd/) and the [Go microservices guide](/posts/go-microservices/).

<!--more-->

## 1. Why Split by Business Invariants, Never Database Tables

The most expensive decomposition mistake is opening `SHOW TABLES;` on Magento's MySQL 8.4 database and drawing microservice boxes around table prefixes:

- `catalog_product_*` becomes "Product Service."
- `sales_order_*` becomes "Order Service."
- `quote_*` becomes "Quote Service."

That produces **anemic CRUD wrappers**. Because Magento's schema leaks foreign-key semantics across business capabilities, every checkout action forces synchronous calls across six wrappers just to compute a tax line, validate a coupon, reserve stock, and persist an invoice. You inherit distributed failure modes without gaining independent deployability.

Domain-Driven Design (DDD) flips the lens. A **bounded context** groups code and private storage around three criteria:

1. **Invariant Cohesion:** Rules that must succeed or fail atomically inside one transaction live in the same aggregate root. Example: preventing double-refunds against an order's captured payment total.
2. **Scaling Asymmetry:** Workloads with radically different read-to-write ratios, memory profiles, or burst patterns get separate deployment units. Example: product base price reads (99.8% read, Redis-cached) versus flash-sale coupon redemptions (write-heavy transactional limits).
3. **Rate of Change and Ownership:** Subdomains owned by different squads or changing on weekly marketing cycles must not block quarterly financial ledger audits.

## 2. Mapping 240 Magento Modules into 6 Groups (21 Services)

In our platform architecture (ADR-002), the 21 services sit in six clear domain groups. Note how each service maps away from tightly coupled `Magento_*` PHP modules into crisp ownership boundaries with zero shared tables:

| Domain Group | Service Count | Microservices | Replaces Magento Module Clusters | Primary Workload Profile |
| :--- | :--- | :--- | :--- | :--- |
| **1. Commerce Flow** | 3 | `checkout`, `order`, `payment` | `Magento_Quote`, `Magento_Checkout`, `Magento_Sales`, `Magento_Payment`, `Magento_Vault` | High-consistency writes, Sagas, idempotent retries |
| **2. Product & Content** | 4 | `catalog`, `pricing`, `promotion`, `search` | `Magento_Catalog`, `Magento_CatalogRule`, `Magento_SalesRule`, `Magento_Elasticsearch` | Extreme read ratio (98%+), Redis/OpenSearch heavy |
| **3. Identity & Access** | 3 | `auth`, `user`, `customer` | `Magento_Customer`, `Magento_Authorization`, `Magento_JwtUserToken` | Token issuance, RBAC, PII isolation |
| **4. Logistics & Supply** | 3 | `warehouse`, `fulfillment`, `shipping` | `Magento_Inventory*` (MSI), `Magento_Shipping`, `Magento_Ups`/`Fedex` | Atomic Redis Lua holds, carrier integrations, WMS manifests |
| **5. Post-Purchase** | 2 | `return`, `loyalty` | `Magento_Rma`, `Magento_Reward`, `Magento_GiftCardAccount` | Eventual consistency, immutable point ledgers |
| **6. Platform & Operations** | 6 | `gateway`, `analytics`, `review`, `notification`, `location`, `common-ops` | `Magento_Webapi`, `Magento_Reports`, `Magento_Review`, `Magento_Email`, `Magento_Directory` | Edge rate limiting, async fan-out, feature flags |

> **Architectural Invariant:** Cross-service SQL joins are banned outright. Even inside the same Kubernetes cluster, `order-service` never queries `catalog_db` or `customer_db`. Any reference data it needs at order creation time (SKU title, unit price snapshot, tax rate, shipping address) is fetched via gRPC prior to commit and **snapshotted immutably** inside the order line item—guaranteeing that later catalog price edits never rewrite historical financial invoices.

*(Note: Depending on your organizational chart, reference templates sometimes roll Platform & Operations into Core Commerce and Data & Platform groups—for instance grouping Cart, Checkout Orchestrator, and API Gateway together. Both taxonomies preserve the exact same 21-service invariant isolation; pick the grouping that matches your squad managers.)*

## 3. Context Map: How the 21 Services Communicate

Before writing `.proto` contracts or Kratos handlers, draw the **Context Map** so engineers know exactly which paths are synchronous gRPC (strict latency budget) and which are asynchronous CloudEvents over Dapr PubSub:

```mermaid
flowchart TD
    subgraph Edge["Edge & Identity"]
        GW["Gateway Service (:8000)"]
        AUTH["Auth / User / Customer"]
    end

    subgraph ReadHeavy["Product & Content (Read-Heavy)"]
        CAT["Catalog Service"]
        PRC["Pricing Service"]
        PRM["Promotion Service"]
        SRCH["Search Service"]
    end

    subgraph CoreTx["Commerce Flow (ACID Core)"]
        CHK["Checkout Service"]
        ORD["Order Service"]
        PAY["Payment Service"]
    end

    subgraph Supply["Logistics & Supply"]
        WH["Warehouse (Inventory Lua)"]
        FUL["Fulfillment (WMS)"]
        SHP["Shipping (3PL)"]
    end

    subgraph Async["Post-Purchase & Ops"]
        RET["Return (RMA)"]
        LOY["Loyalty Ledger"]
        NOTI["Notification Hub"]
        ACL["Magento ACL Sync Worker"]
    end

    GW -->|"HTTP/REST -> gRPC"| CHK
    GW -->|"gRPC Read"| CAT
    GW -->|"gRPC Read"| PRC
    GW -->|"JWT Validate"| AUTH
    CHK -->|"gRPC Price Check"| PRC
    CHK -->|"gRPC Eval Coupon"| PRM
    CHK -->|"gRPC Reserve Stock"| WH
    CHK -->|"gRPC Place Order"| ORD
    ORD -->|"Dapr: order.created"| PAY
    PAY -->|"Dapr: payment.captured"| ORD
    ORD -->|"Dapr: order.paid"| FUL
    FUL -->|"Dapr: shipment.dispatched"| SHP
    ORD -->|"Dapr: order.completed"| LOY
    ORD -->|"Dapr: order.events"| NOTI
    ORD -->|"Dapr: order.return_req"| RET
    CAT -->|"Dapr: catalog.updated"| SRCH
    ACL -->|"CDC Translate UUID"| CAT
```

Notice the strict asymmetry:

- **Synchronous gRPC** is reserved for queries and preconditions where the user is actively waiting on screen (`ReserveStock`, `ValidateCoupon`, `GetPriceSnapshot`) with hard timeouts (50–300 ms).
- **Asynchronous Dapr PubSub** drives every cross-domain side effect (`payment.captured`, `order.paid`, `shipment.dispatched`, `loyalty.awarded`). If `notification-service` or `loyalty-service` restarts during a flash sale, events buffer durably inside the message broker and drain automatically once the pod recovers.

## 4. Two Counterintuitive Splits That Save Production

Two boundaries routinely spark debate in architecture review meetings because Magento puts them next to each other inside the same modules.

### Split 1: Checkout ≠ Order

In Magento 2, a `quote` quietly mutates into a `sales_order` via a giant service class carrying dozens of observers. In Composable Commerce, they are strictly separate services:

- **`checkout-service` (ephemeral, high-churn state):** Holds temporary shopping carts, guest sessions, live carrier shipping quotes, and optimistic price previews. Over 70% of carts are abandoned—they never become revenue. Optimizing `checkout` for TTL-backed Redis 7.4 storage keeps write amplification off the relational database.
- **`order-service` (immutable, ACID financial state machine):** Only exists once a customer commits to buying. It owns historical order records, legal line-item price snapshots, tax calculations, and strict status transitions enforced inside a single aggregate root transaction.

```mermaid
stateDiagram-v2
    [*] --> CartActive: "Add item (Checkout Redis)"
    CartActive --> Abandoned: "TTL expired (70%+ carts)"
    CartActive --> CheckoutLocked: "Submit order intent"
    CheckoutLocked --> PendingPayment: "OrderAggregate created"
    PendingPayment --> Paid: "payment.captured"
    PendingPayment --> Cancelled: "Hold TTL expired / failed"
    Paid --> FulfillmentStarted: "Warehouse slip allocated"
    FulfillmentStarted --> Shipped: "3PL pickup scan"
    Shipped --> Delivered: "Carrier proof of delivery"
    Delivered --> Completed: "Return window closed"
    Delivered --> RefundRequested: "RMA opened"
    RefundRequested --> Refunded: "payment.refunded"
    Cancelled --> [*]
    Completed --> [*]
    Refunded --> [*]
```

### Split 2: Pricing ≠ Promotion

Combining base catalog prices and coupon/campaign engines creates a worst-of-both-worlds bottleneck:

- **`pricing-service`:** Stores deterministic base prices, currency matrices, and B2B tier price lists. Updates happen a few times per day, while reads hit tens of thousands of QPS on every product listing page (PLP). Caching inside Redis 7.4 achieves >99% cache hit rates and sub-millisecond P99 latency.
- **`promotion-service`:** Evaluates volatile marketing rules—BOGO bundles, cart-wide percentage caps, flash-sale redemption quotas (`max_redemptions = 500`), and per-customer usage limits. Every coupon redemption is a contended write requiring atomic quota deduction and audit logging.

Merging them forces SRE teams to scale write-locked transactional replicas simply to serve cached category pages, and lets a runaway marketing coupon script crash product-page price rendering across the entire storefront.

## 5. Four DDD Rules From ADR-002

Every Go service in our monorepo passes an architecture review against four non-negotiable invariants:

1. **Single Aggregate Transaction Boundary:** A database transaction modifies exactly one aggregate root (plus its local `outbox_events` row). Never wrap cross-service updates in two-phase commits (2PC).
2. **Database-per-Service Isolation:** Separate PostgreSQL databases and credentials per service (`order_db`, `pricing_db`, `warehouse_db`). No shared schema migrations, no cross-DB read replicas used as covert APIs.
3. **Ubiquitous Language in Code:** Struct names, proto messages, and error reasons reflect real business terminology (`ReserveStock`, `OrderCancelled`, `INSUFFICIENT_STOCK`), never Magento internals (`quote_id`, `eav_entity_int`).
4. **Anti-Corruption Layer (ACL) at the Legacy Boundary:** Magento integer IDs, EAV payloads, and legacy status strings (`"processing"`, `"complete"`) never enter Go `internal/biz/`. A dedicated ACL adapter translates them cleanly via `magento_id_map` before any domain aggregate sees them.

### Production Implementation 1: Order Aggregate Root & State Machine (Go 1.25)

This production aggregate root guarantees balanced invariants, monotonic optimistic concurrency versioning (`Version`), explicit error types (no ignored errors), and buffered domain events ready for the Transactional Outbox:

```go
// internal/biz/order_aggregate.go
package biz

import (
	"errors"
	"fmt"
	"time"
)

// OrderStatus encodes the legal lifecycle states of an immutable order.
type OrderStatus string

const (
	OrderStatusPendingPayment OrderStatus = "PENDING_PAYMENT"
	OrderStatusPaid           OrderStatus = "PAID"
	OrderStatusFulfilling     OrderStatus = "FULFILLMENT_STARTED"
	OrderStatusShipped        OrderStatus = "SHIPPED"
	OrderStatusCancelled      OrderStatus = "CANCELLED"
	OrderStatusRefunded       OrderStatus = "REFUNDED"
)

var (
	ErrInvalidOrderTransition = errors.New("invalid order state transition")
	ErrEmptyOrderItems        = errors.New("order must contain at least one line item")
	ErrInvalidCurrencyCode    = errors.New("line item currency does not match order currency")
	ErrMissingIdempotencyRef  = errors.New("payment reference identifier is required")
)

// Money stores exact integer currency units without binary floating-point drift.
type Money struct {
	CurrencyCode string
	Units        int64
	Nanos        int32
}

// OrderLineItem snapshots catalog price and SKU metadata at order placement time.
type OrderLineItem struct {
	ProductID string
	SKU       string
	Quantity  int32
	UnitPrice Money
}

// DomainEvent is persisted to outbox_events in the same DB transaction as the aggregate.
type DomainEvent struct {
	EventType   string
	AggregateID string
	Version     int64
	OccurredAt  time.Time
	Payload     map[string]string
}

// OrderAggregate enforces single-aggregate invariants across financial state changes.
type OrderAggregate struct {
	ID           string
	CustomerID   string
	CurrencyCode string
	Status       OrderStatus
	Items        []OrderLineItem
	TotalUnits   int64
	Version      int64
	UpdatedAt    time.Time
	events       []DomainEvent
}

// NewOrderAggregate creates a validated Order aggregate in PENDING_PAYMENT state.
func NewOrderAggregate(id, customerID, currency string, items []OrderLineItem, now time.Time) (*OrderAggregate, error) {
	if id == "" || customerID == "" {
		return nil, errors.New("order id and customer id are required")
	}
	if len(items) == 0 {
		return nil, ErrEmptyOrderItems
	}

	var totalUnits int64
	for _, item := range items {
		if item.Quantity <= 0 {
			return nil, fmt.Errorf("sku %s quantity must be positive, got %d", item.SKU, item.Quantity)
		}
		if item.UnitPrice.CurrencyCode != currency {
			return nil, fmt.Errorf("%w: sku %s has %s, expected %s",
				ErrInvalidCurrencyCode, item.SKU, item.UnitPrice.CurrencyCode, currency)
		}
		totalUnits += item.UnitPrice.Units * int64(item.Quantity)
	}

	agg := &OrderAggregate{
		ID:           id,
		CustomerID:   customerID,
		CurrencyCode: currency,
		Status:       OrderStatusPendingPayment,
		Items:        items,
		TotalUnits:   totalUnits,
		Version:      1,
		UpdatedAt:    now.UTC(),
	}
	agg.record("orders.order.created", map[string]string{
		"order_id":    id,
		"customer_id": customerID,
		"currency":    currency,
	}, now)
	return agg, nil
}

// MarkAsPaid transitions PENDING_PAYMENT -> PAID and increments the optimistic lock version.
func (o *OrderAggregate) MarkAsPaid(paymentID string, now time.Time) error {
	if paymentID == "" {
		return ErrMissingIdempotencyRef
	}
	if o.Status != OrderStatusPendingPayment {
		return fmt.Errorf("%w: cannot mark order paid from %s", ErrInvalidOrderTransition, o.Status)
	}
	o.Status = OrderStatusPaid
	o.Version++
	o.UpdatedAt = now.UTC()
	o.record("orders.order.paid", map[string]string{
		"order_id":   o.ID,
		"payment_id": paymentID,
	}, now)
	return nil
}

// Cancel transitions unpaid orders to CANCELLED so inventory Lua holds can be released.
func (o *OrderAggregate) Cancel(reason string, now time.Time) error {
	if o.Status != OrderStatusPendingPayment {
		return fmt.Errorf("%w: only unpaid orders can be cancelled directly, current=%s",
			ErrInvalidOrderTransition, o.Status)
	}
	o.Status = OrderStatusCancelled
	o.Version++
	o.UpdatedAt = now.UTC()
	o.record("orders.order.cancelled", map[string]string{
		"order_id": o.ID,
		"reason":   reason,
	}, now)
	return nil
}

// PullEvents returns and clears uncommitted domain events after transactional persistence.
func (o *OrderAggregate) PullEvents() []DomainEvent {
	out := make([]DomainEvent, len(o.events))
	copy(out, o.events)
	o.events = nil
	return out
}

func (o *OrderAggregate) record(eventType string, payload map[string]string, now time.Time) {
	o.events = append(o.events, DomainEvent{
		EventType:   eventType,
		AggregateID: o.ID,
		Version:     o.Version,
		OccurredAt:  now.UTC(),
		Payload:     payload,
	})
}
```

### Production Implementation 2: Anti-Corruption Layer for Legacy Magento Events (Go 1.25)

Because Phase 1 and Phase 2 ingest Debezium CDC events directly from Magento MySQL 8.4, this ACL translates raw legacy integer IDs and string statuses into clean domain types before anything enters `internal/biz/`:

```go
// internal/acl/magento_order_acl.go
package acl

import (
	"context"
	"errors"
	"fmt"
)

// IDResolver maps legacy Magento AUTO_INCREMENT integers to platform UUIDv7 strings.
type IDResolver interface {
	ResolveUUID(ctx context.Context, entityType string, magentoID int64) (string, error)
}

// RawMagentoOrderEvent models the Debezium CDC payload emitted from sales_order.
type RawMagentoOrderEvent struct {
	EntityID       int64
	CustomerID     int64
	LegacyState    string
	CurrencyCode   string
	GrandTotalUnit int64
}

// TranslatedOrderEvent holds normalized identifiers safe for Go bounded contexts.
type TranslatedOrderEvent struct {
	OrderUUID      string
	CustomerUUID   string
	NormalizedCode string
	CurrencyCode   string
	GrandTotalUnit int64
}

// TranslateOrder converts a raw Magento order payload through the ACL boundary.
func TranslateOrder(ctx context.Context, resolver IDResolver, raw RawMagentoOrderEvent) (*TranslatedOrderEvent, error) {
	if resolver == nil {
		return nil, errors.New("id resolver must not be nil")
	}
	if raw.EntityID <= 0 {
		return nil, fmt.Errorf("invalid magento order entity_id: %d", raw.EntityID)
	}

	orderUUID, err := resolver.ResolveUUID(ctx, "order", raw.EntityID)
	if err != nil {
		return nil, fmt.Errorf("resolve order uuid for magento_id=%d: %w", raw.EntityID, err)
	}

	customerUUID := "guest"
	if raw.CustomerID > 0 {
		customerUUID, err = resolver.ResolveUUID(ctx, "customer", raw.CustomerID)
		if err != nil {
			return nil, fmt.Errorf("resolve customer uuid for magento_id=%d: %w", raw.CustomerID, err)
		}
	}

	status, err := mapLegacyState(raw.LegacyState)
	if err != nil {
		return nil, fmt.Errorf("map legacy state for magento_id=%d: %w", raw.EntityID, err)
	}

	return &TranslatedOrderEvent{
		OrderUUID:      orderUUID,
		CustomerUUID:   customerUUID,
		NormalizedCode: status,
		CurrencyCode:   raw.CurrencyCode,
		GrandTotalUnit: raw.GrandTotalUnit,
	}, nil
}

func mapLegacyState(legacy string) (string, error) {
	switch legacy {
	case "new", "pending_payment":
		return "PENDING_PAYMENT", nil
	case "processing":
		return "PAID", nil
	case "complete":
		return "COMPLETED", nil
	case "canceled", "closed":
		return "CANCELLED", nil
	case "holded":
		return "ON_HOLD", nil
	default:
		return "", fmt.Errorf("unrecognized magento sales_order state %q", legacy)
	}
}
```

### Guarding Database Isolation in CI (SQL Check)

To keep database-per-service discipline from eroding over time, run an automated PostgreSQL schema check inside CI verifying that `order_db` never creates foreign keys pointing outside its own bounded context or drops optimistic lock version checks:

```sql
-- Verify every foreign key in order_db stays strictly inside order-service tables.
SELECT
    tc.table_name AS source_table,
    kcu.column_name AS source_column,
    ccu.table_name AS target_table
FROM information_schema.table_constraints tc
JOIN information_schema.key_column_usage kcu
    ON tc.constraint_name = kcu.constraint_name
   AND tc.table_schema = kcu.table_schema
JOIN information_schema.constraint_column_usage ccu
    ON ccu.constraint_name = tc.constraint_name
   AND ccu.table_schema = tc.table_schema
WHERE tc.constraint_type = 'FOREIGN KEY'
  AND tc.table_schema = 'public'
  AND ccu.table_name NOT IN ('orders', 'order_items', 'order_status_history', 'outbox_events');
-- Expected CI result: 0 rows returned.
```

## 6. Selective Extraction Order (Maturity Levels)

Never build or cut over all 21 services simultaneously. Rank bounded contexts by **read/write blast radius** and extract safe, read-heavy domains first:

1. **Wave A — Low Risk / Read-Heavy (Weeks 1–3):** `catalog`, `pricing`, `search`, `location`, `review`. Failures fall back directly to Magento Varnish/MySQL.
2. **Wave B — Async Engagement (Weeks 4–6):** `notification`, `analytics`, `loyalty`. Consumes events without blocking checkout revenue.
3. **Wave C — Core Write Path (Weeks 7–14):** `auth`, `customer`, `promotion`, `checkout`, `warehouse`, `order`, `payment`. Requires full Redis Lua inventory fencing, Transactional Outbox, and Saga compensations.
4. **Wave D — Fulfillment & Post-Purchase (Weeks 15–19):** `fulfillment`, `shipping`, `return`, decommissioning legacy Magento cron jobs last.

## Frequently Asked Questions

{{< faq question="Is splitting into exactly 21 microservices mandatory for every e-commerce platform?" >}}
No. A practical sizing rule is roughly two to three services per autonomous squad, constrained by genuine scaling asymmetry and business invariants. A store processing under 2,000 orders daily with a small team usually operates far more reliably on 5 to 7 bounded services or a single Go modular monolith rather than 21 separate deployments.
{{< /faq >}}

{{< faq question="What breaks if we merge Pricing Service and Promotion Service back together?" >}}
Merging them couples a 99.8% read-heavy catalog lookup path that thrives behind Redis cache-aside with a write-heavy transactional engine enforcing campaign redemption quotas and coupon limits. During flash sales, promo redemption lock contention degrades product-page latency across the entire storefront and forces excessive database replica scaling just to serve cached base prices.
{{< /faq >}}

{{< faq question="Why should Checkout Service and Order Service own separate databases?" >}}
Checkout manages volatile, discardable session state where more than 70% of carts are abandoned before payment, making TTL-backed Redis storage ideal. Order manages immutable legal and financial records requiring strict ACID guarantees, optimistic version locking, and exact price snapshots. Separating them isolates high-volume cart churn from financial ledger durability.
{{< /faq >}}

{{< faq question="How do services read product names or customer details without cross-database SQL joins?" >}}
Services fetch reference attributes through internal gRPC calls before executing a write command and snapshot required fields directly into their own aggregate records—for example, saving unit price, currency, and SKU title inside order line items at purchase time. This keeps read paths fast and ensures later catalog updates never rewrite historical invoices.
{{< /faq >}}

---

*Continue to **[Part 2: Rush Monorepo — Managing 21 Go & 2 Next.js Apps](/series/composable-commerce-migration/part-2-rush-monorepo/)** to see how the source code, Go modules, and generated TypeScript SDKs stay synchronized.*

[← Previous Chapter: Part 0: Avoiding the $200K/Year Magento Trap](/series/composable-commerce-migration/part-0-executive-summary/) | [Series Hub](/series/composable-commerce-migration/) | [Next Chapter: Part 2: Rush Monorepo for 21 Go & Next.js Apps →](/series/composable-commerce-migration/part-2-rush-monorepo/)
