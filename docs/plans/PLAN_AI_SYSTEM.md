# Individual Workstream Plan — AI System Lead (Trello Column 2: `M3 AI`)

> **Parent Master Plan:** [`docs/PLANNING.md`](../PLANNING.md)  
> **Last Updated:** `2026-12-15` *(Redesigned as a step-by-step daily sprint from **Dec 16 to Dec 25, 2026**, synced with Trello Columns 1, 3, and 4)*  
> **Self-Editing Notice:** *This file belongs exclusively to the **AI System Lead**. You may freely edit solver formulations, objective weights, lot-scaling strategies, and daily checklists here without affecting your teammates' plan files.*

---

## 1. Owner Profile & Current Codebase Baseline *(As of Dec 15, 2026)*
- **Role:** AI System Lead (Column 2 on Trello: `2. AI System (M3)`)
- **Git Branch Convention:** `feat/ai-*` (e.g., `feat/ai-contract-v2`, `feat/ai-cost-negotiation`, `feat/ai-sap-baseline`)
- **Owned Directories & Files:**
  - `src/solver/cpsat_rescheduler.py` *(v0.1 working: 2-stage `SF`→`FG`, `yield_pct`, Shared BOM, intra/inter-day changeover counts, soft $\epsilon$-fairness, stability, frozen window)*
  - `src/solver/baselines.py` *(v0.1 working: `FCFS`, `EDD/VIP`, `Deterministic CP-SAT` — needs `Legacy SAP Static: Deadline + Volume`)*
  - `src/solver/service.py` & `src/solver/negotiation.py` *(new clean entrypoints to expose to Web Dev API)*
  - `src/kpi/evaluator.py` & `src/explain/trade_off_narrator.py` *(v0.1 working — needs explicit `~17,000` switching cost, 7-day test/customs buffers & order-swap explanations)*
  - `src/ml/delay_predictor.py` *(working auxiliary arrival-risk buffer estimator)*
  - `tests/test_feasibility.py` & `docs/theory_v0.1.md`
- **Hard Team Synchronization Anchors (From Trello Column 4 — Shared Milestones):**
  1. **Immediate Unblock (`Dec 16`):** Lock data/API contract (`Lock the shared contract`) so **Data Eng (M1)** can finish `Update the data generator` and **Web Dev (M2)** can start `Build the API`.
  2. **End-to-End Integration (`Dec 19`):** Hit **`First full run, end to end`** across Data + AI Solver + Web App UI (`Screens 1–4`).
  3. **Complete Report Manuscript (`Dec 25`):** Hit **`Full draft ready`** (11.5 pages owned by AI System Lead: `Ch. 2` [3.0 pp] + `Ch. 3.3` [3.5 pp] + `Ch. 4.2–4.3` [5.0 pp]).

---

## 2. Core Technical Upgrades Required (v0.1 → v2.0 Gap Map)

| Existing v0.1 Capability | Required v2.0 Upgrade (Aligned with Team Discussion & Trello) | Target File(s) |
| :--- | :--- | :--- |
| Unit-level CP-SAT variables (`[0, cap_l]`) on ~18 small orders | **Lot-Scaling Engine (`Make big orders solve fast`):** Scale >100,000 TVs/month (60k–70k big clients vs. 10k–20k small clients) into integer production lots (e.g., 50 or 100 units/lot) and rescale back to units so CP-SAT finishes in **`< 5s`**. | `src/solver/cpsat_rescheduler.py` |
| Raw `due_day` order deadline | **Pre-Delivery Client Buffers:** Enforce **7-day random QC testing** and **customs declaration** lead times via $D^{\text{eff}}_o = \max(0, \text{due\_day}_o - \text{testing\_lead\_days}_o - \text{customs\_lead\_days}_o + \Delta^{\text{ext}}_o)$. | `src/solver/cpsat_rescheduler.py`, `src/kpi/evaluator.py` |
| Abstract weighted dimensionless objective | **Explicit Monetary Cost Objective (`Teach the solver what things cost`):** Minimize `Changeover Switching Cost (~17,000 per 65"↔55" switch) + Contractual Late-Penalty Cost + WIP Holding Cost + Stability Penalty`. | `src/solver/cpsat_rescheduler.py`, `src/kpi/evaluator.py` |
| Static `priority_weight` per order | **Client Negotiation & Weight Overrides (Powers Web `Screen 3 & 4`):** Support dynamic `weight_overrides` (when client refuses deadline extension) & `deadline_extensions`, plus marginal cost-saving recommendations (`+1..+3` days). | `src/solver/negotiation.py`, `src/solver/service.py` |
| Generic `EDD / VIP` heuristic baseline | **Legacy SAP Static Baseline & Swap Narrator (`Compare against old SAP`):** Emulate real SAP sorting (`raw due_day` first, then `total client order volume`) and explain exact order swaps & cost savings offline. | `src/solver/baselines.py`, `src/explain/trade_off_narrator.py` |

