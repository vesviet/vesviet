---

title: "Lê Tuấn Anh — Senior Backend & Platform Architect"
date: "2021-10-14T18:48:02+07:00"
lastmod: "2026-12-12T10:30:00+07:00"
aliases:
  - /about-me/
  - /contact/
description: "Lê Tuấn Anh — Senior Software Engineer with 18+ years building scalable web platforms, distributed systems, and Golang microservices."
author: "Lê Tuấn Anh"
cover:
  image: "/images/posts/hire-cover.jpg"
  alt: "Lê Tuấn Anh — Senior Software Engineer · Backend & Platform Specialist"
  relative: false
canonicalURL: "https://tanhdev.com/about/"
---

> *"Architecting scalable systems and leading teams to build resilient, high-performance platforms."*

**Lê Tuấn Anh** (vesviet) is a **Senior Software Engineer · Backend & Platform Specialist** based in Vietnam with **18+ years** of hands-on experience building scalable web platforms and distributed systems. Specialized in backend architecture, e-commerce platforms (Magento 2), and Golang microservices. Proven track record of migrating monolithic systems to microservices, optimizing high-traffic applications, and leading technical initiatives across cross-functional teams. Currently Senior Engineer at Lotte Innovate, formerly Senior Engineer at Vigo Retail.

> 💼 Available for consulting and advisory work. [See engagement options →](/hire/)

### Start Here
- [Reading Map](/reading-map/) — curated clusters of my long-form guides (Tech Radar stays at [/radar/](/radar/)).

### ⚡ What I'm Known For
- **Strangler Fig Migrations:** Safely carving up massive 10-year-old monolithic applications (Magento/PHP) and routing them to Golang Microservices with zero-downtime data sync strategies.
- **Platform Reliability Engineering:** Designing resilient event-driven systems using Dapr PubSub, Saga patterns, and Transactional Outboxes that do not drop records under heavy loads.
- **GitOps Orchestration:** Establishing highly automated, developer-friendly CI/CD pipelines deploying multiple containers to Kubernetes via ArgoCD without manual interventions.

---

### 🚀 Core Competencies

* **Backend & Systems:** Go (Kratos Framework), PHP (Laravel, Magento 2), Node.js, C/C++
* **Infrastructure & DevOps:** Kubernetes (EKS/K3s), Docker, ArgoCD (GitOps), CI/CD pipelines
* **Databases & State:** PostgreSQL, MySQL, Redis, Elasticsearch
* **Architecture:** Clean Architecture, Domain-Driven Design (DDD), gRPC, REST, Dapr (Pub/Sub & Service Mesh), Saga Transactions

---

### 💼 Career Highlights

#### Senior Engineer — Lotte Innovate *(Dec 2025 – Present)*
* **Scope:** Omnichannel Fulfillment (DMS) & E-Commerce Platform | Ho Chi Minh City
* **Responsibilities:** Engineering and optimizing a 15-service omnichannel Delivery Management & OMS platform (Laravel/Lumen, AdonisJS/TypeScript, Python FastAPI/Go, Vue 3, Flutter) on AWS ECS, alongside Magento 2 data pipelines and caching.
* **Impact:**
  - Built and tuned async order, warehouse wave-picking, and COD settlement pipelines backed by RabbitMQ quorum queues, Kafka, Redis, multi-schema MySQL (`gh-ost` online migrations), and OR-Tools/OSRM VRP dispatch integrating Shopee/Grab and 3PL carriers (GreenSM, Ahamove, GrabExpress).
  - Optimized Magento 2 data processing pipelines, SQL queries, and multi-tier Redis caching, reducing page load times and improving production stability.
* **Recent focus (2026):**
  - Integrated AI coding agents (Claude Code + MCP toolchains) into daily platform workflows: feature scaffolding, unit-test generation, and AI-assisted code review gated by deterministic AST checks before merge.
  - Applied LLM-assisted analysis for SQL query profiling, log triage, and Magento data-pipeline debugging, accelerating root-cause isolation on production incidents.
  - Built and maintained `@vesviet/agent-skills` — a versioned agent skills pack with role-scoped tool locking and A2A-style JSON context contracts — to automate repetitive engineering and operations tasks.
  - Operated an autonomous AI content pipeline (hybrid local SLM + cloud LLM orchestration) that researches, drafts, and QA-checks technical publications end-to-end, with human review as the final gate.

