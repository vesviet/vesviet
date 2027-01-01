---
title: "Multi-region Geo-distributed API Routing Architecture"
description: "Build multi-region API routing comparing Anycast BGP (Cloudflare) and DNS Latency Routing (Route 53), edge Workers, and cross-region data replication."
date: "2026-07-17T09:12:00+07:00"
lastmod: "2027-01-01T14:00:00+07:00"
slug: "multi-region-geo-distributed-api-routing"
canonicalURL: "https://tanhdev.com/posts/multi-region-geo-distributed-api-routing/"
ShowToc: true
TocOpen: true
author: "Lê Tuấn Anh"
draft: false
mermaid: true
tags:
  - "Architecture"
categories:
  - "Architecture"
  - "Engineering"
cover:
  image: "/images/posts/multi-region-geo-distributed-api-routing-cover.jpg"
  alt: "Multi-region Geo-distributed API Routing Architecture"
  relative: false
---

> **Answer-first:** Multi-region geo-distributed API routing combines Layer-3/4 Anycast BGP (Cloudflare) to terminate TCP and TLS handshakes in domestic edge POPs with Layer-7 DNS latency routing (AWS Route 53) and programmable edge Workers for instant origin failover. Cross-region data consistency is handled via geo-partitioning, read-local write-global replicas, or conflict-free replicated data types (CRDTs).

> **Prerequisite:** Solid grasp of DNS TTL caching, TCP/TLS handshake round trips, BGP routing basics, HTTP reverse proxies, and CAP/PACELC consistency trade-offs across distributed databases.

## Why Single-Region APIs Hit a Physics Ceiling

When an application serves users across continents from one central region such as `us-east-1`, fiber-optic propagation latency sets an unbreakable floor. A packet traveling from Ho Chi Minh City to Virginia traverses more than 15,000 kilometers across dozens of transit hops, producing a round-trip time (RTT) around 200 to 300 milliseconds.

```mermaid
flowchart LR
    CLIENT["Client in Vietnam"] -->|"1. DNS Lookup (30ms)"| DNS["DNS Resolver"]
    CLIENT -->|"2. TCP Handshake (220ms)"| US["AWS us-east-1"]
    CLIENT -->|"3. TLS Handshake (220ms)"| US
    CLIENT -->|"4. HTTP GET /api/v1/user (220ms)"| US
    US -->|"Total TTFB > 690ms"| CLIENT
```

Across DNS, TCP, TLS, and the initial HTTP payload, users wait roughly 690 milliseconds before seeing the first byte of data. During international submarine cable incidents, that latency easily triples alongside severe packet loss.

Geo-distributed API routing solves three concrete problems:

1. **Latency reduction:** Terminating TCP and TLS handshakes inside nearby edge POPs cuts initial connection overhead to single-digit milliseconds before forwarding over optimized private backbones. A regional [API gateway and traffic shield](/posts/shopee-flash-sale-architecture/) enforces authentication, rate limits, and shedding near the user.
2. **Disaster recovery and high availability:** When a cloud region suffers power loss, control-plane outages, or severed submarine links, automated failover shifts traffic toward healthy neighboring regions within seconds.
3. **Data sovereignty and compliance:** Regulations such as GDPR and national data residency laws require keeping sensitive user records inside designated legal boundaries without degrading global API responsiveness.

---

## DNS Latency Routing (Route 53) vs. Anycast IP (Cloudflare)

Routing traffic to the nearest healthy origin relies on two complementary mechanisms operating at different layers of the OSI stack.

### DNS-Based Latency Routing

DNS latency routing operates at Layer 7. When a client resolves `api.tanhdev.com`, services such as AWS Route 53 inspect the querying resolver's subnet (via EDNS Client Subnet) and return the IP address of the region exhibiting the lowest measured RTT.

- **Strengths:** Granular routing combinations (latency, weighted canary, geolocation, active health-check failover).
- **Trade-offs:** Dependent on DNS caching. Recursive ISP resolvers and client OS caches often ignore short TTLs, leaving traffic pinned to a degraded region for minutes until entries expire.

### Anycast IP Routing

Anycast operates at Layers 3 and 4 via BGP. Hundreds of edge data centers advertise the exact same IP prefix. Internet routers forward each packet along the shortest AS-path to the nearest reachable Point of Presence (POP).

- **Strengths:** Immune to DNS caching during failover (BGP withdraws unhealthy routes within seconds), domestic TCP/TLS termination, and built-in volumetric DDoS absorption across global capacity.
- **Trade-offs:** Less deterministic path control because ISP peering policies occasionally hairpin packets through neighboring countries.

