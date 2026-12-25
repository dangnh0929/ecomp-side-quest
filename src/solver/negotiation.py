"""Client Deadline Negotiation & Priority-Weight Override Engine (v2.0).

Powers Web App Screens 3 & 4 (Negotiation & Cost Trade-Offs) by enabling planners to:
  1. Apply dynamic ``weight_overrides`` (e.g., 1.0x -> 5.0x) or ``strict_locks`` when
     a client refuses a deadline extension and enforces contractual SLA penalties.
  2. Apply negotiated ``deadline_extensions`` (+0..+5 days), shifting both raw delivery
     ETD and effective pre-ship QC/customs assembly deadlines cleanly.
  3. Identify top 1-3 bottleneck orders via ``recommend_deadline_negotiations()`` using
     fast warm-started CP-SAT counterfactuals to compute exact solver-verified
     ``projected_cost_saving`` (avoided changeover switches + avoided SLA penalties).
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from typing import Any

import pandas as pd

from src.kpi.evaluator import EvaluationReport, evaluate_schedule
from src.solver.cpsat_rescheduler import (
    ODMDataBundle,
    SCENARIO_PRESETS,
    ScenarioWeights,
    ScheduleResult,
    compute_effective_due_series,
    compute_effective_po_arrivals,
    solve_cpsat_schedule,
)


def _clone_bundle_with_orders(
    bundle: ODMDataBundle,
    orders_df: pd.DataFrame,
    shipments_df: pd.DataFrame | None = None,
) -> ODMDataBundle:
    """Return a shallow-isolated ODMDataBundle copy replacing ``orders`` (and optional ``shipments``)."""
    return ODMDataBundle(
        items=bundle.items,
        bom=bundle.bom,
        lines=bundle.lines,
        orders=orders_df,
        po_arrivals=bundle.po_arrivals,
        supplier_history=bundle.supplier_history,
        source_format=bundle.source_format,
        planning_start_date=bundle.planning_start_date,
        horizon_days=bundle.horizon_days,
        customers=bundle.customers,
        shipments=shipments_df if shipments_df is not None else bundle.shipments,
        line_calendar=bundle.line_calendar,
        production_plan=bundle.production_plan,
        material_plan_updates=bundle.material_plan_updates,
        changeover_cost_table=bundle.changeover_cost_table,
        cost_parameters=bundle.cost_parameters,
        partial_delivery_policy=bundle.partial_delivery_policy,
    )


def apply_shipment_overrides(
    shipments_df: pd.DataFrame | None,
    weight_overrides: dict[str, float | dict[str, Any]] | None = None,
    deadline_extensions: dict[str, int] | None = None,
    strict_locks: set[str] | list[str] | dict[str, bool] | None = None,
    *,
    enforce_max_extension: bool = False,
) -> tuple[pd.DataFrame | None, dict[str, float], dict[str, int], dict[str, bool]]:
    """Apply non-mutating overrides directly to ``shipments_df`` keyed by ``shipment_id``, ``order_id``, or ``customer_id``."""
    if shipments_df is None or shipments_df.empty:
        return shipments_df, {}, {}, {}

    sh = shipments_df.copy()
    if "weight_multiplier" not in sh.columns:
        sh["weight_multiplier"] = 1.0
    if "strict_deadline_lock" not in sh.columns:
        sh["strict_deadline_lock"] = False
    if "extension_days" not in sh.columns:
        sh["extension_days"] = 0

    weight_overrides = weight_overrides or {}
    deadline_extensions = deadline_extensions or {}
    locked_ids: set[str] = set()
    if isinstance(strict_locks, dict):
        locked_ids = {str(k) for k, v in strict_locks.items() if bool(v)}
    elif strict_locks is not None:
        locked_ids = {str(k) for k in strict_locks}

    app_w: dict[str, float] = {}
    app_ext: dict[str, int] = {}
    app_locks: dict[str, bool] = {}

    for idx, row in sh.iterrows():
        sid = str(row["shipment_id"])
        oid = str(row["order_id"])
        cid = str(row["customer_id"])

        raw_w = weight_overrides.get(sid, weight_overrides.get(oid, weight_overrides.get(cid, None)))
        mult_f = float(row.get("weight_multiplier", 1.0))
        is_locked = bool(row.get("strict_deadline_lock", False))

        if isinstance(raw_w, dict):
            if "multiplier" in raw_w:
                mult_f = max(0.1, float(raw_w["multiplier"]))
            if bool(raw_w.get("strict_lock", False)):
                is_locked = True
        elif raw_w is not None:
            mult_f = max(0.1, float(raw_w))

        if sid in locked_ids or oid in locked_ids or cid in locked_ids:
            is_locked = True

        if is_locked:
            mult_f = max(mult_f, 5.0)
            sh.at[idx, "strict_deadline_lock"] = True
            if "is_deadline_negotiable" in sh.columns:
                sh.at[idx, "is_deadline_negotiable"] = False
            app_locks[sid] = True

        if mult_f != 1.0:
            base_w = int(row.get("priority_weight", 5))
            sh.at[idx, "priority_weight"] = max(1, int(round(base_w * mult_f)))
            sh.at[idx, "weight_multiplier"] = round(mult_f, 4)
            app_w[sid] = round(mult_f, 4)

        ext_raw = deadline_extensions.get(sid, deadline_extensions.get(oid, deadline_extensions.get(cid, 0)))
        ext_i = 0 if is_locked else int(ext_raw)
        if ext_i != 0:
            if enforce_max_extension:
                max_ext = int(row.get("max_extension_days", 3))
                ext_i = min(ext_i, max_ext)
            ext_i = max(-5, min(5, ext_i))
            if ext_i != 0:
                for d_col in ("due_day", "etd_day", "etd_day_idx", "ready_by_day", "ready_by_day_idx"):
                    if d_col in sh.columns:
                        sh.at[idx, d_col] = max(0, int(row[d_col]) + ext_i)
                sh.at[idx, "extension_days"] = int(row.get("extension_days", 0)) + ext_i
                app_ext[sid] = ext_i

    return sh, app_w, app_ext, app_locks


def apply_negotiation_overrides(
    orders_df: pd.DataFrame,
    weight_overrides: dict[str, float | dict[str, Any]] | None = None,
    deadline_extensions: dict[str, int] | None = None,
    strict_locks: set[str] | list[str] | dict[str, bool] | None = None,
    *,
    enforce_max_extension: bool = False,
) -> tuple[pd.DataFrame, dict[str, float], dict[str, int], dict[str, bool]]:
    """Apply non-mutating priority weight multipliers, strict locks, and deadline extensions.

    Parameters
    ----------
    orders_df:
        Canonical orders table.
    weight_overrides:
        Keyed by ``order_id`` or ``customer_id``. Values may be either:
          - a numeric multiplier (e.g., ``3.0`` or ``5.0``), OR
          - a dict ``{"multiplier": 5.0, "strict_lock": True}``.
    deadline_extensions:
        Keyed by ``order_id`` or ``customer_id``, specifying ``+0..+5`` day extensions.
        Ignored (forced to ``0``) for any order with ``strict_lock=True``.
    strict_locks:
        Optional set/list of locked ``order_id``/``customer_id`` strings, or mapping
        ``{id: True/False}``. Locked orders receive ``strict_deadline_lock=True``,
        ``is_deadline_negotiable=False``, and at least a ``5.0x`` weight multiplier.
    enforce_max_extension:
        If True, clamps extensions to each order's ``max_extension_days`` (default False
        so interactive planners can test arbitrary ``+0..+5`` day scenarios).
    """
    df = orders_df.copy()
    if "weight_multiplier" not in df.columns:
        df["weight_multiplier"] = 1.0
    if "strict_deadline_lock" not in df.columns:
        df["strict_deadline_lock"] = False
    if "extension_days" not in df.columns:
        df["extension_days"] = 0

    weight_overrides = weight_overrides or {}
    deadline_extensions = deadline_extensions or {}

    locked_ids: set[str] = set()
    if isinstance(strict_locks, dict):
        locked_ids = {str(k) for k, v in strict_locks.items() if bool(v)}
    elif strict_locks is not None:
        locked_ids = {str(k) for k in strict_locks}

    applied_weights: dict[str, float] = {}
    applied_extensions: dict[str, int] = {}
    applied_locks: dict[str, bool] = {}

    for idx, row in df.iterrows():
        oid = str(row["order_id"])
        cid = str(row["customer_id"])

        # Resolve weight override (order-level takes precedence over customer-level)
        raw_w = weight_overrides.get(oid, weight_overrides.get(cid, None))
        mult_f = float(row.get("weight_multiplier", 1.0))
        is_locked = bool(row.get("strict_deadline_lock", False))

        if isinstance(raw_w, dict):
            if "multiplier" in raw_w:
                mult_f = max(0.1, float(raw_w["multiplier"]))
            if bool(raw_w.get("strict_lock", False)):
                is_locked = True
        elif raw_w is not None:
            mult_f = max(0.1, float(raw_w))

        if oid in locked_ids or cid in locked_ids:
            is_locked = True

        if is_locked:
            # Refusal to extend deadline with contractual penalty threat elevates weight >= 5.0x
            mult_f = max(mult_f, 5.0)
            df.at[idx, "strict_deadline_lock"] = True
            if "is_deadline_negotiable" in df.columns:
                df.at[idx, "is_deadline_negotiable"] = False
            applied_locks[oid] = True

        if mult_f != 1.0:
            base_w = int(row["priority_weight"])
            df.at[idx, "priority_weight"] = max(1, int(round(base_w * mult_f)))
            df.at[idx, "weight_multiplier"] = round(mult_f, 4)
            applied_weights[oid] = round(mult_f, 4)

        # Resolve deadline extension (+0..+5 days); locked orders cannot be extended
        ext_raw = deadline_extensions.get(oid, deadline_extensions.get(cid, 0))
        ext_i = 0 if is_locked else int(ext_raw)
        if ext_i != 0:
            if enforce_max_extension:
                max_ext = int(row.get("max_extension_days", 3))
                ext_i = min(ext_i, max_ext)
            ext_i = max(-5, min(5, ext_i))
            if ext_i != 0:
                df.at[idx, "due_day"] = max(0, int(row["due_day"]) + ext_i)
                if "etd_day" in df.columns:
                    df.at[idx, "etd_day"] = max(0, int(row["etd_day"]) + ext_i)
                if "ready_by_day" in df.columns:
                    df.at[idx, "ready_by_day"] = max(0, int(row["ready_by_day"]) + ext_i)
                df.at[idx, "extension_days"] = int(row.get("extension_days", 0)) + ext_i
                applied_extensions[oid] = ext_i

    return df, applied_weights, applied_extensions, applied_locks


def _estimate_order_completion_days(
    schedule_df: pd.DataFrame,
    bundle: ODMDataBundle,
    horizon_days: int,
) -> dict[str, int | None]:
    """Estimate projected assembly completion day per order in effective-EDF order."""
    oh_map = bundle.items.set_index("item_id")["on_hand"].fillna(0).astype(int).to_dict()
    good_by_fg_day: dict[str, dict[int, int]] = {}
    if not schedule_df.empty:
        fg_sched = schedule_df[schedule_df["stage"] == "FG"]
        for r in fg_sched.itertuples(index=False):
            fg = str(r.item_id)
            d = int(r.day)
            good_by_fg_day.setdefault(fg, {})[d] = good_by_fg_day.get(fg, {}).get(d, 0) + int(r.good_qty)

    orders_eval = bundle.orders.copy()
    orders_eval["eff_due_day"] = compute_effective_due_series(orders_eval)
    sorted_orders = orders_eval.sort_values(
        by=["eff_due_day", "priority_weight", "order_id"],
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


def _find_changeover_pressure_fg_days(schedule_df: pd.DataFrame) -> dict[str, set[int]]:
    """Return FG item_ids and day indices where intra-day or inter-day switches occur on FG lines."""
    if schedule_df.empty:
        return {}
    fg_sched = schedule_df[schedule_df["stage"] == "FG"]
    pressure: dict[str, set[int]] = {}
    for _, l_grp in fg_sched.groupby("line_id"):
        prev_items: set[str] = set()
        for d_val in sorted(l_grp["day"].astype(int).unique()):
            d_items = sorted(l_grp[l_grp["day"] == d_val]["item_id"].astype(str).unique().tolist())
            curr_set = set(d_items)
            if len(curr_set) > 1:
                for itm in curr_set:
                    pressure.setdefault(itm, set()).add(d_val)
            if prev_items and (curr_set - prev_items):
                for itm in curr_set | prev_items:
                    pressure.setdefault(itm, set()).add(d_val)
            prev_items = curr_set
    return pressure


def recommend_deadline_negotiations(
    bundle: ODMDataBundle,
    base_result: ScheduleResult,
    base_report: EvaluationReport,
    *,
    po_predictions: pd.DataFrame | None = None,
    weights: ScenarioWeights = SCENARIO_PRESETS["Option B"],
    t0: int = 0,
    horizon_days: int | None = None,
    disruption_delays: dict[str, int] | None = None,
    top_k: int = 3,
    candidate_extensions: tuple[int, ...] = (1, 2, 3),
    max_eval_time_sec: float = 1.0,
    run_counterfactuals: bool = True,
    use_ml_risk_buffer: bool = True,
) -> list[dict[str, Any]]:
    """Identify top 1-3 bottleneck orders where negotiating a +1..+3d extension saves maximum cost.

    Uses warm-started CP-SAT counterfactuals to measure exact monetary savings from avoided
    line changeovers (e.g., ~17,000 65"<->55" switches) and avoided contractual SLA penalties.
    """
    H = int(horizon_days) if horizon_days is not None else int(base_result.horizon_days)
    orders_meta = bundle.orders.set_index("order_id")
    completion_map = _estimate_order_completion_days(base_report.executed_schedule_df, bundle, H)
    chg_pressure = _find_changeover_pressure_fg_days(base_report.executed_schedule_df)

    base_total_cost = float(base_report.kpi_summary["Total_Disruption_Cost_USD"])
    base_chg_cost = float(base_report.kpi_summary["Changeover_Cost_USD"])
    base_pen_cost = float(base_report.kpi_summary["SLA_Penalty_Cost_USD"])
    base_chg_count = int(base_report.kpi_summary["Total_Changeovers"])

    # Step 1: Collect negotiable bottleneck orders (active SLA penalties first, then changeover-pressured orders)
    penalty_pool: list[dict[str, Any]] = []
    changeover_pool: list[dict[str, Any]] = []

    for r in base_report.order_fulfillment_df.itertuples(index=False):
        oid = str(r.order_id)
        meta = orders_meta.loc[oid]
        is_neg = bool(meta.get("is_deadline_negotiable", True))
        is_locked = bool(meta.get("strict_deadline_lock", False))
        max_ext = int(meta.get("max_extension_days", 3))
        if not is_neg or is_locked or max_ext <= 0:
            continue

        raw_due = int(r.raw_delivery_due_day)
        eff_due = int(r.effective_assembly_due_day)
        shortfall = int(r.late_or_unfilled_units)
        pen_cost = round(float(r.sla_penalty_cost), 2)
        proj_day = completion_map.get(oid)
        fg_id = str(r.fg_id)

        entry = {
            "order_id": oid,
            "customer_id": str(r.customer_id),
            "customer_tier": str(r.customer_tier),
            "fg_id": fg_id,
            "qty": int(r.qty),
            "shortfall_qty": shortfall,
            "contract_penalty": pen_cost,
            "current_due_day": raw_due,
            "effective_assembly_due_day": eff_due,
            "projected_completion_day": proj_day,
            "max_extension_days": max_ext,
            "bottleneck_shipment_ids": (
                base_report.shipment_fulfillment_df.loc[
                    (base_report.shipment_fulfillment_df["order_id"] == oid)
                    & (~base_report.shipment_fulfillment_df["delivered_on_time"]),
                    "shipment_id",
                ]
                .astype(str)
                .tolist()
                if not base_report.shipment_fulfillment_df.empty
                else []
            ),
        }
        if shortfall > 0:
            penalty_pool.append(entry)
        elif fg_id in chg_pressure:
            # Measure proximity of effective deadline to a changeover day
            min_dist = min(abs(eff_due - cd) for cd in chg_pressure[fg_id])
            if min_dist <= 5:
                entry["_chg_dist"] = min_dist
                changeover_pool.append(entry)

    penalty_pool.sort(key=lambda c: (-c["contract_penalty"], -c["shortfall_qty"], c["order_id"]))
    changeover_pool.sort(key=lambda c: (c["_chg_dist"], c["effective_assembly_due_day"], -c["qty"], c["order_id"]))

    max_probe = min(max(top_k, 1), 2) if H > 40 else max(top_k, 3)
    shortlist = (penalty_pool + changeover_pool)[:max_probe]
    extra_est_pool = (penalty_pool + changeover_pool)[max_probe : max(top_k, max_probe)]
    if not shortlist:
        return []

    raw_po_df = po_predictions if po_predictions is not None else bundle.po_arrivals
    realized_po = compute_effective_po_arrivals(
        po_df=raw_po_df,
        arrival_mode=base_result.arrival_mode,
        t0=t0,
        disruption_delays=disruption_delays,
        use_ml_risk_buffer=use_ml_risk_buffer,
    )
    cf_weights = replace(weights, arrival_mode=base_result.arrival_mode)

    def _evaluate_candidate(cand: dict[str, Any]) -> dict[str, Any]:
        oid = cand["order_id"]
        max_ext = cand["max_extension_days"]
        allowed_exts = sorted({int(e) for e in candidate_extensions if 1 <= int(e) <= max_ext})
        if not allowed_exts:
            allowed_exts = [min(max_ext, 1)]

        proj_day = cand["projected_completion_day"]
        eff_due = cand["effective_assembly_due_day"]

        # Choose targeted extension(s) to probe quickly (1 targeted probe on long horizons H > 40)
        if proj_day is not None and proj_day > eff_due:
            needed = min(max_ext, max(1, proj_day - eff_due))
            probe_exts = [needed] if H > 40 else sorted({needed, allowed_exts[-1]})
        else:
            if H > 40:
                probe_exts = [min(2, allowed_exts[-1])]
            else:
                probe_exts = (
                    [allowed_exts[-1]]
                    if len(allowed_exts) == 1
                    else sorted({min(2, allowed_exts[-1]), allowed_exts[-1]})
                )

        if not run_counterfactuals:
            best_ext = probe_exts[0]
            est_saving = round(cand["contract_penalty"] * min(1.0, best_ext / max(1, max_ext)), 2)
            return {
                "order_id": oid,
                "customer_id": cand["customer_id"],
                "customer_tier": cand["customer_tier"],
                "fg_id": cand["fg_id"],
                "qty": cand["qty"],
                "shortfall_qty": cand["shortfall_qty"],
                "contract_penalty": cand["contract_penalty"],
                "current_due_day": cand["current_due_day"],
                "effective_assembly_due_day": eff_due,
                "suggested_extension_days": int(best_ext),
                "max_extension_days": max_ext,
                "projected_cost_saving": est_saving,
                "projected_cost_saving_est": est_saving,
                "projected_changeover_saving": 0.0,
                "projected_penalty_saving": est_saving,
                "changeovers_avoided": 0,
                "baseline_total_cost": round(base_total_cost, 2),
                "counterfactual_total_cost": round(max(0.0, base_total_cost - est_saving), 2),
                "counterfactual_otd_pct": float(base_report.kpi_summary["OTD_Pct"]),
                "evaluation_method": "heuristic_estimate",
                "rationale": (
                    f"Order {oid} ({cand['customer_id']}, {cand['fg_id']}) has {cand['shortfall_qty']:,} late units; "
                    f"negotiating a +{best_ext}-day extension can avoid up to ${est_saving:,.2f} in SLA penalty."
                ),
            }

        best_record: dict[str, Any] | None = None
        for ext_d in probe_exts:
            ext_orders, _, _, _ = apply_negotiation_overrides(
                bundle.orders,
                deadline_extensions={oid: ext_d},
            )
            cf_bundle = _clone_bundle_with_orders(bundle, ext_orders)
            cf_H = max(H, int(ext_orders["due_day"].max()) + 1)
            cf_res = solve_cpsat_schedule(
                bundle=cf_bundle,
                po_predictions=po_predictions,
                weights=cf_weights,
                t0=t0,
                horizon_days=cf_H,
                baseline_schedule_df=None,
                disruption_delays=disruption_delays,
                max_time_in_seconds=max_eval_time_sec,
                num_workers=2,
                warm_start_schedule_df=base_result.schedule_df,
                lot_size=base_result.lot_size,
                relative_gap_limit=0.01,
                use_ml_risk_buffer=use_ml_risk_buffer,
            )
            if cf_res.status not in ("OPTIMAL", "FEASIBLE"):
                continue
            cf_rep = evaluate_schedule(cf_res, cf_bundle, realized_po_df=realized_po)
            cf_total = float(cf_rep.kpi_summary["Total_Disruption_Cost_USD"])
            cf_chg = float(cf_rep.kpi_summary["Changeover_Cost_USD"])
            cf_pen = float(cf_rep.kpi_summary["SLA_Penalty_Cost_USD"])
            cf_chg_cnt = int(cf_rep.kpi_summary["Total_Changeovers"])
            cf_otd = float(cf_rep.kpi_summary["OTD_Pct"])

            total_saving = round(base_total_cost - cf_total, 2)
            chg_saving = round(base_chg_cost - cf_chg, 2)
            pen_saving = round(base_pen_cost - cf_pen, 2)
            sw_avoided = int(base_chg_count - cf_chg_cnt)

            rec = {
                "order_id": oid,
                "customer_id": cand["customer_id"],
                "customer_tier": cand["customer_tier"],
                "fg_id": cand["fg_id"],
                "qty": cand["qty"],
                "shortfall_qty": cand["shortfall_qty"],
                "contract_penalty": cand["contract_penalty"],
                "current_due_day": cand["current_due_day"],
                "effective_assembly_due_day": eff_due,
                "suggested_extension_days": int(ext_d),
                "max_extension_days": max_ext,
                "projected_cost_saving": total_saving,
                "projected_cost_saving_est": round(max(0.0, total_saving), 2),
                "projected_changeover_saving": chg_saving,
                "projected_penalty_saving": pen_saving,
                "changeovers_avoided": sw_avoided,
                "baseline_total_cost": round(base_total_cost, 2),
                "counterfactual_total_cost": round(cf_total, 2),
                "counterfactual_otd_pct": cf_otd,
                "evaluation_method": "cpsat_counterfactual",
                "rationale": (
                    f"Extending {oid} ({cand['customer_id']}, {cand['fg_id']}) by +{ext_d} day(s) "
                    f"saves ${total_saving:,.2f} in total disruption cost "
                    f"(Changeover saving: ${chg_saving:,.2f} [{sw_avoided:+d} switch(es)], "
                    f"SLA penalty saving: ${pen_saving:,.2f}; OTD -> {cf_otd:.1f}%)."
                    if total_saving > 0
                    else (
                        f"Extending {oid} ({cand['customer_id']}, {cand['fg_id']}) by +{ext_d} day(s) "
                        f"yields ${total_saving:,.2f} net cost change (shortfall {cand['shortfall_qty']:,} units; "
                        f"upstream material or capacity bottleneck remains binding)."
                    )
                ),
            }
            if best_record is None or (
                rec["projected_cost_saving"] > best_record["projected_cost_saving"] + 1e-6
            ):
                best_record = rec

        if best_record is None:
            best_ext = probe_exts[0]
            est_saving = round(cand["contract_penalty"] * min(1.0, best_ext / max(1, max_ext)), 2)
            return {
                "order_id": oid,
                "customer_id": cand["customer_id"],
                "customer_tier": cand["customer_tier"],
                "fg_id": cand["fg_id"],
                "qty": cand["qty"],
                "shortfall_qty": cand["shortfall_qty"],
                "contract_penalty": cand["contract_penalty"],
                "current_due_day": cand["current_due_day"],
                "effective_assembly_due_day": eff_due,
                "suggested_extension_days": int(best_ext),
                "max_extension_days": max_ext,
                "projected_cost_saving": est_saving,
                "projected_cost_saving_est": est_saving,
                "projected_changeover_saving": 0.0,
                "projected_penalty_saving": est_saving,
                "changeovers_avoided": 0,
                "baseline_total_cost": round(base_total_cost, 2),
                "counterfactual_total_cost": round(max(0.0, base_total_cost - est_saving), 2),
                "counterfactual_otd_pct": float(base_report.kpi_summary["OTD_Pct"]),
                "evaluation_method": "heuristic_fallback",
                "rationale": (
                    f"Order {oid} ({cand['customer_id']}, {cand['fg_id']}) has {cand['shortfall_qty']:,} late units; "
                    f"negotiating a +{best_ext}-day extension can avoid up to ${est_saving:,.2f} in SLA penalty."
                ),
            }
        return best_record

    if run_counterfactuals and len(shortlist) > 1:
        with ThreadPoolExecutor(max_workers=min(2 if H > 40 else 3, len(shortlist))) as pool:
            evaluated = list(pool.map(_evaluate_candidate, shortlist))
    else:
        evaluated = [_evaluate_candidate(c) for c in shortlist]

    for extra_c in extra_est_pool:
        b_ext = min(2, int(extra_c["max_extension_days"]))
        est_sav = round(float(extra_c["contract_penalty"]) * min(1.0, b_ext / max(1, int(extra_c["max_extension_days"]))), 2)
        evaluated.append(
            {
                "order_id": extra_c["order_id"],
                "customer_id": extra_c["customer_id"],
                "customer_tier": extra_c["customer_tier"],
                "fg_id": extra_c["fg_id"],
                "qty": extra_c["qty"],
                "shortfall_qty": extra_c["shortfall_qty"],
                "contract_penalty": extra_c["contract_penalty"],
                "current_due_day": extra_c["current_due_day"],
                "effective_assembly_due_day": extra_c["effective_assembly_due_day"],
                "suggested_extension_days": int(b_ext),
                "max_extension_days": extra_c["max_extension_days"],
                "projected_cost_saving": est_sav,
                "projected_cost_saving_est": est_sav,
                "projected_changeover_saving": 0.0,
                "projected_penalty_saving": est_sav,
                "changeovers_avoided": 0,
                "baseline_total_cost": round(base_total_cost, 2),
                "counterfactual_total_cost": round(max(0.0, base_total_cost - est_sav), 2),
                "counterfactual_otd_pct": float(base_report.kpi_summary["OTD_Pct"]),
                "evaluation_method": "analytical_tardiness_estimate",
                "rationale": (
                    f"Order {extra_c['order_id']} ({extra_c['customer_id']}, {extra_c['fg_id']}) has "
                    f"{extra_c['shortfall_qty']:,} late units; negotiating a +{b_ext}-day extension can avoid "
                    f"up to ${est_sav:,.2f} in SLA tardiness penalty."
                ),
            }
        )

    # Prefer strictly positive savings, while still surfacing top bottleneck orders if all are binding
    evaluated.sort(
        key=lambda c: (
            -c["projected_cost_saving"],
            -c["contract_penalty"],
            -c["shortfall_qty"],
            c["suggested_extension_days"],
            c["order_id"],
        )
    )
    return evaluated[:top_k]


def evaluate_negotiation_whatif(
    bundle: ODMDataBundle,
    *,
    weight_overrides: dict[str, float | dict[str, Any]] | None = None,
    deadline_extensions: dict[str, int] | None = None,
    strict_locks: set[str] | list[str] | dict[str, bool] | None = None,
    po_predictions: pd.DataFrame | None = None,
    weights: ScenarioWeights = SCENARIO_PRESETS["Option B"],
    t0: int = 0,
    horizon_days: int | None = None,
    disruption_delays: dict[str, int] | None = None,
    max_time_in_seconds: float = 3.0,
    lot_size: int | None = None,
    use_ml_risk_buffer: bool = True,
) -> dict[str, Any]:
    """Compare baseline schedule vs. negotiation-overridden schedule and return exact cost deltas."""
    H_base = int(horizon_days) if horizon_days is not None else int(bundle.horizon_days or (int(bundle.orders["due_day"].max()) + 1))
    H_base = max(H_base, int(bundle.orders["due_day"].max()) + 1)

    ov_orders, applied_w, applied_ext, applied_locks = apply_negotiation_overrides(
        bundle.orders,
        weight_overrides=weight_overrides,
        deadline_extensions=deadline_extensions,
        strict_locks=strict_locks,
    )
    ov_ships, ship_w, ship_ext, ship_locks = apply_shipment_overrides(
        bundle.shipments,
        weight_overrides=weight_overrides,
        deadline_extensions=deadline_extensions,
        strict_locks=strict_locks,
    )
    applied_w.update({k: v for k, v in ship_w.items() if k not in applied_w})
    applied_ext.update({k: v for k, v in ship_ext.items() if k not in applied_ext})
    applied_locks.update({k: v for k, v in ship_locks.items() if k not in applied_locks})
    ov_bundle = _clone_bundle_with_orders(bundle, ov_orders, shipments_df=ov_ships)
    max_ship_due = (
        int(ov_ships["etd_day"].max()) + 1
        if (ov_ships is not None and not ov_ships.empty and "etd_day" in ov_ships.columns)
        else 0
    )
    H_ov = max(H_base, int(ov_orders["due_day"].max()) + 1, max_ship_due)

    raw_po = po_predictions if po_predictions is not None else bundle.po_arrivals
    realized_po = compute_effective_po_arrivals(
        po_df=raw_po,
        arrival_mode=weights.arrival_mode,
        t0=t0,
        disruption_delays=disruption_delays,
        use_ml_risk_buffer=use_ml_risk_buffer,
    )

    base_res = solve_cpsat_schedule(
        bundle=bundle,
        po_predictions=po_predictions,
        weights=weights,
        t0=t0,
        horizon_days=H_base,
        disruption_delays=disruption_delays,
        max_time_in_seconds=max_time_in_seconds,
        lot_size=lot_size,
        use_ml_risk_buffer=use_ml_risk_buffer,
    )
    ov_res = solve_cpsat_schedule(
        bundle=ov_bundle,
        po_predictions=po_predictions,
        weights=weights,
        t0=t0,
        horizon_days=H_ov,
        disruption_delays=disruption_delays,
        max_time_in_seconds=max_time_in_seconds,
        lot_size=base_res.lot_size,
        use_ml_risk_buffer=use_ml_risk_buffer,
    )

    base_rep = evaluate_schedule(base_res, bundle, realized_po_df=realized_po)
    ov_rep = evaluate_schedule(
        ov_res,
        ov_bundle,
        realized_po_df=realized_po,
        baseline_schedule_df=base_res.schedule_df,
    )

    def _seq_signature(df: pd.DataFrame) -> list[tuple[int, str, str, int]]:
        if df.empty:
            return []
        ordered = df.sort_values(["day", "line_id", "item_id"])
        return [
            (int(r.day), str(r.line_id), str(r.item_id), int(r.start_qty))
            for r in ordered.itertuples(index=False)
        ]

    base_k = base_rep.kpi_summary
    ov_k = ov_rep.kpi_summary

    return {
        "baseline_total_cost_usd": float(base_k["Total_Disruption_Cost_USD"]),
        "override_total_cost_usd": float(ov_k["Total_Disruption_Cost_USD"]),
        "cost_delta_usd": round(
            float(ov_k["Total_Disruption_Cost_USD"]) - float(base_k["Total_Disruption_Cost_USD"]), 2
        ),
        "changeover_cost_delta_usd": round(
            float(ov_k["Changeover_Cost_USD"]) - float(base_k["Changeover_Cost_USD"]), 2
        ),
        "sla_penalty_delta_usd": round(
            float(ov_k["SLA_Penalty_Cost_USD"]) - float(base_k["SLA_Penalty_Cost_USD"]), 2
        ),
        "holding_cost_delta_usd": round(
            float(ov_k["Holding_Cost_USD"]) - float(base_k["Holding_Cost_USD"]), 2
        ),
        "changeover_count_delta": int(ov_k["Total_Changeovers"]) - int(base_k["Total_Changeovers"]),
        "otd_delta_pp": round(float(ov_k["OTD_Pct"]) - float(base_k["OTD_Pct"]), 2),
        "line_sequence_changed": _seq_signature(base_res.schedule_df) != _seq_signature(ov_res.schedule_df),
        "schedule_stability_vs_baseline_pct": float(ov_k["Schedule_Stability_Pct"]),
        "applied_overrides": {
            "weight_overrides": applied_w,
            "deadline_extensions": applied_ext,
            "strict_locks": applied_locks,
        },
        "baseline_kpis": dict(base_k),
        "override_kpis": dict(ov_k),
    }
