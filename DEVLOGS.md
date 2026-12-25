# DEVLOGS.md — Engineering Log & Codebase Migration Ledger (`AI_SYSTEM`)

> **Project:** AI-Enabled Dynamic Two-Stage Production Rescheduling & Shared-BOM Allocation DSS (`ecomp2027`)  
> **Active Role Focus:** **AI System Lead (`AI_SYSTEM`)** — see [`docs/plans/PLAN_AI_SYSTEM.md`](docs/plans/PLAN_AI_SYSTEM.md)  
> **Git Workflow:** Baseline sits on `main`. All `AI_SYSTEM` development MUST run on branch **`ai_system`** (`conda deactivate; git checkout -b ai_system`).  
> **Official Data Directory:** `data_2/` *(4 Excel workbooks; currently **sample synthetic test data** provided by Data Lead M1 for integration testing)*.

---

## 1. Current Codebase Audit (`As of 2026-12-16` — Legacy v0.1 vs. Target v2.0)

### 1.1. Why a Refactor Is Required
The existing Python modules in `src/`, `app.py`, `tests/`, and `data/odm_tv_v1/` were implemented on `2026-12-04` under an **older preliminary plan (`MVP v0.1`)**. Following the `2026-12-10` SAP workflow alignment (`docs/draft_conversation.md`), the 3-member team split (`Data`, `Web Frontend/Backend`, `AI System`), and the arrival of the official 4-workbook test schema in **`data_2/`**, the `AI_SYSTEM` layer must be migrated on the `ai_system` branch.

### 1.2. Module-by-Module Gap Matrix

| Module / File | Current State in Repo (Legacy Plan v0.1) | Target State on `ai_system` Branch (Plan v2.0 + `data_2/`) | Action Scope |
| :--- | :--- | :--- | :--- |
| **`requirements.txt`** | `ortools`, `pandas`, `numpy`, `scikit-learn`, `lightgbm`, `streamlit`, `plotly`, `pytest` *(missing Excel engine)*. | Add **`openpyxl>=3.1.0`** so `pandas.read_excel()` can ingest `data_2/*.xlsx` natively inside `.venv`. | **`AI_SYSTEM`** |
| **Data Loader (`src/solver/`)** | `load_odm_bundle("data/odm_tv_v1")` reads 6 flat CSVs (`items`, `bom`, `lines`, `orders`, `po_arrivals`, `supplier_history`). | New **`data_2/` Excel Adapter** parsing `input_context.xlsx`, `input_orders.xlsx`, `input_production.xlsx`, and `input_materials.xlsx` dynamically (converting Excel serial dates relative to `planning_start_date`, normalizing Unicode status/segment strings, and remaining scale-agnostic as M1 expands sample data). | **`AI_SYSTEM`** |
| **`src/solver/cpsat_rescheduler.py`** | Unit-based daily capacity (`capacity_per_day`), unit changeover loss (`changeover_loss_units`), raw `due_day`, abstract dimensionless weights (`w_short, w_chg, w_fair, w_stab`). | **Time- & Cost-Driven v2.0 CP-SAT:**<br>1. Seconds-based capacity (`sec_per_unit * starts + changeover_min * 60 * switches <= line_calendar.available_sec`, honoring `0`-sec off-days).<br>2. Pre-delivery buffers (`ready_by_day` vs. `etd_day` incorporating `pre_ship_test_days` [e.g. 7d] & `customs_days`) + split `shipments` / `partial_allowed`.<br>3. Explicit monetary cost minimization (`cost_per_changeover_usd` / switching cost + `penalty_usd_unit_day` late cost + `holding_usd_day` + air/sea or stability trade-offs).<br>4. Auto **Lot-Scaling (`lot_size`)** so >100k-unit/month datasets solve in `< 5–10s`. | **`AI_SYSTEM`** |
| **Negotiation & Service API (`src/solver/`)** | Not yet separated; `app.py` calls solver functions directly. | New **`src/solver/service.py` & `negotiation.py`** exposing headless, JSON-serializable `run_daily_reschedule(...)` with `weight_overrides`, `deadline_extensions`, and marginal negotiation cost-saving recommendations for Web Dev (`M2`). | **`AI_SYSTEM`** |
| **`src/solver/baselines.py`** | `FCFS`, `EDD / VIP-Priority`, `Naive Deterministic CP-SAT` on v0.1 CSVs. | Add **`Legacy SAP Static Baseline`** (following static weekly `production_plan` / sorting strictly by raw deadline + big-client order volume without dynamic changeover/delay optimization) + `FCFS` on `data_2/`. | **`AI_SYSTEM`** |
| **`src/kpi/evaluator.py`** | 6 v0.1 KPIs (`OTD_Pct`, flat `late_penalty_per_unit`, `Total_Changeovers`, `SSI%`). | Explicit monetary cost ledger (`Total Disruption Cost`, `Changeover Switching Cost`, `Daily SLA Late Penalty Cost`, `Holding Cost`, `Cost Saved vs. Legacy SAP`), pre-ship buffer compliance, and realized execution under `material_plan_updates`. | **`AI_SYSTEM`** |
| **`src/explain/trade_off_narrator.py`** | Deterministic Markdown narrator referencing v0.1 option names and `DRV_IC`. | Upgrade to v2.0 deterministic narrator quoting exact delayed POs (`material_plan_updates.reason`), postponed vs. promoted orders/shipments, changeover vs. penalty cost trade-offs, and client negotiation advice. | **`AI_SYSTEM`** |
| **`src/ml/delay_predictor.py`** | Quantile LightGBM/GBR trained on `supplier_history.csv`. | Retain as optional auxiliary risk-buffer estimator; primary rescheduling trigger is now exogenous daily `material_plan_updates` (`new_eta_day`, `reason`). | **`AI_SYSTEM`** *(Optional)* |
| **`tests/test_feasibility.py`** | 8 unit tests locked to `data/odm_tv_v1/` CSV columns. | Add full `data_2/` test suite verifying Excel ingestion, time-capacity (`available_sec`), 2-stage BOM conservation, `ready_by_day` buffers, negotiation overrides, and `< 15s` runtime. | **`AI_SYSTEM`** |
| **`data_2/*.xlsx`** | Untracked sample Excel drop (40 orders, 84-day horizon). | **Read-Only Official Data** owned by `Data Eng (M1)`. Will be updated/scaled by M1. | **Read-Only (`M1`)** |
| **`app.py` & `data/odm_tv_v1/`** | Legacy monolithic Streamlit MVP & toy CSVs. | Superseded by `M2`'s Web App & `M1`'s `data_2/`. Do not invest new UI work in `app.py`. | **Deprecated / Out of Scope** |

---

## 2. Technical Discovery Notes on Official Sample Data (`data_2/`)

Inspection of the 4 workbooks in `data_2/` on `2026-12-16` revealed five concrete implementation details that `AI_SYSTEM` code must handle cleanly:
1. **Time-Based Line Capacity Calendar (`input_production.xlsx -> line_calendar`):**
   - Unlike v0.1's fixed `capacity_per_day` (in TV units), `data_2/` specifies `available_sec` per `(line_id, day)` across an 84-day horizon (e.g., `57,600` seconds for 2 shifts on workdays, `0` seconds on Sundays/holidays), paired with `sec_per_unit` in `fg_items` / `sf_items` and `changeover_min` in `lines` / `changeover_cost`.
2. **Excel Date Serials & Horizon Anchor (`input_orders.xlsx -> cau_hinh`):**
   - `planning_start_date = 2026-12-14` (Excel serial `46370`), `horizon_days = 84`. Columns such as `order_day`, `etd_day`, `ready_by_day`, `planned_arrival_day`, `update_day`, `new_eta_day`, and `week_start` use dates/Excel serials and must be normalized consistently to integer day indices $d \in \{0, \dots, H-1\}$ (with pre-start POs/stock rolled into initial `on_hand`).
