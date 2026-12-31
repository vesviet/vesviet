---
title: "B2B E-Commerce Operating Models: Vietnam vs. Global"
slug: "b2b-ecommerce-operating-models-vietnam-vs-global"
author: "Lê Tuấn Anh"
date: "2026-12-30T21:35:00+07:00"
lastmod: "2026-12-31T08:15:00+07:00"
draft: false
mermaid: true
tags: ["B2B Commerce", "Operating Models", "Microservices", "Vietnam", "Golang", "DDD", "System Design"]
description: "Compare Hybrid B2C+B2B (1P), B2B Direct (1P), and 3P Marketplace models across Vietnam (Decree 70/2025, Circular 32/2025, Decree 117/2025) and global standards."
categories: ["E-Commerce", "Architecture"]
ShowToc: true
TocOpen: true
cover:
  image: "/images/posts/b2b-ecommerce-operating-models-vietnam-vs-global-cover.jpg"
  alt: "B2B E-Commerce Operating Models comparison between Vietnam and global platforms"
  relative: false
canonicalURL: "https://tanhdev.com/posts/b2b-ecommerce-operating-models-vietnam-vs-global/"
---

> **Answer-first:** Selecting Hybrid B2C+B2B (1P), B2B Direct (1P), or Multi-Seller Marketplace (3P) dictates your microservices boundaries, credit ledger topology, and tax compliance cost. Global platforms rely on Peppol, ACH, and PunchOut. In Vietnam, Decree 70/2025, Circular 32/2025, Decree 117/2025, and VietQR rails strongly favor 1P-first execution (4.40/5.00) over premature 3P marketplace builds.

> **Prerequisite:** Familiarity with Domain-Driven Design (DDD) bounded contexts, Go 1.25 SQL transactions with PostgreSQL row locks (`SELECT ... FOR UPDATE`), B2B pricing pipelines, and basic VAT e-invoicing and accounts receivable (AR) workflows.

---

In late November 2024, Vietnam eB2B pioneer Telio ceased operations and completed legal dissolution in December 2024 after raising roughly $52.5M to $65M. Thin FMCG margins, heavy warehousing costs, and capital-intensive logistics eroded its runway before reaching profitability. That shakeout highlights a hard architectural truth: copying a global B2B marketplace blueprint straight onto local trade economics breaks both unit economics and software systems.

In retail (B2C), one checkout creates one order, reserves base units, and issues one receipt. In B2B commerce, choosing between **1P Hybrid**, **1P Direct**, and **3P Multi-Seller Marketplace** rewrites identity modeling, pricing precedence, stock protection, AR ledgers, and statutory tax compliance.

This guide compares those three operating models across **Vietnam** and **global markets (US, EU, and China)**. It maps their blast radius onto a 21-service composable Go baseline (see [Architecting 21-Service E-Commerce with Golang & DDD](/posts/architecting-21-service-ecommerce-golang-ddd/) and the [Go & Microservices Hub](/posts/go-microservices/)), then delivers tested Go 1.25+ invariants and PostgreSQL 16+ schemas.

---

## 1. Three Core B2B Operating Models: Global vs. Vietnam

Two ownership boundaries separate every B2B operating model: who holds title to inventory and who is the merchant of record on the tax invoice. First-party (1P) models keep both inside one legal entity. Third-party (3P) models split them across independent sellers, forcing multi-sided escrow and reconciliation.

| Dimension | Hybrid B2C + B2B (1P) | B2B Direct (1P / Wholesale) | Multi-Seller Marketplace (3P) |
| :--- | :--- | :--- | :--- |
| **Inventory & invoice owner** | Single legal entity | Single legal entity | Independent sellers |
| **Goods flow** | Shared multi-warehouse WMS | Dedicated warehouse / dropship | Seller warehouses / consignment |
| **Credit topology** | 1-to-N AR ledger | 1-to-N AR ledger + contracts | Escrow + M-to-N exposure |
| **Storefront UX** | Dual-mode login-gated UI | Closed B2B portal + Quick Order | Buyer Portal + Seller Centre |
| **Global examples** | Home Depot Pro, Grainger | McMaster-Carr, Würth, Fastenal | Alibaba 1688, Amazon Business 3P |
| **Vietnam examples** | Electronics/retail corporate desks (MWG, Phong Vũ) | Master distributors digitizing Zalo/DMS; Telio (1P/hybrid FMCG lesson, closed Nov 2024); VinShop (ecosystem-backed) | Thuocsi/Buymed (vertical pharma B2B with GPP/GDP moat) |
| **Build risk & cost** | Low–Medium | Low (best margin control) | Very High (2–3× build cost vs. 1P) |

Market maturity changes the cost of running 3P networks:

- **US, EU, and China** offer mature external rails: standardized EDI/cXML catalogs, commercial credit bureaus (Dun & Bradstreet, Experian), embedded BNPL APIs, and automated 3PL freight networks. Onboarding thousands of independent sellers costs less when third parties handle underwriting and billing.
- **Vietnam** still runs much of its general trade (GT) on Zalo quotes, paper delivery notes, and informal dealer credit. Notice the contrast between local survivors and casualties: **Telio** struggled under generalist FMCG 1P/hybrid fulfillment burn and closed in late 2024, **VinShop (One Mount)** leaned on corporate retail-banking synergy, and **Thuocsi/Buymed** built defensibility in higher-margin, license-gated pharma.

```mermaid
flowchart LR
    subgraph M1["1P Models: Hybrid B2C+B2B & B2B Direct"]
        B1["Buyers (B2C / Dealers / Corporate)"] -->|"Order / PO"| P1["Platform (Single Legal Entity)"]
        P1 -->|"Fulfill from Owned WMS"| B1
        P1 -->|"VietQR / 1-to-N Credit"| P1
        P1 -->|"Single VAT e-Invoice (CQT)"| B1
    end

    subgraph M2["3P Model: Multi-Seller B2B Marketplace"]
        B2["Business Buyer"] -->|"1 Cart / Multi-Seller PO"| MP["Marketplace (Orchestrator & Escrow)"]
        MP -->|"Split Sub-Order A"| S1["Seller A"]
        MP -->|"Split Sub-Order B"| S2["Seller B"]
        S1 -->|"Ship + Goods VAT Invoice"| B2
        S2 -->|"Ship + Goods VAT Invoice"| B2
        B2 -->|"Escrow Payment"| MP
        MP -->|"Net Payout + Fee Invoice"| S1
        MP -->|"Withholding (Decree 117/2025)"| TAX["Tax Authority (Household Sellers)"]
    end
```

