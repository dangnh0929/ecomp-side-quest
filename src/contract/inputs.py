"""This module checks structure and cell types only;
cross-sheet integrity (unknown keys, BOM cycles, realism) belongs to the Data Lead's checker.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Annotated, Any, Literal

import openpyxl
from openpyxl.cell.cell import ERROR_CODES
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints, ValidationError, ValidationInfo, field_validator


def _strip(value: Any) -> Any:
    return value.strip() if isinstance(value, str) else value


def _day(value: Any) -> Any:
    if isinstance(value, dt.datetime):
        if value.time() != dt.time():
            raise ValueError("expected a date without a time of day")
        return value.date()
    if isinstance(value, (int, float)):
        raise ValueError("expected a date (yyyy-mm-dd), got a number; format the cell as a date")
    if isinstance(value, str) and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value.strip()):
        raise ValueError("expected a date (yyyy-mm-dd)")
    return _strip(value)


def _number(value: Any) -> Any:
    if isinstance(value, bool):
        raise ValueError("expected a number, got TRUE or FALSE")
    return value


def _text(value: Any) -> Any:
    if value in ERROR_CODES:
        raise ValueError(f"the cell holds the Excel error {value}")
    return value


Text = Annotated[str, BeforeValidator(_text), StringConstraints(strip_whitespace=True, min_length=1)]
Day = Annotated[dt.date, BeforeValidator(_day)]
Integer = Annotated[int, BeforeValidator(_number)]
Count = Annotated[int, Field(ge=0), BeforeValidator(_number)]
PositiveCount = Annotated[int, Field(gt=0), BeforeValidator(_number)]
Amount = Annotated[float, Field(ge=0), BeforeValidator(_number)]
PositiveAmount = Annotated[float, Field(gt=0), BeforeValidator(_number)]
Percent = Annotated[float, Field(gt=0, le=100), BeforeValidator(_number)]
Share = Annotated[float, Field(ge=0, le=1), BeforeValidator(_number)]


class Row(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class Customer(Row):
    customer_id: Text
    segment: Text
    partial_allowed: bool
    pre_ship_test_days: Count
    customs_days: Count
    penalty_usd_unit_day: Amount
    min_service: Share


class Item(Row):
    item_id: Text
    sec_per_unit: PositiveAmount
    yield_pct: Percent
    transfer_lag_days: Count


class BomLine(Row):
    parent_id: Text
    child_id: Text
    qty_per: PositiveAmount


class Line(Row):
    line_id: Text
    stage: Annotated[Literal["SF", "FG"], BeforeValidator(_strip)]
    shifts: Count
    headcount: Count
    labor_vnd_per_hour: Amount
    changeover_min: Amount
    fixed_cost_day_vnd: Amount


class Material(Row):
    material_id: Text
    supplier_id: Text
    unit_cost_usd: Amount
    sea_lead: Count
    air_lead: Count
    sea_cost_usd: Amount
    air_cost_usd: Amount
    moq: Count
    holding_usd_day: Amount


class PlanningConfig(Row):
    """Sheet `cau_hinh`: key/value rows rather than a table."""

    planning_start_date: Day
    horizon_days: PositiveCount

    @field_validator("horizon_days")
    @classmethod
    def _ends_on_a_calendar_date(cls, days: int, info: ValidationInfo) -> int:
        start = info.data.get("planning_start_date")
        if start and days > (dt.date.max - start).days + 1:
            raise ValueError(f"the horizon would end after {dt.date.max}")
        return days


class Order(Row):
    order_id: Text
    customer_id: Text
    fg_id: Text
    qty: PositiveCount
    order_day: Day
    etd_day: Day
    ready_by_day: Day
    priority_class: Integer


class Shipment(Row):
    shipment_id: Text
    order_id: Text
    customer_id: Text
    fg_id: Text
    ship_qty: PositiveCount
    etd_day: Day
    ready_by_day: Day


class ProductionPlanRow(Row):
    fg_id: Text
    week_start: Day
    planned_good_qty: Count
    yield_pct: Percent
    planned_starts: Count


class LineCalendarDay(Row):
    line_id: Text
    day: Day
    available_sec: Count


class Stock(Row):
    item_id: Text
    on_hand: Count


class PurchaseOrder(Row):
    snapshot_date: Day
    po_id: Text
    material_id: Text
    supplier_id: Text
    mode: Annotated[Literal["sea", "air"], BeforeValidator(_strip)]
    order_day: Day
    planned_arrival_day: Day
    qty: PositiveCount
    approval_day: Day
    status: Text


class EtaUpdate(Row):
    po_id: Text
    update_day: Day
    new_eta_day: Day
    reason: Text
    channel: Text


CONTRACT: dict[str, dict[str, type[Row]]] = {
    "input_context.xlsx": {
        "customers": Customer,
        "fg_items": Item,
        "sf_items": Item,
        "bom": BomLine,
        "lines": Line,
        "materials": Material,
    },
    "input_orders.xlsx": {
        "cau_hinh": PlanningConfig,
        "orders": Order,
        "shipments": Shipment,
    },
    "input_production.xlsx": {
        "production_plan": ProductionPlanRow,
        "line_calendar": LineCalendarDay,
        "stock_sf_fg": Stock,
    },
    "input_materials.xlsx": {
        "material_plan": PurchaseOrder,
        "material_plan_updates": EtaUpdate,
        "stock_rm": Stock,
    },
}


class Dataset(BaseModel):
    model_config = ConfigDict(frozen=True)

    config: PlanningConfig
    customers: list[Customer]
    fg_items: list[Item]
    sf_items: list[Item]
    bom: list[BomLine]
    lines: list[Line]
    materials: list[Material]
    orders: list[Order]
    shipments: list[Shipment]
    production_plan: list[ProductionPlanRow]
    line_calendar: list[LineCalendarDay]
    stock_sf_fg: list[Stock]
    material_plan: list[PurchaseOrder]
    material_plan_updates: list[EtaUpdate]
    stock_rm: list[Stock]

    def known_on(self, day: dt.date) -> Dataset:
        """The scenario as the planner knows it on `day`: only orders received and ETA updates reported by then."""
        orders = [order for order in self.orders if order.order_day <= day]
        received = {order.order_id for order in orders}
        return self.model_copy(
            update={
                "orders": orders,
                "shipments": [shipment for shipment in self.shipments if shipment.order_id in received],
                "material_plan_updates": [update for update in self.material_plan_updates if update.update_day <= day],
            }
        )


class DatasetIssue(BaseModel):
    """One contract violation. `row` is the row number Excel shows (the header is row 1)."""

    file: str
    sheet: str | None = None
    row: int | None = None
    column: str | None = None
    message: str

    def __str__(self) -> str:
        where = [self.file, self.sheet, f"row {self.row}" if self.row else None, self.column]
        return " / ".join(part for part in where if part) + f": {self.message}"


class DatasetError(Exception):
    def __init__(self, issues: list[DatasetIssue]):
        super().__init__(f"{len(issues)} contract issue(s); first: {issues[0]}")
        self.issues = issues


def load_dataset(folder: str | Path) -> Dataset:
    """Load a scenario folder, or raise DatasetError listing every contract violation."""
    folder = Path(folder)
    issues: list[DatasetIssue] = []
    sheets: dict[str, Any] = {}
    for file, contract in CONTRACT.items():
        path = folder / file
        if not path.is_file():
            issues.append(DatasetIssue(file=file, message="workbook is missing"))
            continue
        try:
            book = openpyxl.load_workbook(path, read_only=True, data_only=True)
        except Exception as error:  # openpyxl raises several types for a file that is not a valid xlsx
            issues.append(DatasetIssue(file=file, message=f"cannot open workbook: {error}"))
            continue
        try:
            for sheet, model in contract.items():
                if sheet not in book.sheetnames:
                    issues.append(DatasetIssue(file=file, sheet=sheet, message="sheet is missing"))
                    continue
                worksheet = book[sheet]
                read = _read_config if model is PlanningConfig else _read_table
                try:
                    worksheet.reset_dimensions()
                    sheets[sheet] = read(worksheet.iter_rows(values_only=True), model, file, sheet, issues)
                except Exception as error:
                    issues.append(DatasetIssue(file=file, sheet=sheet, message=f"cannot read sheet: {error}"))
        finally:
            book.close()
    if issues:
        raise DatasetError(issues)
    return Dataset(config=sheets.pop("cau_hinh"), **sheets)


def _blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _cell(values: Sequence[Any], index: int) -> Any:
    return values[index] if index < len(values) else None


def _columns(header: Sequence[Any], required: Sequence[str], file: str, sheet: str, issues: list[DatasetIssue]) -> dict[str, int] | None:
    positions: dict[str, int] = {}
    repeated: set[str] = set()
    for index, name in enumerate(header):
        if isinstance(name, str):
            if name in positions:
                repeated.add(name)
            positions.setdefault(name, index)
    missing = [name for name in required if name not in positions]
    twice = [name for name in required if name in repeated]
    issues.extend(DatasetIssue(file=file, sheet=sheet, row=1, column=name, message="column is missing") for name in missing)
    issues.extend(DatasetIssue(file=file, sheet=sheet, row=1, column=name, message="column appears more than once") for name in twice)
    return None if missing or twice else {name: positions[name] for name in required}


def _issue(error: Any, file: str, sheet: str, row: int | None) -> DatasetIssue:
    column = str(error["loc"][0]) if error["loc"] else None
    if error["type"] == "missing":
        message = "value is required"
    else:
        message = f"{error['msg']} (got {error['input']!r})"
    return DatasetIssue(file=file, sheet=sheet, row=row, column=column, message=message)


def _read_table(rows: Iterator[tuple[Any, ...]], model: type[Row], file: str, sheet: str, issues: list[DatasetIssue]) -> list[Row]:
    columns = _columns(next(rows, ()), list(model.model_fields), file, sheet, issues)
    if columns is None:
        return []
    parsed = []
    for number, values in enumerate(rows, start=2):
        if all(_blank(value) for value in values):
            continue
        cells = {name: _cell(values, index) for name, index in columns.items() if not _blank(_cell(values, index))}
        try:
            parsed.append(model.model_validate(cells))
        except ValidationError as error:
            issues.extend(_issue(e, file, sheet, number) for e in error.errors())
    return parsed


def _read_config(rows: Iterator[tuple[Any, ...]], model: type[Row], file: str, sheet: str, issues: list[DatasetIssue]) -> Row | None:
    columns = _columns(next(rows, ()), ["key", "value"], file, sheet, issues)
    if columns is None:
        return None
    values: dict[str, Any] = {}
    row_of: dict[str, int] = {}
    for number, cells in enumerate(rows, start=2):
        key = _cell(cells, columns["key"])
        if _blank(key):
            continue
        key = str(key).strip()
        row_of[key] = number
        value = _cell(cells, columns["value"])
        if not _blank(value):
            values[key] = value
    try:
        return model.model_validate({key: value for key, value in values.items() if key in model.model_fields})
    except ValidationError as error:
        issues.extend(_issue(e, file, sheet, row_of.get(str(e["loc"][0]))) for e in error.errors())
        return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check a scenario folder against the input contract.")
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args(argv).folder
    try:
        dataset = load_dataset(folder)
    except DatasetError as error:
        for issue in error.issues:
            print(issue)
        print(f"{len(error.issues)} issue(s) in {folder}")
        return 1
    config = dataset.config
    print(f"OK {folder}: planning starts {config.planning_start_date}, {config.horizon_days}-day horizon, {len(dataset.orders)} orders")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
