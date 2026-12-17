---
description: Canonical workspace rules, Git branching workflow (ai_system), official data_2 Excel schema, role boundaries, and terminal conventions for the ecomp2027 ODM TV AI-APS codebase.
---

# AGENTS.md — AI_SYSTEM Engineering Rules & Codebase Context

## 1. Mandatory Operational Guardrails (Check Before Every Task)

1. **Terminal Environment (`conda deactivate` First — ALWAYS):**
   - The host machine's terminal initializes in the **`conda` `base`** environment by default, and every tool execution spawns a fresh PowerShell 5.1 session.
   - **ALWAYS prepend `conda deactivate;`** before executing terminal, Git, Python, `pip`, or `pytest` commands so `conda base` never collides with `.venv`:
     ```powershell
     conda deactivate; .\.venv\Scripts\python.exe -m pytest tests/ -v
     ```
   - Note: Host shell is Windows PowerShell 5.1 — chain commands with `;` (never `&&`).

2. **Git Branch Isolation (`main` → `ai_system`):**
   - The repository initially sits on `main`. **Before starting any coding or refactoring work**, check `git branch --show-current` and immediately create or switch to the **`ai_system`** branch:
     ```powershell
     conda deactivate; git checkout -b ai_system
     ```
     *(If `ai_system` already exists, run `conda deactivate; git checkout ai_system`.)*
   - **Never commit `AI_SYSTEM` feature work directly to `main`.**

3. **Strict `AI_SYSTEM` Role Boundary (3-Member Team Split):**
   - Work on the `ai_system` branch is **strictly scoped to the AI System Lead role** (`docs/plans/PLAN_AI_SYSTEM.md`):
     - **IN SCOPE (Owned by `AI_SYSTEM`):** `src/solver/`, `src/kpi/`, `src/explain/`, `src/ml/`, `tests/`, `docs/theory_v0.1.md` (and v2 theory updates), `docs/plans/PLAN_AI_SYSTEM.md`, `AGENTS.md`, `DEVLOGS.md`, and solver/loader dependencies in `requirements.txt` (e.g., adding `openpyxl` for `.xlsx` ingestion).
     - **READ-ONLY OFFICIAL DATA (`data_2/`):** Owned by **Member 1 (Data Lead)**. Never overwrite, delete, or mutate files inside `data_2/`.
     - **OUT OF SCOPE:** Do **NOT** modify `docs/plans/PLAN_DATA.md`, `docs/plans/PLAN_WEB_APP.md`, `src/data_gen/`, or Web Frontend/Backend directories owned by **Member 2 (Web Dev Lead)**. Expose clean, stateless, JSON-serializable Python functions (e.g., `src/solver/service.py`) for Member 2's Backend API to consume.

4. **Legacy Codebase Warning (Old Plan v0.1 vs. Active Plan v2.0):**
   - **Current `src/`, `app.py`, `tests/`, and `data/odm_tv_v1/` were built under an outdated preliminary plan (v0.1)** that assumed 6 flat CSV tables, unit-based daily line capacities (`capacity_per_day`), abstract dimensionless objective weights, and ML arrival-quantile forecasting as the primary driver.
   - Do **not** treat `data/odm_tv_v1/` or `app.py` as the target architecture. Refactor `AI_SYSTEM` modules toward the active v2.0 specification (`docs/PLANNING.md` & `docs/plans/PLAN_AI_SYSTEM.md`) centered on **`data_2/`**.

5. **Workspace Language & Living Documentation Policy:**
   - All repository files—code, docstrings, comments, tests, Markdown docs, `AGENTS.md`, and `DEVLOGS.md`—**MUST be written in English** (except `docs/drafts.md`, historical Vietnamese notes, and official Traditional Chinese `ecomp2027` submission titles/metadata).
   - After completing each task or milestone on `ai_system`, **log the changes in `DEVLOGS.md`** and update checkboxes in `docs/plans/PLAN_AI_SYSTEM.md`.

