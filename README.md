# AI-Enabled Two-Stage Dynamic Production Rescheduling & Shared-BOM Allocation DSS

> **Official `ecomp2027` Entry:** *智慧型雙階段產線動態重排程與共用料件配置決策支援系統：以電視 ODM 電子製造業供應延遲風險為例*  
> **Competition:** 2027 E-Business System Creative Application Competition (`2027 E化系統創意應用競賽`, CERPS & Feng Chia University)  
> **Architecture:** Enterprise ERP (`SD` • `PP/MRP` • `MM/ASN` • `MES`) + 3-Layer Uncertainty-Aware **AI-APS** (`Quantile ML` + `Two-Stage CP-SAT` + `Streamlit DSS`)

---

## 1. Executive Overview

In Original Design Manufacturing (**ODM**) television plants serving competing downstream brands (`VIP`, `Standard`, and `Economy` tiers), static Material Requirements Planning (`MRP`) schedules in legacy ERP systems frequently collapse when imported components—such as Display Driver ICs (`DRV_IC`), universal Power Supply Boards (`PWR_BRD`), or Open-Cell LCD Panels—experience maritime port congestion or vendor shipment delays.

Because multiple TV SKUs share critical raw components and subassemblies (**Shared BOM**), a single delayed Purchase Order (`PO`) triggers cascading starvation across **two coupled manufacturing stages**:
1. **Stage 1 — Semi-Finished Subassemblies (`SF`):** Backlight/Open-Cell Panel Modules (`PANEL_MOD_*`) and SMT Mainboards (`PCBA_MAIN_*`), subject to process scrap (`yield_pct`) and inter-stage cooling/kitting `transfer_lag`.
2. **Stage 2 — Finished TV Assembly (`FG`):** High-mix 43"–65" FHD/4K/QLED/Mini-LED television assembly lines subject to daily capacity limits, mid-day model changeover losses, strict customer SLA penalties, and shop-floor schedule stability requirements.

This repository implements an **AI-Enabled Advanced Planning & Scheduling (`AI-APS`) Decision Support System** that transforms an inbound ERP `ASN / PO Delay Alert` from a **3.5–4.0 hour manual Excel rework process** into an **automated < 15-second multi-scenario rescheduling workflow**.

---

## 2. Three-Layer ERP–AI-APS–MES Architecture

```mermaid
flowchart LR
    subgraph ERP["Enterprise ERP Core (SAP / Odoo Schema)"]
        SD["Sales & Distribution (SD)<br/>ODM Customer Orders, Due Dates, VIP Tiers"]
        PP["Production Planning (PP/MRP)<br/>2-Stage Shared BOMs, Yields, Work Centers"]
        MM["Materials Management (MM)<br/>Purchase Orders (PO), Vendor Logs, ASN"]
    end

    subgraph APS["AI-APS Decision Support Engine"]
        L1["Layer 1: Quantile ML Predictor<br/>LightGBM / GBR Pinball Loss (P50, P80, P90)"]
        L2["Layer 2: Risk-Aware Two-Stage CP-SAT<br/>SF-FG Flow, Yield, Changeovers,<br/>Soft ODM Fairness & Schedule Stability"]
        L3["Layer 3: Interactive Streamlit DSS<br/>3 Trade-Off Options + What-If Simulator<br/>+ Deterministic Trade-Off Narrator"]
    end

    subgraph MES["Shop-Floor Execution (MES)"]
        WO["Released Work Orders<br/>Frozen Window [0, t0-1] & Active Plan [t0, H-1]"]
    end

    SD --> L2
    PP --> L2
    MM --> L1
    L1 -->|"Risk-Adjusted Material Availability Windows"| L2
    L2 -->|"3 Pareto Schedules + 3 Baselines"| L3
    L3 -->|"Planner Approves Target Option"| WO
```

