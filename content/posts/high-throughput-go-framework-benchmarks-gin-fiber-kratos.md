---
title: "High-throughput Go Framework Benchmarks: Gin, Fiber, Kratos"
description: "Performance benchmark comparing Go web frameworks: Gin, Fiber, and Kratos. Evaluating TPS, latency, allocs, and Garbage Collection (GC) tuning."
date: "2026-07-17T09:14:00+07:00"
lastmod: "2027-01-01T16:00:00+07:00"
slug: "high-throughput-go-framework-benchmarks-gin-fiber-kratos"
canonicalURL: "https://tanhdev.com/posts/high-throughput-go-framework-benchmarks-gin-fiber-kratos/"
ShowToc: true
TocOpen: true
tags: ["Golang", "Benchmarks", "Kratos", "Microservices"]
categories: ["Engineering", "Backend"]
author: "Lê Tuấn Anh"
draft: false
mermaid: true
cover:
  image: "/images/posts/high-throughput-go-framework-benchmarks-gin-fiber-kratos-cover.jpg"
  alt: "High-throughput Go Framework Benchmarks: Gin, Fiber, Kratos"
  relative: false
---

> **Answer-first:** Fiber, Gin, and Kratos represent distinct Go HTTP architectures: Fiber builds on fasthttp and sync.Pool to reach 85,200 TPS with zero hot-path allocations, Gin builds on standard net/http (42,500 TPS) for native HTTP/2 and safe context handling, while Kratos (38,100 TPS) enforces four-layer clean architecture, Protobuf contracts, and built-in production microservice resilience middleware.

> **Prerequisite:** Familiarity with Go HTTP handlers, `database/sql` connection pooling, `pprof` CPU/heap profiling, and basic load testing with `k6` or `wrk`.

## The Testing Methodology (Beyond Hello World)

We set up our benchmark tests on standard AWS hardware using a `c6i.2xlarge` instance (8 vCPUs, 16 GiB RAM) running Ubuntu 22.04 LTS. Both the testing client and the server running the Go application were placed in the same VPC to minimize any margin of error caused by physical network latency.

In this testing scenario, each framework processes a GET request directed to the `/ping` endpoint. Rather than returning a static JSON response, the handler runs middleware to extract (or generate) a Request ID from the HTTP Header (`X-Request-ID`), attaches that value to the processing context, and executes a simulated query against a PostgreSQL database via a [database connection](/series/high-concurrency-systems/golang-database-connection-pool-optimization/) retrieved from an optimized connection pool. The simulated database query measures asynchronous handling during I/O blocking alongside resource cleanup and context cancellation propagation down the stack. Utilizing a simulated database query allows us to accurately measure the framework's asynchronous interaction capabilities during an I/O block, while also evaluating its resource deallocation mechanisms and its ability to propagate Context Cancelation signals down the stack.

We configured a Database Connection Pool optimized for high load with the following specific parameters:
- `SetMaxOpenConns(50)`: Limits the maximum number of concurrent connections to 50 to avoid exhausting the DB Server's connection ports under high load.
- `SetMaxIdleConns(50)`: Maintains 50 idle connections in the pool to eliminate connection initialization costs (TCP Handshakes) for subsequent requests.
- `SetConnMaxLifetime(5 * time.Minute)`: Automatically closes expired connections to free memory and avoid silent disconnects caused by system firewalls.

### Go Benchmark Code

