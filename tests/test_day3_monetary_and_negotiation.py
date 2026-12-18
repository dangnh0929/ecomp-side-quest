"""Day 3 unit tests: Monetary cost objective (~17,000 switch cost), exogenous delay feed, and negotiation engine."""

from __future__ import annotations

from dataclasses import replace

import pandas as pd

from src.kpi.evaluator import evaluate_schedule
from src.solver.cpsat_rescheduler import (
    ODMDataBundle,
    SCENARIO_PRESETS,
    compute_effective_po_arrivals,
    solve_cpsat_schedule,
)
from src.solver.negotiation import (
    apply_negotiation_overrides,
    evaluate_negotiation_whatif,
    recommend_deadline_negotiations,
)
from src.solver.service import run_daily_reschedule


def _build_65_55_switch_negotiation_bundle() -> ODMDataBundle:
    """Build a crisp 65-inch vs. 55-inch ODM TV factory scenario with $17,000 changeover cost.

    - Single FG line (FG_L1, capacity 1,000/day, changeover_cost = $17,000) and SF line (SF_L1).
    - Initial SF_65 on_hand = 1,000; second batch of RM_GLASS_65 arrives Day 2 (SF Day 2 -> FG Day 3).
    - ORD_A1 (TV65_VIP, qty=1,000, due Day 0) must run TV65 on Day 0.
    - ORD_B1 (TV55_STD, qty=1,000, due Day 1) forces a switch to TV55 on Day 1 ($17,000).
    - ORD_C1 (TV65_VIP, qty=1,000, due Day 3) forces a switch BACK to TV65 on Day 3 ($17,000).
    - Extending ORD_B1 by +3 days (to Day 4) lets FG_L1 hold TV65 setup through Day 3 and switch
      only ONCE to TV55 on Day 4 — saving exactly $17,000 in changeover switching cost!
    """
    items = pd.DataFrame(
        [
            {"item_id": "RM_GLASS_65", "name": "65in Glass", "type": "RM", "on_hand": 0, "yield_pct": 100, "transfer_lag": 0, "unit_holding_cost": 0.005, "sec_per_unit": 0, "size_inch": 65},
            {"item_id": "RM_GLASS_55", "name": "55in Glass", "type": "RM", "on_hand": 5000, "yield_pct": 100, "transfer_lag": 0, "unit_holding_cost": 0.005, "sec_per_unit": 0, "size_inch": 55},
            {"item_id": "SF_65", "name": "SF 65", "type": "SF", "on_hand": 1000, "yield_pct": 100, "transfer_lag": 1, "unit_holding_cost": 0.01, "sec_per_unit": 0, "size_inch": 65},
            {"item_id": "SF_55", "name": "SF 55", "type": "SF", "on_hand": 3000, "yield_pct": 100, "transfer_lag": 1, "unit_holding_cost": 0.01, "sec_per_unit": 0, "size_inch": 55},
            {"item_id": "TV65_VIP", "name": "TV 65 VIP", "type": "FG", "on_hand": 0, "yield_pct": 100, "transfer_lag": 0, "unit_holding_cost": 0.02, "sec_per_unit": 0, "size_inch": 65},
            {"item_id": "TV55_STD", "name": "TV 55 STD", "type": "FG", "on_hand": 0, "yield_pct": 100, "transfer_lag": 0, "unit_holding_cost": 0.02, "sec_per_unit": 0, "size_inch": 55},
        ]
    )
    bom = pd.DataFrame(
        [
            {"parent_id": "SF_65", "child_id": "RM_GLASS_65", "qty_per": 1},
            {"parent_id": "SF_55", "child_id": "RM_GLASS_55", "qty_per": 1},
            {"parent_id": "TV65_VIP", "child_id": "SF_65", "qty_per": 1},
            {"parent_id": "TV55_STD", "child_id": "SF_55", "qty_per": 1},
        ]
    )
    lines = pd.DataFrame(
        [
            {"line_id": "SF_L1", "stage": "SF", "capacity_per_day": 2000, "changeover_loss_units": 50, "daily_operating_cost": 400.0, "changeover_cost": 17000.0},
            {"line_id": "FG_L1", "stage": "FG", "capacity_per_day": 1000, "changeover_loss_units": 100, "daily_operating_cost": 600.0, "changeover_cost": 17000.0},
        ]
    )
    orders = pd.DataFrame(
        [
            {
                "order_id": "ORD_A1",
                "customer_id": "CLIENT_A",
                "customer_tier": "VIP",
                "fg_id": "TV65_VIP",
                "qty": 1000,
                "due_day": 0,
                "etd_day": 0,
                "ready_by_day": 0,
                "testing_lead_days": 0,
                "customs_lead_days": 0,
                "priority_weight": 10,
                "late_penalty_per_unit": 40.0,
                "min_fill_rate": 0.95,
                "is_deadline_negotiable": False,
                "max_extension_days": 0,
            },
            {
                "order_id": "ORD_B1",
                "customer_id": "CLIENT_B",
                "customer_tier": "STD",
                "fg_id": "TV55_STD",
                "qty": 1000,
                "due_day": 1,
                "etd_day": 1,
                "ready_by_day": 1,
                "testing_lead_days": 0,
                "customs_lead_days": 0,
                "priority_weight": 5,
                "late_penalty_per_unit": 25.0,
                "min_fill_rate": 0.90,
                "is_deadline_negotiable": True,
                "max_extension_days": 3,
            },
            {
                "order_id": "ORD_C1",
                "customer_id": "CLIENT_C",
                "customer_tier": "VIP",
                "fg_id": "TV65_VIP",
                "qty": 1000,
                "due_day": 3,
                "etd_day": 3,
                "ready_by_day": 3,
                "testing_lead_days": 0,
                "customs_lead_days": 0,
                "priority_weight": 10,
                "late_penalty_per_unit": 40.0,
                "min_fill_rate": 0.95,
                "is_deadline_negotiable": False,
                "max_extension_days": 0,
            },
        ]
    )
    po_arrivals = pd.DataFrame(
        [
            {
                "po_id": "PO_G65",
                "item_id": "RM_GLASS_65",
                "supplier_id": "SUP1",
                "planned_arrival_day": 2,
                "qty": 1000,
                "shipping_mode": "SEA",
                "distance_km": 1500,
                "port_congestion_idx": 0.2,
                "reported_delay_days": 0,
                "delay_reason": "None",
            }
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
        horizon_days=8,
    )


def test_monetary_cost_kpis_and_17000_switch_accounting() -> None:
    bundle = _build_65_55_switch_negotiation_bundle()
    w_a = replace(SCENARIO_PRESETS["Option A"], arrival_mode="planned")
    w_b = replace(SCENARIO_PRESETS["Option B"], arrival_mode="planned")
    w_c = replace(SCENARIO_PRESETS["Option C"], arrival_mode="planned")

    res_a = solve_cpsat_schedule(bundle, weights=w_a, horizon_days=8, max_time_in_seconds=4.0)
    res_b = solve_cpsat_schedule(bundle, weights=w_b, horizon_days=8, max_time_in_seconds=4.0)
    res_c = solve_cpsat_schedule(bundle, weights=w_c, horizon_days=8, max_time_in_seconds=4.0)

    assert res_a.status == "OPTIMAL"
    assert res_b.status == "OPTIMAL"
    assert res_c.status == "OPTIMAL"

    rep_a = evaluate_schedule(res_a, bundle, sap_total_cost_usd=50000.0)
    rep_b = evaluate_schedule(res_b, bundle, sap_total_cost_usd=50000.0)
    rep_c = evaluate_schedule(res_c, bundle, sap_total_cost_usd=50000.0)

    for rep in (rep_a, rep_b, rep_c):
        ks = rep.kpi_summary
        assert "Changeover_Cost_USD" in ks
        assert "Total_Disruption_Cost_USD" in ks
        assert "Cost_Saved_vs_SAP_USD" in ks
        expected_total = round(
            float(ks["Changeover_Cost_USD"])
            + float(ks["SLA_Penalty_Cost_USD"])
            + float(ks["Holding_Cost_USD"]),
            2,
        )
        assert abs(float(ks["Total_Disruption_Cost_USD"]) - expected_total) < 1e-6
        assert abs(float(ks["Cost_Saved_vs_SAP_USD"]) - round(50000.0 - expected_total, 2)) < 1e-6
        # Each switch on FG_L1 costs exactly $17,000
        assert abs(float(ks["Changeover_Cost_USD"]) - 17000.0 * int(ks["Total_Changeovers"])) < 1e-6

    # Option C (Low-Changeover) batches TV65 -> TV55 (1 switch = $17,000) vs Option A (2 switches = $34,000)
    assert int(rep_a.kpi_summary["Total_Changeovers"]) == 2
    assert float(rep_a.kpi_summary["Changeover_Cost_USD"]) == 34000.0
    assert int(rep_c.kpi_summary["Total_Changeovers"]) <= int(rep_a.kpi_summary["Total_Changeovers"])
    assert float(rep_c.kpi_summary["Changeover_Cost_USD"]) <= 17000.0


def test_exogenous_upstream_delay_feed_vs_optional_ml_buffer() -> None:
    po_df = pd.DataFrame(
        [
            {
                "po_id": "PO_CONFIRMED",
                "item_id": "RM_DRV_IC",
                "planned_arrival_day": 5,
                "qty": 1000,
                "reported_delay_days": 3,
                "delay_reason": "Customs Clearance",
                "ceil_delay_p80": 4,
            },
            {
                "po_id": "PO_UNKNOWN",
                "item_id": "RM_PANEL_65",
                "planned_arrival_day": 5,
                "qty": 1000,
                "reported_delay_days": 0,
                "delay_reason": "None",
                "ceil_delay_p80": 4,
            },
        ]
    )

    # With ML buffer ON: PO_CONFIRMED uses exact exogenous delay (+3, NOT +3+4), PO_UNKNOWN uses ML P80 (+4)
    eff_with_ml = compute_effective_po_arrivals(po_df, arrival_mode="p80", t0=0, use_ml_risk_buffer=True)
    row_conf = eff_with_ml[eff_with_ml["po_id"] == "PO_CONFIRMED"].iloc[0]
    row_unk = eff_with_ml[eff_with_ml["po_id"] == "PO_UNKNOWN"].iloc[0]

    assert int(row_conf["effective_arrival_day"]) == 8
    assert int(row_conf["quantile_delay_days"]) == 0
    assert str(row_conf["delay_reason"]) == "Customs Clearance"
    assert str(row_conf["delay_source"]) == "exogenous_update"

    assert int(row_unk["effective_arrival_day"]) == 9
    assert int(row_unk["quantile_delay_days"]) == 4
    assert str(row_unk["delay_source"]) == "ml_quantile_buffer"

    # With ML buffer OFF: PO_UNKNOWN stays on planned Day 5; PO_CONFIRMED still respects exogenous +3 -> Day 8
    eff_no_ml = compute_effective_po_arrivals(po_df, arrival_mode="p80", t0=0, use_ml_risk_buffer=False)
    assert int(eff_no_ml[eff_no_ml["po_id"] == "PO_CONFIRMED"]["effective_arrival_day"].iloc[0]) == 8
    assert int(eff_no_ml[eff_no_ml["po_id"] == "PO_UNKNOWN"]["effective_arrival_day"].iloc[0]) == 5
    assert str(eff_no_ml[eff_no_ml["po_id"] == "PO_UNKNOWN"]["delay_source"].iloc[0]) == "on_schedule"


def test_negotiation_extension_avoids_17000_switch_and_recommends_exact_saving() -> None:
    bundle = _build_65_55_switch_negotiation_bundle()
    w_a = replace(SCENARIO_PRESETS["Option A"], arrival_mode="planned")

    # Baseline (no extension): Option A incurs 2 x $17,000 = $34,000 changeover to hit Day 1 -> Day 2 -> Day 3
    base_res = solve_cpsat_schedule(bundle, weights=w_a, horizon_days=8, max_time_in_seconds=4.0)
    base_rep = evaluate_schedule(base_res, bundle)
    assert float(base_rep.kpi_summary["Changeover_Cost_USD"]) == 34000.0
    assert float(base_rep.kpi_summary["OTD_Pct"]) == 100.0

    # Recommendation engine detects ORD_B1 even at 100% OTD because it sits on a $17,000 changeover bottleneck!
    recs = recommend_deadline_negotiations(
        bundle=bundle,
        base_result=base_res,
        base_report=base_rep,
        weights=w_a,
        horizon_days=8,
        top_k=3,
        max_eval_time_sec=2.0,
    )
    assert len(recs) >= 1
    top = recs[0]
    assert top["order_id"] == "ORD_B1"
    assert top["evaluation_method"] == "cpsat_counterfactual"
    assert int(top["changeovers_avoided"]) == 1
    assert float(top["projected_changeover_saving"]) == 17000.0
    assert float(top["projected_cost_saving"]) >= 16900.0

    # What-if evaluation for +3d extension on ORD_B1 dynamically shifts line sequence and saves ~$17,000
    whatif = evaluate_negotiation_whatif(
        bundle,
        deadline_extensions={"ORD_B1": 3},
        weights=w_a,
        horizon_days=8,
        max_time_in_seconds=4.0,
    )
    assert whatif["line_sequence_changed"] is True
    assert int(whatif["changeover_count_delta"]) == -1
    assert float(whatif["changeover_cost_delta_usd"]) == -17000.0
    assert float(whatif["cost_delta_usd"]) <= -16900.0


def test_weight_override_and_strict_lock_shifts_line_priority() -> None:
    # Tight capacity competition: two 1,000-unit orders due Day 0 on single FG_L1 (cap=1,000/day -> only 1 can finish)
    bundle = _build_65_55_switch_negotiation_bundle()
    comp_orders = pd.DataFrame(
        [
            {
                "order_id": "ORD_B",
                "customer_id": "CLIENT_B",
                "customer_tier": "STD",
                "fg_id": "TV55_STD",
                "qty": 1000,
                "due_day": 0,
                "etd_day": 0,
                "ready_by_day": 0,
                "testing_lead_days": 0,
                "customs_lead_days": 0,
                "priority_weight": 5,
                "late_penalty_per_unit": 15.0,
                "min_fill_rate": 0.90,
                "is_deadline_negotiable": True,
                "max_extension_days": 3,
            },
            {
                "order_id": "ORD_C",
                "customer_id": "CLIENT_C",
                "customer_tier": "STD",
                "fg_id": "TV65_VIP",
                "qty": 1000,
                "due_day": 0,
                "etd_day": 0,
                "ready_by_day": 0,
                "testing_lead_days": 0,
                "customs_lead_days": 0,
                "priority_weight": 5,
                "late_penalty_per_unit": 20.0,
                "min_fill_rate": 0.90,
                "is_deadline_negotiable": True,
                "max_extension_days": 3,
            },
        ]
    )
    bundle.orders = comp_orders
    w_b = replace(SCENARIO_PRESETS["Option B"], arrival_mode="planned")

    # Baseline: ORD_C ($20/u) wins Day 1 over ORD_B ($15/u)
    base_res = solve_cpsat_schedule(bundle, weights=w_b, horizon_days=5, max_time_in_seconds=3.0)
    base_rep = evaluate_schedule(base_res, bundle)
    base_b_ot = int(base_rep.order_fulfillment_df.set_index("order_id").loc["ORD_B", "on_time_units"])
    base_c_ot = int(base_rep.order_fulfillment_df.set_index("order_id").loc["ORD_C", "on_time_units"])
    assert base_c_ot == 1000 and base_b_ot == 0

    # Client B refuses deadline extension -> strict_lock=True (and ignores attempted +2d extension)
    ov_orders, applied_w, applied_ext, applied_locks = apply_negotiation_overrides(
        bundle.orders,
        weight_overrides={"ORD_B": {"multiplier": 5.0, "strict_lock": True}},
        deadline_extensions={"ORD_B": 2},
    )
    assert applied_locks == {"ORD_B": True}
    assert applied_w["ORD_B"] == 5.0
    assert "ORD_B" not in applied_ext  # Locked order cannot be extended
    assert bool(ov_orders.set_index("order_id").loc["ORD_B", "is_deadline_negotiable"]) is False

    bundle_ov = ODMDataBundle(
        items=bundle.items,
        bom=bundle.bom,
        lines=bundle.lines,
        orders=ov_orders,
        po_arrivals=bundle.po_arrivals,
        supplier_history=bundle.supplier_history,
        horizon_days=5,
    )
    ov_res = solve_cpsat_schedule(bundle_ov, weights=w_b, horizon_days=5, max_time_in_seconds=3.0)
    ov_rep = evaluate_schedule(ov_res, bundle_ov)
    ov_b_ot = int(ov_rep.order_fulfillment_df.set_index("order_id").loc["ORD_B", "on_time_units"])
    ov_c_ot = int(ov_rep.order_fulfillment_df.set_index("order_id").loc["ORD_C", "on_time_units"])
    # Line sequence flips: ORD_B now finishes 100% on-time instead of ORD_C
    assert ov_b_ot == 1000 and ov_c_ot == 0


def test_service_api_presets_and_strict_lock_integration() -> None:
    res = run_daily_reschedule(
        data_dir="data/odm_tv_v1",
        current_day=0,
        weight_overrides={"ORD_001": 5.0},
        strict_locks=["ORD_001"],
        deadline_extensions={"ORD_001": 3, "ORD_002": 2},
        selected_option="Option B",
        max_time_in_seconds=1.5,
    )
    assert res["metadata"]["solver_status"] in ("OPTIMAL", "FEASIBLE")
    assert res["metadata"]["applied_overrides"]["strict_locks"] == {"ORD_001": True}
    assert "ORD_001" not in res["metadata"]["applied_overrides"]["deadline_extensions"]
    assert res["metadata"]["applied_overrides"]["deadline_extensions"]["ORD_002"] == 2

    # Verify re-tuned v2 preset names & monetary KPI keys
    opts = res["tradeoff_options"]
    assert "Strict Contract" in opts["Option A"]["scenario_name"]
    assert "Minimum Total Cost" in opts["Option B"]["scenario_name"]
    assert "Low-Changeover" in opts["Option C"]["scenario_name"]
    for key in ("Option A", "Option B", "Option C"):
        kpis = opts[key]["kpis"]
        assert "Changeover_Cost_USD" in kpis
        assert "Total_Disruption_Cost_USD" in kpis
        assert "Cost_Saved_vs_SAP_USD" in kpis
