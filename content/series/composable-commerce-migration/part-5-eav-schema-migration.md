---
title: "Part 5: EAV Schema Migration — Magento's Biggest Trap"
date: 2026-05-06T10:00:00+07:00
lastmod: "2027-01-01T17:00:00+07:00"
author: "Lê Tuấn Anh"
description: "Extracting Magento 2's EAV schema safely: int-to-UUID identity mapping, runtime attribute_code resolution, valid MySQL 8.4 dynamic pivot SQL, and exact Go transformation."
categories: ["Series", "Software Engineering", "Database Architecture"]
tags: ["PostgreSQL", "MySQL 8.4", "EAV Migration", "Magento", "Golang"]
series: ["composable-commerce-migration"]
weight: 6
slug: "part-5-eav-schema-migration"
canonicalURL: "https://tanhdev.com/series/composable-commerce-migration/part-5-eav-schema-migration/"
ShowToc: true
TocOpen: true
draft: false
cover:
  image: "/images/posts/default-post.png"
  alt: "Part 5: Migrating Magento EAV Schema to Clean Relational PostgreSQL"
  relative: false
keywords: ["magento eav migration", "eav to jsonb postgresql", "mysql 8.4 magento extract", "database decomposition ecommerce"]
mermaid: true
---

[← Previous Chapter: Part 4: gRPC Internal + REST Gateway](/series/composable-commerce-migration/part-4-grpc-rest-gateway/) | [Series Hub](/series/composable-commerce-migration/) | [Next Chapter: Part 6: Phase 1 — Strangler Fig Read-Only →](/series/composable-commerce-migration/part-6-phase1-strangler-fig/)

---

> **Answer-first:** Migrating Magento 2's Entity-Attribute-Value schema into clean PostgreSQL tables requires building a persistent magento_id_map table translating integer keys into UUIDs, resolving instance-specific attribute IDs dynamically through eav_attribute.attribute_code rather than hardcoding integers, extracting flattened records with valid MySQL 8.4 pivot SQL, transforming decimals into exact Money integers in Go, and gating cutover on automated count and sample reconciliation.

> **Prerequisite:** Completion of [Part 4: gRPC Internal + REST Gateway](/series/composable-commerce-migration/part-4-grpc-rest-gateway/), comfort with SQL Common Table Expressions (CTEs), and basic familiarity with Magento 2's MySQL 8.4 table structure.

---

The Entity-Attribute-Value (EAV) schema is where most Magento migrations stall. On paper, extracting products looks trivial: attributes live across `catalog_product_entity` and five type-suffixed tables (`_varchar`, `_int`, `_decimal`, `_datetime`, `_text`). Write a quick JOIN query over the weekend and load Postgres.

Then Monday morning hits. You discover `attribute_id = 75` means `"name"` on production but `"color"` on staging because Magento generates `attribute_id` sequentially at install time. Any ETL job that hardcodes integer IDs silently writes shirt colors into product titles. For the broader architectural context around database-per-service extraction, review our [21-service e-commerce architecture hub](/posts/architecting-21-service-ecommerce-golang-ddd/) and [Go microservices guide](/posts/go-microservices/).

<!--more-->

## 1. Visualizing the EAV Trap vs. Normalized PostgreSQL

Magento keeps source compatibility with MySQL 8.4 / MariaDB—it has no native PostgreSQL runtime support. Do not waste months trying to run Magento core on Postgres with experimental forks. Instead, keep MySQL 8.4 strictly as the legacy source and normalize extracted data into clean relational PostgreSQL tables owned by `catalog-service` and `customer-service`:

```mermaid
erDiagram
    catalog_product_entity ||--o{ catalog_product_entity_varchar : "entity_id"
    catalog_product_entity ||--o{ catalog_product_entity_int : "entity_id"
    catalog_product_entity ||--o{ catalog_product_entity_decimal : "entity_id"
    catalog_product_entity ||--o{ catalog_product_entity_text : "entity_id"
    eav_entity_type ||--o{ eav_attribute : "entity_type_id"
    eav_attribute ||--o{ catalog_product_entity_varchar : "attribute_id"
    magento_id_map ||--|| catalog_products_pg : "platform_uuid"

    catalog_product_entity {
        bigint entity_id PK
        varchar sku
        int attribute_set_id
    }
    eav_attribute {
        smallint attribute_id PK
        varchar attribute_code
        varchar backend_type
    }
    magento_id_map {
        bigint magento_id
        varchar entity_type
        uuid platform_uuid
    }
    catalog_products_pg {
        uuid id PK
        varchar sku
        text name
        bigint price_units
        int price_nanos
        jsonb extra_attrs
    }
```

