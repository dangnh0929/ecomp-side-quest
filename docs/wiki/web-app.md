# Web App

How the planner app is built, the rules it follows, and how it was tested.

- To run it: [docs/RUN.md](../RUN.md)

- Handoff to the other leads: [docs/DEVELOPING.md](../DEVELOPING.md)

## How it is built

- Input contract (`src/contract/inputs.py`): loads a scenario folder of four workbooks into typed data. Each problem is a `DatasetIssue` that names the file, sheet, Excel row, and column.

- Engine contract (`src/contract/reschedule.py`): the request is the current day plus what-if overrides. The result is plan options with costs, runs, and order outcomes, plus a recommendation and an explanation. Both contracts reject unknown fields.

- Engine entry point (`src/engine.py`): calls the AI solver in `src/solver` since 2026-12-20. Only `EngineNotConnected` becomes a 501.

- Backend (`src/api`): reloads the workbooks on every request, in about 0.05 seconds. It keeps no cache and no state.

- Frontend (`frontend`): five pages: Overview (`#/overview`, the start page), Materials and orders (`#/feed`), Production Gantt (`#/schedule`), Negotiation (`#/what-if`), and Cost comparison (`#/report`). Run AI reschedule sits in the header of every page. Its data types come from the backend's API description, and a test catches any drift.

## Visual design

The look is a calm, exact console for TV factory planners. It borrows from the planning office: the schedule board, line status lamps, and SAP part codes.

- Colors live in `frontend/src/index.css`: one grey ramp, one cobalt accent, and three status colors (good, warn, bad). Use these names, not raw Tailwind colors.

- Fonts: IBM Plex Sans for text, IBM Plex Mono for codes, dates, and figures. Both ship with the app, so the demo works offline.

- Icons: lucide-react, 16 px, thin line.

- Gantt colors (`frontend/src/lib/items.ts`): hue shows the screen size, shade shows the grade.

- Timeline (`frontend/src/components/Timeline.tsx`): the plan as one bar per campaign, meaning back-to-back runs of one item on one line. The cobalt line is the current day, as on the ruler. Red marks are late PO arrivals.

- 84-day ruler (`frontend/src/components/Horizon.tsx`): today in cobalt, a red dot on days when a late PO arrives.

- Line lamps: green when running, red when down, grey with no calendar entry. Use the lamp for nothing else.

- No sideways scroll: at 1440 px wide, no Materials and orders table scrolls sideways. Extra facts go on a second line in a cell, not in a new column.

## Day rules

These rules stop the app from showing the future. D is the current day.

1. An order is shown when it was received on or before D.

2. A PO's arrival date is its latest update reported on or before D. On a tie, the later row wins. With no update, it is the planned date.

3. A PO counts as inbound when its arrival date is on or after D.

4. Delay is the arrival date minus the planned date. It can be negative.

5. D must fall inside the plan, or the API answers 422.

## Page state rules

1. While a new day loads, the old day stays on screen and the Run button is off.

2. Picking another day or scenario clears the plan results.

3. Picking another scenario also clears the what-if overrides and shows Loading.

4. Each new day drops overrides that no longer fit, such as a delay date that has passed.

5. A failed load shows the error, but the day controls keep working.

6. A typed day outside the plan shows the allowed range and is never sent to the backend.

7. Savings are the baseline cost minus the option's cost. They only show when a baseline option exists.

## Tests and reviews

- 2026-12-18: the full check passed, here and in a fresh copy. A headless browser test confirmed every page and the error notices.

- 2026-12-19, first review: two adversarial reviewers (agents whose job is to find bugs) found 15 problems. Each was proven, fixed test-first, and checked again. The fixes cover engine result checks, damaged workbooks, wrong cell types, future data reaching the engine, and Windows line endings.

- 2026-12-19, backend review: a third review fixed five problems and made six weak tests stricter:

  1. Many overrides in one request slowed the check sharply. The duplicate check is now linear.

  2. An empty `APS_SCENARIOS_DIR` listed the project folder. It now means the default folder.

  3. A huge horizon value crashed every request. It is now a workbook problem.

  4. A chart sheet in place of a table crashed the loader. It is now a workbook problem.

  5. A column name that appears twice was silently ignored. It is now a workbook problem.

Windows setup notes are in [windows-toolchain.md](windows-toolchain.md).
