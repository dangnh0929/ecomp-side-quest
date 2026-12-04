# Master Project Plan — `ecomp2027` Competition Entry

> **Exclusive Target Competition:** **2027 E化系統創意應用競賽 (`ecomp2027`)** (`https://cerps.org.tw/zh-TW/article/seminar/ecomp2027`)  
> **Organizers:** Feng Chia University (逢甲大學) & Chinese Enterprise Resource Planning Society (CERPS, 中華企業資源規劃學會)  
> **Planning Kickoff Date (Day 1):** **2026-12-04**  
> **Preliminary Submission Deadline:** **2026-12-31** *(**28 days** total including today)*  
> **Preliminary Results Announcement:** Expected **2027-01-29**  
> **Final Round & In-Person Live Demo:** **2027-03-20 (Saturday)** at Feng Chia University, Taichung  

---

## 1. Strategic Positioning & Project Objectives

### 1.1. Core Strategic Decisions
1. **100% Exclusive Focus on `ecomp2027`:** Do not submit a parallel manuscript to the `ICBDERP 2027` conference. Concentrate all engineering and writing effort on the **30-page enterprise system report** and the **interactive Web Prototype (Live System Demo)**, completely eliminating any dual-submission or self-plagiarism compliance risk.
2. **Retain the ODM TV Electronics Manufacturing Domain:** Address **Two-Stage Dynamic Production Rescheduling (`SF` Semi-Finished Goods → `FG` Finished TVs) coupled with Shared-BOM Component Allocation under Material Arrival Uncertainty**.
3. **Frame Strictly for CERPS / ERP Judges:** Present the system not as an isolated mathematical script, but as an **AI-APS (AI-Enabled Advanced Planning & Scheduling) extension module tightly integrated with enterprise ERP (`SD`, `PP/MRP`, `MM/ASN`, and `MES`)**.

### 1.2. Alignment Matrix with Official `ecomp2027` Scoring Criteria

| Official Evaluation Criterion | Preliminary | Finals | Strategic Design Lever to Maximize Score |
| :--- | :---: | :---: | :--- |
| **企業 e 化價值實踐**<br>*(Practical E-Business Value)* | **30%** | **25%** | Explicit integration architecture across 4 ERP modules (`SD`, `PP/MRP`, `MM/ASN`, `MES`); translate optimization outputs into **6 executive ODM manufacturing KPIs** (OTD%, SLA late-penalty cost saved, WIP holding cost, changeover count, schedule stability %, and planner rescheduling turnaround time). |
| **創意應用**<br>*(Creative Application)* | **30%** | **25%** | 3-Layer **Uncertainty-Aware Predict-and-Reallocate** architecture: (1) **Quantile ML** forecasting PO arrival delay quantiles ($P_{50}, P_{80}, P_{90}$), (2) **Risk-Aware Two-Stage CP-SAT** jointly resolving **Shared-BOM** contention, `yield` loss, ODM customer $\epsilon$-fairness, and *Schedule Stability*, (3) **3 Trade-off Schedule Options** paired with natural-language decision explanations. |
| **書面資料 / 個案文件完整性**<br>*(Document & Case Completeness)* | **30%** | **25%** | Transparent empirically-grounded benchmark dataset with verified DOIs/licenses; quantitative benchmarking against **3 Baselines** (`FCFS`, `EDD`, `Naive Deterministic CP-SAT`); complete ERD, As-Is/To-Be workflows, UI walkthroughs, and sensitivity analyses. |
| **投稿格式符合規範**<br>*(Formatting Compliance)* | **10%** | — | Strict adherence to the **≤ 30 A4 pages** ceiling, 2 cm margins, Traditional Chinese *標楷體* (BiauKai) + English *Times New Roman* 12 pt, 1.15 line spacing, **APA 7th Edition** citations, and identical `.docx` + `.pdf` files named `隊伍名稱_作品名稱`. |
| **簡報或演示表達能力**<br>*(Presentation & Live System Demo)* | — | **25%** | Real-time interactive **Streamlit** dashboard featuring a *What-if Disruption Simulator* ("`DRV_IC` delayed by 4 days → Re-optimize in < 10 seconds → Pre/Post Gantt & KPI comparison") backed by a pre-recorded fallback demo video. |