#### Senior Engineer — Vigo Retail *(Sep 2021 – Oct 2025)*
* **Scope:** B2B & B2C E-Commerce APIs | Go Microservices Migration
* **Responsibilities:** Designing scalable APIs, leading monolithic PHP to Go microservices migration, CI/CD pipelines.
* **Impact:**
  - Designed and developed scalable RESTful APIs handling **millions of requests per month** for B2B and B2C platforms.
  - Led migration of monolithic PHP applications to Golang-based microservices, reducing average API latency by **35%**.
  - Architected CI/CD pipelines (GitLab CI + GitHub Actions) achieving **zero-downtime deployments** across EKS clusters.
  - Optimized SQL queries and Redis caching layers, improving overall system performance by **40%**.
  - Mentored a team of 3 junior developers, conducting code reviews and establishing coding standards.

#### Magento 2 Backend Developer — SnapMart Inc. *(Apr 2020 – Sep 2021)*
* **Scope:** Philippine Grocery Commerce (landers.ph)
* **Impact:** Developed custom Magento 2 extensions, implemented unit testing to reduce bug rates, and debugged payment/catalog/checkout modules.

#### Solution Architect — ICM Factory Direct *(Apr 2019 – Present)*
* **Scope:** Part-time / Maintenance for Regna.com and mobile APIs.
* **Impact:** Solution architecture and full-stack platform engineering for Regna.com; architected RESTful APIs powering Flutter mobile applications.

#### Earlier Career *(2008 – 2019)*
* **Companies:** JV-IT Company (2017–2019, Weather forecast map system in Yii2/Node/Postgres/AWS), Skyfronts (2015–2017, Multi-site Magento), ToanCau Company (2011–2015, Corporate & mobile payments), VEC E-commerce (2008–2010, Web development).

*For a complete chronological work history dating back to 2008, [visit my LinkedIn](https://www.linkedin.com/in/vesviet).*

---

### 💻 Featured Engineering Work

**[🛍️ Composable E-Commerce Microservices Platform](https://github.com/vesviet/Composable-Commerce-Service-Architecture)**  
*A production-ready e-commerce ecosystem spanning 21+ independently deployable microservices.*

Rather than relying purely on theoretical designs, I architected this holistic platform from the ground up to deeply understand modern, production-grade engineering complexities:
- **Resilient Distributed Data:** Employs Dapr Pub/Sub coupled with the Transactional Outbox pattern for guaranteed cross-service event delivery.
- **Complex Orchestration:** Utilizes Saga patterns for reliable cross-domain Order and Payment rollbacks natively in Go.
- **GitOps Operations:** Declarative infrastructure scaling, secrets management, and automated cluster deployment via ArgoCD.

---

### 🔒 Privacy Policy

For information regarding data collection, cookies, Google AdSense, GA4 Consent Mode v2, and your GDPR/CCPA data protection rights, please read our dedicated [Privacy Policy](/privacy-policy/).

---

### 📫 Let's Connect

Whether it's discussing the nuances of Clean Architecture, plotting out high-load system migrations, or exchanging battle stories about Kubernetes deployments—my inbox is always open.

[Email](mailto:vesviet@gmail.com) • [LinkedIn](https://www.linkedin.com/in/vesviet) • [GitHub](https://github.com/vesviet)

---
## Related Architecture & Pillar Guides

**Answer-first:** Lê Tuấn Anh (vesviet) is a Senior Software Engineer · Backend & Platform Specialist with 18+ years of experience building scalable web platforms, distributed systems, and Golang microservices.
For related systemic design patterns, pillar blueprints, and curated reading paths, explore:
- [AWS EKS vs ECS: Architecture, Cost & Use Cases](/posts/aws-eks-vs-ecs-comparison/)