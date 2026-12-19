"""The web backend calls run_daily_reschedule once per reschedule request, synchronously, and
must get an answer within 15 seconds.
"""
from src.contract.inputs import Dataset
from src.contract.reschedule import EngineNotConnected, RescheduleRequest, RescheduleResult


def run_daily_reschedule(dataset: Dataset, request: RescheduleRequest) -> RescheduleResult:
    """Replan production from request.current_day, applying the request's what-if overrides.

    `dataset` is the scenario as known on current_day: orders received and ETA updates reported
    by then, with the shipments of those orders; every other sheet is complete.
    Include the legacy SAP baseline plan as an option with is_baseline=True so the web app can show
    savings against it. A plain dict of the same shape as RescheduleResult is accepted too.
    """
    raise EngineNotConnected("the AI engine is not connected yet: implement run_daily_reschedule in src/engine.py")