Adding a second legal seller transforms one order into a parent-child state tree, splits one invoice into separate tax documents across legal pairs, and turns one receivable ledger into a multi-party settlement and withholding engine.

---

## 2. Vietnam vs. Global Across 5 Operating Friction Dimensions

Five regional friction points separate Vietnam B2B execution from US, EU, and Chinese norms. Treating them as late-stage localization plugins forces expensive schema rewrites after launch.

| Dimension | Vietnam Focus | Global Focus (US / EU / China) | Primary System Impact |
| :--- | :--- | :--- | :--- |
| **VAT & e-Invoicing** | Decree 123/2020, 70/2025, Circular 32/2025, Decree 117/2025 | EU ViDA + Peppol BIS 3.0; US Avalara; CN Golden Tax IV | `billing-credit` tax adapter |
| **Payments & Credit** | VietQR, Virtual Accounts, 30/70 deposits, manual Net Terms | ACH, SEPA Direct Debit, L2/L3 cards, embedded BNPL | Append-only AR ledger |
| **Catalog & UOM** | Piece/Case/Pallet, decimal m²/ton, FEFO, GPP/GDP/GSP permits | UNSPSC/eCl@ss, GS1 GTIN-14, DEA/FDA, REACH | Base UOM + search ACLs |
| **Procurement UX** | Mobile Quick Order, CSV, 1-click Reorder, Sales impersonation | cXML/OCI PunchOut (Ariba/Coupa), EDI 850/810/856 | Separate legal entity & actor |
| **Logistics & POD** | Own fleet, regional LTL (*chành xe*), unloading POD | Automated TMS APIs, Incoterms, dock slots, pallet ASN | Split shipments & POD states |

### 2.1 VAT, e-Invoicing & the Decree 117/2025 Marketplace Trap

In **Vietnam**, three regulatory pillars effective in 2025 govern B2B architecture alongside **Decree 123/2020/ND-CP**:

- **Decree 70/2025/ND-CP** (effective June 1, 2025) overhauled error handling by **abolishing invoice cancellation** for erroneous issued invoices. Corrections must use immutable **adjustment** or **replacement** invoices linked to the original record, and single orders often mix **0%, 5%, 8%, 10%, and VAT-exempt (KCT)** rates.
- **Circular 32/2025/TT-BTC** (effective June 1, 2025, replacing the 2021 e-invoice circular) standardized **e-commerce invoices (symbol `"X"`)** and removed the old restriction limiting third-party invoice authorization to affiliated entities.
- **Decree 117/2025/ND-CP** (effective July 1, 2025) added a major hurdle for **3P marketplaces** with payment functions. Platforms must automatically withhold, declare, and remit **VAT + PIT per transaction** for **individual and household business sellers** (goods: `1%` VAT + `0.5%` PIT for residents; services: `5%` + `2%`; filed monthly on Form `01/CNKD-TMĐT`). **Corporate sellers** with enterprise tax IDs remain exempt from platform withholding. A hybrid 3P B2B marketplace hosting both LLC distributors and household wholesalers must build KYB tax-class routing, dual invoicing (goods invoice by seller, commission invoice by platform), and a per-transaction withholding ledger.

In **global markets**, the architecture looks different:

- **EU:** The Council of the EU formally adopted the **VAT in the Digital Age (ViDA)** package on March 11, 2025 (effective April 14, 2025), clearing domestic B2B mandates immediately. Germany required receiving structured e-invoices in January 2025, **Belgium mandated Peppol B2B from January 1, 2026**, and Poland (KSeF) and France roll out across 2026–2027. Full intra-EU cross-border **EN 16931** e-invoicing and digital reporting take effect on **July 1, 2030**.
- **US:** Platforms integrate state-level sales tax engines (Avalara, Vertex) and validate buyer **resale/exemption certificates** per jurisdiction to avoid charging sales tax on wholesale stock.
- **China:** Enterprise systems integrate directly with **Golden Tax Phase IV**, binding 1688 and ERP order pipelines tightly to real-time tax codes.

> **Architectural rule:** Never apply a flat order-level VAT rate. Snapshot buyer tax metadata (`MST`, legal name, registered address, invoice email) onto every order and isolate provider submission (VNPT, Viettel S-Invoice, MISA meInvoice, or Peppol Access Point) inside a dedicated adapter.

### 2.2 Payment Rails & Trade Credit Underwriting

Global platforms automate working capital through **ACH**, **SEPA Direct Debit**, **Level 2/3 commercial credit cards** (which lower interchange when PO and tax metadata are transmitted), and embedded **B2B BNPL/factoring APIs** (Balance, Hokodo, Allianz Trade) backed by instant bureau scoring.

In Vietnam, SMB credit bureau coverage remains uneven, so manual Net 15/30/60 terms tracked in spreadsheets dominate. On the payment side, **VietQR / NAPAS 247** and per-order **Virtual Accounts (VA)** make bank-transfer reconciliation nearly instantaneous. For Phase 1 launches, **VietQR/VA prepaid** (plus **30/70 milestone deposits** for custom orders) eliminates bad-debt risk while automated Net Terms wait for Phase 2.

### 2.3 Catalog Depth, UOM Conversions & Regulated Verticals

Global B2B leaders (McMaster-Carr, Grainger) classify SKUs with **UNSPSC/eCl@ss** taxonomies and **GS1 GTIN-14** case/pallet barcodes. Vietnam verticals mirror that physical complexity with local rules:

- **FMCG & Distribution:** Integer packaging ladders (Piece → Pack → Case → Pallet) and mandatory **FEFO (First Expired, First Out)** lot tracking.
- **Construction & Steel:** Decimal units (m², ton, bag) and heavy RFQ volatility.
- **Pharma & Chemicals:** Mandatory **CO/CQ certificates**, batch recall traceability, and active **GPP/GDP/GSP permits** verified before unlocking pricing or checkout.

