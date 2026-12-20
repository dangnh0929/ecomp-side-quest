<!--
  ecomp2027 Manuscript Chapter Draft — Owned by AI System Lead (Member 3)
  Target Pages: pp. 7–9 (3.0 A4 pages; 2 cm margins; Times New Roman / 標楷體 12 pt; 1.15 spacing; APA 7th ed.)
  Rubric Alignment: Creative Application (創意應用, 30%) & Practical E-Business Value (企業 e 化價值實踐, 30%)
  Data Compliance: All benchmark metrics cited herein derive from frozen publicly calibrated synthetic datasets
                   (report/tables/HEADLINE_RESULTS.md, 2026-12-20) containing zero confidential corporate records.
-->

# Chapter 2: E-Business Technology & AI Rescheduling Innovation (第二章：相關技術與創新價值)

## 2.1 Legacy ERP/SAP Production Planning Bottlenecks (傳統 ERP/SAP 生產排程瓶頸)

Enterprise Resource Planning (ERP) platforms such as SAP PP/MRP evolved from Material Requirements Planning (MRP) into the authoritative transactional backbone of modern manufacturing, synchronizing Sales and Distribution (SD), Materials Management (MM), and financial accounting (Jacobs & Weston, 2007). However, traditional ERP/MRP engines were architected for gross-to-net material explosion under deterministic lead times and aggregated capacity buckets rather than real-time finite-capacity optimization across coupled production stages (Stadtler et al., 2015). In high-volume Original Design Manufacturing (ODM) television plants producing over **100,000 TVs per month** across asymmetric portfolios—where tier-1 accounts place 60,000–70,000 unit monthly programs alongside 10,000–20,000 unit smaller accounts—executing a static weekly SAP `production_plan` creates four structural bottlenecks whenever daily material delays strike:

1. **Static Deadline-and-Volume Sorting Blindness:** Legacy SAP sequences work orders statically by raw contractual Estimated Time of Departure (ETD) and breaks conflicts by total client volume. When Purchasing or Logistics reports an exogenous 2-day carrier or customs delay on a shared component (e.g., `RM_DRV_IC` or `RM_PWR_BRD`), static schedules fail to defer the blocked SKU and promote a material-ready order. Because Stage-1 Semi-Finished (`SF`) and Stage-2 Finished Goods (`FG`) lines share common BOM components with finite `yield_pct` scrap and `transfer_lag_days`, one unmitigated shortage cascades into severe line starvation.
2. **Unmodeled Pre-Delivery Buffers & Full-Shipment Penalties:** Export and tier-1 clients require **7-day pre-shipment random QC testing** and **customs clearance** lead times before vessel departure under strict all-or-nothing container rules (`partial_allowed = 0`). Scheduling against raw ETDs routinely finishes assembly inside the QC/customs buffer, turning 1–2 day shop-floor slips into full-shipment Service Level Agreement (SLA) penalties.
3. **Economic Changeover Blindness & Schedule Nervousness:** Re-tooling a TV assembly line between screen sizes (e.g., **65-inch $\leftrightarrow$ 55-inch**) incurs changeover downtime (`changeover_min`) and a configurable economic switching cost of approximately **`$17,000` USD per switch** (tooling reset, material restaging, ramp-up scrap, and lost margin). Ad-hoc MRP regeneration induces severe *schedule nervousness* (Vieira et al., 2003), triggering fragmented emergency switches that erode factory margins.
4. **Manual Excel Rework Latency:** Planners spend **3.5–4.0 hours daily** reconciling SAP exports with delay spreadsheets, precluding multi-scenario financial evaluation before shift release to MES.

**Table 2.1.** *Legacy Static SAP PP/MRP vs. Event-Driven Daily AI-APS Rescheduling.*