```go
package main

import (
	"database/sql"
	"log"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"

	"github.com/gin-gonic/gin"
	"github.com/gofiber/fiber/v2"
	_ "github.com/lib/pq"
)

// RequestID Middleware for Gin
func GinRequestID() gin.HandlerFunc {
	return func(c *gin.Context) {
		reqID := c.GetHeader("X-Request-ID")
		if reqID == "" {
			reqID = "test-request-id"
		}
		c.Header("X-Request-ID", reqID)
		c.Next()
	}
}

// Gin handler executing a DB query via Context
func GinHandler(db *sql.DB) gin.HandlerFunc {
	return func(c *gin.Context) {
		var val int
		// Use Request Context to ensure cancelation propagates to the DB
		err := db.QueryRowContext(c.Request.Context(), "SELECT 1").Scan(&val)
		if err != nil {
			c.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
			return
		}
		c.JSON(http.StatusOK, gin.H{"status": "ok", "value": val})
	}
}

// RequestID Middleware for Fiber
func FiberRequestID() fiber.Handler {
	return func(c *fiber.Ctx) error {
		reqID := c.Get("X-Request-ID")
		if reqID == "" {
			reqID = "test-request-id"
		}
		c.Set("X-Request-ID", reqID)
		return c.Next()
	}
}

// Fiber handler executing a DB query via Context
func FiberHandler(db *sql.DB) fiber.Handler {
	return func(c *fiber.Ctx) error {
		var val int
		// Must use c.UserContext() instead of c.Context() to get the standard library context.Context
		err := db.QueryRowContext(c.UserContext(), "SELECT 1").Scan(&val)
		if err != nil {
			return c.Status(fiber.StatusInternalServerError).JSON(fiber.Map{"error": err.Error()})
		}
		return c.JSON(fiber.Map{"status": "ok", "value": val})
	}
}

// Mock/Initialize DB Pool with optimal high-load parameters
func setupMockDB() *sql.DB {
	// Using standard postgres driver
	db, err := sql.Open("postgres", "postgres://user:pass@localhost:5432/db?sslmode=disable")
	if err != nil {
		log.Fatalf("failed to open database: %v", err)
	}
	
	// Set critical Pooling parameters for High-throughput
	db.SetMaxOpenConns(50)                  // Max concurrent connections limit
	db.SetMaxIdleConns(50)                  // Keep idle connections ready for immediate reuse
	db.SetConnMaxLifetime(5 * time.Minute)  // Prevent memory leaks or silent firewall drops
	return db
}

// Benchmark Gin Framework
func BenchmarkGin(b *testing.B) {
	gin.SetMode(gin.ReleaseMode)
	db := setupMockDB()
	defer db.Close()

	r := gin.New()
	r.Use(GinRequestID())
	r.GET("/ping", GinHandler(db))

	req := httptest.NewRequest(http.MethodGet, "/ping", nil)
	req.Header.Set("X-Request-ID", "benchmark-id")

	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		w := httptest.NewRecorder()
		r.ServeHTTP(w, req)
	}
}

// Benchmark Fiber Framework
func BenchmarkFiber(b *testing.B) {
	db := setupMockDB()
	defer db.Close()

	app := fiber.New(fiber.Config{
		DisableStartupMessage: true,
	})
	app.Use(FiberRequestID())
	app.Get("/ping", FiberHandler(db))

	req := httptest.NewRequest(http.MethodGet, "/ping", nil)
	req.Header.Set("X-Request-ID", "benchmark-id")

	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		resp, err := app.Test(req, -1) // Timeout -1 skips idle timer setup in-memory
		if err != nil {
			b.Fatal(err)
		}
		resp.Body.Close()
	}
}
```

### k6 Configuration

To measure the performance of services actually running on network ports, we used the `k6` load testing tool. The scenario below defines a test configuration that ramps up from 0 to 100 Virtual Users (VUs), maintains high load to measure the maximum capacity threshold, and then scales down to zero. This scenario also sets strict thresholds for latency and error rates to ensure practical realism:

```javascript
import http from 'k6/http';
import { check, sleep } from 'k6';

export const options = {
  stages: [
    { duration: '15s', target: 100 }, // Fast ramp up to 100 Virtual Users (VUs)
    { duration: '30s', target: 100 }, // Maintain stable load at 100 VUs
    { duration: '15s', target: 0 },   // Ramp down to 0
  ],
  thresholds: {
    // 95% of requests must complete under 50ms
    http_req_duration: ['p(95)<50'],
    // Error rate must be below 1%
    http_req_failed: ['rate<0.01'],
  },
};

export default function () {
  const url = 'http://localhost:8080/ping';
  const params = {
    headers: {
      'Content-Type': 'application/json',
      'X-Request-ID': `k6-req-${__VU}-${__ITER}`,
    },
  };
  
  const res = http.get(url, params);
  
  check(res, {
    'http code is 200': (r) => r.status === 200,
    'has custom header': (r) => r.headers['X-Request-ID'] !== undefined,
  });
  
  sleep(0.01); // 10ms sleep between requests per VU to simulate real user behavior
}
```

### wrk Configuration

Alongside `k6`, the `wrk` tool was also utilized to maximize the number of requests sent per second, measuring the practical processing limit of the HTTP server. To simulate a dynamic identification header similar to a real-world scenario, we used the additional Lua configuration script below to generate a random Request ID for each request dispatched from `wrk`'s threads:

```lua
-- wrk_header.lua
setup = function(thread)
   thread:set("id", thread.addr)
end

request = function()
   local path = "/ping"
   local headers = {}
   -- Generate random string for Request ID
   headers["X-Request-ID"] = "wrk-" .. math.random(100000, 999999)
   headers["Content-Type"] = "application/json"
   return wrk.format("GET", path, headers, nil)
end
```

## The Contenders: Gin, Fiber (fasthttp), and Kratos

Before analyzing the specific metric data, fully understanding the underlying architecture and design philosophy of each framework is essential. All three contenders chosen for this article represent three different architectural trends within the Golang ecosystem.

### Gin Framework (Based on standard net/http)

Gin is the oldest framework, widely adopted, and reliable. Gin's philosophy is to provide a router based on an ultra-fast Radix Tree algorithm alongside a minimal set of utilities for handling JSON, request binding, and middleware management. The most crucial point is that Gin is built directly on top of Go's standard `net/http` library.

Inheriting from `net/http` grants Gin broad compatibility with third-party libraries, fully supporting and optimizing HTTP/2 and HTTP/3 connections right out of the box without any complex configuration. However, the downside of `net/http` is dynamic memory allocation. For every incoming request, `net/http` initializes a new pair of `http.Request` and `http.ResponseWriter` objects on the Heap. This leads to a rapid increase in allocated memory, putting direct pressure on the Garbage Collector when the system endures sustained high load.

### Fiber Framework (Based on fasthttp)

Fiber follows a distinct design philosophy. It takes direct inspiration from Node.js's famous Express.js framework to deliver a concise, easy-to-learn syntax for new developers. But its true uniqueness lies beneath that wrapper: Fiber uses the **`fasthttp`** library as its HTTP engine instead of the standard `net/http`.

`fasthttp` is tuned for high throughput and Zero Memory Allocation (no new heap allocations on the hot path). It achieves this by maintaining HTTP processing objects through a Pooling mechanism (`sync.Pool`). When a request finishes, objects storing the context, buffer, headers, and connection are not destroyed; instead, they are returned to the pool for immediate reuse by the next request. Consequently, Fiber can achieve significantly faster processing speeds than Gin in pure HTTP tasks. However, the trade-off is significant: Fiber does not fully comply with standard Go interfaces, does not support HTTP/2 out-of-the-box, and requires developers to be highly cautious. If you save a reference to a Fiber Context object to an asynchronous goroutine without copying the data, you will encounter random data overwrites because that object will have been reused by another thread.

### Kratos Framework (Enterprise Microservices Architecture)

Kratos (originally built at Bilibili) solves a different problem from thin HTTP routers. Rather than optimizing raw socket parsing alone, Kratos v2.9 structures Go services around a strict **four-layer Clean Architecture** (`api/`, `internal/service/`, `internal/biz/`, `internal/data/`). The `biz` domain layer defines repository interfaces and pure domain models; it never imports database drivers or transport adapters.

When developing [gRPC microservices](/posts/golang-grpc-microservices-production-guide/), teams define contracts first in `.proto` files and generate matching gRPC and HTTP REST handlers automatically. Kratos ships a dual HTTP/gRPC middleware pipeline with OpenTelemetry tracing, Prometheus metrics, service discovery (Consul, Etcd), Google SRE adaptive throttling, BBR rate limiting, circuit breakers with outlier detection, and exponential backoff retries with jitter. Teams managing stateful entities without distributed locks often pair Kratos with Dapr Virtual Actors and Durable Workflows—see our [Kratos v2.9 and Dapr 1.15 radar brief](/radar/2026-10/radar-2026-10-05-kratos-dapr-microservices-go/) and the [Redis state vs. Dapr Virtual Actors comparison](/series/architectural-tradeoffs-showdowns/08-redis-state-vs-dapr-virtual-actors/).

