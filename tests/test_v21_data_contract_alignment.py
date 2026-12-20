"""v2.1 Data Contract Alignment Tests (M1 Finalized Business Rules).

Verifies:
  1. Decoupled 1 stable ``input_context.xlsx`` + 3 daily/weekly operational workbooks
     (``input_orders.xlsx``, ``input_production.xlsx``, ``input_materials.xlsx``) & closed PO deduplication.
  2. Configurable ``~$17,000`` economic changeover cost alongside direct-labor cost transparency.
  3. Strict ``partial_allowed = 0`` binary full-shipment delivery and OTD evaluation per ``shipment_id``.
  4. ``Original SAP Production Plan`` (``input_production -> production_plan``) baseline execution
     and positive AI cost savings on official ``data_2`` in ``<= 15s``.
"""

from __future__ import annotations

import shutil
from dataclasses import replace
from pathlib import Path

import pandas as pd

from src.kpi.evaluator import evaluate_schedule
from src.solver.baselines import run_sap_static_baseline
from src.solver.cpsat_rescheduler import (
    ODMDataBundle,
    SCENARIO_PRESETS,
    load_odm_bundle,
    solve_cpsat_schedule,
)
from src.solver.data2_loader import (
    INACTIVE_PO_STATUSES,
    is_data2_excel_dir,
    normalize_po_status,
)
from src.solver.service import get_daily_summary, run_daily_reschedule


def test_split_context_and_operational_workbooks_plus_closed_po_dedup(tmp_path: Path) -> None:
    """Operational directory with only 3 daily/weekly workbooks resolves stable input_context.xlsx cleanly."""
    src_dir = Path("data_2") if Path("data_2").is_dir() else Path("data/scenarios/example")
    op_dir = tmp_path / "daily_snapshot_day5"
    op_dir.mkdir(parents=True, exist_ok=True)
    for fname in ("input_orders.xlsx", "input_production.xlsx", "input_materials.xlsx"):
        shutil.copy2(src_dir / fname, op_dir / fname)

    ctx_file = src_dir / "input_context.xlsx"
    assert is_data2_excel_dir(op_dir, context_path=ctx_file)

    bundle = load_odm_bundle(op_dir, context_path=ctx_file)
    assert bundle.source_format == "excel_data2"
    assert bundle.shipments is not None and len(bundle.shipments) == 82
    assert bundle.production_plan is not None and len(bundle.production_plan) == 28

    summary = get_daily_summary(data_dir=op_dir, current_day=5, context_path=ctx_file)
    assert summary["counts"]["orders"] == 40
    assert summary["counts"]["shipments"] == 82
    assert summary["counts"]["production_plan_rows"] == 28

    # Verify closed/received/cancelled Vietnamese & English statuses map to inactive PO statuses
    for raw_st in ("đã nhập kho", "received", "completed", "closed", "đã hủy", "cancelled"):
        assert normalize_po_status(raw_st) in INACTIVE_PO_STATUSES


def test_configurable_17000_economic_changeover_cost_and_direct_labor_transparency() -> None:
    """Default data_2 load prices changeovers at $17,000 economic cost while retaining direct labor cost."""
    b_default = load_odm_bundle("data_2")
    assert (b_default.lines["changeover_cost"] == 17000.0).all()
    assert (b_default.lines["direct_labor_changeover_cost_usd"] < 500.0).all()
    assert (b_default.lines["direct_labor_changeover_cost_usd"] > 0.0).all()

    b_custom = load_odm_bundle("data_2", economic_changeover_cost_usd=18500.0)
    assert (b_custom.lines["changeover_cost"] == 18500.0).all()

    b_labor_only = load_odm_bundle("data_2", economic_changeover_cost_usd=0.0)
    assert (
        b_labor_only.lines["changeover_cost"]
        == b_labor_only.lines["direct_labor_changeover_cost_usd"]
    ).all()


