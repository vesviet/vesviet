---
title: "Privacy Policy for MarkTable (Browser Extension)"
date: "2026-11-29T12:00:00+07:00"
lastmod: "2026-11-29T12:00:00+07:00"
description: "Comprehensive Privacy Policy for MarkTable - Web Table & Virtual Grid to Excel (Microsoft Edge & Chromium Extension) published by Lê Tuấn Anh (tanhdev.com). Explaining 100% local-first extraction, optional webhook push, zero telemetry, and least-privilege MV3 permissions."
url: "/privacy-policy/marktable/"
showToc: true
TocOpen: true
author: "Lê Tuấn Anh"
cover:
  image: "/images/posts/privacy-policy.jpg"
  alt: "Privacy Policy for MarkTable"
noTranslation: true
canonicalURL: "https://tanhdev.com/privacy-policy/marktable/"
---

> *"Transparency, data minimization, and user sovereignty are fundamental principles of our engineering software."*

**Answer-first:** This Privacy Policy outlines the strict data protection and privacy standards of **MarkTable** (Web Table & Virtual Grid to Excel Extension for Microsoft Edge and Chromium browsers), published and maintained by **Lê Tuấn Anh** (`tanhdev.com`). MarkTable operates as a **100% local-first, zero-telemetry** extension that parses tables, cleans currencies/dates, and generates Excel (`.xlsx`) and CSV files locally on your device. We do not collect, harvest, store, or sell any webpage contents, personal data, or browsing history. For privacy inquiries, email **[vesviet@gmail.com](mailto:vesviet@gmail.com)**.

---

## 1. Overview & Privacy Commitment

MarkTable ("the Extension", "we", "our") is architected from the ground up as a **privacy-first, client-side utility**. Your corporate ERP tables, CRM exports, SharePoint lists, and research datasets remain entirely on your machine.

- **Publisher / Data Controller:** Lê Tuấn Anh (Senior Software Engineer · Backend & Platform Specialist at `tanhdev.com`)
- **Contact Email:** [vesviet@gmail.com](mailto:vesviet@gmail.com)
- **Extension Name:** MarkTable - Web Table & Virtual Grid to Excel
- **Target Stores:** Microsoft Edge Add-ons Store & Chrome Web Store (Manifest V3)

---

## 2. 100% Local-First Client-Side Processing

All core operations run completely inside your browser on your local device:

1. **On-Demand DOM Extraction**: Reading HTML `<table>` structures, ARIA grids, repeating `<div>` lists, virtual-scroll viewports, and multi-page tables occurs exclusively inside the active browser tab when you explicitly invoke MarkTable.
2. **Client-Side Data Cleaning & Workbook Compilation**: Currency normalization, date formatting, row deduplication, and generating `.xlsx`, UTF-8 BOM CSV, TSV, Markdown, and JSON outputs run 100% locally in memory using bundled JavaScript libraries.
3. **Zero External Server Dependency**: MarkTable operates no backend scraping servers, proxy relays, or cloud databases. **Zero bytes** of extracted table content leave your device during standard local extraction and file export.

---

## 3. Optional User-Configured Webhook Push

MarkTable provides an optional **Webhook Push** dialog enabling you to send structured JSON rows directly to an automation endpoint URL you manually specify (such as n8n, Make, Zapier, or your own internal API):

1. **Explicit User Action & Host Permission**: Outgoing HTTP `POST` requests only execute when you enter a valid `https://` endpoint URL (or `http://localhost` / `http://127.0.0.1` for local testing), explicitly grant browser runtime host access (`optional_host_permissions`), and click **Send**.
2. **Direct Browser-to-Endpoint Transmission**: Payloads are sent directly from your browser to your configured endpoint with no intermediate server owned or operated by `tanhdev.com`.
3. **Session-Only Auth Credentials**: Optional authentication headers (such as a `Bearer` token) entered in the Webhook modal are retained **strictly in temporary in-memory React state** for the active session and are **never persisted** to `chrome.storage.local` or `chrome.storage.sync`.

---

## 4. Zero Telemetry, Analytics, and Tracking

MarkTable enforces an absolute zero-tracking policy:

- **No Analytics SDKs**: We do not embed Google Analytics, Mixpanel, PostHog, Amplitude, or any user telemetry libraries inside the extension.
- **No Error Pings**: Diagnostic messages remain inside your local browser session and are never sent to external monitoring servers.
- **No Cookies or Fingerprinting**: MarkTable does not set, read, or track third-party cookies or device fingerprints.
- **No Browsing Activity Monitoring**: We do not monitor which websites you visit or which tables you extract.

---

## 5. Permissions Usage & Store Justification

MarkTable adheres strictly to the **Principle of Least Privilege** required by Microsoft Edge Partner Center and Chrome Web Store policies:

| Permission | Purpose & Technical Justification |
| :--- | :--- |
| `sidePanel` | Hosts the live table preview, Smart Cleaner controls, and export toolbar cleanly alongside your active tab. |
| `activeTab` | Grants temporary access strictly to the current active tab only upon explicit toolbar icon click or context menu invocation. |
| `scripting` | Injects the local table scanner (`content/scanner.js`) on demand upon user gesture, eliminating permanent `<all_urls>` background host permissions. |
| `storage` | Persists local UI preferences (Dark/Light theme, UTF-8 BOM, CSV Formula Guard) and user-saved Domain Recipes exclusively in `chrome.storage.local`. |
| `contextMenus` | Provides the right-click menu shortcut (*"Extract Table with MarkTable"*) on webpages. |
| `downloads` | Triggers local saving of generated `.xlsx`, `.csv`, and `.json` files directly to your computer. |
| `optional_host_permissions` (`https://*/*`, `http://*/*`) | Requested only at runtime when you explicitly approve connecting to an external Webhook origin or click *"Grant Access & Scan"* after switching tabs manually. |

---

## 6. Content Security Policy (CSP)

MarkTable enforces a strict Manifest V3 Content Security Policy:

```text
script-src 'self'; object-src 'self';
```

All extension UI, data cleaners, and Excel compilation scripts execute solely from locally packaged extension resources with zero remote code execution or `eval()`.

---

## 7. Data Retention & Deletion

- **Volatile In-Memory Datasets**: Extracted table rows reside only in temporary Side Panel memory during the active session and are discarded immediately when you close the panel or scan another page.
- **Complete Erasure**: Uninstalling MarkTable immediately and permanently removes all saved local preferences and Domain Recipes (`chrome.storage.local`) from your device.

---

## 8. Compliance & User Rights (COPPA, GDPR & CCPA/CPRA)

Because MarkTable collects no personal information or telemetry on remote servers:

- We do not sell, rent, or trade your personal information.
- Users worldwide retain complete local data sovereignty.

---

## 9. Contact & Transparency

If you have questions, feedback, or security inquiries regarding MarkTable:

- **Publisher / Maintainer:** Lê Tuấn Anh
- **Primary Contact Email:** [vesviet@gmail.com](mailto:vesviet@gmail.com)
- **Website:** [https://tanhdev.com/](https://tanhdev.com/)
- **Main Privacy Policy:** [https://tanhdev.com/privacy-policy/](https://tanhdev.com/privacy-policy/)
