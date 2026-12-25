# AI-Enabled Two-Stage Dynamic Production Rescheduling & Shared-BOM Allocation DSS

> **Official `ecomp2027` Entry:** *智慧型雙階段產線動態重排程與共用料件配置決策支援系統：以電視 ODM 電子製造業供應延遲風險為例*  
> **Competition:** 2027 E-Business System Creative Application Competition (`2027 E化系統創意應用競賽`, CERPS & Feng Chia University)  
> **Architecture:** 4-Workbook ERP Data Contract (`input_context` + 3 Daily/Weekly Operational Workbooks) + **Cost-Minimizing Two-Stage CP-SAT AI-APS Engine** + **FastAPI & React Planner Console**  
> **Synthetic Data Disclosure (`ecomp2027`):** All sample workbooks, benchmark tables, and demonstration scenarios in this repository are generated exclusively from publicly calibrated synthetic ODM TV manufacturing data containing zero confidential corporate records.

---

## 1. Executive Overview

In high-volume Original Design Manufacturing (**ODM**) television plants serving competing brand customers (`VIP` / Large vs. `Standard` / `Economy` / Small tiers), static weekly Material Requirements Planning (`MRP`) schedules in legacy ERP systems (e.g., SAP PP/MRP) break down whenever inbound raw components—such as shared Display Driver ICs (`RM_DRV_IC`), universal Power Boards (`RM_PWR_BRD`), or 43"–65" Glass Panels—suffer vessel delays, port congestion, or customs holds.

Because multiple TV SKUs share bottleneck components across **two coupled production stages**:
1. **Stage 1 — Semi-Finished Subassemblies (`SF`):** Panel modules and PCBA boards (`SF_*`) subject to process yield loss (`yield_pct`) and inter-stage `transfer_lag_days`.
2. **Stage 2 — Finished TV Assembly (`FG`):** 43"–65" assembly lines (`FG_L1`–`FG_L3`) governed by seconds-based daily `line_calendar` capacity (`available_sec`, including `0`-sec off-days), model changeover time & switching costs, mandatory **pre-shipment QC testing (e.g., 7 days) & customs buffers** (`ready_by_day = etd_day - pre_ship_test_days - customs_days`), and customer delivery policies (`partial_allowed`).

This repository delivers an end-to-end **AI-APS Companion DSS** that replaces **3.5–4.0 hours of manual SAP/Excel rework** with an interactive **`< 15s` daily rescheduling & client negotiation workflow** (`~2.5s–8.4s` solve time, including `>100,000` TVs/month via automatic lot-scaling).

---

## 2. System Architecture (`ERP Excel Feed` → `AI-APS CP-SAT` → `FastAPI + React Console`)

```mermaid
flowchart LR
    subgraph ERP["4-Workbook ERP Feed (data/scenarios/example & data_2)"]
        CTX["input_context.xlsx<br/>Customers, Items, Shared BOM, Lines,<br/>Changeover & Cost Parameters"]
        ORD["input_orders.xlsx<br/>Daily Orders, Split Shipments, ETD & Ready-By"]
        PRD["input_production.xlsx<br/>Line Calendar (available_sec), WIP Stock,<br/>Weekly production_plan Reference Target"]
        MAT["input_materials.xlsx<br/>Active POs, RM Stock & Daily ETA Updates"]
    end

    subgraph APS["AI-APS Optimization & Negotiation Engine (src/solver, src/kpi, src/explain)"]
        DAY["ADR 0003 Causal Cutoff<br/>Dataset.known_on(current_day)"]
        OPT["Two-Stage CP-SAT + Auto Lot-Scaling<br/>SF->FG Flow, Yield, Seconds Capacity,<br/>Setup Persistence, Pre-Ship Buffers & Fairness"]
        NEG["Client Negotiation & What-If<br/>+k Day Extensions vs. Weight Boost / Strict Lock"]
        EXP["Deterministic KPI Evaluator & Narrator<br/>Zero-LLM Cost Accounting & Swap Explanations"]
    end

    subgraph WEB["Planner Web App (FastAPI src/api + React frontend)"]
        UI["5 Interactive Views<br/>Overview • Materials & Orders • Production Gantt<br/>Negotiation What-If • Cost Comparison"]
    end

    CTX --> DAY
    ORD --> DAY
    PRD --> DAY
    MAT --> DAY
    DAY --> OPT
    OPT <--> NEG
    OPT --> EXP
    EXP --> UI
```

