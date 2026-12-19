import datetime as dt
import time
from pathlib import Path

import pytest

from src.contract.inputs import load_dataset
from src.contract.reschedule import DeadlineExtension, DelayOverride, EngineNotConnected, RescheduleRequest, WeightOverride, check_result
from src.engine import run_daily_reschedule

EXAMPLE = Path(__file__).resolve().parents[1] / "data" / "scenarios" / "example"
TIME_LIMIT_SEC = 15
FULL = load_dataset(EXAMPLE)
START = FULL.config.planning_start_date
DATASET = FULL.known_on(START)
INBOUND_PO = next(po for po in DATASET.material_plan if po.planned_arrival_day >= START)
RECEIVED = DATASET.orders


@pytest.mark.parametrize(
    "request_",
    [
        RescheduleRequest(current_day=START),
        RescheduleRequest(
            current_day=START,
            delay_overrides=[
                DelayOverride(po_id=INBOUND_PO.po_id, new_eta_day=INBOUND_PO.planned_arrival_day + dt.timedelta(days=5))
            ],
            deadline_extensions=[DeadlineExtension(order_id=RECEIVED[0].order_id, extra_days=3)],
            weight_overrides=[WeightOverride(order_id=RECEIVED[-1].order_id, multiplier=2.0)],
        ),
    ],
    ids=["no-overrides", "with-overrides"],
)
def test_engine_returns_a_plan_the_web_app_accepts_within_the_time_limit(request_):
    started = time.perf_counter()
    try:
        raw = run_daily_reschedule(DATASET, request_)
    except EngineNotConnected:
        pytest.skip("the engine is not implemented yet (src/engine.py)")
    elapsed = time.perf_counter() - started

    result = check_result(raw)

    assert elapsed <= TIME_LIMIT_SEC
    lines = {line.line_id for line in DATASET.lines}
    items = {item.item_id for item in DATASET.fg_items + DATASET.sf_items}
    orders = {order.order_id for order in DATASET.orders}
    for option in result.options:
        for run in option.runs:
            assert run.line_id in lines, f"{option.option_id}: unknown line {run.line_id}"
            assert run.item_id in items, f"{option.option_id}: unknown item {run.item_id}"
            assert run.order_id is None or run.order_id in orders, f"{option.option_id}: unknown order {run.order_id}"
        for outcome in option.orders:
            assert outcome.order_id in orders, f"{option.option_id}: unknown order {outcome.order_id}"