### Core Technical Pillars
- **Layer 1 — Quantile Delay Prediction (`src/ml/delay_predictor.py`):** Trains quantile gradient-boosted trees (`LightGBM` / `scikit-learn` with Pinball Loss) on historical vendor shipment logs to forecast monotone arrival delay quantiles ($0 \le \hat{\Delta}_{P50} \le \hat{\Delta}_{P80} \le \hat{\Delta}_{P90}$) per active PO.
- **Layer 2 — Risk-Aware Two-Stage CP-SAT (`src/solver/cpsat_rescheduler.py`):** Couples quantile-buffered PO availability windows into Google OR-Tools **CP-SAT**, jointly enforcing two-stage `SF` $\to$ `FG` lagged flow, exact integer `yield_pct` scaling, Shared-BOM conservation, binary setup changeover losses, **high-penalty soft ODM $\epsilon$-fairness** ($s_c \ge 0$, guaranteeing zero `INFEASIBLE` crashes under extreme shortages), and **Schedule Stability** penalties.
- **Three Actionable Trade-Off Options vs. Three Baselines (`src/solver/baselines.py`):**
  - **Option A (`VIP-First & Risk-Averse`):** Uses conservative $P_{90}$ arrival windows and prioritizes Tier-1 `VIP` orders.
  - **Option B (`Balanced & ODM-Fair` — Recommended):** Uses $P_{80}$ arrival windows with strong soft ODM $\epsilon$-fairness protection across `VIP`, `STD`, and `ECO` accounts.
  - **Option C (`Stability & Low-Changeover`):** Minimizes model campaign switches and deviations from the baseline shop-floor plan.
  - **Benchmark Baselines:** `Baseline 1: FCFS Dispatching`, `Baseline 2: EDD / VIP-Priority Dispatching`, and `Baseline 3: Naive Deterministic CP-SAT (Point Forecast)`.
- **Layer 3 — Auditable Interactive DSS (`app.py`, `src/explain/trade_off_narrator.py`):** Strictly separates optimization math from natural-language reporting—every KPI and schedule figure is computed exclusively by CP-SAT and `src/kpi/evaluator.py`, paired with a **100% deterministic offline explanation generator**.

---

## 3. Repository Structure

```text
.
├── README.md                          # Project overview, architecture & quickstart guide
├── requirements.txt                   # Python dependencies for the .venv environment
├── context.md                         # Full system context for the AI engineer: engine contract & how to connect it
├── pyproject.toml                     # Pytest settings for the whole repo
├── GLOSSARY.md                        # Shared domain terms used in code, tests and docs
├── app.py                             # 4-tab interactive Streamlit ERP / AI-APS web application
├── docs/
│   ├── drafts.md                      # Initial ideation notes (Q1-Q7, preserved in Vietnamese)
│   ├── drafts_2.md                    # Competition criteria audit, Research Gap & dataset review
│   ├── PLANNING.md                    # Master execution roadmap & checklist tracker
│   ├── theory_v0.1.md                 # Full mathematical formulation, notation & KPI equations
│   ├── RUN.md                         # Planner web app: install, run and manual test checklist
│   ├── DEVELOPING.md                  # Planner web app: web API, engine contract, open questions
│   ├── adr/                           # Design decision records for the planner web app
│   └── wiki/                          # Planner web app notes: design, day rules, dataset facts
├── frontend/                          # Planner web app page (React, Vite, TypeScript, Tailwind)
├── tools/
│   └── verify.sh                      # Runs every backend and frontend check
├── data/
│   ├── raw/                           # Git-ignored staging dir for external open datasets (.gitkeep)
│   ├── scenarios/
│   │   └── example/                   # The 4 Excel input workbooks the planner web app reads
│   └── odm_tv_v1/                     # Canonical 6-table CSV benchmark suite (tracked in Git)
│       ├── items.csv
│       ├── bom.csv
│       ├── lines.csv
│       ├── orders.csv
│       ├── po_arrivals.csv
│       └── supplier_history.csv
├── src/
│   ├── api/                           # Planner web app backend (FastAPI)
│   ├── contract/
│   │   ├── inputs.py                  # Input contract: loads and checks the 4 Excel workbooks
│   │   └── reschedule.py              # Engine contract: reschedule request and result
│   ├── engine.py                      # Engine entry point that the planner web app calls
│   ├── data_gen/
│   │   └── build_odm_dataset.py       # Reproducible dataset generator & empirical calibration hook
│   ├── ml/
│   │   └── delay_predictor.py         # Layer 1 Quantile LightGBM / GBR arrival delay predictor
│   ├── solver/
│   │   ├── cpsat_rescheduler.py       # Layer 2 Risk-Aware Two-Stage CP-SAT rescheduling engine
│   │   └── baselines.py               # FCFS, EDD/VIP-Priority, and Naive Deterministic CP-SAT
│   ├── kpi/
│   │   └── evaluator.py               # 6 executive KPIs & shop-floor realization simulator
│   └── explain/
│       └── trade_off_narrator.py      # Deterministic offline executive trade-off narrator
├── tests/
│   ├── test_feasibility.py            # Pytest suite verifying BOM conservation, yield & bounds
│   ├── test_inputs.py                 # Input contract tests
│   ├── test_api.py                    # Web API tests
│   ├── test_engine_contract.py        # Checks the AI engine against the engine contract
│   └── test_openapi_snapshot.py       # Keeps the frontend's API types in step with the backend
└── report/                            # Figures, UI screenshots & <=30-page submission artifacts
```