### Core Capabilities
- **Strict Causal Daily Cutoff (`ADR 0003`):** `src/engine.py` operates exclusively on the in-memory `Dataset.known_on(current_day)` payload filtered by `order_day <= current_day` and `update_day <= current_day`, ensuring zero future data leakage.
- **Cost-Minimizing Two-Stage CP-SAT (`src/solver/cpsat_rescheduler.py`):** Minimizes exact integer-cent monetary disruption cost (`Changeover Switching Cost` + `Contractual SLA Late Penalty` + telescoped `WIP/Inventory Holding Cost` + soft ODM fairness + stability) with automatic lot-scaling (`select_auto_lot_size()`) for `>100,000` TVs/month scale.
- **Three Concurrent Trade-Off Options + Baselines (`src/solver/baselines.py`):**
  - **Option A (`Strict Contract & VIP Protection`):** Prioritizes contractual SLA compliance and VIP accounts with zero deadline extensions.
  - **Option B (`Minimum Total Cost — Recommended`):** Balances switching costs, SLA penalties, and ODM inter-customer fairness.
  - **Option C (`Low-Changeover & Negotiation-Assisted`):** Consolidates long SKU campaigns to minimize equipment re-tooling switches.
  - **Baselines:** `Original SAP Production Plan` / `Legacy SAP Static (Deadline+Volume)`, rule-based **`FCFS`**, pure rule-based **`EDD`** (`run_edd_baseline()`), `EDD / VIP-Priority`, and `Naive Deterministic CP-SAT`.
- **Non-Destructive Configuration Extensions (Data Lead Alignment):**
  - **Changeover Cost Regimes (`CHANGEOVER_COST_PRESETS`):** Defaults to full economic switching cost (`$17,000/switch`), with optional direct-labor-only reference presets (`direct_labor_low=$13`, `direct_labor_medium=$26`, `direct_labor_high=$39`, `direct_labor_sheet=$12.58–$39.30`).
  - **Partial Delivery Evaluation Policies (`partial_delivery_policy`):** Defaults to `strict_shipment` (binary full-shipment per `shipment_id`), with optional `customer_rule` (`partial_allowed=1` evaluated independently per `shipment_id`; `partial_allowed=0` collapsed to strict all-or-nothing per `order_id`).
  - **Weekly Target Reference (`evaluate_weekly_plan_adherence()`):** Evaluates `input_production -> production_plan` strictly as an aggregated weekly reference target (`Weekly_Target_Attainment_Pct`) alongside rule-based `FCFS` and `EDD` benchmarks.
- **Zero-LLM Deterministic Explainability (`src/explain/trade_off_narrator.py`):** Every schedule block, changeover flag, and dollar figure comes strictly from CP-SAT and `src/kpi/evaluator.py`; natural-language trade-off bullets are generated deterministically offline.

---

## 3. Repository Structure

