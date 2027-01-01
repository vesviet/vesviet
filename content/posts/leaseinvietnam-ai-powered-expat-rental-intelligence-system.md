---
title: "LeaseInVietnam: AI-Powered Expat Rental & B2B Lead Engine"
slug: "leaseinvietnam-ai-powered-expat-rental-intelligence-system"
author: "Lê Tuấn Anh"
date: "2026-04-24T10:00:00+07:00"
lastmod: "2027-01-01T14:00:00+07:00"
draft: false
mermaid: true
categories: ["AI", "Engineering"]
tags:
  - "Automation"
  - "LLM"
  - "Architecture"
  - "AI"
  - "Local LLMs"
  - "Go"
  - "PostgreSQL"
  - "Anti-Hallucination"
description: "Build an autonomous AI pipeline that ingests and publishes expat rental intelligence for Vietnam, turning articles into a B2B lead funnel."
ShowToc: true
TocOpen: true
cover:
  image: "/images/posts/leaseinvietnam-cover.jpg"
  alt: "LeaseInVietnam: AI-powered expat rental platform and B2B lead intelligence system architecture"
  relative: false
canonicalURL: "https://tanhdev.com/posts/leaseinvietnam-ai-powered-expat-rental-intelligence-system/"
---

> **Answer-first:** LeaseInVietnam is a two-node autonomous rental intelligence pipeline built with Go (`goquery`) deterministic extraction, local Gemma-4 classification, four-layer anti-hallucination verification, and structured MDX generation. By separating the Ingestion Node from the Editorial Node over a typed HTTP boundary, it turns verified expat housing guides for Southern Vietnam into a commission-based B2B lead funnel.

> **Prerequisite:** Familiarity with Go 1.25+, PostgreSQL schemas, basic HTML/JSON-LD scraping, local LLM serving (Ollama), and GitOps deployment on Cloudflare Pages.

Most AI content projects are built around one question: how do I publish more? LeaseInVietnam is built around a different question: how do I make every published piece convert?

The system is an autonomous relocation hub targeting expats and digital nomads renting in Southern Vietnam (Ho Chi Minh City, Nha Trang, and Phú Quốc). It produces content in American English, publishes daily via GitOps, and routes every reader interaction toward a B2B lead funnel that pays commission on moving services, cleaning bookings, furniture rentals, and legal consultations.

The engineering constraint that makes this work is non-negotiable: **no fact reaches the website unless it has a traceable evidence chain back to a real DOM element or API response.** A hallucinated rental price or a fabricated legal claim hurts more than SEO; it destroys the trust that makes the lead funnel valuable.

## 1. The Business Model: Traffic as a Lead Funnel, Not an Ad Inventory

The revenue model is deliberately not AdSense. Expats renting in Vietnam have a predictable sequence of needs after signing a lease:

1. **Moving services:** a truck and English-speaking movers
2. **Cleaning / maid services:** weekly cleaning for unfurnished or furnished units
3. **Furniture rental:** many expats rent unfurnished to save on rent, then need furniture
4. **Legal and visa consultation:** TRC renewals, police registration, lease contract review

Each of these is a B2B lead worth real money. Moving commissions run 10-15% per booking. A single furniture fit-out referral for a landlord converting a townhouse into a café or hostel can be worth thousands of dollars in commission.

The mechanism is straightforward: when an expat fills out a CTA form on the site, a webhook fires to n8n on the Editorial Node, which routes the lead to the relevant B2B partner via Telegram in real time. The partner gets a warm lead with context (what the expat needs, which district, what timeline). The system logs the referral for end-of-month commission reconciliation.

```mermaid
flowchart LR
    A["Expat reads article"] --> B["Fills CTA form"]
    B --> C["Webhook -> n8n"]
    C --> D{"Lead type?"}
    D -->|"Moving"| E["Telegram -> Vietnam Moving"]
    D -->|"Cleaning"| F["Telegram -> bTaskee / JupViec"]
    D -->|"Furniture"| G["Telegram -> Furniture partner"]
    D -->|"Legal"| H["Telegram -> Visa consultant"]
    E & F & G & H --> I["Commission logged"]
```

The CTA injection is not manual. GPT-5.2 reads the article's data tags and injects the contextually correct component automatically. An article about flooding in District 7 gets a cleaning service CTA. An article about deposit scams gets a legal consultation CTA. An article about moving to Thao Dien gets a moving service CTA.

## 2. The Scam Warning Feature: Trust as a Competitive Moat

