#!/usr/bin/env python3
"""Build a clean, 2-page ATS-friendly PDF resume for Lê Tuấn Anh and sync to twin repos."""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover - fallback to local Chrome/Chromium headless
    sync_playwright = None

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKSPACE_ROOT = REPO_ROOT.parent
VESVIET_PDF = REPO_ROOT / "static" / "Le-Tuan-Anh-Resume.pdf"
LEARN_PDF = WORKSPACE_ROOT / "learn" / "static" / "Le-Tuan-Anh-Resume.pdf"
LEARN_VI_PDF = WORKSPACE_ROOT / "learn" / "static" / "Le-Tuan-Anh-CV-VI.pdf"

RESUME_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Le Tuan Anh — Senior Software Engineer · Backend &amp; Platform Specialist</title>
<style>
  @page {
    size: A4;
    margin: 11mm 13mm;
  }
  * {
    box-sizing: border-box;
    margin: 0;
    padding: 0;
  }
  html, body {
    font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif;
    font-size: 9.4pt;
    line-height: 1.38;
    color: #1F2937;
    background: #FFFFFF;
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }
  a {
    color: #1E3A5F;
    text-decoration: none;
  }
  .header {
    border-bottom: 2px solid #1E3A5F;
    padding-bottom: 8px;
    margin-bottom: 10px;
  }
  .name {
    font-size: 20pt;
    font-weight: 700;
    letter-spacing: 0.04em;
    color: #111827;
    line-height: 1.15;
  }
  .headline {
    font-size: 10.5pt;
    font-weight: 600;
    color: #1E3A5F;
    margin-top: 2px;
  }
  .contact-line {
    margin-top: 5px;
    font-size: 8.8pt;
    color: #374151;
    line-height: 1.4;
  }
  .contact-line span.sep {
    color: #9CA3AF;
    margin: 0 5px;
  }
  .section {
    margin-bottom: 10px;
  }
  .section-title {
    font-size: 10pt;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: #1E3A5F;
    border-bottom: 1px solid #CBD5E1;
    padding-bottom: 2px;
    margin-bottom: 6px;
  }
  .summary-text {
    color: #1F2937;
    text-align: left;
  }
  .skills-list {
    display: flex;
    flex-direction: column;
    gap: 3px;
  }
  .skill-row {
    font-size: 9pt;
    line-height: 1.35;
  }
  .skill-label {
    font-weight: 700;
    color: #111827;
    display: inline-block;
    min-width: 155px;
  }
  .job {
    margin-bottom: 9px;
    break-inside: avoid;
    page-break-inside: avoid;
  }
  .job-header {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 8px;
  }
  .job-title {
    font-size: 9.9pt;
    font-weight: 700;
    color: #111827;
  }
  .job-company {
    font-weight: 600;
    color: #1E3A5F;
  }
  .job-meta {
    font-size: 8.6pt;
    font-weight: 600;
    color: #4B5563;
    white-space: nowrap;
  }
  .job-submeta {
    font-size: 8.5pt;
    color: #4B5563;
    margin-top: 1px;
    margin-bottom: 3px;
  }
  ul.bullets {
    margin-left: 15px;
    margin-top: 3px;
  }
  ul.bullets li {
    margin-bottom: 2.5px;
    color: #1F2937;
  }
  .tech-line {
    font-size: 8.5pt;
    color: #374151;
    margin-top: 3px;
  }
  .tech-line strong {
    color: #111827;
  }
  .page-break {
    break-before: page;
    page-break-before: always;
  }
  .earlier-list {
    margin-top: 3px;
    display: flex;
    flex-direction: column;
    gap: 3px;
  }
  .earlier-row {
    font-size: 8.9pt;
    line-height: 1.35;
  }
  .earlier-period {
    font-weight: 600;
    color: #374151;
    display: inline-block;
    min-width: 112px;
  }
  .earlier-role {
    font-weight: 700;
    color: #111827;
  }
  .project {
    margin-bottom: 8px;
    break-inside: avoid;
    page-break-inside: avoid;
  }
  .project-header {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 8px;
  }
  .project-title {
    font-size: 9.7pt;
    font-weight: 700;
    color: #111827;
  }
  .project-links {
    font-size: 8.4pt;
    font-weight: 600;
    color: #1E3A5F;
    white-space: nowrap;
  }
  .writing-list {
    margin-left: 15px;
  }
  .writing-list li {
    margin-bottom: 2px;
    font-size: 9pt;
  }
  .edu-block {
    font-size: 9.2pt;
    line-height: 1.4;
  }
  .edu-degree {
    font-weight: 700;
    color: #111827;
  }
  .footer-note {
    margin-top: 10px;
    padding-top: 5px;
    border-top: 1px solid #E5E7EB;
    font-size: 8.2pt;
    color: #6B7280;
    display: flex;
    justify-content: space-between;
  }