```mermaid
flowchart TD
    subgraph DNS_Routing ["DNS Latency Routing (AWS Route 53)"]
        C1["Client in Vietnam"] -->|"1. Resolve api.tanhdev.com"| R1["Local DNS Resolver"]
        R1 -->|"2. Query via ECS Subnet"| R53["AWS Route 53"]
        R53 -->|"3. Return lowest-latency IP"| R1
        R1 -->|"4. Return Singapore ALB IP"| C1
        C1 -->|"5. Direct TCP/TLS over public internet"| SG["ap-southeast-1 ALB"]
    end

    subgraph Anycast_Routing ["Anycast IP Routing (Cloudflare BGP)"]
        C2["Client in Vietnam"] -->|"1. Send packet to static Anycast IP"| ISP["Vietnam ISP Gateway"]
        ISP -->|"2. BGP shortest path"| POP["Hanoi / HCMC Edge POP (2-5ms)"]
        POP -->|"3. Forward over private backbone"| ORI["Origin Cluster (Singapore)"]
    end
```

### Technical Comparison Matrix

| Dimension | Anycast IP (Cloudflare / Global Accelerator) | DNS Latency Routing (AWS Route 53) |
| :--- | :--- | :--- |
| **OSI Layer** | Layer 3 (Network) and Layer 4 (Transport) | Layer 7 (Application DNS) |
| **Core Protocol** | BGP Anycast | DNS + EDNS0 Client Subnet |
| **Advertised IP** | Single static global IP range | Region-specific IPs returned per query |
| **DNS Cache Sensitivity** | None during failover | High (governed by ISP/OS TTL caching) |
| **Failover Speed** | 1 to 3 seconds (BGP route withdrawal) | 60 seconds to hours depending on TTL |
| **TCP/TLS Termination** | Domestic edge POP (2 to 5ms) | Remote regional load balancer |
| **DDoS Dispersion** | Absorbed across global POP fleet | Concentrated on target origin IP |

### Terraform Example: AWS Route 53 Latency Records

```hcl
terraform {
  required_version = ">= 1.5.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

resource "aws_route53_zone" "main" {
  name = "tanhdev.com"
}

resource "aws_route53_record" "api_sg" {
  zone_id        = aws_route53_zone.main.zone_id
  name           = "api.tanhdev.com"
  type           = "A"
  ttl            = 60
  set_identifier = "api-singapore"

  latency_routing_policy {
    region = "ap-southeast-1"
  }

  records = ["13.228.0.1"]
}

resource "aws_route53_record" "api_hk" {
  zone_id        = aws_route53_zone.main.zone_id
  name           = "api.tanhdev.com"
  type           = "A"
  ttl            = 60
  set_identifier = "api-hongkong"

  latency_routing_policy {
    region = "ap-east-1"
  }

  records = ["18.162.0.1"]
}
```

---

## Layer-7 Dynamic Edge Routing with Cloudflare Workers

Static DNS and BGP routing cannot inspect HTTP headers, tenant affinity, or real-time upstream error spikes. Running a lightweight TypeScript router on Cloudflare Workers adds Layer-7 routing logic directly inside the nearest edge POP:

```typescript
interface RegionBackend {
  name: string;
  origin: string;
}

const REGION_MAP: Record<string, RegionBackend[]> = {
  VN: [
    { name: "ap-southeast-1", origin: "https://sg-api.tanhdev.com" },
    { name: "ap-east-1", origin: "https://hk-api.tanhdev.com" },
  ],
  EU: [{ name: "eu-central-1", origin: "https://eu-api.tanhdev.com" }],
  US: [{ name: "us-east-1", origin: "https://us-api.tanhdev.com" }],
};

export default {
  async fetch(request: Request): Promise<Response> {
    const start = Date.now();
    const url = new URL(request.url);
    const country = (request.cf?.country as string) || "US";
    const candidates = REGION_MAP[country] ?? REGION_MAP.US;

    const forwardHeaders = new Headers(request.headers);
    forwardHeaders.set("X-Edge-Pop", (request.cf?.colo as string) || "UNKNOWN");
    forwardHeaders.set("X-Client-Country", country);

    for (let i = 0; i < candidates.length; i++) {
      const target = candidates[i];
      forwardHeaders.set("X-Routed-Region", target.name);

      try {
        const res = await fetch(`${target.origin}${url.pathname}${url.search}`, {
          method: request.method,
          headers: forwardHeaders,
          body: request.method === "GET" || request.method === "HEAD" ? undefined : request.body,
          redirect: "manual",
        });

        const retryable = res.status === 502 || res.status === 503 || res.status === 504;
        if (!retryable || i === candidates.length - 1) {
          const outHeaders = new Headers(res.headers);
          outHeaders.set("Server-Timing", `edge;dur=${Date.now() - start}`);
          return new Response(res.body, { status: res.status, headers: outHeaders });
        }
      } catch {
        if (i === candidates.length - 1) {
          return new Response(JSON.stringify({ error: "All regional origins unavailable" }), {
            status: 504,
            headers: { "Content-Type": "application/json" },
          });
        }
      }
    }

    return new Response("Bad Gateway", { status: 502 });
  },
};
```

