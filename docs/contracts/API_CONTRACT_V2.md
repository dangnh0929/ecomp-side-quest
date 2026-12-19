# AI-APS Backend Service Contract (v2.1.0)

> **Owner:** AI System Lead (`AI_SYSTEM` — branch `ai_system`)  
> **Consumers:** Member 2 (Web App Frontend/Backend) & Member 1 (Data Lead)  
> **Frozen Date:** `2026-12-16` *(Updated `2026-12-19` to `v2.1.0` for finalized M1 Data Contract: split Context + 3 Operational workbooks, configurable `~$17,000` economic changeover cost, `partial_allowed = 0` binary full-shipment OTD per `shipment_id`, and `Original SAP Production Plan` baseline)*  
> **Sample Payloads:**
> - [`sample_daily_summary_data2.json`](./sample_daily_summary_data2.json) *(from official `data_2/` Excel workbooks, `current_day=5`)*
> - [`sample_reschedule_data2.json`](./sample_reschedule_data2.json) *(full reschedule response on `data_2/`, `current_day=5`)*
> - [`sample_reschedule_v1.json`](./sample_reschedule_v1.json) *(backward-compatible response on `data/odm_tv_v1/` CSVs)*

---

## 1. Python Service Entrypoints (`src/solver/service.py`)

Both functions are **stateless**, **thread-safe**, and return **strictly JSON-serializable** Python `dict` objects (verified with `json.dumps(..., allow_nan=False)`).

### 1.1. `get_daily_summary(data_dir="data_2", current_day=0) -> dict`
Powers Web App **`GET /api/dashboard/daily-summary`**.

- **Parameters:**
  - `data_dir` (`str | Path`): Directory containing either the 4 official `data_2/*.xlsx` workbooks, the 3 operational `.xlsx` workbooks, or CSV tables (`data/odm_tv_v1/`).
  - `current_day` (`int`, default `0`): Day index relative to `planning_start_date`. Only `material_plan_updates` with `update_day <= current_day` are surfaced in `active_delay_alerts`.
  - `context_path`, `orders_path`, `production_path`, `materials_path` (`str | Path | None`): Optional decoupled paths allowing stable `input_context.xlsx` to stay fixed while daily/weekly operational workbooks (`input_orders.xlsx`, `input_production.xlsx`, `input_materials.xlsx`) are refreshed independently.
  - `economic_changeover_cost_usd` (`float | None`, default `None` → auto `$17,000.0` configurable economic changeover cost): Overrides per-switch economic cost (`0.0` uses direct labor cost only).
  - `enforce_full_shipments` (`bool`, default `True`): Enforces `partial_allowed = 0` full-shipment OTD per `shipment_id`.
- **Top-Level Response Keys:**
  - `contract_version` (`"2.1.0"`), `data_dir`, `source_format` (`"excel_data2" | "csv_v2" | "csv_v1"`), `planning_start_date`, `current_day`, `current_date`, `horizon_days`, `counts` (includes `shipments` & `production_plan_rows`), `lines` (includes both `changeover_cost_usd` and `direct_labor_changeover_cost_usd`), `active_delay_alerts`, `synthetic_data_disclosure`.

### 1.2. `run_daily_reschedule(...) -> dict`
Powers Web App **`POST /api/reschedule`**.

```python
from src.solver.service import run_daily_reschedule

payload = run_daily_reschedule(
    data_dir="data_2",
    current_day=5,
    delay_overrides={"PO0006": 2},        # Optional: keyed by po_id OR material_id (e.g. "RM_DRV_IC")
    weight_overrides={"ORD023": 3.0},     # Optional: keyed by shipment_id, order_id, OR customer_id
    deadline_extensions={"ORD007": 2},    # Optional: +k day extension keyed by shipment_id, order_id, OR customer_id
    context_path=None,                    # Optional: fixed input_context.xlsx path when operational files update daily/weekly
    orders_path=None,                     # Optional: daily updated input_orders.xlsx path
    production_path=None,                 # Optional: weekly updated input_production.xlsx path
    materials_path=None,                  # Optional: daily updated input_materials.xlsx path
    economic_changeover_cost_usd=None,    # Optional: configurable economic switch cost (defaults to ~$17,000 USD)
    enforce_full_shipments=True,          # Default True: partial_allowed=0 binary full-shipment OTD per shipment_id
    strict_locks=["ORD023"],              # Optional: lock contractual deadlines (>=5x weight, disables extensions)
    selected_option="Option B",           # "Option A" | "Option B" | "Option C"
    horizon_days=None,                    # Optional horizon override
    max_time_in_seconds=2.0,              # Per-option concurrent CP-SAT budget
    use_ml_predictor=False,               # Optional auxiliary P50/P80/P90 arrival predictor (when supplier_history exists)
)
```

---

## 2. Canonical Response Schema (`run_daily_reschedule`)

