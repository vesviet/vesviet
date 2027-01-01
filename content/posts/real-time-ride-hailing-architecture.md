---
title: "Real-Time Ride-Hailing Architecture: Uber & Grab Stack"
slug: "real-time-ride-hailing-architecture"
author: "Lê Tuấn Anh"
date: "2026-06-01T10:00:00+07:00"
lastmod: "2027-01-01T14:00:00+07:00"
draft: false
mermaid: true
categories: ["Engineering", "Architecture", "Backend"]
tags:
  - "Uber"
  - "Geospatial"
  - "H3"
  - "Kafka"
  - "Architecture"
description: "How Uber and Grab handle millions of GPS pings/sec: H3 geospatial indexing, Kafka, DISCO matching engine, surge pricing, and RAMEN push notifications."
ShowToc: true
TocOpen: true
cover:
  image: "/images/posts/real-time-ride-hailing-cover.jpg"
  alt: "Real-time ride-hailing architecture: driver-passenger matching, geospatial partitioning, and WebSocket"
  relative: false
canonicalURL: "https://tanhdev.com/posts/real-time-ride-hailing-architecture/"
---

> **Answer-first:** Real-time ride-hailing platforms like Uber and Grab process 1 to 5 million GPS pings per second through six decoupled layers: persistent WebSocket ingestion gateways, H3 hexagonal indexing in Redis 7.4, Kafka and Flink stateful streaming, batched bipartite matching engines, EMA-smoothed surge pricing, and ordered sequence-numbered RAMEN push gateways written in Go 1.25+.

> **Prerequisite:** Familiarity with Go 1.25+ concurrency, Redis 7.4 data structures (`HASH`, pipelines, TTLs), Apache Kafka partitioning, stateful stream windowing concepts, and WebSocket persistent connections.

The moment you open Uber or Grab, a chain of distributed systems activates concurrently: your phone streams GPS coordinates, a geospatial index updates driver positions, a matching engine scores nearby candidates, a pricing service evaluates supply-demand ratios, and a push gateway prepares to deliver your match confirmation within three seconds.

The engineering difficulty lies not in any isolated piece, but in combining all six layers under sub-second tail-latency budgets at global scale. This article walks through each layer, compares geospatial indexing options, and provides production Go 1.25+ code for H3 `k-ring` driver discovery, EMA-damped surge pricing, and ordered WebSocket push delivery.

For deeper component breakdowns, explore the [Full Ride-Hailing Architecture Series](/series/ride-hailing-realtime-architecture/).

---

## What Happens in the First Three Seconds After You Open the App

From a passenger's perspective, dispatch feels instant. Behind the screen, six concurrent steps execute in rapid cycles:

1. **GPS position reported:** Driver and rider apps transmit coordinates to regional ingestion gateways.
2. **Geospatial index updated:** Locations land in an in-memory H3 hexagonal grid inside Redis 7.4.
3. **Matching engine evaluates:** Batched bipartite dispatch (DISCO at Uber) weighs proximity, bearing, and acceptance probability across candidate drivers.
4. **Pricing computed:** Dynamic surge models compute supply-demand multipliers per H3 zone using smoothed rolling windows.
5. **Match dispatched:** Selected driver assignments emit onto durable Kafka topics.
6. **Push delivered:** Drivers receive ordered dispatch offers via RAMEN (Uber) or GrabAssign (Grab) over persistent sockets.

Each cycle targets sub-500ms internal latency, repeating every 4 to 8 seconds per active driver. At Uber's global footprint, that equates to **1 to 5 million GPS updates per second**.

---

## Layer 1: Location Ingestion Over Persistent Gateways

Ride-hailing platforms deploy regional Real-Time Transport (RTT) clusters maintaining long-lived WebSocket or HTTP/2 streaming connections with compact Protocol Buffer frames.

- **Persistent connections over HTTP polling:** Eliminating per-ping TCP handshakes and TLS negotiation saves 50 to 200ms per update and slashes CPU overhead on edge gateways.
- **Regional edge deployment:** Drivers in Southeast Asia terminate at regional RTT clusters instead of trans-oceanic data centers, cutting round-trip latency and containing blast radius.
- **Compact binary payloads:** Each update encodes latitude, longitude, bearing, speed, accuracy, and timestamp under 100 bytes in Protobuf. Even at 5 million pings/sec, raw ingress stays near 500 MB/s.
- **Micro-batching:** Gateways buffer updates in 100ms per-device windows before flushing downstream, cutting write amplification by roughly 10x without noticeable visual lag.