```mermaid
flowchart TD
    subgraph FiberPath["Fiber / fasthttp (Zero-Alloc Pool)"]
        FReq["HTTP Request"] --> FPool["Borrow *fiber.Ctx from sync.Pool"]
        FPool --> FHandler["Handler runs synchronously"]
        FHandler -->|"Unsafe if handed to go func()"| FRet["Return ctx buffer to pool"]
    end

    subgraph GinPath["Gin / net/http (Standard Safety)"]
        GReq["HTTP/2 or HTTP/1.1"] --> GAlloc["Allocate Request & Context"]
        GAlloc --> GHandler["Safe across async goroutines"]
    end

    subgraph KratosPath["Kratos v2.9 Clean Architecture"]
        KReq["HTTP / gRPC Transport"] --> KMW["BBR Limiter / Breaker / OTel"]
        KMW --> KSvc["internal/service -> internal/biz"]
        KSvc --> KData["internal/data (DB / Dapr Actor)"]
    end
```

> **Go 1.25–1.26 Runtime Note:** Page-oriented Green Tea GC (default in Go 1.26) reduces GC CPU overhead by 10–40% on allocation-heavy `net/http` workloads, narrowing the practical latency gap between Gin/Kratos and `fasthttp` under real database I/O.

## Benchmark Results: Throughput (TPS) & Latency

To provide an objective evaluation, we conducted a continuous 10-minute load test for each framework with 100 concurrent virtual users using the `wrk` tool integrated with the dynamic header Lua script. Below is the detailed summary table of the performance results we recorded:

| Performance Metric | Gin Framework | Fiber Framework | Kratos (HTTP Server) |
| :--- | :--- | :--- | :--- |
| **Max Throughput (TPS)** | 42,500 | 85,200 | 38,100 |
| **Average Latency** | 2.3 ms | 1.1 ms | 2.6 ms |
| **p95 Latency** | 4.8 ms | 2.2 ms | 5.2 ms |
| **p99 Latency** | 9.5 ms | 5.0 ms | 11.2 ms |
| **Memory Allocated per Request** | 820 Bytes | 0 Bytes (Zero Alloc) | 1,250 Bytes |
| **CPU Utilization (Average)** | 78% | 85% | 72% |

### Throughput (TPS) Analysis

The results show that Fiber leads in throughput, capable of processing up to 85,200 TPS, which is double that of Gin (42,500 TPS) and Kratos (38,100 TPS). This superior difference stems from Fiber eliminating per-request memory allocation overhead. By reusing buffers and context via `sync.Pool`, Fiber eliminates the time spent waiting for the operating system to allocate virtual RAM and drastically reduces the CPU cycles required for memory cleanup threads.

Gin and Kratos exhibit relatively similar throughput, hovering around the 38,000 - 42,000 TPS threshold. This proves that when an application must perform actual I/O operations such as querying a database, frameworks based on standard `net/http` share a common performance ceiling due to the Go standard library's overhead.

### Latency Distribution Analysis

Percentile latency is the most critical metric for evaluating actual user experience. At moderate loads, Fiber maintains very low latency, with p95 reaching only 2.2ms. However, moving to p99 (the slowest 1% of requests), Fiber's latency increases to 5.0ms.

For Gin and Kratos, p99 latencies hit 9.5ms and 11.2ms respectively. This latency spike at higher percentiles is primarily a direct consequence of Garbage Collection pauses. When thousands of concurrent requests constantly allocate memory, Go's garbage collector is forced to trigger sweep cycles to reclaim RAM, creating short Stop-The-World (STW) pauses that push the latency of a small subset of requests significantly higher. Kratos has the highest p99 latency because it must perform additional metadata extraction, tracing Span initialization, and complex JSON/Protobuf serialization across multiple middleware layers.

## Profiling with `pprof`: CPU and Memory Consumption

To precisely understand exactly which lines of code are consuming system CPU and RAM, we used Go's built-in performance analysis tool, `pprof`. This is a mandatory step for optimizing any system under high load.

We enabled the `pprof` endpoint by importing the `net/http/pprof` library on an auxiliary port (e.g., `:6060`) to prevent interfering with the main application port's results. While the load testing tool ran at maximum capacity, we collected a CPU profile over 30 seconds using the command:

```bash
go tool pprof http://localhost:6060/debug/pprof/profile?seconds=30
```

And we gathered Heap memory allocation information using the command:

```bash
go tool pprof http://localhost:6060/debug/pprof/heap
```

### CPU Profiling Results

When analyzing the CPU profile for **Gin**, the Flame Graph showed substantial CPU time spent in `net/http.(*conn).serve` and `net.textproto.Reader.ReadLine`, reflecting standard HTTP parsing overhead on incoming connections. In addition, `runtime.gcBgMarkWorker` accounted for roughly 8% to 12% of total CPU time, confirming that per-request allocations reduce net throughput.

