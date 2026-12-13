---
title: "Alternatives to Sharding MySQL: ProxySQL, Vitess & TiDB"
slug: "mysql-scaling-sharding-tidb-architecture"
author: "Lê Tuấn Anh"
date: "2026-05-26T14:00:00+07:00"
lastmod: "2026-12-12T10:30:00+07:00"
draft: false
mermaid: true
categories:
  - "Architecture"
  - "Database"
  - "Engineering"
tags:
  - "MySQL"
  - "Database Scaling"
  - "TiDB"
  - "Sharding"
  - "NewSQL"
description: "Alternatives to sharding MySQL for read scaling: Read Replicas, ProxySQL query splitting, Redis caching, Vitess VReplication, and TiDB TiFlash."
ShowToc: true
TocOpen: true
cover:
  image: "/images/posts/part-3-database-transactions-acid.jpg"
  alt: "Replace MySQL Sharding with TiDB: distributed SQL migration guide for Go engineers"
canonicalURL: "https://tanhdev.com/posts/mysql-scaling-sharding-tidb-architecture/"
---

> **Answer-first:** Before sharding MySQL for read scaling, use asynchronous Read Replicas (3x–10x QPS), ProxySQL read/write splitting (4x–12x with connection multiplexing), or Redis singleflight caching (20x–100x on hot keys). Adopt Vitess VTGate or TiDB with TiFlash only when datasets exceed 1 TiB, online DDL blocks traffic, or single-primary write IOPS saturates despite read offload.

> **Prerequisite:** Basic knowledge of MySQL replication, sharding concepts, and Go database connectivity.

Scaling a relational database is one of the most demanding challenges in system design. As applications grow from thousands to millions of active users, the database ceases to be a simple storage engine and becomes the primary bottleneck of the entire system architecture. In this technical guide, we explore the architectural progression of scaling MySQL—beginning with replication topologies, stepping through the complexities and operational hazards of manual database sharding (including proxy middleware like Vitess), and evaluating NewSQL alternatives, specifically the distributed architecture of TiDB.

---

## 5 Read-Scaling Alternatives Before Sharding MySQL (Decision Matrix)

When `SELECT` read QPS saturates InnoDB buffer pools—well before single-primary write IOPS becomes your bottleneck—manual horizontal sharding introduces distributed join headaches unnecessarily. Evaluate these five proven read-scaling alternatives first:

| Read-Scaling Pattern | Throughput Gain | Replication Lag / Consistency | Operational Cost | Best Fit Scenario |
|---|---|---|---|---|
| **Asynchronous Read Replicas (`WRITESET`)** | 3x–10x read QPS | 5–50ms (risk of stale reads after write) | Low (native MySQL) | Reporting, feeds, catalog browsing |
| **ProxySQL Read/Write Splitting** | 4x–12x with connection multiplexing | Causal reads via GTID session wait | Low–Medium | Transparent read offload without app changes |
| **Redis Read-Through + `singleflight`** | 20x–100x on hot keys | Sub-second TTL or binlog CDC invalidation | Medium | Product detail, session, pricing lookups |
| **Vitess `VTGate` + Replica Pools** | Linear read pools + online cutover | Configurable `tablet_type=REPLICA` routing | High (topology ops) | Teams planning eventual shard migration |
| **TiDB + `TiFlash` Columnar HTAP** | Isolated OLAP + 96MB Raft Regions | Strong Snapshot Isolation via PD TSO | Medium–High | Mixed OLTP reads + heavy analytical scans |

**Rule of thumb:** Exhaust **ProxySQL multiplexing + Redis `singleflight` caching** for read-heavy workloads first; adopt **TiDB** or **Vitess** only when table sizes cross ~1 TiB, online `ALTER TABLE` blocks traffic, or primary write IOPS hits saturation.

## Why Replace MySQL Sharding: Eliminating Application Routing

When database volume scales beyond single-node MySQL capacity, traditional application-level sharding forces developers to write complex routing logic. Queries must explicitly specify the sharding key, cross-shard JOINs become impossible without manual merging, and distributed transactions require error-prone 2PC or Saga orchestration.

Replacing manual sharding with a distributed SQL engine like TiDB removes this application complexity. The application connects to a stateless SQL layer via a single standard MySQL wire protocol endpoint. Behind the scenes, the distributed engine handles range-based data partitioning, auto-splits hot regions, and coordinates ACID transactions across storage nodes transparently.

## The Limits of Traditional MySQL Scaling