Here is the three-stage extraction pipeline keeping production traffic unaffected:

```mermaid
flowchart LR
    MYS["Magento MySQL 8.4 Read Replica"] --> PIV["Dynamic Pivot SQL (CTE by attribute_code)"]
    PIV --> MAP["magento_id_map (int -> UUID)"]
    MAP --> GO["Go 1.25 Transformer (Exact Money Parse)"]
    GO --> PG["PostgreSQL catalog_db"]
    MYS -->|"Ongoing changes"| CDC["Debezium Binlog CDC (Part 6)"]
    CDC --> MAP
    PG --> VAL["Reconciliation Gate (Counts + 100-SKU Sample)"]
```

## 2. Why Hardcoding `attribute_id` Corrupts Production

Never copy Stack Overflow SQL like this into a migration script:

```sql
-- BROKEN PATTERN: hardcoded attribute_id values differ across environments.
SELECT
    e.entity_id,
    e.sku,
    v_name.value AS name,
    d_price.value AS price
FROM catalog_product_entity e
LEFT JOIN catalog_product_entity_varchar v_name
    ON v_name.entity_id = e.entity_id AND v_name.attribute_id = 75
LEFT JOIN catalog_product_entity_decimal d_price
    ON d_price.entity_id = e.entity_id AND d_price.attribute_id = 77
WHERE v_name.store_id = 0;
```

Always resolve identifiers at runtime using the immutable `eav_attribute.attribute_code` column scoped by `eav_entity_type.entity_type_code = 'catalog_product'`.

## 3. Step 1: Build the Persistent `magento_id_map` Cross-Reference

Magento uses MySQL `AUTO_INCREMENT` integers (`2841`, `2842`), while our Go microservices use UUIDs. Create and populate the cross-reference table inside PostgreSQL first so every ETL job, Debezium CDC translator, and dual-write adapter shares one deterministic identity mapping:

```sql
-- PostgreSQL migration: persistent identity cross-reference table.
CREATE TABLE IF NOT EXISTS magento_id_map (
    id            BIGSERIAL PRIMARY KEY,
    entity_type   VARCHAR(64) NOT NULL,   -- 'product', 'customer', 'order'
    magento_id    BIGINT NOT NULL,        -- Source MySQL AUTO_INCREMENT ID
    platform_uuid UUID NOT NULL,          -- Generated UUIDv7/UUIDv4 assigned once
    notes         TEXT,                   -- Ambiguous custom attribute notes if any
    migrated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (entity_type, magento_id),
    UNIQUE (entity_type, platform_uuid)
);

-- Verify zero unmapped identifiers exist after seeding a batch.
SELECT
    entity_type,
    COUNT(*) AS total_rows,
    COUNT(platform_uuid) AS mapped_rows
FROM magento_id_map
GROUP BY entity_type;
```

Notice the second `UNIQUE (entity_type, platform_uuid)` constraint—it guarantees reverse lookups from Go UUID back to Magento `entity_id` remain strictly 1:1 during Phase 2 reverse shadow sync.

## 4. Step 2: Valid MySQL 8.4 Dynamic Pivot Extraction SQL

Run this read-only query against a **MySQL 8.4 read replica** (never the live checkout writer!). Every alias is strictly valid in MySQL 8.4 (`ONLY_FULL_GROUP_BY` compliant), resolves `attribute_id` dynamically via `attribute_code`, and handles store-view scoping (`store_id = 0` global default):

