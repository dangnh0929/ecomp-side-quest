"""Unit tests for the v2.0 data_2 Excel adapter, fallback defaults, and stateless service API."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.solver.cpsat_rescheduler import load_odm_bundle
from src.solver.data2_loader import (
    apply_observed_material_updates,
    is_data2_excel_dir,
)
from src.solver.service import (
    CONTRACT_VERSION,
    get_daily_summary,
    run_daily_reschedule,
)


REQUIRED_SERVICE_KEYS = {
    "contract_version",
    "metadata",
    "schedules",
    "cost_summary",
    "order_status",
    "negotiation_candidates",
    "tradeoff_options",
    "sap_baseline_comparison",
    "explanation_text",
    "explanation_bullets",
}


def test_data2_excel_ingestion_and_normalization() -> None:
    assert is_data2_excel_dir("data_2")
    assert not is_data2_excel_dir("data/odm_tv_v1")

    bundle = load_odm_bundle("data_2")
    assert bundle.source_format == "excel_data2"
    assert bundle.planning_start_date is not None
    assert bundle.horizon_days is not None and bundle.horizon_days > 0

    # Verify normalized master & operational tables
    assert bundle.customers is not None and not bundle.customers.empty
    assert set(bundle.customers["segment"].unique()).issubset({"LARGE", "SMALL", "MEDIUM"})
    assert bundle.shipments is not None and not bundle.shipments.empty
    assert bundle.line_calendar is not None and not bundle.line_calendar.empty
    assert bundle.production_plan is not None and not bundle.production_plan.empty
    assert bundle.material_plan_updates is not None and not bundle.material_plan_updates.empty

    # Verify orders carry pre-shipment test & customs buffers
    assert {"testing_lead_days", "customs_lead_days", "etd_day", "ready_by_day"}.issubset(
        bundle.orders.columns
    )
    assert (
        bundle.orders["ready_by_day"]
        == bundle.orders["etd_day"]
        - bundle.orders["testing_lead_days"]
        - bundle.orders["customs_lead_days"]
    ).all()

    # Verify normalized PO statuses & line changeover costs
    assert set(bundle.po_arrivals["status"].unique()).issubset({"approved", "proposed"})
    assert (bundle.lines["changeover_cost"] > 0).all()
    assert (bundle.items[bundle.items["type"] == "FG"]["sec_per_unit"] > 0).all()


def test_observed_material_updates_temporal_causality() -> None:
    bundle = load_odm_bundle("data_2")
    _, alerts_d0 = apply_observed_material_updates(
        bundle.po_arrivals, bundle.material_plan_updates, current_day=0
    )
    _, alerts_d10 = apply_observed_material_updates(
        bundle.po_arrivals, bundle.material_plan_updates, current_day=10
    )

    assert all(a["update_day"] <= 0 for a in alerts_d0)
    assert all(a["update_day"] <= 10 for a in alerts_d10)
    assert len(alerts_d10) >= len(alerts_d0)


def test_daily_summary_json_serializable() -> None:
    for data_dir, day in (("data/odm_tv_v1", 0), ("data_2", 5)):
        summary = get_daily_summary(data_dir=data_dir, current_day=day)
        encoded = json.dumps(summary, allow_nan=False)
        decoded = json.loads(encoded)
        assert decoded["contract_version"] == CONTRACT_VERSION
        assert decoded["counts"]["orders"] > 0
        assert "synthetic" in decoded["synthetic_data_disclosure"].lower()


def test_run_daily_reschedule_v1_contract_and_overrides() -> None:
    v1_bundle = load_odm_bundle("data/odm_tv_v1")
    oid_1 = str(v1_bundle.orders["order_id"].iloc[0])
    oid_2 = str(v1_bundle.orders["order_id"].iloc[1])
    rm_item = str(v1_bundle.po_arrivals["item_id"].iloc[0])

    payload = run_daily_reschedule(
        data_dir="data/odm_tv_v1",
        current_day=0,
        delay_overrides={rm_item: 2},
        weight_overrides={oid_1: 2.0},
        deadline_extensions={oid_2: 2},
        selected_option="Option B",
        max_time_in_seconds=1.5,
    )
    encoded = json.dumps(payload, allow_nan=False)
    decoded = json.loads(encoded)

    assert REQUIRED_SERVICE_KEYS.issubset(decoded.keys())
    assert decoded["metadata"]["solver_status"] in ("OPTIMAL", "FEASIBLE")
    assert decoded["metadata"]["total_runtime_sec"] <= 10.0
    assert decoded["metadata"]["applied_overrides"]["weight_overrides"][oid_1] == 2.0
    assert decoded["metadata"]["applied_overrides"]["deadline_extensions"][oid_2] == 2
    assert len(decoded["metadata"]["applied_overrides"]["delay_overrides"]) > 0
    assert set(decoded["tradeoff_options"].keys()) == {"Option A", "Option B", "Option C"}
    assert len(decoded["sap_baseline_comparison"]) == 5


def test_run_daily_reschedule_data2_contract_and_statelessness() -> None:
    clean_bundle = load_odm_bundle("data_2")
    target_oid = str(clean_bundle.orders["order_id"].iloc[0])
    target_cid = str(clean_bundle.orders["customer_id"].iloc[0])
    orig_etd = int(clean_bundle.orders.loc[clean_bundle.orders["order_id"] == target_oid, "etd_day"].iloc[0])

    payload = run_daily_reschedule(
        data_dir="data_2",
        current_day=5,
        deadline_extensions={target_oid: 2},
        weight_overrides={target_cid: 2.5},
        selected_option="Option B",
        max_time_in_seconds=2.0,
    )
    encoded = json.dumps(payload, allow_nan=False)
    decoded = json.loads(encoded)

    assert REQUIRED_SERVICE_KEYS.issubset(decoded.keys())
    assert decoded["metadata"]["source_format"] == "excel_data2"
    assert decoded["metadata"]["solver_status"] in ("OPTIMAL", "FEASIBLE")
    assert decoded["metadata"]["total_runtime_sec"] <= 15.0
    assert len(decoded["schedules"]) > 0
    assert len(decoded["order_status"]) == len(clean_bundle.orders)
    assert decoded["metadata"]["applied_overrides"]["deadline_extensions"][target_oid] == 2

    # Ensure overrides did not leak into cached bundle (statelessness)
    status_target = next(o for o in decoded["order_status"] if o["order_id"] == target_oid)
    assert status_target["raw_delivery_due_day"] == orig_etd + 2
    reloaded = load_odm_bundle("data_2")
    assert int(reloaded.orders.loc[reloaded.orders["order_id"] == target_oid, "etd_day"].iloc[0]) == orig_etd


def test_frozen_sample_contract_files_exist_and_parse() -> None:
    contracts_dir = Path("docs/contracts")
    for fname in ("sample_reschedule_data2.json", "sample_reschedule_v1.json"):
        fpath = contracts_dir / fname
        assert fpath.is_file(), f"Missing frozen sample contract file: {fpath}"
        parsed = json.loads(fpath.read_text(encoding="utf-8"))
        assert REQUIRED_SERVICE_KEYS.issubset(parsed.keys())