Notice a subtle production guard: only retry non-idempotent methods (`POST`, `PATCH`) on connection-refused or 502/503 responses when upstream handlers enforce idempotency keys, otherwise retries can duplicate mutations.

### Health-Aware Failover Using Edge State

Hard-coding regional fallbacks works well for coarse outages, yet short brownouts (slow database pools, elevated 5xx without full timeouts) benefit from reading health snapshots stored in a globally replicated edge store such as Cloudflare KV or Durable Objects. A background probe updates a JSON map of healthy origins every 10 to 15 seconds so Workers skip degraded regions before initiating the primary subrequest.

---

## Active Regional Latency Probing in Go

Both Route 53 DNS checks and dynamic edge routing depend on accurate, phase-level latency telemetry. The Go monitor below breaks each regional probe down into DNS lookup, TCP connect, TLS handshake, and time-to-first-byte (TTFB) using `net/http/httptrace` and exports Prometheus gauges:

```go
package healthcheck

import (
	"context"
	"crypto/tls"
	"log/slog"
	"net/http"
	"net/http/httptrace"
	"sync"
	"time"

	"github.com/prometheus/client_golang/prometheus"
	"github.com/prometheus/client_golang/prometheus/promauto"
)

var (
	regionRTT = promauto.NewGaugeVec(prometheus.GaugeOpts{
		Name: "multi_region_probe_rtt_seconds",
		Help: "Measured HTTP phase latency to each regional API endpoint.",
	}, []string{"region", "phase"})

	regionHealthy = promauto.NewGaugeVec(prometheus.GaugeOpts{
		Name: "multi_region_backend_healthy",
		Help: "Health status per region (1 healthy, 0 degraded).",
	}, []string{"region"})
)

type RegionalTarget struct {
	Region string
	URL    string
}

type ProbeMonitor struct {
	targets  []RegionalTarget
	interval time.Duration
	client   *http.Client
}

func NewProbeMonitor(targets []RegionalTarget, interval time.Duration) *ProbeMonitor {
	return &ProbeMonitor{
		targets:  targets,
		interval: interval,
		client: &http.Client{
			Timeout: 5 * time.Second,
			Transport: &http.Transport{
				TLSClientConfig:   &tls.Config{MinVersion: tls.VersionTLS13},
				MaxIdleConns:      100,
				IdleConnTimeout:   90 * time.Second,
				DisableKeepAlives: true, // Force fresh DNS/TCP/TLS timing per probe cycle
			},
		},
	}
}

func (m *ProbeMonitor) Run(ctx context.Context) {
	ticker := time.NewTicker(m.interval)
	defer ticker.Stop()

	for {
		select {
		case <-ctx.Done():
			return
		case <-ticker.C:
			var wg sync.WaitGroup
			for _, t := range m.targets {
				wg.Add(1)
				go func(target RegionalTarget) {
					defer wg.Done()
					m.probe(ctx, target)
				}(t)
			}
			wg.Wait()
		}
	}
}

func (m *ProbeMonitor) probe(ctx context.Context, target RegionalTarget) {
	var dnsStart, connStart, tlsStart, ttfbStart time.Time
	var dnsDur, connDur, tlsDur, ttfbDur time.Duration

	ct := &httptrace.ClientTrace{
		DNSStart:             func(_ httptrace.DNSStartInfo) { dnsStart = time.Now() },
		DNSDone:              func(_ httptrace.DNSDoneInfo) { dnsDur = time.Since(dnsStart) },
		ConnectStart:         func(_, _ string) { connStart = time.Now() },
		ConnectDone:          func(_, _ string, _ error) { connDur = time.Since(connStart) },
		TLSHandshakeStart:    func() { tlsStart = time.Now() },
		TLSHandshakeDone:     func(_ tls.ConnectionState, _ error) { tlsDur = time.Since(tlsStart) },
		GotFirstResponseByte: func() { ttfbDur = time.Since(ttfbStart) },
	}

	req, err := http.NewRequestWithContext(httptrace.WithClientTrace(ctx, ct), http.MethodGet, target.URL, nil)
	if err != nil {
		slog.Error("build probe request failed", "region", target.Region, "err", err)
		return
	}

	ttfbStart = time.Now()
	resp, err := m.client.Do(req)
	if err != nil || resp.StatusCode != http.StatusOK {
		regionHealthy.WithLabelValues(target.Region).Set(0)
		slog.Warn("regional endpoint unhealthy", "region", target.Region, "err", err)
		return
	}
	defer resp.Body.Close()

	regionHealthy.WithLabelValues(target.Region).Set(1)
	regionRTT.WithLabelValues(target.Region, "dns").Set(dnsDur.Seconds())
	regionRTT.WithLabelValues(target.Region, "tcp").Set(connDur.Seconds())
	regionRTT.WithLabelValues(target.Region, "tls").Set(tlsDur.Seconds())
	regionRTT.WithLabelValues(target.Region, "ttfb").Set(ttfbDur.Seconds())
}
```