```sql
-- MySQL 8.4 safe extraction query: resolves all attribute IDs dynamically by attribute_code.
WITH attr_ids AS (
    SELECT
        ea.attribute_id,
        ea.attribute_code,
        ea.backend_type
    FROM eav_attribute ea
    JOIN eav_entity_type et
        ON et.entity_type_id = ea.entity_type_id
    WHERE et.entity_type_code = 'catalog_product'
      AND ea.attribute_code IN (
          'name', 'description', 'short_description',
          'status', 'visibility', 'tax_class_id',
          'price', 'special_price', 'weight'
      )
)
SELECT
    e.entity_id                                                      AS magento_id,
    e.sku                                                            AS sku,
    e.attribute_set_id                                               AS attribute_set_id,
    MAX(CASE WHEN av.attribute_code = 'name' THEN v.value END)       AS name,
    MAX(CASE WHEN atx.attribute_code = 'description' THEN t.value END)       AS description,
    MAX(CASE WHEN atx.attribute_code = 'short_description' THEN t.value END) AS short_description,
    MAX(CASE WHEN ai.attribute_code = 'status' THEN i.value END)     AS status_code,
    MAX(CASE WHEN ai.attribute_code = 'visibility' THEN i.value END) AS visibility_code,
    MAX(CASE WHEN ai.attribute_code = 'tax_class_id' THEN i.value END) AS tax_class_id,
    MAX(CASE WHEN ad.attribute_code = 'price' THEN d.value END)      AS price_decimal,
    MAX(CASE WHEN ad.attribute_code = 'special_price' THEN d.value END) AS special_price_decimal,
    MAX(CASE WHEN ad.attribute_code = 'weight' THEN d.value END)     AS weight_decimal,
    e.created_at,
    e.updated_at
FROM catalog_product_entity e
LEFT JOIN (
    catalog_product_entity_varchar v
    JOIN attr_ids av ON av.attribute_id = v.attribute_id AND av.backend_type = 'varchar'
) ON v.entity_id = e.entity_id AND v.store_id = 0
LEFT JOIN (
    catalog_product_entity_text t
    JOIN attr_ids atx ON atx.attribute_id = t.attribute_id AND atx.backend_type = 'text'
) ON t.entity_id = e.entity_id AND t.store_id = 0
LEFT JOIN (
    catalog_product_entity_int i
    JOIN attr_ids ai ON ai.attribute_id = i.attribute_id AND ai.backend_type = 'int'
) ON i.entity_id = e.entity_id AND i.store_id = 0
LEFT JOIN (
    catalog_product_entity_decimal d
    JOIN attr_ids ad ON ad.attribute_id = d.attribute_id AND ad.backend_type = 'decimal'
) ON d.entity_id = e.entity_id AND d.store_id = 0
GROUP BY
    e.entity_id,
    e.sku,
    e.attribute_set_id,
    e.created_at,
    e.updated_at
ORDER BY e.entity_id ASC;
```

> **Performance tip for > 250k SKUs:** Add `WHERE e.entity_id BETWEEN ? AND ?` chunking in batches of 5,000 products so the replica never builds massive temporary sort tables or blows out `innodb_buffer_pool_size`.

For customer records, the exact same CTE pattern resolves `firstname`, `lastname`, `dob`, `gender`, and `taxvat` dynamically:

```sql
WITH customer_attrs AS (
    SELECT ea.attribute_id, ea.attribute_code, ea.backend_type
    FROM eav_attribute ea
    JOIN eav_entity_type et ON et.entity_type_id = ea.entity_type_id
    WHERE et.entity_type_code = 'customer'
      AND ea.attribute_code IN ('firstname', 'lastname', 'taxvat')
)
SELECT
    ce.entity_id AS magento_id,
    ce.email,
    ce.group_id AS customer_group,
    ce.is_active,
    MAX(CASE WHEN ca.attribute_code = 'firstname' THEN v.value END) AS first_name,
    MAX(CASE WHEN ca.attribute_code = 'lastname' THEN v.value END) AS last_name,
    ce.created_at
FROM customer_entity ce
LEFT JOIN (
    customer_entity_varchar v
    JOIN customer_attrs ca ON ca.attribute_id = v.attribute_id AND ca.backend_type = 'varchar'
) ON v.entity_id = ce.entity_id
GROUP BY ce.entity_id, ce.email, ce.group_id, ce.is_active, ce.created_at
ORDER BY ce.entity_id ASC;
```

