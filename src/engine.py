"""Planner Web App Engine Adapter connecting ``src/solver`` (AI-APS v2.1) to ``src/api``.

The web backend calls ``run_daily_reschedule(dataset, request)`` once per reschedule request,
synchronously, and requires a validated ``RescheduleResult`` within 15 seconds.

Design invariants:
  - Strictly honors ADR 0003: operates exclusively on the in-memory ``dataset`` already filtered
    by ``Dataset.known_on(request.current_day)`` (never reads Excel workbooks from disk).
  - Applies the finalized v2.1 business rules: configurable ``$17,000`` economic changeover cost,
    strict full-shipment delivery (``partial_allowed = 0`` per ``shipment_id``), and the
    Original SAP Production Plan baseline (``is_baseline=True``).
  - All schedule quantities, costs, and KPIs are computed deterministically by OR-Tools CP-SAT
    and ``src/kpi/evaluator.py`` — never by an LLM.
"""

from __future__ import annotations

import datetime as dt
import math
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from typing import Any

import pandas as pd

from src.contract.inputs import Dataset
from src.contract.reschedule import (
    EngineNotConnected,
    OrderOutcome,
    PlanKpis,
    PlanOption,
    ProductionRun,
    RescheduleRequest,
    RescheduleResult,
    check_result,
)
from src.explain.trade_off_narrator import (
    detect_order_swaps,
    generate_v2_explanation_bullets,
)
from src.kpi.evaluator import EvaluationReport, build_comparison_table, evaluate_schedule
from src.solver.baselines import (
    _run_greedy_two_stage_dispatcher,
    run_sap_static_baseline,
)
from src.solver.cpsat_rescheduler import (
    ODMDataBundle,
    SCENARIO_PRESETS,
    ScenarioWeights,
    ScheduleResult,
    build_effective_shipments_table,
    compute_effective_po_arrivals,
    select_auto_lot_size,
    solve_cpsat_schedule,
)
from src.solver.data2_loader import (
    DEFAULT_CHANGEOVER_COST_USD,
    DEFAULT_CHANGEOVER_MIN,
    DEFAULT_MAX_EXTENSION_DAYS,
    DEFAULT_SUPPORTED_SIZES,
    INACTIVE_PO_STATUSES,
    PRIORITY_CLASS_TO_TIER,
    PRIORITY_CLASS_TO_WEIGHT,
    apply_observed_material_updates,
    apply_v2_defaults_to_tables,
    extract_size_inch,
    normalize_channel,
    normalize_delay_reason,
    normalize_po_status,
    normalize_segment,
)
from src.solver.negotiation import (
    _clone_bundle_with_orders,
    apply_negotiation_overrides,
    apply_shipment_overrides,
)
from src.solver.service import (
    _compute_line_changeover_metrics,
    _estimate_projected_completion_days,
)

__all__ = ["EngineNotConnected", "run_daily_reschedule", "dataset_to_odm_bundle"]

DEFAULT_FX_VND_PER_USD = 25700.0
DEFAULT_SF_HOLDING_USD_DAY = 0.02
DEFAULT_FG_HOLDING_USD_DAY = 0.05


def _safe_nonneg_float(val: Any, decimals: int = 2) -> float:
    try:
        f = float(val)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(f):
        return 0.0
    return round(max(0.0, f), decimals)


def _strip_markdown_plain(text: str) -> str:
    """Convert any inline Markdown markers to clean plain sentences for the web UI."""
    cleaned = text.replace("**", "").replace("__", "").replace("`", "")
    cleaned = re.sub(r"(?m)^\s*#{1,6}\s*", "", cleaned)
    cleaned = re.sub(r"(?m)^\s*[-*]\s+", "", cleaned)
    return cleaned.strip()