</style>
</head>
<body>

  <!-- ========================= PAGE 1 ========================= -->
  <header class="header">
    <div class="name">LE TUAN ANH</div>
    <div class="headline">Senior Software Engineer &middot; Backend &amp; Platform Specialist</div>
    <div class="contact-line">
      Ho Chi Minh City, Vietnam (UTC+7)
      <span class="sep">|</span>
      <a href="mailto:vesviet@gmail.com">vesviet@gmail.com</a>
      <span class="sep">|</span>
      <a href="https://tanhdev.com/">tanhdev.com</a>
      <span class="sep">|</span>
      <a href="https://www.linkedin.com/in/vesviet">linkedin.com/in/vesviet</a>
      <span class="sep">|</span>
      <a href="https://github.com/vesviet">github.com/vesviet</a>
    </div>
  </header>

  <section class="section">
    <h2 class="section-title">Professional Summary</h2>
    <p class="summary-text">
      Senior Software Engineer with <strong>18+ years</strong> of hands-on experience (since Dec 2008) architecting and operating scalable web platforms, e-commerce systems, and distributed architectures. Specialized in <strong>backend architecture</strong>, <strong>Go (Golang) microservices</strong>, <strong>Magento 2 platform engineering</strong>, and <strong>Kubernetes / GitOps</strong>. Proven track record migrating legacy PHP monoliths to Go microservices with zero downtime, tuning high-traffic data and caching pipelines, and integrating AI-assisted engineering workflows (Claude Code, MCP, A2A 1.0 agent skills, deterministic AST quality gates).
    </p>
  </section>

  <section class="section">
    <h2 class="section-title">Core Technical Skills</h2>
    <div class="skills-list">
      <div class="skill-row"><span class="skill-label">Languages:</span> Go (1.25+), PHP (8.1&ndash;8.3), TypeScript, JavaScript (Node.js), Python, SQL</div>
      <div class="skill-row"><span class="skill-label">Backend &amp; Frameworks:</span> Kratos (Go), Laravel / Lumen, Magento 2, AdonisJS, FastAPI, Vue 3, Next.js, Flutter</div>
      <div class="skill-row"><span class="skill-label">Data &amp; Caching:</span> MySQL (8.4 LTS, <code>gh-ost</code>), PostgreSQL, Redis (7.4+), Elasticsearch, MongoDB</div>
      <div class="skill-row"><span class="skill-label">Cloud &amp; Infrastructure:</span> Kubernetes (EKS / K3s), AWS (ECS, EKS, EC2, RDS, S3), Cloudflare Workers, Docker, Linux</div>
      <div class="skill-row"><span class="skill-label">Architecture &amp; Messaging:</span> Microservices, Strangler Fig, Event-Driven (RabbitMQ, Kafka, Dapr, NATS), Saga &amp; Outbox, OR-Tools/OSRM VRP, gRPC, REST</div>
      <div class="skill-row"><span class="skill-label">DevOps &amp; Observability:</span> ArgoCD (GitOps), GitLab CI/CD, GitHub Actions, Bitbucket Pipelines, Prometheus, Grafana, Jaeger, OTel</div>
      <div class="skill-row"><span class="skill-label">AI &amp; Agentic Tooling:</span> Claude Code, Model Context Protocol (MCP), A2A 1.0, Agent Skills Governance, AST Gates</div>
    </div>
  </section>

  <section class="section">
    <h2 class="section-title">Work Experience</h2>

    <article class="job">
      <div class="job-header">
        <div>
          <span class="job-title">Senior Engineer</span> &mdash; <span class="job-company">Lotte Innovate</span>
        </div>
        <span class="job-meta">Dec 2025 &ndash; Present &middot; Ho Chi Minh City</span>
      </div>
      <div class="job-submeta">Full-time &middot; Omnichannel Fulfillment (DMS) &amp; E-Commerce Platform</div>
      <ul class="bullets">
        <li>Engineered and optimized a 15-service omnichannel Delivery Management &amp; OMS platform (Laravel/Lumen, AdonisJS/TypeScript, Python FastAPI/Go, Vue 3, Flutter) integrating marketplace channels (Shopee, Grab) and 3PL carriers (GreenSM, Ahamove, GrabExpress) on AWS ECS.</li>
        <li>Built resilient async order, warehouse wave-picking, and COD settlement pipelines backed by RabbitMQ quorum queues, Kafka, Redis, multi-schema MySQL (<code>gh-ost</code> online migrations), and OR-Tools/OSRM VRP dispatch, alongside Magento 2 data-pipeline tuning.</li>
        <li>Integrated AI coding agents (Claude Code + MCP) into engineering workflows for feature scaffolding, unit-test generation, and AI-assisted code review gated by deterministic AST checks before merge.</li>
        <li>Applied LLM-assisted SQL profiling and log triage to accelerate production root-cause isolation, while maintaining <code>@vesviet/agent-skills</code>.</li>
      </ul>
      <div class="tech-line"><strong>Tech:</strong> Laravel, Lumen, AdonisJS, TypeScript, Python (FastAPI), Go, Magento 2, Vue 3, Flutter, MySQL, MongoDB, Redis, RabbitMQ, Kafka, OR-Tools/OSRM, AWS (ECS, EC2, RDS, S3), Docker, Claude Code, MCP.</div>
    </article>

    <article class="job">
      <div class="job-header">
        <div>
          <span class="job-title">Senior Engineer</span> &mdash; <span class="job-company">Vigo Retail</span>
        </div>
        <span class="job-meta">Sep 2021 &ndash; Oct 2025 &middot; Ho Chi Minh City</span>
      </div>
      <div class="job-submeta">Full-time &middot; B2B &amp; B2C E-Commerce Platforms</div>
      <ul class="bullets">
        <li>Designed and developed scalable RESTful APIs handling <strong>millions of requests per month</strong> for high-traffic B2B and B2C e-commerce platforms.</li>
        <li>Led migration of monolithic PHP applications to <strong>Golang-based microservices</strong> on AWS EKS, reducing average API latency by <strong>35%</strong>.</li>
        <li>Architected and implemented CI/CD pipelines (GitLab CI + GitHub Actions), achieving <strong>zero-downtime deployments</strong> across EKS clusters.</li>
        <li>Optimized SQL queries and Redis caching layers, improving overall system performance by <strong>40%</strong>.</li>
        <li>Mentored a team of 3 junior developers, conducting code reviews and establishing shared engineering standards.</li>
      </ul>
      <div class="tech-line"><strong>Tech:</strong> Go, PHP, Magento 2, Laravel, Kubernetes (EKS), Docker, PostgreSQL, MySQL, Redis, GitLab CI/CD.</div>
    </article>
  </section>

  <!-- ========================= PAGE 2 ========================= -->
  <div class="page-break"></div>

  <section class="section">
    <h2 class="section-title">Work Experience (Continued)</h2>

    <article class="job">
      <div class="job-header">
        <div>
          <span class="job-title">Magento 2 Backend Developer</span> &mdash; <span class="job-company">SnapMart Inc.</span>
        </div>
        <span class="job-meta">Apr 2020 &ndash; Sep 2021 &middot; Remote</span>
      </div>
      <div class="job-submeta">Full-time &middot; Grocery E-Commerce (landers.ph)</div>
      <ul class="bullets">
        <li>Developed custom Magento 2 extensions across catalog, payment, and checkout flows for <a href="https://landers.ph">landers.ph</a>, serving the Philippine grocery e-commerce market.</li>
        <li>Implemented unit testing practices and improved automated test coverage to reduce production regression rates.</li>
        <li>Diagnosed and resolved complex transactional issues across payment gateways, order checkout, and inventory synchronization modules.</li>
      </ul>
      <div class="tech-line"><strong>Tech:</strong> Magento 2, PHP, AWS (EC2, RDS, S3, EKS), Docker, Git.</div>
    </article>

    <article class="job">
      <div class="job-header">
        <div>
          <span class="job-title">Solution Architect</span> &mdash; <span class="job-company">ICM Factory Direct</span>
        </div>
        <span class="job-meta">Apr 2019 &ndash; Present &middot; Part-time / Advisory</span>
      </div>
      <div class="job-submeta">Part-time / Advisory &amp; Maintenance &middot; Regna.com &amp; Mobile Commerce</div>
      <ul class="bullets">
        <li>Architected and maintained the full-stack Magento 2 commerce platform for <a href="https://regna.com">Regna.com</a> on AWS infrastructure.</li>
        <li>Designed RESTful backend APIs powering cross-platform mobile applications (Rb39, Elite) with Flutter-based UI.</li>
        <li>Oversee technical maintenance, release stability, and cloud infrastructure operations in an ongoing part-time advisory capacity.</li>
      </ul>
      <div class="tech-line"><strong>Tech:</strong> Magento 2, PHP, Flutter, AWS (EC2, RDS, S3), Docker.</div>
    </article>

    <article class="job">
      <div class="job-header">
        <div>
          <span class="job-title">Earlier Career (Foundational Software Engineering)</span>
        </div>
        <span class="job-meta">Dec 2008 &ndash; Apr 2019</span>
      </div>
      <div class="earlier-list">
        <div class="earlier-row"><span class="earlier-period">Apr 2017 &ndash; Apr 2019</span> <span class="earlier-role">PHP Developer, JV-IT Company</span> &mdash; Weather forecast map system for Japanese clients (Yii2, Node.js, PostgreSQL, AWS).</div>
        <div class="earlier-row"><span class="earlier-period">May 2015 &ndash; Apr 2017</span> <span class="earlier-role">Magento Developer, Skyfronts</span> &mdash; Multi-site Magento 1 &amp; 2 e-commerce development and Linux server administration.</div>
        <div class="earlier-row"><span class="earlier-period">Apr 2011 &ndash; May 2015</span> <span class="earlier-role">PHP Developer, ToanCau Company</span> &mdash; Corporate platforms, online advertising apps, and mobile payment integrations.</div>
        <div class="earlier-row"><span class="earlier-period">Dec 2008 &ndash; Sep 2010</span> <span class="earlier-role">PHP Developer, VEC E-commerce Solution</span> &mdash; Web services, e-commerce applications, and open-source PHP modules.</div>
      </div>
    </article>
  </section>

  <section class="section">
    <h2 class="section-title">Featured Architecture &amp; Open-Source Projects</h2>

    <article class="project">
      <div class="project-header">
        <span class="project-title">Composable E-Commerce Microservices Platform (21+ Services Reference Architecture)</span>
        <span class="project-links">
          <a href="https://github.com/vesviet/Composable-Commerce-Service-Architecture">GitHub</a> &middot;
          <a href="https://tanhdev.com/posts/architecting-21-service-ecommerce-golang-ddd/">Case Study</a>
        </span>
      </div>
      <div class="job-submeta">2025 &ndash; Present &middot; Personal / Reference Architecture</div>
      <ul class="bullets">
        <li>Designed a production-patterned composable commerce ecosystem of <strong>21+ independently deployable Go 1.25+ (Kratos)</strong> microservices spanning Core (Auth, RBAC, 25k+ SKU EAV Catalog), Commerce (Cart, Saga Checkout, Order, Payment), Operations (Multi-warehouse Inventory, Fulfillment, Shipping), and Engagement/Platform services.</li>
        <li>Enforces Clean Architecture (<code>API &rarr; Service &rarr; Biz &rarr; Data</code>), gRPC + REST dual transport with Wire DI, Dapr Pub/Sub + Transactional Outbox delivery, Saga rollback compensation, and ArgoCD GitOps on Kubernetes (K3s) with Prometheus, Grafana, and Jaeger.</li>
      </ul>
    </article>

    <article class="project">
      <div class="project-header">
        <span class="project-title">@vesviet/agent-skills &mdash; Enterprise Multi-Agent Engineering Pack</span>
        <span class="project-links">
          <a href="https://github.com/vesviet/agent-skills">GitHub</a> &middot;
          <a href="https://tanhdev.com/posts/architecting-enterprise-agent-skills-pack-a2a-context-engineering/">Case Study</a>
        </span>
      </div>
      <div class="job-submeta">2026 &ndash; Present &middot; Open Source</div>
      <ul class="bullets">
        <li>Versioned multi-agent engineering pack comprising <strong>40 specialized roles</strong>, <strong>199 skills</strong> (185 Core + 14 Overlays), <strong>29 workflows</strong>, and <strong>63 JSON Schema contracts</strong> with universal IDE adapters.</li>
        <li>Implements 6-layer prompt prefix caching for KV cache efficiency, A2A 1.0 structured handoffs, MCP discovery/validation, and fail-closed OWASP ASI01&ndash;10 policy boundaries.</li>
      </ul>
    </article>
  </section>

  <section class="section">
    <h2 class="section-title">Selected Technical Writing &amp; Architecture Advisories (tanhdev.com)</h2>
    <ul class="writing-list">
      <li><strong><a href="https://tanhdev.com/reading-map/">Architecture Reading Map</a> &amp; <a href="https://tanhdev.com/radar/">Tech Radar</a>:</strong> 68 long-form guides, 55 radar briefings, and 25 multi-part series on Go, Kubernetes, eBPF, Core Banking, and AI-Native systems.</li>
      <li><strong><a href="https://tanhdev.com/posts/go-microservices/">Go Microservices Architecture Guide</a></strong> &amp; <strong><a href="https://tanhdev.com/series/magento-migration-vietnam/moving-from-magento-to-microservices/">Zero-Downtime Magento-to-Microservices Blueprint</a>:</strong> Production runbooks for gRPC, Strangler Fig migrations, Debezium CDC, and goroutine leak profiling.</li>
    </ul>
  </section>

  <section class="section">
    <h2 class="section-title">Education</h2>
    <div class="edu-block">
      <span class="edu-degree">Diploma in Information Technology</span> &mdash; Industrial Economic and Technical College 2 (Sep 2005 &ndash; Aug 2008)<br>
      Coursework: Database Management (MS SQL, MySQL), Networking &amp; Server Administration, PHP, C/C++.
    </div>
  </section>

  <footer class="footer-note">
    <span>Le Tuan Anh &middot; Senior Software Engineer · Backend &amp; Platform Specialist</span>
    <span>Portfolio &amp; Advisory: <a href="https://tanhdev.com/hire/">tanhdev.com/hire/</a></span>
  </footer>

