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

from dataclasses import dataclass

import pandas as pd

from src.solver.cpsat_rescheduler import (
    ODMDataBundle,
    ScheduleResult,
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

    def daily_starts_of(item_id: str, day: int) -> int:
        return sum(actual_starts.get((item_id, l, day), 0) for l in all_lines)

    def daily_good_of(item_id: str, day: int) -> int:
        return (yld[item_id] * daily_starts_of(item_id, day)) // 100

    def avail_child_on_day(child_id: str, day: int) -> int:
        sup = exo_sup[child_id][day]
        if typ[child_id] == "SF":
            upto = day - lag[child_id]
            if upto >= 0:
                sup += sum(daily_good_of(child_id, tau) for tau in range(upto + 1))
        used = sum(
            q_per * daily_starts_of(p_id, tau)
            for tau in range(day + 1)
            for (p_id, q_per) in bom_parents.get(child_id, [])
        )
        return max(0, sup - used)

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
                        # Prioritize today's planned items first if no backlog, else backlog first
                        candidates.append((i, tot_req))

                active_count = 0
                used_on_line = 0
                used_sec_on_line = 0
                day_sec = avail_sec.get((l, d), 0) if use_time_cap else 0
                for i, req_qty in candidates:
                    # Check line capacity after intra-day changeover loss
                    next_chg_count = active_count  # 0 for 1st item, 1 for 2nd item, etc.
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
                        used_on_line += run_qty
                        if use_time_cap:
                            used_sec_on_line += run_qty * sec_per_unit[i]
                        active_count += 1
                    backlog[i, l] = req_qty - run_qty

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

    # 1 & 2. EDF Order Fulfillment (against effective_assembly_due_day), Tier OTD%, and SLA Cost ($)
    # Prefer solver-verified CP-SAT order allocation when non-simulated and physically EDF-backed;
    # otherwise fall back to deterministic effective-EDF + priority greedy allocation.
    order_rows = []
    fg_shipped_on_time: dict[str, int] = {}
    fg_shipped_total: dict[str, int] = {}

    orders_eval = orders_df.copy()
    orders_eval["eff_due_day"] = compute_effective_due_series(orders_eval)
    sorted_orders = orders_eval.sort_values(
        by=["eff_due_day", "priority_weight", "late_penalty_per_unit", "order_id"],
        ascending=[True, False, False, True],
    )

    use_solver_alloc = False
    if (
        not simulate_realized
        and result.order_ot_alloc
        and set(orders_eval["order_id"].astype(str)).issubset(result.order_ot_alloc.keys())
    ):
        # Independently verify cumulative EDF & horizon physical backing before accepting solver allocation
        alloc_valid = True
        for f, f_grp in orders_eval.groupby("fg_id"):
            f_str = str(f)
            cum_end = oh.get(f_str, 0) + sum(good_by_id_day.get((f_str, tau), 0) for tau in range(H))
            tot_fill = 0
            for r_chk in f_grp.itertuples(index=False):
                oid_c = str(r_chk.order_id)
                ot_c = int(result.order_ot_alloc.get(oid_c, 0))
                fl_c = int(result.order_fill_alloc.get(oid_c, ot_c))
                if not (0 <= ot_c <= fl_c <= int(r_chk.qty)):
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
                    int(result.order_ot_alloc[str(oid_c)])
                    for oid_c in f_grp[f_grp["eff_due_day"] <= eff_cut]["order_id"]
                )
                if req_cut > cum_cut:
                    alloc_valid = False
                    break
            if not alloc_valid:
                break
        use_solver_alloc = alloc_valid

    for r in sorted_orders.itertuples(index=False):
        oid = str(r.order_id)
        f = str(r.fg_id)
        qty_o = int(r.qty)
        raw_due = int(getattr(r, "etd_day", r.due_day))
        test_days = int(getattr(r, "testing_lead_days", 0))
        customs_days = int(getattr(r, "customs_lead_days", 0))
        eff_due_raw = int(r.eff_due_day)
        eff_due_d = min(eff_due_raw, H - 1)

        if use_solver_alloc:
            ot_units = int(result.order_ot_alloc[oid])
            fill_units = int(result.order_fill_alloc.get(oid, ot_units))
        else:
            cum_good_due = oh.get(f, 0) + sum(good_by_id_day.get((f, tau), 0) for tau in range(eff_due_d + 1))
            rem_due = max(0, cum_good_due - fg_shipped_on_time.get(f, 0))
            ot_units = min(qty_o, rem_due)
            fg_shipped_on_time[f] = fg_shipped_on_time.get(f, 0) + ot_units

            cum_good_end = oh.get(f, 0) + sum(good_by_id_day.get((f, tau), 0) for tau in range(H))
            rem_end = max(0, cum_good_end - fg_shipped_total.get(f, 0))
            # Ensure total fulfilled >= on-time fulfilled
            fill_units = max(ot_units, min(qty_o, rem_end))
            fg_shipped_total[f] = fg_shipped_total.get(f, 0) + fill_units

        short_on_time = qty_o - ot_units
        sla_cost = round(float(r.late_penalty_per_unit) * short_on_time, 2)

        order_rows.append(
            {
                "order_id": oid,
                "customer_id": str(r.customer_id),
                "customer_tier": str(r.customer_tier),
                "fg_id": f,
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
            }
        )

    order_fulfillment_df = pd.DataFrame(order_rows).sort_values("order_id").reset_index(drop=True)

    total_demand = int(order_fulfillment_df["qty"].sum())
    total_ot = int(order_fulfillment_df["on_time_units"].sum())
    overall_otd_pct = round(100.0 * total_ot / total_demand, 2) if total_demand > 0 else 100.0
    total_sla_cost = round(float(order_fulfillment_df["sla_penalty_cost"].sum()), 2)

    tier_otd: dict[str, float] = {}
    for tier in ("VIP", "STD", "ECO"):
        sub = order_fulfillment_df[order_fulfillment_df["customer_tier"] == tier]
        t_qty = int(sub["qty"].sum())
        t_ot = int(sub["on_time_units"].sum())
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
    for r_of in order_fulfillment_df.itertuples(index=False):
        k_fg = str(r_of.fg_id)
        due_d = int(r_of.due_day)
        ot_q = int(r_of.on_time_units)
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

    kpi_summary: dict[str, float | int | str] = {
        "Scenario": result.scenario_name,
        "Short_Code": result.short_code,
        "Arrival_Policy": result.arrival_mode.upper(),
        "OTD_Pct": overall_otd_pct,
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

    return EvaluationReport(
        scenario_name=result.scenario_name,
        short_code=result.short_code,
        kpi_summary=kpi_summary,
        order_fulfillment_df=order_fulfillment_df,
        inventory_trajectory_df=inventory_trajectory_df,
        executed_schedule_df=sched_df,
    )


def build_comparison_table(reports: list[EvaluationReport]) -> pd.DataFrame:
    """Compile a clean executive KPI comparison DataFrame across scenarios and baselines."""
    return pd.DataFrame([rep.kpi_summary for rep in reports])
