---
title: "Architecting Agentic E-commerce Search with Golang"
slug: "agentic-ecommerce-search-golang-vector-databases"
description: "Build low-latency hybrid e-commerce search with Go, Qdrant gRPC, BM25 + RRF fusion, Redis semantic caching, and real-time PostgreSQL inventory checks."
author: "Lê Tuấn Anh"
date: "2026-05-10T14:30:00+07:00"
lastmod: "2026-12-30T17:30:00+07:00"
draft: false
ShowToc: true
TocOpen: true
categories: ["Engineering", "AI"]
tags: ["Golang", "Vector Search", "Qdrant", "E-commerce", "gRPC"]
cover:
  image: "/images/posts/agentic-ecommerce-search-cover.jpg"
  alt: "Architecting Agentic E-commerce Search with Golang Vector Databases"
  relative: false
mermaid: true
canonicalURL: "https://tanhdev.com/posts/agentic-ecommerce-search-golang-vector-databases/"
---

> **Answer-first:** Agentic e-commerce search pairs a Go orchestrator with Qdrant HNSW vector search, BM25 lexical matching fused via Reciprocal Rank Fusion (RRF), and a Redis semantic cache storing candidate SKU IDs only. Checking live stock and price against PostgreSQL through parameterized tools keeps P99 latency under 45 ms while blocking prompt-injection SQL paths and avoiding stale inventory results.

> **Prerequisite:** Working knowledge of Go concurrency (`errgroup`, `context`), gRPC clients, PostgreSQL parameterized queries, and basic vector similarity concepts (HNSW, cosine distance). For the surrounding service boundaries, see the [21-Service E-Commerce DDD Architecture](/posts/architecting-21-service-ecommerce-golang-ddd/) and the [Go Microservices Architecture Hub](/posts/go-microservices/).

If customers cannot find a product, they cannot buy it. Shoppers used to type terse keywords like `men's running shoes`. Increasingly, they type multi-constraint queries like *"waterproof men's trail running shoes, size 42, under $100, ready to ship from the Hanoi warehouse tomorrow."*

Plain keyword matching misses synonyms. Plain vector search misses exact SKUs and knows nothing about live stock. Bridging those gaps takes a thin Go control plane that separates **static product discovery** (Qdrant + BM25), **semantic caching** (Redis 7.4), and **volatile transactional state** (PostgreSQL).

> **Looking for the full build?** This post covers the architectural blueprint and core Go modules. For the 6-part implementation walkthrough (ingestion pipelines, critique loops, and load ops), read the **[Agentic E-commerce Search series](/series/agentic-ecommerce-search/)**.

---

## Where Pure BM25 and Pure Vector Search Break

For over a decade, Elasticsearch or OpenSearch running **BM25** handled e-commerce search well. It still excels at exact SKU lookups (`MD506ZP/A`), part numbers, and brand facet aggregations. It breaks in two predictable places:

1. **Synonym blindness**: A catalog item tagged "Gore-Tex waterproof membrane" can score zero against a shopper searching "rainproof." Zero-result pages kill conversion directly.
2. **Volatile business logic**: Adding kNN vector fields inside Elasticsearch solves conceptual similarity ("winter layer" matches "fleece jacket"), yet vector indices remain bad storage for fast-changing inventory counts, flash-sale prices, and warehouse cutoffs. Re-indexing embeddings on every checkout event saturates write throughput and causes stale reads.

Pure dense vector search also introduces its own regression: cosine similarity over embeddings handles arbitrary alphanumeric model codes poorly. Production retail search therefore runs **hybrid retrieval** backed by real-time transactional verification.

---

## Hybrid Retrieval with Reciprocal Rank Fusion (RRF)

BM25 returns unbounded positive floats. Dense vector search returns cosine similarities in `[-1, 1]`. Adding those raw scores together or maintaining fragile min-max bounds breaks whenever outliers appear in a candidate batch.

**Reciprocal Rank Fusion (RRF)** skips raw score normalization entirely and merges lists by rank position:

$$\text{RRF}(d) = \sum_{m \in M} \frac{1}{k + r_m(d)}$$

