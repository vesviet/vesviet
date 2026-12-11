# LE TUAN ANH

**Senior Software Engineer · Backend & Platform Specialist**

Ho Chi Minh City, Vietnam · [tanhdev.com](https://tanhdev.com/) · [Advisory / Hire](https://tanhdev.com/hire/) · [vesviet@gmail.com](mailto:vesviet@gmail.com) · [LinkedIn](https://www.linkedin.com/in/vesviet) · [GitHub](https://github.com/vesviet) · [PDF Resume (2 pages)](https://tanhdev.com/Le-Tuan-Anh-Resume.pdf)

---

## 👤 About

Senior Software Engineer with **18+ years** of hands-on experience (since Dec 2008) designing and operating scalable web platforms, e-commerce systems, and distributed architectures. Specialized in **backend architecture**, **Go (Golang) microservices**, **Magento 2 platform engineering**, and **Kubernetes / GitOps**. Proven track record migrating legacy PHP monoliths to Go microservices with zero downtime, tuning high-traffic data/caching pipelines, and adopting **AI-assisted engineering workflows** (Claude Code, MCP, A2A 1.0 agent skills, and deterministic AST quality gates).

---

## 🚀 Technical Skills

| Category | Technologies |
|---|---|
| **Languages** | Go (1.25+), PHP, TypeScript, JavaScript (Node.js), SQL |
| **Backend & Frameworks** | Kratos (Go), Magento 2, Laravel, Next.js, React, Flutter (Mobile UI) |
| **Data & Caching** | PostgreSQL, MySQL (8.4 LTS), Redis (7.4+), Elasticsearch, MongoDB |
| **Cloud & Infrastructure** | Kubernetes (EKS / K3s), AWS (EC2, RDS, S3, EKS), Cloudflare Workers, Docker, Linux |
| **Architecture & Messaging** | Microservices, Strangler Fig, Event-Driven (Dapr, Kafka, NATS), Saga & Outbox, DDD, gRPC, REST |
| **DevOps & Observability** | ArgoCD (GitOps), GitLab CI/CD, GitHub Actions, Prometheus, Grafana, Jaeger, OpenTelemetry |
| **AI & Agentic Tooling** | Claude Code, Model Context Protocol (MCP), A2A 1.0, Agent Skills Governance, AST Gates |

---

## 💼 Work Experience

### Senior Engineer — Lotte Innovate
`Dec 2025 – Present` · Ho Chi Minh City

- Optimized Magento 2 data processing pipelines for high-traffic e-commerce operations, reducing page load times and improving system throughput.
- Improved database query performance and implemented Redis caching strategies, contributing to lower latency and higher stability across production environments.
- Integrated AI coding agents (Claude Code + MCP toolchains) into engineering workflows for scaffolding, unit-test generation, and AI-assisted code review gated by deterministic AST checks before merge.
- Applied LLM-assisted SQL query profiling and log triage to accelerate root-cause isolation on production incidents, alongside maintaining `@vesviet/agent-skills`.
- **Tech**: Magento 2, PHP, Laravel, MySQL, Redis, AWS (EC2, RDS, S3), Docker, GitLab CI/CD, Claude Code, MCP.

---

### Senior Engineer — Vigo Retail
`Sep 2021 – Oct 2025` · Ho Chi Minh City

- Designed and developed scalable RESTful APIs handling **millions of requests per month** for B2B and B2C e-commerce platforms.
- Led migration of monolithic PHP applications to **Golang-based microservices**, reducing average API latency by **35%**.
- Architected and implemented CI/CD pipelines (GitLab CI + GitHub Actions), achieving **zero-downtime deployments** across AWS EKS clusters.
- Optimized SQL queries and Redis caching layers, improving overall system performance by **40%**.
- Mentored a team of 3 junior developers, conducting code reviews and establishing engineering standards.
- **Tech**: Go, PHP, Magento 2, Laravel, Kubernetes (EKS), Docker, PostgreSQL, MySQL, Redis, GitLab CI/CD.

---

### Magento 2 Backend Developer — SnapMart Inc.
`Apr 2020 – Sep 2021` · Remote

- Developed custom Magento 2 extensions across catalog, payment, and checkout flows for [landers.ph](https://landers.ph), serving the Philippine grocery e-commerce market.
- Implemented unit testing practices and improved automated test coverage to reduce production regression rates.
- Diagnosed and resolved complex transactional issues across payment gateways, order checkout, and inventory synchronization modules.
- **Tech**: Magento 2, PHP, AWS (EC2, RDS, S3, EKS), Docker, Git.

---

### Solution Architect — ICM Factory Direct
`Apr 2019 – Present` · Part-time / Advisory & Maintenance

- Architected and maintained the full-stack Magento 2 commerce platform for [Regna.com](https://regna.com) on AWS infrastructure.
- Designed RESTful backend APIs powering cross-platform mobile applications (Rb39, Elite) with Flutter-based UI.
- Oversee technical maintenance, release stability, and cloud infrastructure operations in an ongoing part-time advisory capacity.
- **Tech**: Magento 2, PHP, Flutter, AWS (EC2, RDS, S3), Docker.

---

### Earlier Career (2008 – 2019)

| Period | Role | Company | Focus |
|---|---|---|---|
| Apr 2017 – Apr 2019 | PHP Developer | JV-IT Company | Weather forecast map system for Japanese clients (Yii2, Node.js, PostgreSQL, AWS) |
| May 2015 – Apr 2017 | Magento Developer | Skyfronts | Multi-site Magento 1 & 2 e-commerce development, Linux server administration |
| Apr 2011 – May 2015 | PHP Developer | ToanCau Company | Corporate websites, online advertising apps, mobile payment system |
| Dec 2008 – Sep 2010 | PHP Developer | VEC E-commerce Solution | Web services, web applications, open-source project development |

---

## 💻 Featured Projects

### 1. [Composable E-Commerce Microservices Platform](https://github.com/vesviet/Composable-Commerce-Service-Architecture)
`2025 – Present` · Personal / Reference Architecture · [Architecture Case Study →](https://tanhdev.com/posts/architecting-21-service-ecommerce-golang-ddd/)

A production-patterned composable e-commerce reference architecture spanning **21+ independently deployable Go microservices**, designed for high availability, clean domain boundaries, and horizontal scalability.

- **Stack**: Go 1.25+ (Kratos Framework), gRPC + REST, Wire (DI), Next.js / TypeScript, Kubernetes (K3s), Dapr (Service Mesh & Pub/Sub), ArgoCD (GitOps), PostgreSQL, Redis, Elasticsearch, Prometheus, Grafana, Jaeger.
- **Service Domains**:
  - **Core**: Auth (OAuth2/JWT), User (RBAC), Customer (GDPR), Catalog (25k+ SKUs, EAV pattern)
  - **Commerce**: Cart, Checkout (Saga orchestration), Order lifecycle, Payment (multi-gateway)
  - **Operations & Engagement**: Multi-warehouse Inventory, Fulfillment, Shipping, Dynamic Pricing, Promotions, Loyalty, Search, API Gateway, Notification, Analytics
- **Highlights**: Clean Architecture (`API → Service → Biz → Data`), Dapr Pub/Sub with Transactional Outbox for guaranteed event delivery, Saga orchestration for distributed checkout/payment compensation, and declarative GitOps with ArgoCD + Kustomize.

### 2. [@vesviet/agent-skills — Enterprise Multi-Agent Engineering Pack](https://github.com/vesviet/agent-skills)
`2026 – Present` · Open Source · [Architecture Case Study →](https://tanhdev.com/posts/architecting-enterprise-agent-skills-pack-a2a-context-engineering/)

A structured, versioned multi-agent engineering pack built to standardize AI-assisted software delivery with fail-closed security boundaries and contract-driven handoffs.

- **Scale**: **40 specialized roles**, **199 skills** (`185` Core + `14` Overlays), **29 workflows**, and **63 JSON Schema contracts**.
- **Governance & Protocols**: 4-layer prompt stack for KV cache efficiency, A2A 1.0 lifecycle contracts, Model Context Protocol (MCP) discovery/validation, and OWASP ASI01–10 policy-as-code boundaries across Antigravity and multi-IDE adapters.

---

## ✍️ Selected Technical Writing (`tanhdev.com`)

- **[Architecture Reading Map](https://tanhdev.com/reading-map/)** — Curated deep-dive guides across Go, Magento migrations, and distributed systems (`68` articles, `25` multi-part series).
- **[Tech Radar](https://tanhdev.com/radar/)** — Production benchmarks and SOTA engineering briefings across cloud, databases, and agentic systems.
- **[Go Microservices Architecture Guide](https://tanhdev.com/posts/go-microservices/)** — Production patterns for gRPC, Dapr, observability, and goroutine leak prevention.
- **[The Zero-Downtime Magento-to-Microservices Blueprint](https://tanhdev.com/series/magento-migration-vietnam/moving-from-magento-to-microservices/)** — Strangler Fig decomposition, Debezium CDC, and dual-write safety.

---

## 🎓 Education

**Diploma in Information Technology**  
Industrial Economic and Technical College 2 · Sep 2005 – Aug 2008

---

## 📫 Contact

- **Website & Technical Blog**: [tanhdev.com](https://tanhdev.com/) · [Hire / Advisory](https://tanhdev.com/hire/)
- **Email**: [vesviet@gmail.com](mailto:vesviet@gmail.com)
- **LinkedIn**: [linkedin.com/in/vesviet](https://www.linkedin.com/in/vesviet)
- **GitHub**: [github.com/vesviet](https://github.com/vesviet)
