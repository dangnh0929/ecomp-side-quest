"""Day 2 unit tests: Auto lot-scaling conservation, seconds-based line_calendar, 7-day buffers, and >100k/mo speed."""

from __future__ import annotations

from dataclasses import replace

import pandas as pd

from src.kpi.evaluator import evaluate_schedule
from src.solver.cpsat_rescheduler import (
    ODMDataBundle,
    SCENARIO_PRESETS,
    build_time_capacity_lookup,
    load_odm_bundle,
    select_auto_lot_size,
    solve_cpsat_schedule,
)
from src.solver.data2_loader import apply_observed_material_updates


def _build_110k_monthly_bundle() -> ODMDataBundle:
    """Construct a synthetic 110,000 TVs/month profile (65k big client + 25k mid + 20k small over 30 days)."""
    items = pd.DataFrame(
        [
            {"item_id": "RM_DRV_IC", "name": "Driver IC", "type": "RM", "on_hand": 25000, "yield_pct": 100, "transfer_lag": 0, "unit_holding_cost": 0.001, "sec_per_unit": 0, "size_inch": 0},
            {"item_id": "RM_PANEL_55", "name": "55in Glass", "type": "RM", "on_hand": 15000, "yield_pct": 100, "transfer_lag": 0, "unit_holding_cost": 0.008, "sec_per_unit": 0, "size_inch": 55},
            {"item_id": "RM_PANEL_65", "name": "65in Glass", "type": "RM", "on_hand": 18000, "yield_pct": 100, "transfer_lag": 0, "unit_holding_cost": 0.010, "sec_per_unit": 0, "size_inch": 65},
            {"item_id": "SF_55", "name": "SF 55", "type": "SF", "on_hand": 3000, "yield_pct": 98, "transfer_lag": 1, "unit_holding_cost": 0.02, "sec_per_unit": 0, "size_inch": 55},
            {"item_id": "SF_65", "name": "SF 65", "type": "SF", "on_hand": 3000, "yield_pct": 97, "transfer_lag": 1, "unit_holding_cost": 0.02, "sec_per_unit": 0, "size_inch": 65},
            {"item_id": "TV55_STD", "name": "TV 55 STD", "type": "FG", "on_hand": 500, "yield_pct": 97, "transfer_lag": 0, "unit_holding_cost": 0.05, "sec_per_unit": 0, "size_inch": 55},
            {"item_id": "TV65_VIP", "name": "TV 65 VIP", "type": "FG", "on_hand": 500, "yield_pct": 96, "transfer_lag": 0, "unit_holding_cost": 0.05, "sec_per_unit": 0, "size_inch": 65},
        ]
    )
    bom = pd.DataFrame(
        [
            {"parent_id": "SF_55", "child_id": "RM_PANEL_55", "qty_per": 1},
            {"parent_id": "SF_55", "child_id": "RM_DRV_IC", "qty_per": 1},
            {"parent_id": "SF_65", "child_id": "RM_PANEL_65", "qty_per": 1},
            {"parent_id": "SF_65", "child_id": "RM_DRV_IC", "qty_per": 1},
            {"parent_id": "TV55_STD", "child_id": "SF_55", "qty_per": 1},
            {"parent_id": "TV65_VIP", "child_id": "SF_65", "qty_per": 1},
        ]
    )
    lines = pd.DataFrame(
        [
            {"line_id": "SF_L1", "stage": "SF", "capacity_per_day": 3000, "changeover_loss_units": 120, "daily_operating_cost": 500.0, "changeover_cost": 17000.0},
            {"line_id": "SF_L2", "stage": "SF", "capacity_per_day": 3000, "changeover_loss_units": 120, "daily_operating_cost": 500.0, "changeover_cost": 17000.0},
            {"line_id": "FG_L1", "stage": "FG", "capacity_per_day": 2200, "changeover_loss_units": 100, "daily_operating_cost": 700.0, "changeover_cost": 17000.0},
            {"line_id": "FG_L2", "stage": "FG", "capacity_per_day": 2200, "changeover_loss_units": 100, "daily_operating_cost": 700.0, "changeover_cost": 17000.0},
            {"line_id": "FG_L3", "stage": "FG", "capacity_per_day": 1500, "changeover_loss_units": 80, "daily_operating_cost": 500.0, "changeover_cost": 17000.0},
        ]
    )
    orders = pd.DataFrame(
        [
            {"order_id": "BIG_1", "customer_id": "CLIENT_A", "customer_tier": "VIP", "fg_id": "TV65_VIP", "qty": 20000, "due_day": 17, "etd_day": 17, "testing_lead_days": 7, "customs_lead_days": 0, "priority_weight": 10, "late_penalty_per_unit": 2.0, "min_fill_rate": 0.95},
            {"order_id": "BIG_2", "customer_id": "CLIENT_A", "customer_tier": "VIP", "fg_id": "TV65_VIP", "qty": 25000, "due_day": 24, "etd_day": 24, "testing_lead_days": 7, "customs_lead_days": 0, "priority_weight": 10, "late_penalty_per_unit": 2.0, "min_fill_rate": 0.95},
            {"order_id": "BIG_3", "customer_id": "CLIENT_A", "customer_tier": "VIP", "fg_id": "TV55_STD", "qty": 20000, "due_day": 29, "etd_day": 29, "testing_lead_days": 7, "customs_lead_days": 0, "priority_weight": 10, "late_penalty_per_unit": 2.0, "min_fill_rate": 0.95},
            {"order_id": "MED_1", "customer_id": "CLIENT_B", "customer_tier": "STD", "fg_id": "TV55_STD", "qty": 15000, "due_day": 18, "etd_day": 18, "testing_lead_days": 0, "customs_lead_days": 3, "priority_weight": 5, "late_penalty_per_unit": 3.5, "min_fill_rate": 0.90},
            {"order_id": "MED_2", "customer_id": "CLIENT_B", "customer_tier": "STD", "fg_id": "TV55_STD", "qty": 10000, "due_day": 26, "etd_day": 26, "testing_lead_days": 0, "customs_lead_days": 3, "priority_weight": 5, "late_penalty_per_unit": 3.5, "min_fill_rate": 0.90},
            {"order_id": "SML_1", "customer_id": "CLIENT_C", "customer_tier": "ECO", "fg_id": "TV65_VIP", "qty": 10000, "due_day": 15, "etd_day": 15, "testing_lead_days": 0, "customs_lead_days": 0, "priority_weight": 3, "late_penalty_per_unit": 5.0, "min_fill_rate": 0.90},
            {"order_id": "SML_2", "customer_id": "CLIENT_C", "customer_tier": "ECO", "fg_id": "TV55_STD", "qty": 10000, "due_day": 25, "etd_day": 25, "testing_lead_days": 0, "customs_lead_days": 0, "priority_weight": 3, "late_penalty_per_unit": 5.0, "min_fill_rate": 0.90},
        ]
    )
    po_arrivals = pd.DataFrame(
        [
            {"po_id": "PO1", "item_id": "RM_DRV_IC", "supplier_id": "S1", "planned_arrival_day": 2, "qty": 45000, "shipping_mode": "SEA", "distance_km": 2000, "port_congestion_idx": 0.3},
            {"po_id": "PO2", "item_id": "RM_DRV_IC", "supplier_id": "S1", "planned_arrival_day": 10, "qty": 55000, "shipping_mode": "SEA", "distance_km": 2000, "port_congestion_idx": 0.3},
            {"po_id": "PO3", "item_id": "RM_PANEL_65", "supplier_id": "S2", "planned_arrival_day": 2, "qty": 25000, "shipping_mode": "SEA", "distance_km": 2000, "port_congestion_idx": 0.3},
            {"po_id": "PO4", "item_id": "RM_PANEL_65", "supplier_id": "S2", "planned_arrival_day": 9, "qty": 25000, "shipping_mode": "SEA", "distance_km": 2000, "port_congestion_idx": 0.3},
            {"po_id": "PO5", "item_id": "RM_PANEL_55", "supplier_id": "S2", "planned_arrival_day": 2, "qty": 25000, "shipping_mode": "SEA", "distance_km": 2000, "port_congestion_idx": 0.3},
            {"po_id": "PO6", "item_id": "RM_PANEL_55", "supplier_id": "S2", "planned_arrival_day": 11, "qty": 30000, "shipping_mode": "SEA", "distance_km": 2000, "port_congestion_idx": 0.3},
        ]
    )
    return ODMDataBundle(
        items=items,
        bom=bom,
        lines=lines,
        orders=orders,
        po_arrivals=po_arrivals,
        supplier_history=pd.DataFrame(),
        source_format="csv_v2",
        horizon_days=30,
    )