```text
.
├── README.md                          # Project overview, architecture, benchmark summary & quickstart
├── DEVLOGS.md                         # Chronological engineering log & milestone ledger
├── AGENTS.md                          # Workspace rules, branching conventions & data_2 schema
├── context.md                         # Engine handoff context & contract guide
├── GLOSSARY.md                        # Shared domain terminology across code, tests & docs
├── requirements.txt                   # Python dependencies for .venv (FastAPI, OR-Tools, OpenPyXL, Pytest, Matplotlib)
├── pyproject.toml                     # Pytest configuration
├── data/
│   ├── scenarios/example/             # Tracked 4-workbook Excel scenario read by the Planner Web App
│   └── odm_tv_v1/                     # Legacy v0.1 6-CSV suite (kept for backward-compatible regression tests)
├── src/
│   ├── api/                           # FastAPI backend (main.py, summary.py, export_openapi.py)
│   ├── contract/                      # Typed Pydantic input & reschedule contracts (inputs.py, reschedule.py)
│   ├── engine.py                      # Live ADR 0003 adapter connecting AI-APS v2.1 solver to FastAPI
│   ├── solver/
│   │   ├── data2_loader.py            # 4-workbook Excel adapter, Unicode normalization & changeover presets
│   │   ├── cpsat_rescheduler.py       # Two-Stage CP-SAT solver, seconds capacity, lot-scaling & partial policies
│   │   ├── baselines.py               # SAP Static / Production Plan, FCFS, pure EDD, EDD/VIP & Det. CP-SAT
│   │   ├── negotiation.py             # Deadline extensions, weight overrides, strict locks & counterfactuals
│   │   └── service.py                 # Stateless JSON-serializable daily summary & reschedule service
│   ├── kpi/
│   │   ├── evaluator.py               # Monetary cost ledger, OTD/shipment metrics & weekly target adherence
│   │   ├── run_benchmarks.py          # Automated core & extension (--extensions-only) benchmark runner
│   │   ├── plot_report_figures.py     # 300-DPI publication chart generator
│   │   └── audit_manuscript.py        # Cross-chapter metric, APA 7 & 30-page budget auditor
│   ├── explain/
│   │   └── trade_off_narrator.py      # Deterministic offline order-swap & cost narrator
│   └── ml/
│       └── delay_predictor.py         # Optional auxiliary quantile ML delay risk estimator
├── frontend/                          # React 19 + TypeScript + Vite + Tailwind Planner Console (5 views)
├── tests/                             # 111 automated pytest tests (API, contracts, E2E, solver, extensions)
├── docs/                              # RUN.md, DEVELOPING.md, PLANNING.md, theory_v0.1.md, ADRs, contracts & wiki
├── tools/verify.sh                    # Full backend + frontend verification script
└── report/                            # Chapters (Abstract, Ch. 2–5), 300-DPI figures & frozen CSV tables
```

---

## 4. Official 4-Workbook Excel Data Contract

The live web app (`data/scenarios/example/`) and AI-APS engine (`data_2/` or explicit workbook paths) consume **1 stable master workbook + 3 daily/weekly operational workbooks**:

| Workbook | Update Cadence | Required Sheets | Key Domain Fields |
| :--- | :---: | :--- | :--- |
| **`input_context.xlsx`** | Stable (Master) | `customers`, `fg_items`, `sf_items`, `bom`, `lines`, `materials` *(+ optional `changeover_cost`, `cost_parameters`)* | `partial_allowed`, `pre_ship_test_days` (e.g., 7d), `customs_days` (e.g., 5d), `penalty_usd_unit_day`, `min_service`, `sec_per_unit`, `yield_pct`, `transfer_lag_days`, `changeover_min` |
| **`input_orders.xlsx`** | Daily | `cau_hinh`, `orders`, `shipments` | `planning_start_date`, `horizon_days` (84d), `order_day`, `etd_day`, `ready_by_day`, `priority_class`, split `ship_qty` per `shipment_id` |
| **`input_production.xlsx`** | Weekly / MES | `production_plan`, `line_calendar`, `stock_sf_fg` | `available_sec` per `(line_id, day)` (`0` on off-days), weekly reference `planned_good_qty`, initial SF/FG stock |
| **`input_materials.xlsx`** | Daily | `material_plan`, `material_plan_updates`, `stock_rm` | Active POs (`planned_arrival_day`, `qty`, `status`), daily exogenous ETA delay updates (`update_day`, `new_eta_day`, `reason`, `channel`), initial RM stock |

---

## 5. Quickstart & Reproduction Guide (From Scratch)

This section takes you from a clean machine to running the full **Planner Web App (FastAPI + React) + Connected AI-APS Engine** and verifying all automated tests. For an extended UI test checklist, see [`docs/RUN.md`](docs/RUN.md).

### 5.1. Install Required Toolchains (`Git`, `Python`, `Node.js`)