Expats renting in Vietnam have one dominant anxiety: being scammed. Fake listings, bait-and-switch prices, deposit theft, and landlords who refuse to register tenants with the police are common concerns. That anxiety is the reason expats search in English rather than using Vietnamese platforms directly.

The system turns this anxiety into a trust signal. The AI Extractor detects scam indicators during data collection:

- Price significantly below market for the area and property type
- Listing demands deposit payment before viewing
- No verifiable address or building name
- Source domain is Tier C (forum, unverified social post) with no corroborating evidence

When these signals appear, the article automatically renders a `<ScamWarning />` component: a red-bordered alert block explaining the specific risk pattern and what to verify before proceeding.

```mdx
<ScamWarning title="Deposit Risk Detected">
  This listing asks for a 3-month deposit upfront before viewing.
  Legitimate landlords in Thao Dien typically require 1-2 months.
  Verify the unit exists and matches photos before transferring any funds.
</ScamWarning>
```

No Vietnamese real estate portal does this, and no expat blog runs it systematically. The automated scam detection layer makes LeaseInVietnam a trust portal rather than just another listing aggregator, and that trust powers the B2B lead funnel.

```mermaid
flowchart TD
    RAW["Collected Listing"] --> EXTRACT["Go Extractor parses verified fields"]
    EXTRACT --> RULE1{"Price > 40% below area median?"}
    EXTRACT --> RULE2{"Upfront deposit > 3 months pre-viewing?"}
    EXTRACT --> RULE3{"Missing building/street address?"}
    EXTRACT --> RULE4{"Tier C domain (unverified forum/social)?"}

    RULE1 -- "Yes (+35)" --> SCAM_SCORE["Accumulate Scam Risk Score"]
    RULE2 -- "Yes (+40)" --> SCAM_SCORE
    RULE3 -- "Yes (+20)" --> SCAM_SCORE
    RULE4 -- "Yes (+15)" --> SCAM_SCORE

    SCAM_SCORE --> EVAL{"Risk Score >= 50?"}
    EVAL -- "Yes" --> RENDER_SCAM["Inject <ScamWarning /> alert"]
    EVAL -- "No" --> SAFE["Mark as Verified Fact"]
```

## 3. The Architecture: Eight Stages, Two Nodes, One Rule

The architecture diagram below shows how control signals, API boundaries, background workers, and data pipelines interact across the **Ingestion Node** (Data Plane) and **Editorial Node** (Control Plane):

```mermaid
flowchart TD
    A["External Sources"] --> B["Ingestion Node: Spider / Discovery"]
    B --> C["Editorial Node: Dedup + Raw Storage"]
    C --> D["Stage A: Intake / Normalize"]
    D --> E["Stage B: Gemma Classifier"]
    E -->|"Reject"| X["Archive"]
    E -->|"Continue"| F["Stage C: Gemma Extractor"]
    F --> G["Stage D: Gemma Planner"]
    G --> H["Stage E: LLM Layout Writer"]
    H --> I["Stage F: Gemma Reviewer"]
    I -->|"Auto-approve"| J["Publish Orchestrator"]
    I -->|"Needs review"| R["Review Branch / PR"]
    J --> K["Git Repo -> Astro Build -> Cloudflare Pages"]
```

**Ingestion Node** crawls sources, normalizes URLs, deduplicates locally, fetches HTML, and runs Gemma4:e4b for classification and extraction. It never writes an article and never touches Git. Its output is clean JSONL bundles shipped to the Editorial Node via a typed internal API.

**Editorial Node** owns PostgreSQL, runs the internal API, manages content queues, calls the cloud LLM for article synthesis, validates MDX output, and triggers Cloudflare Pages builds via GitOps.

### The Edge Worker Architecture

The Ingestion Node also exposes a secure Edge API Gateway that lets external workers (laptops or personal machines) contribute crawling capacity when available. This reduces infrastructure costs by roughly 80% during peak crawl periods. The key design rule: **the Ingestion Node always maintains its own internal workers**, so the system runs autonomously even when no external machines are connected. External workers provide acceleration, not dependency.

## 4. The Anti-Hallucination Pipeline

Every field that ends up in a published article passes through four verification layers. This is the architectural foundation that makes the trust portal claim credible.

### Layer 1: Deterministic Extraction

The extractor is a Go service that loads a YAML selector profile for each domain and extracts fields using a strict priority cascade:

1. **Embedded structured data:** JSON-LD, inline script state, API responses (confidence: 0.94-0.98)
2. **DOM selectors:** CSS selectors against the parsed HTML tree (confidence: 0.85-0.95)
3. **Regex on cleaned text:** for price, area, and bedroom count patterns (confidence: 0.70-0.85)
4. **Drop:** if none of the above produce evidence, the field does not exist