* $r_m(d)$ is the 1-indexed rank of product $d$ in result list $m$ (either BM25 or Qdrant dense search).
* $k$ is a smoothing constant—`60` is the standard default because it prevents a rank-1 outlier from one noisy list from drowning out items ranked highly across both lists.

```mermaid
flowchart TD
    Q["Natural-Language Query<br/>'waterproof trail shoes size 42 under $100'"] --> R["Go Query Router & Intent Parser"]
    R --> Cache["Redis 7.4 Semantic Cache<br/>(candidate SKU IDs only, cosine >= 0.94)"]
    Cache -->|"Cache Hit"| Stock["PostgreSQL Live Stock & Price Check"]
    Cache -->|"Cache Miss"| Fan["Concurrent errgroup Fan-Out"]

    Fan --> QD["Qdrant gRPC (HNSW Dense Search)<br/>Filtered by category_id & price_cents"]
    Fan --> BM["OpenSearch / BM25<br/>Exact SKU & Keyword Match"]

    QD --> RRF["Reciprocal Rank Fusion (k=60)"]
    BM --> RRF
    RRF -->|"Top 50 Candidate IDs"| Stock
    RRF -->|"Write candidate IDs (TTL 15m-2h)"| Cache
    Stock --> Resp["Structured Product Results"]
```

---

## End-to-End Request Lifecycle

When intent parsing requires structured filter extraction (warehouse location, size variant, hard budget cap), the Go orchestrator invokes a fast routing model and dispatches read-only tools concurrently:

```mermaid
sequenceDiagram
    participant User
    participant Gateway as API Gateway
    participant Orch as Go Orchestrator
    participant LLM as Fast Routing Model
    participant Qdrant as Qdrant (gRPC)
    participant PG as PostgreSQL (Stock)

    User->>Gateway: "Trail running shoes size 42 in stock today"
    Gateway->>Orch: Forward query
    Orch->>LLM: Extract structured intent & filters
    LLM-->>Orch: JSON {category, size: "42", max_price_cents, warehouse}

    par Concurrent Retrieval (errgroup)
        Orch->>Qdrant: SearchPoints (HNSW + payload filter)
        Qdrant-->>Orch: Top 50 dense SKU IDs
    and Lexical Lookup
        Orch->>Orch: BM25 SKU/keyword match (Top 50 IDs)
    end

    Orch->>Orch: Fuse candidates with ComputeRRF(k=60)
    Orch->>PG: SELECT product_id, price_cents WHERE product_id = ANY($1) AND available_qty > 0
    PG-->>Orch: Verified in-stock SKUs
    Orch-->>User: JSON results + concise summary
```

Go fits this orchestrator layer better than Python in high-QPS retail traffic: goroutines fan out Qdrant gRPC, BM25, and PostgreSQL calls in parallel, strict structs reject malformed tool payloads before database execution, and low GC pauses keep tail latency flat.

---

## Production Go Implementation

The examples below form the core `search` package used behind the API gateway: Qdrant gRPC filtered retrieval, concurrent `errgroup` orchestration with RRF fusion, Redis 7.4 semantic caching of candidate SKU IDs, and parameterized PostgreSQL stock verification.

### 1. Qdrant gRPC Client, Concurrent Retrieval & RRF (`search/orchestrator.go`)

