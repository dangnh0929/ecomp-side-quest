"""Stateless Backend Service Entrypoint for the ODM TV AI-APS Rescheduling Engine.

Exposes clean, JSON-serializable Python functions for Member 2's Web Application
Backend (FastAPI / Python controller):
  - ``get_daily_summary(data_dir, current_day)``
  - ``run_daily_reschedule(data_dir, current_day, delay_overrides, weight_overrides, deadline_extensions, ...)``

All schedule, cost, and KPI numbers are computed deterministically by OR-Tools CP-SAT
and ``src/kpi/evaluator.py`` — never by an LLM.
"""

from __future__ import annotations

import copy
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.explain.trade_off_narrator import (
    detect_order_swaps,
    generate_tradeoff_narrative,
    generate_v2_explanation_bullets,
)
from src.kpi.evaluator import EvaluationReport, build_comparison_table, evaluate_schedule
from src.ml.delay_predictor import QuantileDelayPredictor
from src.solver.baselines import (
    _run_greedy_two_stage_dispatcher,
    run_fcfs_baseline,
    run_sap_static_baseline,
)
from src.solver.cpsat_rescheduler import (
    ODMDataBundle,
    SCENARIO_PRESETS,
    ScenarioWeights,
    ScheduleResult,
    build_effective_shipments_table,
    build_item_disruption_map,
    compute_effective_due_series,
    compute_effective_po_arrivals,
    load_odm_bundle,
    select_auto_lot_size,
    solve_cpsat_schedule,
)
from src.solver.data2_loader import (
    DEFAULT_CHANGEOVER_COST_USD,
    apply_observed_material_updates,
)
from src.solver.negotiation import (
    _clone_bundle_with_orders,
    apply_negotiation_overrides,
    apply_shipment_overrides,
    recommend_deadline_negotiations,
)


CONTRACT_VERSION = "2.1.0"

SYNTHETIC_DATA_DISCLOSURE = (
    "Disclosure (ecomp2027 Compliance): This demonstration operates exclusively on a "
    "publicly calibrated synthetic ODM TV manufacturing dataset containing zero "
    "confidential corporate records."
)

# Read-only cache of loaded raw bundles keyed by resolved paths, mtimes, and loader config
_BUNDLE_CACHE: dict[tuple[Any, ...], ODMDataBundle] = {}


def _path_mtime_sig(path: str | Path | None) -> tuple[str, float]:
    if path is None:
        return ("", 0.0)
    p = Path(path).resolve()
    if not p.exists():
        return (str(p), 0.0)
    if p.is_file():
        return (str(p), p.stat().st_mtime)
    mtimes = [child.stat().st_mtime for child in p.iterdir() if child.is_file()]
    return (str(p), max(mtimes) if mtimes else p.stat().st_mtime)


def _load_bundle_cached(
    data_dir: str | Path = "data_2",
    *,
    context_path: str | Path | None = None,
    orders_path: str | Path | None = None,
    production_path: str | Path | None = None,
    materials_path: str | Path | None = None,
    economic_changeover_cost_usd: float | None = None,
    changeover_cost_preset: str | None = None,
    enforce_full_shipments: bool = True,
    partial_delivery_policy: str = "strict_shipment",
) -> ODMDataBundle:
    """Load an ODMDataBundle and return a fresh isolated copy so callers never mutate cache."""
    key = (
        _path_mtime_sig(data_dir),
        _path_mtime_sig(context_path),
        _path_mtime_sig(orders_path),
        _path_mtime_sig(production_path),
        _path_mtime_sig(materials_path),
        None if economic_changeover_cost_usd is None else round(float(economic_changeover_cost_usd), 4),
        changeover_cost_preset,
        bool(enforce_full_shipments),
        str(partial_delivery_policy),
    )
    if key not in _BUNDLE_CACHE:
        _BUNDLE_CACHE[key] = load_odm_bundle(
            data_dir,
            context_path=context_path,
            orders_path=orders_path,
            production_path=production_path,
            materials_path=materials_path,
            economic_changeover_cost_usd=economic_changeover_cost_usd,
            changeover_cost_preset=changeover_cost_preset,
            enforce_full_shipments=enforce_full_shipments,
            partial_delivery_policy=partial_delivery_policy,
        )
    cached = _BUNDLE_CACHE[key]
    return ODMDataBundle(
        items=cached.items.copy(),
        bom=cached.bom.copy(),
        lines=cached.lines.copy(),
        orders=cached.orders.copy(),
        po_arrivals=cached.po_arrivals.copy(),
        supplier_history=cached.supplier_history.copy(),
        source_format=cached.source_format,
        planning_start_date=cached.planning_start_date,
        horizon_days=cached.horizon_days,
        customers=cached.customers.copy() if cached.customers is not None else None,
        shipments=cached.shipments.copy() if cached.shipments is not None else None,
        line_calendar=cached.line_calendar.copy() if cached.line_calendar is not None else None,
        production_plan=cached.production_plan.copy() if cached.production_plan is not None else None,
        material_plan_updates=(
            cached.material_plan_updates.copy()
            if cached.material_plan_updates is not None
            else None
        ),
        changeover_cost_table=(
            cached.changeover_cost_table.copy()
            if cached.changeover_cost_table is not None
            else None
        ),
        cost_parameters=copy.deepcopy(cached.cost_parameters),
        partial_delivery_policy=cached.partial_delivery_policy,
    )


def _day_to_iso(planning_start_date: str | None, day_idx: int) -> str | None:
    if not planning_start_date:
        return None
    base = date.fromisoformat(planning_start_date)
    return (base + timedelta(days=int(day_idx))).isoformat()