### 1.3. Proposed Project Titles
- **Traditional Chinese (for official `ecomp2027` cover & registration):** 智慧型雙階段產線動態重排程與共用料件配置決策支援系統：以電視 ODM 電子製造業供應延遲風險為例
- **English:** *AI-Enabled Two-Stage Dynamic Production Rescheduling and Shared-BOM Allocation Decision Support System for ODM TV Manufacturing under Supply Delay Uncertainty*

---

## 2. ERP – AI-APS Business Architecture & Dataset Strategy

### 2.1. End-to-End ERP – AI-APS – MES Integration Architecture

```mermaid
flowchart LR
    subgraph ERP["Enterprise ERP Core (SAP / Odoo Schema)"]
        SD["Sales & Distribution (SD)<br/>ODM Customer Orders, Due Dates, VIP Tiers"]
        PP["Production Planning (PP/MRP)<br/>2-Stage Shared BOMs, Yields, Work Centers"]
        MM["Materials Management (MM)<br/>Purchase Orders (PO), Vendor Logs, ASN"]
    end

    subgraph APS["Proposed Module: AI-APS Decision Support Engine"]
        L1["Layer 1: Quantile ML Predictor<br/>Forecasts PO Arrival Delay Quantiles P50 / P80 / P90"]
        L2["Layer 2: Risk-Aware Two-Stage CP-SAT<br/>SF-FG Flow, Yield Loss, Changeovers,<br/>ODM Fairness & Schedule Stability"]
        L3["Layer 3: Interactive DSS & Explainable AI<br/>3 Trade-off Options + What-if Simulator<br/>+ Automated Trade-off Narrator"]
    end

    subgraph MES["Shop-Floor Execution (MES)"]
        WO["Released Work Orders<br/>Material Kitting & Daily SF/FG Line Schedules"]
    end

    SD --> L2
    PP --> L2
    MM --> L1
    L1 -->|"Risk-Adjusted Material Availability Windows"| L2
    L2 -->|"3 Pareto Trade-off Schedules & KPIs"| L3
    L3 -->|"Planner Selects & Approves Option"| WO
    WO -.->|"Actual Good Output (Yield) & Inventory Feedback"| PP
```

### 2.2. Standardized Dataset Strategy (Option A — *Empirically-Grounded Composite Benchmark*)

To ensure **100% license compliance**, **genuine ML training + combinatorial optimization**, and **zero dependency on slow corporate NDA approvals within 28 days**, the project synthesizes verified open datasets audited in `docs/drafts_2.md`:

| System Data Table | Canonical Repo CSV Path | Verified Open Source & License | Mapping & Calibration to ODM TV Manufacturing |
| :--- | :--- | :--- | :--- |
| **1. Historical Supplier Shipments & Active POs** *(Trains Layer 1 ML)* | `data/odm_tv_v1/supplier_history.csv`<br>`data/odm_tv_v1/po_arrivals.csv` | - **SynDelay** (`lx249/syndelay`, Univ. of Cambridge 2025 — Open Access)<br>- **DataCo Smart Supply Chain** (`DOI: 10.17632/8gx2fvg2k6.5` — `CC BY 4.0`)<br>- Maritime delay bounds calibrated to **Sea-Intelligence** statistics (3–8 days) | Extract shipping mode, route distance, supplier reliability, and port congestion features to train **Quantile LightGBM / Gradient Boosting** predicting arrival delays for `DRV_IC`, `PWR_BRD`, `OC_PANEL_55`, `OC_PANEL_65`, and `MAIN_SOC`. |
| **2. Item Master (RM, SF, FG) & Process Yields** | `data/odm_tv_v1/items.csv` | - `Production.Product` & `WorkOrder.ScrappedQty` relational schema from **Microsoft AdventureWorks** (`MIT License`) | Define three `type` levels: `RM` (Raw Materials), `SF` (Semi-Finished subassemblies: `PANEL_MOD_55`, `PANEL_MOD_65`, `PCBA_MAIN_4K`, `PCBA_MAIN_FHD` with `transfer_lag = 1` day, `yield_pct = 98%`), and `FG` (6 ODM TV models 43"–65" with `yield_pct = 96%–98.5%`). |
| **3. Two-Stage Shared Bill of Materials (BOM)** | `data/odm_tv_v1/bom.csv` | - `Production.BillOfMaterials` (**AdventureWorks**, `MIT`)<br>- Component commonality ratios referenced from **Stadtler & Sürie MLCLSP** | Construct a 2-tier DAG (`RM` → `SF` → `FG`) where bottleneck components (`DRV_IC`, `PWR_BRD`, `PCBA_MAIN_4K`) are shared across TV models belonging to 3 competing ODM customer tiers (`VIP`, `STD`, `ECO`). |
| **4. Two-Stage Production Lines & Changeovers** | `data/odm_tv_v1/lines.csv` | - `Production.Location` & `WorkOrderRouting` (**AdventureWorks**, `MIT`) calibrated to TV assembly engineering specs | Configure dedicated stage lines (`SF_L1`, `SF_L2` for Module/PCBA; `FG_L1`, `FG_L2`, `FG_L3` for Final Assembly) with `capacity_per_day` (250–450 units/day), `changeover_loss_units` (equivalent to 30–60 min setup loss), and daily operating cost. |
| **5. ODM Customer Orders & SLA Priorities** | `data/odm_tv_v1/orders.csv` | - `Sales.SalesOrderDetail` (**AdventureWorks**, `MIT`) & `Customer Segment` (**DataCo**, `CC BY 4.0`) | Populate 15–30 ODM customer orders across `Brand_A_VIP`, `Brand_B_STD`, and `Brand_C_ECO`, specifying `due_day`, `qty`, `priority_weight`, `late_penalty_per_unit` (\$), and `min_fill_rate`. |

> **Mandatory Provenance Rule:** Never copy raw `.xlsx` files from `osf.io/sejb5` (`No License`) or misapply `zenodo.org/records/8392704`. Dedicate a specific subsection in Chapter 3 of the 30-page report (*"Data Provenance, ODM TV Parameter Calibration, and Modeling Assumptions"*) clearly separating empirical dataset distributions from calibrated TV line parameters.

---

## 3. Standardized Project Directory Structure

```text
Competition 1/
├── README.md                      # Project overview, ERP-AI-APS architecture & quickstart guide
├── requirements.txt               # Python package dependencies (.venv)
├── .agents/
│   └── AGENTS.md                  # Workspace context, schema conventions, language & self-update rules
├── docs/
│   ├── drafts.md                  # Original ideation thread (Q1-Q7, preserved in Vietnamese)
│   ├── drafts_2.md                # Competition criteria analysis, Research Gap audit & dataset review
│   ├── PLANNING.md                # Master execution plan & checklist tracker (this file)
│   ├── theory_v0.1.md             # Mathematical formulation, notation, ML + CP-SAT equations & KPIs
│   └── report_outline_30p.md      # Detailed 30-page chapter & figure blueprint for ecomp2027
├── data/
│   ├── raw/                       # Downloaded open datasets (SynDelay / DataCo / AdventureWorks extracts)
│   └── odm_tv_v1/                 # Canonical 6-table CSV input suite for the AI-APS engine
│       ├── items.csv
│       ├── bom.csv
│       ├── lines.csv
│       ├── orders.csv
│       ├── po_arrivals.csv
│       └── supplier_history.csv
├── src/
│   ├── data_gen/
│   │   └── build_odm_dataset.py   # Reproducible dataset builder & parameter calibration script
│   ├── ml/
│   │   └── delay_predictor.py     # Quantile LightGBM/GBR forecasting P50, P80, P90 PO arrival delays
│   ├── solver/
│   │   ├── cpsat_rescheduler.py   # Risk-Aware Two-Stage CP-SAT (Yield, Shared BOM, Fairness, Stability)
│   │   └── baselines.py           # 3 Baselines: FCFS, EDD/VIP-Priority, Naive Deterministic CP-SAT
│   ├── kpi/
│   │   └── evaluator.py           # Computes 6 executive Business KPIs & scenario comparison tables
│   └── explain/
│       └── trade_off_narrator.py  # Deterministic offline trade-off explanation generator (+ optional LLM)
├── app.py                         # Interactive Streamlit Web DSS for screenshots & Finals Live Demo
├── tests/
│   └── test_feasibility.py        # Automated checks for BOM conservation, Yield, Capacity & Due Dates
└── report/
    ├── figures/                   # High-resolution KPI charts, ERP architecture diagrams & UI screenshots
    └── submission/                # Final identical submission pair: 隊伍名稱_作品名稱.docx & .pdf
```