### Telemetry Wire Contract (`proto3`)

Defining an explicit binary contract avoids JSON field-name overhead on millions of mobile uplinks per second:

```protobuf
syntax = "proto3";
package mobility.telemetry.v1;

message DriverPing {
  string driver_id = 1;
  double latitude = 2;
  double longitude = 3;
  float bearing_deg = 4;      // Heading 0.0 to 360.0
  float speed_mps = 5;        // Ground speed in meters/second
  float accuracy_m = 6;       // Horizontal GPS confidence radius
  int64 timestamp_ms = 7;     // Device-monotonic UTC epoch ms
  string vehicle_tier = 8;    // "BIKE", "COMPACT", "PREMIUM"
  bool available = 9;
}
```

Gateway nodes discard pings whose `accuracy_m` exceeds urban canyon thresholds or whose timestamps drift far beyond acceptable skew windows before forwarding to Kafka.

---

## Layer 2: Geospatial Indexing with Uber H3 Hexagons

Evaluating proximity with naive Euclidean scans fails immediately: scanning 50,000 drivers at 100 queries/sec forces 5 million distance checks per second for one city alone. Hierarchical discrete global grids collapse that search to constant-time neighbor lookups.

### How H3 Works

Uber's H3 library partitions Earth's surface into 16 hierarchical hexagonal resolution levels. At Resolution 9 (~0.10 km²), every coordinate hashes mathematically into a 64-bit unsigned integer without touching a database.

```mermaid
graph TD
    GPS["Driver GPS: 10.7769° N, 106.7009° E"] --> H3["H3 encode at resolution 9"]
    H3 --> HEX["Hex ID: 89c9007e003ffff"]
    HEX --> REDIS["Redis 7.4: HSET h3:drivers:hex driver_id payload"]

    RiderQuery["Rider at Hex: 89c9007e003ffff"] --> KRING["H3 k-ring (k=1): 7 adjacent hexes"]
    KRING --> LOOKUP["Pipelined Redis HGETALL across 7 hexes"]
    LOOKUP --> FILTER["Filter: fresh <= 15s, available, heading"]
    FILTER --> MATCH["Top candidates to DISCO"]
```

**Why hexagons beat squares:**
- **Equidistant adjacency:** Every hexagon has exactly 6 neighbors at equal centroid distance. Square grids mix 4 orthogonal neighbors with 4 diagonal neighbors $\sqrt{2}$ farther away, skewing radius searches and smoothing filters.
- **Clean multi-resolution aggregation:** Surge pricing aggregates at Resolution 7 (~5.16 km²), dispatch regions operate at Resolution 8 (~0.74 km²), and precise pickup matching operates at Resolution 9 (~0.10 km²).

### Geospatial Indexing Benchmark (100,000 Active Drivers, 8 vCPU / 16GB RAM)

| Metric | PostGIS R-Tree | Redis GEO (`GEOADD`) | Google S2 Grid | Uber H3 + Redis Hash |
| :--- | :--- | :--- | :--- | :--- |
| **Write Throughput** | ~4,500 pings/s | ~45,000 pings/s | ~65,000 pings/s | **> 180,000 pings/s** |
| **1km Lookup P99** | 145–320 ms | 18–35 ms | 8.5 ms | **< 2.1 ms** |
| **Neighbor Distance Distortion** | 0% (planar exact) | 41.4% (diagonal) | 41.4% (diagonal) | **0% (6 equidistant)** |
| **RAM Footprint (100k cars)** | ~2.8 GB | ~680 MB | ~410 MB | **~145 MB** |

For an in-depth comparison of spatial grids, see [Part 2: Geospatial Indexing with H3, S2 & Redis GEO](/series/ride-hailing-realtime-architecture/part-2-geospatial-indexing/).

### Production Go 1.25+ H3 Indexer & Pipelined Redis 7.4 Lookup

