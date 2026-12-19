# Context: TV ODM Rescheduling System

This file is the full context for the AI engineer and their coding AI. Read it first. It explains what the system is, what is built, how the web app calls the AI engine, and exactly what the engine must return.

Written on 2026-12-19 by the Web Lead. It describes the web_app_system branch of github.com/dangnh0929/ecomp-side-quest.

If this file and the code disagree, the code wins. The two files that matter most are src/contract/reschedule.py and src/engine.py.

## 1. The system in short

### The problem

An ODM (original design manufacturer) factory builds TVs for other brands. Many TV models share the same parts, so one late delivery can stop many orders.

Production has two stages. SF (semi-finished) lines build subassemblies such as panel modules and main boards. FG (finished goods) lines then assemble the TVs.

Today a planner fixes the plan by hand in Excel after each delay. That takes 3.5 to 4 hours. Our goal is a new plan in under 15 seconds.

### What the system does

1. Each day it reads 4 Excel workbooks, exported from SAP (the factory's business software).

2. The web app shows the orders received, the late material deliveries, and the line capacity for that day.

3. The planner presses Run AI reschedule. The AI engine builds several plan options.

4. One option is the baseline: the plan SAP would make today. The page compares every option against it.

5. The planner can test what-if changes before running, such as a later delivery date or a deadline extension.

6. The engine explains its recommended option in plain text.

### Who owns what

Data Lead: the Excel workbooks in data/scenarios and the data checks.

AI Lead: the engine, starting at src/engine.py.

Web Lead: the backend in src/api and the page in frontend.

Shared: src/contract/inputs.py (Data Lead and Web Lead) and src/contract/reschedule.py (AI Lead and Web Lead). Change a shared file only when both owners agree.

## 2. What is built and what is not

### Built and tested

The input contract: it loads and checks the 4 workbooks, in src/contract/inputs.py.

The engine contract: the exact request and result shapes, in src/contract/reschedule.py.

The web backend (FastAPI): 4 routes, in src/api.

The web page (React): 4 pages, in frontend.

The tests: the web app's 68 backend tests and 19 frontend tests pass. Two engine tests are skipped until the engine exists.

### Not built

The engine connection. src/engine.py is a placeholder. It raises EngineNotConnected, and the API turns that into a 501 error. The page then shows "The AI engine is not connected yet".

Your job is to replace that placeholder with a call into the real engine.

## 3. Where things are

These paths are on the web_app_system branch.

    src/engine.py

The one function you fill in: run_daily_reschedule.

    src/contract/reschedule.py

The request the engine gets and the result it must return.

    src/contract/inputs.py

The Dataset object the engine gets, loaded from the workbooks.

    src/api/main.py

The backend. It loads the data, filters it, calls the engine, and checks the result.

    src/api/summary.py

The Daily feed data. The engine does not use it.

    data/scenarios/example

The example scenario: 4 workbooks.

    tests/test_engine_contract.py

The test that checks your engine.

    frontend

The page. You should not need to change it.

    docs/DEVELOPING.md, docs/RUN.md, docs/adr, docs/wiki, GLOSSARY.md

The other docs.

Older versions of the engine code (src/solver, src/ml, src/kpi, src/explain) are on main. The latest engine code is on the ai_system branch.

## 4. The input data

A scenario is one folder with 4 workbooks. The app lists every folder in data/scenarios. The loader checks sheet names, column names, and cell types. It ignores extra columns. A column name that appears twice is an error.

Dates are dates without a time of day. Days in the request and result are real dates (2026-12-19), not day numbers.

### input_context.xlsx

customers: customer_id, segment, partial_allowed, pre_ship_test_days, customs_days, penalty_usd_unit_day, min_service

fg_items: item_id, sec_per_unit, yield_pct, transfer_lag_days

sf_items: item_id, sec_per_unit, yield_pct, transfer_lag_days

bom: parent_id, child_id, qty_per

lines: line_id, stage (SF or FG), shifts, headcount, labor_vnd_per_hour, changeover_min, fixed_cost_day_vnd

materials: material_id, supplier_id, unit_cost_usd, sea_lead, air_lead, sea_cost_usd, air_cost_usd, moq, holding_usd_day

changeover_cost and cost_parameters: present in the workbook, but the loader does not read them yet. See section 9.

### input_orders.xlsx

cau_hinh: key and value rows. It holds planning_start_date and horizon_days.

orders: order_id, customer_id, fg_id, qty, order_day, etd_day, ready_by_day, priority_class

shipments: shipment_id, order_id, customer_id, fg_id, ship_qty, etd_day, ready_by_day

### input_production.xlsx

production_plan: fg_id, week_start, planned_good_qty, yield_pct, planned_starts

line_calendar: line_id, day, available_sec

stock_sf_fg: item_id, on_hand

### input_materials.xlsx

material_plan (the purchase orders): snapshot_date, po_id, material_id, supplier_id, mode (sea or air), order_day, planned_arrival_day, qty, approval_day, status

material_plan_updates (arrival date changes): po_id, update_day, new_eta_day, reason, channel

stock_rm: item_id, on_hand

### Units

Penalties and material costs are in USD.

Labour and fixed line costs are in VND.

The changeover_cost sheet gives 12.58 to 39.30 USD per changeover. Its labour rates imply about 25,700 VND per USD.

### Key definitions

Ready-by day: the last day an order may finish production. It equals the ETD minus pre-ship test days minus customs days. ETD is the day goods leave the factory.

Delay: the latest known arrival day minus the planned arrival day. It can be negative.

Latest known arrival of a PO on day D: the new_eta_day of its latest update with update_day on or before D. On a tie, the later row wins. With no update, it is planned_arrival_day.

Vietnamese values stay as they are in the data. Segment: Lớn is Large and Nhỏ is Small. PO status: đã duyệt is Approved and đề xuất is Proposed.

## 5. How the web app calls the engine

### The flow

1. The page sends POST /api/scenarios/NAME/reschedule with a JSON request.

2. The backend loads the scenario folder through load_dataset.

3. It checks that current_day is inside the plan, or it answers 422.

4. It filters the data with dataset.known_on(current_day). See the rule below.

5. It checks that every id in the overrides exists in the filtered data, or it answers 422.

6. It calls run_daily_reschedule(dataset, request) once, synchronously.

7. It validates the answer with check_result. A broken answer becomes a 500 that names the problem.

8. The page shows the options on the Gantt board and the Cost report.

### The current-day rule

The engine only gets what the planner knows on the current day:

- orders with order_day on or before current_day,

- the shipments of those orders,

- material_plan_updates with update_day on or before current_day.

Every other sheet is complete. Do not filter by date again, and never read the workbooks from disk to get more rows. Otherwise the demo plans with orders that have not arrived yet. ADR 0003 explains this.

### Errors

EngineNotConnected: 501, "the AI engine is not connected yet". Only the placeholder raises it.

Any other exception: 500, "the AI engine failed: TypeName: message".

A result that breaks the contract: 500, "the AI engine returned a result that breaks the contract", with the details.

### Time limit

Answer within 15 seconds. The engine test fails above that.

## 6. The engine function

    def run_daily_reschedule(dataset: Dataset, request: RescheduleRequest) -> RescheduleResult

It is in src/engine.py. Keep the name and the two arguments. Put the rest of your code where you like, and add your libraries to requirements.txt.

You may return a RescheduleResult, or a plain dict with the same fields.

## 7. The request

    RescheduleRequest
        current_day: date
        delay_overrides: list of DelayOverride, default empty
        deadline_extensions: list of DeadlineExtension, default empty
        weight_overrides: list of WeightOverride, default empty

    DelayOverride
        po_id: text
        new_eta_day: date

    DeadlineExtension
        order_id: text
        extra_days: whole number above 0

    WeightOverride
        order_id: text
        multiplier: number above 0

What each override means:

- DelayOverride: what if this PO arrives on new_eta_day, instead of its latest known arrival. It is a date, not a number of days.

- DeadlineExtension: the customer grants extra days, so the order's ready-by day moves later by extra_days.

- WeightOverride: scale this order's priority in the engine's goal. 1 means no change.

Each PO or order appears at most once per override list. Every id exists in the filtered dataset. The backend checks both before calling you.

## 8. The result

    RescheduleResult
        currency: text, such as USD
        options: list of PlanOption, at least 1
        recommended_option_id: text, must match one option_id
        explanation_text: text
        solver_runtime_sec: number, 0 or more

    PlanOption
        option_id: text, unique across options
        label: text shown on the page, such as "Minimum total cost"
        is_baseline: true or false, default false
        kpis: PlanKpis
        runs: list of ProductionRun
        orders: list of OrderOutcome

    PlanKpis
        total_cost: number, 0 or more
        changeover_cost: number, 0 or more
        late_penalty_cost: number, 0 or more
        holding_cost: number, 0 or more
        changeover_count: whole number, 0 or more
        on_time_rate: number from 0 to 1, the share of orders finished by their ready-by day

    ProductionRun
        line_id: text
        day: date
        item_id: text
        qty: whole number above 0
        order_id: text or null, default null
        changeover: true or false, default false; true when the line switches to this item right before this run

    OrderOutcome
        order_id: text
        completion_day: date or null; the day the last unit is finished, null if not within the plan
        days_late: whole number, 0 or more; days past the ready-by day, after any deadline extension

### Rules the result must follow

1. Include the SAP baseline as one option with is_baseline true. The Cost report needs it to show savings. Savings are the baseline total_cost minus each option's total_cost.

2. List a line's runs for one day in production order.

3. Use only ids that exist in the dataset: line_id from lines, item_id from fg_items or sf_items, order_id from the received orders.

4. Every cost is in the one currency you name.

5. No extra fields anywhere. The contract rejects unknown keys, so a key like stage or size_inch in a run breaks it.

6. No NaN or infinity. Replace pandas NaN before you return.

7. on_time_rate is a share from 0 to 1, not a percent. 90.9 fails, 0.909 passes.

8. Drop runs with qty 0.

These types are accepted: numpy int64, float64 and bool_, and dates as datetime.date or yyyy-mm-dd strings. I tested them.

### How the page uses the result

Gantt board: one tab per option, using label. Each run is a block on its line and day, coloured by item, with a mark when changeover is true. It also shows a strip with the 6 KPIs and an Order outcomes table.

Cost report: a stacked cost bar per option, with the recommended option highlighted and the baseline as a dashed marker, plus a cost table.

Explanation: explanation_text is shown as plain text with its line breaks kept. Markdown symbols such as asterisks and hash signs would show up raw, so send plain sentences.

Negotiation page: the planner builds the three override lists here, and they go out with the next run.

## 9. Connecting the ai_system engine

The ai_system branch already has a working engine. It reads the same 4 workbooks. Its sample output shows the same PO0057 delayed 10 days. But its function has different inputs and outputs than our contract, so it needs a thin adapter inside src/engine.py.

### The ai_system function today

    src/solver/service.py
    run_daily_reschedule(data_dir, current_day: int, delay_overrides: dict, weight_overrides: dict, deadline_extensions: dict, selected_option="Option B", ...) -> dict

It returns a dict with contract_version, metadata, schedules, cost_summary, order_status, negotiation_candidates, tradeoff_options, sap_baseline_comparison, swap_analysis, explanation_text, and explanation_bullets.

### Map the inputs

current_day: the ai_system wants a day number. Use (request.current_day minus dataset.config.planning_start_date) in days. Day 0 is 2026-12-14 in the example.

delay_overrides: the ai_system wants extra days per PO. Ours gives a new date. Extra days = new_eta_day minus the latest known arrival of that PO on current_day. Check which arrival date the ai_system adds its days to, so the result lands on new_eta_day.

deadline_extensions: build a dict of order_id to extra_days.

weight_overrides: build a dict of order_id to multiplier.

### Map the data

The ai_system reads the workbooks from data_dir by itself. Our engine gets a Dataset that is already filtered to the current day. The data has to come from the Dataset, because reading from disk breaks the current-day rule.

From what I read in its code, the ai_system does not drop orders whose order_day is after current_day. It only uses order_day to size the horizon. So it plans with future orders unless the data comes from the Dataset.

The catch: the ai_system also uses the changeover_cost and cost_parameters sheets, and the Dataset does not carry them yet. Pick one of these with the Web Lead and the Data Lead:

1. Add both sheets to the input contract in src/contract/inputs.py. This is the clean fix, and the Data Lead has been asked about it.

2. Until then, read only those two sheets from the example workbook, and take everything else from the Dataset.

### Map the outputs

Make one PlanOption for each of Option A, Option B, and Option C.

option_id: any unique short text, such as option_a.

label: the scenario name, such as "Minimum total cost".

is_baseline: false.

kpis: total_cost, changeover_cost, late_penalty_cost, and holding_cost come from that option's cost_summary. changeover_count is total_changeovers. on_time_rate is overall_otd_pct divided by 100. Note that our on_time_rate means the share of orders, not of units, so check which one the ai_system computes.

runs: take each schedules row. Use line_id, the date, item_id, and good_qty as qty. Set changeover from is_changeover. Drop rows with qty 0, and drop every other key.

orders: take each order_status row. completion_day is projected_completion_day turned into a date, or null. days_late is how many days that is past effective_assembly_due_day plus extension_days, or 0.

Today the ai_system fills schedules and order_status for the selected option only. Each option needs its own runs and orders, so make the service return them for all 3 options. It already solves each option separately. Calling the service 3 times would also work, but it may break the 15 second limit.

Make a fourth PlanOption for the SAP baseline, with is_baseline true. Take its costs from the SAP Static row of sap_baseline_comparison. Its runs can come from the SAP static baseline preview. An empty runs list is allowed, but then its Gantt tab is empty.

recommended_option_id: the option_id of Option B.

currency: USD.

explanation_text: the ai_system text uses markdown with asterisks and hash signs. Strip them, or join explanation_bullets with line breaks.

solver_runtime_sec: metadata.solver_runtime_sec.

### Not in our contract

negotiation_candidates, swap_analysis, explanation_bullets, per-tier OTD, and schedule stability have no field yet. To show them on the page, the engine contract must change first. If you change it, regenerate the frontend types:

    .venv/Scripts/python.exe -m src.api.export_openapi

    npm --prefix frontend run gen:api

## 10. The example scenario

Folder: data/scenarios/example.

Plan: starts 2026-12-14 and runs 84 days, to 2027-03-07.

Master data: 6 customers, 6 FG items, 5 SF items, and 8 materials.

Lines: SF_L1, SF_L2, FG_L1, FG_L2, and FG_L3.

Orders: 40, with 82 shipments. They arrive from 2026-12-14 to 2026-12-21. On the first day 5 are known.

Purchase orders: 68, with 21 arrival updates, dated from 2026-12-14 to 2027-01-07.

Example delay: PO0057 was planned for 2026-12-16. On 2026-12-14 its latest date is 2026-12-26, 10 days late. It affects TV65_VIP.

Capacity: SF_L1 is down on the first day.

Shipping: the only mode used is sea.

## 11. How to run and test

All commands run from the repo root. Python is 3.14 in .venv. Node is 22.13 or later on Node 22, or 24 or later. Full steps are in docs/RUN.md.

Install:

    python -m venv .venv

    .venv/Scripts/python.exe -m pip install -r requirements.txt

    npm --prefix frontend ci

Check the scenario workbooks:

    .venv/Scripts/python.exe -m src.contract.inputs data/scenarios/example

Run the engine test only:

    .venv/Scripts/python.exe -m pytest tests/test_engine_contract.py -v

Run every check, in Git Bash:

    bash tools/verify.sh

Start the app in two terminals, then open http://localhost:5173:

    .venv/Scripts/python.exe -m uvicorn src.api.main:app --reload --reload-dir src

    npm --prefix frontend run dev

The engine test runs the example scenario on its first day twice: once with no overrides, and once with one of each override. It checks the result shape, the 15 second limit, and that every line, item, and order id exists.

Windows note: on the Web Lead's PC, Smart App Control blocks the OR-Tools library from loading (WinError 4551). If that happens on your PC, run on a machine without that block.

## 12. Open questions

### For the AI Lead

1. Penalties are in USD, but labour and fixed line costs are in VND. The result has one currency.

2. The changeover_cost sheet implies about 25,700 VND per USD. Is that the rate to use?

3. Is on_time_rate a share of orders or of units?

4. The API accepts a delay override dated before the current day, or for a PO that already arrived. The page drops these. Should the engine or the API reject them?

### For the Data Lead

1. Should the input contract load changeover_cost and cost_parameters? The ai_system needs them.

2. Is priority class 1 or 3 the most urgent?

3. 42 shipments leave later than their order's ETD, for example ORD023-S2. Does an order's ETD mean its first shipment?

## 13. Done means

1. src/engine.py returns a valid result for the example scenario on any day in the plan.

2. The engine test passes and is no longer skipped:

       .venv/Scripts/python.exe -m pytest tests/test_engine_contract.py -v

3. bash tools/verify.sh ends without an error.

4. In the app, Run AI reschedule fills the Gantt board, the Order outcomes table, and the Cost report, with savings against the baseline.