---

## 4. Detailed Day-1 Execution Plan — Today (`2026-12-04`)

> **Hard Deliverable Target for Today (`2026-12-04`):** Complete the **Preliminary Theoretical Formulation (`docs/theory_v0.1.md`)** and an **End-to-End Working Demo Prototype (`MVP v0.1`)**, while initiating team eligibility verification.

### Session 1: Preliminary Theory & Mathematical Formulation (`docs/theory_v0.1.md`) — *Completed `2026-12-04`*
- [x] **T1.1 — ERP Workflow & Rescheduling Horizon Definition:** *(Completed `2026-12-04`)* Formalize the event-driven trigger from an inbound `ASN / PO Delay Alert` in the `MM` module to `AI-APS` dynamic rescheduling at current day $t_0$ (*frozen window* $[0, t_0 - 1]$, *rescheduling window* $[t_0, H]$).
- [x] **T1.2 — Layer 1 Mathematical Formulation (Quantile Delay Prediction):** *(Completed `2026-12-04`)*
  - Inputs: Supplier reliability history, shipping mode, route distance, port congestion index, and order quantity.
  - Pinball Loss ($\mathcal{L}_q$) minimization to estimate arrival delay quantiles $\hat{\Delta}_{p, q}$ for $q \in \{0.50, 0.80, 0.90\}$, yielding risk-adjusted effective PO availability days: $d^{\text{eff}}_{p, q} = d^{\text{plan}}_p + \lceil \hat{\Delta}_{p, q} \rceil$.
- [x] **T1.3 — Layer 2 Mathematical Formulation (Risk-Aware Two-Stage CP-SAT):** *(Completed `2026-12-04`)*
  - **Decision Variables:**
    - $x_{i, l, d} \in \mathbb{Z}_{\ge 0}$: Units of item $i \in I_{\text{SF}} \cup I_{\text{FG}}$ started on line $l$ on day $d$.
    - $y_{i, l, d} \in \{0, 1\}$: Binary setup indicator equal to $1$ if line $l$ produces item $i$ on day $d$.
    - $g_{i, d} \in \mathbb{Z}_{\ge 0}$: Good output units of item $i$ completed on day $d$ after `yield_pct` ($\eta_i$) scrap loss.
    - $\text{ot}_o \in [0, Q_o]$: On-time fulfilled units for customer order $o$.
    - $s_c \ge 0$: Non-negative soft slack variable for ODM customer tier $c$ minimum fill-rate ($\epsilon$-fairness).
    - $\delta_{i, l, d} \ge |x_{i, l, d} - x^{\text{base}}_{i, l, d}|$: Absolute deviation from the baseline schedule (*Schedule Nervousness*).
  - **Core Constraints:**
    1. *Process Yield Loss:* $100 \cdot g_{i, d} \le \eta_i \sum_{l} x_{i, l, d}$.
    2. *Daily Line Capacity & Model Changeover Loss:* $\sum_i x_{i, l, d} + \text{ChangeoverLoss}_{l, d} \le \text{Cap}_l$, linked via $x_{i, l, d} \le \text{Cap}_l \cdot y_{i, l, d}$, where $\text{ChangeoverLoss}_{l, d} = \kappa_l \cdot \max\left(0, \sum_i y_{i, l, d} - 1\right)$.
    3. *Shared-BOM Raw Material & Lagged Semi-Finished Conservation:* Cumulative consumption $\sum_{t \le d} \sum_{i} \text{BOM}_{i, k} \sum_l x_{i, l, t}$ cannot exceed initial on-hand inventory + cumulative PO arrivals available by day $d$ under quantile $q$ + cumulative good `SF` output completed by day $d - \tau_k$ (where $\tau_k$ is `transfer_lag`).
    4. *Earliest-Due-First (EDF) Cumulative Order Fulfillment:* For every finished TV model $f$ and due-date cutoff $D$, $\sum_{o: \text{fg}(o)=f, \text{due}_o \le D} \text{ot}_o \le \text{OH}_f + \sum_{t \le D} g_{f, t}$.
    5. *Soft ODM $\epsilon$-Fairness Constraint:* Ensure each ODM customer/tier $c$ achieves its minimum contractual fill rate $\alpha_c$ up to slack $s_c$, preventing complete starvation of smaller ODM accounts while guaranteeing feasibility under severe shortages.
  - **Multi-Scenario Weighted Objective Function (Generating 3 Trade-off Options):**
    $$\min \; W_{\text{short}} \sum_o w_o (Q_o - \text{ot}_o) + W_{\text{fair}} \sum_c s_c + W_{\text{chg}} \sum_{l, d} \text{ChangeoverLoss}_{l, d} + W_{\text{stab}} \sum_{i, l, d} \delta_{i, l, d}$$
    - **Option A (VIP-First & Risk-Averse):** Conservative arrival quantile $P_{90}$, high VIP shortage weight $W_{\text{short}}$.
    - **Option B (Balanced & ODM-Fair — Recommended):** Quantile $P_{80}$, balanced OTD, strong ODM fairness weight $W_{\text{fair}}$, moderate stability.
    - **Option C (Stability & Low-Changeover):** Prioritizes minimal model changeovers ($W_{\text{chg}}$ high) and minimal shop-floor disruption ($W_{\text{stab}}$ high).
