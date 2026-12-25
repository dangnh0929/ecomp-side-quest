"""Tests for Data Lead (M1) Non-Destructive Extensions.

Verifies all 3 additive extensions while preserving 100% backward compatibility:
  1. Direct-labor reference changeover cost presets ($13 Low / $26 Medium / $39 High / Sheet)
     alongside the default $17,000 full economic switching cost.
  2. Conditional ``partial_delivery_policy="customer_rule"``:
       - ``partial_allowed = 1`` -> per-``shipment_id`` independent evaluation
       - ``partial_allowed = 0`` -> per-``order_id`` strict all-or-nothing evaluation
     alongside default ``strict_shipment``.
  3. Pure rule-based ``run_edd_baseline()``, ``use_production_plan=False`` toggle on SAP Static,
     and ``evaluate_weekly_plan_adherence()`` treating ``production_plan`` as a weekly target only.
"""

from __future__ import annotations

from dataclasses import replace

import pandas as pd
import pytest

from src.kpi.evaluator import evaluate_schedule, evaluate_weekly_plan_adherence
from src.solver.baselines import (
    run_edd_baseline,
    run_fcfs_baseline,
    run_sap_static_baseline,
)
from src.solver.cpsat_rescheduler import (
    ODMDataBundle,
    SCENARIO_PRESETS,
    build_effective_shipments_table,
    load_odm_bundle,
    solve_cpsat_schedule,
)
from src.solver.data2_loader import CHANGEOVER_COST_PRESETS, DEFAULT_CHANGEOVER_COST_USD


def test_direct_labor_changeover_presets_vs_default_economic() -> None:
    """Presets ($13/$26/$39/sheet) work cleanly without altering default $17,000 economic cost."""
    b_default = load_odm_bundle("data_2")
    assert (b_default.lines["changeover_cost"] == DEFAULT_CHANGEOVER_COST_USD).all()

    for preset, expected in (
        ("direct_labor_low", 13.0),
        ("direct_labor_medium", 26.0),
        ("direct_labor_high", 39.0),
    ):
        assert CHANGEOVER_COST_PRESETS[preset] == expected
        b = load_odm_bundle("data_2", changeover_cost_preset=preset)
        assert (b.lines["changeover_cost"] == expected).all()

    b_sheet = load_odm_bundle("data_2", changeover_cost_preset="direct_labor_sheet")
    assert float(b_sheet.lines["changeover_cost"].min()) == pytest.approx(12.58, abs=0.05)
    assert float(b_sheet.lines["changeover_cost"].max()) == pytest.approx(39.30, abs=0.05)


