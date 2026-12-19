import datetime as dt
import shutil
import zipfile
from pathlib import Path

import openpyxl
import pytest
from openpyxl.chart import BarChart, Reference

from src.contract.inputs import Customer, DatasetError, DatasetIssue, Order, load_dataset, main

EXAMPLE = Path(__file__).resolve().parents[1] / "data" / "scenarios" / "example"


@pytest.fixture
def scenario(tmp_path):
    folder = tmp_path / "scenario"
    shutil.copytree(EXAMPLE, folder)
    return folder


def edit(folder, workbook, sheet, change):
    path = folder / workbook
    book = openpyxl.load_workbook(path)
    change(book[sheet])
    book.save(path)


def issues_of(folder):
    with pytest.raises(DatasetError) as error:
        load_dataset(folder)
    return error.value.issues


def test_example_scenario_loads_every_sheet():
    dataset = load_dataset(EXAMPLE)

    assert dataset.config.planning_start_date == dt.date(2026, 12, 14)
    assert dataset.config.horizon_days == 84
    sizes = {name: len(rows) for name, rows in dataset if name != "config"}
    assert sizes == {
        "customers": 6,
        "fg_items": 6,
        "sf_items": 5,
        "bom": 31,
        "lines": 5,
        "materials": 8,
        "orders": 40,
        "shipments": 82,
        "production_plan": 28,
        "line_calendar": 420,
        "stock_sf_fg": 11,
        "material_plan": 68,
        "material_plan_updates": 21,
        "stock_rm": 8,
    }
    assert dataset.orders[0] == Order(
        order_id="ORD040",
        customer_id="CUST_S3",
        fg_id="TV43_STD",
        qty=260,
        order_day=dt.date(2026, 12, 21),
        etd_day=dt.date(2027, 1, 5),
        ready_by_day=dt.date(2027, 1, 2),
        priority_class=1,
    )
    assert dataset.customers[0] == Customer(
        customer_id="CUST_L1",
        segment="Lớn",
        partial_allowed=True,
        pre_ship_test_days=7,
        customs_days=0,
        penalty_usd_unit_day=1.5,
        min_service=0.95,
    )


def test_missing_workbook_is_reported(scenario):
    (scenario / "input_materials.xlsx").unlink()

    assert issues_of(scenario) == [DatasetIssue(file="input_materials.xlsx", message="workbook is missing")]


def test_missing_sheet_is_reported(scenario):
    edit(scenario, "input_orders.xlsx", "shipments", lambda sheet: setattr(sheet, "title", "shipment"))

    assert issues_of(scenario) == [
        DatasetIssue(file="input_orders.xlsx", sheet="shipments", message="sheet is missing")
    ]


def test_renamed_column_is_reported_as_missing(scenario):
    edit(scenario, "input_orders.xlsx", "orders", lambda sheet: setattr(sheet["D1"], "value", "quantity"))

    assert issues_of(scenario) == [
        DatasetIssue(file="input_orders.xlsx", sheet="orders", row=1, column="qty", message="column is missing")
    ]


def test_a_column_that_appears_twice_is_reported(scenario):
    def add_second_qty(sheet):
        column = sheet.max_column + 1
        sheet.cell(row=1, column=column, value="qty")
        for row in range(2, sheet.max_row + 1):
            sheet.cell(row=row, column=column, value=999)

    edit(scenario, "input_orders.xlsx", "orders", add_second_qty)

    assert issues_of(scenario) == [
        DatasetIssue(file="input_orders.xlsx", sheet="orders", row=1, column="qty", message="column appears more than once")
    ]


def test_bad_cells_are_reported_with_excel_row_and_column(scenario):
    def damage(sheet):
        sheet["D2"] = "lots"
        sheet["B3"] = None
        sheet["E4"] = 46370
        sheet["E4"].number_format = "General"

    edit(scenario, "input_orders.xlsx", "orders", damage)
    edit(scenario, "input_context.xlsx", "fg_items", lambda sheet: setattr(sheet["C2"], "value", 140))

    issues = issues_of(scenario)

    assert [(i.file, i.sheet, i.row, i.column) for i in issues] == [
        ("input_context.xlsx", "fg_items", 2, "yield_pct"),
        ("input_orders.xlsx", "orders", 2, "qty"),
        ("input_orders.xlsx", "orders", 3, "customer_id"),
        ("input_orders.xlsx", "orders", 4, "order_day"),
    ]
    assert issues[2].message == "value is required"
    assert "yyyy-mm-dd" in issues[3].message


@pytest.mark.parametrize(
    "workbook, sheet, cell, value, column",
    [
        ("input_orders.xlsx", "orders", "D2", True, "qty"),
        ("input_orders.xlsx", "orders", "H2", False, "priority_class"),
        ("input_production.xlsx", "line_calendar", "C2", True, "available_sec"),
        ("input_orders.xlsx", "orders", "E2", "1781395200", "order_day"),
        ("input_orders.xlsx", "orders", "E2", "0", "order_day"),
        ("input_context.xlsx", "customers", "F2", "1e999", "penalty_usd_unit_day"),
        ("input_orders.xlsx", "orders", "B2", "#N/A", "customer_id"),
    ],
)
def test_values_of_the_wrong_kind_are_rejected(scenario, workbook, sheet, cell, value, column):
    edit(scenario, workbook, sheet, lambda s: setattr(s[cell], "value", value))

    [issue] = issues_of(scenario)

    assert (issue.file, issue.sheet, issue.row, issue.column) == (workbook, sheet, 2, column)