def _assert_unscaled_conservation(res, bundle: ODMDataBundle) -> None:
    """Verify exact yield, capacity (seconds or unit), off-days, and 2-stage BOM conservation after unscaling."""
    sched = res.schedule_df
    eff_po = res.effective_po_df
    H = res.horizon_days

    info = bundle.items.set_index("item_id")
    typ = info["type"].to_dict()
    oh = info["on_hand"].astype(int).to_dict()
    yld = info["yield_pct"].astype(int).to_dict()
    lag = info["transfer_lag"].astype(int).to_dict()
    cap = dict(zip(bundle.lines["line_id"], bundle.lines["capacity_per_day"].astype(int)))
    chg_loss = dict(zip(bundle.lines["line_id"], bundle.lines["changeover_loss_units"].astype(int)))
    use_time_cap, avail_sec, sec_per_unit, chg_sec = build_time_capacity_lookup(bundle, H)

    # 1. Quantization & exact integer yield
    if not sched.empty:
        assert (sched["start_qty"] % res.lot_size == 0).all()
        grouped = sched.groupby(["item_id", "day"])[["start_qty", "good_qty"]].sum().reset_index()
        for r in grouped.itertuples(index=False):
            assert 100 * int(r.good_qty) <= yld[str(r.item_id)] * int(r.start_qty)

        # 2. Capacity (seconds-based with off-days OR unit-based)
        for (lid, d), grp in sched.groupby(["line_id", "day"]):
            intra_chg = max(0, grp["item_id"].nunique() - 1)
            if use_time_cap:
                day_sec = avail_sec[str(lid), int(d)]
                assert day_sec > 0, f"Scheduled production on off-day {d} for line {lid}"
                used_sec = sum(
                    int(row.start_qty) * sec_per_unit[str(row.item_id)]
                    for row in grp.itertuples(index=False)
                )
                assert used_sec + chg_sec[str(lid)] * intra_chg <= day_sec
            else:
                assert int(grp["start_qty"].sum()) + chg_loss[str(lid)] * intra_chg <= cap[str(lid)]

    # 3. Exact 2-stage Shared-BOM inventory conservation across every day
    starts_id: dict[tuple[str, int], int] = {}
    good_id: dict[tuple[str, int], int] = {}
    for r in sched.itertuples(index=False):
        key = (str(r.item_id), int(r.day))
        starts_id[key] = starts_id.get(key, 0) + int(r.start_qty)
        good_id[key] = good_id.get(key, 0) + int(r.good_qty)

    for child_id in bundle.bom["child_id"].unique():
        k = str(child_id)
        parents = [
            (str(r.parent_id), int(r.qty_per))
            for r in bundle.bom[bundle.bom["child_id"] == k].itertuples(index=False)
        ]
        k_pos = eff_po[eff_po["item_id"] == k]
        cum_cons = 0
        for d in range(H):
            for p_id, q_per in parents:
                cum_cons += q_per * starts_id.get((p_id, d), 0)
            cum_sup = oh[k] + int(k_pos[k_pos["effective_arrival_day"] <= d]["qty"].sum())
            if typ[k] == "SF":
                upto = d - lag[k]
                if upto >= 0:
                    cum_sup += sum(good_id.get((k, tau), 0) for tau in range(upto + 1))
            assert cum_cons <= cum_sup, f"BOM violation for {k} on day {d}: {cum_cons} > {cum_sup}"