- [x] **T1.4 — Formalize 6 Executive Business KPIs & 3 Baselines:** *(Completed `2026-12-04`)* Define exact equations for *OTD%*, *SLA Late-Penalty Cost (\$)*, *Shared-BOM Utilization (%)*, *Total Model Changeovers*, *Schedule Stability Index (%)*, and *Solver Runtime (s)*.

### Session 2: Preliminary Working Demo Code (`MVP v0.1`) — *Completed `2026-12-04`*
- [x] **C1.1 — Environment & Seed ODM TV Dataset (`src/data_gen/build_odm_dataset.py`):** *(Completed `2026-12-04`)*
  - Verify Python dependencies (`ortools`, `pandas`, `numpy`, `scikit-learn` / `lightgbm`, `streamlit`, `plotly`, `pytest`) inside project `.venv` (`requirements.txt`).
  - Generate `data/odm_tv_v1/` (2 `SF` lines, 3 `FG` lines, 6 ODM TV models, shared bottleneck components `DRV_IC` and `PWR_BRD`, 18 customer orders across 3 ODM tiers, and 600 historical supplier shipment records).
- [x] **C1.2 — Quantile ML Delay Predictor (`src/ml/delay_predictor.py`):** *(Completed `2026-12-04`)*
  - Train `LightGBM` / `GradientBoostingRegressor(loss="quantile")` for $q \in \{0.50, 0.80, 0.90\}$ and output predicted arrival windows for active POs.
- [x] **C1.3 — Optimization Engine, Baselines & Unit Tests (`src/solver/`, `src/kpi/`, `src/explain/`, `tests/`):** *(Completed `2026-12-04`)*
  - Implement `cpsat_rescheduler.py` supporting both *Initial Baseline Planning* ($t_0 = 0$) and *Dynamic Rescheduling* ($t_0 > 0$ after PO delay shock), generating Options A / B / C alongside `FCFS`, `EDD`, and `Naive Deterministic CP-SAT` in `baselines.py`, plus `evaluator.py` and `trade_off_narrator.py`.
  - Implement `tests/test_feasibility.py` verifying strict BOM conservation, capacity bounds, and yield scaling.