All warehouse reservations must convert down to a single **Base UOM** and refuse any conversion-factor change while active orders reference that packaging unit. Search facets (Elasticsearch/OpenSearch) must enforce visibility ACLs so restricted SKUs never leak to unauthorized buyers.

### 2.4 Buyer Procurement & Approval UX

Global mid-market and enterprise buyers often forbid manual portal entry. They integrate **cXML/OCI PunchOut** catalogs inside SAP Ariba, Coupa, or Jaggaer alongside **EDI 850 (PO), 810 (Invoice), and 856 (ASN)** document pipelines.

In Vietnam, tier-2 dealers and SMB buyers order from mobile web or Zalo. Conversion depends on **1-click Reorder**, **Quick Order Grids** (SKU + UOM + Qty), **CSV/Excel batch uploads**, and **audited Sales Rep impersonation** where account managers enter orders on a buyer's behalf without gaining approval rights.

### 2.5 Logistics, Split Shipments & Proof of Delivery

US/EU B2B shippers lean on API-connected TMS platforms, strict **Incoterms**, dock scheduling, and automated pallet ASNs. Vietnam wholesalers blend **own-fleet route delivery**, inter-province regional LTL carriers (*chành xe*), urban light trucks, and warehouse self-pickup. Support split shipments, delivery time slots, and digital Proof of Delivery (POD) early; defer full TMS automation until freight dominates unit economics.

---

## 3. Impact on a 21-Service Composable Microservices Architecture

Evaluate your existing B2C baseline before picking an operating model. On a typical **21-service Go microservices stack** (paired with Next.js 16 storefront and React 19 admin, see the [Composable Commerce Migration series](/series/composable-commerce-migration/part-0-executive-summary/)), reusable seeds often already exist: customer-group columns, product visibility tables, rule-based pricing/tax tables, and multi-warehouse WMS reservations.

Extending that foundation to 1P is straightforward. Turning it into a 3P marketplace triggers multi-tenant redesign across nearly every core service.

### Service Impact Matrix (High-Risk Domains)

| Service / Context | Hybrid B2C + B2B (1P) | B2B Direct (1P) | Multi-Seller Marketplace (3P) |
| :--- | :--- | :--- | :--- |
| **`auth` & `gateway`** | Extend: org context + dual session | Extend: closed-storefront gate | **Redesign:** multi-tenant Buyer/Seller/Ops |
| **`catalog` & `search`** | Extend: UOM, MOQ, ACL filter | Extend: private contract catalogs | **Redesign:** Master Product vs. Seller Offer |
| **`pricing` & `promotion`** | Extend: tier lists, block stacking | Extend: contract books, Ex-VAT | **Redesign:** per-seller matrix + subsidy split |
| **`checkout` & `order`** | Extend: Quick Order, PO, approval | Extend: Requisition Lists | **Redesign:** Parent + per-seller Sub-Orders |
| **`payment`** | Extend: deposits, VietQR/VA match | Extend: AR settlement events | **Redesign:** escrow, payouts, Decree 117 tax |
| **`warehouse` & `fulfillment`** | Extend: Base UOM + B2C floor | Extend: FEFO, LTL delivery slots | **Redesign:** hybrid stock + seller SLA scoring |
| **`return`** | Extend: RMA + Credit Notes | Extend: lot/warranty RMA | **Redesign:** disputes + commission clawbacks |
| **`company` (New)** | Build: Legal entity, KYB, RBAC | Build: same | Build: governs Buyer & Seller orgs |
| **`quote` (New)** | Build: RFQ + price lock (Phase 2) | Build: core negotiation engine | Build: 1-to-many blind vendor bidding |
| **`billing-credit` (New)** | Build: 1-to-N AR, dunning, e-Inv | Build: same | Build: M-to-N credit + withholding ledger |

### Stopping Entity Smuggling with 3 Bounded Contexts

A common shortcut during B2C-to-B2B upgrades is **Entity Smuggling**: overloading `customer_id` to represent both the human clicking "Buy" and the legal company liable for payment. The first time a purchasing employee leaves, deactivating that user locks the entire company out of open invoices.

Store three distinct identities on every order, quote, approval, and invoice: `company_id` (liable legal entity with tax ID), `actor_user_id` (human actor), and optional `impersonated_by_user_id` (Sales Rep acting on behalf, barred from approving customer orders). Isolate new business logic inside three bounded contexts:

1. **`company`**: Legal entity, KYB / tax ID (`MST`) verification, branch/cost-center trees, buyer RBAC (`Company Admin`, `Buyer`, `Approver`, `Finance`), and approval thresholds.
2. **`quote`**: RFQ lifecycle, counter-offers, expiry windows, margin-floor checks, and immutable Quote-to-Order snapshots.
3. **`billing-credit`**: Credit limits, append-only AR ledger, dunning cadence (`T-3`, `T=0`, `T+5`, `T+15 CREDIT_HOLD`, `T+30/45` escalation), Credit Notes, and regional tax/e-invoice adapters.

```mermaid
flowchart TB
    subgraph Edge["Ingress & Identity"]
        UI["Next.js 16 Portal<br/>(Dual-Mode / Closed B2B)"] --> GW["API Gateway + Auth<br/>(company_id, actor_user_id, TOTP 2FA)"]
    end

    subgraph Core["Existing 1P Commerce Core"]
        CAT["catalog + search<br/>(UOM, MOQ, ACL)"]
        PRC["pricing + promotion<br/>(Waterfall, Line VAT)"]
        ORD["checkout + order<br/>(Quick Order, PO, Approval)"]
        WMS["warehouse + fulfillment<br/>(Base UOM, B2C Floor)"]
        PAY["payment<br/>(VietQR / VA / Deposits)"]
    end

    subgraph NewBC["3 New B2B Bounded Contexts"]
        CMP["company<br/>(KYB, MST, RBAC, Policy)"]
        QT["quote<br/>(RFQ, Price Lock, Snapshot)"]
        BC["billing-credit<br/>(AR Ledger, Dunning, Credit Note)"]
    end

    subgraph Adapters["Regional Tax & Procurement Adapters"]
        VN["Vietnam: VNPT / Viettel / MISA<br/>(Decree 70 & Circular 32) + VietQR"]
        GL["Global: Peppol BIS 3.0, Avalara<br/>ACH/SEPA & cXML PunchOut"]
    end

    GW --> Core
    GW --> NewBC
    CMP -->|"Approval & Credit Tier"| ORD
    QT -->|"Locked Quote Token"| PRC
    ORD -->|"Reserve Credit / Invoice"| BC
    PAY -->|"Settlement Events"| BC
    BC --> VN
    BC --> GL
    ORD --> WMS
```