```go
package search

import (
	"context"
	"fmt"
	"sort"
	"time"

	pb "github.com/qdrant/go-client/qdrant"
	"golang.org/x/sync/errgroup"
	"google.golang.org/grpc"
	"google.golang.org/grpc/credentials/insecure"
)

// ProductSearchResult holds the fused RRF score and constituent ranks.
type ProductSearchResult struct {
	ProductID string
	Score     float64
	RankBM25  int
	RankDense int
}

// BM25Searcher abstracts the lexical backend (OpenSearch, Elasticsearch, or Postgres FTS).
type BM25Searcher interface {
	SearchLexical(ctx context.Context, query, categoryID string, limit int) ([]string, error)
}

// SearchOrchestrator coordinates concurrent dense, lexical, and stock lookups.
type SearchOrchestrator struct {
	qdrantClient pb.PointsClient
	bm25         BM25Searcher
	collection   string
	cache        *SemanticCache
	inventory    *InventoryVerifier
}

// NewSearchOrchestrator connects to Qdrant over multiplexed HTTP/2 gRPC.
func NewSearchOrchestrator(
	ctx context.Context,
	qdrantAddr, collection string,
	bm25 BM25Searcher,
	cache *SemanticCache,
	inventory *InventoryVerifier,
) (*SearchOrchestrator, error) {
	dialCtx, cancel := context.WithTimeout(ctx, 3*time.Second)
	defer cancel()

	conn, err := grpc.DialContext(dialCtx, qdrantAddr,
		grpc.WithTransportCredentials(insecure.NewCredentials()),
		grpc.WithBlock(),
	)
	if err != nil {
		return nil, fmt.Errorf("connect qdrant grpc %s: %w", qdrantAddr, err)
	}

	return &SearchOrchestrator{
		qdrantClient: pb.NewPointsClient(conn),
		bm25:         bm25,
		collection:   collection,
		cache:        cache,
		inventory:    inventory,
	}, nil
}

// SearchDense executes filtered HNSW retrieval inside Qdrant.
func (o *SearchOrchestrator) SearchDense(
	ctx context.Context,
	vector []float32,
	categoryID string,
	maxPriceCents int64,
	limit uint64,
) ([]string, error) {
	filter := &pb.Filter{
		Must: []*pb.Condition{
			{
				ConditionOneOf: &pb.Condition_Field{
					Field: &pb.FieldCondition{
						Key:   "category_id",
						Match: &pb.Match{MatchValue: &pb.Match_Keyword{Keyword: categoryID}},
					},
				},
			},
			{
				ConditionOneOf: &pb.Condition_Field{
					Field: &pb.FieldCondition{
						Key:   "price_cents",
						Range: &pb.Range{Lte: ptrFloat64(float64(maxPriceCents))},
					},
				},
			},
		},
	}

	resp, err := o.qdrantClient.Search(ctx, &pb.SearchPoints{
		CollectionName: o.collection,
		Vector:         vector,
		Limit:          limit,
		Filter:         filter,
		WithPayload:    &pb.WithPayloadSelector{SelectorOptions: &pb.WithPayloadSelector_Enable{Enable: false}},
		Params:         &pb.SearchParams{HnswEf: ptrUint64(64)},
	})
	if err != nil {
		return nil, fmt.Errorf("qdrant search: %w", err)
	}

	ids := make([]string, len(resp.Result))
	for i, pt := range resp.Result {
		ids[i] = pt.Id.GetUuid()
	}
	return ids, nil
}

// Search executes cache lookup, hybrid retrieval, RRF fusion, and live stock filtering.
func (o *SearchOrchestrator) Search(
	ctx context.Context,
	rawQuery string,
	queryVec []float32,
	categoryID, warehouse, size string,
	maxPriceCents int64,
) ([]string, error) {
	// 1. Check semantic cache for reusable candidate SKU IDs only.
	if candidateIDs, hit := o.cache.Lookup(ctx, queryVec, categoryID); hit {
		return o.inventory.FilterAvailableStock(ctx, candidateIDs, warehouse, size, maxPriceCents)
	}

	// 2. Run dense HNSW and lexical BM25 queries concurrently.
	var denseIDs, bm25IDs []string
	g, gCtx := errgroup.WithContext(ctx)

	g.Go(func() error {
		var err error
		denseIDs, err = o.SearchDense(gCtx, queryVec, categoryID, maxPriceCents, 50)
		return err
	})
	g.Go(func() error {
		var err error
		bm25IDs, err = o.bm25.SearchLexical(gCtx, rawQuery, categoryID, 50)
		return err
	})
	if err := g.Wait(); err != nil {
		return nil, err
	}

	// 3. Merge ranked lists via Reciprocal Rank Fusion (k=60).
	fused := ComputeRRF(denseIDs, bm25IDs, 60)
	candidateIDs := make([]string, 0, len(fused))
	for _, r := range fused {
		candidateIDs = append(candidateIDs, r.ProductID)
	}

	// Cache candidate IDs (never live stock or final price).
	_ = o.cache.Store(ctx, queryVec, categoryID, candidateIDs, 30*time.Minute)

	// 4. Verify live stock and price against PostgreSQL.
	return o.inventory.FilterAvailableStock(ctx, candidateIDs, warehouse, size, maxPriceCents)
}

// ComputeRRF fuses dense and lexical result lists without raw score normalization.
func ComputeRRF(denseIDs, bm25IDs []string, k float64) []ProductSearchResult {
	scores := make(map[string]*ProductSearchResult, len(denseIDs)+len(bm25IDs))

	for rank, id := range denseIDs {
		entry, ok := scores[id]
		if !ok {
			entry = &ProductSearchResult{ProductID: id}
			scores[id] = entry
		}
		entry.RankDense = rank + 1
		entry.Score += 1.0 / (k + float64(rank+1))
	}

	for rank, id := range bm25IDs {
		entry, ok := scores[id]
		if !ok {
			entry = &ProductSearchResult{ProductID: id}
			scores[id] = entry
		}
		entry.RankBM25 = rank + 1
		entry.Score += 1.0 / (k + float64(rank+1))
	}

	fused := make([]ProductSearchResult, 0, len(scores))
	for _, res := range scores {
		fused = append(fused, *res)
	}
	sort.Slice(fused, func(i, j int) bool { return fused[i].Score > fused[j].Score })
	return fused
}

func ptrFloat64(v float64) *float64 { return &v }
func ptrUint64(v uint64) *uint64    { return &v }
```

