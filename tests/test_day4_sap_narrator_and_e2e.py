"""Day 4 unit & end-to-end integration tests: Legacy SAP Static baseline, Swap Narrator v2, and 3 Demo Stories."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pandas as pd

from src.explain.trade_off_narrator import (
    detect_order_swaps,
    generate_tradeoff_narrative,
    generate_v2_explanation_bullets,
)
from src.kpi.evaluator import build_comparison_table, evaluate_schedule
from src.solver.baselines import run_sap_static_baseline
from src.solver.cpsat_rescheduler import (
    ODMDataBundle,
    SCENARIO_PRESETS,
    compute_effective_po_arrivals,
    solve_cpsat_schedule,
)
from src.solver.service import get_daily_summary, run_daily_reschedule


def _write_demo_csv_dir(base_dir: Path, bundle: ODMDataBundle) -> Path:
    """Persist an ODMDataBundle as a v2.0 CSV directory so service.py can ingest it end-to-end."""
    base_dir.mkdir(parents=True, exist_ok=True)
    bundle.items.to_csv(base_dir / "items.csv", index=False)
    bundle.bom.to_csv(base_dir / "bom.csv", index=False)
    bundle.lines.to_csv(base_dir / "lines.csv", index=False)
    bundle.orders.to_csv(base_dir / "orders.csv", index=False)
    bundle.po_arrivals.to_csv(base_dir / "po_arrivals.csv", index=False)
    return base_dir


def _build_showcase_demo_bundle(scenario: str = "A") -> ODMDataBundle:
    """Build M1-aligned showcase demo scenarios (A, B, C) with $17,000 switching & 7-day QC buffers.

    - Scenario A: High-volume Client A (65" TV, 60k-scale ratio, 7-day QC buffer) hit by +2d panel
      delay -> Legacy SAP leaves line starved / late while AI promotes ready Client B (55" TV)
      and avoids cascading penalties & switching losses.
    - Scenario B: Small Client C hits imminent deadline with heavy contractual late penalty ->
      compare negotiated +2d deadline extension vs. client refusal (strict_lock=True, 5x weight).
    - Scenario C: Multi-material port congestion shock across shared RM_DRV_IC and RM_PANEL_65 ->
      verifies soft ODM fairness (never INFEASIBLE) and strict shared-BOM conservation.
    """
    items = pd.DataFrame(
        [
            {"item_id": "RM_DRV_IC", "name": "Shared Driver IC", "type": "RM", "on_hand": 3000, "yield_pct": 100, "transfer_lag": 0, "unit_holding_cost": 0.002, "sec_per_unit": 0, "size_inch": 0},
            {"item_id": "RM_PANEL_65", "name": "65in Glass Panel", "type": "RM", "on_hand": 0, "yield_pct": 100, "transfer_lag": 0, "unit_holding_cost": 0.010, "sec_per_unit": 0, "size_inch": 65},
            {"item_id": "RM_PANEL_55", "name": "55in Glass Panel", "type": "RM", "on_hand": 5000, "yield_pct": 100, "transfer_lag": 0, "unit_holding_cost": 0.008, "sec_per_unit": 0, "size_inch": 55},
            {"item_id": "SF_65", "name": "SF 65 Module", "type": "SF", "on_hand": 0, "yield_pct": 98, "transfer_lag": 1, "unit_holding_cost": 0.02, "sec_per_unit": 0, "size_inch": 65},
            {"item_id": "SF_55", "name": "SF 55 Module", "type": "SF", "on_hand": 2500, "yield_pct": 98, "transfer_lag": 1, "unit_holding_cost": 0.02, "sec_per_unit": 0, "size_inch": 55},
            {"item_id": "TV65_VIP", "name": "65in Smart TV", "type": "FG", "on_hand": 0, "yield_pct": 98, "transfer_lag": 0, "unit_holding_cost": 0.05, "sec_per_unit": 0, "size_inch": 65},
            {"item_id": "TV55_STD", "name": "55in Smart TV", "type": "FG", "on_hand": 0, "yield_pct": 98, "transfer_lag": 0, "unit_holding_cost": 0.05, "sec_per_unit": 0, "size_inch": 55},
        ]
    )
    bom = pd.DataFrame(
        [
            {"parent_id": "SF_65", "child_id": "RM_PANEL_65", "qty_per": 1},
            {"parent_id": "SF_65", "child_id": "RM_DRV_IC", "qty_per": 1},
            {"parent_id": "SF_55", "child_id": "RM_PANEL_55", "qty_per": 1},
            {"parent_id": "SF_55", "child_id": "RM_DRV_IC", "qty_per": 1},
            {"parent_id": "TV65_VIP", "child_id": "SF_65", "qty_per": 1},
            {"parent_id": "TV55_STD", "child_id": "SF_55", "qty_per": 1},
        ]
    )
    lines = pd.DataFrame(
        [
            {"line_id": "SF_L1", "stage": "SF", "capacity_per_day": 2000, "changeover_loss_units": 80, "daily_operating_cost": 500.0, "changeover_cost": 17000.0},
            {"line_id": "FG_L1", "stage": "FG", "capacity_per_day": 1200, "changeover_loss_units": 100, "daily_operating_cost": 700.0, "changeover_cost": 17000.0},
        ]
    )

    if scenario == "A":
        # Client A (big 65" client, raw ETD Day 10, 7-day QC test -> ready_by Day 3) precedes
        # Client B (ready 55" client, raw ETD Day 11, 7-day QC test -> ready_by Day 4) in Legacy SAP.
        # When RM_PANEL_65 is delayed +2d (Day 1 -> Day 3), SAP starves waiting for Client A and
        # collides on Days 4-5, whereas AI promotes ready Client B onto Days 0-1 and saves major cost!
        orders = pd.DataFrame(
            [
                {
                    "order_id": "ORD_A_65",
                    "customer_id": "CLIENT_A",
                    "customer_tier": "VIP",
                    "fg_id": "TV65_VIP",
                    "qty": 2000,
                    "due_day": 10,
                    "etd_day": 10,
                    "testing_lead_days": 7,
                    "customs_lead_days": 0,
                    "priority_weight": 10,
                    "late_penalty_per_unit": 10.0,
                    "min_fill_rate": 0.95,
                    "is_deadline_negotiable": False,
                    "max_extension_days": 0,
                },
                {
                    "order_id": "ORD_A_65_2",
                    "customer_id": "CLIENT_A",
                    "customer_tier": "VIP",
                    "fg_id": "TV65_VIP",
                    "qty": 1500,
                    "due_day": 14,
                    "etd_day": 14,
                    "testing_lead_days": 7,
                    "customs_lead_days": 0,
                    "priority_weight": 10,
                    "late_penalty_per_unit": 10.0,
                    "min_fill_rate": 0.95,
                    "is_deadline_negotiable": True,
                    "max_extension_days": 2,
                },
                {
                    "order_id": "ORD_B_55",
                    "customer_id": "CLIENT_B",
                    "customer_tier": "STD",
                    "fg_id": "TV55_STD",
                    "qty": 1800,
                    "due_day": 11,
                    "etd_day": 11,
                    "testing_lead_days": 7,
                    "customs_lead_days": 0,
                    "priority_weight": 5,
                    "late_penalty_per_unit": 18.0,
                    "min_fill_rate": 0.90,
                    "is_deadline_negotiable": True,
                    "max_extension_days": 3,
                },
            ]
        )
        po_arrivals = pd.DataFrame(
            [
                {
                    "po_id": "PO_P65_1",
                    "item_id": "RM_PANEL_65",
                    "supplier_id": "SUP_GLASS",
                    "planned_arrival_day": 1,
                    "qty": 4000,
                    "shipping_mode": "SEA",
                    "distance_km": 2200,
                    "port_congestion_idx": 0.6,
                    "reported_delay_days": 2,
                    "delay_reason": "Vessel Delay",
                    "reported_by_dept": "Logistics",
                },
                {
                    "po_id": "PO_IC_1",
                    "item_id": "RM_DRV_IC",
                    "supplier_id": "SUP_IC",
                    "planned_arrival_day": 1,
                    "qty": 4000,
                    "shipping_mode": "AIR",
                    "distance_km": 1200,
                    "port_congestion_idx": 0.2,
                    "reported_delay_days": 0,
                    "delay_reason": "None",
                    "reported_by_dept": "Purchasing",
                },
            ]
        )
    elif scenario == "B":
        # Small Client C urgent deadline with heavy contract penalty vs Client B
        items.loc[items["item_id"] == "SF_65", "on_hand"] = 2500
        orders = pd.DataFrame(
            [
                {
                    "order_id": "ORD_B_55",
                    "customer_id": "CLIENT_B",
                    "customer_tier": "STD",
                    "fg_id": "TV55_STD",
                    "qty": 1100,
                    "due_day": 0,
                    "etd_day": 0,
                    "testing_lead_days": 0,
                    "customs_lead_days": 0,
                    "priority_weight": 5,
                    "late_penalty_per_unit": 20.0,
                    "min_fill_rate": 0.90,
                    "is_deadline_negotiable": True,
                    "max_extension_days": 3,
                },
                {
                    "order_id": "ORD_C_65",
                    "customer_id": "CLIENT_C",
                    "customer_tier": "ECO",
                    "fg_id": "TV65_VIP",
                    "qty": 1100,
                    "due_day": 0,
                    "etd_day": 0,
                    "testing_lead_days": 0,
                    "customs_lead_days": 0,
                    "priority_weight": 3,
                    "late_penalty_per_unit": 30.0,
                    "min_fill_rate": 0.90,
                    "is_deadline_negotiable": True,
                    "max_extension_days": 3,
                },
            ]
        )
        po_arrivals = pd.DataFrame(
            [
                {
                    "po_id": "PO_IC_B",
                    "item_id": "RM_DRV_IC",
                    "supplier_id": "SUP_IC",
                    "planned_arrival_day": 0,
                    "qty": 3000,
                    "shipping_mode": "AIR",
                    "distance_km": 1000,
                    "port_congestion_idx": 0.2,
                    "reported_delay_days": 0,
                    "delay_reason": "None",
                    "reported_by_dept": "Purchasing",
                }
            ]
        )
    else:
        # Scenario C: Severe multi-material port congestion shock across shared DRV_IC + PANEL_65
        items.loc[items["item_id"] == "RM_DRV_IC", "on_hand"] = 500
        items.loc[items["item_id"] == "SF_55", "on_hand"] = 500
        orders = pd.DataFrame(
            [
                {
                    "order_id": "ORD_A_VIP",
                    "customer_id": "CLIENT_A",
                    "customer_tier": "VIP",
                    "fg_id": "TV65_VIP",
                    "qty": 2000,
                    "due_day": 12,
                    "etd_day": 12,
                    "testing_lead_days": 7,
                    "customs_lead_days": 0,
                    "priority_weight": 10,
                    "late_penalty_per_unit": 15.0,
                    "min_fill_rate": 0.95,
                    "is_deadline_negotiable": False,
                    "max_extension_days": 0,
                },
                {
                    "order_id": "ORD_B_STD",
                    "customer_id": "CLIENT_B",
                    "customer_tier": "STD",
                    "fg_id": "TV55_STD",
                    "qty": 1500,
                    "due_day": 10,
                    "etd_day": 10,
                    "testing_lead_days": 0,
                    "customs_lead_days": 3,
                    "priority_weight": 5,
                    "late_penalty_per_unit": 10.0,
                    "min_fill_rate": 0.90,
                    "is_deadline_negotiable": True,
                    "max_extension_days": 3,
                },
                {
                    "order_id": "ORD_C_ECO",
                    "customer_id": "CLIENT_C",
                    "customer_tier": "ECO",
                    "fg_id": "TV55_STD",
                    "qty": 1000,
                    "due_day": 11,
                    "etd_day": 11,
                    "testing_lead_days": 0,
                    "customs_lead_days": 0,
                    "priority_weight": 2,
                    "late_penalty_per_unit": 8.0,
                    "min_fill_rate": 0.90,
                    "is_deadline_negotiable": True,
                    "max_extension_days": 3,
                },
            ]
        )
        po_arrivals = pd.DataFrame(
            [
                {
                    "po_id": "PO_IC_SHOCK",
                    "item_id": "RM_DRV_IC",
                    "supplier_id": "SUP_IC",
                    "planned_arrival_day": 2,
                    "qty": 4000,
                    "shipping_mode": "SEA",
                    "distance_km": 2500,
                    "port_congestion_idx": 0.9,
                    "reported_delay_days": 4,
                    "delay_reason": "Port Congestion",
                    "reported_by_dept": "Logistics",
                },
                {
                    "po_id": "PO_P65_SHOCK",
                    "item_id": "RM_PANEL_65",
                    "supplier_id": "SUP_GLASS",
                    "planned_arrival_day": 2,
                    "qty": 2500,
                    "shipping_mode": "SEA",
                    "distance_km": 2500,
                    "port_congestion_idx": 0.9,
                    "reported_delay_days": 3,
                    "delay_reason": "Customs Clearance",
                    "reported_by_dept": "Customs",
                },
            ]
        )

    orders["ready_by_day"] = (
        orders["etd_day"] - orders["testing_lead_days"] - orders["customs_lead_days"]
    ).clip(lower=0)
    return ODMDataBundle(
        items=items,
        bom=bom,
        lines=lines,
        orders=orders,
        po_arrivals=po_arrivals,
        supplier_history=pd.DataFrame(),
        source_format="csv_v2",
        horizon_days=18,
    )


def test_sap_static_baseline_sorting_starvation_and_ai_cost_advantage() -> None:
    bundle = _build_showcase_demo_bundle("A")

    sap_res = run_sap_static_baseline(
        bundle=bundle,
        arrival_mode="planned",
        t0=0,
        horizon_days=18,
        simulate_realized_delays=True,
    )
    assert sap_res.short_code == "SAP Static"
    assert sap_res.status == "HEURISTIC"

    w_b = replace(SCENARIO_PRESETS["Option B"], arrival_mode="planned")
    ai_res = solve_cpsat_schedule(bundle=bundle, weights=w_b, t0=0, horizon_days=18, max_time_in_seconds=4.0)
    assert ai_res.status in ("OPTIMAL", "FEASIBLE")

    realized_po = compute_effective_po_arrivals(bundle.po_arrivals, arrival_mode="planned", t0=0)
    sap_rep = evaluate_schedule(sap_res, bundle, realized_po_df=realized_po)
    ai_rep = evaluate_schedule(
        ai_res,
        bundle,
        realized_po_df=realized_po,
        baseline_schedule_df=sap_res.schedule_df,
        sap_total_cost_usd=float(sap_rep.kpi_summary["Total_Disruption_Cost_USD"]),
    )

    # AI beats Legacy SAP Static in total monetary disruption cost and protects pre-delivery buffers
    assert float(ai_rep.kpi_summary["Total_Disruption_Cost_USD"]) <= float(
        sap_rep.kpi_summary["Total_Disruption_Cost_USD"]
    )
    assert float(ai_rep.kpi_summary["Cost_Saved_vs_SAP_USD"]) >= 0.0
    assert float(ai_rep.kpi_summary["OTD_Pct"]) >= float(sap_rep.kpi_summary["OTD_Pct"])


def test_swap_narrator_v2_four_bullets_and_order_swap_detection() -> None:
    bundle = _build_showcase_demo_bundle("A")
    sap_res = run_sap_static_baseline(bundle, arrival_mode="planned", t0=0, horizon_days=18)
    w_b = replace(SCENARIO_PRESETS["Option B"], arrival_mode="planned")
    ai_res = solve_cpsat_schedule(bundle, weights=w_b, t0=0, horizon_days=18, max_time_in_seconds=4.0)

    realized_po = compute_effective_po_arrivals(bundle.po_arrivals, arrival_mode="planned", t0=0)
    sap_rep = evaluate_schedule(sap_res, bundle, realized_po_df=realized_po)
    ai_rep = evaluate_schedule(
        ai_res,
        bundle,
        realized_po_df=realized_po,
        baseline_schedule_df=sap_res.schedule_df,
        sap_total_cost_usd=float(sap_rep.kpi_summary["Total_Disruption_Cost_USD"]),
    )

    alerts = [
        {
            "po_id": "PO_P65_1",
            "material_id": "RM_PANEL_65",
            "reported_delay_days": 2,
            "delay_reason": "Vessel Delay",
        }
    ]
    swaps = detect_order_swaps(
        ai_schedule_df=ai_rep.executed_schedule_df,
        sap_schedule_df=sap_rep.executed_schedule_df,
        bundle=bundle,
        active_delay_alerts=alerts,
        t0=0,
    )
    assert "RM_PANEL_65" in swaps["affected_materials"]
    assert "TV65_VIP" in swaps["affected_fg_skus"]
    assert len(swaps["action_summary"]) > 10

    comp_df = build_comparison_table([sap_rep, ai_rep])
    bullets = generate_v2_explanation_bullets(
        comp_df,
        selected_option="Option B",
        baseline_code="SAP Static",
        active_delay_alerts=alerts,
        swap_analysis=swaps,
    )
    assert len(bullets) == 4
    assert "RM_PANEL_65" in bullets[0] and "Vessel Delay" in bullets[0]
    assert bullets[1].startswith("Action:")
    assert "SAP Static" in bullets[2] and "Changeover" in bullets[2]
    assert bullets[3].startswith("Negotiation Advice:")

    md = generate_tradeoff_narrative(
        comp_df,
        baseline_code="SAP Static",
        selected_option="Option B",
        active_delay_alerts=alerts,
        swap_analysis=swaps,
    )
    assert "**Trigger:**" in md
    assert "**Action:**" in md
    assert "**Cost Impact" in md
    assert "**Negotiation Advice:**" in md


def test_e2e_three_demo_stories_under_10s(tmp_path: Path) -> None:
    """End-to-end Milestone Gate: Run all 3 M1 showcase stories through service.py in < 10s each."""
    # Story A: Client A 65" material delayed 2d -> AI promotes ready Client B 55" order & beats SAP Static
    dir_a = _write_demo_csv_dir(tmp_path / "story_a", _build_showcase_demo_bundle("A"))
    summary_a = get_daily_summary(dir_a, current_day=0)
    assert summary_a["counts"]["orders"] == 3

    res_a = run_daily_reschedule(dir_a, current_day=0, selected_option="Option B", max_time_in_seconds=1.5)
    decoded_a = json.loads(json.dumps(res_a, allow_nan=False))
    assert decoded_a["metadata"]["solver_status"] in ("OPTIMAL", "FEASIBLE")
    assert decoded_a["metadata"]["total_runtime_sec"] < 10.0
    assert decoded_a["cost_summary"]["cost_saved_vs_sap_static"] >= 0.0
    assert "swap_analysis" in decoded_a
    assert len(decoded_a["explanation_bullets"]) == 4

    # Story B: Client C urgent deadline -> compare +2d negotiation extension vs strict_lock refusal
    dir_b = _write_demo_csv_dir(tmp_path / "story_b", _build_showcase_demo_bundle("B"))
    res_b_ext = run_daily_reschedule(
        dir_b,
        current_day=0,
        deadline_extensions={"ORD_B_55": 2},
        selected_option="Option B",
        max_time_in_seconds=1.5,
    )
    res_b_lock = run_daily_reschedule(
        dir_b,
        current_day=0,
        strict_locks=["ORD_B_55"],
        selected_option="Option B",
        max_time_in_seconds=1.5,
    )
    assert res_b_ext["metadata"]["total_runtime_sec"] < 10.0
    assert res_b_lock["metadata"]["total_runtime_sec"] < 10.0
    assert res_b_ext["cost_summary"]["total_cost"] <= res_b_lock["cost_summary"]["total_cost"]
    status_b_lock = next(o for o in res_b_lock["order_status"] if o["order_id"] == "ORD_B_55")
    assert status_b_lock["strict_deadline_lock"] is True

    # Story C: Multi-material port congestion shock -> never INFEASIBLE, valid JSON in < 10s
    dir_c = _write_demo_csv_dir(tmp_path / "story_c", _build_showcase_demo_bundle("C"))
    res_c = run_daily_reschedule(dir_c, current_day=0, selected_option="Option B", max_time_in_seconds=1.5)
    decoded_c = json.loads(json.dumps(res_c, allow_nan=False))
    assert decoded_c["metadata"]["solver_status"] in ("OPTIMAL", "FEASIBLE")
    assert decoded_c["metadata"]["total_runtime_sec"] < 10.0
    assert len(decoded_c["sap_baseline_comparison"]) == 5
