import datetime as dt
import shutil
import time
from pathlib import Path

import openpyxl
import pytest
from fastapi.testclient import TestClient

from src.api.main import app, engine, scenarios_dir
from src.contract.reschedule import DeadlineExtension, DelayOverride, EngineNotConnected, PlanKpis, PlanOption, RescheduleRequest, RescheduleResult, WeightOverride

EXAMPLE = Path(__file__).resolve().parents[1] / "data" / "scenarios" / "example"
KPIS = {
    "total_cost": 5200.0,
    "changeover_cost": 120.0,
    "late_penalty_cost": 4800.0,
    "holding_cost": 280.0,
    "changeover_count": 3,
    "on_time_rate": 0.8,
}


@pytest.fixture
def scenarios(tmp_path):
    root = tmp_path / "scenarios"
    shutil.copytree(EXAMPLE, root / "example")
    app.dependency_overrides[scenarios_dir] = lambda: root
    yield root
    app.dependency_overrides.clear()


@pytest.fixture
def client(scenarios):
    return TestClient(app)


def summary(client, current_day=None):
    params = {"current_day": current_day} if current_day else {}
    response = client.get("/api/scenarios/example/daily-summary", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_scenarios_are_the_folders_sorted_by_name(client, scenarios):
    (scenarios / "b_port_congestion").mkdir()
    (scenarios / "a_client_delay").mkdir()
    (scenarios / "notes.txt").write_text("not a scenario")

    assert client.get("/api/scenarios").json() == ["a_client_delay", "b_port_congestion", "example"]


def test_summary_defaults_to_the_planning_start_date(client):
    body = summary(client)

    assert (body["planning_start_date"], body["horizon_days"], body["current_day"]) == ("2026-12-14", 84, "2026-12-14")


def test_summary_lists_only_orders_received_by_the_current_day_most_urgent_first(client):
    body = summary(client, "2026-12-14")

    assert [o["order_id"] for o in body["orders"]] == ["ORD027", "ORD024", "ORD008", "ORD004", "ORD032"]
    assert body["orders_not_yet_received"] == 35
    assert body["orders"][1] == {
        "order_id": "ORD024",
        "customer_id": "CUST_L1",
        "segment": "Lớn",
        "fg_id": "TV55_STD",
        "qty": 1300,
        "order_day": "2026-12-14",
        "etd_day": "2027-01-26",
        "ready_by_day": "2027-01-19",
        "priority_class": 2,
        "pre_ship_test_days": 7,
        "customs_days": 0,
        "penalty_usd_unit_day": 1.5,
        "shipment_count": 2,
    }
    assert len(summary(client, "2026-12-21")["orders"]) == 40


def test_summary_uses_only_eta_updates_reported_by_the_current_day(client):
    def po(body, po_id):
        return next(p for p in body["inbound_pos"] if p["po_id"] == po_id)

    before, on_the_day = summary(client, "2026-12-18"), summary(client, "2026-12-19")

    assert (po(before, "PO0006")["eta_day"], po(before, "PO0006")["delay_days"], po(before, "PO0006")["eta_reason"]) == (
        "2026-12-24",
        0,
        None,
    )
    assert po(on_the_day, "PO0006") == {
        "po_id": "PO0006",
        "material_id": "RM_DRV_IC",
        "supplier_id": "SUP_A",
        "mode": "sea",
        "status": "đã duyệt",
        "qty": 4000,
        "planned_arrival_day": "2026-12-24",
        "eta_day": "2027-01-01",
        "delay_days": 8,
        "eta_reason": "chờ thông quan",
        "eta_reported_day": "2026-12-19",
        "affected_fg_ids": ["TV43_ECO", "TV43_STD", "TV55_ECO", "TV55_STD", "TV55_VIP", "TV65_VIP"],
    }
    assert po(on_the_day, "PO0021")["delay_days"] == -1


def test_inbound_pos_are_those_arriving_on_or_after_the_current_day_in_eta_order(client):
    start = summary(client, "2026-12-14")["inbound_pos"]
    later = summary(client, "2026-12-27")["inbound_pos"]

    assert [p["po_id"] for p in start[:3]] == ["PO0005", "PO0015", "PO0041"]
    assert "PO0001" not in {p["po_id"] for p in start}
    glass_65 = next(p for p in start if p["po_id"] == "PO0057")
    assert (glass_65["eta_day"], glass_65["delay_days"], glass_65["affected_fg_ids"]) == ("2026-12-26", 10, ["TV65_VIP"])
    assert "PO0057" in {p["po_id"] for p in summary(client, "2026-12-26")["inbound_pos"]}
    assert "PO0057" not in {p["po_id"] for p in later}


def test_of_two_eta_updates_reported_on_one_day_the_later_row_wins(client, scenarios):
    path = scenarios / "example" / "input_materials.xlsx"
    book = openpyxl.load_workbook(path)
    book["material_plan_updates"].append(["PO0006", dt.datetime(2026, 12, 19), dt.datetime(2027, 1, 5), "tàu trễ lịch", "vận chuyển"])
    book.save(path)

    po = next(p for p in summary(client, "2026-12-19")["inbound_pos"] if p["po_id"] == "PO0006")

    assert (po["eta_day"], po["eta_reason"]) == ("2027-01-05", "tàu trễ lịch")


def test_summary_lists_lines_with_capacity_on_the_current_day(client):
    lines = summary(client, "2026-12-14")["lines"]

    assert [(line["line_id"], line["stage"], line["available_sec"]) for line in lines] == [
        ("SF_L1", "SF", 0),
        ("SF_L2", "SF", 28800),
        ("FG_L1", "FG", 57600),
        ("FG_L2", "FG", 57600),
        ("FG_L3", "FG", 28800),
    ]
    assert lines[0] == {"line_id": "SF_L1", "stage": "SF", "shifts": 2, "headcount": 22, "changeover_min": 45.0, "available_sec": 0}


@pytest.mark.parametrize("current_day", ["2026-12-13", "2027-03-08"])
def test_current_day_must_lie_inside_the_horizon(client, current_day):
    response = client.get("/api/scenarios/example/daily-summary", params={"current_day": current_day})

    assert response.status_code == 422
    assert "2026-12-14" in response.json()["detail"] and "2027-03-07" in response.json()["detail"]


def test_last_day_of_the_horizon_is_allowed(client):
    assert summary(client, "2027-03-07")["current_day"] == "2027-03-07"


def test_unknown_scenario_is_not_found(client):
    response = client.get("/api/scenarios/nope/daily-summary")

    assert response.status_code == 404


def test_invalid_scenario_answers_with_its_contract_issues(client, scenarios):
    path = scenarios / "example" / "input_orders.xlsx"
    book = openpyxl.load_workbook(path)
    book["orders"]["D2"] = "lots"
    book.save(path)

    response = client.get("/api/scenarios/example/daily-summary")

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert "example" in detail["message"]
    assert [(i["sheet"], i["row"], i["column"]) for i in detail["issues"]] == [("orders", 2, "qty")]


def plan_result():
    return {
        "currency": "USD",
        "options": [
            {"option_id": "sap", "label": "Legacy SAP", "is_baseline": True, "kpis": KPIS, "runs": [], "orders": []},
            {
                "option_id": "balanced",
                "label": "Balanced",
                "is_baseline": False,
                "kpis": {**KPIS, "total_cost": 4000.0},
                "runs": [
                    {"line_id": "FG_L1", "day": "2026-12-19", "item_id": "TV65_VIP", "qty": 195, "order_id": "ORD027", "changeover": True}
                ],
                "orders": [{"order_id": "ORD027", "completion_day": "2026-12-19", "days_late": 0}],
            },
        ],
        "recommended_option_id": "balanced",
        "explanation_text": "Balanced saves 1,200 USD against legacy SAP.",
        "solver_runtime_sec": 1.5,
    }


def use_engine(run):
    app.dependency_overrides[engine] = lambda: run


def reschedule(client, **request):
    return client.post("/api/scenarios/example/reschedule", json={"current_day": "2026-12-19", **request})


def test_reschedule_passes_the_dataset_and_request_to_the_engine_and_returns_its_plan(client):
    calls = []
    use_engine(lambda dataset, request: calls.append((dataset, request)) or plan_result())

    response = reschedule(
        client,
        delay_overrides=[{"po_id": "PO0006", "new_eta_day": "2027-01-03"}],
        deadline_extensions=[{"order_id": "ORD027", "extra_days": 2}],
        weight_overrides=[{"order_id": "ORD024", "multiplier": 3}],
    )

    assert response.status_code == 200, response.text
    assert response.json() == plan_result()
    [(dataset, request)] = calls
    assert len(dataset.orders) == 30
    assert request == RescheduleRequest(
        current_day=dt.date(2026, 12, 19),
        delay_overrides=[DelayOverride(po_id="PO0006", new_eta_day=dt.date(2027, 1, 3))],
        deadline_extensions=[DeadlineExtension(order_id="ORD027", extra_days=2)],
        weight_overrides=[WeightOverride(order_id="ORD024", multiplier=3)],
    )


def test_engine_may_return_the_typed_result(client):
    use_engine(lambda dataset, request: RescheduleResult.model_validate(plan_result()))

    assert reschedule(client).json() == plan_result()


def test_unimplemented_engine_answers_not_implemented(client):
    def unimplemented(dataset, request):
        raise EngineNotConnected("the AI engine is not connected yet: implement run_daily_reschedule in src/engine.py")

    use_engine(unimplemented)
    response = reschedule(client)

    assert response.status_code == 501
    assert "src/engine.py" in response.json()["detail"]


def test_not_implemented_error_inside_a_working_engine_is_an_engine_failure(client):
    def partial(dataset, request):
        raise NotImplementedError("matrix power for sparse arrays")

    use_engine(partial)

    response = reschedule(client)

    assert response.status_code == 500
    assert response.json()["detail"] == "the AI engine failed: NotImplementedError: matrix power for sparse arrays"


def test_engine_sees_only_what_is_known_on_the_current_day(client):
    calls = []
    use_engine(lambda dataset, request: calls.append(dataset) or plan_result())

    reschedule(client)

    [dataset] = calls
    day = dt.date(2026, 12, 19)
    assert dataset.orders and all(order.order_day <= day for order in dataset.orders)
    received = {order.order_id for order in dataset.orders}
    assert len(received) < 40 and all(shipment.order_id in received for shipment in dataset.shipments)
    assert len(dataset.shipments) == 62
    assert dataset.material_plan_updates and all(update.update_day <= day for update in dataset.material_plan_updates)
    assert len(dataset.material_plan_updates) == 10
    assert [update.po_id for update in dataset.material_plan_updates if update.update_day == day] == ["PO0006"]


def test_engine_calling_sys_exit_answers_with_the_reason(client):
    def quits(dataset, request):
        raise SystemExit("solver: model infeasible")

    use_engine(quits)

    response = reschedule(client)

    assert response.status_code == 500
    assert response.json()["detail"] == "the AI engine failed: SystemExit: solver: model infeasible"


@pytest.mark.parametrize("field", ["total_cost", "solver_runtime_sec"])
def test_infinite_numbers_break_the_contract(client, field):
    result = plan_result()
    if field == "total_cost":
        result["options"][1]["kpis"]["total_cost"] = float("inf")
    else:
        result["solver_runtime_sec"] = float("inf")
    use_engine(lambda dataset, request: result)

    response = reschedule(client)

    assert response.status_code == 500
    assert field in response.json()["detail"]


@pytest.mark.parametrize("total_cost, status", [(4100.0, 200), (-1.0, 500)])
def test_kpis_filled_in_after_the_result_was_built_are_kept_and_checked(client, total_cost, status):
    def incremental(dataset, request):
        kpis = PlanKpis(**KPIS)
        result = RescheduleResult(
            currency="USD",
            options=[PlanOption(option_id="ai", label="AI", kpis=kpis, runs=[], orders=[])],
            recommended_option_id="ai",
            explanation_text="",
            solver_runtime_sec=0.5,
        )
        kpis.total_cost = total_cost
        return result

    use_engine(incremental)

    response = reschedule(client)

    assert response.status_code == status, response.text
    if status == 200:
        assert response.json()["options"][0]["kpis"]["total_cost"] == total_cost


def test_result_edited_after_it_was_built_is_checked_again(client):
    def sloppy(dataset, request):
        result = RescheduleResult.model_validate(plan_result())
        result.options[1].kpis.on_time_rate = 7.5
        return result

    use_engine(sloppy)

    response = reschedule(client)

    assert response.status_code == 500
    assert "breaks the contract" in response.json()["detail"] and "on_time_rate" in response.json()["detail"]


def test_engine_failure_answers_with_the_reason(client):
    def broken(dataset, request):
        raise ValueError("no feasible plan")

    use_engine(broken)

    response = reschedule(client)

    assert response.status_code == 500
    assert response.json()["detail"] == "the AI engine failed: ValueError: no feasible plan"


@pytest.mark.parametrize(
    "damage, reason",
    [
        (lambda result: result.update(recommended_option_id="fastest"), "recommended_option_id"),
        (lambda result: result["options"][1].update(option_id="sap"), "option_id"),
        (lambda result: result["options"][0]["kpis"].update(stability=0.9), "stability"),
        (lambda result: result["options"][1]["orders"][0].pop("completion_day"), "completion_day"),
        (lambda result: result.update(options=[]), "options"),
    ],
)
def test_engine_result_that_breaks_the_contract_answers_with_the_field(client, damage, reason):
    result = plan_result()
    damage(result)
    use_engine(lambda dataset, request: result)

    response = reschedule(client)

    assert response.status_code == 500
    assert "breaks the contract" in response.json()["detail"] and reason in response.json()["detail"]


@pytest.mark.parametrize(
    "request_body, reason",
    [
        ({"delay_overrides": [{"po_id": "PO9999", "new_eta_day": "2027-01-03"}]}, "PO9999"),
        ({"deadline_extensions": [{"order_id": "ORD999", "extra_days": 1}]}, "ORD999"),
        ({"weight_overrides": [{"order_id": "ORD998", "multiplier": 2}]}, "ORD998"),
        ({"deadline_extensions": [{"order_id": "ORD040", "extra_days": 1}]}, "ORD040"),
        ({"current_day": "2027-03-08"}, "current_day"),
        ({"delay_overrides": [{"po_id": "PO0006", "new_eta_day": "2027-01-03"}] * 2}, "PO0006"),
        ({"deadline_extensions": [{"order_id": "ORD027", "extra_days": 1}] * 2}, "more than one override for ORD027"),
        ({"weight_overrides": [{"order_id": "ORD027", "multiplier": 2}] * 2}, "more than one override for ORD027"),
        ({"deadline_extensions": [{"order_id": "ORD027", "extra_days": 0}]}, "extra_days"),
        ({"weight_overrides": [{"order_id": "ORD027", "multiplier": 0}]}, "multiplier"),
        ({"priority": "high"}, "priority"),
    ],
)
def test_invalid_reschedule_request_is_rejected_before_the_engine_runs(client, request_body, reason):
    use_engine(lambda dataset, request: pytest.fail("engine must not run"))

    response = reschedule(client, **request_body)

    assert response.status_code == 422
    assert reason in response.text


def test_a_request_with_many_overrides_is_checked_quickly(client):
    use_engine(lambda dataset, request: pytest.fail("engine must not run"))
    overrides = [{"po_id": f"PO{n}", "new_eta_day": "2027-01-03"} for n in range(30_000)]

    started = time.perf_counter()
    response = reschedule(client, delay_overrides=overrides)

    assert response.status_code == 422
    assert time.perf_counter() - started < 2


def test_an_empty_scenarios_dir_setting_means_the_default_folder(monkeypatch):
    monkeypatch.setenv("APS_SCENARIOS_DIR", "")

    assert scenarios_dir() == EXAMPLE.parent