---

## 2. Project Identity & `AI_SYSTEM` Technical Mission

- **Target Competition (Exclusive Focus):** **2027 E化系統創意應用競賽 (`ecomp2027`)** — Feng Chia University & CERPS (`https://cerps.org.tw/zh-TW/article/seminar/ecomp2027`).
  - Preliminary Report Deadline: **2026-12-31** (≤ 30 A4 pages, 2 cm margins, `標楷體` + `Times New Roman` 12 pt, 1.15 spacing, APA 7th ed., identical `.docx` + `.pdf`).
  - Final Round & Live Web App Demo: **2027-03-20** in person at Feng Chia University.
  - Synthetic Data Rule (`elva@cerps.org.tw`): Permitted with **mandatory explicit disclosure** and **zero leakage of confidential company records**.
- **Core `AI_SYSTEM` Problem:** Daily Dynamic Two-Stage (`SF` → `FG`) Production Rescheduling & Shared-BOM Allocation Engine complementing **SAP** for high-volume ODM TV manufacturing:
  1. **Exogenous Daily Material Delay Reaction:** Ingest daily material ETA updates and delay reasons (`material_plan_updates`) from Purchasing/Logistics without root-cause diagnosis. When a prioritized order's raw material is delayed, postpone/extend it and promote material-ready orders onto lines to minimize inevitable disruption loss.
  2. **Time-Based Capacity, 2-Stage Yield & Changeover Costs:** Respect daily line available time (`available_sec`), item cycle times (`sec_per_unit`), `yield_pct` scrap loss, inter-stage `transfer_lag_days`, and explicit **model changeover time & monetary costs** (`changeover_min`, `cost_per_changeover_usd` / `~17,000` scale switching costs).
  3. **Client Pre-Delivery Buffers & Partial Shipments:** Enforce mandatory **pre-shipment quality testing** (e.g., 7 days) and **customs clearance** lead times (`ready_by_day = etd_day - pre_ship_test_days - customs_days`), partial/split shipment rules (`partial_allowed`, `shipments`), and soft minimum service fairness (`min_service`) with non-negative slack variables so extreme shortages never cause `INFEASIBLE` crashes.
  4. **Human-in-the-Loop Deadline Negotiation & Priority Weight Overrides:** Quantify marginal cost savings of negotiating a `+k`-day deadline extension vs. boosting an urgent client's priority weight / locking strict contractual deadlines.
  5. **Benchmarks & Deterministic AI Safety:** Benchmark against **Legacy Static SAP Scheduling** (weekly `production_plan` / static deadline + client-volume sorting) and `FCFS`. **Never allow an LLM to compute schedules, capacities, or costs**—all figures must come strictly from CP-SAT (`ortools.sat.python.cp_model`) and `src/kpi/evaluator.py`, paired with a 100% deterministic offline narrator (`src/explain/trade_off_narrator.py`).

---

## 3. Official Data Source (`data_2/`) — Schema & Sample-Data Caveats

> **CRITICAL NOTE ON `data_2/`:** `data_2/` is the **official input directory**, but its current contents are **sample synthetic test files** (40 orders, 84-day horizon starting `2026-12-14`). Member 1 (`Data Lead`) will scale order volumes (>100,000 TVs/month) and add showcase crisis scenarios. Therefore:
> - **Never hardcode** item IDs, customer IDs, line counts, fixed date offsets, or small unit domains.
> - Implement **automatic lot-scaling (`lot_size`)** when total order quantities grow large so interactive CP-SAT solves always complete in **`<= 10–15 seconds`**.
> - Normalize Unicode/Vietnamese categorical strings present in sample sheets (e.g., `cau_hinh`, `segment="Lớn"`, `status="đã duyệt"`, `reason="chờ thông quan"`) cleanly via mapping helpers.