</body>
</html>
"""

RESUME_VI_HTML = """<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8">
<title>Lê Tuấn Anh — Senior Software Engineer · Backend &amp; Platform Specialist</title>
<style>
  @page {
    size: A4;
    margin: 11mm 13mm;
  }
  * {
    box-sizing: border-box;
    margin: 0;
    padding: 0;
  }
  html, body {
    font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif;
    font-size: 9.3pt;
    line-height: 1.38;
    color: #1F2937;
    background: #FFFFFF;
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }
  a {
    color: #1E3A5F;
    text-decoration: none;
  }
  .header {
    border-bottom: 2px solid #1E3A5F;
    padding-bottom: 8px;
    margin-bottom: 10px;
  }
  .name {
    font-size: 20pt;
    font-weight: 700;
    letter-spacing: 0.04em;
    color: #111827;
    line-height: 1.15;
  }
  .headline {
    font-size: 10.5pt;
    font-weight: 600;
    color: #1E3A5F;
    margin-top: 2px;
  }
  .contact-line {
    margin-top: 5px;
    font-size: 8.8pt;
    color: #374151;
    line-height: 1.4;
  }
  .contact-line span.sep {
    color: #9CA3AF;
    margin: 0 5px;
  }
  .section {
    margin-bottom: 10px;
  }
  .section-title {
    font-size: 10pt;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: #1E3A5F;
    border-bottom: 1px solid #CBD5E1;
    padding-bottom: 2px;
    margin-bottom: 6px;
  }
  .summary-text {
    color: #1F2937;
    text-align: left;
  }
  .skills-list {
    display: flex;
    flex-direction: column;
    gap: 3px;
  }
  .skill-row {
    font-size: 9pt;
    line-height: 1.35;
  }
  .skill-label {
    font-weight: 700;
    color: #111827;
    display: inline-block;
    min-width: 165px;
  }
  .job {
    margin-bottom: 9px;
    break-inside: avoid;
    page-break-inside: avoid;
  }
  .job-header {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 8px;
  }
  .job-title {
    font-size: 9.9pt;
    font-weight: 700;
    color: #111827;
  }
  .job-company {
    font-weight: 600;
    color: #1E3A5F;
  }
  .job-meta {
    font-size: 8.7pt;
    color: #4B5563;
    white-space: nowrap;
  }
  .job-submeta {
    font-size: 8.5pt;
    color: #4B5563;
    font-style: italic;
    margin-top: 1px;
    margin-bottom: 4px;
  }
  ul.bullets {
    margin-left: 15px;
  }
  ul.bullets li {
    margin-bottom: 2.5px;
  }
  .tech-line {
    font-size: 8.5pt;
    color: #374151;
    margin-top: 3px;
  }
  .tech-line strong {
    color: #111827;
  }
  .earlier-list {
    margin-top: 2px;
  }
  .earlier-row {
    font-size: 8.9pt;
    margin-bottom: 3px;
    line-height: 1.35;
  }
  .earlier-period {
    display: inline-block;
    min-width: 108px;
    font-weight: 600;
    color: #374151;
  }
  .earlier-role {
    font-weight: 600;
    color: #111827;
  }
  .page-break {
    page-break-before: always;
    break-before: page;
  }
  .project {
    margin-bottom: 8px;
    break-inside: avoid;
    page-break-inside: avoid;
  }
  .project-header {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 8px;
  }
  .project-title {
    font-size: 9.6pt;
    font-weight: 700;
    color: #111827;
  }
  .project-links {
    font-size: 8.5pt;
    color: #1E3A5F;
    white-space: nowrap;
  }
  .writing-list {
    margin-left: 15px;
  }
  .writing-list li {
    margin-bottom: 2px;
    font-size: 9pt;
  }
  .edu-block {
    font-size: 9.2pt;
    line-height: 1.4;
  }
  .edu-degree {
    font-weight: 700;
    color: #111827;
  }
  .footer-note {
    margin-top: 10px;
    padding-top: 5px;
    border-top: 1px solid #E5E7EB;
    font-size: 8.2pt;
    color: #6B7280;
    display: flex;
    justify-content: space-between;
  }