## 5. Step 3: Exact Go 1.25 Transformation Layer

Read decimal columns straight from MySQL as strings (`sql.NullString`) so floating-point precision loss never touches prices or special prices before inserting into PostgreSQL:

```go
// migration/transformer/product_transformer.go
package transformer

import (
	"database/sql"
	"errors"
	"fmt"
	"time"

	"gitlab.com/ta-microservices/common/money"
)

// MagentoProductRow maps a single pivoted row from MySQL 8.4.
type MagentoProductRow struct {
	MagentoID           int64
	UUID                string
	SKU                 string
	Name                sql.NullString
	Description         sql.NullString
	StatusCode          sql.NullInt64
	PriceDecimal        sql.NullString
	SpecialPriceDecimal sql.NullString
	WeightDecimal       sql.NullString
	CreatedAt           time.Time
	UpdatedAt           time.Time
}

// CatalogProduct represents the normalized PostgreSQL target row.
type CatalogProduct struct {
	ID           string
	SKU          string
	Name         string
	Description  string
	Status       string
	Price        money.Value
	SpecialPrice *money.Value
	CreatedAt    time.Time
	UpdatedAt    time.Time
}

// TransformProduct converts one pivoted Magento product into a normalized Go domain record.
func TransformProduct(row MagentoProductRow, currency string) (*CatalogProduct, error) {
	if row.UUID == "" {
		return nil, fmt.Errorf("missing platform uuid for magento_id=%d", row.MagentoID)
	}
	if row.SKU == "" {
		return nil, fmt.Errorf("empty sku for magento_id=%d", row.MagentoID)
	}
	if !row.PriceDecimal.Valid {
		return nil, fmt.Errorf("missing base price for sku=%s (magento_id=%d)", row.SKU, row.MagentoID)
	}

	basePrice, err := money.FromDecimalString(currency, row.PriceDecimal.String)
	if err != nil {
		return nil, fmt.Errorf("parse price for sku=%s: %w", row.SKU, err)
	}

	var special *money.Value
	if row.SpecialPriceDecimal.Valid && row.SpecialPriceDecimal.String != "" {
		parsedSpecial, err := money.FromDecimalString(currency, row.SpecialPriceDecimal.String)
		if err != nil {
			return nil, fmt.Errorf("parse special_price for sku=%s: %w", row.SKU, err)
		}
		if parsedSpecial.Units > 0 || parsedSpecial.Nanos > 0 {
			special = &parsedSpecial
		}
	}

	status, err := mapProductStatus(row.StatusCode)
	if err != nil {
		return nil, fmt.Errorf("map status for sku=%s: %w", row.SKU, err)
	}

	return &CatalogProduct{
		ID:           row.UUID,
		SKU:          row.SKU,
		Name:         row.Name.String,
		Description:  row.Description.String,
		Status:       status,
		Price:        basePrice,
		SpecialPrice: special,
		CreatedAt:    row.CreatedAt.UTC(),
		UpdatedAt:    row.UpdatedAt.UTC(),
	}, nil
}

func mapProductStatus(code sql.NullInt64) (string, error) {
	if !code.Valid {
		return "DISABLED", nil
	}
	switch code.Int64 {
	case 1:
		return "ENABLED", nil
	case 2:
		return "DISABLED", nil
	default:
		return "", errors.New("unexpected magento product status value")
	}
}
```

## 6. Normalized Target PostgreSQL Schema (`catalog_db`)

Flattening Magento's five EAV value tables into a strongly typed core table plus a GIN-indexed `JSONB` overflow column turns five-way joins into a single primary-key lookup while preserving arbitrary custom merchandising attributes:

```sql
-- PostgreSQL target schema for catalog-service (owned exclusively by catalog_db).
CREATE TABLE IF NOT EXISTS products (
    id                 UUID PRIMARY KEY,
    sku                VARCHAR(128) NOT NULL UNIQUE,
    attribute_set_id   INTEGER NOT NULL,
    name               TEXT NOT NULL,
    description        TEXT NOT NULL DEFAULT '',
    status             VARCHAR(24) NOT NULL CHECK (status IN ('ENABLED', 'DISABLED')),
    currency_code      CHAR(3) NOT NULL DEFAULT 'VND',
    price_units        BIGINT NOT NULL CHECK (price_units >= 0),
    price_nanos        INTEGER NOT NULL CHECK (price_nanos BETWEEN 0 AND 999999999),
    special_units      BIGINT CHECK (special_units IS NULL OR special_units >= 0),
    special_nanos      INTEGER CHECK (special_nanos IS NULL OR special_nanos BETWEEN 0 AND 999999999),
    extra_attrs        JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at         TIMESTAMPTZ NOT NULL,
    updated_at         TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS product_translations (
    product_id   UUID NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    locale       VARCHAR(16) NOT NULL,   -- e.g. 'vi-VN', 'en-US'
    name         TEXT NOT NULL,
    description  TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (product_id, locale)
);

-- GIN index supports fast facet/attribute filters on long-tail JSONB fields.
CREATE INDEX IF NOT EXISTS idx_products_extra_attrs_gin
    ON products USING GIN (extra_attrs jsonb_path_ops);

CREATE INDEX IF NOT EXISTS idx_products_status_updated
    ON products (status, updated_at DESC, id DESC);
```

## 7. Handling Multi-Store Views, Custom Attributes, and Incremental Deltas

Two real-world Magento quirks frequently bite teams after the initial global (`store_id = 0`) load:

- **Store-view overrides (`store_id > 0`):** If your Vietnamese storefront (`store_id = 1`) overrides English product names stored at `store_id = 0`, extract `COALESCE(v_store.value, v_default.value)` per locale into `product_translations` keyed by `(product_id, locale)`.
- **Unstructured custom attributes:** Pack niche merchandising fields (`fabric_weight`, `warranty_months`) into `extra_attrs JSONB` rather than widening `products` with 80 sparse nullable columns.

During the brief window before Debezium binlog CDC activates in [Part 6](/series/composable-commerce-migration/part-6-phase1-strangler-fig/), use a safety-overlap polling cursor so slight clock skew across application nodes never silently drops an edited SKU. Keep in mind that timestamp polling **cannot detect hard DELETEs**, so retire it the moment CDC streaming goes live.

```sql
-- Temporary delta polling query with 5-minute clock-skew overlap buffer (MySQL 8.4 replica).
-- Idempotent upsert on the PostgreSQL side deduplicates overlapping rows safely by SKU/UUID.
SELECT
    e.entity_id,
    e.sku,
    e.updated_at
FROM catalog_product_entity e
WHERE e.updated_at >= TIMESTAMPADD(MINUTE, -5, ?)
ORDER BY e.updated_at ASC, e.entity_id ASC
LIMIT 1000;
```

### Common EAV Migration Failure Modes

| Symptom Observed | Root Cause | Fix Before Phase 1 Cutover |
| :--- | :--- | :--- |
| Product titles contain color names | Hardcoded `attribute_id` from dev/staging | Join `eav_attribute` on `attribute_code` every run |
| Zero prices imported for discounted SKUs | Read `special_price` without checking `NULL` or zero decimal | Only set `SpecialPrice` when parsed `Units > 0 \|\| Nanos > 0` |
| Replica lag spikes during ETL extraction | Full unchunked pivot scan across >250k SKUs | Chunk by `e.entity_id BETWEEN ? AND ?` in batches of 5,000 |
| Decimal prices drift by ±1 currency unit | Parsed MySQL `decimal(12,4)` through `float64` | Pass `sql.NullString` directly into `money.FromDecimalString` |
| Reconciliation script returns zero rows or SQL error | Queried non-existent `catalog_product_entity.status` column | Join `catalog_product_entity_int` via `attribute_code = 'status'` |
| Missing deletes between ETL runs | Timestamp polling misses hard row deletions | Switch to Debezium binlog CDC immediately in Phase 1 |

## 8. Extraction Reconciliation Gate (Correct Magento 2 Status Lookup)

Notice an important Magento 2 detail: `catalog_product_entity` does **not** contain a `status` column—product status lives inside `catalog_product_entity_int` resolved via `eav_attribute.attribute_code = 'status'`. Use this script as your Phase 1 entry gate:

```bash
#!/usr/bin/env bash
set -euo pipefail

MAGENTO_COUNT=$(mysql --batch --skip-column-names -h "$MAGENTO_DB_HOST" -u "$MAGENTO_DB_USER" "$MAGENTO_DB_NAME" -e "
  SELECT COUNT(DISTINCT e.entity_id)
  FROM catalog_product_entity e
  JOIN eav_entity_type et ON et.entity_type_code = 'catalog_product'
  JOIN eav_attribute ea ON ea.entity_type_id = et.entity_type_id AND ea.attribute_code = 'status'
  JOIN catalog_product_entity_int i ON i.entity_id = e.entity_id AND i.attribute_id = ea.attribute_id AND i.store_id = 0
  WHERE i.value = 1;
")

PLATFORM_COUNT=$(psql "$PLATFORM_DB_URL" -Atc "SELECT COUNT(*) FROM products WHERE status = 'ENABLED';")

echo "Magento enabled products : $MAGENTO_COUNT"
echo "Postgres enabled products: $PLATFORM_COUNT"

if [[ "$MAGENTO_COUNT" -ne "$PLATFORM_COUNT" ]]; then
  echo "ERROR: product count mismatch — halting Phase 1 entry" >&2
  exit 1
fi

echo "PASS: counts match. Next step: spot-check 100 random SKUs including prices and special_price."
```

## Key Takeaways

1. **Never hardcode `attribute_id`**—resolve dynamically via `eav_attribute.attribute_code` every run.
2. **Build `magento_id_map` first** with unique constraints in both directions (`magento_id` and `platform_uuid`).
3. **Always run pivot extraction on a MySQL 8.4 read replica** chunked in batches of 5,000 SKUs.
4. **Parse decimal strings directly into integer `Money` values**—zero `float64` conversions anywhere.
5. **Enforce exact count parity plus random SKU spot-checks** before entering Phase 1 read-only traffic cutover.

## Frequently Asked Questions

{{< faq question="Why not use Magento's built-in CSV export instead of dynamic SQL pivot extraction?" >}}
Magento's CSV export flattens away EAV metadata relationships, hits strict batch ceilings around 5,000 rows without extensions, and never produces the persistent magento_id_map cross-reference table required by CDC and dual-write adapters. Direct read-replica SQL extraction handles hundreds of thousands of SKUs deterministically.
{{< /faq >}}

{{< faq question="Can Magento 2 run directly on PostgreSQL to avoid migrating schemas?" >}}
No. Magento 2 and Adobe Commerce have no native PostgreSQL compatibility. Attempting to run Magento core on community Postgres ports creates severe extension and upgrade failures. Keep MySQL 8.4 for legacy Magento while normalizing extracted records into PostgreSQL for the target Go microservices.
{{< /faq >}}

{{< faq question="How long must the magento_id_map table remain live?" >}}
Keep it active through the end of Phase 3 cutover because Debezium CDC translation (Part 6) and reverse dual-write sync (Part 7) depend on it continuously. After Magento is decommissioned, archive magento_id_map permanently as an audit trail rather than dropping it.
{{< /faq >}}

{{< faq question="What if two third-party extensions create ambiguous attribute codes like custom_attr_1?" >}}
Disambiguate them using eav_attribute.frontend_label, backend_type, and source_model before running the extraction batch. Record the mapping decision in documentation and the notes field so future debugging can trace exactly where legacy values originated.
{{< /faq >}}

---

*Continue to **[Part 6: Phase 1 — Strangler Fig Read-Only Cutover + CDC](/series/composable-commerce-migration/part-6-phase1-strangler-fig/)** to replace polling delta sync with continuous Debezium binlog streaming.*

[← Previous Chapter: Part 4: gRPC Internal + REST Gateway](/series/composable-commerce-migration/part-4-grpc-rest-gateway/) | [Series Hub](/series/composable-commerce-migration/) | [Next Chapter: Part 6: Phase 1 — Strangler Fig Read-Only →](/series/composable-commerce-migration/part-6-phase1-strangler-fig/)
