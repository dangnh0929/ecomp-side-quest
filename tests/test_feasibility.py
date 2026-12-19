"""Automated unit tests for ODM TV AI-APS feasibility, conservation, and KPI integrity."""

from __future__ import annotations

from dataclasses import replace

import pandas as pd
import pytest

from src.explain.trade_off_narrator import (
    detect_order_swaps,
    generate_tradeoff_narrative,
    generate_v2_explanation_bullets,
)
from src.kpi.evaluator import build_comparison_table, evaluate_schedule
from src.ml.delay_predictor import QuantileDelayPredictor
from src.solver.baselines import run_all_baselines, run_sap_static_baseline
from src.solver.cpsat_rescheduler import (
    ODMDataBundle,
    SCENARIO_PRESETS,
    ScheduleResult,
    build_item_disruption_map,
    compute_effective_po_arrivals,
    load_odm_bundle,
    select_auto_lot_size,
    solve_cpsat_schedule,
    solve_three_tradeoff_options,
)
from src.solver.negotiation import apply_negotiation_overrides


@pytest.fixture(scope="module")
def bundle() -> ODMDataBundle:
    return load_odm_bundle("data/odm_tv_v1")


@pytest.fixture(scope="module")
def ml_result(bundle: ODMDataBundle):
    predictor = QuantileDelayPredictor(random_state=2027)
    return predictor.fit_and_predict(bundle.supplier_history, bundle.po_arrivals)


def _assert_physical_feasibility(result: ScheduleResult, bundle: ODMDataBundle) -> None:
    """Independently verify Yield, Line Capacity + Changeovers, and 2-Stage Shared-BOM Conservation."""
    assert result.status in ("OPTIMAL", "FEASIBLE", "HEURISTIC"), f"Unexpected status: {result.status}"
    assert result.runtime_sec <= 15.0, f"Solver exceeded 15s interactive cap: {result.runtime_sec}s"

    sched = result.schedule_df
    eff_po = result.effective_po_df
    H = result.horizon_days

    info = bundle.items.set_index("item_id")
    typ = info["type"].to_dict()
    oh = info["on_hand"].astype(int).to_dict()
    yld = info["yield_pct"].astype(int).to_dict()
    lag = info["transfer_lag"].astype(int).to_dict()

    cap = dict(zip(bundle.lines["line_id"], bundle.lines["capacity_per_day"].astype(int)))
    chg_loss = dict(zip(bundle.lines["line_id"], bundle.lines["changeover_loss_units"].astype(int)))
    line_stage = dict(zip(bundle.lines["line_id"], bundle.lines["stage"].astype(str)))

    # 1. Stage-line compatibility & non-negativity
    for r in sched.itertuples(index=False):
        assert int(r.start_qty) > 0
        assert int(r.good_qty) >= 0
        assert line_stage[str(r.line_id)] == typ[str(r.item_id)]

    # 2. Exact integer process yield loss: 100 * daily_good <= yield_pct * daily_starts
    if not sched.empty:
        grouped_id = sched.groupby(["item_id", "day"])[["start_qty", "good_qty"]].sum().reset_index()
        for r in grouped_id.itertuples(index=False):
            assert 100 * int(r.good_qty) <= yld[str(r.item_id)] * int(r.start_qty)

    # 3. Daily line capacity with changeover loss
    if not sched.empty:
        for (l_id, d), grp in sched.groupby(["line_id", "day"]):
            distinct_models = grp["item_id"].nunique()
            intra_chg = max(0, distinct_models - 1)
            total_starts = int(grp["start_qty"].sum())
            assert total_starts + chg_loss[str(l_id)] * intra_chg <= cap[str(l_id)]

    # 4. Cumulative Shared-BOM & Lagged SF -> FG inventory conservation on every day
    starts_by_id_day: dict[tuple[str, int], int] = {}
    good_by_id_day: dict[tuple[str, int], int] = {}
    for r in sched.itertuples(index=False):
        key = (str(r.item_id), int(r.day))
        starts_by_id_day[key] = starts_by_id_day.get(key, 0) + int(r.start_qty)
        good_by_id_day[key] = good_by_id_day.get(key, 0) + int(r.good_qty)

    for child_id in bundle.bom["child_id"].unique():
        k = str(child_id)
        parents = bundle.bom[bundle.bom["child_id"] == k]
        k_pos = eff_po[eff_po["item_id"] == k]
        for d in range(H):
            cum_consumed = sum(
                int(r.qty_per) * starts_by_id_day.get((str(r.parent_id), tau), 0)
                for tau in range(d + 1)
                for r in parents.itertuples(index=False)
            )
            cum_supply = oh[k] + int(k_pos[k_pos["effective_arrival_day"] <= d]["qty"].sum())
            if typ[k] == "SF":
                upto = d - lag[k]
                if upto >= 0:
                    cum_supply += sum(good_by_id_day.get((k, tau), 0) for tau in range(upto + 1))
            assert cum_consumed <= cum_supply, (
                f"Conservation violated for {k} on day {d}: consumed={cum_consumed} > supply={cum_supply}"
            )


