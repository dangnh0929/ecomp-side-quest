# End-to-End Manuscript Consistency & 30-Page Budget Audit (`ecomp2027` — Day 10)

> **Audit Date:** `2026-12-25` | **Branch:** `ai_system` | **Overall Gate:** **PASS (MERGE-READY)**
> **Competition Ceiling:** Strict **`<= 30 A4 pages`** (`2 cm` margins, *標楷體* + *Times New Roman* `12 pt`, `1.15` spacing, **APA 7th Edition**, identical `.docx` + `.pdf`).

---

## 1. Master 30-Page Budget & Draft Readiness Ledger

| Section / Chapter | Owner | Budget (pp.) | Est. Rendered (pp.) | Prose Words | Tables | Figs | Eqns | Status |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **Abstract (摘要)** (`report/chapters/abstract.md`) | Co-authored (AI Lead Headlines) | 1.0 | **0.78** | 407 | 0 | 0 | 0 | READY (Within Budget) |
| **Ch. 2 — E-Business Tech & AI Innovation** (`report/chapters/chapter2_tech_and_innovation.md`) | Member 3 (AI Lead) | 3.0 | **3.02** | 1198 | 2 | 0 | 0 | READY (Within Budget) |
| **Ch. 3.3 — AI Optimization & Negotiation** (`report/chapters/chapter3_3_ai_formulation.md`) | Member 3 (AI Lead) | 3.5 | **2.83** | 773 | 2 | 1 | 6 | READY (Within Budget) |
| **Ch. 4.2 — Daily Crisis & Negotiation Case** (`report/chapters/chapter4_2_case_study.md`) | Member 3 (AI Lead) | 2.5 | **1.68** | 610 | 2 | 0 | 0 | READY (Within Budget) |
| **Ch. 4.3 — Quantitative ROI & Benchmarks** (`report/chapters/chapter4_3_quantitative_eval.md`) | Member 3 (AI Lead) | 2.5 | **2.09** | 401 | 1 | 3 | 0 | READY (Within Budget) |
| **Ch. 5 — Conclusion, Roadmap & APA 7 Refs** (`report/chapters/chapter5_conclusion_and_references.md`) | Co-authored (AI Lead + All) | 3.0 | **2.13** | 998 | 1 | 0 | 0 | READY (Within Budget) |
| Cover & Table of Contents | All (Team Lead) | 2.0 | *2.00 (reserved)* | — | — | — | — | Awaiting M1/M2 Merge |
| Ch. 1 — Industry Context & SAP Pain Points | Member 1 (Data Lead) | 3.0 | *3.00 (reserved)* | — | — | — | — | Awaiting M1/M2 Merge |
| Ch. 3.1–3.2 — Full-Stack Web/ERP Architecture | Member 2 (Web Lead) | 3.5 | *3.50 (reserved)* | — | — | — | — | Awaiting M1/M2 Merge |
| Ch. 3.4 — Synthetic Data Design & Disclosure | Member 1 (Data Lead) | 2.0 | *2.00 (reserved)* | — | — | — | — | Awaiting M1/M2 Merge |
| Ch. 4.1 — Interactive Web App UI Walkthrough | Member 2 (Web Lead) | 4.0 | *4.00 (reserved)* | — | — | — | — | Awaiting M1/M2 Merge |
| **TOTAL FULL MANUSCRIPT** | **All 3 Members** | **30.0 / 30.0** | **27.03 / 30.0** | — | — | — | — | **PASS (<= 30 pp.)** |

- **AI-Authored & Co-Authored Subtotal:** `12.53` estimated pages vs. `15.5` budgeted pages (`+2.97` pp. buffer).

---

## 2. Automated Cross-Chapter Verification Checks

1. **Frozen Headline Metrics Parity (`report/tables/` $\leftrightarrow$ Chapters):** **PASS** — `13` canonical benchmark figures checked across all 6 drafted Markdown files (`0` mismatches).
2. **APA 7th Edition Citation Parity & Alphabetical Order:** **PASS** — `10/10` peer-reviewed references matched 1-to-1 between in-text citations (Ch. 2–5) and Ch. 5.3 consolidated list (`0` errors).
3. **High-Resolution 300-DPI Report Figures (`report/figures/`):** **PASS** — all 3 figures verified at `300 DPI` (`3780 × 1560 px`).
4. **Mandatory `ecomp2027` Synthetic Data Disclosure:** **PASS** — explicit zero-confidentiality disclosure verified in `abstract.md`, `chapter4_3_quantitative_eval.md`, and `chapter5_conclusion_and_references.md`.

### Verified 300-DPI Figure Assets

| Figure File | Resolution (px) | DPI Metadata | Gate |
| :--- | :---: | :---: | :---: |
| `report/figures/fig4_x_cost_breakdown.png` | `3780 x 1560` | `300.0` | PASS |
| `report/figures/fig4_y_otd_big_vs_small.png` | `3780 x 1560` | `300.0` | PASS |
| `report/figures/fig4_z_negotiation_and_scalability.png` | `3780 x 1560` | `300.0` | PASS |

---

## 3. Final CERPS Word Template (`.docx` + `.pdf`) Merge Checklist (`Dec 26 – Dec 29`)

1. Download the official `ecomp2027` Word template (`投稿範本`) and verify margins (`2 cm`), fonts (*標楷體* / *Times New Roman* `12 pt`), and `1.15` line spacing.
2. Insert Cover + TOC (`2.0 pp.`) and paste `report/chapters/abstract.md` (`1.0 p`).
3. Merge Member 1's `Ch. 1` (`3.0 pp.`) and `Ch. 3.4` (`2.0 pp.`), plus Member 2's `Ch. 3.1–3.2` (`3.5 pp.`) and `Ch. 4.1` (`4.0 pp.`) alongside AI Lead's completed `Ch. 2`, `Ch. 3.3`, `Ch. 4.2`, `Ch. 4.3`, and `Ch. 5`.
4. Remove the temporary local reference block at the end of `chapter2_tech_and_innovation.md` (already consolidated into `Ch. 5.3`), and merge Member 1's public calibration dataset citations alphabetically into `Ch. 5.3`.
5. Embed `fig4_x_cost_breakdown.png`, `fig4_y_otd_big_vs_small.png`, and `fig4_z_negotiation_and_scalability.png` at full text width (`17 cm`, `300 DPI`) and cross-check every Web UI screenshot in `Ch. 4.1` against `report/tables/HEADLINE_RESULTS.md`.
6. Export identical `隊伍名稱_作品名稱.docx` and `隊伍名稱_作品名稱.pdf`, confirm final page count **`<= 30 pages`**, record the 4–5 minute backup demo video, and upload to Ragic by `Dec 29`.