Before opening B2B onboarding, clear three baseline defects that frequently hide in retail codebases:

1. **Tax context propagation:** Verify `order` sends the real `customer_group_id` and populated `product_categories` to `pricing`. Mixing up `customer_id` or passing empty categories silently breaks VAT exemptions and mixed-rate B2B orders.
2. **Real TOTP 2FA enforcement:** Replace any stubbed `Verify2FACode` handler before granting `Company Admin`, `Approver`, or `Finance` access to corporate credit limits.
3. **Marketplace debt (for 3P only):** Replace hardcoded flat commissions (such as 10%), enforce duplicate seller tax-ID guards, and automate seller SLA scoring before launching multi-seller flows.

---

## 4. Production Go 1.25+ Invariants & PostgreSQL 16+ Schema

Encode pricing, credit, and inventory invariants with integer minor units (`int64` VND or USD cents). Never use `float64` for money or unvalidated multiplications for UOM conversions.

### 4.1 Deterministic Pricing Waterfall (Fail-Closed on Expired Quotes)

When a buyer submits a locked quote token that has expired, silently falling back to contract or retail pricing causes billing disputes. This resolver enforces strict precedence (`QUOTE > CONTRACT > VOLUME_TIER > BASE`), fails closed on missing timestamps or expired quotes, blocks coupon stacking on negotiated rates, and enforces a margin floor.

```go
package pricing

import (
	"errors"
	"fmt"
	"time"
)

type PriceSource string

const (
	SourceQuote      PriceSource = "QUOTE"
	SourceContract   PriceSource = "CONTRACT"
	SourceVolumeTier PriceSource = "VOLUME_TIER"
	SourceBase       PriceSource = "BASE"
)

var (
	ErrInvalidTimestamp     = errors.New("current timestamp is required")
	ErrQuoteExpired         = errors.New("locked quote has expired; issue a new quote version")
	ErrMarginFloorViolation = errors.New("final unit price falls below margin floor")
	ErrNegativePrice        = errors.New("price cannot be negative")
	ErrStackingDisallowed   = errors.New("promotional coupon cannot stack on negotiated price")
	ErrNoValidPrice         = errors.New("no valid price found for sku")
)

type PriceRequest struct {
	CompanyID         string
	SKU               string
	Quantity          int64
	WarehouseID       string
	QuoteUnitMinor    *int64
	QuoteValidUntil   time.Time
	ContractUnitMinor *int64
	VolumeUnitMinor   *int64
	BaseUnitMinor     *int64
	FloorUnitMinor    int64
	PromoDiscount     int64
	AllowStacking     bool
	Now               time.Time
}

type PriceResolution struct {
	UnitPriceMinor int64
	Source         PriceSource
	PromoApplied   int64
}

func ResolveUnitPrice(req PriceRequest) (PriceResolution, error) {
	if req.Now.IsZero() {
		return PriceResolution{}, ErrInvalidTimestamp
	}
	if req.Quantity <= 0 {
		return PriceResolution{}, fmt.Errorf("invalid quantity %d", req.Quantity)
	}
	if req.FloorUnitMinor < 0 || req.PromoDiscount < 0 {
		return PriceResolution{}, ErrNegativePrice
	}

	var unit int64
	var src PriceSource

	switch {
	case req.QuoteUnitMinor != nil:
		// Fail closed instead of silently reverting an expired quote to base/contract price.
		if req.QuoteValidUntil.IsZero() || req.Now.After(req.QuoteValidUntil) {
			return PriceResolution{}, fmt.Errorf("%w: expired_at=%s", ErrQuoteExpired, req.QuoteValidUntil.Format(time.RFC3339))
		}
		unit = *req.QuoteUnitMinor
		src = SourceQuote
	case req.ContractUnitMinor != nil:
		unit = *req.ContractUnitMinor
		src = SourceContract
	case req.VolumeUnitMinor != nil:
		unit = *req.VolumeUnitMinor
		src = SourceVolumeTier
	case req.BaseUnitMinor != nil:
		unit = *req.BaseUnitMinor
		src = SourceBase
	default:
		return PriceResolution{}, ErrNoValidPrice
	}

	if unit < 0 {
		return PriceResolution{}, ErrNegativePrice
	}

	// Block B2C coupon stacking on negotiated quotes and contracts unless explicitly enabled.
	var applied int64
	if req.PromoDiscount > 0 {
		if (src == SourceQuote || src == SourceContract) && !req.AllowStacking {
			return PriceResolution{}, ErrStackingDisallowed
		}
		if req.PromoDiscount > unit {
			return PriceResolution{}, ErrNegativePrice
		}
		applied = req.PromoDiscount
		unit -= applied
	}

	if unit < req.FloorUnitMinor {
		return PriceResolution{}, fmt.Errorf("%w: got %d < floor %d (source=%s)", ErrMarginFloorViolation, unit, req.FloorUnitMinor, src)
	}

	return PriceResolution{
		UnitPriceMinor: unit,
		Source:         src,
		PromoApplied:   applied,
	}, nil
}
```

### 4.2 PostgreSQL 16+ Credit Schema & Idempotent AR Reservation

Net Terms require three tables enforcing positive amounts, immutable ledger entries, and unique idempotency keys:

```sql
CREATE TABLE b2b_credit_accounts (
    company_id            TEXT PRIMARY KEY,
    credit_limit_minor    BIGINT NOT NULL CHECK (credit_limit_minor >= 0),
    credit_reserved_minor BIGINT NOT NULL DEFAULT 0 CHECK (credit_reserved_minor >= 0),
    status                TEXT NOT NULL CHECK (status IN ('ACTIVE', 'CREDIT_HOLD', 'SUSPENDED')),
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE b2b_ar_ledger (
    entry_id     BIGSERIAL PRIMARY KEY,
    company_id   TEXT NOT NULL REFERENCES b2b_credit_accounts(company_id),
    entry_type   TEXT NOT NULL CHECK (entry_type IN ('INVOICE', 'PAYMENT', 'CREDIT_NOTE')),
    amount_minor BIGINT NOT NULL CHECK (amount_minor > 0),
    ref_doc_id   TEXT NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_b2b_ar_ledger_company ON b2b_ar_ledger (company_id);

CREATE TABLE b2b_credit_reservations (
    company_id      TEXT NOT NULL REFERENCES b2b_credit_accounts(company_id),
    idempotency_key TEXT NOT NULL,
    order_id        TEXT NOT NULL,
    actor_user_id   TEXT NOT NULL,
    amount_minor    BIGINT NOT NULL CHECK (amount_minor > 0),
    status          TEXT NOT NULL DEFAULT 'RESERVED' CHECK (status IN ('RESERVED', 'INVOICED', 'RELEASED')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (company_id, idempotency_key)
);
```

Notice two critical invariants in `b2b_credit_reservations` and `ReserveForOrder`:

- **Tenant-scoped idempotency:** Using `PRIMARY KEY (company_id, idempotency_key)` and querying `WHERE company_id = $1 AND idempotency_key = $2` matches the `company_id` `FOR UPDATE` lock. That prevents cross-tenant key probing and avoids spurious PostgreSQL `23505` unique-constraint errors when two companies submit the same key.
- **Idempotency ordering & release lifecycle:** Always check the existing reservation immediately after locking the credit account row, verify payload parity, and return `nil` on exact replay—checking after `CREDIT_HOLD` or `available` breaks retries after post-commit network timeouts. Likewise, `available = creditLimit - creditReserved - arBalance` avoids double-deduction only if posting an `INVOICE` to `b2b_ar_ledger` (or canceling an uninvoiced order) atomically decrements `credit_reserved_minor` and transitions reservation `status` from `RESERVED` to `INVOICED` or `RELEASED` inside the same `FOR UPDATE` transaction.

> **Scaling note:** Computing `SUM(...)` directly on `b2b_ar_ledger` inside `FOR UPDATE` is exact and clean for SMB/mid-market accounts. For enterprise accounts with tens of thousands of ledger entries, maintain a materialized `ar_balance_minor` column on `b2b_credit_accounts`, updated atomically alongside every ledger insert and reconciled nightly.

```go
package billingcredit

import (
	"context"
	"database/sql"
	"errors"
	"fmt"
)

var (
	ErrCreditHold          = errors.New("company account is on credit hold")
	ErrInsufficientCredit  = errors.New("order total exceeds available credit limit")
	ErrInvalidAmount       = errors.New("amount must be positive")
	ErrIdempotencyConflict = errors.New("idempotency key reused with different payload")
)

type CreditReservation struct {
	CompanyID      string
	OrderID        string
	ActorUserID    string
	OrderTotal     int64
	IdempotencyKey string
}

type CreditService struct {
	db *sql.DB
}

func NewCreditService(db *sql.DB) *CreditService {
	return &CreditService{db: db}
}

func (s *CreditService) ReserveForOrder(ctx context.Context, req CreditReservation) error {
	if req.OrderTotal <= 0 {
		return ErrInvalidAmount
	}

	tx, err := s.db.BeginTx(ctx, &sql.TxOptions{Isolation: sql.LevelReadCommitted})
	if err != nil {
		return fmt.Errorf("begin tx: %w", err)
	}
	defer func() { _ = tx.Rollback() }()

	// Lock the company aggregate row to serialize concurrent PO submissions.
	var (
		creditLimit    int64
		creditReserved int64
		status         string
	)
	err = tx.QueryRowContext(ctx, `
		SELECT credit_limit_minor, credit_reserved_minor, status
		FROM b2b_credit_accounts
		WHERE company_id = $1
		FOR UPDATE`, req.CompanyID,
	).Scan(&creditLimit, &creditReserved, &status)
	if err != nil {
		return fmt.Errorf("lock credit account: %w", err)
	}

	// Check tenant-scoped idempotency BEFORE credit-hold and balance checks so safe retries always succeed.
	var (
		existingOrder  string
		existingAmount int64
	)
	err = tx.QueryRowContext(ctx, `
		SELECT order_id, amount_minor
		FROM b2b_credit_reservations
		WHERE company_id = $1 AND idempotency_key = $2`, req.CompanyID, req.IdempotencyKey,
	).Scan(&existingOrder, &existingAmount)
	if err == nil {
		if existingOrder != req.OrderID || existingAmount != req.OrderTotal {
			return fmt.Errorf("%w: company=%s key=%s", ErrIdempotencyConflict, req.CompanyID, req.IdempotencyKey)
		}
		return tx.Commit()
	}
	if !errors.Is(err, sql.ErrNoRows) {
		return fmt.Errorf("lookup idempotency key: %w", err)
	}

	// Block new Net Terms orders during CREDIT_HOLD; repayment flows bypass this method.
	if status == "CREDIT_HOLD" || status == "SUSPENDED" {
		return fmt.Errorf("%w: company=%s status=%s", ErrCreditHold, req.CompanyID, status)
	}

	// Derive AR balance from append-only ledger (materialize for high-volume enterprise accounts).
	var arBalance int64
	err = tx.QueryRowContext(ctx, `
		SELECT COALESCE(SUM(
			CASE entry_type
				WHEN 'INVOICE' THEN amount_minor
				WHEN 'PAYMENT' THEN -amount_minor
				WHEN 'CREDIT_NOTE' THEN -amount_minor
				ELSE 0
			END
		), 0)
		FROM b2b_ar_ledger
		WHERE company_id = $1`, req.CompanyID,
	).Scan(&arBalance)
	if err != nil {
		return fmt.Errorf("compute ar balance: %w", err)
	}

	// Invariant: invoicing/canceling MUST decrement credit_reserved_minor and move status RESERVED -> INVOICED/RELEASED atomically.
	available := creditLimit - creditReserved - arBalance
	if req.OrderTotal > available {
		return fmt.Errorf("%w: need %d > available %d", ErrInsufficientCredit, req.OrderTotal, available)
	}

	if _, err := tx.ExecContext(ctx, `
		INSERT INTO b2b_credit_reservations (company_id, idempotency_key, order_id, actor_user_id, amount_minor, status)
		VALUES ($1, $2, $3, $4, $5, 'RESERVED')`,
		req.CompanyID, req.IdempotencyKey, req.OrderID, req.ActorUserID, req.OrderTotal,
	); err != nil {
		return fmt.Errorf("insert reservation: %w", err)
	}

	if _, err := tx.ExecContext(ctx, `
		UPDATE b2b_credit_accounts
		SET credit_reserved_minor = credit_reserved_minor + $2, updated_at = NOW()
		WHERE company_id = $1`, req.CompanyID, req.OrderTotal,
	); err != nil {
		return fmt.Errorf("update reserved credit: %w", err)
	}

	return tx.Commit()
}
```

