"""Benchmark Baselines for ODM TV Two-Stage Production Rescheduling.

Maintains the canonical baselines required by ``docs/PLANNING.md`` and ``AGENTS.md``:
  1. Legacy SAP Static (``SAP_Deadline_Volume`` — static raw due-date + total client volume
     dispatch without changeover batching or pre-ship buffer shift, executed against realized
     shop-floor material delays)
  2. FCFS (First-Come, First-Served Rule-Based Dispatching)
  3. EDD / VIP-Priority Dispatching (Heuristic Shop-Floor Priority Rule)
  4. Naive Deterministic CP-SAT (Point Forecast without Tail Risk Buffer or Fairness)
"""

from __future__ import annotations

import math
import time
from typing import Literal

import pandas as pd

from src.solver.cpsat_rescheduler import (
    ArrivalMode,
    ODMDataBundle,
    ScenarioWeights,
    ScheduleResult,
    _extract_baseline_lookup,
    _is_frozen_window_material_feasible,
    build_time_capacity_lookup,
    compute_effective_due_series,
    compute_effective_po_arrivals,
    solve_cpsat_schedule,
)


def _run_greedy_two_stage_dispatcher(
    bundle: ODMDataBundle,
    sorted_orders: pd.DataFrame,
    scenario_name: str,
    short_code: str,
    po_predictions: pd.DataFrame | None = None,
    arrival_mode: ArrivalMode = "p50",
    t0: int = 0,
    horizon_days: int | None = None,
    baseline_schedule_df: pd.DataFrame | None = None,
    disruption_delays: dict[str, int] | None = None,
    use_effective_due: bool = True,
    lot_size: int = 1,
    separate_late_pass: bool = False,
) -> ScheduleResult:
    """Order-driven greedy two-stage shop-floor dispatcher preserving strict feasibility."""
    start_wall = time.perf_counter()

    items_df = bundle.items
    bom_df = bundle.bom
    lines_df = bundle.lines
    orders_df = bundle.orders
    raw_po_df = po_predictions if po_predictions is not None else bundle.po_arrivals

    H = int(horizon_days) if horizon_days is not None else int(orders_df["due_day"].max()) + 1
    H = max(H, int(orders_df["due_day"].max()) + 1)

    eff_po_df = compute_effective_po_arrivals(
        po_df=raw_po_df,
        arrival_mode=arrival_mode,
        t0=t0,
        disruption_delays=disruption_delays,
    )

    info = items_df.set_index("item_id")
    typ = info["type"].to_dict()
    oh = info["on_hand"].fillna(0).astype(int).to_dict()
    yld = info["yield_pct"].fillna(100).astype(int).to_dict()
    lag = info["transfer_lag"].fillna(0).astype(int).to_dict()

    cap = dict(zip(lines_df["line_id"], lines_df["capacity_per_day"].astype(int)))
    chg_loss = dict(zip(lines_df["line_id"], lines_df["changeover_loss_units"].astype(int)))
    line_stage = dict(zip(lines_df["line_id"], lines_df["stage"].astype(str)))
    use_time_cap, avail_sec, sec_per_unit, chg_sec = build_time_capacity_lookup(bundle, H)
    capacity_mode = "seconds" if use_time_cap else "unit"

    lines_by_stage = {
        stage: [str(l) for l in lines_df[lines_df["stage"] == stage]["line_id"].tolist()]
        for stage in ("SF", "FG")
    }
    prod_items = [str(i) for i in info.index if typ[i] in ("SF", "FG")]

    bom_children: dict[str, list[tuple[str, int]]] = {}
    bom_parents: dict[str, list[tuple[str, int]]] = {}
    for r in bom_df.itertuples(index=False):
        p_id, c_id, q_per = str(r.parent_id), str(r.child_id), int(r.qty_per)
        bom_children.setdefault(p_id, []).append((c_id, q_per))
        bom_parents.setdefault(c_id, []).append((p_id, q_per))

    # Precompute exogenous supply matrix exo_sup[item_id][day]
    exo_sup: dict[str, list[int]] = {}
    for item_id in info.index:
        k = str(item_id)
        item_pos = eff_po_df[eff_po_df["item_id"] == k]
        exo_sup[k] = [
            oh.get(k, 0) + int(item_pos[item_pos["effective_arrival_day"] <= d]["qty"].sum())
            for d in range(H)
        ]

    starts: dict[tuple[str, str, int], int] = {
        (i, l, d): 0
        for i in prod_items
        for l in lines_by_stage[typ[i]]
        for d in range(H)
    }

    # O(1) incremental tracking arrays for starts, good output, and cumulative BOM balances
    daily_starts_arr: dict[str, list[int]] = {i: [0] * H for i in prod_items}
    daily_good_arr: dict[str, list[int]] = {i: [0] * H for i in prod_items}
    cum_sf_avail_arr: dict[str, list[int]] = {
        i: [0] * H for i in prod_items if typ[i] == "SF"
    }
    cum_consumed_arr: dict[str, list[int]] = {str(k): [0] * H for k in info.index}

    def _record_start_delta(item_id: str, line_id: str, day: int, delta: int) -> int:
        if delta == 0:
            return 0
        starts[item_id, line_id, day] += delta
        before_g = daily_good_arr[item_id][day]
        daily_starts_arr[item_id][day] += delta
        after_g = (yld[item_id] * daily_starts_arr[item_id][day]) // 100
        daily_good_arr[item_id][day] = after_g
        delta_g = after_g - before_g

        if delta_g != 0 and typ[item_id] == "SF":
            start_tau = day + lag[item_id]
            if start_tau < H:
                sf_arr = cum_sf_avail_arr[item_id]
                for tau in range(start_tau, H):
                    sf_arr[tau] += delta_g

        for child_id, q_per in bom_children.get(item_id, []):
            inc = q_per * delta
            c_arr = cum_consumed_arr[child_id]
            for tau in range(day, H):
                c_arr[tau] += inc
        return delta_g

    # Preserve frozen window [0, t0 - 1] when feasible
    base_lookup = _extract_baseline_lookup(baseline_schedule_df)
    if t0 > 0 and base_lookup and _is_frozen_window_material_feasible(bundle, eff_po_df, base_lookup, t0):
        for (i, l, d), val in base_lookup.items():
            if d < t0 and (i, l, d) in starts and int(val) > 0:
                _record_start_delta(i, l, d, int(val))

    def daily_starts_of(item_id: str, day: int) -> int:
        return daily_starts_arr[item_id][day]

    def daily_good_of(item_id: str, day: int) -> int:
        return daily_good_arr[item_id][day]

    def cum_avail_child(child_id: str, day: int) -> int:
        sup = exo_sup[child_id][day]
        if typ[child_id] == "SF":
            sup += cum_sf_avail_arr[child_id][day]
        return sup

    def cum_consumed_child(child_id: str, day: int) -> int:
        return cum_consumed_arr[child_id][day]

    def max_line_add(item_id: str, line_id: str, day: int) -> int:
        compat = [i for i in prod_items if typ[i] == line_stage[line_id]]
        active = [i for i in compat if starts[i, line_id, day] > 0]
        if item_id in active:
            intra_c = max(0, len(active) - 1)
        else:
            intra_c = len(active)  # 0 if empty, >=1 if adding another model
        if use_time_cap:
            day_sec = avail_sec.get((line_id, day), 0)
            if day_sec <= 0:
                return 0
            used_sec = sum(starts[i, line_id, day] * sec_per_unit[i] for i in compat)
            rem_sec = max(0, day_sec - used_sec - chg_sec[line_id] * intra_c)
            return rem_sec // sec_per_unit[item_id] if sec_per_unit[item_id] > 0 else 0
        used = sum(starts[i, line_id, day] for i in compat)
        return max(0, cap[line_id] - used - chg_loss[line_id] * intra_c)

    def max_mat_add(parent_id: str, day: int) -> int:
        bound = 10**9
        for child_id, q_per in bom_children.get(parent_id, []):
            exo_c = exo_sup[child_id]
            cons_c = cum_consumed_arr[child_id]
            sf_c = cum_sf_avail_arr[child_id] if typ[child_id] == "SF" else None
            min_slack = 10**9
            for tau in range(day, H):
                avail = exo_c[tau] + (sf_c[tau] if sf_c is not None else 0)
                slack = avail - cons_c[tau]
                if slack < min_slack:
                    min_slack = slack
                    if min_slack < q_per:
                        return 0
            bound = min(bound, max(0, min_slack // q_per))
        return bound

    L = max(1, int(lot_size))

    def schedule_item_by_cutoff(item_id: str, target_good_add: int, latest_day: int) -> int:
        """Greedily schedule starts of ``item_id`` across [t0, latest_day] to yield ``target_good_add``."""
        if target_good_add <= 0 or latest_day < t0:
            return 0
        achieved_good = 0
        stage_lines = lines_by_stage[typ[item_id]]

        for d in range(t0, min(latest_day, H - 1) + 1):
            still_needed_good = target_good_add - achieved_good
            if still_needed_good <= 0:
                break
            needed_starts = int(math.ceil(100.0 * still_needed_good / yld[item_id]))
            if L > 1:
                needed_starts = int(math.ceil(needed_starts / L)) * L

            # Prefer lines already set up for item_id on day d, then lines with most free capacity
            ordered_lines = sorted(
                stage_lines,
                key=lambda l: (starts[item_id, l, d] > 0, max_line_add(item_id, l, d)),
                reverse=True,
            )
            for l in ordered_lines:
                if needed_starts <= 0:
                    break
                raw_cap = min(needed_starts, max_line_add(item_id, l, d), max_mat_add(item_id, d))
                add_cap = (raw_cap // L) * L if L > 1 else raw_cap
                if add_cap > 0:
                    delta_g = _record_start_delta(item_id, l, d, add_cap)
                    achieved_good += delta_g
                    still_needed_good = target_good_add - achieved_good
                    if still_needed_good > 0:
                        ns = int(math.ceil(100.0 * still_needed_good / yld[item_id]))
                        needed_starts = int(math.ceil(ns / L)) * L if L > 1 else ns
                    else:
                        needed_starts = 0
        return achieved_good

    # Track unallocated FG inventory (on-hand + already produced good FG)
    allocated_fg_by_item: dict[str, int] = {
        str(i): 0 for i in prod_items if typ[i] == "FG"
    }

    sorted_orders_exec = sorted_orders.copy()
    if use_effective_due:
        sorted_orders_exec["target_due_day"] = compute_effective_due_series(sorted_orders_exec)
    else:
        sorted_orders_exec["target_due_day"] = (
            sorted_orders_exec["etd_day"].astype(int)
            if "etd_day" in sorted_orders_exec.columns
            else sorted_orders_exec["due_day"].astype(int)
        )

    def _dispatch_order_until(f_id: str, qty_rem: int, cutoff_day: int) -> int:
        if qty_rem <= 0 or cutoff_day < t0:
            return qty_rem
        curr_total_fg = oh.get(f_id, 0) + sum(daily_good_of(f_id, d) for d in range(cutoff_day + 1))
        free_fg = max(0, curr_total_fg - allocated_fg_by_item[f_id])
        use_existing = min(qty_rem, free_fg)
        allocated_fg_by_item[f_id] += use_existing
        qty_rem -= use_existing
        if qty_rem <= 0:
            return 0

        fg_starts_est = int(math.ceil(100.0 * qty_rem / yld[f_id]))
        for child_id, q_per in bom_children.get(f_id, []):
            if typ[child_id] == "SF":
                sf_cutoff = cutoff_day - lag[child_id]
                if sf_cutoff >= t0:
                    sf_free = cum_avail_child(child_id, cutoff_day) - cum_consumed_child(
                        child_id, H - 1
                    )
                    sf_short = max(0, q_per * fg_starts_est - max(0, sf_free))
                    if sf_short > 0:
                        schedule_item_by_cutoff(child_id, sf_short, sf_cutoff)

        added_fg = schedule_item_by_cutoff(f_id, qty_rem, cutoff_day)
        allocated_fg_by_item[f_id] += min(qty_rem, added_fg)
        qty_rem -= min(qty_rem, added_fg)
        return qty_rem

    if separate_late_pass:
        # Pass 1 across all orders (on-time deadlines first), then Pass 2 (late horizon recovery)
        leftovers: list[tuple[str, int]] = []
        for r in sorted_orders_exec.itertuples(index=False):
            f_id = str(r.fg_id)
            due_d = min(int(r.target_due_day), H - 1)
            rem = _dispatch_order_until(f_id, int(r.qty), due_d)
            if rem > 0:
                leftovers.append((f_id, rem))
        for f_id, rem in leftovers:
            _dispatch_order_until(f_id, rem, H - 1)
    else:
        for r in sorted_orders_exec.itertuples(index=False):
            f_id = str(r.fg_id)
            qty_o = int(r.qty)
            due_d = min(int(r.target_due_day), H - 1)
            qty_o = _dispatch_order_until(f_id, qty_o, due_d)
            if qty_o > 0:
                _dispatch_order_until(f_id, qty_o, H - 1)

    # Materialize schedule_df with exact integer yield reconciliation per (item_id, day)
    rows = []
    for i in prod_items:
        for d in range(H):
            tot_s = daily_starts_of(i, d)
            if tot_s <= 0:
                continue
            tot_g = daily_good_of(i, d)
            active_lines = [l for l in lines_by_stage[typ[i]] if starts[i, l, d] > 0]
            rem_g = tot_g
            for idx_l, l in enumerate(active_lines):
                s_val = starts[i, l, d]
                if idx_l == len(active_lines) - 1:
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

    sched_df = pd.DataFrame(
        rows, columns=["day", "line_id", "stage", "item_id", "start_qty", "good_qty"]
    )
    if not sched_df.empty:
        sched_df = sched_df.sort_values(["day", "stage", "line_id", "item_id"]).reset_index(
            drop=True
        )

    elapsed = time.perf_counter() - start_wall
    return ScheduleResult(
        scenario_name=scenario_name,
        short_code=short_code,
        status="HEURISTIC",
        arrival_mode=arrival_mode,
        horizon_days=H,
        t0=t0,
        schedule_df=sched_df,
        effective_po_df=eff_po_df,
        runtime_sec=round(elapsed, 3),
        lot_size=L,
        capacity_mode=capacity_mode,
    )


def run_sap_static_baseline(
    bundle: ODMDataBundle,
    po_predictions: pd.DataFrame | None = None,
    arrival_mode: ArrivalMode = "planned",
    t0: int = 0,
    horizon_days: int | None = None,
    baseline_schedule_df: pd.DataFrame | None = None,
    disruption_delays: dict[str, int] | None = None,
    simulate_realized_delays: bool = True,
) -> ScheduleResult:
    """Legacy SAP Static Baseline (``SAP_Deadline_Volume``).

    Replicates legacy ERP/SAP MRP production sequencing:
      1. Sorts orders statically by raw delivery deadline (``etd_day`` / ``due_day`` ascending,
         ignoring 7-day pre-shipment QC testing & customs clearance lead-time buffers),
         breaking conflicts by **total client order volume** descending (so 60k-70k major
         clients preempt 10k-20k smaller clients regardless of contractual penalty rate),
         without optimizing ``~17,000`` changeover batching.
      2. When ``simulate_realized_delays=True`` and upstream raw material delays exist
         (``reported_delay_days != 0`` or ``disruption_delays``), SAP releases its static
         nominal schedule assuming planned arrivals and then suffers shop-floor line
         starvation, backlog deferral, and emergency changeovers when realized material
         delays strike (simulated via ``simulate_realized_execution()``).
    """
    start_wall = time.perf_counter()

    orders_df = bundle.orders.copy()
    cust_vol = orders_df.groupby("customer_id")["qty"].sum().to_dict()
    orders_df["_cust_vol"] = orders_df["customer_id"].map(cust_vol).fillna(0).astype(int)
    sort_col = "etd_day" if "etd_day" in orders_df.columns else "due_day"
    sorted_orders = (
        orders_df.sort_values(
            by=[sort_col, "_cust_vol", "order_id"],
            ascending=[True, False, True],
        )
        .drop(columns=["_cust_vol"])
        .reset_index(drop=True)
    )

    raw_po_df = po_predictions if po_predictions is not None else bundle.po_arrivals
    H = int(horizon_days) if horizon_days is not None else int(orders_df["due_day"].max()) + 1
    H = max(H, int(orders_df["due_day"].max()) + 1)

    has_reported = (
        "reported_delay_days" in raw_po_df.columns
        and (raw_po_df["reported_delay_days"].fillna(0).astype(int) != 0).any()
    )
    has_shock = bool(disruption_delays and any(int(v) != 0 for v in disruption_delays.values()))

    realized_po_df = compute_effective_po_arrivals(
        po_df=raw_po_df,
        arrival_mode=arrival_mode,
        t0=t0,
        disruption_delays=disruption_delays,
        use_ml_risk_buffer=(arrival_mode != "planned"),
    )

    if simulate_realized_delays and (has_reported or has_shock):
        # Phase 1: Legacy SAP builds its static weekly schedule on nominal planned PO arrivals
        nominal_po_df = raw_po_df.copy()
        if "reported_delay_days" in nominal_po_df.columns:
            nominal_po_df["reported_delay_days"] = 0
        if "delay_reason" in nominal_po_df.columns:
            nominal_po_df["delay_reason"] = "None"

        static_res = _run_greedy_two_stage_dispatcher(
            bundle=bundle,
            sorted_orders=sorted_orders,
            scenario_name="Legacy SAP Static (Deadline+Volume)",
            short_code="SAP Static",
            po_predictions=nominal_po_df,
            arrival_mode="planned",
            t0=t0,
            horizon_days=H,
            baseline_schedule_df=baseline_schedule_df,
            disruption_delays=None,
            use_effective_due=False,
        )

        # Phase 2: Realize static SAP schedule on the shop floor under actual delayed material arrivals
        from src.kpi.evaluator import simulate_realized_execution

        executed_df = simulate_realized_execution(
            planned_schedule_df=static_res.schedule_df,
            bundle=bundle,
            realized_po_df=realized_po_df,
            horizon_days=H,
        )
        elapsed = time.perf_counter() - start_wall
        return ScheduleResult(
            scenario_name="Legacy SAP Static (Deadline+Volume)",
            short_code="SAP Static",
            status="HEURISTIC",
            arrival_mode=arrival_mode,
            horizon_days=H,
            t0=t0,
            schedule_df=executed_df,
            effective_po_df=realized_po_df,
            runtime_sec=round(elapsed, 3),
            lot_size=static_res.lot_size,
            capacity_mode=static_res.capacity_mode,
        )

    return _run_greedy_two_stage_dispatcher(
        bundle=bundle,
        sorted_orders=sorted_orders,
        scenario_name="Legacy SAP Static (Deadline+Volume)",
        short_code="SAP Static",
        po_predictions=po_predictions,
        arrival_mode=arrival_mode,
        t0=t0,
        horizon_days=H,
        baseline_schedule_df=baseline_schedule_df,
        disruption_delays=disruption_delays,
        use_effective_due=False,
    )


def run_fcfs_baseline(
    bundle: ODMDataBundle,
    po_predictions: pd.DataFrame | None = None,
    arrival_mode: ArrivalMode = "p50",
    t0: int = 0,
    horizon_days: int | None = None,
    baseline_schedule_df: pd.DataFrame | None = None,
    disruption_delays: dict[str, int] | None = None,
) -> ScheduleResult:
    """Baseline 1: First-Come, First-Served (ascending order_id sequence)."""
    sorted_orders = bundle.orders.sort_values("order_id", ascending=True).reset_index(drop=True)
    return _run_greedy_two_stage_dispatcher(
        bundle=bundle,
        sorted_orders=sorted_orders,
        scenario_name="Baseline 1: FCFS Dispatching",
        short_code="FCFS",
        po_predictions=po_predictions,
        arrival_mode=arrival_mode,
        t0=t0,
        horizon_days=horizon_days,
        baseline_schedule_df=baseline_schedule_df,
        disruption_delays=disruption_delays,
    )


def run_edd_vip_baseline(
    bundle: ODMDataBundle,
    po_predictions: pd.DataFrame | None = None,
    arrival_mode: ArrivalMode = "p50",
    t0: int = 0,
    horizon_days: int | None = None,
    baseline_schedule_df: pd.DataFrame | None = None,
    disruption_delays: dict[str, int] | None = None,
) -> ScheduleResult:
    """Baseline 2: EDD / VIP-Priority Heuristic Dispatching."""
    tier_rank = {"VIP": 0, "STD": 1, "ECO": 2}
    sorted_orders = bundle.orders.copy()
    sorted_orders["_tier_rank"] = sorted_orders["customer_tier"].map(tier_rank).fillna(3)
    sorted_orders = (
        sorted_orders.sort_values(
            by=["_tier_rank", "due_day", "priority_weight", "order_id"],
            ascending=[True, True, False, True],
        )
        .drop(columns=["_tier_rank"])
        .reset_index(drop=True)
    )
    return _run_greedy_two_stage_dispatcher(
        bundle=bundle,
        sorted_orders=sorted_orders,
        scenario_name="Baseline 2: EDD / VIP-Priority",
        short_code="EDD / VIP",
        po_predictions=po_predictions,
        arrival_mode=arrival_mode,
        t0=t0,
        horizon_days=horizon_days,
        baseline_schedule_df=baseline_schedule_df,
        disruption_delays=disruption_delays,
    )


def run_naive_deterministic_cpsat(
    bundle: ODMDataBundle,
    po_predictions: pd.DataFrame | None = None,
    point_mode: Literal["planned", "p50"] = "planned",
    t0: int = 0,
    horizon_days: int | None = None,
    baseline_schedule_df: pd.DataFrame | None = None,
    disruption_delays: dict[str, int] | None = None,
    max_time_in_seconds: float = 10.0,
) -> ScheduleResult:
    """Baseline 3: Naive Deterministic CP-SAT (unbuffered point forecast, zero ODM fairness)."""
    det_weights = ScenarioWeights(
        name="Baseline 3: Naive Deterministic CP-SAT",
        short_code="Deterministic CP-SAT",
        arrival_mode=point_mode,
        w_short=100,
        vip_multiplier=1.0,
        w_unfill=25,
        w_fair=0,  # Ignores ODM inter-customer fairness protection
        w_chg=10,
        w_stab=0,  # Ignores anti-nervousness stability penalty
        late_cost_weight=1.0,
        chg_cost_weight=1.0,
        hold_cost_weight=1.0,
        fairness_penalty_usd=0.0,
        stab_cost_usd_per_unit=0.0,
    )
    return solve_cpsat_schedule(
        bundle=bundle,
        po_predictions=po_predictions,
        weights=det_weights,
        t0=t0,
        horizon_days=horizon_days,
        baseline_schedule_df=baseline_schedule_df,
        disruption_delays=disruption_delays,
        max_time_in_seconds=max_time_in_seconds,
    )


def run_all_baselines(
    bundle: ODMDataBundle,
    po_predictions: pd.DataFrame | None = None,
    t0: int = 0,
    horizon_days: int | None = None,
    baseline_schedule_df: pd.DataFrame | None = None,
    disruption_delays: dict[str, int] | None = None,
    max_time_in_seconds: float = 10.0,
    include_sap_static: bool = False,
) -> dict[str, ScheduleResult]:
    """Execute canonical benchmark baselines (optionally including Legacy SAP Static)."""
    out: dict[str, ScheduleResult] = {}
    if include_sap_static:
        out["SAP Static"] = run_sap_static_baseline(
            bundle=bundle,
            po_predictions=po_predictions,
            arrival_mode="planned",
            t0=t0,
            horizon_days=horizon_days,
            baseline_schedule_df=baseline_schedule_df,
            disruption_delays=disruption_delays,
        )
    out.update(
        {
            "FCFS": run_fcfs_baseline(
                bundle=bundle,
                po_predictions=po_predictions,
                arrival_mode="p50",
                t0=t0,
                horizon_days=horizon_days,
                baseline_schedule_df=baseline_schedule_df,
                disruption_delays=disruption_delays,
            ),
            "EDD / VIP": run_edd_vip_baseline(
                bundle=bundle,
                po_predictions=po_predictions,
                arrival_mode="p50",
                t0=t0,
                horizon_days=horizon_days,
                baseline_schedule_df=baseline_schedule_df,
                disruption_delays=disruption_delays,
            ),
            "Deterministic CP-SAT": run_naive_deterministic_cpsat(
                bundle=bundle,
                po_predictions=po_predictions,
                point_mode="planned",
                t0=t0,
                horizon_days=horizon_days,
                baseline_schedule_df=baseline_schedule_df,
                disruption_delays=disruption_delays,
                max_time_in_seconds=max_time_in_seconds,
            ),
        }
    )
    return out