| Tool | Required Version | Official Download |
| :--- | :--- | :--- |
| **Git** | `>= 2.40` *(includes Git Bash on Windows)* | https://git-scm.com/downloads |
| **Python** | `3.12` – `3.14` *(tick **"Add python.exe to PATH"** on Windows)* | https://www.python.org/downloads/ |
| **Node.js (+ npm)** | `22.13+` (LTS) or `24+` *(**avoid Node 23**)* | https://nodejs.org/ |

**Option A — Quick CLI Install (Windows `winget` in PowerShell):**
```powershell
winget install --id Git.Git -e
winget install --id Python.Python.3.12 -e
winget install --id OpenJS.NodeJS.LTS -e
```
*(Close and reopen PowerShell after installing so `PATH` reloads.)*

**Option B — Quick CLI Install (macOS Homebrew):**
```bash
brew install git python@3.12 node@22
```

**Option C — Quick CLI Install (Ubuntu / Debian Linux):**
```bash
sudo apt update && sudo apt install -y git python3 python3-venv python3-pip curl
curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -
sudo apt install -y nodejs
```

**Verify versions:**
```powershell
git --version        # Expected: git version 2.4x+
python --version     # Expected: Python 3.12.x - 3.14.x (use `python3 --version` on macOS/Linux)
node --version       # Expected: v22.13+ or v24.x+ (do NOT use v23.x)
npm --version        # Expected: 10.x+
```

---

### 5.2. Clone the Repository & Navigate to the Project Root

```powershell
cd ~\Documents
git clone https://github.com/dangnh0929/ecomp-side-quest.git
cd ecomp-side-quest
git status
```

> **Conda Users Only:** If your terminal prompt starts with `(base)`, run `conda deactivate` in every new terminal before running `.venv` commands so Conda does not shadow the project's virtual environment.

---

### 5.3. One-Time Dependency Setup (Python `.venv` + Frontend `npm`)

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

cd frontend
npm ci
cd ..
```

**macOS / Linux (bash / zsh):**
```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
npm --prefix frontend ci
```

---

### 5.4. Launch the Planner Web App + AI Engine (FastAPI + React)

Keep **two separate terminals** open at the repository root:

**Terminal 1 — Start the FastAPI Backend + AI Engine (port `8000`):**
```powershell
# Windows PowerShell
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --reload --reload-dir src
```
*(macOS / Linux: `.venv/bin/python -m uvicorn src.api.main:app --reload --reload-dir src`)*  
Verify at http://127.0.0.1:8000/api/scenarios (should return `["example"]`).

**Terminal 2 — Start the React Frontend (port `5173`):**
```powershell
npm --prefix frontend run dev
```

**Open the App:** Go to **http://localhost:5173** *(use `localhost`, not `127.0.0.1`, on Windows)*.
- **Overview:** Orders, late POs, the recommended plan on a 6-week timeline, late orders, and savings vs. baseline. Click **Run AI reschedule** at the top of any page to populate it.
- **Materials and orders:** Received orders, active PO delay alerts, and daily line capacity (`SF_L1`–`FG_L3`).
- **Production Gantt:** Inspect all 4 plans (`Minimum total cost` [Recommended], `Strict contract & VIP`, `Low changeover`, and `SAP production plan` [Baseline]).
- **Negotiation:** Test interactive what-if overrides (`Material delay`, `Deadline extension`, `Priority weight`).
- **Cost comparison:** Stacked cost breakdown (`Changeover` + `Late penalty` + `Holding`), savings vs. baseline, and plain-text deterministic AI explanation.

---

### 5.5. Run Automated Tests & Benchmarks

```powershell
# 1. Validate the 4 Excel input workbooks against the input contract
.\.venv\Scripts\python.exe -m src.contract.inputs data/scenarios/example

# 2. Run the full Python test suite (111 tests: API, contracts, E2E, solver, v2.1 & extensions)
.\.venv\Scripts\python.exe -m pytest -v

# 3. Run frontend OpenAPI schema sync check, lint, Vitest unit tests, and production build
npm --prefix frontend run check