</style>
</head>
<body>

  <!-- ========================= TRANG 1 ========================= -->
  <header class="header">
    <div class="name">LÊ TUẤN ANH</div>
    <div class="headline">Senior Software Engineer &middot; Backend &amp; Platform Specialist</div>
    <div class="contact-line">
      TP. Hồ Chí Minh, Việt Nam (UTC+7)
      <span class="sep">|</span>
      <a href="mailto:vesviet@gmail.com">vesviet@gmail.com</a>
      <span class="sep">|</span>
      <a href="https://learn.tanhdev.com/">learn.tanhdev.com</a>
      <span class="sep">|</span>
      <a href="https://www.linkedin.com/in/vesviet">linkedin.com/in/vesviet</a>
      <span class="sep">|</span>
      <a href="https://github.com/vesviet">github.com/vesviet</a>
    </div>
  </header>

  <section class="section">
    <h2 class="section-title">Tóm Tắt Chuyên Môn</h2>
    <p class="summary-text">
      Kỹ sư Phần mềm Cấp cao (Senior Software Engineer) với <strong>hơn 18 năm</strong> kinh nghiệm thực chiến (từ 12/2008) trong thiết kế và vận hành các nền tảng web quy mô lớn, hệ thống thương mại điện tử và kiến trúc phân tán. Chuyên sâu về <strong>kiến trúc backend</strong>, <strong>Go (Golang) microservices</strong>, <strong>nền tảng Magento 2</strong> và <strong>Kubernetes / GitOps</strong>. Có kinh nghiệm trực tiếp dẫn dắt chuyển đổi monolith PHP sang Go microservices zero-downtime trên AWS EKS, tối ưu pipeline dữ liệu và caching chịu tải cao, cũng như tích hợp quy trình kỹ thuật hỗ trợ bởi AI (Claude Code, MCP, A2A 1.0 agent skills, cổng kiểm định AST).
    </p>
  </section>

  <section class="section">
    <h2 class="section-title">Kỹ Năng Kỹ Thuật Cốt Lõi</h2>
    <div class="skills-list">
      <div class="skill-row"><span class="skill-label">Ngôn ngữ:</span> Go (1.25+), PHP (8.1&ndash;8.3), TypeScript, JavaScript (Node.js), Python, SQL</div>
      <div class="skill-row"><span class="skill-label">Backend &amp; Frameworks:</span> Kratos (Go), Laravel / Lumen, Magento 2, AdonisJS, FastAPI, Vue 3, Next.js, Flutter</div>
      <div class="skill-row"><span class="skill-label">Cơ sở dữ liệu &amp; Cache:</span> MySQL (8.4 LTS, <code>gh-ost</code>), PostgreSQL, Redis (7.4+), Elasticsearch, MongoDB</div>
      <div class="skill-row"><span class="skill-label">Cloud &amp; Hạ tầng:</span> Kubernetes (EKS / K3s), AWS (ECS, EKS, EC2, RDS, S3), Cloudflare Workers, Docker, Linux</div>
      <div class="skill-row"><span class="skill-label">Kiến trúc &amp; Messaging:</span> Microservices, Strangler Fig, Event-Driven (RabbitMQ, Kafka, Dapr, NATS), Saga &amp; Outbox, OR-Tools/OSRM VRP, gRPC, REST</div>
      <div class="skill-row"><span class="skill-label">DevOps &amp; Observability:</span> ArgoCD (GitOps), GitLab CI/CD, GitHub Actions, Bitbucket Pipelines, Prometheus, Grafana, Jaeger, OTel</div>
      <div class="skill-row"><span class="skill-label">AI &amp; Agentic Tooling:</span> Claude Code, Model Context Protocol (MCP), A2A 1.0, Agent Skills Governance, AST Gates</div>
    </div>
  </section>

  <section class="section">
    <h2 class="section-title">Kinh Nghiệm Làm Việc</h2>

    <article class="job">
      <div class="job-header">
        <div>
          <span class="job-title">Senior Engineer</span> &mdash; <span class="job-company">Lotte Innovate</span>
        </div>
        <span class="job-meta">12/2025 &ndash; Hiện tại &middot; TP. Hồ Chí Minh</span>
      </div>
      <div class="job-submeta">Toàn thời gian &middot; Nền tảng Giao vận Đa kênh (DMS) &amp; Thương mại Điện tử</div>
      <ul class="bullets">
        <li>Phát triển và tối ưu hệ sinh thái DMS &amp; OMS 15 microservices đa kênh (Laravel/Lumen, AdonisJS/TypeScript, Python FastAPI/Go, Vue 3, Flutter) kết nối sàn (Shopee, Grab) và đơn vị vận chuyển 3PL (GreenSM, Ahamove, GrabExpress) trên AWS ECS.</li>
        <li>Xây dựng pipeline bất đồng bộ cho đơn hàng, wave-picking kho và đối soát COD bằng RabbitMQ quorum queues, Kafka, Redis, MySQL đa schema (<code>gh-ost</code>) và định tuyến VRP (OR-Tools/OSRM), song song tối ưu pipeline dữ liệu Magento 2.</li>
        <li>Tích hợp AI coding agents (Claude Code + MCP) vào quy trình kỹ thuật để scaffolding tính năng, sinh unit test và AI code review có cổng kiểm định AST trước khi merge.</li>
        <li>Ứng dụng LLM hỗ trợ profiling truy vấn SQL và log triage để rút ngắn thời gian cô lập nguyên nhân gốc (RCA), đồng thời duy trì gói chuẩn <code>@vesviet/agent-skills</code>.</li>
      </ul>
      <div class="tech-line"><strong>Công nghệ:</strong> Laravel, Lumen, AdonisJS, TypeScript, Python (FastAPI), Go, Magento 2, Vue 3, Flutter, MySQL, MongoDB, Redis, RabbitMQ, Kafka, OR-Tools/OSRM, AWS (ECS, EC2, RDS, S3), Docker, Claude Code, MCP.</div>
    </article>

    <article class="job">
      <div class="job-header">
        <div>
          <span class="job-title">Senior Engineer</span> &mdash; <span class="job-company">Vigo Retail</span>
        </div>
        <span class="job-meta">09/2021 &ndash; 10/2025 &middot; TP. Hồ Chí Minh</span>
      </div>
      <div class="job-submeta">Toàn thời gian &middot; Nền tảng Thương mại Điện tử B2B &amp; B2C</div>
      <ul class="bullets">
        <li>Thiết kế và phát triển hệ thống RESTful API chịu tải <strong>hàng triệu requests/tháng</strong> cho các nền tảng thương mại điện tử B2B và B2C.</li>
        <li>Dẫn dắt quá trình chuyển đổi ứng dụng PHP monolith sang <strong>microservices viết bằng Golang</strong> trên AWS EKS, giúp giảm <strong>35%</strong> độ trễ API trung bình.</li>
        <li>Thiết kế và vận hành pipeline CI/CD (GitLab CI + GitHub Actions), đạt triển khai <strong>zero-downtime</strong> trên các cụm Kubernetes EKS.</li>
        <li>Tối ưu hóa truy vấn SQL và tầng cache Redis, cải thiện hiệu năng tổng thể hệ thống thêm <strong>40%</strong>.</li>
        <li>Cố vấn kỹ thuật (mentor) cho đội ngũ 3 lập trình viên junior, thực hiện code review và chuẩn hóa quy chuẩn kỹ thuật.</li>
      </ul>
      <div class="tech-line"><strong>Công nghệ:</strong> Go, PHP, Magento 2, Laravel, Kubernetes (EKS), Docker, PostgreSQL, MySQL, Redis, GitLab CI/CD.</div>
    </article>
  </section>

  <!-- ========================= TRANG 2 ========================= -->
  <div class="page-break"></div>

  <section class="section">
    <h2 class="section-title">Kinh Nghiệm Làm Việc (Tiếp Theo)</h2>

    <article class="job">
      <div class="job-header">
        <div>
          <span class="job-title">Magento 2 Backend Developer</span> &mdash; <span class="job-company">SnapMart Inc.</span>
        </div>
        <span class="job-meta">04/2020 &ndash; 09/2021 &middot; Remote</span>
      </div>
      <div class="job-submeta">Toàn thời gian &middot; Thương mại Điện tử Bán lẻ (<a href="https://landers.ph">landers.ph</a>)</div>
      <ul class="bullets">
        <li>Phát triển các custom Magento 2 extensions cho danh mục sản phẩm, thanh toán và quy trình checkout phục vụ thị trường bán lẻ Philippines (<a href="https://landers.ph">landers.ph</a>).</li>
        <li>Chuẩn hóa quy trình viết unit test và nâng cao độ phủ kiểm thử tự động nhằm giảm tỷ lệ lỗi hồi quy trên production.</li>
        <li>Phân tích và xử lý các lỗi giao dịch phức tạp ở cổng thanh toán, luồng đặt hàng và đồng bộ tồn kho.</li>
      </ul>
      <div class="tech-line"><strong>Công nghệ:</strong> Magento 2, PHP, AWS (EC2, RDS, S3, EKS), Docker, Git.</div>
    </article>

    <article class="job">
      <div class="job-header">
        <div>
          <span class="job-title">Solution Architect</span> &mdash; <span class="job-company">ICM Factory Direct</span>
        </div>
        <span class="job-meta">04/2019 &ndash; Hiện tại &middot; Bán thời gian / Cố vấn</span>
      </div>
      <div class="job-submeta">Cố vấn Kiến trúc &amp; Bảo trì &middot; Regna.com &amp; Mobile Commerce</div>
      <ul class="bullets">
        <li>Thiết kế kiến trúc giải pháp và vận hành toàn diện nền tảng Magento 2 cho <a href="https://regna.com">Regna.com</a> trên hạ tầng AWS.</li>
        <li>Thiết kế các RESTful backend API phục vụ ứng dụng di động đa nền tảng (Rb39, Elite) sử dụng Flutter UI.</li>
        <li>Giám sát bảo trì kỹ thuật, độ ổn định phát hành và vận hành hạ tầng cloud theo mô hình cố vấn dài hạn.</li>
      </ul>
      <div class="tech-line"><strong>Công nghệ:</strong> Magento 2, PHP, Flutter, AWS (EC2, RDS, S3), Docker.</div>
    </article>

    <article class="job">
      <div class="job-header">
        <div>
          <span class="job-title">Giai Đoạn Trước Đó (Nền tảng Kỹ thuật Phần mềm)</span>
        </div>
        <span class="job-meta">12/2008 &ndash; 04/2019</span>
      </div>
      <div class="earlier-list">
        <div class="earlier-row"><span class="earlier-period">04/2017 &ndash; 04/2019</span> <span class="earlier-role">PHP Developer, JV-IT Company</span> &mdash; Hệ thống bản đồ dự báo thời tiết cho khách hàng Nhật Bản (Yii2, Node.js, PostgreSQL, AWS).</div>
        <div class="earlier-row"><span class="earlier-period">05/2015 &ndash; 04/2017</span> <span class="earlier-role">Magento Developer, Skyfronts</span> &mdash; Phát triển hệ thống e-commerce multi-site Magento 1 &amp; 2 và quản trị máy chủ Linux.</div>
        <div class="earlier-row"><span class="earlier-period">04/2011 &ndash; 05/2015</span> <span class="earlier-role">PHP Developer, ToanCau Company</span> &mdash; Nền tảng doanh nghiệp, ứng dụng quảng cáo trực tuyến và tích hợp thanh toán di động.</div>
        <div class="earlier-row"><span class="earlier-period">12/2008 &ndash; 09/2010</span> <span class="earlier-role">PHP Developer, VEC E-commerce Solution</span> &mdash; Dịch vụ web, ứng dụng thương mại điện tử và các module PHP mã nguồn mở.</div>
      </div>
    </article>
  </section>

  <section class="section">
    <h2 class="section-title">Dự Án Kiến Trúc &amp; Mã Nguồn Mở Tiêu Biểu</h2>

    <article class="project">
      <div class="project-header">
        <span class="project-title">Composable E-Commerce Microservices Platform (Kiến trúc tham chiếu 21+ Services)</span>
        <span class="project-links">
          <a href="https://github.com/vesviet/Composable-Commerce-Service-Architecture">GitHub</a> &middot;
          <a href="https://learn.tanhdev.com/posts/architecting-21-service-ecommerce-golang-ddd/">Case Study</a>
        </span>
      </div>
      <div class="job-submeta">2025 &ndash; Hiện tại &middot; Dự án Cá nhân / Kiến trúc Tham chiếu</div>
      <ul class="bullets">
        <li>Thiết kế hệ sinh thái thương mại điện tử phân tán gồm <strong>21+ microservices Go 1.25+ (Kratos)</strong> triển khai độc lập: Core (Auth, RBAC, Catalog EAV 25k+ SKU), Commerce (Cart, Saga Checkout, Order, Payment), Operations (Multi-warehouse Inventory, Fulfillment, Shipping) và Platform.</li>
        <li>Tuân thủ Clean Architecture (<code>API &rarr; Service &rarr; Biz &rarr; Data</code>), gRPC + REST song song với Wire DI, Dapr Pub/Sub + Transactional Outbox, Saga rollback compensation và GitOps ArgoCD trên Kubernetes (K3s) kèm Prometheus, Grafana, Jaeger.</li>
      </ul>
    </article>

    <article class="project">
      <div class="project-header">
        <span class="project-title">@vesviet/agent-skills &mdash; Enterprise Multi-Agent Engineering Pack</span>
        <span class="project-links">
          <a href="https://github.com/vesviet/agent-skills">GitHub</a> &middot;
          <a href="https://learn.tanhdev.com/posts/architecting-enterprise-agent-skills-pack-a2a-context-engineering/">Case Study</a>
        </span>
      </div>
      <div class="job-submeta">2026 &ndash; Hiện tại &middot; Mã nguồn mở</div>
      <ul class="bullets">
        <li>Gói kỹ thuật đa tác nhân có phiên bản gồm <strong>40 vai trò chuyên biệt</strong>, <strong>199 skills</strong> (185 Core + 14 Overlays), <strong>29 workflows</strong> và <strong>63 JSON Schema contracts</strong> tương thích đa IDE.</li>
        <li>Áp dụng 6-layer prompt prefix caching, giao thức A2A 1.0 structured handoffs, MCP discovery/validation và ranh giới chính sách fail-closed chuẩn OWASP ASI01&ndash;10.</li>
      </ul>
    </article>
  </section>

  <section class="section">
    <h2 class="section-title">Ấn Phẩm Kỹ Thuật &amp; Tài Liệu Kiến Trúc (learn.tanhdev.com)</h2>
    <ul class="writing-list">
      <li><strong><a href="https://learn.tanhdev.com/reading-map/">Architecture Reading Map</a> &amp; <a href="https://learn.tanhdev.com/radar/">Tech Radar</a>:</strong> 69 bài phân tích chuyên sâu, 91 bản tin radar và 25 series nhiều kỳ về Go, Kubernetes, eBPF, Core Banking và hệ thống AI-Native.</li>
      <li><strong><a href="https://learn.tanhdev.com/posts/go-microservices/">Cẩm nang Kiến trúc Go Microservices</a></strong> &amp; <strong><a href="https://learn.tanhdev.com/series/magento-migration-vietnam/moving-from-magento-to-microservices/">Lộ trình Chuyển đổi Magento sang Microservices Zero-Downtime</a>:</strong> Runbook thực chiến về gRPC, Strangler Fig, Debezium CDC và profiling rò rỉ goroutine.</li>
    </ul>
  </section>

  <section class="section">
    <h2 class="section-title">Học Vấn</h2>
    <div class="edu-block">
      <span class="edu-degree">Cao đẳng Công nghệ Thông tin</span> &mdash; Trường Cao đẳng Kinh tế Kỹ thuật Công nghiệp 2 (09/2005 &ndash; 08/2008)<br>
      Môn học trọng tâm: Quản trị Cơ sở dữ liệu (MS SQL, MySQL), Mạng &amp; Quản trị Máy chủ, PHP, C/C++.
    </div>
  </section>

  <footer class="footer-note">
    <span>Lê Tuấn Anh &middot; Senior Software Engineer · Backend &amp; Platform Specialist</span>
    <span>Hồ sơ &amp; Hợp tác: <a href="https://learn.tanhdev.com/hire/">learn.tanhdev.com/hire/</a></span>
  </footer>