def test_canonical_schema_and_counts(bundle: ODMDataBundle) -> None:
    assert {
        "item_id",
        "name",
        "type",
        "on_hand",
        "yield_pct",
        "transfer_lag",
        "unit_holding_cost",
        "size_inch",
        "sec_per_unit",
    }.issubset(bundle.items.columns)
    assert list(bundle.bom.columns) == ["parent_id", "child_id", "qty_per"]
    assert {
        "line_id",
        "stage",
        "capacity_per_day",
        "changeover_loss_units",
        "daily_operating_cost",
        "changeover_cost",
        "changeover_min",
        "supported_sizes",
    }.issubset(bundle.lines.columns)
    assert {
        "order_id",
        "customer_id",
        "customer_tier",
        "fg_id",
        "qty",
        "due_day",
        "priority_weight",
        "late_penalty_per_unit",
        "min_fill_rate",
        "testing_lead_days",
        "customs_lead_days",
        "is_deadline_negotiable",
        "max_extension_days",
        "etd_day",
        "ready_by_day",
    }.issubset(bundle.orders.columns)
    assert {
        "po_id",
        "item_id",
        "supplier_id",
        "planned_arrival_day",
        "qty",
        "shipping_mode",
        "distance_km",
        "port_congestion_idx",
        "reported_delay_days",
        "delay_reason",
        "reported_by_dept",
    }.issubset(bundle.po_arrivals.columns)
    assert {"scheduled_days", "actual_days", "delay_days"}.issubset(bundle.supplier_history.columns)

    # Verify v2.0 safe fallback defaults on legacy v0.1 CSVs
    assert (bundle.orders["testing_lead_days"] == 0).all()
    assert (bundle.orders["customs_lead_days"] == 0).all()
    assert (bundle.orders["is_deadline_negotiable"] == True).all()
    assert (bundle.orders["max_extension_days"] == 3).all()
    assert (bundle.lines["changeover_cost"] == 17000.0).all()
    assert (bundle.po_arrivals["reported_delay_days"] == 0).all()
    assert (bundle.po_arrivals["delay_reason"] == "None").all()

    assert len(bundle.lines[bundle.lines["stage"] == "SF"]) == 2
    assert len(bundle.lines[bundle.lines["stage"] == "FG"]) == 3
    assert len(bundle.items[bundle.items["type"] == "FG"]) == 6
    assert len(bundle.orders) == 18
    assert set(bundle.orders["customer_tier"].unique()) == {"VIP", "STD", "ECO"}
    assert len(bundle.supplier_history) >= 500


def test_quantile_ml_monotonicity_and_bounds(ml_result) -> None:
    preds = ml_result.po_predictions
    assert (preds["pred_delay_p50"] >= 0.0).all()
    assert (preds["pred_delay_p50"] <= preds["pred_delay_p80"]).all()
    assert (preds["pred_delay_p80"] <= preds["pred_delay_p90"]).all()
    assert (preds["eff_arrival_p50"] <= preds["eff_arrival_p80"]).all()
    assert (preds["eff_arrival_p80"] <= preds["eff_arrival_p90"]).all()
    assert (ml_result.validation_metrics["pinball_loss"] >= 0.0).all()


def test_cpsat_and_baselines_strict_conservation(bundle: ODMDataBundle, ml_result) -> None:
    baselines = run_all_baselines(bundle, ml_result.po_predictions, t0=0)
    for res in baselines.values():
        _assert_physical_feasibility(res, bundle)

    options = solve_three_tradeoff_options(
        bundle=bundle,
        po_predictions=ml_result.po_predictions,
        t0=0,
        baseline_schedule_df=baselines["Deterministic CP-SAT"].schedule_df,
        max_time_in_seconds=10.0,
    )
    for res in options.values():
        _assert_physical_feasibility(res, bundle)