def dataset_to_odm_bundle(
    dataset: Dataset,
    *,
    economic_changeover_cost_usd: float = DEFAULT_CHANGEOVER_COST_USD,
    enforce_full_shipments: bool = True,
    fx_vnd_per_usd: float = DEFAULT_FX_VND_PER_USD,
) -> ODMDataBundle:
    """Convert an in-memory ``src.contract.inputs.Dataset`` into an ``ODMDataBundle``.

    Never touches the filesystem so ADR 0003 current-day filtering is strictly preserved.
    """
    start_date = dataset.config.planning_start_date
    start_str = start_date.isoformat()
    horizon_days = int(dataset.config.horizon_days)

    def _day_idx(d: dt.date) -> int:
        return int((d - start_date).days)

    # 1. Customers
    cust_rows: list[dict[str, Any]] = []
    for c in dataset.customers:
        cust_rows.append(
            {
                "customer_id": c.customer_id,
                "segment_raw": c.segment,
                "segment": normalize_segment(c.segment),
                "partial_allowed": bool(c.partial_allowed),
                "pre_ship_test_days": int(c.pre_ship_test_days),
                "customs_days": int(c.customs_days),
                "penalty_usd_unit_day": float(c.penalty_usd_unit_day),
                "min_service": float(c.min_service),
            }
        )
    customers_df = pd.DataFrame(cust_rows)
    cust_idx = (
        customers_df.set_index("customer_id")
        if not customers_df.empty
        else pd.DataFrame()
    )

    # 2. Stock lookup
    stock_lookup: dict[str, int] = {}
    for s in dataset.stock_rm:
        stock_lookup[s.item_id] = int(s.on_hand)
    for s in dataset.stock_sf_fg:
        stock_lookup[s.item_id] = int(s.on_hand)

    # 3. Line calendar
    cal_rows = [
        {
            "line_id": r.line_id,
            "date": r.day.isoformat(),
            "day_idx": _day_idx(r.day),
            "available_sec": int(r.available_sec),
        }
        for r in dataset.line_calendar
    ]
    line_calendar_df = pd.DataFrame(
        cal_rows, columns=["line_id", "date", "day_idx", "available_sec"]
    )

    # 4. Items (RM + SF + FG), deduplicating RM if multiple suppliers supply the same material_id
    item_rows: list[dict[str, Any]] = []
    seen_rm: set[str] = set()
    for m in dataset.materials:
        if m.material_id in seen_rm:
            continue
        seen_rm.add(m.material_id)
        item_rows.append(
            {
                "item_id": m.material_id,
                "name": m.material_id.replace("_", " "),
                "type": "RM",
                "on_hand": stock_lookup.get(m.material_id, 0),
                "yield_pct": 100,
                "transfer_lag": 0,
                "unit_holding_cost": float(m.holding_usd_day),
                "sec_per_unit": 0,
                "size_inch": extract_size_inch(m.material_id),
                "unit_cost_usd": float(m.unit_cost_usd),
                "moq": int(m.moq),
            }
        )

    for sf in dataset.sf_items:
        item_rows.append(
            {
                "item_id": sf.item_id,
                "name": sf.item_id.replace("_", " "),
                "type": "SF",
                "on_hand": stock_lookup.get(sf.item_id, 0),
                "yield_pct": int(round(sf.yield_pct)),
                "transfer_lag": int(sf.transfer_lag_days),
                "unit_holding_cost": DEFAULT_SF_HOLDING_USD_DAY,
                "sec_per_unit": int(round(sf.sec_per_unit)),
                "size_inch": extract_size_inch(sf.item_id),
                "unit_cost_usd": 0.0,
                "moq": 0,
            }
        )

    for fg in dataset.fg_items:
        item_rows.append(
            {
                "item_id": fg.item_id,
                "name": fg.item_id.replace("_", " "),
                "type": "FG",
                "on_hand": stock_lookup.get(fg.item_id, 0),
                "yield_pct": int(round(fg.yield_pct)),
                "transfer_lag": int(fg.transfer_lag_days),
                "unit_holding_cost": DEFAULT_FG_HOLDING_USD_DAY,
                "sec_per_unit": int(round(fg.sec_per_unit)),
                "size_inch": extract_size_inch(fg.item_id),
                "unit_cost_usd": 0.0,
                "moq": 0,
            }
        )
    items_df = pd.DataFrame(item_rows)

    # 5. BOM
    bom_df = pd.DataFrame(
        [
            {
                "parent_id": b.parent_id,
                "child_id": b.child_id,
                "qty_per": int(round(b.qty_per)),
            }
            for b in dataset.bom
        ],
        columns=["parent_id", "child_id", "qty_per"],
    )

    # 6. Lines with configurable economic changeover cost (~$17,000) + direct labor transparency
    sf_secs = [float(s.sec_per_unit) for s in dataset.sf_items] or [60.0]
    fg_secs = [float(f.sec_per_unit) for f in dataset.fg_items] or [180.0]
    stage_avg_sec = {
        "SF": max(1.0, sum(sf_secs) / len(sf_secs)),
        "FG": max(1.0, sum(fg_secs) / len(fg_secs)),
    }
    mean_avail_sec = (
        line_calendar_df.groupby("line_id")["available_sec"].mean().to_dict()
        if not line_calendar_df.empty
        else {}
    )

    line_rows: list[dict[str, Any]] = []
    for ln in dataset.lines:
        chg_min = int(round(ln.changeover_min)) if ln.changeover_min is not None else DEFAULT_CHANGEOVER_MIN
        avg_sec = stage_avg_sec.get(ln.stage, 160.0)
        avg_avail = float(mean_avail_sec.get(ln.line_id, max(1, int(ln.shifts)) * 28800))
        cap_units = max(1, int(round(avg_avail / avg_sec)))
        chg_loss_units = max(1, int(round((chg_min * 60.0) / avg_sec)))
        daily_op_usd = round(float(ln.fixed_cost_day_vnd) / fx_vnd_per_usd, 2) if fx_vnd_per_usd > 0 else 0.0
        chg_vnd = (chg_min / 60.0) * float(ln.labor_vnd_per_hour) * int(ln.headcount)
        direct_labor_chg_usd = round(chg_vnd / fx_vnd_per_usd, 2) if fx_vnd_per_usd > 0 else 0.0
        eff_chg_usd = (
            float(economic_changeover_cost_usd)
            if economic_changeover_cost_usd > 0.0
            else direct_labor_chg_usd
        )
        line_rows.append(
            {
                "line_id": ln.line_id,
                "stage": ln.stage,
                "capacity_per_day": cap_units,
                "changeover_loss_units": chg_loss_units,
                "daily_operating_cost": daily_op_usd,
                "changeover_cost": round(eff_chg_usd, 2),
                "cost_per_changeover_usd": round(eff_chg_usd, 2),
                "direct_labor_changeover_cost_usd": round(direct_labor_chg_usd, 2),
                "cost_per_changeover_vnd": round(chg_vnd, 2),
                "changeover_min": chg_min,
                "shifts": int(ln.shifts),
                "headcount": int(ln.headcount),
                "labor_vnd_per_hour": float(ln.labor_vnd_per_hour),
                "fixed_cost_day_vnd": float(ln.fixed_cost_day_vnd),
                "supported_sizes": DEFAULT_SUPPORTED_SIZES,
            }
        )
    lines_df = pd.DataFrame(line_rows)

    # 7. Orders & Shipments (already filtered to current_day by dataset.known_on)
    order_rows: list[dict[str, Any]] = []
    for o in dataset.orders:
        p_cls = int(o.priority_class)
        tier = PRIORITY_CLASS_TO_TIER.get(p_cls, "STD")
        p_weight = PRIORITY_CLASS_TO_WEIGHT.get(p_cls, 5)
        if not cust_idx.empty and o.customer_id in cust_idx.index:
            c_row = cust_idx.loc[o.customer_id]
            test_days = int(c_row["pre_ship_test_days"])
            customs_days = int(c_row["customs_days"])
            pen_usd = float(c_row["penalty_usd_unit_day"])
            min_svc = float(c_row["min_service"])
            seg = str(c_row["segment"])
            cust_partial = bool(c_row["partial_allowed"])
        else:
            test_days, customs_days, pen_usd, min_svc, seg, cust_partial = 0, 0, 2.0, 0.9, "MEDIUM", True

        eff_partial = False if enforce_full_shipments else cust_partial
        etd_idx = _day_idx(o.etd_day)
        rdy_idx = _day_idx(o.ready_by_day)

        order_rows.append(
            {
                "order_id": o.order_id,
                "customer_id": o.customer_id,
                "customer_tier": tier,
                "fg_id": o.fg_id,
                "qty": int(o.qty),
                "due_day": etd_idx,
                "priority_weight": p_weight,
                "late_penalty_per_unit": pen_usd,
                "penalty_usd_unit_day": pen_usd,
                "min_fill_rate": min_svc,
                "order_date": o.order_day.isoformat(),
                "order_day": _day_idx(o.order_day),
                "etd_day": etd_idx,
                "ready_by_day": rdy_idx,
                "testing_lead_days": test_days,
                "customs_lead_days": customs_days,
                "is_deadline_negotiable": True,
                "max_extension_days": DEFAULT_MAX_EXTENSION_DAYS,
                "priority_class": p_cls,
                "customer_segment": seg,
                "customer_partial_allowed": cust_partial,
                "partial_allowed": eff_partial,
            }
        )
    orders_df = (
        pd.DataFrame(order_rows).sort_values("order_id").reset_index(drop=True)
        if order_rows
        else pd.DataFrame(
            columns=[
                "order_id",
                "customer_id",
                "customer_tier",
                "fg_id",
                "qty",
                "due_day",
                "priority_weight",
                "late_penalty_per_unit",
                "penalty_usd_unit_day",
                "min_fill_rate",
                "order_date",
                "order_day",
                "etd_day",
                "ready_by_day",
                "testing_lead_days",
                "customs_lead_days",
                "is_deadline_negotiable",
                "max_extension_days",
                "priority_class",
                "customer_segment",
                "customer_partial_allowed",
                "partial_allowed",
            ]
        )
    )

    ord_lookup = orders_df.set_index("order_id") if not orders_df.empty else pd.DataFrame()
    ship_rows: list[dict[str, Any]] = []
    for sh in dataset.shipments:
        s_etd_idx = _day_idx(sh.etd_day)
        s_rdy_idx = _day_idx(sh.ready_by_day)
        if not ord_lookup.empty and sh.order_id in ord_lookup.index:
            o_meta = ord_lookup.loc[sh.order_id]
            tier = str(o_meta["customer_tier"])
            seg = str(o_meta["customer_segment"])
            p_cls = int(o_meta["priority_class"])
            p_weight = int(o_meta["priority_weight"])
            pen_usd = float(o_meta["penalty_usd_unit_day"])
            min_svc = float(o_meta["min_fill_rate"])
            test_days = int(o_meta["testing_lead_days"])
            customs_days = int(o_meta["customs_lead_days"])
            ord_day_idx = int(o_meta["order_day"])
            cust_partial = bool(o_meta["customer_partial_allowed"])
        else:
            if not cust_idx.empty and sh.customer_id in cust_idx.index:
                c_row = cust_idx.loc[sh.customer_id]
                test_days = int(c_row["pre_ship_test_days"])
                customs_days = int(c_row["customs_days"])
                pen_usd = float(c_row["penalty_usd_unit_day"])
                min_svc = float(c_row["min_service"])
                seg = str(c_row["segment"])
                cust_partial = bool(c_row["partial_allowed"])
            else:
                test_days, customs_days, pen_usd, min_svc, seg, cust_partial = 0, 0, 2.0, 0.9, "MEDIUM", True
            p_cls, tier, p_weight, ord_day_idx = 2, "STD", 5, 0

        eff_partial = False if enforce_full_shipments else cust_partial
        ship_rows.append(
            {
                "shipment_id": sh.shipment_id,
                "order_id": sh.order_id,
                "customer_id": sh.customer_id,
                "customer_tier": tier,
                "customer_segment": seg,
                "fg_id": sh.fg_id,
                "ship_qty": int(sh.ship_qty),
                "qty": int(sh.ship_qty),
                "order_day": ord_day_idx,
                "due_day": s_etd_idx,
                "etd_day": s_etd_idx,
                "ready_by_day": s_rdy_idx,
                "etd_day_idx": s_etd_idx,
                "ready_by_day_idx": s_rdy_idx,
                "etd_date": sh.etd_day.isoformat(),
                "ready_by_date": sh.ready_by_day.isoformat(),
                "testing_lead_days": test_days,
                "customs_lead_days": customs_days,
                "priority_class": p_cls,
                "priority_weight": p_weight,
                "late_penalty_per_unit": pen_usd,
                "penalty_usd_unit_day": pen_usd,
                "min_fill_rate": min_svc,
                "customer_partial_allowed": cust_partial,
                "partial_allowed": eff_partial,
                "is_deadline_negotiable": True,
                "max_extension_days": DEFAULT_MAX_EXTENSION_DAYS,
                "weight_multiplier": 1.0,
                "strict_deadline_lock": False,
                "extension_days": 0,
            }
        )
    shipments_df = pd.DataFrame(ship_rows)
    if not shipments_df.empty:
        shipments_df = shipments_df.sort_values(
            ["ready_by_day", "etd_day", "shipment_id"]
        ).reset_index(drop=True)

    # 8. Weekly SAP production_plan scoped to known order demand per FG SKU (ADR 0003 fairness)
    known_fg_demand: dict[str, int] = (
        orders_df.groupby("fg_id")["qty"].sum().astype(int).to_dict()
        if not orders_df.empty
        else {}
    )
    total_pp_qty = sum(int(r.planned_good_qty) for r in dataset.production_plan)
    total_known_qty = sum(known_fg_demand.values())
    scope_pp_to_known = total_pp_qty > total_known_qty

    remaining_fg_cap = dict(known_fg_demand)
    pp_rows: list[dict[str, Any]] = []
    for r in sorted(dataset.production_plan, key=lambda x: (x.week_start, x.fg_id)):
        planned_q = int(r.planned_good_qty)
        if scope_pp_to_known:
            cap_rem = remaining_fg_cap.get(r.fg_id, 0)
            if cap_rem <= 0:
                continue
            alloc_q = min(planned_q, cap_rem)
            remaining_fg_cap[r.fg_id] = cap_rem - alloc_q
            scaled_starts = (
                int(round(int(r.planned_starts) * (alloc_q / planned_q)))
                if planned_q > 0
                else 0
            )
        else:
            alloc_q = planned_q
            scaled_starts = int(r.planned_starts)
        if alloc_q <= 0:
            continue
        pp_rows.append(
            {
                "fg_id": r.fg_id,
                "week_start": r.week_start,
                "week_start_date": r.week_start.isoformat(),
                "week_start_day": _day_idx(r.week_start),
                "planned_good_qty": alloc_q,
                "yield_pct": float(r.yield_pct),
                "planned_starts": scaled_starts,
            }
        )
    production_plan_df = pd.DataFrame(pp_rows)

    # 9. Material plan & ETA updates (already filtered by dataset.known_on)
    upd_rows = [
        {
            "po_id": u.po_id,
            "update_day": u.update_day,
            "update_date": u.update_day.isoformat(),
            "update_day_idx": _day_idx(u.update_day),
            "new_eta_day": u.new_eta_day,
            "new_eta_date": u.new_eta_day.isoformat(),
            "new_eta_day_idx": _day_idx(u.new_eta_day),
            "reason": u.reason,
            "reason_raw": u.reason,
            "reason_en": normalize_delay_reason(u.reason),
            "channel": u.channel,
            "channel_raw": u.channel,
            "channel_en": normalize_channel(u.channel),
        }
        for u in dataset.material_plan_updates
    ]
    updates_df = pd.DataFrame(upd_rows)

    po_rows: list[dict[str, Any]] = []
    for p in dataset.material_plan:
        norm_status = normalize_po_status(p.status)
        if norm_status in INACTIVE_PO_STATUSES:
            continue
        mode_up = p.mode.upper()
        po_rows.append(
            {
                "po_id": p.po_id,
                "item_id": p.material_id,
                "supplier_id": p.supplier_id,
                "planned_arrival_day": _day_idx(p.planned_arrival_day),
                "qty": int(p.qty),
                "shipping_mode": mode_up,
                "distance_km": 2500.0 if mode_up == "SEA" else 1200.0,
                "port_congestion_idx": 0.4,
                "order_day": _day_idx(p.order_day),
                "approval_day": _day_idx(p.approval_day),
                "snapshot_day": _day_idx(p.snapshot_date),
                "status": norm_status,
                "status_raw": p.status,
                "reported_delay_days": 0,
                "delay_reason": "None",
                "reported_by_dept": "Purchasing",
            }
        )
    po_df = pd.DataFrame(
        po_rows,
        columns=[
            "po_id",
            "item_id",
            "supplier_id",
            "planned_arrival_day",
            "qty",
            "shipping_mode",
            "distance_km",
            "port_congestion_idx",
            "order_day",
            "approval_day",
            "snapshot_day",
            "status",
            "status_raw",
            "reported_delay_days",
            "delay_reason",
            "reported_by_dept",
        ],
    )

    supplier_history_df = pd.DataFrame(
        columns=[
            "po_id",
            "supplier_id",
            "shipping_mode",
            "distance_km",
            "port_congestion_idx",
            "scheduled_days",
            "actual_days",
            "delay_days",
        ]
    )

    items_df, bom_df, lines_df, orders_df, po_df = apply_v2_defaults_to_tables(
        items_df, bom_df, lines_df, orders_df, po_df
    )

    return ODMDataBundle(
        items=items_df,
        bom=bom_df,
        lines=lines_df,
        orders=orders_df,
        po_arrivals=po_df,
        supplier_history=supplier_history_df,
        source_format="contract_dataset",
        planning_start_date=start_str,
        horizon_days=horizon_days,
        customers=customers_df,
        shipments=shipments_df if not shipments_df.empty else None,
        line_calendar=line_calendar_df if not line_calendar_df.empty else None,
        production_plan=production_plan_df if not production_plan_df.empty else None,
        material_plan_updates=updates_df if not updates_df.empty else None,
        changeover_cost_table=None,
        cost_parameters={
            "fx_vnd_per_usd": str(fx_vnd_per_usd),
            "economic_changeover_cost_usd": str(economic_changeover_cost_usd),
        },
    )