### 4.3 Hybrid B2C/B2B Stock Protection & Base UOM Conservation

To avoid double-counting reserved inventory and guarantee B2B bulk orders never drain retail stock, separate `B2CReserved`, `B2BReserved`, `B2CProtectedFloor`, and `SafetyStock`. Validate all snapshot fields as non-negative and guard both multiplication and addition against `int64` overflow before checking availability. Setting `OverrideMOQ` intentionally bypasses both `MinOrderUOMQty` and `StepUOMQty` so sales reps can approve single-unit sample or exception orders below case-pack increments.

```go
package inventory

import (
	"errors"
	"fmt"
	"math"
)

type Channel string

const (
	ChannelB2C Channel = "B2C"
	ChannelB2B Channel = "B2B"
)

var (
	ErrInvalidSnapshot    = errors.New("stock snapshot values must be non-negative")
	ErrInvalidQuantity    = errors.New("quantity, factor, moq, and step must be valid")
	ErrQuantityOverflow   = errors.New("base unit calculation overflows int64")
	ErrMOQViolation       = errors.New("ordered quantity below minimum order quantity")
	ErrStepQtyViolation   = errors.New("ordered quantity does not match step increment")
	ErrInsufficientBuffer = errors.New("order violates hybrid channel safety stock invariant")
)

type StockSnapshot struct {
	PhysicalOnHand    int64
	B2CReserved       int64
	B2BReserved       int64
	B2CProtectedFloor int64 // Minimum base units ring-fenced for retail B2C demand.
	SafetyStock       int64 // Unallocated buffer across both channels.
}

type AllocationRequest struct {
	Channel          Channel
	OrderedUOMQty    int64
	ConversionFactor int64 // e.g., 1 Case = 24 Base Units.
	MinOrderUOMQty   int64
	StepUOMQty       int64
	OverrideMOQ      bool // Intentionally bypasses both MinOrderUOMQty and StepUOMQty for sample/exception orders.
}

func safeAddInt64(a, b int64) (int64, bool) {
	if b > 0 && a > math.MaxInt64-b {
		return 0, false
	}
	return a + b, true
}

func ValidateAndComputeBaseUnits(snap StockSnapshot, req AllocationRequest) (int64, error) {
	if snap.PhysicalOnHand < 0 || snap.B2CReserved < 0 || snap.B2BReserved < 0 || snap.B2CProtectedFloor < 0 || snap.SafetyStock < 0 {
		return 0, ErrInvalidSnapshot
	}
	if req.OrderedUOMQty <= 0 || req.ConversionFactor <= 0 || req.MinOrderUOMQty < 0 || req.StepUOMQty < 0 {
		return 0, ErrInvalidQuantity
	}
	// OverrideMOQ intentionally skips both MOQ and StepUOMQty to allow single-unit samples below case-pack rules.
	if !req.OverrideMOQ {
		if req.OrderedUOMQty < req.MinOrderUOMQty {
			return 0, fmt.Errorf("%w: got %d < moq %d", ErrMOQViolation, req.OrderedUOMQty, req.MinOrderUOMQty)
		}
		if req.StepUOMQty > 0 && (req.OrderedUOMQty-req.MinOrderUOMQty)%req.StepUOMQty != 0 {
			return 0, fmt.Errorf("%w: qty=%d moq=%d step=%d", ErrStepQtyViolation, req.OrderedUOMQty, req.MinOrderUOMQty, req.StepUOMQty)
		}
	}

	if req.OrderedUOMQty > math.MaxInt64/req.ConversionFactor {
		return 0, ErrQuantityOverflow
	}
	baseUnits := req.OrderedUOMQty * req.ConversionFactor

	switch req.Channel {
	case ChannelB2B:
		// Protect whichever is larger: live B2C reservations or the committed B2C floor.
		b2cClaim := max(snap.B2CReserved, snap.B2CProtectedFloor)
		b2bNeed, ok := safeAddInt64(snap.B2BReserved, baseUnits)
		if !ok {
			return 0, ErrQuantityOverflow
		}
		reservedAndBuffer, ok := safeAddInt64(b2cClaim, snap.SafetyStock)
		if !ok || reservedAndBuffer > snap.PhysicalOnHand {
			return 0, fmt.Errorf("%w: b2b_need=%d > b2b_cap=0", ErrInsufficientBuffer, b2bNeed)
		}
		maxForB2B := snap.PhysicalOnHand - reservedAndBuffer
		if b2bNeed > maxForB2B {
			return 0, fmt.Errorf("%w: b2b_need=%d > b2b_cap=%d", ErrInsufficientBuffer, b2bNeed, maxForB2B)
		}
	case ChannelB2C:
		reservedTotal, ok := safeAddInt64(snap.B2CReserved, snap.B2BReserved)
		if !ok {
			return 0, ErrQuantityOverflow
		}
		totalNeed, ok := safeAddInt64(reservedTotal, baseUnits)
		if !ok {
			return 0, ErrQuantityOverflow
		}
		if snap.SafetyStock > snap.PhysicalOnHand {
			return 0, fmt.Errorf("%w: total_need=%d > cap=0", ErrInsufficientBuffer, totalNeed)
		}
		maxTotal := snap.PhysicalOnHand - snap.SafetyStock
		if totalNeed > maxTotal {
			return 0, fmt.Errorf("%w: total_need=%d > cap=%d", ErrInsufficientBuffer, totalNeed, maxTotal)
		}
	default:
		return 0, fmt.Errorf("unknown channel: %s", req.Channel)
	}

	return baseUnits, nil
}
```