def test_auto_lot_size_selection() -> None:
    b_v1 = load_odm_bundle("data/odm_tv_v1")
    b_d2 = load_odm_bundle("data_2")
    b_110k = _build_110k_monthly_bundle()

    assert select_auto_lot_size(b_v1) == 1
    assert select_auto_lot_size(b_d2, horizon_days=b_d2.horizon_days) == 10
    assert select_auto_lot_size(b_110k, horizon_days=30) == 100
    assert select_auto_lot_size(b_v1, lot_size=50) == 50


def test_data2_seconds_capacity_offdays_and_bom_conservation() -> None:
    bundle = load_odm_bundle("data_2")
    bundle.po_arrivals, _ = apply_observed_material_updates(
        bundle.po_arrivals, bundle.material_plan_updates, current_day=5
    )
    weights = replace(SCENARIO_PRESETS["Option B"], arrival_mode="planned")
    res = solve_cpsat_schedule(
        bundle=bundle,
        weights=weights,
        t0=5,
        horizon_days=bundle.horizon_days,
        max_time_in_seconds=4.0,
        num_workers=8,
        relative_gap_limit=0.01,
    )
    assert res.status in ("OPTIMAL", "FEASIBLE")
    assert res.capacity_mode == "seconds"
    assert res.lot_size == 10
    assert res.runtime_sec <= 5.0
    _assert_unscaled_conservation(res, bundle)