def test_strict_partial_allowed_zero_binary_shipment_otd_per_shipment_id() -> None:
    """Under partial_allowed=0, 90% ready before ready_by_day scores 0% OTD for that shipment_id."""
    items = pd.DataFrame(
        [
            {"item_id": "RM_1", "name": "RM", "type": "RM", "on_hand": 1000, "yield_pct": 100, "transfer_lag": 0, "unit_holding_cost": 0.01, "sec_per_unit": 0, "size_inch": 0},
            {"item_id": "SF_1", "name": "SF", "type": "SF", "on_hand": 1000, "yield_pct": 100, "transfer_lag": 0, "unit_holding_cost": 0.01, "sec_per_unit": 0, "size_inch": 55},
            {"item_id": "TV55", "name": "TV55", "type": "FG", "on_hand": 0, "yield_pct": 100, "transfer_lag": 0, "unit_holding_cost": 0.02, "sec_per_unit": 0, "size_inch": 55},
        ]
    )
    bom = pd.DataFrame(
        [
            {"parent_id": "SF_1", "child_id": "RM_1", "qty_per": 1},
            {"parent_id": "TV55", "child_id": "SF_1", "qty_per": 1},
        ]
    )
    # FG line capacity is 90 units/day -> by Day 0 max FG output is 90 units; by Day 1 max is 180 units
    lines = pd.DataFrame(
        [
            {"line_id": "SF_L1", "stage": "SF", "capacity_per_day": 200, "changeover_loss_units": 5, "daily_operating_cost": 100.0, "changeover_cost": 17000.0},
            {"line_id": "FG_L1", "stage": "FG", "capacity_per_day": 90, "changeover_loss_units": 5, "daily_operating_cost": 100.0, "changeover_cost": 17000.0},
        ]
    )
    orders = pd.DataFrame(
        [
            {
                "order_id": "ORD_SPLIT",
                "customer_id": "CUST_STRICT",
                "customer_tier": "VIP",
                "fg_id": "TV55",
                "qty": 150,
                "due_day": 2,
                "etd_day": 2,
                "ready_by_day": 2,
                "testing_lead_days": 0,
                "customs_lead_days": 0,
                "priority_weight": 10,
                "late_penalty_per_unit": 20.0,
                "penalty_usd_unit_day": 4.0,
                "min_fill_rate": 0.95,
                "partial_allowed": False,
            }
        ]
    )
    # Split ORD_SPLIT (150 units) into S1 (100 units ready_by Day 0 -> max possible is 90 < 100!)
    # and S2 (50 units ready_by Day 1 -> 180 >= 50, achievable in full!)
    shipments = pd.DataFrame(
        [
            {
                "shipment_id": "ORD_SPLIT-S1",
                "order_id": "ORD_SPLIT",
                "customer_id": "CUST_STRICT",
                "customer_tier": "VIP",
                "fg_id": "TV55",
                "ship_qty": 100,
                "due_day": 0,
                "etd_day": 0,
                "ready_by_day": 0,
                "testing_lead_days": 0,
                "customs_lead_days": 0,
                "priority_weight": 10,
                "late_penalty_per_unit": 4.0,
                "penalty_usd_unit_day": 4.0,
                "min_fill_rate": 0.95,
                "partial_allowed": False,
            },
            {
                "shipment_id": "ORD_SPLIT-S2",
                "order_id": "ORD_SPLIT",
                "customer_id": "CUST_STRICT",
                "customer_tier": "VIP",
                "fg_id": "TV55",
                "ship_qty": 50,
                "due_day": 1,
                "etd_day": 1,
                "ready_by_day": 1,
                "testing_lead_days": 0,
                "customs_lead_days": 0,
                "priority_weight": 10,
                "late_penalty_per_unit": 4.0,
                "penalty_usd_unit_day": 4.0,
                "min_fill_rate": 0.95,
                "partial_allowed": False,
            },
        ]
    )
    bundle = ODMDataBundle(
        items=items,
        bom=bom,
        lines=lines,
        orders=orders,
        po_arrivals=pd.DataFrame(columns=["po_id", "item_id", "supplier_id", "planned_arrival_day", "qty"]),
        supplier_history=pd.DataFrame(),
        source_format="excel_data2",
        horizon_days=4,
        shipments=shipments,
    )
    w_b = replace(SCENARIO_PRESETS["Option B"], arrival_mode="planned")
    res = solve_cpsat_schedule(bundle, weights=w_b, horizon_days=4, max_time_in_seconds=3.0)
    rep = evaluate_schedule(res, bundle)

    s_df = rep.shipment_fulfillment_df.set_index("shipment_id")
    # S1 cannot reach 100 on Day 0 (cap=90) -> under partial_allowed=0, S1 on_time_units MUST be 0 (not 90!)
    assert int(s_df.loc["ORD_SPLIT-S1", "on_time_units"]) == 0
    assert bool(s_df.loc["ORD_SPLIT-S1", "delivered_on_time"]) is False
    # S1 completes in full on Day 1 (1 day late)
    assert int(s_df.loc["ORD_SPLIT-S1", "horizon_filled_units"]) == 100
    assert int(s_df.loc["ORD_SPLIT-S1", "days_late"]) == 1

    # S2 (50 units due Day 1) is delivered in full on time!
    assert int(s_df.loc["ORD_SPLIT-S2", "on_time_units"]) == 50
    assert bool(s_df.loc["ORD_SPLIT-S2", "delivered_on_time"]) is True
    assert rep.kpi_summary["On_Time_Shipments"] == 1
    assert rep.kpi_summary["Total_Shipments"] == 2
    assert rep.kpi_summary["Shipment_OTD_Pct"] == 50.0


def test_original_sap_production_plan_baseline_and_ai_savings_on_data2() -> None:
    """Official data_2 executes Original SAP Production Plan baseline and AI Option B saves cost in <=15s."""
    bundle = load_odm_bundle("data_2")
    sap_res = run_sap_static_baseline(bundle, t0=5, horizon_days=bundle.horizon_days)
    assert "Original SAP Production Plan" in sap_res.scenario_name
    assert not sap_res.schedule_df.empty

    payload = run_daily_reschedule(
        data_dir="data_2",
        current_day=5,
        selected_option="Option B",
        max_time_in_seconds=2.5,
    )
    assert payload["metadata"]["baseline_plan_source"] == "original_sap_production_plan"
    assert payload["metadata"]["economic_changeover_cost_usd"] == 17000.0
    assert payload["metadata"]["full_shipment_delivery_enforced"] is True
    assert payload["metadata"]["total_runtime_sec"] <= 15.0

    assert len(payload["shipment_status"]) == 82
    assert all(s["partial_allowed"] is False for s in payload["shipment_status"])
    assert all(s["on_time_qty"] in (0, s["ship_qty"]) for s in payload["shipment_status"])

    # AI Option B outperforms Original SAP Production Plan in total disruption cost
    assert float(payload["cost_summary"]["cost_saved_vs_sap_static"]) > 0.0