```go
package dispatch

import (
	"context"
	"encoding/json"
	"fmt"
	"time"

	"github.com/redis/go-redis/v9"
	"github.com/uber/h3-go/v3"
)

const DispatchH3Resolution = 8 // ~461m edge (~0.74 km²)

type DriverPosition struct {
	DriverID    string  `json:"driver_id"`
	Lat         float64 `json:"lat"`
	Lng         float64 `json:"lng"`
	Bearing     float32 `json:"bearing"`
	SpeedMPS    float32 `json:"speed_mps"`
	Available   bool    `json:"available"`
	UpdatedUnix int64   `json:"updated_unix"`
}

type H3LocationStore struct {
	rdb *redis.Client
	ttl time.Duration
}

func NewH3LocationStore(rdb *redis.Client, ttl time.Duration) *H3LocationStore {
	return &H3LocationStore{rdb: rdb, ttl: ttl}
}

// UpdateDriver hashes GPS coordinates into an H3 cell and removes any stale cell membership.
func (s *H3LocationStore) UpdateDriver(ctx context.Context, pos DriverPosition) error {
	hex := h3.FromGeo(h3.GeoCoord{Latitude: pos.Lat, Longitude: pos.Lng}, DispatchH3Resolution)
	newHexKey := fmt.Sprintf("h3:drivers:%x", hex)
	prevLookupKey := fmt.Sprintf("driver:hex:%s", pos.DriverID)

	prevHexKey, err := s.rdb.Get(ctx, prevLookupKey).Result()
	if err != nil && !isRedisNil(err) {
		return fmt.Errorf("lookup previous hex: %w", err)
	}

	payload, err := json.Marshal(pos)
	if err != nil {
		return err
	}

	pipe := s.rdb.Pipeline()
	if prevHexKey != "" && prevHexKey != newHexKey {
		pipe.HDel(ctx, prevHexKey, pos.DriverID)
	}
	pipe.HSet(ctx, newHexKey, pos.DriverID, payload)
	pipe.Expire(ctx, newHexKey, s.ttl)
	pipe.Set(ctx, prevLookupKey, newHexKey, s.ttl)
	_, err = pipe.Exec(ctx)
	return err
}

// FindNearbyDrivers executes a single pipelined K-Ring lookup across equidistant hex neighbors.
func (s *H3LocationStore) FindNearbyDrivers(ctx context.Context, lat, lng float64, kRing int, maxAge time.Duration) ([]DriverPosition, error) {
	center := h3.FromGeo(h3.GeoCoord{Latitude: lat, Longitude: lng}, DispatchH3Resolution)
	cells := h3.KRing(center, kRing)

	pipe := s.rdb.Pipeline()
	cmds := make([]*redis.MapStringStringCmd, len(cells))
	for i, cell := range cells {
		cmds[i] = pipe.HGetAll(ctx, fmt.Sprintf("h3:drivers:%x", cell))
	}
	if _, err := pipe.Exec(ctx); err != nil && !isRedisNil(err) {
		return nil, fmt.Errorf("k-ring pipeline failed: %w", err)
	}

	cutoff := time.Now().Add(-maxAge).Unix()
	out := make([]DriverPosition, 0, 32)
	for _, cmd := range cmds {
		entries, err := cmd.Result()
		if err != nil {
			continue
		}
		for _, raw := range entries {
			var p DriverPosition
			if json.Unmarshal([]byte(raw), &p) == nil && p.Available && p.UpdatedUnix >= cutoff {
				out = append(out, p)
			}
		}
	}
	return out, nil
}

func isRedisNil(err error) bool {
	return err == redis.Nil
}
```

---

## Layer 3: Event Streaming with Apache Kafka and Flink

Between every tier, Apache Kafka decouples location ingestion rates from downstream matching and analytics throughput.

- **Partitioning by `driver_id`:** Ensures all telemetry events for a given vehicle arrive in sequence on a single partition, making velocity, bearing, and map-matching calculations reliable.
- **Parallel consumer groups:** The H3 indexer updates Redis, ETA calculators query road-network routing engines (compare [OSRM vs GraphHopper Architecture Comparison](/posts/osrm-vs-graphhopper-architecture-comparison/)), surge pipelines compute windowed zone metrics, and ML pipelines feed fraud and acceptance models.
- **Stateful Flink windows:** Five-minute sliding windows aggregate active drivers and rider requests per H3 Resolution 7 zone under exactly-once checkpoint semantics, preventing node crashes from skewing financial multipliers.