| Operational Dimension | Legacy Static SAP PP/MRP + Excel | Proposed Event-Driven Daily AI-APS Companion |
| :--- | :--- | :--- |
| **Cadence & Trigger** | Weekly `production_plan`; manual Excel patching when POs slip. | **Daily rolling rescheduling** on `material_plan_updates` (`update_day <= t0`); frozen MES window `[0, t0-1]`. |
| **Capacity & 2-Stage Flow** | Weekly buckets; ignores off-day seconds and `SF` $\to$ `FG` lag/yield coupling. | Exact **`line_calendar` seconds** (`available_sec`, zero off-day starts) + 2-stage shared-BOM & `yield_pct` conservation. |
| **Deadline & OTD Rule** | Raw ETD + client volume sorting; misses QC/customs buffers. | Effective assembly deadline ($D^{\text{eff}}_s = \text{etd}_s - \tau^{\text{test}}_s - \tau^{\text{cust}}_s + \Delta^{\text{ext}}_s$) + **binary full-shipment OTD** (`partial = 0`). |
| **Economic Objective** | Blind to `~$17,000` switch economics and penalty trade-offs. | Minimizes **Total Disruption Cost** (`Changeover + Daily SLA Penalty + WIP Holding`) with soft ODM fairness. |
| **Turnaround & Output** | `3.5–4.0h` manual rework; single brittle schedule. | **`<= 4–10s`** (`~3,100x` faster); 3 Pareto options (`A/B/C`) + solver-verified negotiation savings. |

---

## 2.2 Constraint Programming (`CP-SAT`) for Cost-Driven Two-Stage Scheduling (成本導向兩階段排程之限制規劃 CP-SAT 技術)

Dynamic production rescheduling must simultaneously balance **cost efficiency** against **schedule stability** under real-time supply disruptions (Ouelhadj & Petrovic, 2009; Vieira et al., 2003). Coordinating two-stage `SF` $\to$ `FG` assembly with shared-BOM inventory balances, integer yield scrap, seconds-based daily capacities, campaign setup persistence, and binary full-shipment indicators forms a **strongly NP-hard combinatorial optimization problem** (Pinedo, 2022).

Greedy dispatching rules—such as `FCFS`, `EDD/VIP`, or static SAP sequencing—fail structurally because they commit scarce shared components (`RM_DRV_IC`) and line seconds myopically, one order at a time, without lookahead across future days. Splitting a 65-inch run to insert an urgent 55-inch lot can trigger two `$17,000` switches (`$34,000`) when consolidating campaigns or swapping a delayed order saves tens of thousands of dollars. Our frozen synthetic benchmarks (`report/tables/benchmark_demo_stories.csv`) quantify this gap decisively: under a multi-material shared-BOM port shock (Story C), legacy static SAP triggers 6 fragmented switches (`$102,000` changeover cost) and `$140,958.33` in total loss, whereas global optimization eliminates unnecessary switching (`0` switches) and lowers total loss to **`$31,849.46` (`+77.41%` savings)**. On the official 84-day `data_2` benchmark (`56,355` TVs, `82` shipments), global optimization halves line switches (`194` $\to$ `97`), lifts unit OTD by `+10.00` percentage points (`79.97%` $\to$ `89.97%`), and saves **`$1,628,540.32` (`+41.14%`)**.

To deliver exact cost minimization inside interactive web response budgets, our engine employs **Google OR-Tools CP-SAT**, a hybrid solver combining Conflict-Driven Clause Learning (CDCL) SAT search, Linear Programming (LP) relaxations, and multi-threaded Large Neighborhood Search (LNS) over exact integer domains (Perron et al., 2023). CP-SAT offers four key advantages for ODM TV rescheduling:

1. **Exact Integer Yield & Binary Full-Shipment Compliance:** Process yield ($100 g_{i, d} \le \eta_i L \sum_l x^{\text{lot}}_{i, l, d}$) and strict binary full-shipment delivery ($\text{ot}_s = Q_s z^{\text{ot}}_s$, $z^{\text{ot}}_s \in \{0, 1\}$) operate in exact integer arithmetic with zero floating-point drift or BOM violations.
2. **Pure-Linear Setup Persistence & Monetary Parity:** Rather than slow indicator constraints (`OnlyEnforceIf`) or naïve day-to-day differences that falsely charge switches after Sunday off-days, pure linear inequalities carry tooling states across idle workdays and Sundays. Paired with algebraically telescoped WIP holding costs and sparse checkpoint tardiness grids, CP-SAT's integer-cent objective matches enterprise cost accounting **1-to-1**.
3. **Industrial Scalability (`>100k` TVs/mo in `<= 4s`):** Automatic integer lot-scaling ($L \in \{1, 10, 50, 100\}$, clamped below 10% of minimum FG line capacity) shrinks line-start domains $10\times\text{–}100\times$ while preserving exact-unit BOM and yield conservation. Combined with a two-pass campaign-batched warm-start and capped presolve on long horizons ($H > 40$), CP-SAT solves `110,000`-TV/month profiles in **`4.05s`** (`3,113x` speedup vs. 3.5-hour manual SAP/Excel rework) and sustains **`2.50s` mean (`3.37s` p95)** runtime across a 30-day rolling simulation (`+86.08%` cost reduction vs. SAP).
4. **Crash-Free Soft ODM $\epsilon$-Fairness:** Protecting minimum customer-tier fill rates ($\alpha_c$) with high-penalty non-negative slack ($s_c \ge 0$) prevents smaller-client starvation while guaranteeing that extreme port shocks never produce `INFEASIBLE` crashes.

---

## 2.3 Human-in-the-Loop Negotiation & Innovation Comparison Matrix (人機協作交期協商機制與系統創新比較矩陣)

Mathematical optimality alone cannot drive factory adoption when planners must negotiate commercial SLA waivers with brand customers. Following **Human-Centered Artificial Intelligence (HCAI)** principles—pairing *high automation* with *high human control* for reliable, safe, and trustworthy decisions (Shneiderman, 2020)—our platform transforms production rescheduling into an **interactive negotiation workbench** targeting `ecomp2027`'s **30% Creative Application (`創意應用`)** rubric through three integrated innovations:

1. **Counterfactual Deadline Negotiation & Refusal Locking:** Parallel warm-started CP-SAT counterfactuals (`recommend_deadline_negotiations()`) rank the top 1–3 bottleneck orders and compute exact monetary savings for `+1` to `+3` day client extensions. In our frozen sensitivity matrix (`report/tables/negotiation_sensitivity.csv`), negotiating a `+3`-day extension with Client B avoids one `$17,000` 65"$\leftrightarrow$55" switch—achieving **`100.0%` OTD** while saving **`$16,980.00`** vs. client refusal (`strict_lock = True`, `5x` weight, `$34,440.00` cost) and **`$4,990.00`** vs. baseline. If a client refuses during negotiation, toggling `strict_lock` elevates their weight (`>= 5x`), locks `0`-day extension, and re-optimizes the factory plan within seconds.
2. **Non-Invasive Two-Tier 4-Workbook SAP Companion Governance:** Decoupling stable master data (`input_context.xlsx`) from daily/weekly operational feeds (`orders`, `production`, `materials`) under a strict causal cutoff (`update_day <= t0`) allows drop-in deployment atop SAP with zero ABAP kernel modifications.
3. **Zero-Hallucination Deterministic Swap Narration:** Unlike pure GenAI/LLM assistants prone to arithmetic hallucinations on BOM or capacity math, Layer 3 (`trade_off_narrator.py`) consumes strictly CP-SAT-verified metrics to trace delayed POs through the 2-stage BOM and emit auditable **Trigger, Action, Cost Impact, and Negotiation Advice** briefs offline.

**Table 2.2.** *E-Business Innovation Comparison Matrix Positioning the Proposed AI-APS Companion DSS.*