def _to_json_safe(obj: Any) -> Any:
    """Recursively convert pandas/numpy scalars and NaNs into native JSON-serializable types."""
    if isinstance(obj, dict):
        return {str(k): _to_json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_to_json_safe(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        val = float(obj)
        return None if (np.isnan(val) or np.isinf(val)) else round(val, 4)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, pd.Timestamp):
        return obj.strftime("%Y-%m-%d")
    if pd.isna(obj):
        return None
    return obj


def _resolve_delay_overrides(
    po_df: pd.DataFrame,
    delay_overrides: dict[str, int] | None,
    current_day: int,
) -> dict[str, int]:
    """Resolve user delay overrides keyed by either ``po_id`` or ``item_id`` into a PO delay map."""
    if not delay_overrides:
        return {}

    po_ids = set(po_df["po_id"].astype(str).tolist())
    item_ids = set(po_df["item_id"].astype(str).tolist())
    resolved: dict[str, int] = {}

    for key, extra_days in delay_overrides.items():
        k_str = str(key).strip()
        d_val = int(extra_days)
        if d_val == 0:
            continue
        if k_str in po_ids:
            resolved[k_str] = resolved.get(k_str, 0) + d_val
        elif k_str in item_ids:
            sub_map = build_item_disruption_map(
                po_df, target_item_id=k_str, extra_delay_days=d_val, t0=current_day
            )
            for pid, p_delay in sub_map.items():
                resolved[pid] = resolved.get(pid, 0) + p_delay
    return resolved


def _apply_order_overrides(
    orders_df: pd.DataFrame,
    weight_overrides: dict[str, float | dict[str, Any]] | None,
    deadline_extensions: dict[str, int] | None,
    strict_locks: set[str] | list[str] | dict[str, bool] | None = None,
) -> tuple[pd.DataFrame, dict[str, float], dict[str, int], dict[str, bool]]:
    """Apply non-mutating priority weight multipliers, strict locks, and deadline extensions."""
    return apply_negotiation_overrides(
        orders_df=orders_df,
        weight_overrides=weight_overrides,
        deadline_extensions=deadline_extensions,
        strict_locks=strict_locks,
    )


def _run_sap_static_baseline_preview(
    bundle: ODMDataBundle,
    po_predictions: pd.DataFrame | None,
    arrival_mode: str,
    t0: int,
    horizon_days: int,
    disruption_delays: dict[str, int],
) -> ScheduleResult:
    """Delegate to canonical ``run_sap_static_baseline()`` in ``src/solver/baselines.py``."""
    return run_sap_static_baseline(
        bundle=bundle,
        po_predictions=po_predictions,
        arrival_mode=arrival_mode,  # type: ignore[arg-type]
        t0=t0,
        horizon_days=horizon_days,
        disruption_delays=disruption_delays,
        simulate_realized_delays=True,
    )


def _compute_line_changeover_metrics(
    schedule_df: pd.DataFrame,
    bundle: ODMDataBundle,
) -> tuple[float, int, set[tuple[str, int, str]]]:
    """Compute exact monetary changeover cost (USD) and flag changeover blocks per (line, day, item)."""
    if schedule_df.empty:
        return 0.0, 0, set()

    chg_cost_map: dict[str, float] = {}
    for r in bundle.lines.itertuples(index=False):
        lid = str(r.line_id)
        cost_val = float(
            getattr(r, "changeover_cost", getattr(r, "cost_per_changeover_usd", DEFAULT_CHANGEOVER_COST_USD))
        )
        chg_cost_map[lid] = cost_val

    total_chg_cost = 0.0
    total_switches = 0
    changeover_blocks: set[tuple[str, int, str]] = set()

    for line_id, l_grp in schedule_df.groupby("line_id"):
        lid = str(line_id)
        cost_per_sw = chg_cost_map.get(lid, DEFAULT_CHANGEOVER_COST_USD)
        prev_items: set[str] = set()
        for day_val in sorted(l_grp["day"].astype(int).unique()):
            d_items = sorted(
                l_grp[l_grp["day"] == day_val]["item_id"].astype(str).unique().tolist()
            )
            curr_set = set(d_items)
            # Intra-day switches: any model beyond the first on the same line/day
            intra_sw = max(0, len(d_items) - 1)
            # Inter-day switches: models started today not active on previous active day
            inter_sw = len(curr_set - prev_items) if prev_items else 0
            day_switches = intra_sw + inter_sw
            total_switches += day_switches
            total_chg_cost += day_switches * cost_per_sw

            if intra_sw > 0:
                for itm in d_items[1:]:
                    changeover_blocks.add((lid, day_val, itm))
            if prev_items:
                for itm in curr_set - prev_items:
                    changeover_blocks.add((lid, day_val, itm))
            prev_items = curr_set

    return round(total_chg_cost, 2), int(total_switches), changeover_blocks


def _build_cost_summary(
    report: EvaluationReport,
    bundle: ODMDataBundle,
    sap_total_cost: float | None = None,
) -> dict[str, Any]:
    """Assemble standardized monetary cost summary directly from ``evaluator.py`` KPIs."""
    ks = report.kpi_summary
    chg_cost_usd = round(float(ks["Changeover_Cost_USD"]), 2)
    late_pen_usd = round(float(ks["SLA_Penalty_Cost_USD"]), 2)
    holding_usd = round(float(ks["Holding_Cost_USD"]), 2)
    total_cost = round(float(ks["Total_Disruption_Cost_USD"]), 2)
    chg_events = int(ks["Total_Changeovers"])

    saved_vs_sap = round(sap_total_cost - total_cost, 2) if sap_total_cost is not None else 0.0
    saved_pct = (
        round(100.0 * saved_vs_sap / sap_total_cost, 2)
        if (sap_total_cost is not None and sap_total_cost > 0)
        else 0.0
    )

    return {
        "currency": "USD",
        "total_cost": total_cost,
        "changeover_cost_total": chg_cost_usd,
        "late_penalty_cost_total": late_pen_usd,
        "holding_cost_total": holding_usd,
        "total_changeovers": chg_events,
        "changeover_events_priced": chg_events,
        "economic_changeover_cost_per_switch_usd": (
            round(float(bundle.lines["changeover_cost"].mean()), 2)
            if not bundle.lines.empty
            else DEFAULT_CHANGEOVER_COST_USD
        ),
        "overall_otd_pct": float(ks["OTD_Pct"]),
        "shipment_otd_pct": float(ks.get("Shipment_OTD_Pct", ks["OTD_Pct"])),
        "on_time_shipments": int(ks.get("On_Time_Shipments", 0)),
        "total_shipments": int(ks.get("Total_Shipments", 0)),
        "cost_saved_vs_sap_static": saved_vs_sap,
        "cost_saved_pct_vs_sap_static": saved_pct,
    }


def _estimate_projected_completion_days(
    schedule_df: pd.DataFrame,
    bundle: ODMDataBundle,
    horizon_days: int,
) -> dict[str, int | None]:
    """Estimate projected completion day per order by tracing cumulative FG good output in EDF order."""
    oh_map = bundle.items.set_index("item_id")["on_hand"].fillna(0).astype(int).to_dict()
    good_by_fg_day: dict[str, dict[int, int]] = {}
    if not schedule_df.empty:
        fg_sched = schedule_df[schedule_df["stage"] == "FG"]
        for r in fg_sched.itertuples(index=False):
            fg = str(r.item_id)
            d = int(r.day)
            good_by_fg_day.setdefault(fg, {})[d] = good_by_fg_day.get(fg, {}).get(d, 0) + int(r.good_qty)

    sorted_orders = bundle.orders.sort_values(
        by=["due_day", "priority_weight", "order_id"],
        ascending=[True, False, True],
    )
    cum_claimed: dict[str, int] = {}
    completion_map: dict[str, int | None] = {}

    for r in sorted_orders.itertuples(index=False):
        oid = str(r.order_id)
        fg = str(r.fg_id)
        need_cum = cum_claimed.get(fg, 0) + int(r.qty)
        cum_claimed[fg] = need_cum

        running = oh_map.get(fg, 0)
        if running >= need_cum:
            completion_map[oid] = 0
            continue

        day_map = good_by_fg_day.get(fg, {})
        found_day: int | None = None
        for d in range(horizon_days):
            running += day_map.get(d, 0)
            if running >= need_cum:
                found_day = d
                break
        completion_map[oid] = found_day

    return completion_map


def _build_shipment_status_list(
    report: EvaluationReport,
    bundle: ODMDataBundle,
) -> list[dict[str, Any]]:
    """Build per-``shipment_id`` delivery records enforcing ``partial_allowed = 0`` full-shipment OTD."""
    if report.shipment_fulfillment_df is None or report.shipment_fulfillment_df.empty:
        return []

    ship_status_list: list[dict[str, Any]] = []
    for r in report.shipment_fulfillment_df.itertuples(index=False):
        raw_due = int(r.raw_delivery_due_day)
        eff_due = int(r.effective_assembly_due_day)
        proj_day = int(r.projected_completion_day) if pd.notna(r.projected_completion_day) else None
        ship_status_list.append(
            {
                "shipment_id": str(r.shipment_id),
                "order_id": str(r.order_id),
                "customer_id": str(r.customer_id),
                "customer_tier": str(r.customer_tier),
                "fg_id": str(r.fg_id),
                "ship_qty": int(r.ship_qty),
                "raw_delivery_due_day": raw_due,
                "raw_delivery_due_date": _day_to_iso(bundle.planning_start_date, raw_due),
                "testing_lead_days": int(r.testing_lead_days),
                "customs_lead_days": int(r.customs_lead_days),
                "effective_assembly_due_day": eff_due,
                "effective_assembly_due_date": _day_to_iso(bundle.planning_start_date, eff_due),
                "projected_completion_day": proj_day,
                "projected_completion_date": (
                    _day_to_iso(bundle.planning_start_date, proj_day)
                    if proj_day is not None
                    else None
                ),
                "partial_allowed": bool(r.partial_allowed),
                "delivered_on_time": bool(r.delivered_on_time),
                "on_time_qty": int(r.on_time_units),
                "shortfall_qty": int(r.late_or_unfilled_units),
                "horizon_filled_qty": int(r.horizon_filled_units),
                "days_late": int(r.days_late),
                "fill_rate_pct": float(r.fill_rate_pct),
                "contract_penalty": round(float(r.sla_penalty_cost), 2),
            }
        )
    return ship_status_list


def _build_order_status_list(
    report: EvaluationReport,
    bundle: ODMDataBundle,
    applied_weights: dict[str, float],
    applied_extensions: dict[str, int],
    applied_locks: dict[str, bool],
    negotiation_candidates: list[dict[str, Any]],
    horizon_days: int,
) -> list[dict[str, Any]]:
    """Build per-order status records rolled up from ``shipment_id`` results with negotiation advice."""
    orders_meta = bundle.orders.set_index("order_id")
    fallback_completion_map = _estimate_projected_completion_days(
        report.executed_schedule_df, bundle, horizon_days
    )
    ship_comp_by_oid: dict[str, int | None] = {}
    if report.shipment_fulfillment_df is not None and not report.shipment_fulfillment_df.empty:
        for oid_k, s_grp in report.shipment_fulfillment_df.groupby("order_id"):
            if s_grp["projected_completion_day"].isna().any():
                ship_comp_by_oid[str(oid_k)] = None
            else:
                ship_comp_by_oid[str(oid_k)] = int(s_grp["projected_completion_day"].max())

    cand_by_oid = {str(c["order_id"]): c for c in negotiation_candidates}

    order_status_list: list[dict[str, Any]] = []
    for r in report.order_fulfillment_df.itertuples(index=False):
        oid = str(r.order_id)
        meta = orders_meta.loc[oid]
        test_days = int(meta.get("testing_lead_days", 0))
        customs_days = int(meta.get("customs_lead_days", 0))
        raw_due = int(meta.get("etd_day", r.due_day))
        eff_due = int(meta.get("ready_by_day", max(0, raw_due - test_days - customs_days)))
        is_neg = bool(meta.get("is_deadline_negotiable", True))
        is_locked = bool(applied_locks.get(oid, bool(meta.get("strict_deadline_lock", False))))
        max_ext = int(meta.get("max_extension_days", 3))
        shortfall = int(r.late_or_unfilled_units)
        pen_cost = round(float(r.sla_penalty_cost), 2)
        proj_day = ship_comp_by_oid.get(oid, fallback_completion_map.get(oid))

        if oid in cand_by_oid:
            cand = cand_by_oid[oid]
            rec_text = (
                f"Negotiate +{cand['suggested_extension_days']}d deadline extension "
                f"(projected cost saving ${cand['projected_cost_saving']:,.2f})"
            )
        elif is_locked:
            rec_text = "Strict contractual deadline locked (priority boosted)"
        elif shortfall > 0 and is_neg and max_ext > 0:
            rec_text = (
                f"Negotiation candidate (shortfall {shortfall:,} units, penalty ${pen_cost:,.2f})"
            )
        elif shortfall > 0:
            rec_text = "Strict contractual deadline (consider priority weight override)"
        else:
            rec_text = "On track — no negotiation required"

        order_status_list.append(
            {
                "order_id": oid,
                "customer_id": str(r.customer_id),
                "customer_tier": str(r.customer_tier),
                "customer_segment": str(meta.get("customer_segment", "MEDIUM")),
                "fg_id": str(r.fg_id),
                "qty": int(r.qty),
                "raw_delivery_due_day": raw_due,
                "raw_delivery_due_date": _day_to_iso(bundle.planning_start_date, raw_due),
                "testing_lead_days": test_days,
                "customs_lead_days": customs_days,
                "effective_assembly_due_day": eff_due,
                "effective_assembly_due_date": _day_to_iso(bundle.planning_start_date, eff_due),
                "extension_days": int(applied_extensions.get(oid, 0)),
                "weight_multiplier": float(applied_weights.get(oid, 1.0)),
                "strict_deadline_lock": is_locked,
                "is_deadline_negotiable": is_neg,
                "max_extension_days": max_ext,
                "partial_allowed": bool(meta.get("partial_allowed", True)),
                "shipments_total": int(getattr(r, "shipments_total", 1)),
                "shipments_on_time": int(getattr(r, "shipments_on_time", 1 if shortfall == 0 else 0)),
                "max_days_late": int(getattr(r, "max_days_late", 0)),
                "projected_completion_day": proj_day,
                "projected_completion_date": (
                    _day_to_iso(bundle.planning_start_date, proj_day)
                    if proj_day is not None
                    else None
                ),
                "on_time_qty": int(r.on_time_units),
                "shortfall_qty": shortfall,
                "horizon_filled_qty": int(r.horizon_filled_units),
                "fill_rate_pct": float(r.fill_rate_pct),
                "contract_penalty": pen_cost,
                "negotiation_recommendation": rec_text,
            }
        )

    return order_status_list


def get_daily_summary(
    data_dir: str | Path = "data_2",
    current_day: int = 0,
    *,
    context_path: str | Path | None = None,
    orders_path: str | Path | None = None,
    production_path: str | Path | None = None,
    materials_path: str | Path | None = None,
    economic_changeover_cost_usd: float | None = None,
    changeover_cost_preset: str | None = None,
    enforce_full_shipments: bool = True,
    partial_delivery_policy: str = "strict_shipment",
) -> dict[str, Any]:
    """Return a fast JSON-serializable daily overview for Web App Dashboard / Intake Console."""
    bundle = _load_bundle_cached(
        data_dir,
        context_path=context_path,
        orders_path=orders_path,
        production_path=production_path,
        materials_path=materials_path,
        economic_changeover_cost_usd=economic_changeover_cost_usd,
        changeover_cost_preset=changeover_cost_preset,
        enforce_full_shipments=enforce_full_shipments,
        partial_delivery_policy=partial_delivery_policy,
    )
    po_df, active_alerts = apply_observed_material_updates(
        bundle.po_arrivals, bundle.material_plan_updates, current_day=current_day
    )
    orders_df = bundle.orders
    lines_df = bundle.lines
    ship_df, _ = build_effective_shipments_table(bundle)

    payload = {
        "contract_version": CONTRACT_VERSION,
        "data_dir": str(data_dir),
        "source_format": bundle.source_format,
        "planning_start_date": bundle.planning_start_date,
        "current_day": int(current_day),
        "current_date": _day_to_iso(bundle.planning_start_date, current_day),
        "horizon_days": int(bundle.horizon_days or (int(orders_df["due_day"].max()) + 1)),
        "counts": {
            "orders": int(len(orders_df)),
            "shipments": int(len(ship_df)),
            "total_order_units": int(orders_df["qty"].sum()),
            "customers": int(orders_df["customer_id"].nunique()),
            "fg_skus": int((bundle.items["type"] == "FG").sum()),
            "sf_skus": int((bundle.items["type"] == "SF").sum()),
            "rm_skus": int((bundle.items["type"] == "RM").sum()),
            "lines": int(len(lines_df)),
            "inbound_pos": int(len(po_df)),
            "production_plan_rows": (
                int(len(bundle.production_plan)) if bundle.production_plan is not None else 0
            ),
            "active_delay_alerts": int(len(active_alerts)),
        },
        "lines": [
            {
                "line_id": str(r.line_id),
                "stage": str(r.stage),
                "capacity_per_day": int(r.capacity_per_day),
                "changeover_min": int(getattr(r, "changeover_min", 40)),
                "changeover_cost_usd": float(getattr(r, "changeover_cost", DEFAULT_CHANGEOVER_COST_USD)),
                "direct_labor_changeover_cost_usd": float(
                    getattr(
                        r,
                        "direct_labor_changeover_cost_usd",
                        getattr(r, "changeover_cost", DEFAULT_CHANGEOVER_COST_USD),
                    )
                ),
            }
            for r in lines_df.itertuples(index=False)
        ],
        "active_delay_alerts": active_alerts,
        "synthetic_data_disclosure": SYNTHETIC_DATA_DISCLOSURE,
    }
    return _to_json_safe(payload)


def run_daily_reschedule(
    data_dir: str | Path = "data_2",
    current_day: int = 0,
    delay_overrides: dict[str, int] | None = None,
    weight_overrides: dict[str, float | dict[str, Any]] | None = None,
    deadline_extensions: dict[str, int] | None = None,
    *,
    context_path: str | Path | None = None,
    orders_path: str | Path | None = None,
    production_path: str | Path | None = None,
    materials_path: str | Path | None = None,
    economic_changeover_cost_usd: float | None = None,
    enforce_full_shipments: bool = True,
    changeover_cost_preset: str | None = None,
    partial_delivery_policy: str = "strict_shipment",
    strict_locks: set[str] | list[str] | dict[str, bool] | None = None,
    selected_option: str = "Option B",
    horizon_days: int | None = None,
    max_time_in_seconds: float = 2.0,
    use_ml_predictor: bool = False,
    lot_size: int | None = None,
    run_negotiation_counterfactuals: bool = True,
) -> dict[str, Any]:
    """Stateless daily rescheduling entrypoint returning the canonical v2.0 JSON contract.

    Parameters
    ----------
    data_dir:
        Path to either ``data_2/`` (4 official Excel workbooks) or CSV directory (``data/odm_tv_v1``).
    current_day:
        Rescheduling epoch day index ``t0 >= 0`` relative to ``planning_start_date``.
    delay_overrides:
        Optional manual/simulated delay additions keyed by ``po_id`` or ``item_id`` (in days).
    weight_overrides:
        Optional priority weight multipliers keyed by ``order_id`` or ``customer_id``.
    deadline_extensions:
        Optional negotiated deadline extensions (``+k`` days) keyed by ``order_id`` or ``customer_id``.
    selected_option:
        Primary scenario to populate ``schedules``, ``cost_summary``, and ``order_status``
        (``"Option A"``, ``"Option B"``, or ``"Option C"``).
    horizon_days:
        Optional horizon override; defaults to dataset horizon.
    max_time_in_seconds:
        Total interactive solve budget target across options (capped <= 15.0s).
    use_ml_predictor:
        If True and ``supplier_history`` is non-empty, runs ``QuantileDelayPredictor`` for P50/P80/P90.
    """
    wall_start = time.perf_counter()

    if selected_option not in SCENARIO_PRESETS:
        raise ValueError(
            f"Unknown selected_option='{selected_option}'. Expected one of {list(SCENARIO_PRESETS.keys())}."
        )

    bundle = _load_bundle_cached(
        data_dir,
        context_path=context_path,
        orders_path=orders_path,
        production_path=production_path,
        materials_path=materials_path,
        economic_changeover_cost_usd=economic_changeover_cost_usd,
        changeover_cost_preset=changeover_cost_preset,
        enforce_full_shipments=enforce_full_shipments,
        partial_delivery_policy=partial_delivery_policy,
    )
    t0 = max(0, int(current_day))

    # 1. Apply exogenous daily material_plan_updates observed up to current_day
    po_updated, active_alerts = apply_observed_material_updates(
        bundle.po_arrivals, bundle.material_plan_updates, current_day=t0
    )
    bundle.po_arrivals = po_updated

    # 2. Apply order/shipment negotiation extensions, strict contractual locks & priority weight overrides
    orders_no_ext, _, _, _ = _apply_order_overrides(
        bundle.orders, weight_overrides, None, strict_locks=strict_locks
    )
    ships_no_ext, _, _, _ = apply_shipment_overrides(
        bundle.shipments, weight_overrides, None, strict_locks=strict_locks
    )
    orders_updated, applied_weights, applied_extensions, applied_locks = _apply_order_overrides(
        bundle.orders, weight_overrides, deadline_extensions, strict_locks=strict_locks
    )
    ships_updated, ship_weights, ship_extensions, ship_locks = apply_shipment_overrides(
        bundle.shipments, weight_overrides, deadline_extensions, strict_locks=strict_locks
    )
    applied_weights.update({k: v for k, v in ship_weights.items() if k not in applied_weights})
    applied_extensions.update({k: v for k, v in ship_extensions.items() if k not in applied_extensions})
    applied_locks.update({k: v for k, v in ship_locks.items() if k not in applied_locks})

    bundle.orders = orders_updated
    bundle.shipments = ships_updated
    bundle_strict_no_ext = _clone_bundle_with_orders(bundle, orders_no_ext, shipments_df=ships_no_ext)

    # 3. Resolve interactive delay overrides (PO-level or material-level)
    resolved_delays = _resolve_delay_overrides(bundle.po_arrivals, delay_overrides, current_day=t0)
    if resolved_delays:
        po_lookup = bundle.po_arrivals.set_index("po_id")
        for pid, extra_d in resolved_delays.items():
            mat_id = str(po_lookup.loc[pid, "item_id"]) if pid in po_lookup.index else "UNKNOWN"
            active_alerts.append(
                {
                    "po_id": pid,
                    "material_id": mat_id,
                    "reported_delay_days": int(extra_d),
                    "delay_reason": "Interactive Planner Override",
                    "channel": "Web Console",
                    "update_day": t0,
                    "update_date": _day_to_iso(bundle.planning_start_date, t0),
                }
            )

    # 4. Determine planning horizon
    max_due = int(bundle.orders["due_day"].max()) if not bundle.orders.empty else 14
    if bundle.shipments is not None and not bundle.shipments.empty and "etd_day" in bundle.shipments.columns:
        max_due = max(max_due, int(bundle.shipments["etd_day"].max()))
    H = int(horizon_days) if horizon_days is not None else int(bundle.horizon_days or (max_due + 1))
    H = max(H, max_due + 1)

    # 5. Optional auxiliary ML arrival-quantile predictions (v0.1 compatibility)
    po_predictions: pd.DataFrame | None = None
    default_arrival_mode = "planned"
    if use_ml_predictor and not bundle.supplier_history.empty:
        predictor = QuantileDelayPredictor(random_state=2027)
        po_predictions = predictor.fit_and_predict(
            bundle.supplier_history, bundle.po_arrivals
        ).po_predictions
        default_arrival_mode = "p80"

    # 6. Run Original SAP Production Plan baseline + campaign-batched shipment EDF warm-start for CP-SAT
    eff_lot_size = select_auto_lot_size(bundle, lot_size=lot_size, horizon_days=H)

    def _build_warm_start(target_bundle: ODMDataBundle) -> pd.DataFrame:
        ws_ships, _ = build_effective_shipments_table(target_bundle)
        ws_ships["_past_due"] = (ws_ships["eff_due_day"] < t0).astype(int)
        ws_ships = (
            ws_ships.sort_values(
                by=["_past_due", "eff_due_day", "late_penalty_per_unit", "priority_weight", "shipment_id"],
                ascending=[True, True, False, False, True],
            )
            .drop(columns=["_past_due"])
            .reset_index(drop=True)
        )
        return _run_greedy_two_stage_dispatcher(
            bundle=target_bundle,
            sorted_orders=ws_ships,
            scenario_name="EDF Warm-Start",
            short_code="WarmStart",
            po_predictions=po_predictions,
            arrival_mode=default_arrival_mode,  # type: ignore[arg-type]
            t0=t0,
            horizon_days=H,
            disruption_delays=resolved_delays,
            use_effective_due=True,
            lot_size=eff_lot_size,
            separate_late_pass=(H > 35),
            prefer_campaign_batching=True,
        ).schedule_df

    warm_start_df = _build_warm_start(bundle)
    warm_start_no_ext_df = _build_warm_start(bundle_strict_no_ext) if applied_extensions else warm_start_df

    # 7. Solve Option A, Option B, Option C concurrently (CP-SAT releases GIL in C++)
    option_time_cap = min(max(float(max_time_in_seconds), 1.5 if H > 40 else 0.5), 10.0)
    if H > 40 and option_time_cap < 2.2:
        option_time_cap = 2.2

    def _solve_one(opt_key: str) -> tuple[str, ScheduleResult]:
        base_preset: ScenarioWeights = SCENARIO_PRESETS[opt_key]
        eff_weights = (
            base_preset
            if po_predictions is not None
            else replace(base_preset, arrival_mode="planned")
        )
        # Option A enforces zero deadline extension when extensions were requested for Option B/C
        use_no_ext = bool(
            applied_extensions
            and not base_preset.allow_deadline_extensions
            and selected_option != opt_key
        )
        opt_bundle = bundle_strict_no_ext if use_no_ext else bundle
        opt_ws = warm_start_no_ext_df if use_no_ext else warm_start_df
        res = solve_cpsat_schedule(
            bundle=opt_bundle,
            po_predictions=po_predictions,
            weights=eff_weights,
            t0=t0,
            horizon_days=H,
            baseline_schedule_df=None,
            disruption_delays=resolved_delays,
            max_time_in_seconds=option_time_cap,
            num_workers=2,
            warm_start_schedule_df=opt_ws,
            lot_size=eff_lot_size,
            relative_gap_limit=0.01,
            use_ml_risk_buffer=use_ml_predictor,
        )
        return opt_key, res

    sap_res = _run_sap_static_baseline_preview(
        bundle=bundle,
        po_predictions=po_predictions,
        arrival_mode=default_arrival_mode,
        t0=t0,
        horizon_days=H,
        disruption_delays=resolved_delays,
    )
    fcfs_res = run_fcfs_baseline(
        bundle=bundle,
        po_predictions=po_predictions,
        arrival_mode=default_arrival_mode,
        t0=t0,
        horizon_days=H,
        disruption_delays=resolved_delays,
    )

    option_results: dict[str, ScheduleResult] = {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        for opt_key, res in pool.map(_solve_one, ("Option A", "Option B", "Option C")):
            option_results[opt_key] = res

    # 8. Evaluate baselines & all 3 CP-SAT trade-off options on realized PO arrivals
    realized_po = compute_effective_po_arrivals(
        po_df=po_predictions if po_predictions is not None else bundle.po_arrivals,
        arrival_mode=default_arrival_mode,  # type: ignore[arg-type]
        t0=t0,
        disruption_delays=resolved_delays,
        use_ml_risk_buffer=use_ml_predictor,
    )

    sap_eval = evaluate_schedule(sap_res, bundle, realized_po_df=realized_po)
    sap_total_cost = float(sap_eval.kpi_summary["Total_Disruption_Cost_USD"])
    sap_cost_summary = _build_cost_summary(sap_eval, bundle, sap_total_cost=None)
    fcfs_eval = evaluate_schedule(
        fcfs_res, bundle, realized_po_df=realized_po, sap_total_cost_usd=sap_total_cost
    )

    option_evals: dict[str, EvaluationReport] = {}
    option_costs: dict[str, dict[str, Any]] = {}
    for key in ("Option A", "Option B", "Option C"):
        use_no_ext = bool(
            applied_extensions
            and not SCENARIO_PRESETS[key].allow_deadline_extensions
            and selected_option != key
        )
        opt_bundle = bundle_strict_no_ext if use_no_ext else bundle
        rep = evaluate_schedule(
            option_results[key],
            opt_bundle,
            realized_po_df=realized_po,
            baseline_schedule_df=sap_res.schedule_df,
            sap_total_cost_usd=sap_total_cost,
        )
        option_evals[key] = rep
        option_costs[key] = _build_cost_summary(rep, opt_bundle, sap_total_cost=sap_total_cost)

    sel_result = option_results[selected_option]
    sel_eval = option_evals[selected_option]
    sel_cost = option_costs[selected_option]

    # 9. Build schedule block list with size_inch & changeover flags
    size_map = bundle.items.set_index("item_id")["size_inch"].fillna(0).astype(int).to_dict()
    chg_cost_map = dict(
        zip(
            bundle.lines["line_id"].astype(str),
            bundle.lines["changeover_cost"].astype(float),
        )
    )
    _, _, changeover_blocks = _compute_line_changeover_metrics(sel_eval.executed_schedule_df, bundle)

    schedules_list: list[dict[str, Any]] = []
    for r in sel_eval.executed_schedule_df.itertuples(index=False):
        lid = str(r.line_id)
        d_val = int(r.day)
        iid = str(r.item_id)
        is_chg = (lid, d_val, iid) in changeover_blocks
        schedules_list.append(
            {
                "line_id": lid,
                "stage": str(r.stage),
                "day": d_val,
                "date": _day_to_iso(bundle.planning_start_date, d_val),
                "item_id": iid,
                "size_inch": int(size_map.get(iid, 0)),
                "start_qty": int(r.start_qty),
                "good_qty": int(r.good_qty),
                "is_changeover": is_chg,
                "changeover_cost_usd": round(chg_cost_map.get(lid, 0.0), 2) if is_chg else 0.0,
            }
        )

    # 10. Solver-verified client deadline negotiation recommendations & per-order status
    sel_preset = SCENARIO_PRESETS[selected_option]
    sel_weights = (
        sel_preset if po_predictions is not None else replace(sel_preset, arrival_mode="planned")
    )
    cf_time_cap = 1.6 if H > 40 else 0.8
    negotiation_candidates = recommend_deadline_negotiations(
        bundle=bundle,
        base_result=sel_result,
        base_report=sel_eval,
        po_predictions=po_predictions,
        weights=sel_weights,
        t0=t0,
        horizon_days=H,
        disruption_delays=resolved_delays,
        top_k=3,
        candidate_extensions=(1, 2, 3),
        max_eval_time_sec=cf_time_cap,
        run_counterfactuals=run_negotiation_counterfactuals,
        use_ml_risk_buffer=use_ml_predictor,
    )
    order_status_list = _build_order_status_list(
        report=sel_eval,
        bundle=bundle,
        applied_weights=applied_weights,
        applied_extensions=applied_extensions,
        applied_locks=applied_locks,
        negotiation_candidates=negotiation_candidates,
        horizon_days=H,
    )
    shipment_status_list = _build_shipment_status_list(
        report=sel_eval,
        bundle=bundle,
    )

    # 11. Trade-off options dictionary & SAP baseline comparison list
    tradeoff_options_dict: dict[str, dict[str, Any]] = {}
    for key in ("Option A", "Option B", "Option C"):
        res_k = option_results[key]
        rep_k = option_evals[key]
        tradeoff_options_dict[key] = {
            "scenario_name": res_k.scenario_name,
            "short_code": res_k.short_code,
            "status": res_k.status,
            "arrival_mode": res_k.arrival_mode,
            "runtime_sec": res_k.runtime_sec,
            "lot_size": res_k.lot_size,
            "capacity_mode": res_k.capacity_mode,
            "cost_summary": option_costs[key],
            "kpis": dict(rep_k.kpi_summary),
        }

    comparison_reports = [sap_eval, fcfs_eval, option_evals["Option A"], option_evals["Option B"], option_evals["Option C"]]
    comparison_results = [sap_res, fcfs_res, option_results["Option A"], option_results["Option B"], option_results["Option C"]]
    comparison_costs = [
        sap_cost_summary,
        _build_cost_summary(fcfs_eval, bundle, sap_total_cost=sap_total_cost),
        option_costs["Option A"],
        option_costs["Option B"],
        option_costs["Option C"],
    ]

    sap_baseline_comparison: list[dict[str, Any]] = []
    for res_item, rep_item, cost_item in zip(comparison_results, comparison_reports, comparison_costs):
        ks = rep_item.kpi_summary
        sap_baseline_comparison.append(
            {
                "method": str(ks["Scenario"]),
                "short_code": str(ks["Short_Code"]),
                "status": str(res_item.status),
                "overall_otd_pct": float(ks["OTD_Pct"]),
                "shipment_otd_pct": float(ks.get("Shipment_OTD_Pct", ks["OTD_Pct"])),
                "on_time_shipments": int(ks.get("On_Time_Shipments", 0)),
                "total_shipments": int(ks.get("Total_Shipments", 0)),
                "vip_otd_pct": float(ks["VIP_OTD_Pct"]),
                "std_otd_pct": float(ks["STD_OTD_Pct"]),
                "eco_otd_pct": float(ks["ECO_OTD_Pct"]),
                "total_cost_usd": float(cost_item["total_cost"]),
                "changeover_cost_usd": float(cost_item["changeover_cost_total"]),
                "late_penalty_cost_usd": float(cost_item["late_penalty_cost_total"]),
                "holding_cost_usd": float(cost_item["holding_cost_total"]),
                "total_changeovers": int(ks["Total_Changeovers"]),
                "schedule_stability_pct": float(ks["Schedule_Stability_Pct"]),
                "solver_runtime_sec": float(ks["Solver_Runtime_Sec"]),
            }
        )

    # 12. Deterministic offline order-swap detection & v2 narrative/bullets
    swap_analysis = detect_order_swaps(
        ai_schedule_df=sel_eval.executed_schedule_df,
        sap_schedule_df=sap_eval.executed_schedule_df,
        bundle=bundle,
        active_delay_alerts=active_alerts,
        t0=t0,
    )
    disruption_summary = (
        f"{len(active_alerts)} active material delay alert(s) observed at Day {t0}"
        if active_alerts
        else f"Nominal daily planning run at Day {t0} (no active material delay alerts)"
    )
    comp_df = build_comparison_table(comparison_reports)
    explanation_md = generate_tradeoff_narrative(
        comp_df,
        disruption_context=disruption_summary,
        baseline_code="SAP Static",
        selected_option=selected_option,
        active_delay_alerts=active_alerts,
        swap_analysis=swap_analysis,
        negotiation_candidates=negotiation_candidates,
    )
    explanation_bullets = generate_v2_explanation_bullets(
        comp_df,
        selected_option=selected_option,
        baseline_code="SAP Static",
        disruption_context=disruption_summary,
        active_delay_alerts=active_alerts,
        swap_analysis=swap_analysis,
        negotiation_candidates=negotiation_candidates,
        escape_dollar=False,
    )

    total_wall = round(time.perf_counter() - wall_start, 3)

    has_prod_plan = bundle.production_plan is not None and not bundle.production_plan.empty
    avg_econ_chg = (
        round(float(bundle.lines["changeover_cost"].mean()), 2)
        if not bundle.lines.empty
        else DEFAULT_CHANGEOVER_COST_USD
    )

    response = {
        "contract_version": CONTRACT_VERSION,
        "metadata": {
            "data_dir": str(data_dir),
            "source_format": bundle.source_format,
            "baseline_plan_source": (
                "original_sap_production_plan" if has_prod_plan else "orders_deadline_volume"
            ),
            "economic_changeover_cost_usd": avg_econ_chg,
            "full_shipment_delivery_enforced": bool(enforce_full_shipments),
            "planning_start_date": bundle.planning_start_date,
            "current_day": t0,
            "current_date": _day_to_iso(bundle.planning_start_date, t0),
            "horizon_days": H,
            "selected_option": selected_option,
            "solver_status": sel_result.status,
            "lot_size_used": sel_result.lot_size,
            "capacity_mode": sel_result.capacity_mode,
            "solver_runtime_sec": sel_result.runtime_sec,
            "total_runtime_sec": total_wall,
            "active_delay_alerts": active_alerts,
            "applied_overrides": {
                "delay_overrides": resolved_delays,
                "weight_overrides": applied_weights,
                "deadline_extensions": applied_extensions,
                "strict_locks": applied_locks,
            },
            "synthetic_data_disclosure": SYNTHETIC_DATA_DISCLOSURE,
        },
        "schedules": schedules_list,
        "cost_summary": sel_cost,
        "order_status": order_status_list,
        "shipment_status": shipment_status_list,
        "negotiation_candidates": negotiation_candidates,
        "tradeoff_options": tradeoff_options_dict,
        "sap_baseline_comparison": sap_baseline_comparison,
        "swap_analysis": swap_analysis,
        "explanation_text": explanation_md,
        "explanation_bullets": explanation_bullets,
    }
    return _to_json_safe(response)
