<!--
  ecomp2027 Manuscript Abstract — Co-Authored (AI Performance Headlines by AI System Lead, Member 3)
  Target Pages: <= 1.0 A4 page (within Cover + Abstract + TOC = 3 pp., pp. 1–3; 2 cm margins; Times New Roman / 標楷體 12 pt; 1.15 spacing)
  Data Compliance: Explicitly discloses synthetic ODM TV datasets per CERPS organizer approval (elva@cerps.org.tw).
-->

# Executive Summary / Abstract (摘要)

In high-volume Original Design Manufacturing (ODM) television plants producing over **100,000 units per month**, legacy **SAP PP/MRP** workflows break down under daily raw-material delays. Weekly static plans (`production_plan`) and deadline-volume sorting ignore coupled two-stage Semi-Finished (`SF`) $\to$ Finished Goods (`FG`) shared-BOM dependencies, integer process yields (`yield_pct`), seconds-based `line_calendar` off-days, **7-day pre-shipment QC testing and customs buffers** under full-shipment rules (`partial_allowed = 0`), and **`~$17,000` USD** 65-inch $\leftrightarrow$ 55-inch changeover costs. Planners spend **3.5–4.0 hours daily** patching SAP exports in Excel while absorbing preventable switching waste and Service Level Agreement (SLA) penalties.

To close this gap without modifying SAP kernels, we build a full-stack **AI-APS Companion Web Application** (`FastAPI` + `React/TypeScript` + `Google OR-Tools CP-SAT`) over a non-invasive **Two-Tier Four-Workbook Data Contract** (`input_context`, `input_orders`, `input_production`, `input_materials`) with a strict causal daily cutoff (`update_day <= current_day`). Our cost-minimizing CP-SAT engine enforces pure-linear persistent setup states across off-days, exact integer yield and shared-BOM conservation, binary full-shipment delivery, soft ODM fairness (zero `INFEASIBLE` crashes), and automatic lot-scaling ($L$). It evaluates three concurrent Pareto options (**Options A/B/C**) against the realized **Original SAP Production Plan**, embeds a **Human-in-the-Loop Deadline Negotiation Console** quantifying exact counterfactual savings (`Extend +k days` vs. `Strict Lock`), and generates **zero-hallucination offline briefings** via a deterministic swap narrator.

Across frozen synthetic benchmarks calibrated to ODM TV norms, recommended **AI `Option B`** achieves:
- **Official 84-Day `data_2` (`56,355` TVs, `82` Shipments):** Halves line switches (`194` $\to$ `97`), lifts OTD by **`+10.00 pp`** (`79.97%` $\to$ `89.97%`; `92.68%` full-shipment OTD), and saves **`$1,628,540.32` (`+41.14%`)** in **`8.37s`**.
- **30-Day Rolling Simulation (`110,000` TVs/mo, 5 Shocks):** Lifts OTD to **`96.57%` (`+6.98 pp`)**, cuts switches `42` $\to$ `2`, holds **`91.98%` Stability**, and saves **`$711,041.63` (`+86.08%`)** at **`2.50s` mean (`3.37s` p95)** runtime (**`3,113×` faster** than `3.5h` manual rework; `4.05s` @ `110k/mo`).
- **Disruption Stories & Negotiation Proof:** Saves **`$23,559.60` (`+53.00%`)** in Story A, **`$23,655.65` (`+39.18%`)** in Story B, **`$109,108.87` (`+77.41%`)** in Story C, and proves a `+3`-day extension avoids a `$17,000` switch to save **`$16,980.00`** vs. refusal.

**Keywords:** *SAP PP/MRP, AI-APS, Two-Stage CP-SAT, Economic Changeover Optimization, Human-in-the-Loop Negotiation, ODM TV Manufacturing.*

> **Synthetic Data Disclosure (`ecomp2027` Compliance):** All datasets, schedules, tables, and visual dashboards herein derive exclusively from publicly calibrated synthetic ODM TV manufacturing datasets containing zero confidential corporate records.