### 4.4 Error-to-API & Operator Mapping

| Domain Error | HTTP / gRPC Status | Client / Operator Action |
| :--- | :--- | :--- |
| `ErrQuoteExpired` | `409 Conflict` / `FAILED_PRECONDITION` | Prompt buyer to request a refreshed quote version |
| `ErrCreditHold` | `403 Forbidden` / `PERMISSION_DENIED` | Block Net Terms checkout; show VietQR prepay and overdue invoice link |
| `ErrInsufficientCredit` | `422 Unprocessable` / `FAILED_PRECONDITION` | Suggest partial deposit or Finance limit review |
| `ErrIdempotencyConflict` | `409 Conflict` / `ALREADY_EXISTS` | Alert caller bug; never overwrite original reservation |
| `ErrInsufficientBuffer` | `409 Conflict` / `ABORTED` | Split shipment, backorder queue, or warehouse transfer |
| `ErrInvalidSnapshot` | `500 Internal Server Error` / `INTERNAL` | Block allocation, alert inventory integrity anomaly, trigger stock reconciliation |

---

## 5. Weighted Scoring, Failure Scenario & Phased Rollout

Scoring on a 1–5 scale (5 = best; for operational safety, 5 = lowest risk) quantifies the gap between 1P and 3P for sponsors and architects.

| Criterion | Weight | Hybrid B2C+B2B (1P) | B2B Direct (1P) | Marketplace (3P) |
| :--- | :---: | :---: | :---: | :---: |
| **Time-to-Market** | 25% | 4 *(1.00)* | **5** *(1.25)* | 1 *(0.25)* |
| **Reuse of Existing 21 Services** | 20% | **5** *(1.00)* | 4 *(0.80)* | 2 *(0.40)* |
| **Operational Safety & Low Risk** | 20% | 4 *(0.80)* | **5** *(1.00)* | 1 *(0.20)* |
| **Cashflow, Credit & e-Invoice Control** | 15% | 4 *(0.60)* | **5** *(0.75)* | 2 *(0.30)* |
| **GMV Ceiling & Supply Diversity** | 20% | 3 *(0.60)* | 3 *(0.60)* | **5** *(1.00)* |
| **Weighted Total** | **100%** | **4.00 / 5.00** | **4.40 / 5.00** | **2.15 / 5.00** |

Global VC-funded marketplaces justify 3P by doubling the weight on supply diversity while relying on mature credit bureaus. Operators targeting profitable unit economics inside 6–12 months almost always win with **B2B Direct (4.40/5.00)** or **Hybrid B2C+B2B (4.00/5.00)**.

### Composite Failure Scenario: Premature 3P Launch with Net 30 and Flat VAT

The following composite scenario synthesizes recurring failure modes observed when Vietnam B2C stacks jump straight to 3P wholesale:

1. **XML invoice rejections:** Mixing 8%, 10%, and 0% lines on a flat-tax retail checkout triggers 1–2 VND rounding drift. Automated tax-authority batches fail, forcing manual adjustments under Decree 70/2025 rules (which forbid simple cancellation).
2. **Working-capital squeeze:** Suppliers demand T+7 payouts upon delivery while buyers settle on Net 30 (often delayed by lot disputes). Without an M-to-N ledger, Decree 117/2025 withholding logic for household sellers, or a factoring partner, platform cash drains fast.
3. **Locked corporate accounts:** Overloading `customer_id` links invoices to a single employee. When that buyer quits, revoking their login blocks the entire corporate account from overdue reminders and tax documents.

Recovering from those mistakes typically costs 3–6 months of roadmap freeze while engineering isolates `company` and `billing-credit`, reverts SMB accounts to VietQR prepaid, and moves VAT rounding into line-level invoice adapters.

```mermaid
flowchart TD
    START["Define B2B Strategy"] --> RETAIL{"Already operate<br/>a B2C retail storefront?"}
    RETAIL -->|"Yes"| HYBRID["Hybrid B2C + B2B (1P)<br/>Score: 4.00 / 5.00<br/>Add B2C floor + price isolation"]
    RETAIL -->|"No"| FUND{"Funded for 3P complexity<br/>(KYC, Escrow, Decree 117, M-to-N)?"}
    FUND -->|"No (Typical Launch)"| DIRECT["B2B Direct (1P / Wholesale)<br/>Score: 4.40 / 5.00<br/>Closed portal + 1-to-N AR ledger"]
    FUND -->|"Yes"| MP["Phased Path: Validate 1P First,<br/>Expand to 3P in Phase 3"]
    HYBRID --> CHECK{"5 Key Decisions Signed Off?<br/>(Model, Vertical, Pricing, Credit/Tax, Approval)"}
    DIRECT --> CHECK
    MP --> CHECK
    CHECK -->|"Yes"| BUILD["Launch Phase 1 MVP<br/>(2FA + Tax Fix + VietQR + UOM)"]
    CHECK -->|"No"| VALIDATE["Pause Build & Align with<br/>Finance, Legal & Warehouse Ops"]
```

### Five High-Risk Assumptions & 3-Phase Roadmap

Validate five assumptions (`Impact × (6 − Confidence) >= 15`) before writing Phase 1 tickets:

1. **Operating model:** Confirm 1P (Hybrid or Direct) over 3P Marketplace (2–3× cost swing).
2. **Payment terms:** Confirm VietQR prepaid (or 30/70 deposit) is acceptable before mandatory Net Terms.
3. **Tax boundary:** Choose between direct e-invoice provider APIs (VNPT/Viettel/MISA) or syncing orders to an existing ERP.
4. **Warehouse sharing:** Confirm whether B2B shares physical warehouses with B2C (requires `B2CProtectedFloor`).
5. **Regulated stock:** Confirm whether Day 1 requires FEFO lot/expiry tracking or GPP/GDP/GSP license checks.

