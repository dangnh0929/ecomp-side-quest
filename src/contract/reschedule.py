from __future__ import annotations

import datetime as dt
from collections import Counter
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

Cost = Annotated[float, Field(ge=0)]


class EngineNotConnected(Exception):
    """Raised by the placeholder engine only; the API answers it with 501."""


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class DelayOverride(Contract):
    """What if this PO arrives on new_eta_day instead of its latest known ETA."""

    po_id: str
    new_eta_day: dt.date


class DeadlineExtension(Contract):
    """What if the customer grants extra days for this order: its ready-by day moves later."""

    order_id: str
    extra_days: Annotated[int, Field(gt=0)]


class WeightOverride(Contract):
    """Scale this order's priority in the engine's objective."""

    order_id: str
    multiplier: Annotated[float, Field(gt=0, description="1 leaves the order's priority unchanged.")]


class RescheduleRequest(Contract):
    current_day: dt.date
    delay_overrides: list[DelayOverride] = []
    deadline_extensions: list[DeadlineExtension] = []
    weight_overrides: list[WeightOverride] = []

    @model_validator(mode="after")
    def _one_override_per_target(self) -> RescheduleRequest:
        for overrides, key in (
            (self.delay_overrides, "po_id"),
            (self.deadline_extensions, "order_id"),
            (self.weight_overrides, "order_id"),
        ):
            ids = Counter(getattr(override, key) for override in overrides)
            repeated = sorted(target for target, count in ids.items() if count > 1)
            if repeated:
                raise ValueError(f"more than one override for {', '.join(repeated)}")
        return self


class ProductionRun(Contract):
    """A quantity of one item made on one line on one day. A line's runs on one day are listed in production order."""

    line_id: str
    day: dt.date
    item_id: str
    qty: Annotated[int, Field(gt=0)]
    order_id: str | None = None
    changeover: bool = Field(False, description="True when the line switches to this item right before this run.")


class OrderOutcome(Contract):
    order_id: str
    completion_day: dt.date | None = Field(description="Day the order's last unit is finished; null if not within the horizon.")
    days_late: Annotated[int, Field(ge=0, description="Days past the ready-by day, after any deadline extension.")]


class PlanKpis(Contract):
    total_cost: Cost
    changeover_cost: Cost
    late_penalty_cost: Cost
    holding_cost: Cost
    changeover_count: Annotated[int, Field(ge=0)]
    on_time_rate: Annotated[float, Field(ge=0, le=1, description="Share of orders finished by their ready-by day.")]


class PlanOption(Contract):
    option_id: str
    label: str
    is_baseline: bool = Field(False, description="True for the legacy SAP baseline plan.")
    kpis: PlanKpis
    runs: list[ProductionRun]
    orders: list[OrderOutcome]


class RescheduleResult(Contract):
    currency: str = Field(description="Unit of every cost figure, such as USD.")
    options: list[PlanOption] = Field(min_length=1)
    recommended_option_id: str
    explanation_text: str
    solver_runtime_sec: Annotated[float, Field(ge=0)]

    @model_validator(mode="after")
    def _recommended_option_exists(self) -> RescheduleResult:
        ids = [option.option_id for option in self.options]
        if len(set(ids)) != len(ids):
            raise ValueError("every option_id must be unique")
        if self.recommended_option_id not in ids:
            raise ValueError(f"recommended_option_id '{self.recommended_option_id}' is not one of the options")
        return self


def check_result(raw: object) -> RescheduleResult:
    """Validate an engine's answer as it stands now, including edits made after its models were built."""
    data = raw.model_dump(warnings=False) if isinstance(raw, BaseModel) else raw
    return RescheduleResult.model_validate(data, from_attributes=True)
