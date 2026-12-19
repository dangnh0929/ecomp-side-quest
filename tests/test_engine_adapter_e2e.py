"""End-to-end verification of the ``src/engine.py`` adapter across multiple planning days and FastAPI."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.contract.inputs import load_dataset
from src.contract.reschedule import (
    DeadlineExtension,
    DelayOverride,
    RescheduleRequest,
    WeightOverride,
    check_result,
)
from src.engine import run_daily_reschedule

EXAMPLE = Path(__file__).resolve().parents[1] / "data" / "scenarios" / "example"
FULL = load_dataset(EXAMPLE)


@pytest.mark.parametrize(
    "current_day",
    [
        dt.date(2026, 12, 14),  # Day 0: 5 orders received
        dt.date(2026, 12, 19),  # Day 5: 30 orders received
        dt.date(2026, 12, 21),  # Day 7: all 40 orders received
        dt.date(2027, 3, 7),    # Day 83: last day of the 84-day horizon
    ],
    ids=["day0-5orders", "day5-30orders", "day7-40orders", "day83-last-day"],
)
def test_engine_valid_and_fast_across_horizon_days(current_day: dt.date):
    known = FULL.known_on(current_day)
    res = check_result(run_daily_reschedule(known, RescheduleRequest(current_day=current_day)))

    assert res.currency == "USD"
    assert res.solver_runtime_sec <= 15.0
    assert res.recommended_option_id == "option_b"
    assert len(res.options) == 4
    baselines = [o for o in res.options if o.is_baseline]
    assert len(baselines) == 1

    # Plain-text explanation: zero raw Markdown markers
    assert "**" not in res.explanation_text
    assert "###" not in res.explanation_text
    assert "`" not in res.explanation_text
    assert len(res.explanation_text.strip()) > 20

    # Strict ADR 0003: every option reports outcomes ONLY for orders known on current_day
    known_oids = {o.order_id for o in known.orders}
    for opt in res.options:
        assert {o.order_id for o in opt.orders} == known_oids
        assert 0.0 <= opt.kpis.on_time_rate <= 1.0
        assert opt.kpis.total_cost == pytest.approx(
            opt.kpis.changeover_cost + opt.kpis.late_penalty_cost + opt.kpis.holding_cost,
            abs=0.02,
        )


def test_live_fastapi_reschedule_end_to_end_and_savings():
    client = TestClient(app)
    resp = client.post(
        "/api/scenarios/example/reschedule",
        json={
            "current_day": "2026-12-19",
            "delay_overrides": [{"po_id": "PO0057", "new_eta_day": "2026-12-28"}],
            "deadline_extensions": [{"order_id": "ORD002", "extra_days": 2}],
            "weight_overrides": [{"order_id": "ORD001", "multiplier": 2.0}],
        },
    )
    assert resp.status_code == 200, resp.text
    payload = resp.json()
    res = check_result(payload)

    assert res.solver_runtime_sec <= 15.0
    opt_by_id = {o.option_id: o for o in res.options}
    assert "option_b" in opt_by_id and "sap_baseline" in opt_by_id
    assert opt_by_id["sap_baseline"].is_baseline is True
    assert len(opt_by_id["option_b"].runs) > 0
    # AI Option B should achieve lower or equal total cost than static SAP baseline
    assert opt_by_id["option_b"].kpis.total_cost <= opt_by_id["sap_baseline"].kpis.total_cost