def _build_plan_option(
    *,
    option_id: str,
    label: str,
    is_baseline: bool,
    report: EvaluationReport,
    bundle: ODMDataBundle,
    dataset: Dataset,
    start_date: dt.date,
    horizon_days: int,
    ext_map: dict[str, int],
) -> PlanOption:
    """Translate an ``EvaluationReport`` into a strict ``PlanOption`` contract model."""
    valid_lines = {ln.line_id for ln in dataset.lines}
    valid_items = {it.item_id for it in dataset.fg_items + dataset.sf_items}

    # 1. Production runs in deterministic order per (line_id, day), dropping qty <= 0
    exec_df = report.executed_schedule_df
    _, _, chg_blocks = _compute_line_changeover_metrics(exec_df, bundle)

    runs: list[ProductionRun] = []
    if exec_df is not None and not exec_df.empty:
        sorted_sched = exec_df.sort_values(
            by=["line_id", "day", "item_id"], ascending=[True, True, True]
        )
        for r in sorted_sched.itertuples(index=False):
            qty_good = int(r.good_qty)
            lid = str(r.line_id)
            iid = str(r.item_id)
            if qty_good <= 0 or lid not in valid_lines or iid not in valid_items:
                continue
            d_idx = int(r.day)
            runs.append(
                ProductionRun(
                    line_id=lid,
                    day=start_date + dt.timedelta(days=d_idx),
                    item_id=iid,
                    qty=qty_good,
                    order_id=None,
                    changeover=(lid, d_idx, iid) in chg_blocks,
                )
            )

    # 2. Order outcomes rolled up from shipment_fulfillment_df (with EDF fallback)
    fallback_comp = _estimate_projected_completion_days(exec_df, bundle, horizon_days)
    ship_comp_by_oid: dict[str, int | None] = {}
    ship_late_by_oid: dict[str, int] = {}
    if report.shipment_fulfillment_df is not None and not report.shipment_fulfillment_df.empty:
        for oid_k, s_grp in report.shipment_fulfillment_df.groupby("order_id"):
            oid_str = str(oid_k)
            if s_grp["projected_completion_day"].isna().any():
                ship_comp_by_oid[oid_str] = None
            else:
                ship_comp_by_oid[oid_str] = int(s_grp["projected_completion_day"].max())
            ship_late_by_oid[oid_str] = max(0, int(s_grp["days_late"].max()))

    order_outcomes: list[OrderOutcome] = []
    on_time_orders = 0
    for o in dataset.orders:
        oid = o.order_id
        comp_idx = ship_comp_by_oid[oid] if oid in ship_comp_by_oid else fallback_comp.get(oid)
        eff_ready_idx = int((o.ready_by_day - start_date).days) + int(ext_map.get(oid, 0))

        if oid in ship_late_by_oid:
            days_late = ship_late_by_oid[oid]
            if comp_idx is None and days_late == 0:
                days_late = max(1, horizon_days - eff_ready_idx)
        elif comp_idx is not None:
            days_late = max(0, int(comp_idx) - eff_ready_idx)
        else:
            days_late = max(1, horizon_days - eff_ready_idx)

        comp_date = (
            start_date + dt.timedelta(days=int(comp_idx))
            if comp_idx is not None
            else None
        )
        if comp_date is not None and days_late == 0:
            on_time_orders += 1

        order_outcomes.append(
            OrderOutcome(
                order_id=oid,
                completion_day=comp_date,
                days_late=max(0, int(days_late)),
            )
        )

    # 3. KPIs (exact additive cost breakdown + order-level on_time_rate in [0, 1])
    ks = report.kpi_summary
    chg_cost = _safe_nonneg_float(ks.get("Changeover_Cost_USD", 0.0), 2)
    late_cost = _safe_nonneg_float(ks.get("SLA_Penalty_Cost_USD", 0.0), 2)
    hold_cost = _safe_nonneg_float(ks.get("Holding_Cost_USD", 0.0), 2)
    total_cost = round(chg_cost + late_cost + hold_cost, 2)
    chg_count = max(0, int(ks.get("Total_Changeovers", 0)))
    on_time_rate = (
        round(on_time_orders / len(dataset.orders), 4)
        if dataset.orders
        else 1.0
    )
    on_time_rate = min(1.0, max(0.0, on_time_rate))

    return PlanOption(
        option_id=option_id,
        label=label,
        is_baseline=is_baseline,
        kpis=PlanKpis(
            total_cost=total_cost,
            changeover_cost=chg_cost,
            late_penalty_cost=late_cost,
            holding_cost=hold_cost,
            changeover_count=chg_count,
            on_time_rate=on_time_rate,
        ),
        runs=runs,
        orders=order_outcomes,
    )