Ship in three tight phases:

- **Phase 1 (MVP Wholesale):** Enforce real TOTP 2FA and tax-context fixes, launch basic `company` (KYB/MST, Admin + Buyer), login-to-see-price, single-level UOM/MOQ, tier price lists, Quick Order/CSV, PO Number, and VietQR/VA checkout with validated invoice export.
- **Phase 2 (Credit & Procurement):** Add `quote` (multi-round RFQ + Sales Rep impersonation), 1-level threshold approval, `billing-credit` (Net 15/30/60, append-only AR ledger, dunning, Credit Hold, Credit Notes), and automated e-invoice API integration.
- **Phase 3 (Logistics & Ecosystem):** Add multi-site split shipments, LTL scheduling, digital POD, period-end rebates, cXML/OCI PunchOut for enterprise ERPs, and optional 3P Marketplace expansion (including Decree 117/2025 seller withholding).

### Actionable Takeaway & Next Steps

Start with a 1P closed portal on VietQR, isolate `company`, `quote`, and `billing-credit` early, and keep your B2B tax adapter decoupled from checkout. If your team is planning a B2B migration from a retail monolith or needs an independent review of your operating model, tax boundary, and Go domain boundaries before locking sprint budgets, reach out via [Consulting & Architecture Advisory](/hire/). For related systems deep dives, browse the [Reading Map](/reading-map/).

### References & Regulatory Disclaimer

*Regulatory note: This article provides engineering architecture guidance, not formal legal or tax advice. Production e-invoice templates, withholding classifications, and adjustment workflows must be reviewed and signed off by your Chief Accountant and qualified legal counsel.*

- Vietnam Government — Decree 123/2020/ND-CP & Decree 70/2025/ND-CP (e-invoices & documentation, effective June 1, 2025): [Official Text (vanban.chinhphu.vn)](https://vanban.chinhphu.vn/?docid=213179&pageid=27160) | [KPMG Vietnam Tax Alert (PDF)](https://assets.kpmg.com/content/dam/kpmgsites/vn/pdf/2025/04/decree70-amending-decree-123-en.pdf) | [Vietnam Briefing](https://www.vietnam-briefing.com/news/decree-70-key-amendments-to-invoice-regulations-in-vietnam.html/)
- Vietnam Ministry of Finance — Circular 32/2025/TT-BTC (effective June 1, 2025, e-commerce `"X"` invoices & third-party authorization): [Official Text (vanban.chinhphu.vn)](https://vanban.chinhphu.vn/?pageid=27160&docid=213855)
- Vietnam Government — Decree 117/2025/ND-CP (e-commerce platform tax withholding, effective July 1, 2025): [Official Text (vanban.chinhphu.vn)](https://vanban.chinhphu.vn/?pageid=27160&docid=213883) | [EY Global Tax Alert](https://www.ey.com/en_gl/technical/tax-alerts/vietnam-promulgates-decree-on-tax-administration-for-business-activities-on-e-commerce-and-digital-platforms-of-households-and-individuals)
- Council of the EU — VAT in the Digital Age (ViDA, adopted March 11, 2025): [European Commission Taxation](https://taxation-customs.ec.europa.eu/taxation/vat/vat-digital-age-vida_en)
- OpenPeppol — Peppol BIS Billing 3.0 (EN 16931 specification): [OpenPeppol Docs](https://docs.peppol.eu/poacc/billing/3.0/)

---

## 6. Frequently Asked Questions

{{< faq "Why does B2B Direct (1P) outscore Multi-Seller Marketplace (3P) for most Vietnam launches?" >}}
B2B Direct (1P) scores 4.40/5.00 compared to 2.15/5.00 for 3P because inventory ownership, VAT invoicing, and a 1-to-N AR ledger stay inside one legal entity. Launching 3P immediately multiplies engineering cost by 2–3× due to seller KYC, parent/sub-order splitting, escrow, commission clawbacks, dual invoicing, and Decree 117/2025 tax withholding for household sellers.
{{< /faq >}}

{{< faq "How do Decree 70/2025, Circular 32/2025, and Decree 117/2025 change B2B architecture in Vietnam?" >}}
Decree 70/2025 abolishes simple cancellation for erroneous issued invoices, requiring immutable adjustment or replacement records. Circular 32/2025 introduces e-commerce invoice symbol `"X"` and removes affiliate restrictions on invoice authorization. Decree 117/2025 requires 3P platforms with payment functions to withhold VAT and PIT per transaction for individual and household business sellers (exempting corporate entities with enterprise tax IDs).
{{< /faq >}}

{{< faq "How does Vietnam e-invoicing differ from EU ViDA and US sales tax workflows?" >}}
Vietnam mandates digitally signed XML invoices registered with tax-authority codes (CQT) via providers such as VNPT, Viettel S-Invoice, or MISA meInvoice, handling mixed rates (0%, 5%, 8%, 10%, KCT). Under EU ViDA (adopted March 2025), member states roll out domestic EN 16931 mandates (such as Belgium via Peppol in January 2026) ahead of July 2030 intra-EU digital reporting. US platforms rely on state-level tax engines (Avalara, Vertex) and buyer resale certificates.
{{< /faq >}}

{{< faq "How does a Hybrid B2C+B2B (1P) platform prevent wholesale orders from wiping out retail stock?" >}}
Convert every wholesale packaging unit (case, pallet, ton) to a single Base UOM with overflow-safe math, then separate live B2C reservations, B2B reservations, a committed B2C protected floor, and safety stock. A B2B order can only allocate against `PhysicalOnHand - max(B2CReserved, B2CProtectedFloor) - SafetyStock`.
{{< /faq >}}

{{< faq "Why must idempotency checks run before credit-hold and balance checks in Net Terms?" >}}
If a network timeout hits after the initial reservation commits, the client retries with the same `idempotency_key`. Checking `CREDIT_HOLD` or available credit before looking up that key can reject a valid retry with `ErrInsufficientCredit` or `ErrCreditHold`. Looking up the reservation immediately after `FOR UPDATE` guarantees safe, exact-once replay.
{{< /faq >}}