---

## 3. Step-by-Step Daily Execution Plan (`Dec 16` → `Dec 25, 2026`)

### Phase A: Contract Lock & Core AI Engine v2.0 (`Dec 16 – Dec 19` → Hits `First full run, end to end`)

#### Day 1 — Tuesday, Dec 16: Lock Data/API Contracts & Unblock Teammates
* **Trello Alignment:** `Agree the solver's inputs and outputs` + unblocks M1 (`Agree what the data looks like`) & M2 (`Build the API`).
* **Step-by-Step Tasks:**
  - [x] **Step 1.1 (Data Schema Adapter & Fallback Defaults):** Update `load_odm_bundle()` in `src/solver/cpsat_rescheduler.py` to accept both `.csv` (`data/odm_tv_v1/`) and `.xlsx` (`data_2/` if M1 exports Excel), automatically injecting safe default v2.0 columns (`testing_lead_days=0`, `customs_lead_days=0`, `is_deadline_negotiable=True`, `max_extension_days=3`, `changeover_cost=17000`, `reported_delay_days=0`, `delay_reason="None"`) whenever a column is not yet populated by M1. *(Done `2026-12-16` via `src/solver/data2_loader.py` + `cpsat_rescheduler.py`)*
  - [x] **Step 1.2 (Clean Backend Service Entrypoint):** Create `src/solver/service.py` exposing a single stateless function `run_daily_reschedule(data_dir, current_day, delay_overrides, weight_overrides, deadline_extensions)` returning a JSON-serializable Python `dict`. *(Done `2026-12-16`, plus `get_daily_summary()` for M2's dashboard route)*
  - [x] **Step 1.3 (Publish Frozen Mock/Sample Payload for Web Dev):** Export a real sample JSON output (`schedules`, `cost_summary`, `order_status`, `negotiation_candidates`, `tradeoff_options`, `sap_baseline_comparison`, `explanation_text`) and share it with **M2 (Web Dev)** so M2 can immediately build FastAPI/Backend routes and UI components in parallel. *(Done `2026-12-16` in `docs/contracts/`)*
* **Definition of Done (Dec 16):** M1 and M2 confirm field names; calling `run_daily_reschedule()` returns valid JSON with all required keys in `< 5s`.

---

#### Day 2 — Wednesday, Dec 17: High-Volume Lot Scaling & Pre-Delivery Buffers
* **Trello Alignment:** `Make big orders solve fast` + syncs with M1 (`Decide how big the data gets`).
* **Step-by-Step Tasks:**
  - [x] **Step 2.1 (Auto Lot-Scaling Wrapper):** Implement `lot_size` quantization in `cpsat_rescheduler.py` (auto-selecting `lot_size = 1` for small test sets and `lot_size = 50` or `100` when monthly order volume exceeds `20,000+` units). Scale `qty`, `on_hand`, `po_arrivals.qty`, `capacity_per_day`, and `changeover_loss_units` cleanly using ceiling/floor conservation rules so BOM feasibility is never violated after unscaling back to exact TV units. *(Done `2026-12-17`: `select_auto_lot_size()` + exact-unit yield/BOM/EDF conservation + seconds-based `line_calendar` off-day capacity)*
  - [x] **Step 2.2 (7-Day QC Testing & Customs Buffers):** Replace raw `due_day` cutoffs in constraint `(C5)` of `cpsat_rescheduler.py` and in `evaluator.py` with `effective_due_day = max(0, due_day - testing_lead_days - customs_lead_days + extension_days)`. Expose both `raw_delivery_due_day` and `effective_assembly_due_day` in `order_fulfillment_df` so M2 can plot the 7-day testing buffer on the Web Gantt chart (`Screen 1 and 2`). *(Done `2026-12-17`)*
  - [x] **Step 2.3 (High-Volume Speed Benchmark):** Stress-test solver on a synthetic >100,000-unit/month order profile (60k–70k big client orders + 10k–20k small client orders over 30 days) and tune `num_workers = 8` / `relative_gap_limit = 0.01` to guarantee `< 4s` per solve. *(Done `2026-12-17`: 110k/month benchmark reaches `OPTIMAL` in `2.47s–3.73s` with `100.0%` OTD at `lot_size=100`)*
* **Definition of Done (Dec 17):** >100k-unit monthly test case solves to `OPTIMAL`/`FEASIBLE` in `< 4s` per scenario with 7-day testing buffers enforced.

---

#### Day 3 — Thursday, Dec 18: Monetary Cost Objective (`~17,000` Switch Cost) & Client Negotiation Engine
* **Trello Alignment:** `Teach the solver what things cost` + unblocks M2 (`Screen 3 and 4: negotiation and costs`).
* **Step-by-Step Tasks:**
  - [x] **Step 3.1 (Monetary Cost Objective & Cost Breakdown KPIs):** Update `cpsat_rescheduler.py` and `evaluator.py` so every intra-day (`c_intra`) and inter-day (`c_inter`) model/size switch (e.g., **65-inch ↔ 55-inch**) incurs `lines.changeover_cost` (**`~17,000` per switch**). Add `Changeover_Cost_USD`, `Total_Disruption_Cost_USD` (`Changeover Cost + SLA Late-Penalty Cost + Holding Cost`), and `Cost_Saved_vs_SAP_USD` to `kpi_summary`. *(Done `2026-12-18`: integer-cent monetary objective with pure-linear setup-state persistence across off-days/idle days & telescoped exact holding cost)*
  - [x] **Step 3.2 (Exogenous Upstream Delay Feed):** Update `compute_effective_po_arrivals()` to natively ingest `reported_delay_days` and `delay_reason` from upstream Purchasing/Logistics (`po_arrivals.csv`), while keeping `delay_predictor.py` ($P_{50}/P_{80}/P_{90}$) as an optional risk-buffer toggle when exact delay days are unknown. *(Done `2026-12-18`: prevents double-counting ML buffers on confirmed exogenous updates + adds `use_ml_risk_buffer` toggle & `delay_source` tracking)*
  - [x] **Step 3.3 (Client Deadline Negotiation & Priority-Weight Override Module):** Create `src/solver/negotiation.py`:
    - Support `weight_overrides` (e.g., multiplier `1.0x` → `5.0x` or `strict_lock=True` when Client B/C refuses to extend deadline and threatens contract penalty) and `deadline_extensions` (`+0..+5` days).
    - Implement `recommend_deadline_negotiations()`: identify top 1–3 bottleneck orders where negotiating a `+1` to `+3` day extension avoids expensive `17,000` line switches or cascading penalties, returning exact `projected_cost_saving` per order for M2's Negotiation UI. *(Done `2026-12-18`: `apply_negotiation_overrides()`, warm-started CP-SAT counterfactual `recommend_deadline_negotiations()`, and `evaluate_negotiation_whatif()`)*
  - [x] **Step 3.4 (Re-tune 3 Trade-Off Presets):** Align presets to the business story:
    - `Option A`: *Strict Contract & VIP Protection* (zero deadline extension, high penalty weights).
    - `Option B`: *Minimum Total Cost (Recommended)* (balances `~17,000` changeover savings against late penalties and ODM fairness).
    - `Option C`: *Low-Changeover / Negotiation-Assisted* (minimizes 65"↔55" equipment re-tooling switches). *(Done `2026-12-18`)*
* **Definition of Done (Dec 18):** Adjusting a client's priority weight or extending their deadline by `+2` days via `service.py` dynamically shifts line sequence and returns exact cost deltas.

---

#### Day 4 — Friday, Dec 19: Legacy SAP Baseline, Swap Narrator v2 & **End-to-End Team Integration**
* **Trello Alignment:** `Compare against old SAP and explain why` + Shared Milestone **`First full run, end to end (Dec 19)`**.
* **Step-by-Step Tasks:**
  - [x] **Step 4.1 (Legacy SAP Static Baseline — `SAP_Deadline_Volume`):** Implement `run_sap_static_baseline()` in `src/solver/baselines.py` replicating the exact legacy SAP logic from `docs/draft_conversation.md`:
    1. Sort orders statically by raw `due_day` (ascending), breaking conflicts by **total client monthly order volume** (60k–70k big clients prioritized over 10k–20k small clients) without optimizing `17,000` changeover batching.
    2. Simulate realized shop-floor execution when raw material delays hit Client A (causing line starvation or costly emergency changeovers and missed 7-day testing windows). *(Done `2026-12-19`: 2-phase static nominal plan -> `simulate_realized_execution()` under actual delays, wired into `service.py`)*
  - [x] **Step 4.2 (Deterministic Order-Swap & Cost Narrator v2):** Upgrade `src/explain/trade_off_narrator.py` to output clear bullet points explaining: (a) *Trigger* (which material was delayed & upstream reason), (b) *Action* (which delayed client order was pushed back and which ready client order was promoted onto the line), (c) *Cost Impact* (`Changeover Cost` vs. `Contract Penalty` saved vs. Legacy SAP), and (d) *Negotiation Advice* (which client to ask for a deadline extension). *(Done `2026-12-19`: `detect_order_swaps()` + `generate_v2_explanation_bullets()` + upgraded `generate_tradeoff_narrative()`)*
  - [x] **Step 4.3 (Pytest Suite v2 & Full Team Integration Run):** Add unit tests in `tests/test_feasibility.py` covering lot-scaling conservation, 7-day testing buffers, `17,000` changeover cost accounting, and negotiation overrides (`conda deactivate; .\.venv\Scripts\python.exe -m pytest tests/test_feasibility.py -v`). Run live end-to-end test connecting **M1's 3 demo scenarios** → **M3's AI Service** → **M2's Web App API & Screens 1–4**! *(Done `2026-12-19`: expanded `tests/test_feasibility.py` + added `tests/test_day4_sap_narrator_and_e2e.py` verifying all 3 M1 showcase demo stories end-to-end in `< 10s` each; ready for live sync with M1/M2 branches)*
* **Definition of Done (Dec 19 — Milestone Gate):** All `pytest` checks pass; full Web App runs end-to-end on M1's 3 demo stories in `< 10s`.

---

### Phase B: Experiments & 30-Page Report Writing (`Dec 20 – Dec 25` → Hits `Full draft ready`)

#### Day 5 — Saturday, Dec 20: Automated Benchmark Suite & Freeze All Experimental Numbers
* **Trello Alignment:** Part 1 of `Run the numbers and write the AI chapters` (`Run the numbers`).
* **Step-by-Step Tasks:**
  - [x] **Step 5.1 (Automated Benchmark Runner):** Create `src/kpi/run_benchmarks.py` to run all **3 Showcase Demo Stories** (from M1) + a **30-day rolling daily simulation** across 5 methods: `Legacy SAP Static (Deadline+Volume)`, `FCFS`, and `AI Rescheduler (Options A, B, C)`. *(Done `2026-12-20`: plus official 84-day `data_2` Excel benchmark & `3.8k → 110k/mo` scalability suite)*
  - [x] **Step 5.2 (Negotiation Sensitivity Table):** Run a structured sensitivity sweep on Client B / Client C (`Deadline Extension: 0, +1, +2, +3 days` × `Priority Weight Multiplier: 1x, 2x, 5x`) to prove mathematically when negotiating an extension beats paying the `17,000` switching cost or contract penalty. *(Done `2026-12-20`: 4×3 grid + `strict_lock` refusal row proving `\$17k < \$22k < \$34k` crossover)*
  - [x] **Step 5.3 (Freeze Master CSV Results):** Save all summary KPI tables to `report/figures/` (or `report/tables/`) and share headline cost-saving numbers (`% Total Cost Reduction`, `$ Saved vs. SAP`, `Runtime < 5s vs. 3–4 hrs manual`) with M1 and M2 so everyone quotes identical numbers in the report! *(Done `2026-12-20`: frozen in `report/tables/` + `HEADLINE_RESULTS.md` + `headline_summary.json`)*
* **Definition of Done (Dec 20):** All experimental CSV tables frozen and verified; zero code changes needed afterward except minor UI polish bugs.

---

#### Day 6 — Sunday, Dec 21: Finalize Theory Reference (`v2.0`) & Draft Chapter 2 (`3.0 Pages`)
* **Trello Alignment:** Report writing — **Chapter 2 (`pp. 7–9`, 3.0 pages)**.
* **Step-by-Step Tasks:**
  - [ ] **Step 6.1 (Sync `docs/theory_v0.1.md` to v2.0):** Update notation table and equations (lot-scaling factor $L$, effective assembly deadline $D^{\text{eff}}_o$, `~17,000` switching cost $C^{\text{chg}}_l$, negotiation extension $\Delta^{\text{ext}}_o$, and dynamic weight $w'_o$).
  - [ ] **Step 6.2 (Draft Chapter 2 — *E-Business Technology & AI Rescheduling Innovation*):**
    - *2.1 Legacy ERP/SAP Production Planning Bottlenecks (1.0 p):* Contrast static MRP / deadline-volume sorting against dynamic daily WIP rescheduling.
    - *2.2 Constraint Programming (`CP-SAT`) for Cost-Driven Two-Stage Scheduling (1.0 p):* Explain why exact combinatorial optimization outperforms greedy heuristics under shared BOMs and `17,000` setup costs.
    - *2.3 Human-in-the-Loop Negotiation & Innovation Comparison Matrix (1.0 p):* Feature comparison table positioning our system for `ecomp2027`'s **30% Creative Application** rubric.
* **Definition of Done (Dec 21):** Complete, cleanly formatted 3.0-page English/Chinese-ready draft of Chapter 2 with APA 7 citations.

---

#### Day 7 — Monday, Dec 22: Draft Chapter 3.3 — AI Optimization & Negotiation Formulation (`3.5 Pages`)
* **Trello Alignment:** Report writing — **Chapter 3.3 (`3.5 pages` inside Ch. 3)**.
* **Step-by-Step Tasks:**
  - [ ] **Step 7.1 (Section 3.3.1 — Daily Rescheduling Horizon & Pre-Delivery Lead-Time Shift, 1.0 p):** Present the daily frozen/active rolling window diagram and the 7-day QC testing + customs clearance effective deadline equation.
  - [ ] **Step 7.2 (Section 3.3.2 — Cost-Minimizing Two-Stage CP-SAT & Lot-Scaling Model, 1.5 pp):** Present compact, judge-friendly notation, decision variables, core constraints (2-stage `SF`→`FG` flow, `yield_pct`, shared BOM, `~17,000` model switching cost, soft ODM fairness), objective function, and lot-scaling acceleration for >100k monthly volume.
  - [ ] **Step 7.3 (Section 3.3.3 — Interactive Deadline Negotiation & Priority-Weight Override Mechanism, 1.0 p):** Formulate how client negotiation feedback (`Extend +k days` vs. `Refuse -> Boost Weight`) updates model parameters in real time, connecting directly to M2's Chapter 3.1–3.2 API specification.
* **Definition of Done (Dec 22):** Complete 3.5-page draft of Chapter 3.3 verified against M2's architecture diagrams and M1's schema table names.

---

#### Day 8 — Tuesday, Dec 23: Draft Chapter 4.2 — Daily Crisis & Negotiation Case Study (`2.5 Pages`)
* **Trello Alignment:** Report writing — **Chapter 4.2 (`2.5 pages` inside Ch. 4)**.
* **Step-by-Step Tasks:**
  - [ ] **Step 8.1 (Section 4.2.1 — Material Delay Order-Swap Walkthrough, 1.25 pp):** Trace the flagship factory scenario (*Client A's 65" TV material delayed 2 days → Legacy SAP leaves capacity stranded or triggers cascading lateness → AI promotes Client B's 55" order onto the line while accounting for the `17,000` switching cost and 7-day QC testing window*).
  - [ ] **Step 8.2 (Section 4.2.2 — Client B vs. Client C Negotiation Trade-Off Analysis, 1.25 pp):** Present the side-by-side decision table comparing *Negotiated Extension Accepted* vs. *Client Refuses (Weight Boosted)*, accompanied by the deterministic AI narrator output box.
* **Definition of Done (Dec 23):** Complete 2.5-page draft of Chapter 4.2 matching the exact numbers shown on M2's Web App UI screenshots in Chapter 4.1.

---

#### Day 9 — Wednesday, Dec 24: Draft Chapter 4.3 — Quantitative Cost Savings vs. Legacy SAP (`2.5 Pages`) & Charts
* **Trello Alignment:** Report writing — **Chapter 4.3 (`2.5 pages` inside Ch. 4)**.
* **Step-by-Step Tasks:**
  - [ ] **Step 9.1 (Export 3 High-Resolution 300-DPI Report Figures):**
    1. *Figure 4.X:* Total Financial Loss Breakdown (`Switching Cost` + `Contract Late Penalty` + `WIP Holding Cost`) comparing `Legacy SAP Static`, `FCFS`, and `AI Options A/B/C`.
    2. *Figure 4.Y:* Order On-Time Delivery (with 7-day testing & customs buffer enforced) across Big vs. Small Clients.
    3. *Figure 4.Z:* Negotiation Cost-Saving Curve & Solver Runtime Scalability (`< 5s` at >100k units/month).
  - [ ] **Step 9.2 (Draft Section 4.3 — Enterprise ROI & Benchmark Evaluation, 2.5 pp):** Interpret benchmark tables across all 3 disruption scenarios and summarize tangible e-business value for ODM TV factories (targeting `ecomp2027`'s **30% Practical E-Business Value** score).
* **Definition of Done (Dec 24):** All 11.5 pages of AI chapters (`Ch. 2`, `Ch. 3.3`, `Ch. 4.2`, `Ch. 4.3`) and all charts completed.

---

#### Day 10 — Thursday, Dec 25: Full 30-Page Manuscript Merge & Consistency Audit
* **Trello Alignment:** Shared Milestone **`Full draft ready (Dec 25)`** + co-writing Chapter 5 / Abstract.
* **Step-by-Step Tasks:**
  - [ ] **Step 10.1 (Co-Write Abstract & Chapter 5 Conclusion / SAP Deployment Roadmap):** Contribute the AI performance headline to the 1-page `Abstract` and co-write `Chapter 5` (1.5 pp managerial takeaways + SAP integration roadmap; 1.5 pp APA 7th Edition references).
  - [ ] **Step 10.2 (End-to-End Number & Page-Budget Audit):** Merge chapters with M1 (`Ch. 1`, `Ch. 3.4`) and M2 (`Ch. 3.1–3.2`, `Ch. 4.1`) inside the official CERPS Word template (`投稿範本`). Verify 100% consistency of every cost figure, changeover count, and OTD% across text, tables, and UI screenshots, trimming cleanly to **`≤ 30 pages`** (`2 cm` margins, *標楷體* / *Times New Roman* `12 pt`, `1.15` spacing).
* **Definition of Done (Dec 25 — Milestone Gate):** Complete, cohesive 29–30 page `.docx` draft ready for Dec 26–29 final polish, backup demo video recording, and Ragic upload!

---

## 4. Post-Draft Buffer Checklist (`Dec 26 – Dec 29`)
- [ ] Support M2 during the **4–5 minute Backup Demo Video** recording (verifying live scenario numbers and AI explanation text on screen).
- [ ] Final pre-submission check of identical `隊伍名稱_作品名稱.docx` and `.pdf` files before Ragic upload (`Dec 29`).

---

## 5. My Custom Adjustments, Sub-Tasks & Daily Notes *(Free-Edit Zone)*

- **Solver Tuning & Weight Experiments:**
  - `2026-12-16`: Refactored cumulative BOM tracking in `cpsat_rescheduler.py` from $O(H^2)$ to $O(H)$ prefix variables (cutting 84-day `data_2` solve time from `18.3s` to `3.1s`), optimized `baselines.py` greedy dispatcher from `221.8s` to `0.63s` via $O(1)$ incremental arrays, and vectorized `evaluator.py` inventory trajectories (`0.78s` → `<0.05s`). Concurrent 3-option `run_daily_reschedule()` runs in `~2.9s` (`data/odm_tv_v1`) and `~5.3s` (`data_2` 84-day, 56,355 units, pre-lot-scaling).
  - `2026-12-17`: Implemented lot-scaled starts (`x_lot[i,l,d]`) paired with exact-unit yield (`g_u[i,d]`), exact-unit BOM/EDF conservation, and seconds-based `line_calendar` capacity (zero off-day starts). On synthetic `110,000` TVs/month (30 days, 7-day QC + 3-day customs buffers), auto `lot_size = 100` reaches `OPTIMAL` in `2.47s` (`Option A`) and `3.73s` (`Option B`) with `100.0%` OTD and `$0.00` SLA penalty (`Option C`: `FEASIBLE` in `3.99s`, `100.0%` OTD). On 84-day `data_2`, auto `lot_size = 10` solves in `3.84s` with `0` off-day/seconds/BOM violations.
  - `2026-12-18`: Upgraded CP-SAT to an integer-cent monetary objective (`lines.changeover_cost` + `late_penalty_per_unit` + algebraically telescoped `unit_holding_cost` + soft ODM fairness + stability) with pure-linear setup-state persistence (`setup_state`, `has_run`, `line_active` — zero `OnlyEnforceIf`) matching `evaluator.py` 1-to-1 across off-days, idle days, and first active day. On 84-day `data_2`, `run_daily_reschedule()` runs 3 concurrent CP-SAT options + 3 warm-started CP-SAT negotiation counterfactuals (`ORD002`: `\$7,119.61`, `ORD015`: `\$4,737.91`, `ORD010`: `\$2,255.20`) in `~10.7s`; on 65"↔55" `\$17,000` switch-cost scenarios, extending a bottleneck client by `+3d` eliminates 1 line switch and saves `\$17,000`.
  - `2026-12-19`: Implemented canonical 2-phase `run_sap_static_baseline()` (nominal raw-deadline+volume plan realized under delayed POs), upgraded `trade_off_narrator.py` with `detect_order_swaps()` + 4 structured v2 bullets (`Trigger`, `Action`, `Cost Impact`, `Negotiation Advice`), and separated Pass-1 (on-time) from Pass-2 (late fill) in long-horizon EDF warm-starts — lifting `data_2` (`current_day=5`) `Option B` OTD from `69.41%` to **`90.91%`** (`+19.47 pp` vs. `SAP Static` `71.44%`), saving **`\$29,414.60` (`+24.2%`)** total disruption cost!
  - `2026-12-20`: Froze all Day 5 experimental tables in `report/tables/` via `src/kpi/run_benchmarks.py`: `Option B` saves **`+52.53%`** (`\$23,348`) on Story A (`100%` OTD, `0.54s`), **`+39.18%`** (`\$23,656`) on Story B (`100%` OTD, `0.94s`), **`+77.36%`** (`\$109,048`) on Story C (`1.16s`), **`+23.65%`** (`\$28,736`, `90.91%` OTD) on official 84-day `data_2`, and **`+58.29%`** (`\$481,436`, `97.58%` OTD, `mean 2.04s / p95 2.43s`) across the 30-day rolling `110k` TV/month simulation. Sensitivity sweep proves `+3d` negotiation saves **`\$16,980`** vs. refusal (avoiding 1×`\$17,000` switch) and **`\$4,990`** vs. baseline.
- **Sync Notes with M1 (Data) & M2 (Web Dev):**
  - `2026-12-16`: Published frozen v2.0.0 API contract & real sample JSON outputs in `docs/contracts/` (`API_CONTRACT_V2.md`, `sample_reschedule_data2.json`, `sample_daily_summary_data2.json`, `sample_reschedule_v1.json`) to unblock M2's FastAPI/UI implementation.