---

## 4. Canonical ERP Data Schema & Provenance

All canonical inputs reside in `data/odm_tv_v1/`:

| CSV File | ERP Module | Schema Columns | Provenance & Calibration Basis |
| :--- | :---: | :--- | :--- |
| `items.csv` | `PP / MM` | `item_id, name, type (RM\|SF\|FG), on_hand, yield_pct, transfer_lag, unit_holding_cost` | Relational schema mapped from **Microsoft AdventureWorks** (`MIT License`); calibrated to 43"–65" ODM TV yields (`96%–99%`). |
| `bom.csv` | `PP` | `parent_id, child_id, qty_per` | Two-stage DAG (`RM` $\to$ `SF` $\to$ `FG`) following **AdventureWorks** `BillOfMaterials` & **Stadtler–Sürie MLCLSP** commonality. |
| `lines.csv` | `PP` | `line_id, stage (SF\|FG), capacity_per_day, changeover_loss_units, daily_operating_cost` | 2 `SF` Module/SMT lines + 3 `FG` Final Assembly lines (`250–450` units/day, `30–40` units setup loss). |
| `orders.csv` | `SD` | `order_id, customer_id, customer_tier (VIP\|STD\|ECO), fg_id, qty, due_day, priority_weight, late_penalty_per_unit, min_fill_rate` | 18 multi-brand ODM orders segmented into `VIP`, `STD`, and `ECO` contractual tiers (**DataCo**, `CC BY 4.0`). |
| `po_arrivals.csv` | `MM / ASN` | `po_id, item_id, supplier_id, planned_arrival_day, qty, shipping_mode, distance_km, port_congestion_idx` | 17 active inbound POs across Ocean, Air, and Truck routes. |
| `supplier_history.csv` | `MM` | `shipment_id, supplier_id, item_id, shipping_mode, distance_km, port_congestion_idx, qty, scheduled_days, actual_days, delay_days` | 600 historical shipments calibrated to **Sea-Intelligence** liner reliability bounds; auto-blends empirical delays when **DataCo** / **SynDelay** CSVs are placed in `data/raw/`. |

### Optional External Raw Dataset Staging (`data/raw/`)
`build_odm_dataset.py` works out-of-the-box and automatically blends empirical shipping delay residuals if any of the following open-licensed datasets are downloaded into `data/raw/` (ignored by Git):
- **DataCo Smart Supply Chain (`CC BY 4.0`):** Download from https://data.mendeley.com/datasets/8gx2fvg2k6/5 (`DOI: 10.17632/8gx2fvg2k6.5`) $\to$ place CSVs in `data/raw/dataco/`.
- **Cambridge SynDelay (`Open Access`):** Clone or download from https://github.com/lx249/syndelay $\to$ place files in `data/raw/syndelay/`.
- **Microsoft AdventureWorks (`MIT License`):** Reference CSV extracts from https://github.com/microsoft/sql-server-samples/tree/master/samples/databases/adventure-works/oltp-install-script $\to$ place in `data/raw/adventureworks/`.

---

## 5. Quickstart & Reproduction Guide (Windows PowerShell)

