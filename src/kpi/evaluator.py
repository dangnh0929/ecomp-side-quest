"""Executive Business KPI Evaluator & Shop-Floor Realization Simulator.

Computes the 6 canonical executive KPIs defined in ``docs/theory_v0.1.md``:
  1. Overall & Tier-Specific On-Time Delivery Rate (OTD%)
  2. Contractual SLA Late-Penalty Cost ($)
  3. Shared-BOM Bottleneck Utilization (%) & Inventory Holding Cost ($)
  4. Total Model Changeovers (intra-day + inter-day switches) & Capacity Lost
  5. Schedule Stability Index (SSI%) relative to baseline schedule
  6. Automated Solver Turnaround Runtime (s)
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from src.solver.cpsat_rescheduler import (
    ODMDataBundle,
    ScheduleResult,
    build_effective_shipments_table,
    build_time_capacity_lookup,
    compute_effective_due_series,
)


@dataclass
class EvaluationReport:
    """Detailed evaluation artifact for a single schedule scenario."""

    scenario_name: str
    short_code: str
    kpi_summary: dict[str, float | int | str]
    order_fulfillment_df: pd.DataFrame
    inventory_trajectory_df: pd.DataFrame
    executed_schedule_df: pd.DataFrame
    shipment_fulfillment_df: pd.DataFrame = field(default_factory=pd.DataFrame)


def simulate_realized_execution(
    planned_schedule_df: pd.DataFrame,
    bundle: ODMDataBundle,
    realized_po_df: pd.DataFrame,
    horizon_days: int,
) -> pd.DataFrame:
    """Simulate shop-floor execution of ``planned_schedule_df`` under ``realized_po_df``.

    If a schedule (e.g., Naive Deterministic CP-SAT) planned starts assuming earlier PO
    arrivals than actually occur in ``realized_po_df``, unbacked starts are deferred into
    a line-level backlog queue and executed on the earliest subsequent day with both
    material availability and net line capacity. Schedules already feasible under
    ``realized_po_df`` execute with zero deferral.
    """
    if planned_schedule_df.empty:
        return planned_schedule_df.copy()

    items_df = bundle.items
    bom_df = bundle.bom
    lines_df = bundle.lines
    H = int(horizon_days)

    info = items_df.set_index("item_id")
    typ = info["type"].to_dict()
    oh = info["on_hand"].fillna(0).astype(int).to_dict()
    yld = info["yield_pct"].fillna(100).astype(int).to_dict()
    lag = info["transfer_lag"].fillna(0).astype(int).to_dict()

    cap = dict(zip(lines_df["line_id"], lines_df["capacity_per_day"].astype(int)))
    chg_loss = dict(zip(lines_df["line_id"], lines_df["changeover_loss_units"].astype(int)))
    line_stage = dict(zip(lines_df["line_id"], lines_df["stage"].astype(str)))
    use_time_cap, avail_sec, sec_per_unit, chg_sec = build_time_capacity_lookup(bundle, H)

    bom_children: dict[str, list[tuple[str, int]]] = {}
    bom_parents: dict[str, list[tuple[str, int]]] = {}
    for r in bom_df.itertuples(index=False):
        bom_children.setdefault(str(r.parent_id), []).append((str(r.child_id), int(r.qty_per)))
        bom_parents.setdefault(str(r.child_id), []).append((str(r.parent_id), int(r.qty_per)))

    arr_col = (
        "effective_arrival_day"
        if "effective_arrival_day" in realized_po_df.columns
        else "planned_arrival_day"
    )
    exo_sup: dict[str, list[int]] = {}
    for item_id in info.index:
        k = str(item_id)
        k_pos = realized_po_df[realized_po_df["item_id"] == k]
        exo_sup[k] = [
            oh.get(k, 0) + int(k_pos[k_pos[arr_col] <= d]["qty"].sum()) for d in range(H)
        ]

    # Planned starts lookup (item_id, line_id, day) -> start_qty
    planned_map: dict[tuple[str, str, int], int] = {}
    for r in planned_schedule_df.itertuples(index=False):
        if int(r.day) < H:
            key = (str(r.item_id), str(r.line_id), int(r.day))
            planned_map[key] = planned_map.get(key, 0) + int(r.start_qty)

    actual_starts: dict[tuple[str, str, int], int] = {}
    backlog: dict[tuple[str, str], int] = {}

    all_lines = [str(l) for l in lines_df["line_id"].tolist()]
    prod_items = [str(i) for i in info.index if typ[i] in ("SF", "FG")]

    # O(1) incremental daily starts, daily good output, and cumulative child consumption
    daily_starts_arr: dict[str, list[int]] = {i: [0] * H for i in prod_items}
    daily_good_arr: dict[str, list[int]] = {i: [0] * H for i in prod_items}
    cum_good_sf: dict[str, list[int]] = {i: [0] * H for i in prod_items if typ[i] == "SF"}
    cum_used_child: dict[str, int] = {str(k): 0 for k in info.index}

    def daily_starts_of(item_id: str, day: int) -> int:
        return daily_starts_arr[item_id][day]

    def daily_good_of(item_id: str, day: int) -> int:
        return daily_good_arr[item_id][day]

    def avail_child_on_day(child_id: str, day: int) -> int:
        sup = exo_sup[child_id][day]
        if typ[child_id] == "SF":
            upto = day - lag[child_id]
            if upto >= 0:
                sup += cum_good_sf[child_id][upto]
        return max(0, sup - cum_used_child.get(child_id, 0))

    # Execute day-by-day: SF stage first on day d, then FG stage on day d
    for d in range(H):
        for stage in ("SF", "FG"):
            stage_lines = [l for l in all_lines if line_stage[l] == stage]
            stage_items = [i for i in prod_items if typ[i] == stage]

            for l in stage_lines:
                # Queue today's planned starts behind any deferred backlog on line l
                candidates: list[tuple[str, int]] = []
                for i in stage_items:
                    tot_req = backlog.get((i, l), 0) + planned_map.get((i, l, d), 0)
                    if tot_req > 0:
                        candidates.append((i, tot_req))

                active_count = 0
                used_on_line = 0
                used_sec_on_line = 0
                day_sec = avail_sec.get((l, d), 0) if use_time_cap else 0
                for i, req_qty in candidates:
                    next_chg_count = active_count
                    if use_time_cap:
                        rem_sec = max(0, day_sec - used_sec_on_line - chg_sec[l] * next_chg_count)
                        line_rem = rem_sec // sec_per_unit[i] if sec_per_unit[i] > 0 else 0
                    else:
                        line_rem = max(0, cap[l] - used_on_line - chg_loss[l] * next_chg_count)
                    mat_rem = req_qty
                    for c_id, q_per in bom_children.get(i, []):
                        mat_rem = min(mat_rem, avail_child_on_day(c_id, d) // q_per)

                    run_qty = min(req_qty, line_rem, mat_rem)
                    if run_qty > 0:
                        actual_starts[i, l, d] = run_qty
                        daily_starts_arr[i][d] += run_qty
                        daily_good_arr[i][d] = (yld[i] * daily_starts_arr[i][d]) // 100
                        for c_id, q_per in bom_children.get(i, []):
                            cum_used_child[c_id] = cum_used_child.get(c_id, 0) + q_per * run_qty
                        used_on_line += run_qty
                        if use_time_cap:
                            used_sec_on_line += run_qty * sec_per_unit[i]
                        active_count += 1
                    backlog[i, l] = req_qty - run_qty

            if stage == "SF":
                for sf_i in stage_items:
                    prev_cg = cum_good_sf[sf_i][d - 1] if d > 0 else 0
                    cum_good_sf[sf_i][d] = prev_cg + daily_good_arr[sf_i][d]

    # Materialize executed schedule DataFrame
    rows = []
    for i in prod_items:
        for d in range(H):
            tot_s = daily_starts_of(i, d)
            if tot_s <= 0:
                continue
            tot_g = daily_good_of(i, d)
            active_l = [l for l in all_lines if actual_starts.get((i, l, d), 0) > 0]
            rem_g = tot_g
            for idx_l, l in enumerate(active_l):
                s_val = actual_starts[i, l, d]
                if idx_l == len(active_l) - 1:
                    g_val = rem_g
                else:
                    g_val = int(round(tot_g * s_val / tot_s))
                    rem_g -= g_val
                rows.append(
                    {
                        "day": d,
                        "line_id": l,
                        "stage": line_stage[l],
                        "item_id": i,
                        "start_qty": s_val,
                        "good_qty": g_val,
                    }
                )

    out_df = pd.DataFrame(
        rows, columns=["day", "line_id", "stage", "item_id", "start_qty", "good_qty"]
    )
    if not out_df.empty:
        out_df = out_df.sort_values(["day", "stage", "line_id", "item_id"]).reset_index(drop=True)
    return out_df


def evaluate_schedule(
    result: ScheduleResult,
    bundle: ODMDataBundle,
    realized_po_df: pd.DataFrame | None = None,
    baseline_schedule_df: pd.DataFrame | None = None,
    simulate_realized: bool = False,
    sap_total_cost_usd: float | None = None,
) -> EvaluationReport:
    """Compute executive ODM ERP KPIs, monetary disruption costs, order fulfillment, and inventory trajectories."""
    H = int(result.horizon_days)
    t0 = int(result.t0)
    eval_po_df = realized_po_df if realized_po_df is not None else result.effective_po_df

    if simulate_realized and realized_po_df is not None:
        sched_df = simulate_realized_execution(
            planned_schedule_df=result.schedule_df,
            bundle=bundle,
            realized_po_df=eval_po_df,
            horizon_days=H,
        )
    else:
        sched_df = result.schedule_df.copy()

    items_df = bundle.items
    bom_df = bundle.bom
    lines_df = bundle.lines
    orders_df = bundle.orders

    info = items_df.set_index("item_id")
    typ = info["type"].to_dict()
    oh = info["on_hand"].fillna(0).astype(int).to_dict()
    lag = info["transfer_lag"].fillna(0).astype(int).to_dict()
    hold_cost = info["unit_holding_cost"].fillna(0.0).astype(float).to_dict()
    chg_loss = dict(zip(lines_df["line_id"], lines_df["changeover_loss_units"].astype(int)))

    # Lookup daily starts and good output per (item_id, day)
    starts_by_id_day: dict[tuple[str, int], int] = {}
    good_by_id_day: dict[tuple[str, int], int] = {}
    starts_by_ild: dict[tuple[str, str, int], int] = {}

    for r in sched_df.itertuples(index=False):
        i, l, d = str(r.item_id), str(r.line_id), int(r.day)
        s_q, g_q = int(r.start_qty), int(r.good_qty)
        starts_by_id_day[i, d] = starts_by_id_day.get((i, d), 0) + s_q
        good_by_id_day[i, d] = good_by_id_day.get((i, d), 0) + g_q
        starts_by_ild[i, l, d] = starts_by_ild.get((i, l, d), 0) + s_q

    # 1 & 2. Shipment-Level Fulfillment (partial_allowed = 0 full-shipment OTD per shipment_id),
    #        Tier OTD%, and Contractual SLA Late-Penalty Cost ($)
    ship_df, _ = build_effective_shipments_table(bundle)
    has_daily_pen = (
        "penalty_usd_unit_day" in ship_df.columns
        and not ship_df.empty
        and (ship_df["penalty_usd_unit_day"].fillna(0.0).astype(float) > 0.0).any()
    )

    sorted_ships = (
        ship_df.sort_values(
            by=["eff_due_day", "priority_weight", "late_penalty_per_unit", "shipment_id"],
            ascending=[True, False, False, True],
        ).reset_index(drop=True)
        if not ship_df.empty
        else ship_df.copy()
    )

    # Resolve solver shipment allocation map (falling back to 1-to-1 order_ot_alloc when synthesized)
    cand_ot_map: dict[str, int] = dict(result.shipment_ot_alloc) if result.shipment_ot_alloc else dict(result.order_ot_alloc)
    cand_fl_map: dict[str, int] = dict(result.shipment_fill_alloc) if result.shipment_fill_alloc else dict(result.order_fill_alloc)

    use_solver_alloc = False
    if (
        not simulate_realized
        and cand_ot_map
        and not sorted_ships.empty
        and set(sorted_ships["shipment_id"].astype(str)).issubset(cand_ot_map.keys())
    ):
        alloc_valid = True
        for f, f_grp in sorted_ships.groupby("fg_id"):
            f_str = str(f)
            cum_end = oh.get(f_str, 0) + sum(good_by_id_day.get((f_str, tau), 0) for tau in range(H))
            tot_fill = 0
            for r_chk in f_grp.itertuples(index=False):
                sid_c = str(r_chk.shipment_id)
                q_c = int(r_chk.ship_qty)
                is_part_c = bool(getattr(r_chk, "partial_allowed", True))
                ot_c = int(cand_ot_map.get(sid_c, 0))
                fl_c = int(cand_fl_map.get(sid_c, ot_c))
                if not (0 <= ot_c <= fl_c <= q_c):
                    alloc_valid = False
                    break
                if not is_part_c and (ot_c not in (0, q_c) or fl_c not in (0, q_c)):
                    alloc_valid = False
                    break
                tot_fill += fl_c
            if not alloc_valid or tot_fill > cum_end:
                alloc_valid = False
                break
            for eff_cut in sorted(f_grp["eff_due_day"].astype(int).unique()):
                cut_d = min(eff_cut, H - 1)
                cum_cut = oh.get(f_str, 0) + sum(
                    good_by_id_day.get((f_str, tau), 0) for tau in range(cut_d + 1)
                )
                req_cut = sum(
                    int(cand_ot_map[str(sid_c)])
                    for sid_c in f_grp[f_grp["eff_due_day"] <= eff_cut]["shipment_id"]
                )
                if req_cut > cum_cut:
                    alloc_valid = False
                    break
            if not alloc_valid:
                break
        use_solver_alloc = alloc_valid

    ship_ot_resolved: dict[str, int] = {}
    ship_fill_resolved: dict[str, int] = {}
    if use_solver_alloc:
        for r_sh in sorted_ships.itertuples(index=False):
            sid = str(r_sh.shipment_id)
            ot_v = int(cand_ot_map[sid])
            ship_ot_resolved[sid] = ot_v
            ship_fill_resolved[sid] = int(cand_fl_map.get(sid, ot_v))
    else:
        fg_shipped_on_time: dict[str, int] = {}
        for r_sh in sorted_ships.itertuples(index=False):
            sid = str(r_sh.shipment_id)
            f = str(r_sh.fg_id)
            qty_s = int(r_sh.ship_qty)
            is_part = bool(getattr(r_sh, "partial_allowed", True))
            eff_due_d = min(int(r_sh.eff_due_day), H - 1)

            cum_good_due = oh.get(f, 0) + sum(
                good_by_id_day.get((f, tau), 0) for tau in range(eff_due_d + 1)
            )
            rem_due = max(0, cum_good_due - fg_shipped_on_time.get(f, 0))
            if not is_part:
                ot_units = qty_s if rem_due >= qty_s else 0
            else:
                ot_units = min(qty_s, rem_due)
            fg_shipped_on_time[f] = fg_shipped_on_time.get(f, 0) + ot_units
            ship_ot_resolved[sid] = ot_units

        fg_rem_end_pool: dict[str, int] = {}
        for f_val in sorted_ships["fg_id"].astype(str).unique() if not sorted_ships.empty else []:
            cum_end_f = oh.get(f_val, 0) + sum(good_by_id_day.get((f_val, tau), 0) for tau in range(H))
            fg_rem_end_pool[f_val] = max(0, cum_end_f - fg_shipped_on_time.get(f_val, 0))

        for r_sh in sorted_ships.itertuples(index=False):
            sid = str(r_sh.shipment_id)
            f = str(r_sh.fg_id)
            qty_s = int(r_sh.ship_qty)
            is_part = bool(getattr(r_sh, "partial_allowed", True))
            ot_units = ship_ot_resolved[sid]
            if ot_units == qty_s:
                fill_units = qty_s
            elif not is_part:
                if fg_rem_end_pool.get(f, 0) >= qty_s:
                    fill_units = qty_s
                    fg_rem_end_pool[f] = fg_rem_end_pool.get(f, 0) - qty_s
                else:
                    fill_units = 0
            else:
                extra = min(qty_s - ot_units, fg_rem_end_pool.get(f, 0))
                fill_units = ot_units + extra
                fg_rem_end_pool[f] = fg_rem_end_pool.get(f, 0) - extra
            ship_fill_resolved[sid] = fill_units

    # Compute exact full-shipment projected completion day per shipment_id
    # On-time shipments claim cumulative FG supply first so their completion day <= eff_due_day
    ship_completion_map: dict[str, int | None] = {}
    if not sorted_ships.empty:
        claim_df = sorted_ships.copy()
        claim_df["_ot_priority"] = claim_df["shipment_id"].map(
            lambda s: 0 if ship_ot_resolved.get(str(s), 0) > 0 else 1
        )
        claim_df = claim_df.sort_values(
            by=["_ot_priority", "eff_due_day", "priority_weight", "shipment_id"],
            ascending=[True, True, False, True],
        )
        cum_claimed_fg: dict[str, int] = {}
        for r_cl in claim_df.itertuples(index=False):
            sid = str(r_cl.shipment_id)
            f = str(r_cl.fg_id)
            qty_s = int(r_cl.ship_qty)
            need_cum = cum_claimed_fg.get(f, 0) + qty_s
            cum_claimed_fg[f] = need_cum

            running = oh.get(f, 0)
            if running >= need_cum:
                ship_completion_map[sid] = 0
                continue
            found_d: int | None = None
            for d_step in range(H):
                running += good_by_id_day.get((f, d_step), 0)
                if running >= need_cum:
                    found_d = d_step
                    break
            ship_completion_map[sid] = found_d

    ship_rows = []
    for r_sh in sorted_ships.itertuples(index=False):
        sid = str(r_sh.shipment_id)
        oid = str(r_sh.order_id)
        f = str(r_sh.fg_id)
        qty_s = int(r_sh.ship_qty)
        raw_due = int(getattr(r_sh, "etd_day", r_sh.due_day))
        test_days = int(getattr(r_sh, "testing_lead_days", 0))
        customs_days = int(getattr(r_sh, "customs_lead_days", 0))
        eff_due_raw = int(r_sh.eff_due_day)
        is_part = bool(getattr(r_sh, "partial_allowed", True))

        ot_units = ship_ot_resolved[sid]
        fill_units = ship_fill_resolved[sid]
        short_on_time = qty_s - ot_units
        delivered_ot = short_on_time == 0
        comp_day = ship_completion_map.get(sid)

        if delivered_ot:
            days_late = 0
            sla_cost = 0.0
        else:
            days_late = (
                max(1, int(comp_day) - eff_due_raw)
                if comp_day is not None
                else max(1, H - min(eff_due_raw, H - 1))
            )
            if has_daily_pen:
                pen_day = float(getattr(r_sh, "penalty_usd_unit_day", r_sh.late_penalty_per_unit))
                sla_cost = round(pen_day * short_on_time * days_late, 2)
            else:
                sla_cost = round(float(r_sh.late_penalty_per_unit) * short_on_time, 2)

        ship_rows.append(
            {
                "shipment_id": sid,
                "order_id": oid,
                "customer_id": str(r_sh.customer_id),
                "customer_tier": str(r_sh.customer_tier),
                "fg_id": f,
                "ship_qty": qty_s,
                "qty": qty_s,
                "due_day": raw_due,
                "raw_delivery_due_day": raw_due,
                "testing_lead_days": test_days,
                "customs_lead_days": customs_days,
                "effective_assembly_due_day": eff_due_raw,
                "projected_completion_day": comp_day,
                "partial_allowed": is_part,
                "evaluation_unit": str(getattr(r_sh, "evaluation_unit", "shipment_id")),
                "delivered_on_time": delivered_ot,
                "on_time_units": ot_units,
                "late_or_unfilled_units": short_on_time,
                "horizon_filled_units": fill_units,
                "days_late": days_late,
                "fill_rate_pct": round(100.0 * ot_units / qty_s, 1) if qty_s > 0 else 100.0,
                "sla_penalty_cost": sla_cost,
            }
        )

    shipment_fulfillment_df = (
        pd.DataFrame(ship_rows).sort_values("shipment_id").reset_index(drop=True)
        if ship_rows
        else pd.DataFrame(
            columns=[
                "shipment_id",
                "order_id",
                "customer_id",
                "customer_tier",
                "fg_id",
                "ship_qty",
                "qty",
                "due_day",
                "raw_delivery_due_day",
                "testing_lead_days",
                "customs_lead_days",
                "effective_assembly_due_day",
                "projected_completion_day",
                "partial_allowed",
                "delivered_on_time",
                "on_time_units",
                "late_or_unfilled_units",
                "horizon_filled_units",
                "days_late",
                "fill_rate_pct",
                "sla_penalty_cost",
            ]
        )
    )

    # Roll up shipment fulfillment to order_fulfillment_df for backward-compatible order-level consumers
    orders_eval = orders_df.copy()
    orders_eval["eff_due_day"] = compute_effective_due_series(orders_eval)
    ship_by_oid: dict[str, pd.DataFrame] = (
        {str(k): grp for k, grp in shipment_fulfillment_df.groupby("order_id")}
        if not shipment_fulfillment_df.empty
        else {}
    )
    order_rows = []
    for r in orders_eval.itertuples(index=False):
        oid = str(r.order_id)
        qty_o = int(r.qty)
        raw_due = int(getattr(r, "etd_day", r.due_day))
        test_days = int(getattr(r, "testing_lead_days", 0))
        customs_days = int(getattr(r, "customs_lead_days", 0))
        eff_due_raw = int(r.eff_due_day)

        s_grp = ship_by_oid.get(oid)
        if s_grp is not None and not s_grp.empty:
            ot_units = int(s_grp["on_time_units"].sum())
            short_on_time = int(s_grp["late_or_unfilled_units"].sum())
            fill_units = int(s_grp["horizon_filled_units"].sum())
            sla_cost = round(float(s_grp["sla_penalty_cost"].sum()), 2)
            ship_tot = int(len(s_grp))
            ship_ot_cnt = int(s_grp["delivered_on_time"].sum())
            max_late = int(s_grp["days_late"].max())
        else:
            ot_units = 0
            short_on_time = qty_o
            fill_units = 0
            sla_cost = round(float(r.late_penalty_per_unit) * qty_o, 2)
            ship_tot = 0
            ship_ot_cnt = 0
            max_late = 0

        order_rows.append(
            {
                "order_id": oid,
                "customer_id": str(r.customer_id),
                "customer_tier": str(r.customer_tier),
                "fg_id": str(r.fg_id),
                "qty": qty_o,
                "due_day": raw_due,
                "raw_delivery_due_day": raw_due,
                "testing_lead_days": test_days,
                "customs_lead_days": customs_days,
                "effective_assembly_due_day": eff_due_raw,
                "on_time_units": ot_units,
                "late_or_unfilled_units": short_on_time,
                "horizon_filled_units": fill_units,
                "fill_rate_pct": round(100.0 * ot_units / qty_o, 1) if qty_o > 0 else 100.0,
                "sla_penalty_cost": sla_cost,
                "shipments_total": ship_tot,
                "shipments_on_time": ship_ot_cnt,
                "max_days_late": max_late,
            }
        )

    order_fulfillment_df = (
        pd.DataFrame(order_rows).sort_values("order_id").reset_index(drop=True)
        if order_rows
        else pd.DataFrame()
    )

    total_shipments_cnt = int(len(shipment_fulfillment_df))
    on_time_shipments_cnt = (
        int(shipment_fulfillment_df["delivered_on_time"].sum())
        if not shipment_fulfillment_df.empty
        else 0
    )
    shipment_count_otd_pct = (
        round(100.0 * on_time_shipments_cnt / total_shipments_cnt, 2)
        if total_shipments_cnt > 0
        else 100.0
    )

    total_demand = (
        int(shipment_fulfillment_df["ship_qty"].sum())
        if not shipment_fulfillment_df.empty
        else 0
    )
    total_ot = (
        int(shipment_fulfillment_df["on_time_units"].sum())
        if not shipment_fulfillment_df.empty
        else 0
    )
    overall_otd_pct = round(100.0 * total_ot / total_demand, 2) if total_demand > 0 else 100.0
    total_sla_cost = (
        round(float(shipment_fulfillment_df["sla_penalty_cost"].sum()), 2)
        if not shipment_fulfillment_df.empty
        else 0.0
    )

    tier_otd: dict[str, float] = {}
    for tier in ("VIP", "STD", "ECO"):
        sub = (
            shipment_fulfillment_df[shipment_fulfillment_df["customer_tier"] == tier]
            if not shipment_fulfillment_df.empty
            else pd.DataFrame()
        )
        t_qty = int(sub["ship_qty"].sum()) if not sub.empty else 0
        t_ot = int(sub["on_time_units"].sum()) if not sub.empty else 0
        tier_otd[tier] = round(100.0 * t_ot / t_qty, 2) if t_qty > 0 else 100.0

    # 3. Shared-BOM Utilization (%) & Daily Inventory Holding Cost ($)
    arr_col = (
        "effective_arrival_day"
        if "effective_arrival_day" in eval_po_df.columns
        else "planned_arrival_day"
    )
    parent_counts = bom_df.groupby("child_id")["parent_id"].nunique()
    shared_children = set(parent_counts[parent_counts >= 2].index.astype(str).tolist())

    bom_parents_map: dict[str, list[tuple[str, int]]] = {}
    for r in bom_df.itertuples(index=False):
        bom_parents_map.setdefault(str(r.child_id), []).append((str(r.parent_id), int(r.qty_per)))

    inv_rows = []
    total_holding_cost = 0.0
    shared_consumed_total = 0
    shared_supply_total = 0

    # Pre-aggregate PO arrivals and FG on-time due shipments in O(N + H)
    po_pre_by_item: dict[str, int] = {}
    po_day_by_item: dict[str, list[int]] = {}
    for r_po in eval_po_df.itertuples(index=False):
        k_po = str(r_po.item_id)
        arr_d = int(getattr(r_po, arr_col))
        q_po = int(r_po.qty)
        if arr_d <= 0:
            po_pre_by_item[k_po] = po_pre_by_item.get(k_po, 0) + q_po
        elif arr_d < H:
            arr_list = po_day_by_item.setdefault(k_po, [0] * H)
            arr_list[arr_d] += q_po

    fg_shipped_by_day: dict[str, list[int]] = {}
    fg_shipped_pre: dict[str, int] = {}
    for r_sf in shipment_fulfillment_df.itertuples(index=False):
        k_fg = str(r_sf.fg_id)
        due_d = int(r_sf.due_day)
        ot_q = int(r_sf.on_time_units)
        if due_d <= 0:
            fg_shipped_pre[k_fg] = fg_shipped_pre.get(k_fg, 0) + ot_q
        elif due_d < H:
            s_list = fg_shipped_by_day.setdefault(k_fg, [0] * H)
            s_list[due_d] += ot_q

    for item_id in info.index:
        k = str(item_id)
        k_type = typ[k]
        k_oh = oh.get(k, 0)
        k_hold = hold_cost[k]
        k_parents = bom_parents_map.get(k, [])
        k_po_days = po_day_by_item.get(k)
        k_fg_ship_days = fg_shipped_by_day.get(k)

        if k in shared_children:
            tot_cons_k = sum(
                q_per * starts_by_id_day.get((p_id, d), 0)
                for d in range(H)
                for (p_id, q_per) in k_parents
            )
            tot_po_k = po_pre_by_item.get(k, 0) + (sum(k_po_days) if k_po_days is not None else 0)
            tot_sup_k = (
                k_oh
                + tot_po_k
                + (
                    sum(good_by_id_day.get((k, d), 0) for d in range(H - lag.get(k, 0)))
                    if k_type == "SF"
                    else 0
                )
            )
            shared_consumed_total += tot_cons_k
            shared_supply_total += tot_sup_k

        # Track daily end-of-day physical inventory in O(H)
        cum_po = po_pre_by_item.get(k, 0)
        cum_prod = 0
        cum_cons = 0
        due_shipped = fg_shipped_pre.get(k, 0)
        is_shared = k in shared_children

        for d in range(H):
            if d > 0 and k_po_days is not None:
                cum_po += k_po_days[d]
            if k_type in ("RM", "SF"):
                if k_type == "SF":
                    cum_prod += good_by_id_day.get((k, d), 0)
                for p_id, q_per in k_parents:
                    cum_cons += q_per * starts_by_id_day.get((p_id, d), 0)
                eod_inv = max(0, k_oh + cum_po + cum_prod - cum_cons)
            else:
                cum_prod += good_by_id_day.get((k, d), 0)
                if d > 0 and k_fg_ship_days is not None:
                    due_shipped += k_fg_ship_days[d]
                eod_inv = max(0, k_oh + cum_prod - due_shipped)

            daily_h_cost = k_hold * eod_inv
            total_holding_cost += daily_h_cost
            inv_rows.append(
                {
                    "day": d,
                    "item_id": k,
                    "type": k_type,
                    "is_shared_bom": is_shared,
                    "eod_inventory": eod_inv,
                    "holding_cost": round(daily_h_cost, 2),
                }
            )

    inventory_trajectory_df = pd.DataFrame(inv_rows)
    shared_bom_util_pct = (
        round(100.0 * shared_consumed_total / shared_supply_total, 2)
        if shared_supply_total > 0
        else 0.0
    )

    # 4. Model Changeovers (intra-day + inter-day switches across active days), Capacity Lost & Monetary Cost
    intra_changeovers = 0
    inter_switches = 0
    capacity_lost_units = 0
    total_changeover_cost = 0.0
    prod_items = [str(i) for i in info.index if typ[i] in ("SF", "FG")]

    chg_cost_map: dict[str, float] = {}
    for r_l in lines_df.itertuples(index=False):
        lid_l = str(r_l.line_id)
        chg_cost_map[lid_l] = float(
            getattr(r_l, "changeover_cost", getattr(r_l, "cost_per_changeover_usd", 17000.0))
        )

    for r_line in lines_df.itertuples(index=False):
        l = str(r_line.line_id)
        l_stage = str(r_line.stage)
        compat = [i for i in prod_items if typ[i] == l_stage]
        cost_per_sw = chg_cost_map.get(l, 17000.0)
        prev_active: set[str] = set()
        for d in range(H):
            curr_active = {i for i in compat if starts_by_ild.get((i, l, d), 0) > 0}
            if not curr_active:
                continue
            c_intra_ld = max(0, len(curr_active) - 1)
            c_inter_ld = len(curr_active - prev_active) if prev_active else 0
            intra_changeovers += c_intra_ld
            inter_switches += c_inter_ld
            capacity_lost_units += chg_loss[l] * c_intra_ld
            total_changeover_cost += cost_per_sw * (c_intra_ld + c_inter_ld)
            prev_active = curr_active

    total_changeovers = intra_changeovers + inter_switches
    total_changeover_cost = round(total_changeover_cost, 2)
    total_holding_cost_rounded = round(total_holding_cost, 2)
    total_disruption_cost = round(total_changeover_cost + total_sla_cost + total_holding_cost_rounded, 2)
    cost_saved_vs_sap = (
        round(float(sap_total_cost_usd) - total_disruption_cost, 2)
        if sap_total_cost_usd is not None
        else 0.0
    )

    # 5. Schedule Stability Index (SSI%) over active window [t0, H - 1]
    if baseline_schedule_df is None or baseline_schedule_df.empty:
        ssi_pct = 100.0
    else:
        base_ild: dict[tuple[str, str, int], int] = {}
        for r in baseline_schedule_df.itertuples(index=False):
            key = (str(r.item_id), str(r.line_id), int(r.day))
            base_ild[key] = base_ild.get(key, 0) + int(r.start_qty)

        all_keys = {k for k in set(starts_by_ild.keys()) | set(base_ild.keys()) if k[2] >= t0}
        abs_diff = sum(abs(starts_by_ild.get(k, 0) - base_ild.get(k, 0)) for k in all_keys)
        vol_sum = sum(starts_by_ild.get(k, 0) + base_ild.get(k, 0) for k in all_keys)
        ssi_pct = round(100.0 * (1.0 - abs_diff / vol_sum), 2) if vol_sum > 0 else 100.0

    weekly_ref = evaluate_weekly_plan_adherence(
        schedule_df=sched_df,
        production_plan_df=bundle.production_plan,
        horizon_days=H,
    )

    kpi_summary: dict[str, float | int | str] = {
        "Scenario": result.scenario_name,
        "Short_Code": result.short_code,
        "Arrival_Policy": result.arrival_mode.upper(),
        "Evaluation_Policy": str(getattr(bundle, "partial_delivery_policy", "strict_shipment")),
        "OTD_Pct": overall_otd_pct,
        "Shipment_OTD_Pct": shipment_count_otd_pct,
        "On_Time_Shipments": on_time_shipments_cnt,
        "Total_Shipments": total_shipments_cnt,
        "VIP_OTD_Pct": tier_otd["VIP"],
        "STD_OTD_Pct": tier_otd["STD"],
        "ECO_OTD_Pct": tier_otd["ECO"],
        "SLA_Penalty_Cost_USD": total_sla_cost,
        "Changeover_Cost_USD": total_changeover_cost,
        "Shared_BOM_Util_Pct": shared_bom_util_pct,
        "Holding_Cost_USD": total_holding_cost_rounded,
        "Total_Disruption_Cost_USD": total_disruption_cost,
        "Cost_Saved_vs_SAP_USD": cost_saved_vs_sap,
        "Total_Changeovers": total_changeovers,
        "Changeover_Cap_Lost_Units": capacity_lost_units,
        "Schedule_Stability_Pct": ssi_pct,
        "Solver_Runtime_Sec": result.runtime_sec,
    }
    if weekly_ref is not None:
        kpi_summary["Weekly_Target_Attainment_Pct"] = float(weekly_ref["weekly_target_attainment_pct"])
        kpi_summary["Weekly_Target_Total_Units"] = int(weekly_ref["weekly_target_total_units"])
        kpi_summary["Weekly_Actual_FG_Units"] = int(weekly_ref["actual_fg_good_units"])

    return EvaluationReport(
        scenario_name=result.scenario_name,
        short_code=result.short_code,
        kpi_summary=kpi_summary,
        order_fulfillment_df=order_fulfillment_df,
        inventory_trajectory_df=inventory_trajectory_df,
        executed_schedule_df=sched_df,
        shipment_fulfillment_df=shipment_fulfillment_df,
    )


def evaluate_weekly_plan_adherence(
    schedule_df: pd.DataFrame,
    production_plan_df: pd.DataFrame | None,
    horizon_days: int,
) -> dict[str, object] | None:
    """Evaluate how closely a schedule meets ``input_production -> production_plan`` as a weekly reference target.

    Treats ``production_plan`` strictly as an aggregated weekly reference target (NOT a literal SAP
    shop-floor schedule), computing per-(week, fg_id) planned vs. actual good FG units and overall
    weekly target attainment (%).
    """
    if production_plan_df is None or production_plan_df.empty:
        return None

    w_col = "week_start_day" if "week_start_day" in production_plan_df.columns else "week_start"
    target_map: dict[tuple[int, str], int] = {}
    for r in production_plan_df.itertuples(index=False):
        fg_id = str(r.fg_id).strip()
        w_start = int(getattr(r, w_col, 0))
        if w_start >= horizon_days:
            continue
        w_idx = max(0, w_start) // 7
        qty_t = int(getattr(r, "planned_good_qty", 0))
        if qty_t > 0:
            target_map[w_idx, fg_id] = target_map.get((w_idx, fg_id), 0) + qty_t

    if not target_map:
        return None

    actual_map: dict[tuple[int, str], int] = {}
    total_actual_fg = 0
    if not schedule_df.empty:
        fg_sched = schedule_df[schedule_df["stage"] == "FG"]
        for r in fg_sched.itertuples(index=False):
            d_val = int(r.day)
            if 0 <= d_val < horizon_days:
                w_idx = d_val // 7
                fg_id = str(r.item_id)
                g_val = int(r.good_qty)
                actual_map[w_idx, fg_id] = actual_map.get((w_idx, fg_id), 0) + g_val
                total_actual_fg += g_val

    rows = []
    tot_target = 0
    tot_attained = 0
    abs_devs: list[int] = []
    all_keys = sorted(set(target_map.keys()) | set(actual_map.keys()))
    for w_idx, fg_id in all_keys:
        t_q = target_map.get((w_idx, fg_id), 0)
        a_q = actual_map.get((w_idx, fg_id), 0)
        tot_target += t_q
        tot_attained += min(a_q, t_q)
        if t_q > 0:
            abs_devs.append(abs(a_q - t_q))
        rows.append(
            {
                "week_idx": w_idx,
                "week_start_day": w_idx * 7,
                "fg_id": fg_id,
                "planned_good_qty": t_q,
                "actual_good_qty": a_q,
                "deviation_units": a_q - t_q,
            }
        )

    attainment_pct = round(100.0 * tot_attained / tot_target, 2) if tot_target > 0 else 100.0
    mean_abs_dev = round(sum(abs_devs) / len(abs_devs), 2) if abs_devs else 0.0
    return {
        "weekly_target_total_units": int(tot_target),
        "actual_fg_good_units": int(total_actual_fg),
        "weekly_target_attainment_pct": attainment_pct,
        "mean_weekly_abs_deviation_units": mean_abs_dev,
        "weekly_breakdown_df": pd.DataFrame(rows),
    }


def build_comparison_table(reports: list[EvaluationReport]) -> pd.DataFrame:
    """Compile a clean executive KPI comparison DataFrame across scenarios and baselines."""
    return pd.DataFrame([rep.kpi_summary for rep in reports])