| Top-Level Key | Type | Purpose & Web App Screen |
| :--- | :--- | :--- |
| `contract_version` | `string` | SemVer contract identifier (`"2.1.0"`). |
| `metadata` | `object` | Run context (`source_format`, `baseline_plan_source`, `economic_changeover_cost_usd`, `full_shipment_delivery_enforced`, `planning_start_date`, `current_day`, `current_date`, `horizon_days`, `selected_option`, `solver_status`, `solver_runtime_sec`, `total_runtime_sec`, `active_delay_alerts`, `applied_overrides`, `synthetic_data_disclosure`). |
| `schedules` | `array<object>` | Daily line-by-line production blocks for `selected_option` (`line_id, stage, day, date, item_id, size_inch, start_qty, good_qty, is_changeover, changeover_cost_usd`). Powers **Screen 1–2 Gantt Chart**. |
| `cost_summary` | `object` | Monetary KPI card totals (`currency, total_cost, changeover_cost_total, late_penalty_cost_total, holding_cost_total, total_changeovers, economic_changeover_cost_per_switch_usd, overall_otd_pct, shipment_otd_pct, on_time_shipments, total_shipments, cost_saved_vs_sap_static, cost_saved_pct_vs_sap_static`). |
| `order_status` | `array<object>` | Backward-compatible per-order delivery breakdown rolled up from `shipment_id` results (`order_id, customer_id, customer_tier, customer_segment, fg_id, qty, raw_delivery_due_day, testing_lead_days, customs_lead_days, effective_assembly_due_day, partial_allowed, shipments_total, shipments_on_time, max_days_late, projected_completion_day, on_time_qty, shortfall_qty, horizon_filled_qty, fill_rate_pct, contract_penalty, negotiation_recommendation`). |
| `shipment_status` | `array<object>` | Canonical per-`shipment_id` delivery evaluation (`shipment_id, order_id, customer_id, customer_tier, fg_id, ship_qty, raw_delivery_due_day, effective_assembly_due_day, projected_completion_day, partial_allowed, delivered_on_time, on_time_qty, shortfall_qty, horizon_filled_qty, days_late, fill_rate_pct, contract_penalty`). |
| `negotiation_candidates` | `array<object>` | Ranked top-3 bottleneck orders eligible for client deadline negotiation with solver-verified CP-SAT counterfactual deltas (`order_id, customer_id, fg_id, shortfall_qty, contract_penalty, suggested_extension_days, max_extension_days, projected_cost_saving, projected_cost_saving_est, projected_changeover_saving, projected_penalty_saving, changeovers_avoided, evaluation_method, rationale`). Powers **Screen 3–4 Negotiation Drawer**. |
| `tradeoff_options` | `object` | Keyed by `"Option A"` (*Strict Contract & VIP Protection*), `"Option B"` (*Minimum Total Cost — Recommended*), `"Option C"` (*Low-Changeover & Negotiation-Assisted*); each holds `scenario_name, short_code, status, arrival_mode, runtime_sec, cost_summary, kpis` (including `Changeover_Cost_USD`, `Total_Disruption_Cost_USD`, `Cost_Saved_vs_SAP_USD`). |
| `sap_baseline_comparison` | `array<object>` | Uniform comparison rows for `SAP Static` (realized shop-floor execution via `run_sap_static_baseline()`), `FCFS`, `Option A`, `Option B`, `Option C` (`method, short_code, status, overall_otd_pct, vip_otd_pct, std_otd_pct, eco_otd_pct, total_cost_usd, changeover_cost_usd, late_penalty_cost_usd, holding_cost_usd, total_changeovers, schedule_stability_pct, solver_runtime_sec`). |
| `swap_analysis` | `object` | Deterministic order-swap comparison (`Option B` vs. `SAP Static`): `affected_materials`, `affected_fg_skus`, `postponed_orders`, `promoted_orders`, `early_window_units_recovered`, `action_summary`. |
| `explanation_text` | `string` | 100% deterministic offline Markdown briefing (v2 Narrator: Trigger, Action, Cost Impact, Negotiation Advice + Pareto Breakdown). |
| `explanation_bullets` | `array<string>` | 4 structured executive bullets (`Trigger`, `Action`, `Cost Impact`, `Negotiation Advice`) for UI summary cards. |

---

## 3. Minimal FastAPI Wrapper Example (For Member 2)

```python
from fastapi import FastAPI
from pydantic import BaseModel
from src.solver.service import get_daily_summary, run_daily_reschedule

app = FastAPI(title="ODM TV AI-APS Companion API")

class RescheduleRequest(BaseModel):
    data_dir: str = "data_2"
    current_day: int = 0
    delay_overrides: dict[str, int] | None = None
    weight_overrides: dict[str, float] | None = None
    deadline_extensions: dict[str, int] | None = None
    selected_option: str = "Option B"

@app.get("/api/dashboard/daily-summary")
def daily_summary(data_dir: str = "data_2", current_day: int = 0):
    return get_daily_summary(data_dir=data_dir, current_day=current_day)

@app.post("/api/reschedule")
def reschedule(req: RescheduleRequest):
    return run_daily_reschedule(
        data_dir=req.data_dir,
        current_day=req.current_day,
        delay_overrides=req.delay_overrides,
        weight_overrides=req.weight_overrides,
        deadline_extensions=req.deadline_extensions,
        selected_option=req.selected_option,
    )
```

---

## 4. Data Schema Compatibility Guarantees (For Member 1)

`load_odm_bundle(data_dir)` in `src/solver/cpsat_rescheduler.py` automatically detects:
1. **Official 4-Workbook Excel (`data_2/*.xlsx`)** via `src/solver/data2_loader.py` (normalizing Excel dates/serials relative to `cau_hinh.planning_start_date`, mapping Unicode Vietnamese segments/statuses/delay reasons cleanly, and preserving `line_calendar`, `shipments`, `production_plan`, `customers`, `changeover_cost`, and `cost_parameters`).
2. **CSV Directory (`data/odm_tv_v1/` or future v2.0 CSVs)**, automatically injecting safe v2.0 defaults (`testing_lead_days=0`, `customs_lead_days=0`, `is_deadline_negotiable=True`, `max_extension_days=3`, `changeover_cost=17000.0`, `reported_delay_days=0`, `delay_reason="None"`) for any column not yet present.