def test_extreme_shortage_never_crashes_infeasible(bundle: ODMDataBundle) -> None:
    zero_items = bundle.items.copy()
    zero_items["on_hand"] = 0
    delayed_pos = bundle.po_arrivals.copy()
    delayed_pos["planned_arrival_day"] = 99

    starved_bundle = ODMDataBundle(
        items=zero_items,
        bom=bundle.bom,
        lines=bundle.lines,
        orders=bundle.orders,
        po_arrivals=delayed_pos,
        supplier_history=bundle.supplier_history,
    )
    res = solve_cpsat_schedule(
        bundle=starved_bundle,
        weights=SCENARIO_PRESETS["Option B"],
        max_time_in_seconds=5.0,
    )
    assert res.status in ("OPTIMAL", "FEASIBLE")
    assert res.schedule_df.empty
    assert sum(res.fairness_slacks.values()) > 0


def test_dynamic_rescheduling_frozen_window_and_narrator(bundle: ODMDataBundle, ml_result) -> None:
    initial_opt_b = solve_cpsat_schedule(
        bundle=bundle,
        po_predictions=ml_result.po_predictions,
        weights=SCENARIO_PRESETS["Option B"],
        t0=0,
        max_time_in_seconds=8.0,
    )

    t0 = 2
    shock = build_item_disruption_map(ml_result.po_predictions, "DRV_IC", extra_delay_days=4, t0=t0)
    rescheduled_opts = solve_three_tradeoff_options(
        bundle=bundle,
        po_predictions=ml_result.po_predictions,
        t0=t0,
        baseline_schedule_df=initial_opt_b.schedule_df,
        disruption_delays=shock,
        max_time_in_seconds=8.0,
    )

    # Verify frozen window [0, t0 - 1] matches pre-disruption Option B exactly
    pre_frozen = (
        initial_opt_b.schedule_df[initial_opt_b.schedule_df["day"] < t0]
        .sort_values(["day", "line_id", "item_id"])
        .reset_index(drop=True)
    )
    for res in rescheduled_opts.values():
        _assert_physical_feasibility(res, bundle)
        post_frozen = (
            res.schedule_df[res.schedule_df["day"] < t0]
            .sort_values(["day", "line_id", "item_id"])
            .reset_index(drop=True)
        )
        pd.testing.assert_frame_equal(
            pre_frozen[["day", "line_id", "item_id", "start_qty"]],
            post_frozen[["day", "line_id", "item_id", "start_qty"]],
        )

    realized_po = compute_effective_po_arrivals(
        ml_result.po_predictions, arrival_mode="p80", t0=t0, disruption_delays=shock
    )
    reports = [
        evaluate_schedule(
            r,
            bundle,
            realized_po_df=realized_po,
            baseline_schedule_df=initial_opt_b.schedule_df,
            simulate_realized=True,
        )
        for r in rescheduled_opts.values()
    ]
    comp_df = build_comparison_table(reports)
    assert ((comp_df["OTD_Pct"] >= 0.0) & (comp_df["OTD_Pct"] <= 100.0)).all()
    assert ((comp_df["Schedule_Stability_Pct"] >= 0.0) & (comp_df["Schedule_Stability_Pct"] <= 100.0)).all()

    narrative = generate_tradeoff_narrative(comp_df, disruption_context="DRV_IC delayed by +4 days at Day 2")
    assert "Option B" in narrative
    assert "DRV_IC" in narrative