# 4. (Optional) Run core frozen benchmark suite or additive Data Lead extension suite
.\.venv\Scripts\python.exe -m src.kpi.run_benchmarks
.\.venv\Scripts\python.exe -m src.kpi.run_benchmarks --extensions-only
```

**One-Command Full Verification (Git Bash on Windows, or macOS/Linux):**
```bash
bash tools/verify.sh
```

---

### 5.6. Common Troubleshooting

- **`'conda' is not recognized`:** Your PC does not use Conda—skip `conda deactivate`.
- **`WinError 4551` when loading `ortools` on Windows:** Windows Smart App Control may block unsigned native solver DLLs; run where Smart App Control is off or use WSL2/Linux/macOS.
- **`127.0.0.1:5173` does not open on Windows:** Use `http://localhost:5173` instead.
- **`Port 8000 is already in use`:** Stop any leftover `uvicorn` process (`Ctrl+C`) and restart.
- **Extended documentation:** See [`docs/RUN.md`](docs/RUN.md), [`docs/DEVELOPING.md`](docs/DEVELOPING.md), [`context.md`](context.md), and [`DEVLOGS.md`](DEVLOGS.md).

---

### 5.7. Legacy v0.1 Streamlit Prototype *(Deprecated — Reference Only)*

The original v0.1 CSV prototype (`data/odm_tv_v1/` + `app.py`) is retained solely for backward-compatible regression checks:
```powershell
.\.venv\Scripts\python.exe -m src.data_gen.build_odm_dataset
.\.venv\Scripts\streamlit.exe run app.py
```

---

## 6. Executive KPIs & Headline Benchmark Results

Every schedule is evaluated deterministically by `src/kpi/evaluator.py` across monetary and operational KPIs (`OTD_Pct`, `Shipment_OTD_Pct`, `Changeover_Cost_USD`, `SLA_Penalty_Cost_USD`, `Holding_Cost_USD`, `Total_Disruption_Cost_USD`, `Total_Changeovers`, `Schedule_Stability_Pct`, `Weekly_Target_Attainment_Pct`, and `Solver_Runtime_Sec`).

### Core Frozen Benchmarks (`report/tables/HEADLINE_RESULTS.md`, Full Economic `$17,000`/switch)
- **Official 84-Day `data_2` (56,355 TVs, 82 Shipments):** `Option B` achieves **`89.97%` OTD** (`+10.00 pp` vs. `Original SAP Production Plan`), cuts line switches in half (`194 → 97`), and saves **`\$1,628,540.32` (`+41.14%`)** in `8.37s`.
- **30-Day Rolling Simulation (`110,000` TVs/month, `lot_size=100`):** `Option B` achieves **`96.57%` OTD**, **`91.98%` stability**, and saves **`\$711,041.63` (`+86.08%`)** in `mean 2.50s` (`>3,100×` faster than `3.5h` manual rework).
- **Negotiation Sensitivity:** Extending a bottleneck client by `+3d` saves **`\$16,980.00`** vs. client refusal (`strict_lock=True`, avoiding 1 × `\$17,000` switch).

### Additive Reference Benchmarks (`report/tables/EXTENSION_BENCHMARK_SUMMARY.md`, `customer_rule` Policy vs. `FCFS` & `EDD`)
- **Direct-Labor Reference Assumptions (`\$13` Low / `\$26` Medium / `\$39` High / `\$12.58–\$39.30` Sheet):** `Option B` reaches **`97.59%–97.66%` OTD** (`+27.8 pp` vs. `FCFS`, `+4.0 pp` vs. `EDD`), **`47.03%`** weekly target attainment, and saves **`\$610,848–\$614,433` (`+68.5%–69.5%`) vs. `FCFS`** while matching/beating `EDD`.
- **Full Economic (`\$17,000`/switch, `customer_rule`):** `Option B` cuts switches `245 → 97` (`91.20%` OTD), saving **`\$3,092,325.42` (`+59.7%`) vs. `FCFS`** and **`\$2,344,573.58` (`+52.9%`) vs. `EDD`**.