Traditional MySQL scaling relies on vertical hardware upgrades and read replicas. This pattern hits a hard ceiling when write throughput saturates single-node storage IOPS or when single table sizes exceed 500GB, making schema modifications dangerous and replication lag unavoidable.

Migrating from a manual sharded setup means transitioning from application-level query routing across discrete database instances to a unified TiDB cluster that auto-partitions data into Raft Regions while exposing a standard MySQL wire-protocol endpoint.

Before jumping to Sharding, it is highly recommended to review the basic strategies in our [MySQL Scalability Guide](/posts/mysql-scalability-guide/). When read volume saturates the CPU or disk bandwidth, the standard mitigation is to implement a Primary-Replica replication topology.

Standard Primary-Replica layout:

```mermaid
flowchart TD
    App["Application Server"] -->|"Writes"| Primary["(MySQL Primary)"]
    App -->|"Reads"| Replica1["(MySQL Replica 01)"]
    App -->|"Reads"| Replica2["(MySQL Replica 02)"]
    Primary -->|"Asynchronous Replication"| Replica1
    Primary -->|"Asynchronous Replication"| Replica2
```

### The Primary Write Bottleneck
While read replication scales read throughput linearly by adding replica nodes, all write traffic must still go to the single primary node. The primary becomes a write bottleneck because:
* **Single Point of Mutations:** All modifications must be serialized and written to the primary's InnoDB table spaces and doublewrite buffers.
* **Vertical Ceiling:** To handle more write transactions per second (TPS), you must upgrade the primary node's hardware (e.g., adding CPU cores, increasing RAM, and moving to higher-IOPS NVMe SSDs). This vertical scaling quickly hits a steep cost-to-performance curve, capped by physical hardware constraints.

### Replication Lag and the Single-Threaded Applier
The most significant operational risk in a replicated setup is **replication lag**—the delay between a transaction committing on the primary and being applied on a replica. Replicas process changes through a two-step log transport:
1. The replica's **I/O Thread** reads binary logs (binlogs) from the primary and writes them to local relay logs.
2. The replica's **SQL Thread** reads transactions from the relay logs and applies them to the local database.

Historically, the SQL Thread was single-threaded. If a replica was configured to run updates serially, a single long-running query or bulk operation on the primary would block all subsequent transactions in the queue.

> 🔥 **[Production Failure]: The Unindexed Batch Delete Cascading Outage**
> **Symptom:** Transactional write database locks up; replica read nodes fall behind by hours, serving stale data to clients and showing outdated payment records.
> **Root Cause:** A developer executed `DELETE FROM logs WHERE created_at < '2026-01-01'` on a table containing 50 million rows. The `created_at` column lacked an index. The primary executed the deletion in a single atomic transaction. When replicated, the replica's single SQL applier thread was forced to perform continuous full-table scans for each deleted row, saturating CPU and disk I/O, and blocking all subsequent read-replica updates.
> 📊 **Impact:** A 6-hour replication lag caused payment statuses to display as "Pending" in the customer UI despite successful completion at the payment provider, triggering thousands of redundant customer support tickets.
> 📈 **Resolution:** Batched the delete operation into segments of 5,000 rows utilizing the primary key (`id`), indexed the `created_at` column, and enabled multi-threaded `WRITESET` replication.
> *(Source: Internal Post-Mortem 2026)*

To mitigate single-threaded applier bottlenecks, modern MySQL versions support parallel worker threads:

```sql
-- Enable multi-threaded appliers on the replica
SET GLOBAL replica_parallel_workers = 8;
SET GLOBAL replica_parallel_type = 'LOGICAL_CLOCK';

-- Track transaction dependencies using writesets to maximize parallelism
SET GLOBAL binlog_transaction_dependency_tracking = 'WRITESET';
```
The database tracks which transactions modify non-overlapping rows (writesets) and allows replicas to apply them in parallel. However, even with parallel appliers, replication lag will still occur if the replica's disk I/O is fully saturated by high write volume.

---

## MySQL Horizontal Scaling vs. Vertical Scaling

**Vertical scaling upgrades a single MySQL server's CPU and RAM, providing quick relief but hitting hardware limits. Horizontal scaling distributes the database across multiple servers via sharding or a NewSQL engine, offering theoretically infinite scale at the cost of complex distributed transactions.**

When vertical scaling (scaling up) reaches its limit, you must transition to horizontal scaling (scaling out).

