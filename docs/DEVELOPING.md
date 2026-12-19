# Developer Handoff

For the AI Lead, the Data Lead, and the Web Lead.

- AI engineer: start with [context.md](../context.md). It has the full system context and how to connect the engine.

- To install and start the app, read [RUN.md](RUN.md) first.

- The words we use are in [GLOSSARY.md](../GLOSSARY.md).

- Design decisions are in [docs/adr](adr).

## Who owns what

A contract is a fixed data shape that two sides agree on. The repo has two: one for the Excel input, one for the engine.

### Data Lead

- `data/scenarios`: one folder per scenario, with four workbooks.

### AI Lead

- `src/engine.py`: the engine entry point.

### Web Lead

- `src/api`: the web API and the daily summary.

- `frontend`: the planner web page.

### Shared

- `src/contract/inputs.py`: the input contract. It turns the workbooks into typed data. Owned by the Data Lead and the Web Lead.

- `src/contract/reschedule.py`: the engine contract. It holds the request and the result. Owned by the AI Lead and the Web Lead.

Change a shared file only when both owners agree. Change its tests in the same commit.

## The web API

`NAME` is a scenario folder name.

- `GET /api/health` answers `{"status": "ok"}`.

- `GET /api/scenarios` answers the scenario folder names, sorted.

- `GET /api/scenarios/NAME/daily-summary` answers one day's view: orders received, material orders still to arrive, and each line's hours. Add `?current_day=2026-12-18` to pick the day. Without it, you get the first day of the plan.

- `POST /api/scenarios/NAME/reschedule` sends a reschedule request to the engine and answers with its result.

Error codes:

- 404: the scenario does not exist.

- 422: the input is wrong, and the answer lists every problem. Examples: a broken workbook, a day outside the plan, an order not yet received.

- 501: the AI engine is not connected yet.

- 500: the engine failed, or its result breaks the engine contract. The answer names the reason.

The backend reads scenarios from `data/scenarios`. Set `APS_SCENARIOS_DIR` to use another folder. An empty value means the default.

To check one scenario folder against the input contract:

    .venv/Scripts/python.exe -m src.contract.inputs data/scenarios/example

It prints `OK` with a short summary, or one line per problem.

## For the AI Lead

1. Write `run_daily_reschedule` in `src/engine.py`.

2. Put the rest of your code where you like. Add your libraries to `requirements.txt`.

3. Return a `RescheduleResult`, or a dict with the same fields. The field rules are in `src/contract/reschedule.py`.

4. Answer within 15 seconds.

5. Run the checks in [RUN.md](RUN.md#run-the-automated-checks).

The result must contain:

- Every plan option you built.

- The plan SAP would make, as one option with `is_baseline` set to true. The Cost report needs it to show savings.

- The recommended option, in `recommended_option_id`.

- For each option: its KPIs (key numbers such as total cost and on-time rate), its production runs in order, and each order's outcome.

- The explanation text, the currency, and the solver time.

### Your engine only sees the current day

It gets orders received by that day, their shipments, and arrival updates reported by then. Do not filter by date yourself. [ADR 0003](adr/0003-engine-sees-only-the-current-day.md) explains why.

### Testing

`tests/test_engine_contract.py` checks your engine. It skips while the placeholder is in place. Once you build the engine, it checks the result, the time limit, and every id.

### Errors

The placeholder raises `EngineNotConnected`, which the API turns into a 501. Any other error, even `NotImplementedError`, becomes a 500 that names it.

### Contract changes

If you change the engine contract, regenerate the frontend types, or a test fails:

    .venv/Scripts/python.exe -m src.api.export_openapi
    npm --prefix frontend run gen:api

## For the Data Lead

1. Make a new folder in `data/scenarios` for each scenario.

2. Put the four workbooks in it: `input_context.xlsx`, `input_orders.xlsx`, `input_production.xlsx`, and `input_materials.xlsx`.

3. Run the check command above on the folder.

The app lists every folder, so a new scenario needs no code.

What the loader checks:

- It checks structure and cell types only: workbooks, sheets, columns, dates, and numbers.

- It ignores extra columns.

- A column name that appears twice is an error.

- Renaming or removing a column needs a change to `src/contract/inputs.py`.

Checks across sheets are yours, such as an order for an unknown customer. Report them as `DatasetIssue` rows. A `DatasetIssue` names the file, sheet, row, column, and message, and the app lists it like a loader error.

`data/raw` is ignored by Git. Use it for raw downloads.

## Open questions

### For the Data Lead

1. The README sheets in the workbooks mention a sheet named `mo_ta_cot`. No workbook has it.

2. Is priority class 1 or 3 the most urgent? The app only shows the number.

3. Which shipping modes besides sea will appear? The contract allows sea and air.

4. The `changeover_cost` and `cost_parameters` sheets in `input_context.xlsx` are not loaded yet. Should the input contract include them?

5. Those sheets give 12.58 to 39.30 USD per changeover. The original AI plan assumed about 17,000. Which is right?

6. 42 shipments leave later than their order's ETD, for example ORD023-S2. Does an order's ETD mean its first shipment?

### For the AI Lead

1. Penalties are in USD, but labour and fixed line costs are in VND. The result has one currency.

2. The `changeover_cost` sheet implies about 25,700 VND per USD. Is that the rate to use?

3. The API accepts a delay override dated before the current day, or for a PO that already arrived. The app drops these. Should the API reject them too?

### For the Web Lead

1. A 0.14 MB workbook full of repeated text took 73 seconds to load. Set a size limit before scenarios come from outside the team.

## Windows notes

These matter when you change the frontend tools. Details are in [windows-toolchain.md](wiki/windows-toolchain.md).

- Windows security blocks some unsigned tools. Keep Vite 7, the WebAssembly build of Rollup, and ESLint.

- Keep TypeScript at 5.9. The type generator needs a part that TypeScript 7 removed.

- `npm test` starts the test runner through `frontend/scripts/vitest.mjs`, to avoid a drive-letter bug.

- The esbuild install script is turned off. esbuild works without it.