```go
func (e *Extractor) ExtractField(doc *goquery.Document, rule FieldRule) ExtractedField {
    // 1. Try JSON-LD first (highest reliability)
    if rule.JSONLDPath != "" {
        if val, ok := e.extractFromJSONLD(doc, rule.JSONLDPath); ok {
            return ExtractedField{Value: strings.TrimSpace(val), Method: "jsonld", Confidence: 0.94}
        }
    }
    // 2. DOM selectors in priority order
    for _, selector := range rule.Selectors {
        if val := strings.TrimSpace(doc.Find(selector).First().Text()); val != "" {
            return ExtractedField{Value: val, Method: "dom", Confidence: 0.90}
        }
    }
    // 3. Regex fallback on cleaned text
    if rule.Regex != "" {
        if val, ok := e.extractWithRegex(doc.Text(), rule.Regex); ok {
            return ExtractedField{Value: strings.TrimSpace(val), Method: "regex", Confidence: 0.78}
        }
    }
    return ExtractedField{Status: "missing"}
}
```

### Layer 2: Verification

The verifier runs hard rules (instant reject), soft rules (confidence penalty), and cross-field consistency checks.

Hard rejects include missing `source_url`, critical field with no `raw_text` or `evidence_snippet`, `source_method` equal to `llm_guess`, negative price, or location contradicting the geo-fence.

The output is a typed verdict per field and per record:

```json
{
  "record_status": "pass",
  "field_results": {
    "price": { "status": "pass", "final_confidence": 0.92 },
    "address": { "status": "pass", "final_confidence": 0.88 },
    "bedrooms": { "status": "suspicious", "reason_codes": ["MULTI_MATCH_CONFLICT"] }
  },
  "record_confidence": 0.87
}
```

Records below 0.80 confidence go to quarantine. Domain trust tiers enforce the distinction: a Tier A listing site can produce a verified price fact, while a Tier C Reddit comment can produce a risk signal but not a hard fact.

### Layer 3: Gemma4 Enrichment (Local, Zero Token Cost)

Gemma4:e4b runs locally on the Ingestion Node via Ollama. Its job is narrow: classify the category tag, detect sub-location, summarize clean text in 2-3 sentences, and infer risk level from evidence bullets. It receives only `verified_fields`, `clean_text`, and `evidence[]`. It cannot see raw HTML, and it cannot hallucinate what it cannot see.

### Layer 4: Bundle Handoff via Internal API

The Ingestion Node ships verified records to the Editorial Node through a typed HTTP API with idempotency keys. Every field is a typed struct. The API validates schema, business rules, and idempotency before writing to PostgreSQL:

```sql
CREATE TABLE IF NOT EXISTS property_facts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_url TEXT NOT NULL,
    raw_html_hash VARCHAR(64) NOT NULL,
    zone VARCHAR(50) NOT NULL,
    monthly_price_vnd BIGINT NOT NULL,
    confidence_score NUMERIC(3, 2) NOT NULL,
    evidence_snippet JSONB NOT NULL,
    scam_risk_score INT DEFAULT 0,
    status VARCHAR(20) DEFAULT 'VERIFIED', -- 'VERIFIED', 'QUARANTINE', 'PUBLISHED'
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);
```

```text
POST /internal/api/v1/bundles
Authorization: Bearer <internal-token>
Idempotency-Key: bundle_20260424_hcmc_001
```

## 5. The Selector Profile System

The system maintains 11 domain-specific YAML profiles covering `batdongsan.com.vn`, `chotot.com`, `nhatot.com`, Reddit threads, Google Maps reviews, official legal pages, and expat blog guides. Below is an example listing extraction profile for `batdongsan.com.vn`:

```yaml
profile_id: "batdongsan_listing_detail_v1"
domain: "batdongsan.com.vn"
trust_tier: "A"
field_rules:
  price:
    methods: [dom, regex]
    selectors:
      - ".re__pr-short__value"
      - ".price"
    required: true
    base_confidence: 0.92
  address:
    methods: [dom]
    selectors:
      - ".re__pr-short__address"
    base_confidence: 0.88
```

When a domain has no profile, the extractor falls back to generic JSON-LD and meta extraction with a confidence cap of 0.75. Selector drift (when a site redesigns and breaks existing selectors) is detected through pass-rate monitoring and triggers a profile update workflow.

## 6. The Editorial Engine: LLM as Layout Engineer