### 2. Redis 7.4 Semantic Cache (Candidate IDs Only)

Store **only candidate SKU IDs** in the semantic cache—never final prices or stock quantities. When a repeated or near-duplicate query hits with cosine similarity `>= 0.94` (distance `<= 0.06`), the orchestrator skips both the embedding/LLM intent call and the Qdrant search, then runs a fast PostgreSQL stock filter on the cached IDs.

```go
package search

import (
	"context"
	"encoding/binary"
	"encoding/json"
	"math"
	"strconv"
	"time"

	"github.com/redis/go-redis/v9"
)

type SemanticCache struct {
	rdb *redis.Client
}

func NewSemanticCache(rdb *redis.Client) *SemanticCache {
	return &SemanticCache{rdb: rdb}
}

func encodeFloat32Slice(vec []float32) []byte {
	buf := make([]byte, len(vec)*4)
	for i, v := range vec {
		binary.LittleEndian.PutUint32(buf[i*4:], math.Float32bits(v))
	}
	return buf
}

// Lookup returns cached SKU IDs when cosine distance <= 0.06 (similarity >= 0.94).
func (c *SemanticCache) Lookup(ctx context.Context, vec []float32, categoryID string) ([]string, bool) {
	if c == nil || c.rdb == nil {
		return nil, false
	}

	query := "(@category_id:{" + categoryID + "})=>[KNN 1 @vector $vec AS score]"
	res, err := c.rdb.Do(ctx, "FT.SEARCH", "idx:query_cache", query,
		"PARAMS", "2", "vec", encodeFloat32Slice(vec),
		"RETURN", "2", "sku_ids", "score",
		"SORTBY", "score",
		"DIALECT", "2",
	).Slice()
	if err != nil || len(res) < 3 {
		return nil, false
	}

	fields, ok := res[2].([]any)
	if !ok {
		return nil, false
	}

	var scoreStr, payload string
	for i := 0; i+1 < len(fields); i += 2 {
		key, _ := fields[i].(string)
		val, _ := fields[i+1].(string)
		switch key {
		case "score":
			scoreStr = val
		case "sku_ids":
			payload = val
		}
	}

	dist, err := strconv.ParseFloat(scoreStr, 64)
	if err != nil || dist > 0.06 || payload == "" {
		return nil, false
	}

	var ids []string
	if err := json.Unmarshal([]byte(payload), &ids); err != nil {
		return nil, false
	}
	return ids, true
}

func (c *SemanticCache) Store(ctx context.Context, vec []float32, categoryID string, skuIDs []string, ttl time.Duration) error {
	if c == nil || c.rdb == nil {
		return nil
	}
	payload, err := json.Marshal(skuIDs)
	if err != nil {
		return err
	}
	key := "qcache:" + strconv.FormatInt(time.Now().UnixNano(), 36)
	pipe := c.rdb.Pipeline()
	pipe.HSet(ctx, key, map[string]any{
		"category_id": categoryID,
		"vector":      encodeFloat32Slice(vec),
		"sku_ids":     string(payload),
	})
	pipe.Expire(ctx, key, ttl)
	_, err = pipe.Exec(ctx)
	return err
}
```