def run_daily_reschedule(dataset: Dataset, request: RescheduleRequest) -> RescheduleResult:
    """Replan production from ``request.current_day``, applying the request's what-if overrides.

    ``dataset`` is already filtered by ``Dataset.known_on(request.current_day)``:
    only orders received and ETA updates reported by that day are visible.
    Returns 4 ``PlanOption`` entries: the Original SAP Production Plan baseline
    (``is_baseline=True``) plus AI Options A, B (recommended), and C.
    """
    wall_start = time.perf_counter()
    start_date = dataset.config.planning_start_date
    t0 = max(0, int((request.current_day - start_date).days))
    H = max(int(dataset.config.horizon_days), t0 + 1)

    # Graceful no-demand fast path (e.g., scenario day before any order arrives)
    if not dataset.orders:
        zero_kpis = PlanKpis(
            total_cost=0.0,
            changeover_cost=0.0,
            late_penalty_cost=0.0,
            holding_cost=0.0,
            changeover_count=0,
            on_time_rate=1.0,
        )
        runtime_sec = round(max(0.0, time.perf_counter() - wall_start), 3)
        return check_result(
            RescheduleResult(
                currency="USD",
                options=[
                    PlanOption(
                        option_id="option_b",
                        label="Minimum total cost",
                        is_baseline=False,
                        kpis=zero_kpis,
                        runs=[],
                        orders=[],
                    ),
                    PlanOption(
                        option_id="sap_baseline",
                        label="SAP production plan",
                        is_baseline=True,
                        kpis=zero_kpis,
                        runs=[],
                        orders=[],
                    ),
                ],
                recommended_option_id="option_b",
                explanation_text=(
                    f"No customer orders have been received on or before {request.current_day.isoformat()}. "
                    "No production runs are required."
                ),
                solver_runtime_sec=runtime_sec,
            )
        )

    # 1. Build in-memory ODMDataBundle strictly from filtered Dataset (ADR 0003)
    bundle = dataset_to_odm_bundle(
        dataset,
        economic_changeover_cost_usd=DEFAULT_CHANGEOVER_COST_USD,
        enforce_full_shipments=True,
    )

    # 2. Apply observed ETA updates up to current_day, then planner DelayOverrides
    po_updated, active_alerts = apply_observed_material_updates(
        bundle.po_arrivals, bundle.material_plan_updates, current_day=t0
    )

    resolved_delays: dict[str, int] = {}
    if request.delay_overrides:
        po_row_idx = {str(r.po_id): i for i, r in enumerate(po_updated.itertuples(index=False))}
        for ov in request.delay_overrides:
            row_pos = po_row_idx.get(ov.po_id)
            if row_pos is None:
                continue
            planned_idx = int(po_updated.at[row_pos, "planned_arrival_day"])
            reported_d = int(po_updated.at[row_pos, "reported_delay_days"])
            latest_known_idx = planned_idx + reported_d
            target_idx = int((ov.new_eta_day - start_date).days)
            delta_days = target_idx - latest_known_idx
            if delta_days == 0:
                continue
            if target_idx < t0:
                # Directly update exogenous reported delay so pre-t0 override lands on target_idx
                po_updated.at[row_pos, "reported_delay_days"] = target_idx - planned_idx
                po_updated.at[row_pos, "delay_reason"] = "Interactive Planner Override"
                po_updated.at[row_pos, "reported_by_dept"] = "Web Console"
            else:
                resolved_delays[ov.po_id] = delta_days
            active_alerts.append(
                {
                    "po_id": ov.po_id,
                    "material_id": str(po_updated.at[row_pos, "item_id"]),
                    "reported_delay_days": int(delta_days),
                    "delay_reason": "Interactive Planner Override",
                    "channel": "Web Console",
                    "update_day": t0,
                    "update_date": request.current_day.isoformat(),
                }
            )
    bundle.po_arrivals = po_updated

    # 3. Apply deadline extensions and priority weight overrides
    ext_dict = {ext.order_id: int(ext.extra_days) for ext in request.deadline_extensions}
    weight_dict = {w.order_id: float(w.multiplier) for w in request.weight_overrides}

    orders_no_ext, _, _, _ = apply_negotiation_overrides(
        bundle.orders, weight_overrides=weight_dict or None, deadline_extensions=None
    )
    ships_no_ext, _, _, _ = apply_shipment_overrides(
        bundle.shipments, weight_overrides=weight_dict or None, deadline_extensions=None
    )
    orders_updated, _, applied_extensions, _ = apply_negotiation_overrides(
        bundle.orders,
        weight_overrides=weight_dict or None,
        deadline_extensions=ext_dict or None,
    )
    ships_updated, _, ship_extensions, _ = apply_shipment_overrides(
        bundle.shipments,
        weight_overrides=weight_dict or None,
        deadline_extensions=ext_dict or None,
    )
    applied_extensions.update(
        {k: v for k, v in ship_extensions.items() if k not in applied_extensions}
    )

    bundle.orders = orders_updated
    bundle.shipments = ships_updated
    bundle_strict_no_ext = _clone_bundle_with_orders(
        bundle, orders_no_ext, shipments_df=ships_no_ext
    )

    # Expand horizon if any deadline extension pushes beyond dataset.config.horizon_days
    max_due = int(bundle.orders["due_day"].max())
    if bundle.shipments is not None and not bundle.shipments.empty and "etd_day" in bundle.shipments.columns:
        max_due = max(max_due, int(bundle.shipments["etd_day"].max()))
    H = max(H, max_due + 1)

    # 4. Run Original SAP Production Plan baseline + campaign-batched EDF warm-starts
    eff_lot_size = select_auto_lot_size(bundle, lot_size=None, horizon_days=H)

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
            po_predictions=None,
            arrival_mode="planned",
            t0=t0,
            horizon_days=H,
            disruption_delays=resolved_delays,
            use_effective_due=True,
            lot_size=eff_lot_size,
            separate_late_pass=(H > 35),
            prefer_campaign_batching=True,
        ).schedule_df

    warm_start_df = _build_warm_start(bundle)
    warm_start_no_ext_df = (
        _build_warm_start(bundle_strict_no_ext) if applied_extensions else warm_start_df
    )

    sap_res = run_sap_static_baseline(
        bundle=bundle,
        po_predictions=None,
        arrival_mode="planned",
        t0=t0,
        horizon_days=H,
        disruption_delays=resolved_delays,
        simulate_realized_delays=True,
    )

    # 5. Solve Option A, Option B, and Option C concurrently within interactive budget (< 15s)
    option_time_cap = 2.0 if (H > 40 and len(dataset.orders) > 15) else 1.4

    def _solve_one(opt_key: str) -> tuple[str, ScheduleResult]:
        base_preset: ScenarioWeights = SCENARIO_PRESETS[opt_key]
        eff_weights = replace(base_preset, arrival_mode="planned")
        use_no_ext = bool(applied_extensions and not base_preset.allow_deadline_extensions)
        opt_bundle = bundle_strict_no_ext if use_no_ext else bundle
        opt_ws = warm_start_no_ext_df if use_no_ext else warm_start_df
        res = solve_cpsat_schedule(
            bundle=opt_bundle,
            po_predictions=None,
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
            use_ml_risk_buffer=False,
        )
        return opt_key, res

    option_results: dict[str, ScheduleResult] = {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        for opt_key, res in pool.map(_solve_one, ("Option A", "Option B", "Option C")):
            option_results[opt_key] = res

    # 6. Evaluate SAP baseline & all 3 AI options on realized PO arrivals
    realized_po = compute_effective_po_arrivals(
        po_df=bundle.po_arrivals,
        arrival_mode="planned",
        t0=t0,
        disruption_delays=resolved_delays,
        use_ml_risk_buffer=False,
    )

    sap_eval = evaluate_schedule(sap_res, bundle, realized_po_df=realized_po)
    sap_total_cost = float(sap_eval.kpi_summary["Total_Disruption_Cost_USD"])

    option_evals: dict[str, EvaluationReport] = {}
    for key in ("Option A", "Option B", "Option C"):
        use_no_ext = bool(applied_extensions and not SCENARIO_PRESETS[key].allow_deadline_extensions)
        opt_bundle = bundle_strict_no_ext if use_no_ext else bundle
        option_evals[key] = evaluate_schedule(
            option_results[key],
            opt_bundle,
            realized_po_df=realized_po,
            baseline_schedule_df=sap_res.schedule_df,
            sap_total_cost_usd=sap_total_cost,
        )

    # 7. Map all 4 options into contract PlanOption models
    option_specs = [
        ("option_b", "Minimum total cost", False, option_evals["Option B"], bundle, ext_dict),
        (
            "option_a",
            "Strict contract & VIP",
            False,
            option_evals["Option A"],
            bundle_strict_no_ext if applied_extensions else bundle,
            ext_dict,
        ),
        ("option_c", "Low changeover", False, option_evals["Option C"], bundle, ext_dict),
        ("sap_baseline", "SAP production plan", True, sap_eval, bundle, ext_dict),
    ]
    plan_options = [
        _build_plan_option(
            option_id=oid,
            label=lbl,
            is_baseline=is_base,
            report=rep,
            bundle=opt_b,
            dataset=dataset,
            start_date=start_date,
            horizon_days=H,
            ext_map=e_map,
        )
        for oid, lbl, is_base, rep, opt_b, e_map in option_specs
    ]

    # 8. Deterministic plain-text executive explanation (no raw Markdown symbols)
    swap_analysis = detect_order_swaps(
        ai_schedule_df=option_evals["Option B"].executed_schedule_df,
        sap_schedule_df=sap_eval.executed_schedule_df,
        bundle=bundle,
        active_delay_alerts=active_alerts,
        t0=t0,
    )
    disruption_summary = (
        f"{len(active_alerts)} active material delay alert(s) observed on {request.current_day.isoformat()}"
        if active_alerts
        else f"Nominal daily planning run on {request.current_day.isoformat()} (no active material delay alerts)"
    )
    comp_df = build_comparison_table(
        [sap_eval, option_evals["Option A"], option_evals["Option B"], option_evals["Option C"]]
    )
    bullets = generate_v2_explanation_bullets(
        comp_df,
        selected_option="Option B",
        baseline_code="SAP Static",
        disruption_context=disruption_summary,
        active_delay_alerts=active_alerts,
        swap_analysis=swap_analysis,
        negotiation_candidates=None,
        escape_dollar=False,
    )
    plain_lines = [
        f"Recommended plan for {request.current_day.isoformat()}: Minimum total cost (Option B)."
    ]
    for b in bullets:
        if isinstance(b, dict):
            cat = _strip_markdown_plain(str(b.get("category", "")))
            body = _strip_markdown_plain(str(b.get("body", "")))
            line = f"{cat}: {body}" if (cat and body) else (body or cat)
        else:
            line = _strip_markdown_plain(str(b))
        if line:
            plain_lines.append(line)
    explanation_text = "\n".join(plain_lines)

    runtime_sec = round(max(0.0, time.perf_counter() - wall_start), 3)

    return check_result(
        RescheduleResult(
            currency="USD",
            options=plan_options,
            recommended_option_id="option_b",
            explanation_text=explanation_text,
            solver_runtime_sec=runtime_sec,
        )
    )
