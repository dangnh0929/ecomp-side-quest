from __future__ import annotations

import datetime as dt
import os
from collections.abc import Callable
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from pydantic import ValidationError

from src.api.summary import DailySummary, build_daily_summary
from src.contract.inputs import Dataset, DatasetError, load_dataset
from src.contract.reschedule import EngineNotConnected, RescheduleRequest, RescheduleResult, check_result
from src.engine import run_daily_reschedule

REPO = Path(__file__).resolve().parents[2]

app = FastAPI(title="TV ODM Rescheduling DSS")

Engine = Callable[[Dataset, RescheduleRequest], object]


def scenarios_dir() -> Path:
    return Path(os.environ.get("APS_SCENARIOS_DIR") or REPO / "data" / "scenarios")


def engine() -> Engine:
    return run_daily_reschedule


ScenariosDir = Annotated[Path, Depends(scenarios_dir)]


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/scenarios")
def list_scenarios(root: ScenariosDir) -> list[str]:
    return sorted(path.name for path in root.iterdir() if path.is_dir()) if root.is_dir() else []


def scenario_dataset(scenario: str, root: ScenariosDir) -> Dataset:
    if scenario not in list_scenarios(root):
        raise HTTPException(404, f"unknown scenario '{scenario}'")
    try:
        return load_dataset(root / scenario)
    except DatasetError as error:
        raise HTTPException(
            422,
            {
                "message": f"scenario '{scenario}' does not match the input contract",
                "issues": [issue.model_dump() for issue in error.issues],
            },
        ) from error


ScenarioDataset = Annotated[Dataset, Depends(scenario_dataset)]


def check_in_horizon(day: dt.date, dataset: Dataset) -> None:
    first = dataset.config.planning_start_date
    last = first + dt.timedelta(days=dataset.config.horizon_days - 1)
    if not first <= day <= last:
        raise HTTPException(422, f"current_day must be between {first} and {last}")


@app.get("/api/scenarios/{scenario}/daily-summary")
def daily_summary(dataset: ScenarioDataset, current_day: dt.date | None = None) -> DailySummary:
    day = current_day or dataset.config.planning_start_date
    check_in_horizon(day, dataset)
    return build_daily_summary(dataset, day)


def check_known_ids(request: RescheduleRequest, known: Dataset) -> None:
    po_ids = {po.po_id for po in known.material_plan}
    order_ids = {order.order_id for order in known.orders}
    unknown = sorted({override.po_id for override in request.delay_overrides} - po_ids) + sorted(
        {override.order_id for override in request.deadline_extensions + request.weight_overrides} - order_ids
    )
    if unknown:
        raise HTTPException(422, f"ids not known on {request.current_day}: {', '.join(unknown)}")


@app.post("/api/scenarios/{scenario}/reschedule")
def reschedule(request: RescheduleRequest, dataset: ScenarioDataset, run: Annotated[Engine, Depends(engine)]) -> RescheduleResult:
    check_in_horizon(request.current_day, dataset)
    known = dataset.known_on(request.current_day)
    check_known_ids(request, known)
    try:
        raw = run(known, request)
    except EngineNotConnected as error:
        raise HTTPException(501, str(error)) from error
    except (Exception, SystemExit) as error:
        raise HTTPException(500, f"the AI engine failed: {type(error).__name__}: {error}") from error
    try:
        return check_result(raw)
    except ValidationError as error:
        raise HTTPException(500, f"the AI engine returned a result that breaks the contract: {error}") from error