3. **Pre-Shipment Buffers & Split Shipments (`customers`, `orders`, `shipments`):**
   - `customers` defines `pre_ship_test_days` (e.g., `7` days for `CUST_L1`), `customs_days` (e.g., `5` days for `CUST_L2`), `partial_allowed`, `penalty_usd_unit_day`, and `min_service`.
   - `ready_by_day` already reflects `etd_day - pre_ship_test_days - customs_days`; when simulating a `+k`-day client deadline negotiation extension, both `etd_day` and `ready_by_day` shift forward by `+k` days.
4. **Daily Exogenous Material ETA Updates (`input_materials.xlsx -> material_plan_updates`):**
   - Tracks dynamic delay events (`po_id, update_day, new_eta_day, reason, channel`). At any rescheduling snapshot day $t_0$, only updates observed up to `update_day <= t0` are visible to the planner!
5. **Dual Currency Cost Reference (`input_context.xlsx -> changeover_cost` & `cost_parameters`):**
   - Provides both `VND` and `USD` figures (`cost_per_changeover_vnd`, `cost_per_changeover_usd`, `penalty_usd_unit_day`, `holding_usd_day`). Standardize internal solver cost accounting in **USD** (with optional VND conversion factor from `cost_parameters` for UI display).

---

## 3. Chronological Development History

### `[2026-12-25]` — Data Lead (M1) Non-Destructive Extensions: Direct-Labor Changeover Sweep (`$13/$26/$39`), Conditional `partial_allowed` Policy & Rule-Based `FCFS`/`EDD` Benchmarks
- **Branch / Commit:** `ai_system` *(uncommitted — non-destructive additive extension preserving all existing v2.1 defaults and frozen tables)*
- **Files Touched:** `src/solver/data2_loader.py`, `src/solver/cpsat_rescheduler.py`, `src/solver/negotiation.py`, `src/solver/service.py`, `src/solver/baselines.py`, `src/kpi/evaluator.py`, `src/kpi/run_benchmarks.py`, `tests/test_data_lead_extensions.py` *(new)*, `report/tables/benchmark_changeover_sensitivity.csv` *(new)*, `report/tables/benchmark_partial_policy_comparison.csv` *(new)*, `report/tables/benchmark_fcfs_edd_vs_ai.csv` *(new)*, `report/tables/EXTENSION_BENCHMARK_SUMMARY.md` *(new)*, `DEVLOGS.md`
- **What Changed:**
  - **1. Direct-Labor Changeover Cost Reference Presets (`data2_loader.py`, `cpsat_rescheduler.py`, `service.py`):** Added `CHANGEOVER_COST_PRESETS` (`direct_labor_low=$13`, `direct_labor_medium=$26`, `direct_labor_high=$39`, `direct_labor_sheet=$12.58–$39.30`, and default `economic=$17,000`) plus a cost-aware warm-start toggle (`prefer_campaign_batching = avg_chg_cost >= 500.0`) so CP-SAT optimizes both direct-labor reference regimes and full economic switching regimes without altering the `$17,000` default.
  - **2. Conditional `partial_allowed` Evaluation Policy (`data2_loader.py`, `cpsat_rescheduler.py`, `evaluator.py`, `service.py`):** Added `partial_delivery_policy="customer_rule"` alongside existing default `"strict_shipment"`. Under `"customer_rule"`, customers with `partial_allowed = 1` are evaluated independently per `shipment_id`, while customers with `partial_allowed = 0` are collapsed to one strict all-or-nothing evaluation unit per `order_id` (`z_ot in {0, 1}`).
  - **3. Rule-Based `EDD` Baseline & `production_plan` Weekly Reference Target (`baselines.py`, `evaluator.py`, `run_benchmarks.py`):** Added pure rule-based `run_edd_baseline()`, `use_production_plan: bool = True` toggle on `run_sap_static_baseline()`, `evaluate_weekly_plan_adherence()` (`Weekly_Target_Attainment_Pct`), and additive CLI runner `--extensions-only` exporting 3 new CSVs + `EXTENSION_BENCHMARK_SUMMARY.md`:
    - *Direct-Labor Reference (`$13 / $26 / $39 / $12.58–$39.30`, `customer_rule`):* `Option B` reaches **`97.59%–97.66%` OTD** (`+27.8 pp` vs. `FCFS`, `+4.0 pp` vs. `EDD`), **`47.03%`** weekly target attainment, and saves **`\$610,848–\$614,433` (`+68.5%–69.5%`) vs. `FCFS`** while matching/beating `EDD` (`\$270,042` vs. `\$272,619` at `$13`, `\$275,722` vs. `\$275,804` at `$26`).
    - *Full Economic (`$17,000/switch`, `customer_rule`):* `Option B` cuts switches `245 → 97` (`91.20%` OTD) and saves **`\$3,092,325.42` (`+59.7%`) vs. `FCFS`** and **`\$2,344,573.58` (`+52.9%`) vs. `EDD`**.
- **Verification & Runtime:**
  - Command: `conda deactivate; .\.venv\Scripts\python.exe -m pytest tests/test_data_lead_extensions.py tests/test_v21_data_contract_alignment.py tests/test_day5_benchmarks_freeze.py tests/test_data2_and_service.py -v`
  - Result: **17/17 passed** (`32.31s`), zero regressions on existing v2.1 contracts or frozen tables.