- [x] **C1.4 — Preliminary Interactive Streamlit App (`app.py`):** *(Completed `2026-12-04`)*
  - Build a clean 4-tab web interface:
    1. *ERP Master Data & Shared-BOM Explorer* (orders, lines, interactive BOM dependency view).
    2. *AI Supplier Delay Risk Radar* ($P_{50}/P_{80}/P_{90}$ predictions per incoming PO).
    3. *Baseline Schedule & 3 Trade-off Options* (KPI comparison table + 2-stage `SF`/`FG` Plotly Gantt charts).
    4. *Disruption What-if Simulator* (interactive slider to delay `DRV_IC` by $X$ days on day $t_0$ → re-optimize in seconds → display Pre/Post & Baseline KPI deltas + automated trade-off explanation).

---

## 5. Complete Execution Tracker for `docs/drafts_2.md` Action Checklists

### Checklist A — Administration, Team Roster & `ecomp2027` Eligibility *(2026-12-04 to 2026-12-07)*
- [ ] **A1. Finalize 3–6 Enrolled Student Roster:** Ensure the team has **3 to 6 currently enrolled undergraduate/graduate students** (each registered on only 1 team) and designate 1 Team Leader (聯絡人).
- [ ] **A2. Email CERPS Organizers (`elva@cerps.org.tw` / `(03) 426-4248`):**
  - Confirm eligibility rules for international degree students enrolled at Taiwanese universities (NTPU).
  - Confirm whether the 30-page report and Finals presentation may be delivered in English or must be in Traditional Chinese.
- [ ] **A3. Download Official Word Template (`投稿範本`) & Inspect Ragic Submission Form:** Retrieve the official formatting template from the `ecomp2027` webpage and verify required Ragic metadata fields.
- [ ] **A4. Confirm 100% In-Person Finals Availability:** Verify every team member can attend in person at Feng Chia University, Taichung on **Saturday, 2027-03-20** (absence triggers a 2-year ban and forfeits participation certificates).

### Checklist B — Empirical Dataset Pipeline, Model Upgrades & Benchmarking *(2026-12-05 to 2026-12-15)*
- [ ] **B1. Integrate Empirical Open Datasets (`DataCo` / `SynDelay` + `AdventureWorks` Schema):** Upgrade the v0.1 seed generator to ingest real delay distributions from `DataCo` (`DOI: 10.17632/8gx2fvg2k6.5`) / `SynDelay` and document the ODM TV calibration table.
- [ ] **B2. Validate All Three Innovation Pillars (Targeting 30% Creativity Score):**
  - End-to-end coupling of Layer 1 Quantile ML ($P_{50}, P_{80}, P_{90}$) into Layer 2 CP-SAT.
  - Stress-test soft **ODM $\epsilon$-Fairness** under severe `DRV_IC` shortages (proving smaller ODM customers are protected relative to pure VIP-weighted optimization).
  - Tune **Schedule Stability** and **Model Changeover** weights for clean, shop-floor-realistic Gantt schedules.
- [ ] **B3. Execute Full Experimental & Monte Carlo Evaluation Suite:**
  - Benchmark **Quantile ML + Risk-Aware CP-SAT** against **3 Baselines** (`FCFS`, `EDD / VIP-Priority Dispatching`, and `Naive Deterministic CP-SAT` using point forecasts).
  - Run **50–100 Monte Carlo supply disruption realizations** demonstrating that `Naive Deterministic CP-SAT` suffers severe shop-floor infeasibility/lateness under unexpected delays, whereas `Risk-Aware CP-SAT` achieves superior realized OTD% and lower SLA penalty costs.

### Checklist C — "Enterprise ERP Value" Packaging, 30-Page Report & Demo Polish *(2026-12-12 to 2026-12-31)*
- [ ] **C1. Create Enterprise ERP Business Process Diagrams:**
  - *As-Is vs. To-Be Workflow Diagram* (3–4 hours of manual cross-departmental Excel rework vs. < 15 seconds automated AI-APS rescheduling).
  - *ERP Entity-Relationship & Module Mapping Diagram* linking the 6 CSV tables to `SD`, `PP/MRP`, `MM/ASN`, and `MES`.
- [ ] **C2. Polish Streamlit DSS to Production-Ready v1.0:**
  - Add executive financial/operational KPI scorecards and side-by-side Gantt diff views.
  - Finalize `trade_off_narrator.py` (deterministic offline insight generator + optional LLM API polish).