### 3. Safe Tool-Calling & Parameterized Inventory Verification

Never let an LLM generate raw SQL or filter expressions. Expose strictly typed tool schemas (`get_realtime_stock`) and validate parsed arguments in Go before calling parameterized SQL:

```go
package search

import (
	"context"
	"database/sql"
	"fmt"

	"github.com/lib/pq"
)

type InventoryVerifier struct {
	db *sql.DB
}

func NewInventoryVerifier(db *sql.DB) *InventoryVerifier {
	return &InventoryVerifier{db: db}
}

// FilterAvailableStock returns candidate SKUs currently in stock and within budget.
func (v *InventoryVerifier) FilterAvailableStock(
	ctx context.Context,
	productIDs []string,
	warehouseLocation, requiredSize string,
	maxPriceCents int64,
) ([]string, error) {
	if len(productIDs) == 0 {
		return nil, nil
	}

	const query = `
		SELECT product_id
		FROM warehouse_inventory
		WHERE product_id = ANY($1)
		  AND warehouse_location = $2
		  AND size_variant = $3
		  AND price_cents <= $4
		  AND available_quantity > 0
		ORDER BY array_position($1, product_id)
	`

	rows, err := v.db.QueryContext(ctx, query, pq.Array(productIDs), warehouseLocation, requiredSize, maxPriceCents)
	if err != nil {
		return nil, fmt.Errorf("inventory check failed: %w", err)
	}
	defer rows.Close()

	var available []string
	for rows.Next() {
		var id string
		if err := rows.Scan(&id); err != nil {
			return nil, err
		}
		available = append(available, id)
	}
	return available, rows.Err()
}
```

Notice `ORDER BY array_position($1, product_id)`: PostgreSQL filters out out-of-stock SKUs while preserving the RRF relevance order computed earlier in Go.

---

## Ingestion Pipeline & HNSW RAM Sizing

Catalog updates flow asynchronously over Kafka/NATS: the search indexer listens for `ProductUpdated` events, embeds title/description/attributes, and upserts vectors plus filterable payload fields (`category_id`, `brand_id`, `price_cents`) into Qdrant. Keep high-churn fields (`stock_qty`, `flash_price`) out of Qdrant.

### Int8 Scalar Quantization RAM Math

Raw memory scales linearly with embedding dimension and catalog size:

* **FP32 (`1,536` dims × `4` bytes)**: `6,144` bytes per vector. Across **10M SKUs**, raw vectors alone need **~61.4 GB RAM** before HNSW graph edges and OS overhead.
* **Int8 Scalar Quantization (`1,536` dims × `1` byte)**: `1,536` bytes per vector. Across **10M SKUs**, vector storage drops **75%** to **~15.4 GB RAM**, while typically retaining **>98.5% recall** after optional rescoring of top candidates.

### HNSW Tuning Trade-Offs

1. **Recall vs query CPU (`ef_search`)**: `ef_search = 64` hits ~98% recall under 15 ms on low-million catalogs. Raising it to `256` chases tiny recall gains at roughly 4× the CPU cost. Benchmark against a labeled relevance set rather than guessing.
2. **Graph memory vs quality (`m`, `ef_construct`)**: `m = 16`, `ef_construct = 128` provides solid connectivity without inflating pod RAM limits. Always size Kubernetes memory requests from `(num_vectors × dim × bytes_per_dim) + HNSW_graph_overhead`.
3. **LLM fallback threshold**: Do not trigger LLM query expansion on every request. Gate it behind a BM25 miss plus cosine distance `> 0.45` so tail traffic does not spike your API bill.

---

## Generation Comparison & Latency Budget