Setting `DisableKeepAlives: true` on the synthetic probe transport ensures every tick measures real connection setup latency (DNS + TCP + TLS) rather than hiding network degradation behind a reused idle socket.

---

## Cross-Region Data Replication Trade-Offs

Routing packets quickly solves only the transport hop. Synchronizing mutable state across oceans forces explicit CAP and PACELC decisions.

```mermaid
flowchart TD
    ROOT["Multi-Region Data Strategy"] --> GP["Geo-Partitioning (Home Region)"]
    ROOT --> RL["Read-Local / Write-Global"]
    ROOT --> CRDT["Active-Active with CRDTs"]

    GP --> GP_PRO["Low RTT + Strong ACID locally<br/>Satisfies data residency"]
    RL --> RL_PRO["Fast global reads<br/>Single writer simplifies integrity"]
    CRDT --> CRDT_PRO["Zero-lock multi-region writes<br/>Eventual convergence"]
```

### Geo-Partitioning (Data Locality)

Assign each customer a fixed home region (for example, `ap-southeast-1` for users registered in Vietnam). Both reads and writes execute locally with ACID guarantees and low latency, while asynchronous replication feeds backups and analytics warehouses. This maps cleanly onto geographic [database sharding](/series/high-concurrency-systems/database-sharding-read-write-splitting/).

### Read-Local, Write-Global

Keep a single primary writer in one hub region with read replicas distributed worldwide. Reads execute locally at low latency, while writes traverse the backbone to the primary. Applications must tolerate replication lag and avoid read-after-write hazards by pinning critical sessions briefly to the primary after updates.

### Synchronous vs. Asynchronous Replication

- **Synchronous replication** waits for quorum acknowledgment across regions before confirming writes, guaranteeing strong durability at the cost of cross-ocean RTT and higher vulnerability to WAN partitions.
- **Asynchronous replication** commits locally and ships binlogs in the background, keeping write latency low while introducing potential data loss (non-zero RPO) or write conflicts during failover.

### Conflict-Free Replicated Data Types (CRDTs)

True active-active writes without distributed locks rely on mathematical structures (PN-Counters, LWW-Element-Sets) whose merge functions are commutative, associative, and idempotent. Redis Enterprise Active-Active uses CRDTs for low-latency global caches, shopping carts, and counters where automatic convergence fits domain invariants.

---

## Case Study: Vietnam to AWS Singapore (`ap-southeast-1`)

For engineering teams serving Vietnam, AWS Singapore (`ap-southeast-1`) remains the primary origin hub. Under healthy fiber conditions across Viettel, VNPT, and FPT:

- **Ho Chi Minh City to Singapore:** 28ms to 35ms RTT.
- **Hanoi to Singapore:** 38ms to 48ms RTT.

However, regional submarine cable systems (APG, AAG, IA) experience periodic cuts. When public transit routes saturate or detour through Hong Kong or Japan, direct RTT from Vietnam to Singapore climbs to 120ms to 250ms with 5% to 15% packet loss.

Combining domestic Anycast edge POPs (Hanoi and Ho Chi Minh City) with private backbone forwarding eliminates the worst penalty:

1. **Local TCP/TLS termination (2ms to 5ms):** Clients complete multi-RTT handshakes domestically rather than across congested international subsea paths.
2. **Private backbone transit:** Once terminated at the edge POP, persistent multiplexed connections carry requests to `ap-southeast-1` over dedicated carrier routes that sidestep public internet congestion and maintain predictable tail latency.

### Representative End-to-End Latency Budgets (Client in Ho Chi Minh City)

| Routing Pattern | Normal Conditions (TTFB) | Subsea Cable Fault (TTFB) | Failover Time |
| :--- | :--- | :--- | :--- |
| **Direct to `us-east-1` (Single Region)** | 650ms to 750ms | 1,400ms to 2,200ms | Manual DNS cutover |
| **Route 53 DNS directly to `ap-southeast-1`** | 95ms to 130ms | 450ms to 800ms | 60s+ (ISP TTL dependent) |
| **Anycast Edge POP + Private Backbone to `ap-southeast-1`** | 42ms to 65ms | 60ms to 95ms | 1s to 3s (BGP + Worker retry) |

### Production Failover Rollout Checklist

- Keep Route 53 TTLs at `60` seconds or lower while remembering some recursive resolvers cache longer anyway.
- Test regional failover quarterly with synthetic traffic so DNS health checks, Worker fallback branches, and read-replica promotion scripts stay exercised.
- Require idempotency keys on mutating API routes before allowing automated edge retries.
- Track cross-region data egress monthly; replicating hot write logs across three continents often dominates total cloud bill growth.
- Combine regional routing with federated workload identity using [SPIFFE/SPIRE zero-trust service mesh security](/posts/zero-trust-service-mesh-security-spiffe-spire-istio-golang/) so mTLS certificates verify reliably across trust domains.

---

## Frequently Asked Questions

{{< faq q="How does Anycast IP outperform DNS Latency Routing during outages?" >}}
Anycast advertises a single IP prefix from hundreds of edge POPs over BGP. When an edge node fails, routers withdraw its route and shift traffic to the next closest POP in 1 to 3 seconds with zero dependency on DNS caching. DNS latency routing depends on ISP and OS TTL caches, which can pin users to a dead region for minutes.
{{< /faq >}}

{{< faq q="How do you resolve write conflicts in multi-region active-active databases?" >}}
Pick one of three models based on domain rules: pin each tenant to a single Home Region (geo-partitioning) so writes stay single-writer, forward non-local writes to a global primary (read-local/write-global), or use CRDT data structures that merge concurrent updates mathematically without distributed locks.
{{< /faq >}}

{{< faq q="What is the best strategy for Vietnam-to-Singapore submarine cable faults?" >}}
Terminate TCP and TLS handshakes at domestic Anycast edge POPs in Hanoi or Ho Chi Minh City in 2 to 5ms, then forward origin traffic over a cloud or CDN private backbone to `ap-southeast-1`. This keeps connection setup immune to international cable packet loss.
{{< /faq >}}

{{< faq q="Should Cloudflare Workers retry POST requests automatically during origin failover?" >}}
Only retry mutating HTTP methods (`POST`, `PATCH`, `DELETE`) when the origin endpoint enforces idempotency keys or when you know the request failed before reaching the application (such as TCP connect errors). Blind retries on 504 timeouts can duplicate orders or payments.
{{< /faq >}}

{{< faq q="When is multi-region infrastructure worth the 2x to 3x cost overhead?" >}}
Invest in multi-region deployment when users span multiple continents with sub-100ms latency SLOs, legal compliance mandates regional data residency, or one hour of regional downtime costs more than a year of redundant infrastructure and cross-region transfer fees.
{{< /faq >}}

## Related Reading

- [Go Microservices Production Guide](/posts/go-microservices/) for the service topology routed across regions.
- [Zero-Trust Service Mesh Security with SPIFFE/SPIRE](/posts/zero-trust-service-mesh-security-spiffe-spire-istio-golang/) for federated mTLS across regional clusters.
- [MySQL Scaling, Sharding, and TiDB Architecture](/posts/mysql-scaling-sharding-tidb-architecture/) for the distributed data layer behind multi-region APIs.
- [Serverless E-Commerce with Cloudflare Workers & D1](/posts/serverless-ecommerce-cloudflare-d1/) for edge-native data placement.

## Explore by Category

- [Architecture](/categories/architecture/) — every in-depth article published on this topic.
- [Engineering](/categories/engineering/) — every in-depth article published on this topic.