### `[2026-12-25]` — Day 10 Complete: Abstract, Chapter 5 (Roadmap & APA 7) & End-to-End `<= 30`-Page Consistency Audit
- **Branch / Commit:** `ai_system` *(builds on Day 9 commit `8f523e9`; uncommitted — ready for review/commit)*
- **Files Touched:** `report/chapters/abstract.md` *(new)*, `report/chapters/chapter5_conclusion_and_references.md` *(new)*, `src/kpi/audit_manuscript.py` *(new)*, `report/MANUSCRIPT_AUDIT_REPORT.md` *(new)*, `report/chapters/chapter3_3_ai_formulation.md` *(trimmed to budget)*, `report/chapters/chapter4_2_case_study.md` *(trimmed to budget)*, `report/chapters/chapter4_3_quantitative_eval.md` *(trimmed to budget)*, `docs/plans/PLAN_AI_SYSTEM.md`, `DEVLOGS.md`
- **What Changed:**
  - **Executive Abstract (`report/chapters/abstract.md`, `0.78 / 1.0 p`):** Co-wrote bilingual-headed summary integrating SAP pain points, Full-Stack AI-APS Companion architecture, all frozen `Option B` financial/OTD/scalability headlines, keywords, and mandatory `ecomp2027` synthetic data disclosure.
  - **Chapter 5 — Conclusion, SAP Roadmap & Consolidated APA 7 References (`report/chapters/chapter5_conclusion_and_references.md`, `2.13 / 3.0 pp.`):** Authored Section 5.1 (4 managerial takeaways), Section 5.2 (Table 5.1 3-phase enterprise SAP PP/MRP integration roadmap: Shadow Sidecar → Bi-Directional OData/RFC-BAPI → Multi-Plant Digital Twin + limitations), and Section 5.3 (10 verified, strictly alphabetical peer-reviewed APA 7th Edition references with DOIs + merge slot for M1's public dataset citations).
  - **Automated Cross-Chapter Audit & Trimming (`src/kpi/audit_manuscript.py` → `report/MANUSCRIPT_AUDIT_REPORT.md`):** Audited every frozen metric, APA 7 citation, 300-DPI figure, synthetic data disclosure, and A4 page estimate across all 6 drafted chapters; trimmed `abstract.md`, `chapter3_3_ai_formulation.md`, `chapter4_2_case_study.md`, and `chapter4_3_quantitative_eval.md` so the AI/co-authored subtotal lands at **`12.53 / 15.5 pp.`** (**`27.03 / 30.0 pp.`** projected full manuscript with all M1/M2 reserved slots included, leaving a `+2.97 pp.` safety buffer for final CERPS `.docx` assembly).
- **Verification & Runtime:**
  - Command: `conda deactivate; .\.venv\Scripts\python.exe -m src.kpi.audit_manuscript`
  - Result: **`MANUSCRIPT AUDIT PASSED`** — `0` numerical mismatches across 13 canonical metrics × 6 chapters, `10/10` APA 7 citation parity & alphabetical order, `3/3` `300-DPI` PNG figures verified, `0` synthetic-data disclosure gaps, `27.03 / 30.0` projected pages.
- **Next Step:** Post-Draft Buffer (`Dec 26–29`): Commit Day 10 on `ai_system`, merge with M1 (`Ch. 1`, `Ch. 3.4`) and M2 (`Ch. 3.1–3.2`, `Ch. 4.1`) into the official CERPS Word template (`投稿範本`), support the 4–5 min backup demo video, and export identical `.docx` + `.pdf` for Ragic upload!

### `[2026-12-24]` — Day 9 Complete: 3 High-Resolution 300-DPI Report Figures & Chapter 4.3 Manuscript Draft (`2.5 Pages`)
- **Branch / Commit:** `ai_system` (`8f523e9`)
- **Files Touched:** `requirements.txt` *(added `matplotlib>=3.9.0`)*, `src/kpi/plot_report_figures.py` *(new)*, `report/figures/fig4_x_cost_breakdown.png` *(new, 300 DPI)*, `report/figures/fig4_y_otd_big_vs_small.png` *(new, 300 DPI)*, `report/figures/fig4_z_negotiation_and_scalability.png` *(new, 300 DPI)*, `report/chapters/chapter4_3_quantitative_eval.md` *(new)*, `docs/plans/PLAN_AI_SYSTEM.md`, `DEVLOGS.md`
- **What Changed:**
  - **Reproducible 300-DPI Figure Generator (`src/kpi/plot_report_figures.py`):** Installed `matplotlib>=3.9.0` into `.venv` and built a deterministic CLI chart script ingesting frozen CSVs from `report/tables/` to export 3 visually inspected `3780 × 1560 px` (`300 DPI`) publication PNGs under `report/figures/` with zero overlapping labels and explicit `ecomp2027` synthetic-data disclosure footers:
    1. `fig4_x_cost_breakdown.png` *(Figure 4.X)*: Stacked total financial loss breakdown (`Changeover` + `SLA Penalty` + `Holding`) across `Official data_2` (84-day) and `30-Day Rolling` (`110,000` TVs/month).
    2. `fig4_y_otd_big_vs_small.png` *(Figure 4.Y)*: Buffer-enforced `OTD%` across Overall, Big (`VIP`), Mid (`STD`), and Small (`ECO`) clients.
    3. `fig4_z_negotiation_and_scalability.png` *(Figure 4.Z)*: Client negotiation cost-saving crossover (`+3d` vs. `strict_lock` refusal) and high-volume CP-SAT runtime scalability (`3.8k → 110k` TVs/month, `< 5.0s` interactive SLA, `3,113×` speedup vs. 3.5h manual rework).
  - **Chapter 4.3 Manuscript Draft (`report/chapters/chapter4_3_quantitative_eval.md`, `2.5 A4 pages`):** Completed Sections 4.3.1–4.3.3 (`Table 4.Z` + Figures 4.X–4.Z) interpreting all 5 frozen benchmark suites (`Story A/B/C`, `Official data_2` saving `\$1,628,540.32` [`+41.14%`], and `30-Day Rolling` saving `\$711,041.63` [`+86.08%`], `91.98%` SSI%) and quantifying tangible ODM e-business ROI (`ecomp2027` 30% Practical E-Business Value rubric) — completing all **11.5 pages** of AI System Lead chapters (`Ch. 2`, `Ch. 3.3`, `Ch. 4.2`, `Ch. 4.3`).
- **Verification & Audit:**
  - Visually inspected all 3 `3780 × 1560 px` (`300 DPI`) PNG charts via image reader and verified **31/31** frozen benchmark figures in `chapter4_3_quantitative_eval.md` match `report/tables/` 100% verbatim.
- **Next Step:** Day 10 (`Dec 25`): Co-write Abstract AI headline + Chapter 5 (Conclusion, SAP Integration Roadmap & consolidated APA 7th Edition references) and execute final ≤ 30-page number & consistency audit.

### `[2026-12-23]` — Day 8 Complete: Chapter 4.2 Manuscript Draft (`Daily Crisis & Negotiation Case Study`, `2.5 Pages`)
- **Branch / Commit:** `ai_system` (`58a75c3`)
- **Files Touched:** `report/chapters/chapter4_2_case_study.md` *(new)*, `docs/plans/PLAN_AI_SYSTEM.md`, `DEVLOGS.md`
- **What Changed:**
  - **Chapter 4.2 Manuscript Draft (`report/chapters/chapter4_2_case_study.md`, `2.5 A4 pages`):** Drafted Sections 4.2.1–4.2.2 (`1,562` words including Tables 4.X, 4.Y, and the deterministic AI narrator panel) aligned verbatim with frozen `report/tables/` outputs and Member 2's Section 4.1 Web UI screens:
    - *Section 4.2.1 (1.25 pp, `767` words):* Step-by-step Story A (`Story_A_Delay_Swap`) walkthrough tracing `PO_P65_1` (`RM_PANEL_65`) `+2d` vessel delay (`SF_65` `1`-day transfer lag blocking `FG_L1` until Day `3`) under 7-day pre-shipment QC testing buffers (`partial_allowed = 0`) and `$17,000` changeover costs. **Table 4.X** contrasts `SAP Static` (`93.00%` OTD, `2` switches = `$34,000`, `$6,678` SLA penalty, `$44,449.30` total) against `Option B` (`OPTIMAL` in `0.66s`, promotes ready `ORD_B_55` onto Days `0–1`, `100.00%` OTD, `1` switch = `$17,000`, `$0` penalty, `$20,889.70` total — saving **`$23,559.60` / `+53.00%`**) and bridges to the 84-day `data_2` Day 5 swap (`194 → 97` switches, saving **`$1,628,540.32` / `+41.14%`**).
    - *Section 4.2.2 (1.25 pp, `730` words):* Connects Story B (`Option B` saves `$23,655.65` / `+39.18%` vs. SAP) with **Table 4.Y** (`negotiation_sensitivity.csv`) proving the non-linear negotiation threshold on `ORD_B1` (`CLIENT_B`, 55") between 65" VIP runs: Unnegotiated Baseline (`$22,450.00`), Partial `+1d/+2d` (`$22,450.00`), Client Refuses (`strict_lock = True`, `5.0x` weight → `2` switches, `$34,440.00`), vs. Negotiated `+3d` Extension Accepted (`100.0%` OTD, `1` switch, **`$17,460.00`** — saving **`$16,980.00`** vs. refusal and **`$4,990.00`** vs. baseline), paired with the zero-LLM 4-bullet `trade_off_narrator.py` executive briefing box.
- **Verification & Audit:**
  - Automated audit confirmed **34/34** frozen Story A, Story B, `data_2`, and Negotiation Sensitivity figures match `report/tables/*.csv` 100% verbatim and fit the 2.5-page A4 budget cleanly.
- **Next Step:** Day 9 (`Dec 24`): Export 3 high-resolution 300-DPI report figures (`report/figures/`) and draft **Chapter 4.3 — Quantitative Cost Savings vs. Legacy SAP** (`2.5 pages`).

### `[2026-12-22]` — Day 7 Complete: Chapter 3.3 Manuscript Draft (`AI Optimization & Negotiation Formulation`, `3.5 Pages`)
- **Branch / Commit:** `ai_system` (`7ace330`)
- **Files Touched:** `report/chapters/chapter3_3_ai_formulation.md` *(new)*, `docs/plans/PLAN_AI_SYSTEM.md`, `DEVLOGS.md`
- **What Changed:**
  - **Chapter 3.3 Manuscript Draft (`report/chapters/chapter3_3_ai_formulation.md`, `3.5 A4 pages`):** Drafted Sections 3.3.1–3.3.3 with bilingual English–Traditional Chinese headings aligned 1-to-1 with Member 1's `data_2/*.xlsx` schema (Ch. 3.4) and Member 2's FastAPI/React/ADR 0001–0003 contracts (Ch. 3.1–3.2):
    - *Section 3.3.1 (1.0 p):* Causal daily cutoff (`Dataset.known_on(current_day)`, ADR 0003), frozen MES execution window `[0, t0 - 1]` vs. active window `[t0, H - 1]`, exogenous-first PO availability day $d^{\text{eff}}_{p,q}(t_0)$ (gating optional ML quantile buffers to prevent double-counting), **Figure 3.X** Mermaid rolling-horizon & pre-delivery buffer flowchart, and the shipment-level effective assembly deadline equation $D^{\text{eff}}_s = \max(0, \text{etd}_s - (\tau^{\text{test}}_s + \tau^{\text{cust}}_s) + \Delta^{\text{ext}}_s)$.
    - *Section 3.3.2 (1.5 pp):* Compact judge-friendly **Table 3.X** mapping every symbol directly to official `data_2/*.xlsx` sheets, core constraints (`C2` exact-unit integer yield, `C3` seconds-based `line_calendar` capacity + pure-linear setup persistence across off-days/idle days, `C4` $O(H)$ shared-BOM & lagged `SF` $\to$ `FG` conservation, `C5` binary full-shipment OTD `partial_allowed = 0`, `C6` soft ODM $\epsilon$-fairness, `C7` stability), integer-cent monetary disruption objective (`~$17,000` switching + daily/checkpoint SLA penalties + telescoped holding cost), 3 concurrent Pareto presets (`Options A/B/C`) vs. realized `Original SAP Production Plan`, and auto lot-scaling acceleration (`4.05s` at `110,000` TVs/mo, `8.37s` on 84-day `data_2`).
    - *Section 3.3.3 (1.0 p):* Real-time commercial negotiation parameter transformations (`Extend +k days` vs. `Refuse -> Boost Weight / Strict Lock`), warm-started CP-SAT counterfactual marginal saving recommender $\Delta \text{Cost}^{\text{neg}}(o, k)$, and **Table 3.Y** bridging Member 2's Pydantic request/response schemas (`RescheduleRequest`, `DelayOverride`, `DeadlineExtension`, `WeightOverride`, `RescheduleResult`) and frontend views (`#/feed`, `#/schedule`, `#/what-if`, `#/report`) directly to solver mechanics.
- **Verification & Audit:**
  - Verified 16/16 Member 1 `data_2/*.xlsx` table/column references, 15/15 Member 2 FastAPI/Pydantic/ADR 0003/UI route references, 6/6 frozen benchmark figures, and rendered prose+table sizing across the 3.5-page budget (`3.3.1`: 383 words + Fig. 3.X; `3.3.2`: 694 words + Table 3.X; `3.3.3`: 594 words + Table 3.Y).
- **Next Step:** Day 8 (`Dec 23`): Draft **Chapter 4.2 — Daily Crisis & Negotiation Case Study** (`2.5 pages`: Material Delay Order-Swap Walkthrough & Client B vs. Client C Negotiation Trade-Off Analysis).

### `[2026-12-21]` — Day 6 Complete: Theory Reference `v2.1` Sync & Chapter 2 Manuscript Draft (`3.0 Pages`)
- **Branch / Commit:** `ai_system` (`8ed0d75`)
- **Files Touched:** `docs/theory_v0.1.md`, `report/chapters/chapter2_tech_and_innovation.md` *(new)*, `docs/plans/PLAN_AI_SYSTEM.md`, `DEVLOGS.md`
- **What Changed:**
  - **Theory Specification Sync (`docs/theory_v0.1.md` → `v2.1`):** Updated the entire mathematical specification and Mermaid workflow diagram to match the finalized `v2.1` engine 1-to-1: Two-Tier 4-Workbook architecture (`1 Stable input_context.xlsx + 3 Daily/Weekly Operational Workbooks`), strict causal cutoff (`update_day <= t0`), exogenous-first delay feed with non-double-counted optional ML quantile buffer, auto lot-scaling factor $L$ (`select_auto_lot_size()`), seconds-based `line_calendar` capacity with off-day pruning, pure-linear setup-state persistence across idle/off-days (`setup_state`, `has_run`, `line_active`), shipment-level effective assembly deadline $D^{\text{eff}}_s$ with binary full-shipment indicators ($z^{\text{ot}}_s, z^{\text{fill}}_s \in \{0, 1\}$, `partial_allowed = 0`), integer-cent monetary objective minimizing configurable `~$17,000` economic changeover costs + daily/sparse-checkpoint SLA penalties + algebraically telescoped WIP holding costs, counterfactual negotiation formulation ($\Delta^{\text{ext}}_s, \mu_s, \lambda^{\text{lock}}_s, w'_s$), and the canonical `Original SAP Production Plan` baseline.
  - **Chapter 2 Manuscript Draft (`report/chapters/chapter2_tech_and_innovation.md`, `pp. 7–9`, 3.0 A4 pages):** Drafted bilingual-headed English publication manuscript (`1,631` body words including Tables 2.1 & 2.2) aligned with `ecomp2027` formatting and scoring rubrics (`30%` Creative Application + `30%` Practical E-Business Value):
    - *Section 2.1:* Legacy ERP/SAP PP/MRP bottlenecks vs. event-driven daily AI-APS rescheduling + **Table 2.1** (`572` words).
    - *Section 2.2:* Exact CP-SAT combinatorial optimization vs. myopic heuristics under shared BOMs, `~$17,000` switch costs, and `>100k`/mo auto lot-scaling (`562` words).
    - *Section 2.3:* Human-Centered AI deadline negotiation & refusal locking + **Table 2.2** Innovation Comparison Matrix (`489` words) + **7 verified APA 7th Edition references** with DOIs (`Jacobs & Weston, 2007`; `Ouelhadj & Petrovic, 2009`; `Perron et al., 2023`; `Pinedo, 2022`; `Shneiderman, 2020`; `Stadtler et al., 2015`; `Vieira et al., 2003`).
- **Verification & Audit:**
  - Audited 1-to-1 citation parity (7/7 authors matched between prose and APA 7 reference list), 19/19 frozen benchmark figures verified identically against `report/tables/` (`HEADLINE_RESULTS.md`, `benchmark_demo_stories.csv`, `negotiation_sensitivity.csv`, `benchmark_scalability.csv`), and 10/10 `v2.1` theory components verified in `docs/theory_v0.1.md`.
- **Next Step:** Day 7 (`Dec 22`): Draft **Chapter 3.3 — AI Optimization & Negotiation Formulation** (`3.5 pages`) aligned with M2's Ch. 3.1–3.2 API spec and M1's Ch. 3.4 schema.

### `[2026-12-20]` — Unified `main` Integration (`ai_system` + `web_app_system`) & Live `src/engine.py` Adapter
- **Branch / Commit:** `main` *(merges `ai_system` `0d95642` + `web_app_system` `e9d51d5`, plus live `src/engine.py` adapter)*
- **Files Touched:** `requirements.txt` *(resolved `openpyxl` merge conflict)*, `src/engine.py` *(replaced `EngineNotConnected` stub with live AI-APS v2.1 adapter)*, `tests/test_api.py` *(isolated 501 `EngineNotConnected` test with `use_engine` mock)*, `tests/test_engine_adapter_e2e.py` *(new multi-day & live FastAPI E2E suite)*, `DEVLOGS.md`
- **What Changed:**
  - **Clean Branch Integration on `main`:** Pulled `origin/web_app_system` and merged both `ai_system` (`3128b61`) and `web_app_system` (`8822c78`) into `main`, resolving the single overlap in `requirements.txt` while keeping all pinned FastAPI/Pydantic/Uvicorn/OpenPyXL/httpx2 and OR-Tools/AI dependencies.
  - **Live ADR 0003-Compliant Engine Adapter (`src/engine.py`):** Implemented `dataset_to_odm_bundle()` and `run_daily_reschedule(dataset, request) -> RescheduleResult` operating purely on the in-memory `Dataset.known_on(current_day)` payload (zero disk reads), scoping `production_plan` to known order demand per FG SKU on early days for apples-to-apples SAP Baseline comparison, mapping exact-date `DelayOverride`s, `DeadlineExtension`s, and `WeightOverride`s, solving all 3 CP-SAT options concurrently alongside the `Original SAP Production Plan` (`is_baseline=True`), computing per-option Gantt runs with changeover flags and shipment-rolled-up `OrderOutcome`s, and emitting plain-text (zero-Markdown) deterministic explanations.
- **Verification:**
  - `pytest tests/test_engine_contract.py tests/test_api.py tests/test_inputs.py tests/test_openapi_snapshot.py -v`: **70 passed, 0 skipped** (`20.57s`) — `test_engine_contract.py` `[no-overrides]` and `[with-overrides]` now pass live within `<= 15s`.
  - `pytest tests/test_engine_adapter_e2e.py -v`: **5 passed** (`28.68s`) across Day 0 (`5` orders), Day 5 (`30` orders), Day 7 (`40` orders), Day 83 (last horizon day), and live FastAPI `POST /api/scenarios/example/reschedule` verifying `Option B` cost `<=` SAP baseline.
  - AI System suite (`7` files): **33 passed** (`172.64s`). Combined unified `main` coverage: **108 passed, 0 skipped, 0 failed**.

### `[2026-12-20]` — Data Contract v2.1 Finalization (M1 Business Rules Alignment) & Re-Frozen Master Experimental Tables
- **Branch / Commit:** `ai_system` (`0d95642`)
- **Files Touched:** `src/solver/data2_loader.py`, `src/solver/cpsat_rescheduler.py`, `src/solver/baselines.py`, `src/kpi/evaluator.py`, `src/solver/negotiation.py`, `src/solver/service.py`, `src/kpi/run_benchmarks.py`, `tests/test_v21_data_contract_alignment.py` *(new)*, `docs/contracts/API_CONTRACT_V2.md`, `docs/contracts/sample_daily_summary_data2.json`, `docs/contracts/sample_reschedule_data2.json`, `docs/contracts/sample_reschedule_v1.json`, `report/tables/*.csv`, `report/tables/headline_summary.json`, `report/tables/HEADLINE_RESULTS.md`, `docs/plans/PLAN_AI_SYSTEM.md`, `DEVLOGS.md`
- **What Changed:**
  - **Split 4-Workbook Loader & Dynamic Rule Parameters (`data2_loader.py`, `service.py`):** Enabled decoupled loading of 1 stable `input_context.xlsx` alongside 3 daily/weekly updated operational workbooks (`input_orders.xlsx`, `input_production.xlsx`, `input_materials.xlsx`) with per-file mtime cache invalidation, dynamic `cost_parameters` parsing (`fx_vnd_per_usd`, `sf_holding_usd_day`, `fg_holding_usd_day`, `max_extension_days`, priority class weights, `economic_changeover_cost_usd`), and inactive/closed PO deduplication (`received`, `closed`, `cancelled` / `đã nhập kho`, `đã hủy`).
  - **Configurable `~$17,000` Economic Changeover Cost (`data2_loader.py`, `service.py`):** Aligned with M1's confirmed economic switching cost (`$17,000.00` default configurable via `cost_parameters` or API `economic_changeover_cost_usd`), while retaining `direct_labor_changeover_cost_usd` (`$12.58–$39.30`) on `lines` for full cost-component transparency.
  - **Strict Binary Full-Shipment OTD per `shipment_id` (`partial_allowed = 0`) (`cpsat_rescheduler.py`, `evaluator.py`, `negotiation.py`, `service.py`):** Upgraded constraint `(C5)` and `evaluate_schedule()` to enforce binary all-or-nothing shipment fulfillment ($ot_s = \text{ship\_qty}_s \cdot z_s, z_s \in \{0,1\}$) and per-day tardiness (`penalty_usd_unit_day * ship_qty * days_late`) across all 82 `shipment_id`s in `data_2`, adding sparse checkpoint backlog variables, C++ `LinearExpr.WeightedSum` objective assembly, and single-pass presolve (`max_presolve_iterations=1`) on `H > 40`. Exposed `shipment_status` and `shipment_otd_pct` in `service.py` (`v2.1.0`) while preserving rolled-up `order_status` for 100% Web App backward compatibility.
  - **Original SAP Production Plan Baseline & Multi-Day Campaign Warm-Start (`baselines.py`, `evaluator.py`):** Upgraded `run_sap_static_baseline()` to construct its nominal weekly release schedule directly from `input_production.xlsx -> production_plan` (when present) and simulate realized execution under `material_plan_updates` (vectorized in $O(H)$), paired with 12-day SF/FG campaign-batched warm-starts for CP-SAT.
  - **Re-Frozen Day 5 Master CSVs & Headline Report (`report/tables/`):**
    - **Story A (Delay Swap):** `Option B` `100.0%` OTD, saves **`\$23,559.60` (`+53.00%`)** vs. SAP (`0.66s`).
    - **Story B (Urgent Penalty):** `Option B` `100.0%` OTD, saves **`\$23,655.65` (`+39.18%`)** vs. SAP (`0.98s`).
    - **Story C (Shared-BOM Shock):** `Option B` `55.56%` OTD (`0` crashes), saves **`\$109,108.87` (`+77.41%`)** vs. SAP (`1.32s`).
    - **Official `data_2` (84-Day, 56,355 TVs, 82 Shipments, `\$17k` Switch Cost vs. `Original SAP Production Plan`):** `Option B` delivers **`89.97%` OTD** (`+10.00 pp` vs. `Original SAP Production Plan` `79.97%`; `92.68%` full-shipment count OTD [`76/82` vs. `71/82`]), cuts `$17,000` line switches in half (`194 → 97`), and saves **`\$1,628,540.32` (`+41.14%`)** (`\$3,958,290.30 → \$2,329,749.98`) in `8.37s`.
    - **30-Day Rolling (`110,000` TVs/mo):** `Option B` **`96.57%` OTD** (`+6.98 pp`), saves **`\$711,041.63` (`+86.08%`)** (`\$825,984.82 → \$114,943.19`), `91.98%` stability, `mean 2.50s / p95 3.37s` runtime.
    - **Negotiation Sensitivity:** `+3d` extension saves **`\$16,980.00`** vs. client refusal (avoiding 1×`\$17,000` switch) and **`\$4,990.00`** vs. baseline.
- **Verification & Runtime:**
  - Command: `conda deactivate; .\.venv\Scripts\python.exe -m pytest tests/ -v`
  - Result / Solve Time: **33/33 tests passed** across all 7 test files (`test_v21_data_contract_alignment.py`: 4/4, `test_day5_benchmarks_freeze.py`: 4/4 in `1.75s`, `test_data2_and_service.py`: 6/6, `test_day2_scaling_and_buffers.py`: 4/4, `test_day3_monetary_and_negotiation.py`: 5/5, `test_day4_sap_narrator_and_e2e.py`: 3/3, `test_feasibility.py`: 7/7 including Streamlit AppTest).
- **Next Step:** Day 6 (`Dec 21`): Sync `docs/theory_v0.1.md` to v2.1 notation/equations (`1 Input Context + 3 Operational Workbooks`, binary full-shipment $z_s \in \{0,1\}$, `Original SAP Production Plan` baseline) and draft **Chapter 2** (`3.0 pages`).

### `[2026-12-20]` — Day 5 Complete: Automated Benchmark Suite & Frozen Master Experimental Tables
- **Branch / Commit:** `ai_system` *(builds on Day 4 commit `81e59c6`; uncommitted — ready for review/commit)*
- **Files Touched:** `src/kpi/run_benchmarks.py` *(new)*, `tests/test_day5_benchmarks_freeze.py` *(new)*, `report/tables/benchmark_demo_stories.csv` *(new)*, `report/tables/benchmark_rolling_30d.csv` *(new)*, `report/tables/benchmark_rolling_30d_summary.csv` *(new)*, `report/tables/negotiation_sensitivity.csv` *(new)*, `report/tables/benchmark_scalability.csv` *(new)*, `report/tables/headline_summary.json` *(new)*, `report/tables/HEADLINE_RESULTS.md` *(new)*, `docs/plans/PLAN_AI_SYSTEM.md`, `DEVLOGS.md`
- **What Changed:**
  - **Automated Benchmark Suite (`src/kpi/run_benchmarks.py`):** Built reproducible CLI runner benchmarking all 5 methods (`Legacy SAP Static`, `FCFS`, `Option A`, `Option B`, `Option C`) across 4 suites: (1) 3 Showcase Demo Stories + Official 84-day `data_2` Excel dataset, (2) 30-day rolling daily simulation on `110,000` TVs/month with 5 scheduled exogenous material delay shocks, (3) `4×3` Negotiation Sensitivity Matrix (`Extension 0..+3d × Weight 1x/2x/5x` + `strict_lock=True` refusal row), and (4) Runtime Scalability benchmark (`3.8k → 110k` units/month).
  - **Frozen Master CSVs & Cross-Team Headline Report (`report/tables/`):** Exported all 5 CSV tables, `headline_summary.json`, and `HEADLINE_RESULTS.md` with explicit `ecomp2027` synthetic data disclosure so M1, M2, and M3 quote 100% identical numbers:
    - **Story A (Delay Swap):** `Option B` `100.0%` OTD, saves **`\$23,348.45` (`+52.53%`)** vs. SAP Static (`0.54s`).
    - **Story B (Urgent Penalty):** `Option B` `100.0%` OTD, saves **`\$23,655.65` (`+39.18%`)** vs. SAP Static (`0.94s`).
    - **Story C (Shared-BOM Shock):** `Option B` `55.56%` OTD (0 crashes), saves **`\$109,047.50` (`+77.36%`)** vs. SAP Static (`1.16s`).
    - **Official `data_2` (84-Day, 56,355 TVs):** `Option B` `90.91%` OTD (`+19.47 pp`), saves **`\$28,736.10` (`+23.65%`)** vs. SAP Static.
    - **30-Day Rolling (`110,000` TVs/mo):** `Option B` `97.58%` OTD (`+7.99 pp`), saves **`\$481,435.94` (`+58.29%`)** vs. SAP Static (`\$825,985 → \$344,549`), `91.11%` stability, `mean 2.04s / p95 2.43s` runtime (`3,160×` speedup vs. `3.5h` manual SAP/Excel rework).
    - **Negotiation Sensitivity:** `+3d` extension saves **`\$16,980.00`** vs. client refusal (avoiding 1×`\$17,000` switch) and **`\$4,990.00`** vs. baseline.
  - **Frozen Artifact Integrity Tests (`tests/test_day5_benchmarks_freeze.py`):** Added 4 unit tests validating file existence, schema completeness, positive cost savings, sensitivity crossover proof, `< 5s` scalability, and live reproducibility.
- **Verification & Runtime:**
  - Command: `conda deactivate; .\.venv\Scripts\python.exe -m pytest tests/test_day5_benchmarks_freeze.py -v`
  - Result / Solve Time: **4/4 Day 5 tests passed** (full benchmark freeze ran in `110.24s`).
- **Next Step:** Day 6 (`Dec 21`): Sync `docs/theory_v0.1.md` to v2.0 notation/equations and draft **Chapter 2** (`3.0 pages`: *E-Business Technology & AI Rescheduling Innovation*).

### `[2026-12-19]` — Day 4 Complete: Legacy SAP Static Baseline, Deterministic Swap Narrator v2 & End-to-End Integration Suite
- **Branch / Commit:** `ai_system` *(builds on Day 3 commit `a297e8b`; uncommitted — ready for review/commit)*
- **Files Touched:** `src/solver/baselines.py`, `src/explain/trade_off_narrator.py`, `src/solver/service.py`, `src/solver/cpsat_rescheduler.py`, `src/solver/data2_loader.py`, `tests/test_feasibility.py`, `tests/test_day4_sap_narrator_and_e2e.py` *(new)*, `docs/contracts/API_CONTRACT_V2.md`, `docs/contracts/sample_reschedule_data2.json`, `docs/contracts/sample_reschedule_v1.json`, `docs/plans/PLAN_AI_SYSTEM.md`, `DEVLOGS.md`
- **What Changed:**
  - **Legacy SAP Static Baseline (`src/solver/baselines.py`):** Implemented canonical `run_sap_static_baseline()` replicating legacy SAP static sequencing (sorting by raw `etd_day`/`due_day` ascending, breaking ties by total client monthly order volume descending, ignoring 7-day QC/customs buffers and `~17,000` changeover batching) with 2-phase realized shop-floor execution (`simulate_realized_execution()`) when material delays hit, exposing line starvation and backlog deferrals while remaining 100% physically feasible.
  - **Deterministic Order-Swap & Cost Narrator v2 (`src/explain/trade_off_narrator.py`, `service.py`):** Added `detect_order_swaps()` tracing delayed RM/SF alerts through the 2-stage BOM and comparing AI vs. SAP FG line schedules to pinpoint deferred vs. promoted orders/clients, plus `generate_v2_explanation_bullets()` and upgraded `generate_tradeoff_narrative()` producing the 4 structured offline bullets (`Trigger`, `Action`, `Cost Impact`, `Negotiation Advice`) and exposing `swap_analysis` in the JSON contract.
  - **Long-Horizon Warm-Start Pass Separation & v2 CSV Alert Surfacing (`baselines.py`, `service.py`, `cpsat_rescheduler.py`, `data2_loader.py`):** Added `separate_late_pass` for `H > 35` EDF warm-starts so already-late orders never steal Day-`t0` capacity from achievable orders, jumping `data_2` (`current_day=5`) `Option B` OTD from `69.41%` to **`90.91%`** (`+19.47 pp` vs. `SAP Static` `71.44%`) and saving **`\$29,414.60` (`+24.2%`)** in total disruption cost. Also surfaced v2 CSV `po_arrivals.reported_delay_days` directly in `apply_observed_material_updates()`.
  - **Pytest Suite v2 & 3 Showcase Demo Stories E2E (`tests/test_feasibility.py`, `tests/test_day4_sap_narrator_and_e2e.py`):** Added v2 lot-scaling, 7-day buffer, `17,000` changeover cost, negotiation override, and narrator tests into `tests/test_feasibility.py`, plus end-to-end integration tests across all 3 M1-aligned showcase demo stories (Story A: Client A 65" delay -> promote Client B 55"; Story B: Client C negotiation vs. `strict_lock`; Story C: multi-material shared-BOM port congestion shock), each running through `service.py` in `< 10s`.
- **Verification & Runtime:**
  - Command: `conda deactivate; .\.venv\Scripts\python.exe -m pytest tests/ -v`
  - Result / Solve Time: **25/25 tests passed** (`test_day4_sap_narrator_and_e2e.py`: 3/3 in `6.82s`; `test_feasibility.py`: 7/7 passed including Streamlit AppTest). On `data_2` (`current_day=5`), `Option B` delivers `90.91%` OTD and saves `\$29,414.60` (`+24.2%`) vs. `SAP Static`; on `data/odm_tv_v1`, `Option B` delivers `100.0%` OTD and saves `\$14,701.07` in `4.33s`.
- **Next Step:** Day 5 (`Dec 20`): Build `src/kpi/run_benchmarks.py` for automated 3-story + 30-day rolling benchmark runs and negotiation sensitivity sweeps (`Extension 0..+3d` × `Weight 1x/2x/5x`), freezing master CSV results under `report/tables/`.

### `[2026-12-18]` — Day 3 Complete: Monetary Cost Objective (`~17,000` Switch Cost), Exogenous Delay Feed & Client Negotiation Engine
- **Branch / Commit:** `ai_system` *(builds on Day 2; uncommitted — ready for review/commit)*
- **Files Touched:** `src/solver/cpsat_rescheduler.py`, `src/kpi/evaluator.py`, `src/solver/negotiation.py` *(new)*, `src/solver/service.py`, `src/solver/data2_loader.py`, `src/solver/baselines.py`, `tests/test_day3_monetary_and_negotiation.py` *(new)*, `docs/contracts/API_CONTRACT_V2.md`, `docs/contracts/sample_reschedule_data2.json`, `docs/contracts/sample_reschedule_v1.json`, `docs/plans/PLAN_AI_SYSTEM.md`, `DEVLOGS.md`
- **What Changed:**
  - **Monetary Cost Objective & Pure-Linear Setup Persistence (`cpsat_rescheduler.py`, `evaluator.py`):** Replaced dimensionless objective weights with an integer-cent (`100 = \$1.00`) monetary cost objective minimizing `Changeover Switching Cost (lines.changeover_cost)` + `Contractual SLA Late-Penalty Cost` + algebraically telescoped `WIP/Inventory Holding Cost` + soft ODM fairness + stability. Modeled inter-day setup persistence across off-days and idle days using pure linear inequalities (zero `OnlyEnforceIf`/`AddMaxEquality`), preventing idle-gap cheating and zeroing false startup/post-Sunday switches so CP-SAT and `evaluator.py` match 1-to-1. Added `Changeover_Cost_USD`, `Total_Disruption_Cost_USD`, and `Cost_Saved_vs_SAP_USD` to `kpi_summary`.
  - **Exogenous Upstream Delay Feed (`cpsat_rescheduler.py`):** Upgraded `compute_effective_po_arrivals()` to ingest `reported_delay_days` and `delay_reason` natively without double-counting uncertain ML quantile buffers on POs with confirmed Purchasing/Logistics ETA updates, while retaining `delay_predictor.py` (`P50/P80/P90`) behind an explicit `use_ml_risk_buffer` toggle + `delay_source` provenance column.
  - **Client Negotiation & Priority-Weight Override Engine (`src/solver/negotiation.py`, `service.py`):** Implemented `apply_negotiation_overrides()` (supporting `weight_overrides`, `strict_locks` with `>= 5x` priority and extension lock-out, and `+0..+5` day `deadline_extensions`), `recommend_deadline_negotiations()` (ranking top 1–3 penalty or changeover-bottleneck orders with warm-started CP-SAT counterfactual `projected_cost_saving`, `projected_changeover_saving`, `projected_penalty_saving`, and `changeovers_avoided`), and `evaluate_negotiation_whatif()`.
  - **Re-tuned 3 Trade-Off Presets & Contract Refresh:** Aligned `SCENARIO_PRESETS` to `Option A` (*Strict Contract & VIP Protection*, `allow_deadline_extensions=False`), `Option B` (*Minimum Total Cost — Recommended*), and `Option C` (*Low-Changeover & Negotiation-Assisted*), wired `strict_locks` + counterfactual recommendations into `run_daily_reschedule()`, and refreshed `docs/contracts/`.
- **Verification & Runtime:**
  - Command: `conda deactivate; .\.venv\Scripts\python.exe -m pytest tests/ -v`
  - Result / Solve Time: **21/21 tests passed** (5/5 Day 3 tests in `6.85s`; 84-day `data_2` `run_daily_reschedule()` with 3 concurrent CP-SAT presets + 3 parallel CP-SAT counterfactual negotiation solves completes in `~10.7s`, surfacing solver-verified savings on `ORD002` `\$7,119.61`, `ORD015` `\$4,737.91`, `ORD010` `\$2,255.20`).
- **Next Step:** Day 4 (`Dec 19`): Implement full `run_sap_static_baseline()` in `src/solver/baselines.py`, upgrade `src/explain/trade_off_narrator.py` to v2 order-swap & cost explanations, and execute end-to-end team integration with M1 scenarios and M2 Web App.

### `[2026-12-17]` — Day 2 Complete: Auto Lot-Scaling, Seconds-Based `line_calendar` Capacity & 7-Day Pre-Delivery Buffers
- **Branch / Commit:** `ai_system` *(builds on Day 1 commit `53eae64`; uncommitted — ready for review/commit)*
- **Files Touched:** `src/solver/cpsat_rescheduler.py`, `src/solver/baselines.py`, `src/kpi/evaluator.py`, `src/solver/service.py`, `tests/test_day2_scaling_and_buffers.py` *(new)*, `docs/contracts/sample_reschedule_data2.json`, `docs/contracts/sample_reschedule_v1.json`, `docs/plans/PLAN_AI_SYSTEM.md`, `DEVLOGS.md`
- **What Changed:**
  - **Auto Lot-Scaling with Exact Conservation (`cpsat_rescheduler.py`):** Added `select_auto_lot_size()` scaling off monthly order volume (`< 20k -> L=1`, `20k–80k -> up to L=50`, `>= 80k -> L=100`, capped at `<= min_fg_line_cap // 10` so single-shift lines keep `< 10%` quantization loss). Kept decision variables `x_lot[i,l,d]` in integer lots while tracking `g_u[i,d]`, `ot[oid]`, `fill[oid]`, and BOM conservation in exact units — eliminating integer yield floor-truncation loss and guaranteeing zero BOM/yield/capacity violations after unscaling.
  - **Seconds-Based `line_calendar` Capacity & Off-Days (`cpsat_rescheduler.py`, `baselines.py`, `evaluator.py`):** Added `build_time_capacity_lookup()` honoring `sec_per_unit * starts + changeover_min * 60 * c_intra <= available_sec[line, day]` and skipping variable creation on `0`-sec off-days (Sundays/holidays), with seamless fallback to unit-based `capacity_per_day` on legacy CSVs.
  - **7-Day QC Testing & Customs Pre-Delivery Buffers (`cpsat_rescheduler.py`, `evaluator.py`, `baselines.py`, `service.py`):** Added `compute_effective_due_series()` enforcing $D^{\text{eff}}_o = \max(0, \text{due\_day}_o - \text{testing\_lead\_days}_o - \text{customs\_lead\_days}_o)$ in constraint `(C5)` and `evaluate_schedule()`, exposing `raw_delivery_due_day`, `testing_lead_days`, `customs_lead_days`, and `effective_assembly_due_day` in `order_fulfillment_df` while keeping `SAP Static` on raw delivery deadlines (`use_effective_due=False`).
  - **Two-Pass `fill_hint` Feasibility Fix:** Fixed warm-start `fill_hint` allocation so horizon slack is distributed after reserving all `ot_hint`, guaranteeing 100% feasible warm-starts at `t=0` across `data_2` with active material delay updates.
  - **Day 2 Test Suite & Contract Refresh:** Created `tests/test_day2_scaling_and_buffers.py` covering auto lot-size selection, `data_2` seconds/off-day/BOM conservation, 7-day QC + customs buffer enforcement, and a synthetic `110,000`-unit/month 30-day stress benchmark; refreshed `docs/contracts/` sample JSON payloads.
- **Verification & Runtime:**
  - Command: `conda deactivate; .\.venv\Scripts\python.exe -m pytest tests/ -v`
  - Result / Solve Time: **16/16 tests passed** (`136.07s` total including Streamlit AppTest). `110k/month` benchmark (`lot_size=100`, `num_workers=8`, `relative_gap_limit=0.01`): `Option A` `OPTIMAL` in `2.47s`, `Option B` `OPTIMAL` in `3.73s`, `Option C` `FEASIBLE` in `3.99s` (all `100.0%` OTD, `\$0.00` SLA penalty). 84-day `data_2` (`lot_size=10`, seconds mode): `FEASIBLE` in `3.84s` with `0` off-day/seconds/BOM violations.
- **Next Step:** Day 3 (`Dec 18`): Upgrade CP-SAT objective to explicit monetary cost minimization (`cost_per_changeover_usd` / `~17,000` switch cost + SLA late penalty + holding cost), build `src/solver/negotiation.py` (`recommend_deadline_negotiations()` + weight/extension what-if), and re-tune `Option A/B/C` presets.

### `[2026-12-16]` — Day 1 Complete: `data_2/` Excel Adapter, Stateless JSON Service API & Frozen M2 Contracts
- **Branch / Commit:** `ai_system` (`53eae64`)
- **Files Touched:** `requirements.txt`, `src/solver/data2_loader.py` *(new)*, `src/solver/cpsat_rescheduler.py`, `src/solver/baselines.py`, `src/kpi/evaluator.py`, `src/solver/service.py` *(new)*, `docs/contracts/API_CONTRACT_V2.md` *(new)*, `docs/contracts/sample_reschedule_data2.json` *(new)*, `docs/contracts/sample_daily_summary_data2.json` *(new)*, `docs/contracts/sample_reschedule_v1.json` *(new)*, `tests/test_data2_and_service.py` *(new)*, `tests/test_feasibility.py`, `docs/plans/PLAN_AI_SYSTEM.md`, `DEVLOGS.md`
- **What Changed:**
  - Created and switched to isolated branch `ai_system`, added `openpyxl>=3.1.0` to `requirements.txt`, and installed it into `.venv`.
  - Built `src/solver/data2_loader.py` to ingest all 4 official `data_2/*.xlsx` workbooks (`input_context`, `input_orders`, `input_production`, `input_materials`), normalizing Excel dates/serials relative to `cau_hinh.planning_start_date`, mapping Vietnamese categorical values (`Lớn`/`Nhỏ`, `đã duyệt`/`đề xuất`, delay reasons, channels), and injecting safe v2.0 fallback defaults onto legacy CSV bundles via unified `load_odm_bundle()`.
  - Eliminated quadratic/cubic horizon bottlenecks across the core engine: replaced $O(H^2)$ BOM sums in `cpsat_rescheduler.py` with $O(H)$ prefix variables + complete warm-start hints (cutting 84-day `data_2` solve time from `18.3s` to `3.1s`), replaced $O(H^3)$ scans in `baselines.py` with $O(1)$ incremental arrays (`221.8s` → `0.63s`), and replaced per-day pandas filters in `evaluator.py` with $O(H)$ prefix sums (`0.78s` → `<0.05s`).
  - Implemented stateless JSON API in `src/solver/service.py` (`run_daily_reschedule()` + `get_daily_summary()`) supporting exogenous `material_plan_updates` filtered by `update_day <= current_day`, `delay_overrides` (by PO or material), `weight_overrides`, `deadline_extensions`, concurrent 3-option CP-SAT execution, monetary cost summaries, negotiation candidates, and deterministic explanations.
  - Exported frozen v2.0.0 contract spec and sample JSON payloads under `docs/contracts/` for Member 2 (Web Dev).
- **Verification & Runtime:**
  - Command: `conda deactivate; .\.venv\Scripts\python.exe -m pytest tests/test_data2_and_service.py -v` & `pytest tests/test_feasibility.py -v`
  - Result / Solve Time: **12/12 tests passed** (`test_data2_and_service.py`: 6/6 in `11.20s`; `test_feasibility.py`: 6/6 passed including Streamlit AppTest). `run_daily_reschedule()` completes in `2.90s` on `data/odm_tv_v1` (`100.0%` OTD) and `5.34s` on full 84-day `data_2` (`56,355` units, `90.52%` OTD, pre-lot-scaling).
- **Next Step:** Day 2 (`Dec 17`): Implement automatic lot-scaling (`lot_size`), seconds-based `line_calendar` capacity constraints, and pre-delivery `ready_by_day` (7-day QC testing + customs) enforcement in `cpsat_rescheduler.py` and `evaluator.py`.

### `[2026-12-16]` — Repository Governance, `data_2/` Schema Audit & Pre-Branch Setup
- **Branch:** `main` *(preparing branch-off to `ai_system`)*
- **Summary:**
  - Inspected all 4 official sample Excel workbooks in `data_2/` (`input_context.xlsx`, `input_orders.xlsx`, `input_production.xlsx`, `input_materials.xlsx`) and mapped every sheet/column against the legacy v0.1 CSV engine.
  - Created root `AGENTS.md` enforcing `conda deactivate` before terminal commands, mandatory `ai_system` branch creation before coding, strict `AI_SYSTEM` role isolation, and `data_2/` read-only handling.
  - Created root `DEVLOGS.md` recording the legacy-to-v2 migration matrix and daily devlog protocol.
- **Next Immediate Action (Start of Day 1 — `Dec 16` on `ai_system`):**
  1. Run `conda deactivate; git checkout -b ai_system`.
  2. Add `openpyxl` to `requirements.txt` & install into `.venv`.
  3. Implement `src/solver/data2_loader.py` + `src/solver/service.py` to ingest `data_2/*.xlsx` and publish the frozen JSON output contract to Web Dev (`M2`).

### `[2026-12-15]` — 10-Day `AI_SYSTEM` Daily Execution Plan (`Dec 16 – Dec 25`)
- **Branch:** `main`
- **Files Updated:** `docs/plans/PLAN_AI_SYSTEM.md`
- **Summary:** Redesigned the AI System Lead roadmap into a step-by-step daily schedule from `Dec 16` to `Dec 25`, aligning solver deliverables with Trello Shared Milestones (`First full run, end to end` on `Dec 19` and `Full draft ready` on `Dec 25`).

### `[2026-12-10]` — SAP Workflow Alignment & 3-Member Modular Planning (`v2.0`)
- **Branch:** `main` (`commit d429a6a`)
- **Files Updated:** `docs/draft_conversation.md`, `docs/PLANNING.md`, `docs/plans/PLAN_DATA.md`, `docs/plans/PLAN_WEB_APP.md`, `docs/plans/PLAN_AI_SYSTEM.md`
- **Summary:** Captured real factory SAP pain points (high daily order volume, 7-day QC testing & customs buffers, model changeover costs, deadline negotiation vs. contract penalties, and CERPS email confirmation allowing disclosed synthetic data) and split the project into 3 role-owned plans.

### `[2026-12-04]` — Project Initialization & Preliminary MVP `v0.1` *(Legacy Plan)*
- **Branch:** `main` (`commits 400234a`, `653e0f4`)
- **Files Created:** `docs/drafts_2.md`, `docs/theory_v0.1.md`, `data/odm_tv_v1/*.csv`, `src/*`, `app.py`, `tests/test_feasibility.py`, `README.md`, `requirements.txt`, `.gitignore`
- **Summary:** Built initial proof-of-concept two-stage CP-SAT solver, Quantile ML predictor, 3 baselines, 4-tab Streamlit demo, and 8 passing unit tests on toy CSV data.

---

## 4. Template for Future `ai_system` Devlog Entries

> *Append new entries at the top of Section 3 whenever completing a task or commit on branch `ai_system`:*

```markdown
### `[YYYY-MM-DD]` — <Short Milestone Title>
- **Branch / Commit:** `ai_system` (`<commit-hash or uncommitted>`)
- **Files Touched:** `...`
- **What Changed:**
  - ...
- **Verification & Runtime:**
  - Command: `conda deactivate; .\.venv\Scripts\python.exe -m pytest ...`
  - Result / Solve Time: `...`
- **Next Step:** `...`
```