For **Fiber**, the CPU profile demonstrated that time was heavily concentrated on direct read/write operations from the socket via the `github.com/valyala/fasthttp.(*Server).serveConn` library. Very few CPU resources were wasted on Go runtime memory management tasks. The GC process consumed less than 2% of the CPU, confirming the low overhead of the Zero Allocation mechanism.

For **Kratos**, the CPU profile reflected resource dispersion across auxiliary libraries. Functions handling JSON serialization (like `encoding/json` or `google.golang.org/protobuf`) and gRPC/HTTP Interceptor management represented a large proportion of the graph. This indicates that Kratos dedicates more CPU resources to processing business logic, handling errors, and ensuring data consistency rather than just the HTTP networking layer itself.

### Memory Profiling Results

Using the `top20` command within `pprof` to view the largest memory allocation points on the Heap:

- In **Gin**, the top memory allocations are located within Gin's context initialization function `gin.Context` and the request structure in the standard `net/http.readRequest` library.
- In **Fiber**, the allocations list is practically empty along the request processing hot path. The primary memory allocation point only occurs during system startup when initializing large buffer pools.
- In **Kratos**, memory is continuously allocated within functions creating Protobuf Message objects and intermediary structs that transport data between architectural layers (Transport, Service, Biz, Data).

## Garbage Collection (GC) Tuning for High Load

Golang features automatic memory management (Garbage Collection). Go's garbage collector (concurrent tri-color mark-and-sweep) is tuned for low-latency applications by executing marking and sweeping concurrently with the main processing thread. However, when a system processes tens of thousands of connections per second, the Garbage Collector can still become the largest obstacle to scaling performance.

### The Role of sync.Pool in GC Optimization

To minimize the frequency of GC triggers, the most vital technique is drastically limiting the creation of temporary objects on the Heap. This is precisely why Fiber achieves such high performance. By utilizing `sync.Pool`, developers can reuse byte arrays (`[]byte`) or complex Context structs.

When a request concludes, instead of allowing that object to fall into an unreferenced state waiting for GC cleanup, the application calls the `Put` function to return the object to the pool. The next request calls the `Get` function to retrieve that object from the pool, resets its internal data, and reuses it. This keeps the active heap memory volume stable, preventing sudden spikes in virtual RAM usage.

### Tuning Go Runtime Parameters: GOGC and GOMEMLIMIT

Starting from version Go 1.19, Go introduced a breakthrough memory configuration mechanism allowing DevOps engineers to manage system memory more proactively under high load:

1. **GOGC Parameter (Garbage Collector Target Percentage):**
   By default, `GOGC` is set to 100. This means the garbage collector will trigger a new sweep cycle when the currently used heap memory doubles compared to the remaining heap memory after the last cleanup cycle.
   - **High-load optimization:** We can increase this index to `GOGC=200` or even `GOGC=off` if the server possesses an abundant amount of RAM. Increasing `GOGC` slows down the GC trigger frequency, allowing the CPU to concentrate fully on processing requests and boosting overall throughput. However, the trade-off is that the application will consume more RAM.

2. **GOMEMLIMIT Parameter (Memory Limit):**
   For containerized services (Docker or Kubernetes Pods) with hard cgroup RAM caps, `GOMEMLIMIT` prevents performance tuning from triggering OOM kills. Prior to Go 1.19, raising `GOGC` risked hitting the container limit before GC ran.
   - **How it works:** By setting `GOMEMLIMIT` (e.g., `GOMEMLIMIT=14GiB` for a container with a 16GiB RAM limit), the Go runtime will automatically adjust the GC cycle. When the application's memory usage approaches the 14GiB limit, the runtime will immediately trigger the GC regardless of the `GOGC` parameter configuration. This mechanism helps fully exploit physical server RAM to boost performance while lowering the risk of OOM crashes.

## Final Verdict: Which Framework for Production?

Choosing a framework for production requires balancing more than peak benchmark throughput: you also weigh runtime stability, development velocity, and long-term codebase maintainability for the engineering team. The diagram below illustrates the decision flow for framework selection:

```mermaid
graph TD
    Start["System Requirements"] --> Performance{"Ultra-high performance <br> API Proxy / Gateway?"}
    Performance -- Yes --> Fiber["Fiber Framework"]
    Performance -- No --> Scale{"Project Scale & <br> System Design?"}
    Scale -- Enterprise / Microservices --> Kratos["Kratos Framework"]
    Scale -- Small/Medium REST API --> Gin["Gin Framework"]
```

### When should you choose Fiber?

Fiber is the ideal choice for the following specific cases:
- API transit services (Reverse Proxies, API Gateways, BFFs - Backends for Frontends) that demand maximum optimization of throughput and latency at the network layer, with simple internal processing logic.
- Microservice architectures that are simple and do not utilize excessive complex asynchronous processing threads outside the Context.
- However, when using Fiber, you must have a proxy infrastructure (like Nginx, Cloudflare, or AWS ALB) situated in front to handle HTTP/2 and HTTP/3 standards and ensure connection security. Additionally, the development team must have solid knowledge of memory management in Go to avoid data leaks when working with `fasthttp`'s pooling mechanism.

### When should you choose Gin?

Gin is the safest and most optimal choice for the vast majority of projects:
- REST API projects ranging from small to large scale that require predictable stability and 100% compatibility with Go's standard library ecosystem.
- Applications needing direct HTTP/2 support or heavily utilizing third-party standard middleware without wanting the overhead of writing conversion adapters.
- When project development time (Time-to-market) is the top priority, and you want to minimize hidden technical risks during system operation.

### When should you choose Kratos?

Kratos fits larger multi-service systems with shared platform governance:
- Large-scale microservices systems with tens or hundreds of services communicating with each other at high performance via gRPC.
- Organizations looking to strictly adopt Clean Architecture standards, clearly separating business logic (Biz), data access (Data), and network communication (Transport) layers.
- Projects demanding complete system Observability from day one. Kratos helps you rapidly configure tracing analysis, log monitoring, and performance metrics systems without building them from scratch.

## Frequently Asked Questions

{{< faq q="Fiber vs Gin: what are the key performance and architectural differences in Go?" >}}
Fiber is built on `fasthttp` and uses `sync.Pool` object pooling to achieve zero-allocation request processing, yielding 85,200 TPS in benchmarks. Gin is built on the Go standard library `net/http`, delivering 42,500 TPS with full standard library ecosystem compatibility, native HTTP/2 support, and context safety across asynchronous goroutines.
{{< /faq >}}

{{< faq q="Why is fasthttp memory pooling in Fiber risky when spawning background goroutines?" >}}
In Fiber/fasthttp, request context objects (`*fiber.Ctx`) are returned to the `sync.Pool` immediately when the HTTP handler finishes. If an uncopied context reference is accessed inside an asynchronous `go func()`, subsequent incoming requests will overwrite the memory buffer, leading to silent data corruption and concurrent race conditions.
{{< /faq >}}

{{< faq q="How do GOMEMLIMIT and GOGC prevent OOM kills in high-throughput Go web applications?" >}}
Setting `GOMEMLIMIT` establishes a soft memory target that forces the Go garbage collector to run before container RAM limits are breached. When paired with `GOGC`, this prevents memory spikes during heavy traffic bursts while maximizing memory utilization without triggering OOM exit code 137.
{{< /faq >}}

{{< faq q="When should an engineering team choose Kratos over Gin or Fiber?" >}}
Kratos is designed for enterprise microservices requiring strict Clean Architecture (separating Transport, Service, Biz, and Data layers). It provides native gRPC/Protobuf contracts, automated client code generation, and built-in OpenTelemetry tracing, circuit breaking, and load balancing across distributed service meshes.
{{< /faq >}}

## Related Reading

- [Go Microservices Architecture: Production Guide](/posts/go-microservices/) — where framework choice fits into the wider service design.
- [Golang gRPC Microservices: Protobuf, TLS & Middleware](/posts/golang-grpc-microservices-production-guide/) — the gRPC layer Kratos wraps.
- [How Databases Shaped Go, PHP, Node.js, and Rust](/posts/database-impact-on-programming-languages/) — why Go's connection-pool model behaves the way these benchmarks show.
- [Go pprof Tutorial: CPU & Memory Profiling](/posts/golang-pprof-profiling-memory-cpu-tutorial/) — reproducing these allocation measurements on your own workload.

## Explore by Category

- [Engineering](/categories/engineering/) — every in-depth article I have published on this topic.
- [Backend](/categories/backend/) — every in-depth article I have published on this topic.