def test_seven_day_qc_and_customs_buffer_enforcement() -> None:
    # Single-order micro-case: raw due_day=12, testing=7, customs=2 -> effective assembly due = Day 3
    items = pd.DataFrame(
        [
            {"item_id": "RM_1", "name": "RM", "type": "RM", "on_hand": 0, "yield_pct": 100, "transfer_lag": 0, "unit_holding_cost": 0.01, "sec_per_unit": 0, "size_inch": 0},
            {"item_id": "SF_1", "name": "SF", "type": "SF", "on_hand": 0, "yield_pct": 100, "transfer_lag": 1, "unit_holding_cost": 0.02, "sec_per_unit": 0, "size_inch": 65},
            {"item_id": "TV65", "name": "TV65", "type": "FG", "on_hand": 0, "yield_pct": 100, "transfer_lag": 0, "unit_holding_cost": 0.05, "sec_per_unit": 0, "size_inch": 65},
        ]
    )
    bom = pd.DataFrame(
        [
            {"parent_id": "SF_1", "child_id": "RM_1", "qty_per": 1},
            {"parent_id": "TV65", "child_id": "SF_1", "qty_per": 1},
        ]
    )
    lines = pd.DataFrame(
        [
            {"line_id": "SF_L1", "stage": "SF", "capacity_per_day": 100, "changeover_loss_units": 5, "daily_operating_cost": 100.0, "changeover_cost": 17000.0},
            {"line_id": "FG_L1", "stage": "FG", "capacity_per_day": 100, "changeover_loss_units": 5, "daily_operating_cost": 100.0, "changeover_cost": 17000.0},
        ]
    )
    orders = pd.DataFrame(
        [
            {
                "order_id": "ORD_BUF",
                "customer_id": "CUST_TEST",
                "customer_tier": "VIP",
                "fg_id": "TV65",
                "qty": 50,
                "due_day": 12,
                "etd_day": 12,
                "testing_lead_days": 7,
                "customs_lead_days": 2,
                "priority_weight": 10,
                "late_penalty_per_unit": 10.0,
                "min_fill_rate": 0.95,
            }
        ]
    )

    # Case 1: Material arrives Day 1 -> SF Day 1 -> FG Day 2 (<= eff_due Day 3) -> 100% OTD
    po_early = pd.DataFrame(
        [{"po_id": "P1", "item_id": "RM_1", "supplier_id": "S1", "planned_arrival_day": 1, "qty": 100, "shipping_mode": "AIR", "distance_km": 500, "port_congestion_idx": 0.1}]
    )
    b_early = ODMDataBundle(items=items, bom=bom, lines=lines, orders=orders, po_arrivals=po_early, supplier_history=pd.DataFrame(), horizon_days=15)
    w = replace(SCENARIO_PRESETS["Option B"], arrival_mode="planned")
    r_early = solve_cpsat_schedule(b_early, weights=w, horizon_days=15, max_time_in_seconds=3.0)
    ev_early = evaluate_schedule(r_early, b_early)
    row_e = ev_early.order_fulfillment_df.iloc[0]
    assert int(row_e["raw_delivery_due_day"]) == 12
    assert int(row_e["testing_lead_days"]) == 7
    assert int(row_e["customs_lead_days"]) == 2
    assert int(row_e["effective_assembly_due_day"]) == 3
    assert int(row_e["on_time_units"]) == 50
    assert ev_early.kpi_summary["OTD_Pct"] == 100.0

    # Case 2: Material arrives Day 5 -> FG finishes Day 6 (before raw Day 12, but AFTER eff_due Day 3) -> 0% OTD!
    po_late = po_early.copy()
    po_late["planned_arrival_day"] = 5
    b_late = ODMDataBundle(items=items, bom=bom, lines=lines, orders=orders, po_arrivals=po_late, supplier_history=pd.DataFrame(), horizon_days=15)
    r_late = solve_cpsat_schedule(b_late, weights=w, horizon_days=15, max_time_in_seconds=3.0)
    ev_late = evaluate_schedule(r_late, b_late)
    row_l = ev_late.order_fulfillment_df.iloc[0]
    assert int(row_l["on_time_units"]) == 0
    assert int(row_l["horizon_filled_units"]) == 50
    assert ev_late.kpi_summary["OTD_Pct"] == 0.0


def test_high_volume_100k_monthly_benchmark_under_4s() -> None:
    bundle = _build_110k_monthly_bundle()
    assert int(bundle.orders["qty"].sum()) == 110_000

    weights = replace(SCENARIO_PRESETS["Option B"], arrival_mode="planned")
    res = solve_cpsat_schedule(
        bundle=bundle,
        weights=weights,
        horizon_days=30,
        max_time_in_seconds=4.0,
        num_workers=8,
        relative_gap_limit=0.01,
    )
    assert res.status in ("OPTIMAL", "FEASIBLE")
    assert res.lot_size == 100
    assert res.runtime_sec <= 4.15, f"Exceeded ~4s interactive target: {res.runtime_sec}s"
    _assert_unscaled_conservation(res, bundle)

    ev = evaluate_schedule(res, bundle)
    assert ev.kpi_summary["OTD_Pct"] >= 95.0
    assert ev.kpi_summary["VIP_OTD_Pct"] >= 95.0