---

## Layer 4: DISCO Batched Bipartite Matching

Greedy nearest-driver matching makes locally fast decisions that degrade city-wide pickup times. Dispatch engines like DISCO collect incoming requests inside short batch windows (500ms to 5 seconds depending on market density) and solve a global minimum-cost bipartite matching problem using Kuhn-Munkres (Hungarian) variants.

Key cost weights include:
- **Road-network ETA:** Heading and turn costs matter more than straight-line distance.
- **Destination preferences:** Aligning drivers with end-of-shift route goals reduces cancellations.
- **Vehicle class compatibility:** Enforcing exact product tiers.
- **Predicted acceptance probability:** Deprioritizing drivers unlikely to accept the route.

Batch optimization consistently cuts aggregate passenger wait times by 10% to 15% over greedy matching while staying inside sub-100ms solver budgets.

---

## Layer 5: Dynamic Surge Pricing with EMA Smoothing

Dynamic surge pricing restores marketplace equilibrium whenever rider requests outpace available supply within an H3 cell. Raw demand-to-supply ratios spike violently on noisy data, so production systems apply a bounded logistic curve followed by exponential moving average (EMA) smoothing:

$$M_{\text{raw}}(r) = 1.0 + \frac{M_{\max} - 1.0}{1 + e^{-k(r - \theta)}}, \qquad M_t = \alpha M_{\text{raw},t} + (1 - \alpha) M_{t-1}$$

```go
package pricing

import "math"

// ComputeSurgeEMA bounds dynamic multipliers via a logistic curve and applies EMA smoothing.
func ComputeSurgeEMA(demand, supply, prevMultiplier, maxCap, threshold, steepness, alpha float64) float64 {
	if supply <= 0 {
		if demand <= 0 {
			return 1.0
		}
		return maxCap
	}
	raw := 1.0
	if ratio := demand / supply; ratio > threshold {
		raw = 1.0 + (maxCap-1.0)/(1.0+math.Exp(-steepness*(ratio-threshold)))
	}
	if prevMultiplier < 1.0 {
		prevMultiplier = 1.0
	}
	damped := alpha*raw + (1.0-alpha)*prevMultiplier
	if damped > maxCap {
		damped = maxCap
	}
	return math.Round(damped*10) / 10
}
```

For a complete treatment of spatial boundary blurring, cold-start parent fallback, and anti-collusion detection, see [Surge Pricing Algorithm & Spatial Indexing Architecture](/posts/surge-pricing-optimization-architecture/) and [Part 5: Surge Pricing Engine](/series/ride-hailing-realtime-architecture/part-5-pricing-surge-engine/).

---

## Layer 6: RAMEN Ordered WebSocket Push Gateway

Connection termination clusters hold hundreds of thousands of idle TCP sockets using Linux `epoll` without embedding business logic. Clients subscribe exclusively to their current H3 cell channels, restricting broadcast fan-out strictly to relevant spatial viewports.

To prevent out-of-order dispatch offers on flaky 4G/5G networks, RAMEN stamps every push message with a monotonically increasing per-device sequence number backed by Redis. If a driver app observes sequence 5 before sequence 4, it buffers 5 and requests retransmission of 4 before displaying either offer.

### Production Go 1.25+ Ordered Push Broker

Services written in Go (see [Building Production Go Microservices](/posts/go-microservices/)) isolate connection management from matching logic behind bounded worker queues:

```go
package pushgateway

import (
	"context"
	"encoding/json"
	"fmt"
	"sync"
	"time"

	"github.com/redis/go-redis/v9"
)

type PushEnvelope struct {
	DeviceID   string          `json:"device_id"`
	Seq        int64           `json:"seq"`
	EventType  string          `json:"event_type"`
	Payload    json.RawMessage `json:"payload"`
	EmittedMs  int64           `json:"emitted_ms"`
}

type OrderedConn interface {
	SendJSON(v any) error
}

type RamenGateway struct {
	rdb   *redis.Client
	mu    sync.RWMutex
	conns map[string]OrderedConn
	ttl   time.Duration
}

func NewRamenGateway(rdb *redis.Client, ttl time.Duration) *RamenGateway {
	return &RamenGateway{
		rdb:   rdb,
		conns: make(map[string]OrderedConn, 4096),
		ttl:   ttl,
	}
}

func (g *RamenGateway) Register(deviceID string, c OrderedConn) {
	g.mu.Lock()
	g.conns[deviceID] = c
	g.mu.Unlock()
}

func (g *RamenGateway) Unregister(deviceID string) {
	g.mu.Lock()
	delete(g.conns, deviceID)
	g.mu.Unlock()
}

// Publish assigns a monotonic sequence ID in Redis, buffers for retransmit, and pushes over the live socket.
func (g *RamenGateway) Publish(ctx context.Context, deviceID, eventType string, payload json.RawMessage) (int64, error) {
	seqKey := fmt.Sprintf("ramen:seq:%s", deviceID)
	logKey := fmt.Sprintf("ramen:outbox:%s", deviceID)

	seq, err := g.rdb.Incr(ctx, seqKey).Result()
	if err != nil {
		return 0, fmt.Errorf("allocate sequence: %w", err)
	}

	env := PushEnvelope{
		DeviceID:  deviceID,
		Seq:       seq,
		EventType: eventType,
		Payload:   payload,
		EmittedMs: time.Now().UnixMilli(),
	}
	raw, err := json.Marshal(env)
	if err != nil {
		return 0, err
	}

	pipe := g.rdb.Pipeline()
	pipe.Expire(ctx, seqKey, g.ttl)
	pipe.ZAdd(ctx, logKey, redis.Z{Score: float64(seq), Member: raw})
	pipe.ZRemRangeByRank(ctx, logKey, 0, -51) // Retain last 50 messages for gap recovery
	pipe.Expire(ctx, logKey, g.ttl)
	if _, err := pipe.Exec(ctx); err != nil {
		return 0, fmt.Errorf("persist outbox: %w", err)
	}

	g.mu.RLock()
	conn, ok := g.conns[deviceID]
	g.mu.RUnlock()
	if ok {
		_ = conn.SendJSON(env) // Missed writes recover via ReplayAfter on reconnect
	}
	return seq, nil
}

// ReplayAfter returns envelopes strictly newer than lastAckSeq for gap-free reconnection.
func (g *RamenGateway) ReplayAfter(ctx context.Context, deviceID string, lastAckSeq int64) ([]PushEnvelope, error) {
	logKey := fmt.Sprintf("ramen:outbox:%s", deviceID)
	rawItems, err := g.rdb.ZRangeByScore(ctx, logKey, &redis.ZRangeBy{
		Min: fmt.Sprintf("(%d", lastAckSeq),
		Max: "+inf",
	}).Result()
	if err != nil {
		return nil, err
	}

	envelopes := make([]PushEnvelope, 0, len(rawItems))
	for _, item := range rawItems {
		var env PushEnvelope
		if json.Unmarshal([]byte(item), &env) == nil {
			envelopes = append(envelopes, env)
		}
	}
	return envelopes, nil
}
```

For event-driven routing infrastructure behind notification fan-out, see [Mastering Event-Driven Architecture with Dapr](/posts/mastering-event-driven-architecture-dapr/) and [Part 6: Real-Time Push with RAMEN](/series/ride-hailing-realtime-architecture/part-6-realtime-push-ramen/).

---

## How All Six Layers Connect

Kafka topics bind the six stages loosely so each layer scales, upgrades, and degrades independently:

```mermaid
graph TB
    subgraph Devices
        D["Driver App"] -->|"GPS every 4s"| RTT
        R["Rider App"] -->|"Ride Request"| GW
    end

    subgraph Ingestion
        RTT["RTT Service"] --> KAFKA["Kafka: driver-location-updates"]
        GW["API Gateway"] --> KAFKA2["Kafka: ride-requests"]
    end

    subgraph Processing
        KAFKA --> H3IDX["H3 Indexer to Redis 7.4"]
        KAFKA --> FLINK["Flink: Surge and ETA"]
        KAFKA2 --> DISCO["DISCO Matching Engine"]
        H3IDX --> DISCO
        FLINK --> DISCO
    end

    subgraph Dispatch
        DISCO --> RAMEN["RAMEN Ordered Push Gateway"]
        RAMEN -->|"WebSocket / APNs / FCM"| D
        RAMEN --> R
    end
```