> **Environment Note:** If your shell initializes inside `conda (base)` by default, **always run `conda deactivate` first** before creating or invoking `.venv` to prevent Python `PATH` collisions.

### 5.1. Create Virtual Environment & Install Dependencies
```powershell
conda deactivate
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 5.2. (Re)Generate the Canonical `data/odm_tv_v1/` Dataset
```powershell
conda deactivate
.\.venv\Scripts\python.exe -m src.data_gen.build_odm_dataset
```

### 5.3. Run Automated Feasibility & Conservation Tests
Verifies schema integrity, quantile monotonicity, exact integer yield scaling, daily line capacity + changeover bounds, non-negative two-stage Shared-BOM inventory conservation, soft-fairness extreme-shortage resilience, and frozen-window dynamic rescheduling:
```powershell
conda deactivate
.\.venv\Scripts\python.exe -m pytest tests/test_feasibility.py -v
```

### 5.4. Launch the Interactive 4-Tab Streamlit DSS
```powershell
conda deactivate
.\.venv\Scripts\streamlit.exe run app.py
```
The web interface opens with four integrated decision-support tabs:
1. **ERP Master Data & Shared-BOM:** Interactive 3-tier (`RM` $\to$ `SF` $\to$ `FG`) Sankey flow graph highlighting shared bottleneck components (`DRV_IC`, `PWR_BRD`, `PANEL_MOD_55`, `PCBA_MAIN_4K`) alongside ERP master tables.
2. **AI Supplier Delay Risk Radar:** Out-of-sample Pinball Loss & empirical coverage metrics, feature importance chart, and `Planned vs. P50 / P80 / P90` PO arrival uncertainty windows.
3. **Baseline & 3 Trade-Off Schedules:** Executive KPI comparison across all 3 Baselines and Options A/B/C, interactive Two-Stage `SF`/`FG` Gantt charts, ODM Tier OTD% breakdown, and one-click CSV export of released `MES` Work Orders.
4. **Disruption What-If Simulator:** Live ASN delay shock simulator (e.g., `DRV_IC` delayed by `+4` days at rescheduling day $t_0 = 2$) with side-by-side *Stalled Pre-Shock vs. Rescheduled* Gantt comparison and deterministic executive briefing.

### 5.5. Launch the Planner Web App (FastAPI + React)

The planner web app reads the 4 Excel workbooks in data/scenarios. It needs Node.js 22.13 or later (or 24 or later) on top of the Python setup in 5.1.

Install the page packages once:

    npm --prefix frontend ci

Start the backend in one terminal:

    .\.venv\Scripts\python.exe -m uvicorn src.api.main:app --reload --reload-dir src

Start the page in a second terminal:

    npm --prefix frontend run dev

Then open http://localhost:5173. The full guide and a manual test checklist are in docs/RUN.md. The web API and the engine contract for the AI and Data Leads are in docs/DEVELOPING.md.

---

## 6. Executive Evaluation Metrics

Every schedule is audited by `src/kpi/evaluator.py` across six standardized enterprise KPIs:
1. **On-Time Delivery Rate (`OTD_Pct`, %):** Overall and per ODM tier (`VIP_OTD_Pct`, `STD_OTD_Pct`, `ECO_OTD_Pct`).
2. **Contractual SLA Late-Penalty Cost (`SLA_Penalty_Cost_USD`, \$):** Financial late-delivery exposure mitigated vs. baselines.
3. **Shared-BOM Bottleneck Utilization (`Shared_BOM_Util_Pct`, %) & Holding Cost (`Holding_Cost_USD`, \$):** Component allocation efficiency across shared parts and cumulative daily WIP/stock holding cost.
4. **Total Model Changeovers (`Total_Changeovers`) & Capacity Units Lost:** Intra-day multi-model setups plus inter-day campaign switches.
5. **Schedule Stability Index (`Schedule_Stability_Pct`, %):** Anti-nervousness similarity score ($[0\%, 100\%]$) over the active window $[t_0, H - 1]$.
6. **Solver Turnaround Runtime (`Solver_Runtime_Sec`, s):** End-to-end optimization wall-clock time (capped at $\le 15\text{ s}$ for interactive live demos).