- [ ] **C3. Draft, Typeset & Audit the 30-Page Report:** Strictly enforce A4 portrait layout, 2 cm margins, *標楷體* + *Times New Roman* 12 pt, 1.15 spacing, APA 7th ed. references, and **≤ 30 pages total** inclusive of cover, TOC, and references.
- [ ] **C4. Record Backup Demo Video & Submit 24–48 Hours Early:** Export byte-aligned `隊伍名稱_作品名稱.docx` and `隊伍名稱_作品名稱.pdf`, record a 4–5 minute fallback demo video, and submit via Ragic by **2026-12-29 / 2026-12-30**.

---

## 6. Phase-by-Phase Execution Roadmap (`2026-12-04` → `2027-03-20`)

| Phase / Sprint | Dates | Primary Objective | Concrete Deliverables |
| :--- | :---: | :--- | :--- |
| **Sprint 0 (Day 1)** | **2026-12-04** *(Code & Theory Done)* | Project kickoff, preliminary mathematical formulation & working MVP v0.1 | `[x]` `docs/PLANNING.md`, `[x]` `.agents/AGENTS.md`, `[x]` `docs/theory_v0.1.md`, `[x]` working `src/` + `app.py` + `tests/` v0.1 (`2026-12-04`); `[ ]` team eligibility inquiry to `elva@cerps.org.tw`. |
| **Sprint 1** | **2026-12-05 – 12-09** *(5 days)* | Lock team roster, integrate empirical datasets (`DataCo`/`SynDelay` + `AdventureWorks`) & upgrade Solver v1.0 | 3–6 student roster locked; official Word template downloaded; v1.0 dataset pipeline; full Changeover, ODM $\epsilon$-Fairness & Stability constraints tested. |
| **Sprint 2** | **2026-12-10 – 12-15** *(6 days)* | Run 3-Baseline + Monte Carlo benchmarks & finalize Streamlit UI v1.0 | Complete experimental KPI tables, sensitivity charts, high-DPI UI screenshots; draft **Chapters 1 & 2** of the report. |
| **Sprint 3** | **2026-12-16 – 12-22** *(7 days)* | Write core **Chapter 3 (ERP/AI-APS System Design)** & **Chapter 4 (Implementation & Business Value)** | Full manuscript draft (Chapters 1–5) inside the official CERPS Word template, including As-Is/To-Be, ERD, and 3-layer architecture diagrams. |
| **Sprint 4** | **2026-12-23 – 12-28** *(6 days)* | APA 7 formatting audit, strict ≤ 30-page fitting, cross-check numbers & record Demo Video | Layout-compliant 29–30 page report; 100% consistency check between solver outputs and text; recorded 4–5 min backup demo video. |
| **Buffer & Submit** | **2026-12-29 – 12-31** *(3 days)* | Final QA & Ragic Portal Submission | Identical `隊伍名稱_作品名稱.docx` + `隊伍名稱_作品名稱.pdf` uploaded before **2026-12-31**; confirmation receipt archived. |
| **Finals Prep** | **2027-01-29 – 03-20** | *(Post preliminary results)* Live Demo rehearsal, slide deck & judge Q&A prep | Executive pitch deck, rehearsed live disruption demo script, 100% team attendance at Feng Chia University on **2027-03-20**. |

---

## 7. Page Budget Allocation for the 30-Page `ecomp2027` Report

> **Hard Ceiling:** Strictly **≤ 30 A4 pages total**, inclusive of cover page, abstract, table of contents, figures, tables, references, and any appendices. Keep general literature review concise and dedicate maximum space to **Chapter 3 (ERP/AI-APS Architecture & Design)** and **Chapter 4 (Prototype Walkthrough & Quantified Enterprise Value)**.