def test_v2_lot_scaling_7day_buffer_17000_cost_and_negotiation_overrides(bundle: ODMDataBundle) -> None:
    """Verify v2.0 lot-scaling conservation, 7-day testing buffer, $17,000 changeover accounting, and overrides."""
    # 1. Lot-scaling conservation on v1 bundle forced to lot_size=20
    w_b = replace(SCENARIO_PRESETS["Option B"], arrival_mode="planned")
    res_lot = solve_cpsat_schedule(
        bundle=bundle,
        weights=w_b,
        horizon_days=bundle.horizon_days,
        lot_size=20,
        max_time_in_seconds=4.0,
    )
    _assert_physical_feasibility(res_lot, bundle)
    assert res_lot.lot_size == 20
    assert (res_lot.schedule_df["start_qty"] % 20 == 0).all()

    # 2. 7-day pre-shipment QC testing buffer + $17,000 changeover cost accounting + Legacy SAP comparison
    buf_orders = bundle.orders.copy()
    buf_orders.loc[buf_orders["customer_tier"] == "VIP", "testing_lead_days"] = 7
    buf_orders["ready_by_day"] = (
        buf_orders["etd_day"] - buf_orders["testing_lead_days"] - buf_orders["customs_lead_days"]
    ).clip(lower=0)
    buf_bundle = ODMDataBundle(
        items=bundle.items,
        bom=bundle.bom,
        lines=bundle.lines,
        orders=buf_orders,
        po_arrivals=bundle.po_arrivals,
        supplier_history=bundle.supplier_history,
        horizon_days=bundle.horizon_days,
    )
    sap_res = run_sap_static_baseline(buf_bundle, arrival_mode="planned", horizon_days=buf_bundle.horizon_days)
    _assert_physical_feasibility(sap_res, buf_bundle)
    sap_rep = evaluate_schedule(sap_res, buf_bundle)

    ai_res = solve_cpsat_schedule(buf_bundle, weights=w_b, horizon_days=buf_bundle.horizon_days, max_time_in_seconds=4.0)
    _assert_physical_feasibility(ai_res, buf_bundle)
    ai_rep = evaluate_schedule(
        ai_res,
        buf_bundle,
        baseline_schedule_df=sap_res.schedule_df,
        sap_total_cost_usd=float(sap_rep.kpi_summary["Total_Disruption_Cost_USD"]),
    )

    # Confirm 7-day buffer reflected in effective_assembly_due_day and $17,000 switch pricing
    vip_rows = ai_rep.order_fulfillment_df[ai_rep.order_fulfillment_df["customer_tier"] == "VIP"]
    assert (vip_rows["testing_lead_days"] == 7).all()
    assert (
        vip_rows["effective_assembly_due_day"]
        == (vip_rows["raw_delivery_due_day"] - 7).clip(lower=0)
    ).all()
    assert abs(
        float(ai_rep.kpi_summary["Changeover_Cost_USD"])
        - 17000.0 * int(ai_rep.kpi_summary["Total_Changeovers"])
    ) < 1e-6

    # 3. Negotiation override mechanics (weight boost, strict_lock blocking extension, +2d extension)
    oid_1 = str(buf_orders["order_id"].iloc[0])
    oid_2 = str(buf_orders["order_id"].iloc[1])
    orig_due_2 = int(buf_orders.loc[buf_orders["order_id"] == oid_2, "due_day"].iloc[0])
    ov_orders, app_w, app_ext, app_locks = apply_negotiation_overrides(
        buf_orders,
        weight_overrides={oid_1: 5.0},
        strict_locks=[oid_1],
        deadline_extensions={oid_1: 3, oid_2: 2},
    )
    assert app_locks == {oid_1: True}
    assert app_w[oid_1] == 5.0
    assert oid_1 not in app_ext
    assert app_ext[oid_2] == 2
    assert int(ov_orders.loc[ov_orders["order_id"] == oid_2, "due_day"].iloc[0]) == orig_due_2 + 2

    # 4. Deterministic Swap Narrator v2 outputs all 4 structured executive bullets
    swaps = detect_order_swaps(ai_rep.executed_schedule_df, sap_rep.executed_schedule_df, buf_bundle, t0=0)
    comp_df = build_comparison_table([sap_rep, ai_rep])
    bullets = generate_v2_explanation_bullets(
        comp_df,
        selected_option="Option B",
        baseline_code="SAP Static",
        swap_analysis=swaps,
    )
    assert len(bullets) == 4
    assert bullets[0].startswith("Trigger:")
    assert bullets[1].startswith("Action:")
    assert bullets[2].startswith("Cost Impact")
    assert bullets[3].startswith("Negotiation Advice:")


def test_streamlit_app_all_tabs_no_uncaught_exceptions() -> None:
    from pathlib import Path
    from streamlit.testing.v1 import AppTest

    app_path = Path(__file__).resolve().parent.parent / "app.py"
    at = AppTest.from_file(app_path, default_timeout=120)
    at.run()
    assert len(at.exception) == 0, f"Uncaught Streamlit exception(s): {at.exception}"