</body>
</html>
"""


def verify_pdf_binary(path: Path) -> tuple[int, str]:
    data = path.read_bytes()
    assert data.startswith(b"%PDF-1."), f"Bad PDF header: {data[:10]!r}"
    lines = data.split(b"\n", 3)
    assert len(lines) >= 2 and lines[1].startswith(b"%"), "Missing line 2 binary comment"
    assert any(b >= 128 for b in lines[1]), "Missing high-ASCII bytes on line 2"
    tail = data[-128:]
    assert b"%%EOF" in tail and b"startxref" in tail, "Missing %%EOF or startxref in tail"
    assert b"xref" in data or b"/XRef" in data, "Missing xref/XRef"
    assert b"/Root" in data and b"/Pages" in data, "Missing /Root or /Pages"
    size = len(data)
    assert 50_000 < size < 2_000_000, f"Size {size} out of bounds (50KB..2MB)"
    pages = len(re.findall(rb"/Type\s*/Page\b(?!s)", data))
    digest = hashlib.sha256(data).hexdigest()
    return pages, digest


def launch_browser(p):
    """Launch Playwright Chromium cleanly, falling back to Chrome/Edge or installed ms-playwright binary."""
    try:
        return p.chromium.launch(headless=True)
    except Exception:
        for ch in ("chrome", "msedge"):
            try:
                return p.chromium.launch(headless=True, channel=ch)
            except Exception:
                pass
        local_app = Path.home() / "AppData" / "Local" / "ms-playwright"
        for exe in sorted(local_app.glob("chromium_headless_shell-*/chrome-headless-shell-win64/chrome-headless-shell.exe"), reverse=True):
            return p.chromium.launch(headless=True, executable_path=str(exe))
        raise


def _find_chrome_executable() -> str | None:
    candidates = [
        shutil.which("google-chrome"),
        shutil.which("chromium"),
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
    ]
    for c in candidates:
        if c and Path(c).exists():
            return c
    cache_dir = Path.home() / "Library" / "Caches" / "ms-playwright"
    for exe in sorted(cache_dir.glob("chromium_headless_shell-*/chrome-headless-shell-*/chrome-headless-shell"), reverse=True):
        return str(exe)
    return None


def render_html_to_pdf(html: str, out_pdf: Path) -> None:
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    if sync_playwright is not None:
        with sync_playwright() as p:
            browser = launch_browser(p)
            page = browser.new_page()
            page.set_content(html, wait_until="load")
            page.pdf(
                path=str(out_pdf),
                format="A4",
                print_background=True,
                display_header_footer=False,
                prefer_css_page_size=True,
            )
            browser.close()
        return

    chrome = _find_chrome_executable()
    if not chrome:
        raise RuntimeError("Neither Python playwright nor Chrome/Chromium binary was found.")
    with tempfile.NamedTemporaryFile("w", suffix=".html", encoding="utf-8", delete=False) as tf:
        tf.write(html)
        html_path = Path(tf.name)
    try:
        res = subprocess.run(
            [
                chrome,
                "--headless=new",
                "--disable-gpu",
                "--no-sandbox",
                "--no-pdf-header-footer",
                f"--print-to-pdf={out_pdf}",
                html_path.as_uri(),
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            raise RuntimeError(
                f"Chrome PDF export failed (exit {res.returncode}): {res.stderr.strip() or res.stdout.strip()}"
            )
    finally:
        html_path.unlink(missing_ok=True)


def main() -> int:
    render_html_to_pdf(RESUME_HTML, VESVIET_PDF)
    pages, digest = verify_pdf_binary(VESVIET_PDF)
    size = VESVIET_PDF.stat().st_size
    print(f"Generated {VESVIET_PDF}: {size} bytes, {pages} pages, SHA256={digest}")
    assert pages == 2, f"Expected exact 2 pages for EN CV, got {pages}"

    LEARN_PDF.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(VESVIET_PDF, LEARN_PDF)
    learn_digest = hashlib.sha256(LEARN_PDF.read_bytes()).hexdigest()
    assert learn_digest == digest, "SHA-256 mismatch after copying EN CV to learn"
    print(f"Synced EN CV to {LEARN_PDF}: SHA256={learn_digest}")

    render_html_to_pdf(RESUME_VI_HTML, LEARN_VI_PDF)
    vi_pages, vi_digest = verify_pdf_binary(LEARN_VI_PDF)
    vi_size = LEARN_VI_PDF.stat().st_size
    print(f"Generated {LEARN_VI_PDF}: {vi_size} bytes, {vi_pages} pages, SHA256={vi_digest}")
    assert vi_pages == 2, f"Expected exact 2 pages for VI CV, got {vi_pages}"
    return 0


if __name__ == "__main__":
    sys.exit(main())