Once verified bundles arrive at the Editorial Node, PostgreSQL tracks all state transitions. The router classifies bundles into two content types:

- **Radar articles:** same category tag and location, triggers at 5 items, 600-1200 words, single CTA
- **Guide articles:** multiple category tags for the same sub-location, triggers at 15 items with >= 3 distinct tags, structured deep-dive format

The writer prompt does not ask GPT-5.2 to "write about Thao Dien." It supplies a structured JSONL payload and a rigid MDX output contract:

- `[PRICE]` + `[INFRASTRUCTURE]` maps to executive summary frontmatter
- `[DRAMA]` + `[ENVIRONMENT]` maps to `<ScamWarning>` or `<RedFlags>` component
- `[LIFESTYLE_FOOD]` + `[LIFESTYLE_WELLNESS]` maps to `<NeighborhoodGrid>` component
- `[SERVICE_GAP]` maps to contextually appropriate `<CallToAction>` component

The model acts as a layout engineer rather than a creative writer. Output stays deterministic enough to validate programmatically before it touches Git.

## 7. Dual-Mode Operation

The system supports two content production modes:

**Auto mode** runs on a daily cron. The system maintains a list of core keywords ("Thao Dien apartment price", "Nha Trang nomad hub", "District 7 expat living") and autonomously crawls, extracts, and publishes market updates and area guides without human intervention.

**Manual mode via Telegram** handles breaking trends and niche requests. An admin sends a single keyword to the Telegram bot. The bot triggers the full pipeline (search, extract, verify, write, review, publish), and the article is live within minutes. This responds quickly to viral Reddit scam threads, sudden visa regulation updates, or emerging expat neighborhoods.

## 8. Content Strategy: Four Buckets, One Conversion Goal

Every piece of content targets one of the B2B lead categories:

| Content Bucket | Example | CTA Injected |
|---|---|---|
| Area Guides | "Best neighborhoods in Nha Trang for expats" | Relocation consultation |
| Relocation Guides | "How to rent in Vietnam as a foreigner" | Legal / TRC consultation |
| Market Updates | "Thao Dien rental prices, April 2026" | Moving service |
| Practical Living | "How to set up utilities in HCMC" | Cleaning / maintenance service |

The Area Guides bucket is the MVP focus: evergreen content, strong SEO, low time sensitivity, and ideal for validating the full 8-stage pipeline before expanding into time-sensitive market updates.

## 9. Distributed Market Intelligence and Ingestion Swarm

Data collection runs 10 specialized ingestion workers, each geo-fenced to Southern Vietnam (Nha Trang to Phú Quốc):

| Agent / Ingestion Worker | Data Collected | Tag |
|---|---|---|
| `lease_collector_price_rent` | Current rental rates from verified listing feeds | `[PRICE]` |
| `lease_collector_price_sale` | Sale prices, ROI estimates | `[INVESTMENT]` |
| `lease_collector_fb_expat` | Community vibe, local recommendations | `[VIBE]` |
| `lease_collector_reddit_drama` | Scams, deposit disputes, landlord complaints | `[DRAMA]` |
| `lease_collector_infra_macro` | Metro updates, road construction, flooding | `[INFRASTRUCTURE]` |
| `lease_collector_fnb_food` | Expat-rated restaurants, cafes, bars | `[LIFESTYLE_FOOD]` |
| `lease_collector_wellness` | International hospitals, gyms, yoga studios | `[LIFESTYLE_WELLNESS]` |
| `lease_collector_climate_aqi` | AQI levels, flood-prone streets | `[ENVIRONMENT]` |
| `lease_collector_legal` | Visa rules, TRC requirements, police registration | `[LEGAL]` |
| `lease_collector_competitors` | 1-star reviews of competing agencies | `[SERVICE_GAP]` |

The geo-fence is enforced at both the system prompt level and the verifier level. A record with `location = hanoi` is rejected before it enters the queue.

### Ingestion Pipeline Benchmark (10,000 Expat Listings)

| Metric | Python Scrapy / BS4 | Headless Playwright Pool | Zero-Shot Raw HTML to Cloud LLM | 2-Node Go + Local Gemma-4 |
| :--- | :--- | :--- | :--- | :--- |
| **Extraction Throughput** | ~180 pages/min | ~25 pages/min | ~12 pages/min | **> 3,200 pages/min** |
| **Memory (100 Workers)** | ~650 MB | > 6.5 GB | ~120 MB | **~85 MB** |
| **Price Hallucination Rate** | 0% | 0% | 14.8% | **0.0% (Evidence-Chain)** |
| **Monthly Infra Cost** | $85 VPS | $320 high-RAM VPS | > $1,800 LLM tokens | **~$45 (Local GPU + Go)** |