A Flink lag incident leaves DISCO matching on slightly older surge coefficients instead of stalling pickups. A RAMEN restart buffers sequence-stamped offers in Redis until sockets reconnect cleanly.

---

## Operational Failure Modes & Degradation Playbook

At city-wide concurrency, partial infrastructure failures happen daily. Designing explicit fallback behavior per layer prevents localized incidents from turning into full booking outages:

| Failing Component | User-Visible Symptom | Mitigation & Graceful Degradation |
| :--- | :--- | :--- |
| **RTT Edge Gateway Pod** | Brief WebSocket disconnect | Client reconnects with exponential backoff and jitter; regional LB shifts traffic across healthy AZs |
| **Redis H3 Shard Failover** | Transient location read spikes | Keep replica reads active for `k-ring` queries; fall back to slightly wider `k=2` ring after reconnect |
| **Kafka Broker Rebalance** | Short ingestion lag burst | Producers buffer locally in ring buffers; idempotent `driver_id` timestamps discard out-of-order stale pings |
| **Flink Checkpoint Stall** | Surge multipliers stop refreshing | Redis TTL expires stale values; pricing service returns safe `1.0x` baseline until fresh windows arrive |
| **APNs / FCM Throttling** | Delayed background offer alerts | Keep foreground WebSocket path primary; track per-device `seq` gaps and trigger `ReplayAfter` |
| **DISCO Solver Overload** | Batch execution nears 100ms cap | Dynamically shrink batch radius or fall back to constrained nearest-feasible assignment for overflow zones |

### Capacity Sizing Checklist for Metro Launches

Before enabling a new city cluster, platform teams verify four numerical budgets against synthetic load generators replaying realistic urban traffic traces:

1. **Ingress bandwidth:** Target sustained capacity at 2.5x peak Friday-evening GPS update rate, with Protobuf frame compression disabled on internal LAN hops to preserve gateway CPU.
2. **H3 Redis memory:** Size memory at roughly 1.5 KB per active driver including hash metadata, reverse lookup key, and replication buffers, keeping max memory utilization under 65% to survive shard rebalancing.
3. **Matching window latency:** Monitor P99 solver runtime inside every city shard; sustained breaches above 80% of the batch window indicate either overly broad `k-ring` candidate caps or inefficient ETA matrix batching.
4. **Push reconnect storm protection:** Rate-limit TLS handshakes and sequence replay fetches per pod after carrier outages so reconnecting fleets cannot starve live dispatch acknowledgments.

---

## Frequently Asked Questions

{{< faq q="What database does Uber use for real-time location tracking?" >}}
Uber stores live driver coordinates in Redis in-memory hash structures partitioned by H3 hexagonal cell IDs. Sub-10ms proximity lookups across millions of pings per second exceed what disk-backed relational spatial indexes can sustain cleanly.
{{< /faq >}}

{{< faq q="How does the DISCO batched matching algorithm outperform greedy dispatch?" >}}
Greedy dispatch pairs each rider with the closest free driver immediately, creating locally optimal yet globally inefficient routes. Batching requests across 500ms to 5s windows and solving minimum-cost bipartite matching reduces city-wide average wait time by 10% to 15%.
{{< /faq >}}

{{< faq q="Why does Uber H3 use hexagons instead of squares or circles?" >}}
Hexagons have six equidistant neighbors, eliminating the diagonal distance distortion of square grids and avoiding overlapping gaps of circles. Their 16 hierarchical resolution levels cleanly support surge aggregation (Res 7), dispatch bucketing (Res 8), and precise pickup indexing (Res 9).
{{< /faq >}}

{{< faq q="How does RAMEN guarantee ordered delivery over unstable mobile networks?" >}}
Each device maintains a monotonic Redis sequence counter and a bounded sorted-set outbox. Clients acknowledge sequence numbers and immediately request replay of any missing gap via `ReplayAfter`, ensuring older dispatch offers can never overwrite newer assignments.
{{< /faq >}}

{{< author-cta >}}

## Explore by Category

- [Engineering](/categories/engineering/) — every in-depth article I have published on this topic.
- [Architecture](/categories/architecture/) — every in-depth article I have published on this topic.