def rewrite_sheets(folder, workbook, change):
    path = folder / workbook
    with zipfile.ZipFile(path) as source:
        parts = {name: source.read(name) for name in source.namelist()}
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as target:
        for name, data in parts.items():
            target.writestr(name, change(data) if name.startswith("xl/worksheets/sheet") else data)


def test_unreadable_sheet_is_reported(scenario):
    rewrite_sheets(scenario, "input_orders.xlsx", lambda data: data[: len(data) // 2])

    issues = issues_of(scenario)

    assert {(i.file, i.sheet) for i in issues} == {("input_orders.xlsx", s) for s in ("cau_hinh", "orders", "shipments")}
    assert all(i.message.startswith("cannot read sheet") for i in issues)


def test_chart_sheet_in_place_of_a_table_is_reported(scenario):
    def replace_with_chart(sheet):
        book = sheet.parent
        del book["shipments"]
        chart = BarChart()
        chart.add_data(Reference(book["orders"], min_col=4, min_row=1, max_row=10))
        book.create_chartsheet("shipments").add_chart(chart)

    edit(scenario, "input_orders.xlsx", "shipments", replace_with_chart)

    [issue] = issues_of(scenario)

    assert (issue.file, issue.sheet) == ("input_orders.xlsx", "shipments")
    assert issue.message.startswith("cannot read sheet")


def test_rows_beyond_a_stale_sheet_size_are_read(scenario):
    rewrite_sheets(scenario, "input_orders.xlsx", lambda data: data.replace(b'<dimension ref="A1:H41"/>', b'<dimension ref="A1:H11"/>'))

    assert len(load_dataset(scenario).orders) == 40


def test_date_with_a_time_of_day_is_rejected(scenario):
    edit(
        scenario,
        "input_materials.xlsx",
        "material_plan_updates",
        lambda sheet: setattr(sheet["B2"], "value", dt.datetime(2026, 12, 19, 13, 30)),
    )

    [issue] = issues_of(scenario)

    assert (issue.sheet, issue.row, issue.column) == ("material_plan_updates", 2, "update_day")


def test_bad_planning_config_is_reported_by_key(scenario):
    def damage(sheet):
        sheet["B2"] = "next monday"
        sheet.delete_rows(3)

    edit(scenario, "input_orders.xlsx", "cau_hinh", damage)

    issues = issues_of(scenario)

    assert [(i.sheet, i.row, i.column) for i in issues] == [
        ("cau_hinh", 2, "planning_start_date"),
        ("cau_hinh", None, "horizon_days"),
    ]


def test_horizon_ending_after_the_last_calendar_date_is_reported(scenario):
    edit(scenario, "input_orders.xlsx", "cau_hinh", lambda sheet: setattr(sheet["B3"], "value", 10_000_000))

    [issue] = issues_of(scenario)

    assert (issue.sheet, issue.row, issue.column) == ("cau_hinh", 3, "horizon_days")


def test_lenient_cell_formats_are_accepted(scenario):
    def reformat(sheet):
        sheet["A2"] = "  ORD040 "
        sheet["E2"] = "2026-12-21"
        sheet.insert_rows(5)
        sheet["A5"] = "   "
        sheet["I1"] = "planner_note"
        sheet["I2"] = "extra columns are ignored"

    edit(scenario, "input_orders.xlsx", "orders", reformat)
    edit(scenario, "input_orders.xlsx", "orders", lambda sheet: sheet.parent.create_sheet("notes"))

    dataset = load_dataset(scenario)

    assert len(dataset.orders) == 40
    assert dataset.orders[0].order_id == "ORD040"
    assert dataset.orders[0].order_day == dt.date(2026, 12, 21)


@pytest.mark.parametrize("damaged", [False, True])
def test_workbooks_are_released_after_loading(scenario, damaged):
    if damaged:
        edit(scenario, "input_orders.xlsx", "orders", lambda sheet: setattr(sheet["D2"], "value", "lots"))
        with pytest.raises(DatasetError):
            load_dataset(scenario)
    else:
        load_dataset(scenario)

    for workbook in scenario.glob("*.xlsx"):
        workbook.unlink()
    assert list(scenario.iterdir()) == []


def test_check_command_prints_ok_for_a_valid_scenario(capsys):
    assert main([str(EXAMPLE)]) == 0
    assert capsys.readouterr().out.startswith("OK")


def test_check_command_lists_issues_and_fails(scenario, capsys):
    edit(scenario, "input_orders.xlsx", "orders", lambda sheet: setattr(sheet["D2"], "value", "lots"))

    assert main([str(scenario)]) == 1
    assert "input_orders.xlsx / orders / row 2 / qty:" in capsys.readouterr().out