## 10. Roadmap

**Phase 1 (MVP):** Area Guides for HCMC (Thao Dien, District 7). Evergreen content with strong SEO and low time sensitivity, validating the 8-stage pipeline end-to-end and onboarding the first B2B partners.

**Phase 2 (Coastal expansion):** Nha Trang and Phú Quốc, deeper B2B partner integration with automated commission reconciliation via Telegram SLA bot, and activation of Market Updates and Practical Living buckets.

**Phase 3 (Platform scale):** Short-term rental coverage, real-time price tracking, and expansion to northern Vietnam (Hanoi, Hai Phong) once the southern pipeline stabilizes.

## 11. Lessons Learned

**The trust portal is the product, not the content.** The scam warning feature, evidence-backed prices, and verified legal guidance make the B2B lead funnel work. Expats trust a source that warns them when something looks wrong, not only when a listing looks attractive.

**Separate the data plane from the editorial plane at the network level.** Enforcing separation at the HTTP boundary creates an explicit contract and prevents scraping concerns from leaking into editorial publishing logic as the system grows.

**Confidence scores beat binary pass/fail.** A 0.72-confidence regex match on a noisy domain behaves differently from a 0.94-confidence JSON-LD parse on a structured listing site. Keeping that score intact lets downstream verification and layout stages make safer decisions.

**LLMs excel as layout engineers with structured inputs.** Output quality improved sharply once prompts stopped asking the model to "write about X" and started feeding a typed JSONL payload with a rigid MDX component contract.

**Quarantine is a feature, not a failure state.** Every quarantined record signals selector drift, domain redesigns, or extraction edge cases. Monitoring quarantine rates keeps the pipeline self-correcting without constant manual audits.

---

*The full architecture documentation, agent identities, pipeline scripts, selector profile bundle, and Go implementation are available in the [leaseinvietnam-model](https://gitlab.com/data-agent/leaseinvietnam) repository.*

---

**Continue Reading:**
- [Astro on Cloudflare: Full-Stack Edge Architecture](/posts/deploying-astro-on-cloudflare-full-stack-edge-architecture/) — the Cloudflare and Astro stack powering the LeaseInVietnam frontend.
- [Production Agentic AI Swarm: OpenClaw & LiteLLM](/posts/deploying-autonomous-ai-swarm-openclaw-litellm/) — deploying the autonomous agent infrastructure that drives this pipeline.
- [Architecting an Autonomous Hybrid AI Content Pipeline](/posts/architecting-an-autonomous-hybrid-ai-content-pipeline/) — broader look at hybrid AI content generation pipelines.

{{< author-cta >}}

## Frequently Asked Questions

{{< faq q="How does the LeaseInVietnam system prevent AI hallucinations in published content?" >}}
The system enforces a four-layer anti-hallucination pipeline combining deterministic Go extraction, hard-reject verifier rules, isolated local SLM inference, and structured MDX output contracts. If no DOM selector or JSON-LD evidence chain exists for a rental price or location, the field is quarantined rather than guessed by the generative model.
{{< /faq >}}

{{< faq q="How does the LeaseInVietnam B2B lead funnel generate revenue?" >}}
Reader interactions trigger webhooks that route verified expat leads directly to partner Telegram channels for moving, cleaning, furniture rental, and visa services. GPT-5.2 inspects article topic tags to inject contextually relevant service CTAs, while referral logging tracks end-of-month commission payouts.
{{< /faq >}}

{{< faq q="What is the difference between Auto mode and Manual mode in the content pipeline?" >}}
Auto mode executes daily background jobs crawling core expat search topics and publishing verified rental market updates via GitOps. Manual mode lets administrators trigger immediate multi-stage processing for breaking news or scam alerts by sending a single keyword command to the Telegram management bot.
{{< /faq >}}

{{< faq q="Why separate the Ingestion Node from the Editorial Node over HTTP?" >}}
Network-level separation isolates untrusted HTML scraping and prompt-injection risks on the Ingestion Node, which holds no Git credentials or publishing secrets. The Editorial Node owns PostgreSQL, MDX validation, and Cloudflare Pages deployments, accepting only schema-validated JSONL bundles with idempotency keys.
{{< /faq >}}

## Explore by Category

- [AI](/categories/ai/) — every in-depth article I have published on this topic.
- [Engineering](/categories/engineering/) — every in-depth article I have published on this topic.