### Official 4-Workbook Structure in `data_2/`
1. **`data_2/input_context.xlsx`** *(Master Data — rarely changes)*:
   - `customers`: `customer_id, segment, partial_allowed, pre_ship_test_days, customs_days, penalty_usd_unit_day, min_service`
   - `fg_items`: `item_id, sec_per_unit, yield_pct, transfer_lag_days`
   - `sf_items`: `item_id, sec_per_unit, yield_pct, transfer_lag_days`
   - `bom`: `parent_id, child_id, qty_per` *(maps `RM_*` → `SF_*` → `TV*` and shared `RM_DRV_IC`, `RM_PWR_BRD`, etc.)*
   - `lines`: `line_id, stage, shifts, headcount, labor_vnd_per_hour, changeover_min, fixed_cost_day_vnd`
   - `materials`: `material_id, supplier_id, unit_cost_usd, sea_lead, air_lead, sea_cost_usd, air_cost_usd, moq, holding_usd_day`
   - `changeover_cost`: `line_id, changeover_min, changeover_hours, labor_vnd_per_hour, headcount, cost_per_changeover_vnd, labor_usd_per_hour, cost_per_changeover_usd`
   - `cost_parameters`: `parameter, description, value, unit, source, status`
2. **`data_2/input_orders.xlsx`** *(Source 1: Order Planning — updated daily)*:
   - `cau_hinh` *(config key-value)*: `planning_start_date` (`2026-12-14`), `horizon_days` (`84`)
   - `orders`: `order_id, customer_id, fg_id, qty, order_day, etd_day, ready_by_day, priority_class`
   - `shipments`: `shipment_id, order_id, customer_id, fg_id, ship_qty, etd_day, ready_by_day`
3. **`data_2/input_production.xlsx`** *(Source 2: MES / Weekly Plan — updated weekly)*:
   - `production_plan`: `fg_id, week_start, planned_good_qty, yield_pct, planned_starts`
   - `line_calendar`: `line_id, day, available_sec` *(0 on off-days/Sundays; time-based daily capacity in seconds)*
   - `stock_sf_fg`: `item_id, on_hand`
4. **`data_2/input_materials.xlsx`** *(Source 3: Purchasing / Vessels / Customs — updated daily)*:
   - `material_plan`: `snapshot_date, po_id, material_id, supplier_id, mode, order_day, planned_arrival_day, qty, approval_day, status`
   - `material_plan_updates`: `po_id, update_day, new_eta_day, reason, channel` *(daily ETA delay overrides)*
   - `stock_rm`: `item_id, on_hand`

---

## 4. Repository Layout & Legacy vs. Target Status

- `AGENTS.md`: Canonical rules for agents working in this repository.
- `DEVLOGS.md`: Chronological engineering log, legacy-to-v2 audit, and milestone ledger.
- `docs/PLANNING.md`: Master v2.0 3-member plan and cross-team contracts.
- `docs/plans/PLAN_AI_SYSTEM.md`: Day-by-day execution plan (`Dec 16–25`) for `AI_SYSTEM` *(active guide for `ai_system` branch)*.
- `docs/plans/PLAN_DATA.md` & `docs/plans/PLAN_WEB_APP.md`: Teammates' plans *(read-only reference)*.
- `data_2/*.xlsx`: **Official 4-workbook dataset** *(currently sample test data; read-only)*.
- `data/odm_tv_v1/*.csv` & `src/data_gen/`: **Legacy v0.1 CSV data** *(deprecated; retain only for backward-compatible regression checks until v2 tests fully cover `data_2/`)*.
- `src/solver/`, `src/kpi/`, `src/explain/`, `src/ml/`: Core `AI_SYSTEM` packages *(currently v0.1; target of v2.0 refactor on `ai_system`)*.
- `app.py`: Legacy v0.1 monolithic Streamlit prototype *(superseded by Member 2's Web App)*.
- `tests/`: Automated `pytest` verification suite for BOM conservation, time-capacity bounds, yield, pre-ship buffers, and runtime (`<= 15s`).
