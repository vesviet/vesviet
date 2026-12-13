# EU AI Act Dec 2 C2PA Provenance, MCP Roadmap & Cloudflare Agentic Web

> **Domain:** AI, SLM & Agentic Systems | **Complexity:** Level 4/5 | **Status:** 2027 Production SOTA  
> **Key Anchors:** `EU AI Act Dec 2 / Art. 50`, `C2PA vs Watermarks`, `MCP 2026-07-28 -> 2027-03-30`, `OWASP AST10`, `Cloudflare /.well-known/search`, `Clef 2`

---

## 1. Problem Statement & Operational Context
The December 2, 2026 EU AI Act milestone pairs deepfake bans with synthetic-content marking mandates just as web edge layers shift from passive HTML pages toward structured Markdown agent search (`/.well-known/search`) and sub-100ms multimodal edge routers (`Clef 2`).

## 2. Core Provenance & Edge Protocol Invariants
1. **C2PA vs Watermarking Orthogonality**: C2PA cryptographically signs origin and edit history; watermarks (SynthID) indicate AI generation. CDN/social re-encoding strips C2PA metadata frequently, so absent manifests must be marked `unverified`, never treated as human origin. Pair with Art. 50 `<AIDisclosureBanner>`, `data-ai-generated`, and `DOMPurify`.
2. **MCP Roadmap & `OWASP AST10` Containment**: Next major MCP revision shifts to **March 30, 2027** while `2026-07-28` Stateless HTTP remains the production contract; enforce immutable skill hashes and block `AST03` Lethal Trifecta egress.
3. **Cloudflare Search for Agents & Clef 2 (`Dec 11, 2026`)**: `/.well-known/search` (`GET` / `QUERY`) returns ranked verbatim **Markdown** passages with `agent:*` HTML tags, while `@cf/cloudflare/clef-2` (Qwen4 MoE) emits typed schema decisions across text/JSON/32 images in ~100ms.

## 3. Ring Decision Summary
- **Adopt:** Art. 50 + Dec 2 C2PA marking, MCP `2026-07-28`, `OWASP AST10`.
- **Trial:** Cloudflare `/.well-known/search` Markdown discovery.
- **Assess (`2027-05-31`):** `@cf/cloudflare/clef-2` edge classification routing.

## 4. Agent Retrieval Guidance
- **Related Articles:** `/radar/2026-12/radar-2026-12-12-eu-ai-act-c2pa-mcp-roadmap-cf-agents/`, `/posts/deploying-astro-on-cloudflare-full-stack-edge-architecture/`.