| Section / Chapter | Mandatory Content Elements | Page Budget | Target Scoring Criteria |
| :--- | :--- | :---: | :--- |
| **Cover, Abstract & Table of Contents** | Team & project title, executive summary highlighting problem, AI-APS architecture, and quantified KPI gains (≤ 1 page), TOC & List of Figures/Tables. | **3 pages** *(pp. 1–3)* | Formatting (10%) & Completeness (30%) |
| **Chapter 1. Introduction & Business Context (緒論)** | Component shortage pain points in ODM TV manufacturing; limitations of static MRP schedules in legacy ERP; system scope and objectives. | **3 pages** *(pp. 4–6)* | Practical E-Business Value (30%) |
| **Chapter 2. E-Business Technology & Innovation Positioning (相關技術與創新價值)** | Comparison of legacy ERP/MRP vs. **Predict-and-Reallocate AI-APS**; concise overview of Quantile ML, CP-SAT, and capability comparison matrix highlighting creative differentiation. | **3 pages** *(pp. 7–9)* | Creative Application (30%) |
| **Chapter 3. ERP-Integrated AI-APS System Analysis & Design (系統分析與架構設計)** | - *As-Is* vs. *To-Be* cross-departmental rescheduling workflow (1.5 pp)<br>- 4-module ERP ↔ 3-Layer AI-APS ↔ MES architecture & ERD schema (2.5 pp)<br>- Layer 1 Quantile ML & Layer 2 Risk-Aware Two-Stage CP-SAT formulation (Shared BOM, Yield, ODM Fairness, Stability) (3.5 pp)<br>- Open dataset provenance & ODM TV parameter calibration table (1.5 pp) | **9 pages** *(pp. 10–18)* | Creative Application (30%) & Completeness (30%) |
| **Chapter 4. System Implementation, Disruption Walkthrough & Enterprise Value Evaluation (系統實作展示與企業價值評估)** | - 4-step Streamlit DSS UI walkthrough with annotated screenshots (3.5 pp)<br>- Real-time disruption case (`DRV_IC` delay shock): Option A/B/C trade-offs & automated AI explanation (2.5 pp)<br>- Quantitative benchmark vs. 3 Baselines (`FCFS`, `EDD`, `Deterministic CP-SAT`), Monte Carlo robustness & financial ROI summary for ODM plants (3.0 pp) | **9 pages** *(pp. 19–27)* | Practical E-Business Value (30%) & Completeness (30%) |
| **Chapter 5. Conclusion, ERP Deployment Roadmap & References (結論與參考文獻)** | Key managerial takeaways, API deployment roadmap for SAP/Odoo in Taiwanese & Vietnamese SMEs/ODMs (1.5 pp); curated **APA 7th Edition** bibliography of 12–18 references (1.5 pp). | **3 pages** *(pp. 28–30)* | Completeness (30%) & APA 7 Formatting (10%) |
| **TOTAL** | **Locked at or below the strict competition ceiling** | **30 / 30 pages** | **100% Rubric Coverage** |

---

## 8. Technical & Competition Risk Register

| Identified Risk | Severity | Mitigation & Failsafe Strategy |
| :--- | :---: | :--- |
| **1. CP-SAT solver runtime exceeds interactive limits (> 60s) with binary Changeover variables** | High | Cap interactive demo solver time (`max_time_in_seconds = 10–15s`, `num_workers = 8`) and `60s` for offline batch benchmarks; restrict binary setup tracking to a 10–14 day tactical horizon. |
| **2. Hard ODM $\epsilon$-Fairness constraint causes `INFEASIBLE` status during severe shortages** | High | Formulate $\epsilon$-fairness strictly as a **high-penalty soft constraint with non-negative slack variables ($s_c \ge 0$)** so CP-SAT is guaranteed to return a valid feasible schedule under any disruption severity. |
| **3. LLM hallucinates schedule numbers or live venue Wi-Fi fails during Finals Demo** | Medium | Enforce strict separation: all numbers are computed exclusively by CP-SAT and `evaluator.py`. Build a **100% offline deterministic `trade_off_narrator.py`** as the default engine, keeping external LLM API calls strictly optional. |
| **4. PDF export spills onto page 31 due to cross-machine font rendering** | Medium | Target a safe **29–30 page layout**, compile PDF directly from Microsoft Word with *標楷體 (BiauKai)* and *Times New Roman* installed, and verify page-by-page parity between `.docx` and `.pdf` prior to Ragic upload. |