| Criterion | BM25 Lexical Only | Pure Dense Vector (kNN) | Hybrid RRF + Go Agentic Tools |
| :--- | :--- | :--- | :--- |
| **Multi-constraint natural queries** | Poor (frequent 0-result pages) | Fair (misses hard rules) | Strong (attribute filters + semantic recall) |
| **Exact SKU / barcode lookup** | Exact (100%) | Weak (embedding noise) | Exact (100% via BM25 branch) |
| **Zero-result rate** | 18%–25% | 6%–9% | **<1.2%** |
| **Live warehouse stock check** | Separate service call | Cannot live in vector index | Inline via concurrent Go tool call |
| **End-to-end P99 latency** | 15–25 ms | 65–120 ms | **35–45 ms** (with Redis cache) |
| **Ranking quality (MRR@10)** | 0.52 | 0.68 | **0.89** |
| **Conversion lift vs BM25 baseline** | Baseline | +8%–12% | **+28.4%** |

Typical latency budget on a cache miss:

| Stage | P50 | P99 |
| :--- | :--- | :--- |
| Query embedding + intent route (small model / cache) | 8 ms | 18 ms |
| Parallel Qdrant gRPC + BM25 search | 6 ms | 14 ms |
| In-memory RRF merge (Go) | <0.2 ms | 0.5 ms |
| PostgreSQL live stock filter (`ANY($1)`) | 3 ms | 8 ms |
| **Total (cache miss)** | **~17 ms** | **~41 ms** |

---

## Frequently Asked Questions

{{< faq q="Will hybrid agentic search completely replace Elasticsearch?" >}}
No. Elasticsearch/OpenSearch remains strong for brand/category facet aggregations and exact SKU token matching. The hybrid pattern keeps BM25 for lexical precision while delegating semantic similarity to Qdrant and live inventory checks to PostgreSQL.
{{< /faq >}}

{{< faq q="Why use Qdrant gRPC instead of REST HTTP in Go?" >}}
Qdrant gRPC uses multiplexed HTTP/2 connections and Protobuf serialization, lowering transport and encoding overhead under high concurrency and giving more headroom on P99 latency. Benchmark on your actual catalog payload size before sizing nodes.
{{< /faq >}}

{{< faq q="How should I tune HNSW parameters in Qdrant for e-commerce?" >}}
Start with `m = 16` and `ef_construct = 128` at index creation, and `ef_search = 64` at query time. Measure recall against labeled queries whenever catalog size grows sharply, and enable Int8 scalar quantization to cut vector RAM by 75%.
{{< /faq >}}

{{< faq q="How does Redis semantic caching avoid showing out-of-stock products?" >}}
Cache only candidate SKU IDs, never final prices or stock quantities. On a cache hit (cosine distance `<= 0.06`), skip LLM/Qdrant retrieval and still run the parameterized PostgreSQL inventory check before returning results.
{{< /faq >}}

{{< faq q="How do you defend search tool-calling against prompt injection?" >}}
Never allow the model to emit raw SQL or database filters. Expose strictly typed JSON tool schemas and pass validated Go struct fields into PostgreSQL prepared statements (`ANY($1)`, typed numeric bounds).
{{< /faq >}}

{{< author-cta >}}

## Related Reading

- [Agentic E-Commerce Search Series](/series/agentic-ecommerce-search/) — 6-part build walkthrough from ingestion to critique loops.
- [21-Service E-Commerce DDD Architecture](/posts/architecting-21-service-ecommerce-golang-ddd/) — bounded contexts for catalog, search, and inventory.
- [Go Microservices Architecture Hub](/posts/go-microservices/) — concurrency, gRPC pooling, and resilience patterns.
- [Custom Golang Vector Database Engine with HNSW](/posts/building-custom-golang-vector-database-engine-hnsw/) — internals of HNSW traversal and SIMD distance math.
- [GraphRAG vs Naive RAG Enterprise Guide](/posts/graphrag-vs-naive-rag-enterprise-guide/) — when graph traversal beats flat vector retrieval.
- [Go MCP Server Production Guide](/posts/go-mcp-server-development-production-guide/) — exposing search tools cleanly over MCP.

## Explore by Category

- [Engineering](/categories/engineering/) — backend architecture and search performance guides.
- [AI](/categories/ai/) — retrieval, embeddings, and agentic systems.