def test_customer_rule_partial_allowed_shipment_vs_order_all_or_nothing() -> None:
    """customer_rule evaluates partial_allowed=1 per shipment_id and partial_allowed=0 per order_id all-or-nothing."""
    # Verify on official data_2
    b_rule = load_odm_bundle("data_2", partial_delivery_policy="customer_rule")
    assert b_rule.partial_delivery_policy == "customer_rule"
    ship_tbl, _ = build_effective_shipments_table(b_rule)

    part_rows = ship_tbl[ship_tbl["partial_allowed"]]
    strict_rows = ship_tbl[~ship_tbl["partial_allowed"]]
    assert not part_rows.empty
    assert not strict_rows.empty
    assert (part_rows["evaluation_unit"] == "shipment_id").all()
    assert (strict_rows["evaluation_unit"] == "order_id").all()
    # Strict rows use order_id as canonical unit identifier
    assert (strict_rows["shipment_id"] == strict_rows["order_id"]).all()

    # Verify strict all-or-nothing collapse even when a partial_allowed=0 order has 2 shipment rows
    items = pd.DataFrame(
        [
            {"item_id": "RM_1", "name": "RM", "type": "RM", "on_hand": 5000, "yield_pct": 100, "transfer_lag": 0, "unit_holding_cost": 0.001, "sec_per_unit": 0, "size_inch": 0},
            {"item_id": "SF_1", "name": "SF", "type": "SF", "on_hand": 5000, "yield_pct": 100, "transfer_lag": 0, "unit_holding_cost": 0.01, "sec_per_unit": 0, "size_inch": 55},
            {"item_id": "TV55", "name": "TV55", "type": "FG", "on_hand": 0, "yield_pct": 100, "transfer_lag": 0, "unit_holding_cost": 0.02, "sec_per_unit": 0, "size_inch": 55},
        ]
    )
    bom = pd.DataFrame(
        [
            {"parent_id": "SF_1", "child_id": "RM_1", "qty_per": 1},
            {"parent_id": "TV55", "child_id": "SF_1", "qty_per": 1},
        ]
    )
    lines = pd.DataFrame(
        [
            {"line_id": "SF_L1", "stage": "SF", "capacity_per_day": 500, "changeover_loss_units": 0, "daily_operating_cost": 100.0, "changeover_cost": 26.0},
            {"line_id": "FG_L1", "stage": "FG", "capacity_per_day": 100, "changeover_loss_units": 0, "daily_operating_cost": 100.0, "changeover_cost": 26.0},
        ]
    )
    # Only 100 units/day capacity -> by day 0, only 100 units can be made!
    # ORD_STRICT (partial_allowed=0, qty=200, split into 2x100 shipments, due day 0) MUST get 0 on-time units.
    # ORD_PART (partial_allowed=1, qty=200, split into S1=100 due day 1, S2=100 due day 3) gets S1 & S2 independently!
    orders = pd.DataFrame(
        [
            {"order_id": "ORD_STRICT", "customer_id": "C_S", "customer_tier": "ECO", "fg_id": "TV55", "qty": 200, "due_day": 0, "etd_day": 0, "ready_by_day": 0, "testing_lead_days": 0, "customs_lead_days": 0, "priority_weight": 5, "late_penalty_per_unit": 5.0, "penalty_usd_unit_day": 5.0, "min_fill_rate": 0.0, "partial_allowed": False},
            {"order_id": "ORD_PART", "customer_id": "C_L", "customer_tier": "VIP", "fg_id": "TV55", "qty": 200, "due_day": 3, "etd_day": 3, "ready_by_day": 3, "testing_lead_days": 0, "customs_lead_days": 0, "priority_weight": 10, "late_penalty_per_unit": 2.0, "penalty_usd_unit_day": 2.0, "min_fill_rate": 0.0, "partial_allowed": True},
        ]
    )
    shipments = pd.DataFrame(
        [
            {"shipment_id": "ORD_STRICT-S1", "order_id": "ORD_STRICT", "customer_id": "C_S", "fg_id": "TV55", "ship_qty": 100, "etd_day": 0, "ready_by_day": 0, "partial_allowed": False},
            {"shipment_id": "ORD_STRICT-S2", "order_id": "ORD_STRICT", "customer_id": "C_S", "fg_id": "TV55", "ship_qty": 100, "etd_day": 0, "ready_by_day": 0, "partial_allowed": False},
            {"shipment_id": "ORD_PART-S1", "order_id": "ORD_PART", "customer_id": "C_L", "fg_id": "TV55", "ship_qty": 100, "etd_day": 1, "ready_by_day": 1, "partial_allowed": True},
            {"shipment_id": "ORD_PART-S2", "order_id": "ORD_PART", "customer_id": "C_L", "fg_id": "TV55", "ship_qty": 100, "etd_day": 3, "ready_by_day": 3, "partial_allowed": True},
        ]
    )
    po = pd.DataFrame(columns=["po_id", "item_id", "supplier_id", "planned_arrival_day", "qty", "shipping_mode", "distance_km", "port_congestion_idx", "reported_delay_days", "delay_reason", "reported_by_dept"])
    bundle = ODMDataBundle(
        items=items,
        bom=bom,
        lines=lines,
        orders=orders,
        po_arrivals=po,
        supplier_history=pd.DataFrame(),
        shipments=shipments,
        horizon_days=5,
        partial_delivery_policy="customer_rule",
    )

    eff_sh, _ = build_effective_shipments_table(bundle)
    assert len(eff_sh) == 3  # 1 collapsed ORD_STRICT + 2 independent ORD_PART shipments
    w = replace(SCENARIO_PRESETS["Option B"], arrival_mode="planned")
    res = solve_cpsat_schedule(bundle, weights=w, horizon_days=5, max_time_in_seconds=3.0)
    rep = evaluate_schedule(res, bundle)
    assert rep.kpi_summary["Evaluation_Policy"] == "customer_rule"

    strict_eval = rep.shipment_fulfillment_df[rep.shipment_fulfillment_df["order_id"] == "ORD_STRICT"]
    assert len(strict_eval) == 1
    assert strict_eval.iloc[0]["evaluation_unit"] == "order_id"
    assert int(strict_eval.iloc[0]["on_time_units"]) == 0  # strict all-or-nothing: 100 < 200 -> 0 on-time!
    assert float(strict_eval.iloc[0]["sla_penalty_cost"]) > 0.0

    part_eval = rep.shipment_fulfillment_df[rep.shipment_fulfillment_df["order_id"] == "ORD_PART"]
    assert len(part_eval) == 2
    assert (part_eval["evaluation_unit"] == "shipment_id").all()
    assert int(part_eval["on_time_units"].sum()) == 200  # both independent shipments on time!


def test_rule_based_edd_and_weekly_production_plan_reference() -> None:
    """Pure rule-based EDD runs cleanly and production_plan is evaluated as weekly target reference."""
    bundle = load_odm_bundle("data_2", changeover_cost_preset="direct_labor_medium", partial_delivery_policy="customer_rule")
    fcfs_res = run_fcfs_baseline(bundle, arrival_mode="planned", t0=5)
    edd_res = run_edd_baseline(bundle, arrival_mode="planned", t0=5)
    sap_no_pp = run_sap_static_baseline(bundle, arrival_mode="planned", t0=5, use_production_plan=False)

    assert edd_res.short_code == "EDD"
    assert not edd_res.schedule_df.empty
    assert sap_no_pp.scenario_name == "Legacy SAP Static (Deadline+Volume)"

    rep_edd = evaluate_schedule(edd_res, bundle)
    rep_fcfs = evaluate_schedule(fcfs_res, bundle)
    assert "Weekly_Target_Attainment_Pct" in rep_edd.kpi_summary
    assert 0.0 <= float(rep_edd.kpi_summary["Weekly_Target_Attainment_Pct"]) <= 100.0
    assert float(rep_edd.kpi_summary["OTD_Pct"]) >= float(rep_fcfs.kpi_summary["OTD_Pct"]) - 5.0

    adherence = evaluate_weekly_plan_adherence(
        edd_res.schedule_df, bundle.production_plan, horizon_days=int(bundle.horizon_days or 84)
    )
    assert adherence is not None
    assert adherence["weekly_target_total_units"] > 0
    assert not adherence["weekly_breakdown_df"].empty