| Evaluation Capability | Legacy SAP PP/MRP + Excel | Rule-Based APS / Heuristics | Pure GenAI / LLM Assistants | **Proposed AI-APS Companion DSS (`ecomp2027`)** |
| :--- | :---: | :---: | :---: | :---: |
| **Daily Dynamic Rescheduling & Frozen Window** | Manual (`3.5–4.0h`) | Fast, myopic lookahead | Unverified text only | **Automated (`<= 4–10s`), causal `t0` & frozen `[0, t0-1]`** |
| **2-Stage Shared-BOM, Yield & `line_calendar`** | Weekly buckets | Greedy contention | Fails exact BOM math | **Exact CP-SAT (`SF` $\to$ `FG`, `yield_pct`, off-days)** |
| **7-Day QC/Customs & Binary Full-Shipment OTD** | Raw ETD only | Linear partial lots | Not enforced | **Native $D^{\text{eff}}_s$ + binary $z^{\text{ot}}_s \in \{0,1\}$ (`partial=0`)** |
| **`~$17,000` Economic Changeover Optimization** | Blind to switch cost | Local setup rules | Hallucinated figures | **Pure-linear setup persistence + integer-cent USD cost** |
| **High-Volume Scale (`>100k` TVs/month)** | Overnight batch | Sub-optimal cost | Context-limited | **Auto lot-scaling ($L$) + warm-start (`4.05s` @ `110k/mo`)** |
| **Human-in-the-Loop Negotiation Counterfactuals** | None | Static weights | Unquantified prose | **Solver-verified `$` savings + live `+k`d / `strict_lock`** |
| **3 Pareto Options & Realized SAP Baseline** | Single rigid plan | Single rule output | Subjective narrative | **Concurrent Options A/B/C vs. `Original SAP Plan`** |
| **ERP Auditability & Zero Hallucination** | Auditable, brittle | Auditable, myopic | High hallucination risk | **100% deterministic CP-SAT + offline swap narrator** |

---

## Chapter 2 References (APA 7th Edition — To Be Merged into Chapter 5)

Jacobs, F. R., & Weston, F. C., Jr. (2007). Enterprise resource planning (ERP)—A brief history. *Journal of Operations Management*, *25*(2), 357–363. https://doi.org/10.1016/j.jom.2006.11.005

Ouelhadj, D., & Petrovic, S. (2009). A survey of dynamic scheduling in manufacturing systems. *Journal of Scheduling*, *12*(4), 417–431. https://doi.org/10.1007/s10951-008-0090-8

Perron, L., Didier, F., & Gay, S. (2023). The CP-SAT-LP solver (Invited talk). In R. H. C. Yap (Ed.), *29th International Conference on Principles and Practice of Constraint Programming (CP 2023)* (Vol. 280, pp. 3:1–3:2). Schloss Dagstuhl – Leibniz-Zentrum für Informatik. https://doi.org/10.4230/LIPIcs.CP.2023.3

Pinedo, M. L. (2022). *Scheduling: Theory, algorithms, and systems* (6th ed.). Springer. https://doi.org/10.1007/978-3-031-05921-6

Shneiderman, B. (2020). Human-centered artificial intelligence: Reliable, safe & trustworthy. *International Journal of Human–Computer Interaction*, *36*(6), 495–504. https://doi.org/10.1080/10447318.2020.1741118

Stadtler, H., Kilger, C., & Meyr, H. (Eds.). (2015). *Supply chain management and advanced planning: Concepts, models, software, and case studies* (5th ed.). Springer. https://doi.org/10.1007/978-3-642-55309-7

Vieira, G. E., Herrmann, J. W., & Lin, E. (2003). Rescheduling manufacturing systems: A framework of strategies, policies, and methods. *Journal of Scheduling*, *6*(1), 39–62. https://doi.org/10.1023/A:1022235519958