| Dimension | Vertical Scaling (Scale-Up) | Horizontal Scaling (Scale-Out) |
|---|---|---|
| **Approach** | Upgrade existing hardware (CPU, RAM, NVMe) | Add more physical database nodes to the cluster |
| **Cost Curve** | Exponential (Premium enterprise hardware costs mount quickly) | Linear (Commodity server nodes) |
| **Fault Isolation** | Poor (Single primary crash halts all writes) | Good (Failure of one partition/node doesn't stop the cluster) |
| **Write Scaling** | Hard limits dictated by single-system memory bus | Theoretically unlimited write throughput |
| **Complexity** | Extremely low (No changes to application code) | High (Requires data partitioning and query routing) |

---

## The Pain Points of MySQL Sharding

Database sharding splits data horizontally based on a chosen **shard key** (e.g., partitioning users with `user_id % 4` across four database instances). While it scales writes, it introduces massive architectural complexity by pushing database-level responsibilities up to the application layer.

Application-level sharding routes specific `user_id` records to distinct MySQL instances:

```mermaid
flowchart TD
    App["Application Code / Routing Layer"] -->|"user_id: 101"| Shard0["Shard 0: user_id % 2 == 1"]
    App -->|"user_id: 102"| Shard1["Shard 1: user_id % 2 == 0"]
    
    subgraph Shard0_Instance["MySQL Instance A"]
        Shard0
    end
    subgraph Shard1_Instance["MySQL Instance B"]
        Shard1
    end
```

### 1. Application-Level Routing and Shard Keys
In a sharded environment, the application can no longer open a single database connection. The code must inspect every query, extract the shard key, and route the query to the correct connection pool. If a query lacks the shard key, the application must run a "scatter-gather" query—broadcasting the query to all shards and merging the results in memory. This degrades query performance and increases network overhead.

### 2. Loss of Cross-Shard Joins
Standard SQL `JOIN` statements only function within a single physical MySQL instance. If you need to join user profile details on Shard A with order transactions on Shard B, you cannot write a simple `JOIN` query. Instead, you must:
1. Query Shard A to retrieve user details.
2. Query Shard B to retrieve order details.
3. Merge the datasets manually in the application code.

This pattern breaks relational database paradigms and shifts heavy computational work from the database optimizer to the application server.

### 3. Loss of ACID and Distributed Transaction Complexity
MySQL provides ACID (Atomicity, Consistency, Isolation, Durability) guarantees within a single instance using InnoDB's transactional engine. Across shards, these guarantees disappear. 

If a business transaction requires writing to Shard A (deducting account balance) and Shard B (creating an invoice), you must implement distributed transaction coordination:
* **Two-Phase Commit (2PC):** A protocol that coordinates commits across all participating shards. However, 2PC is notoriously slow, introduces network blocking, and is prone to locking the entire system if the coordinator crashes mid-transaction.
* **Saga Pattern:** A sequence of local transactions where each step updates data within a single shard. If a later step fails, the application must execute compensating transactions (rollback steps) in reverse order. This adds massive complexity to application-level state machines.

### 4. Re-sharding and Hot Shards
If 80% of your transactions are generated by a few popular users, the shard containing those users will experience a "Hot Shard" bottleneck. To fix this, you must **re-shard**—splitting the hot shard into two or more new database nodes. 

Re-sharding is a risky operational process:
1. You must spin up new MySQL instances.
2. Copy a subset of data from the active shard while it continues to serve traffic.
3. Keep the new nodes in sync using binlog replication.
4. Atomically switch the routing rules in the application layer.

Any error in this synchronization pipeline can lead to data inconsistency or silent corruption.

### 5. Vitess Middleware: An Intermediate Alternative
**Vitess** acts as an SQL proxy and orchestration layer that sits between the application and a fleet of MySQL instances. It presents a unified SQL interface to the application, automatically handling query routing, re-sharding, and basic cross-shard joins.

While Vitess preserves your existing investment in MySQL storage engines (InnoDB) and DBA tools, it introduces a complex control plane:
* You must run and manage `VTGate` (routing proxies), `VTTablet` (agent processes running alongside each MySQL instance), and `Topology Servers` (like etcd or ZooKeeper).
* Developers must still define explicit database partition structures using **VSchemas** (Vitess Schemas) and **VIndexes** (Vitess Indexes).

---

## Enter NewSQL: TiDB as a Sharding Alternative

NewSQL databases provide the horizontal scalability of NoSQL while preserving ACID guarantees and standard SQL syntax. **TiDB** (developed by PingCAP) is an open-source distributed NewSQL database designed as a drop-in replacement for scaled-out MySQL.

### Core Architecture: Separation of Compute and Storage
TiDB is built from the ground up as a stateless compute layer separated from a distributed transactional storage layer.

TiDB's architecture separates compute from storage:

```mermaid
flowchart TD
    App["Application Client"] -->|"MySQL Protocol"| TiDB1["TiDB Server Compute"]
    App -->|"MySQL Protocol"| TiDB2["TiDB Server Compute"]
    
    PD["Placement Driver Cluster"] <--> TiDB1
    PD <--> TiDB2
    
    TiDB1 <--> TiKV_Group
    TiDB2 <--> TiKV_Group
    
    subgraph TiKV_Group["TiKV Distributed Storage Layer (OLTP)"]
        TiKV1["(TiKV Node 01)"]
        TiKV2["(TiKV Node 02)"]
        TiKV3["(TiKV Node 03)"]
    end
    
    TiKV_Group -.->|"Asynchronous Raft Replication"| TiFlash["(TiFlash Columnar Engine - OLAP)"]
```

#### 1. TiDB Server (Compute Layer)
Stateless nodes that accept MySQL client connections. They parse SQL queries, generate optimized distributed execution plans, and convert SQL queries into key-value requests that are sent to the storage layer. Because TiDB servers are stateless, you can scale them horizontally by placing them behind an standard load balancer (e.g., HAProxy or Nginx).

#### 2. TiKV (Storage Layer)
A distributed, transactional key-value store. Data is automatically partitioned into contiguous key ranges called **Regions** (defaulting to 96MB in size). Each Region is replicated across multiple TiKV nodes using the **Raft consensus protocol** to form a Raft Group.

#### 3. Placement Driver (PD - The Brain)
A cluster of nodes that stores cluster metadata, monitors TiKV node health, and manages automatic data scheduling. The PD acts as the cluster's coordinator, automatically splitting regions when they grow beyond 96MB and migrating them to less-utilized TiKV nodes to prevent hot spots. It also acts as the **Timestamp Oracle (TSO)**, issuing globally unique, monotonically increasing timestamps for distributed transactions.

### RocksDB Integration and Multi-Version Concurrency Control (MVCC)
Each TiKV node stores its local data partitions inside RocksDB, a high-performance LSM-tree (Log-Structured Merge-tree) key-value engine. To support transactional isolation, TiKV writes data across three RocksDB **Column Families (CF)**:
* **Default CF:** Stores the actual values indexed by key and version timestamp.
* **Lock CF:** Stores active transaction locks.
* **Write CF:** Stores commit metadata (the commit timestamp `commit_ts` and pointers to the version in Default CF).

When a query reads data, TiDB checks the Write CF using its transaction start timestamp (`start_ts`) to locate the latest committed version. This Multi-Version Concurrency Control (MVCC) enables non-blocking reads—write transactions never block read transactions, and read transactions never block write transactions.

### Percolator Distributed Transactions
TiDB implements distributed ACID transactions across the storage cluster using an optimized variant of Google's **Percolator** model, executing a Two-Phase Commit (2PC) protocol directly at the storage level:
1. **Prewrite Phase:** The client requests a `start_ts` from the PD. It writes mutations to TiKV, selecting one key as the "Primary Lock" and others as "Secondary Locks." The database locks the target keys in the RocksDB Lock CF and writes the temporary data to the Default CF.
2. **Commit Phase:** The client requests a `commit_ts` from the PD. It attempts to commit the Primary Lock first. If successful, the transaction is logically committed. The Lock CF entries are cleared, and commit markers are written to the Write CF. The remaining secondary locks are committed asynchronously.

This design avoids centralized lock managers and distributes transactional overhead across all TiKV storage nodes.

### Real-Time HTAP via TiFlash and Raft Learners
One of TiDB's most powerful features is its Hybrid Transactional/Analytical Processing (HTAP) capability. While TiKV stores data in a row-based format optimized for rapid OLTP writes, analytical queries (`SUM`, `AVG`, `GROUP BY`) run slowly on row-based storage.

TiDB solves this by integrating **TiFlash**, a column-oriented storage engine. TiFlash nodes connect directly to the TiKV storage tier:
* **Raft Learner Replication:** TiFlash nodes join the Raft groups of TiKV Regions as **Learners**.
* **Zero OLTP Impact:** Unlike followers, Raft Learners do not participate in consensus voting or leader elections. Row data is replicated asynchronously from TiKV to TiFlash and transformed into columnar layouts in real-time. Because learners do not participate in the voting quorum, network delays or write stalls on TiFlash nodes have zero performance impact on TiKV OLTP transaction latencies.
* **Smart Routing:** The TiDB optimizer automatically routes analytical queries to TiFlash and transactional queries to TiKV, allowing teams to run real-time BI dashboards on live database data without building complex ETL (Extract, Transform, Load) pipelines.

---

## TiDB vs AWS Aurora vs CockroachDB: Architectural Comparison

Selecting the optimal database engine requires evaluating specific workload characteristics against storage architecture trade-offs. While Amazon Aurora scales reads using a decoupled shared-storage architecture and CockroachDB prioritizes multi-region serializability, TiDB delivers horizontal write scaling with full MySQL wire-protocol compatibility and real-time HTAP analytics capabilities without requiring complex ETL data pipelines.

- **AWS Aurora MySQL:** Retains a single primary writer node while decoupling storage across a custom log-structured distributed storage volume. Aurora excels at high-concurrency read scaling (up to 15 read replicas with <10ms lag) and automated failover, but write throughput remains constrained by single-writer node capacity.
- **CockroachDB:** A PostgreSQL-compatible distributed SQL database built on a Range-based key-value store using Raft consensus. CockroachDB prioritizes multi-region survivability and strict serializable isolation, but lacks native MySQL wire-protocol compatibility.
- **TiDB:** A MySQL-compatible distributed NewSQL database that separates stateless SQL compute nodes from distributed TiKV storage engines. TiDB provides transparent write scaling across independent nodes and includes TiFlash for real-time HTAP analytics without requiring separate ETL pipelines.

## Scalable Database Architecture: Making the Right Choice

Designing a scalable database platform requires evaluating system throughput expectations, schema growth projections, operational maintenance overhead, and budget constraints. Engineering leaders must carefully weigh the simplicity of traditional primary-replica setups against the maintenance costs of application sharding or the distributed infrastructure complexity of NewSQL deployments in modern 2026 architectures.

### Database Architecture Comparison Matrix

| Feature | Primary-Replica Topology | Sharded MySQL (Vitess) | NewSQL (TiDB) |
|---|---|---|---|
| **Max Database Size** | ~1 - 2 TiB (limited by single disk capacity) | Unlimited (scale out by adding shards) | Unlimited (scale out by adding TiKV nodes) |
| **Write Scalability** | Capped by single primary performance | Horizontally scalable | Horizontally scalable |
| **Sharding Effort** | None | High (requires manual shard key design) | None (automatic Region partitioning) |
| **Distributed ACID** | Native | Complex (requires 2PC/XA proxy setup) | Native (built-in Percolator engine) |
| **Operational Overhead** | Extremely Low | High (managing proxy + topological fleet) | Medium-High (managing TiDB, TiKV, and PD) |
| **Real-time Analytics** | Poor (locks tables / saturates disk I/O) | Requires ETL to separate Data Warehouse | Excellent (via real-time TiFlash columnar engine) |
| **MySQL Compatibility** | 100% | ~99% (supports major SQL features) | ~90% (wire-compatible, lacks triggers/procedures) |

### Migration Pathways and Tools

If you decide to migrate from a legacy MySQL setup to TiDB, you can leverage native database migration tools:

```
[Small-to-Medium DBs < 1 TiB]
MySQL Source ───────────────── TiDB Data Migration (DM) ────────────────► TiDB Target

[Large DBs > 1 TiB]
MySQL Source ──► Dumpling (CSV/SQL Export) ──► TiDB Lightning (Physical Mode) ──► TiDB Target
```

1. **TiDB Data Migration (DM):**
   * Designed for datasets **under 1 TiB**.
   * Automates the full migration lifecycle: copies table schemas, imports existing historical data, and reads MySQL binary logs to perform live, incremental replication.
2. **Dumpling + TiDB Lightning (Physical Import Mode):**
   * Designed for large-scale datasets **over 1 TiB**.
   * **Dumpling** exports table data into SQL or CSV files.
   * **TiDB Lightning** runs in **Physical Mode**, parsing the raw files and generating database SST files directly. It then writes these SST files directly to the TiKV storage tier, bypassing the SQL compute layer entirely. This physical import mode is extremely fast, reaching import speeds of up to 250 GiB/hour per node.
   * *Critical Gotcha:* During a Physical Mode import, the target TiDB tables must be empty, and the cluster cannot serve active application traffic. Once complete, you must configure TiDB DM to replicate the incremental write window that occurred during the import process.

### Compatibility Limitations
While TiDB is highly compatible with the MySQL wire protocol, it is not a drop-in replacement for all systems. It lacks support for:
* **Triggers & Stored Procedures:** Distributed databases cannot easily run procedurally defined state changes within individual storage partitions without creating severe performance bottlenecks.
* **Multi-Object DDL Statements:** You cannot alter multiple columns or constraints in a single `ALTER TABLE` statement if they conflict or reference identical tables.
* **Foreign Key Constraints:** Although TiDB parses foreign key syntax, enforcing foreign keys across distributed nodes requires expensive cross-node verification. Large-scale applications should manage integrity constraint enforcement in the application layer.

For systems that do not rely heavily on database-level procedural code, migrating to TiDB eliminates the operational drag of sharding, providing a clear path to scale database writes horizontally.

## Frequently Asked Questions

{{< faq q="What are the best alternatives to sharding MySQL for read scaling?" >}}
For read-heavy MySQL bottlenecks, the strongest alternatives to manual sharding are asynchronous read replicas with `WRITESET` parallel appliers, ProxySQL read/write query splitting with GTID causal consistency, Redis read-through caching using `singleflight` stampede protection, and TiDB with TiFlash columnar HTAP replicas. These patterns scale read QPS by 10x–50x before cross-shard ACID complexity becomes necessary.
{{< /faq >}}

{{< faq q="How do engineering teams scale MySQL when write throughput saturates a single primary instance?" >}}
Scaling starts by upgrading server hardware (CPU, RAM, NVMe) and deploying read replicas to offload non-mutating SELECT traffic. When write throughput exceeds single-node disk I/O limits, teams must transition to horizontal write sharding or migrate to a distributed SQL database such as TiDB.
{{< /faq >}}

{{< faq q="What is the core difference between MySQL table partitioning and horizontal database sharding?" >}}
Table partitioning divides a single large table into smaller physical segments within the same MySQL instance, maintaining zero application changes. Horizontal sharding splits data rows across multiple independent database instances, requiring application-level query routing or dedicated proxy middleware.
{{< /faq >}}

{{< faq q="Why is TiDB considered an effective replacement for manual MySQL database sharding?" >}}
TiDB delivers horizontal write scaling without forcing developers to rewrite queries or design manual shard keys. It automatically partitions datasets into 96MB Raft Regions, handles cross-node query distribution, and supports full ACID transactions using the Percolator protocol.
{{< /faq >}}

---

## Related Database & Scalability Guides

- **Database Scaling Framework:** Explore read replicas, connection pooling, and sharding trade-offs in [MySQL Scalability: Read Replicas, Sharding & TiDB](/posts/mysql-scalability-guide/).
- **Vitess vs GORM Sharding:** Deep dive into VTGate query routing and Go implementation pitfalls in [Vitess vs GORM Sharding: MySQL Write Scaling in Go](/posts/mysql-horizontal-scaling/).
- **Financial Microservices:** See how distributed ACID databases power ledger systems in [Financial Microservices Architecture: Saga & Double-Entry Ledger](/posts/banking-microservices-architecture/).
- **High-Concurrency Case Study:** Review Shopee's database architecture scaling to 10M+ concurrent users in [Shopee Architecture: Database Scaling at Scale](/series/shopee-architecture/04-database-scale/).
- **PostgreSQL 19 Operations:** Evaluate in-core `REPACK CONCURRENTLY`, auto-scaling AIO workers, and the 52-CVE patch cadence in [PostgreSQL 19 GA: Production Upgrade Guide](/radar/2026-11/radar-2026-11-19-postgresql-19-ga-production-upgrade/).
- **Hot-Row Sharding Patterns:** Compare `N=16` bucket sharding and deterministic lock ordering in [Composable Banking: 50K TPS Double-Entry Ledger](/radar/2026-11/radar-2026-11-10-composable-banking-double-entry-ledger-concurrency/).
- **Data-Platform Security Digest:** Review PostgreSQL 14 EOL cutovers alongside infrastructure hardening in [Tech Radar: PG19 GA, KV-Cache Hardening & AAIF](/radar/2026-11/radar-2026-11-19-weekly-digest-kv-cache-a2a-go-hardening/).

{{< author-cta >}}

## Explore by Category

- [Architecture](/categories/architecture/) — every in-depth article I have published on this topic.
- [Database](/categories/database/) — every in-depth article I have published on this topic.
- [Engineering](/categories/engineering/) — every in-depth article I have published on this topic.
