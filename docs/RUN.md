# How to Run the App

This guide takes you from a fresh copy of the repo to the app in your browser. It ends with a short manual test.

The app has two parts, and both must run at the same time:

- Backend: a Python server on port 8000. It reads the Excel scenarios in `data/scenarios`.

- Frontend: the web page on port 5173. It passes every data request to the backend.

Commands are for PowerShell on Windows. Notes for macOS and Linux follow where they differ.

## What you need

- Python 3.12 to 3.14

- Node.js 22.13 or later on Node 22, or 24 or later. Node 23 does not work. If unsure, install Node 24.

- npm, which comes with Node.js

- Git Bash, only for the automated checks. It comes with Git for Windows.

If you use conda, turn it off in every new terminal. It can hide the project's Python.

    conda deactivate

## One-time setup

Open PowerShell in the repo root, the folder with `README.md`. Run every command in this guide from there.

1. Check your Python version:

       python --version

   It should print Python 3.12, 3.13, or 3.14. On macOS or Linux, type `python3` instead.

2. Create a virtual environment, a private folder for the project's Python packages:

       python -m venv .venv

   Nothing prints, and a `.venv` folder appears.

3. Install the Python packages:

       .venv/Scripts/python.exe -m pip install -r requirements.txt

   The last line starts with `Successfully installed`. On macOS or Linux, use `.venv/bin/python`.

4. Install the frontend packages:

       npm --prefix frontend ci

   It ends with a count of added packages.

You never need to activate `.venv`. Every command here calls its Python directly.

## Start the backend

Use your first terminal for the backend only.

1. Start the server:

       .venv/Scripts/python.exe -m uvicorn src.api.main:app --reload --reload-dir src

2. Wait for `Uvicorn running on http://127.0.0.1:8000`. Leave this terminal open.

3. Open <http://127.0.0.1:8000/api/scenarios>. You should see `["example"]`.

The server restarts by itself when you save a file in `src`. The optional API docs page is at <http://127.0.0.1:8000/docs>.

## Start the frontend

1. Open a second PowerShell window in the repo root.

2. Start the page server:

       npm --prefix frontend run dev

3. Wait for the line that starts with `Local` and shows `http://localhost:5173/`. Leave this terminal open too.

## Open the app

Go to <http://localhost:5173>. Type `localhost`, not `127.0.0.1`, because on Windows the page server only answers on `localhost`.

You should see:

- Left sidebar: the name ODM Replanning Console, a Scenario picker, and five views.

- Top: the page title, the current day with arrows to change it, and the Run AI reschedule button.

- Under the title: an 84-day ruler. Each tick is one day, and the tall blue tick is today.

- Main area: the Overview.

Press **Run AI reschedule** on any page to run the connected CP-SAT AI engine (`src/engine.py`) and compare all 4 plan options (including the SAP baseline).

## Manual test checklist

This takes about 10 minutes. Start with the scenario `example` on day 1 (2026-12-14).

### Header and ruler

- [ ] The date shows 2026-12-14 Mon, next to Day 1 of 84.

- [ ] The left arrow is greyed out on day 1.

- [ ] The right arrow moves to 2026-12-15, Day 2 of 84.

- [ ] Clicking a tick on the ruler jumps to that day.

- [ ] Some ticks have a red dot. A red dot means a late material order arrives that day.

### Materials and orders

Go back to 2026-12-14 first.

- [ ] The top strip shows Orders received 5 and Not yet received 35.

- [ ] Material delay alerts lists PO0057, 10 days late, because the carrier updated its arrival date.

- [ ] Lines today shows SF_L1 as Down, with a red dot.

- [ ] All inbound POs opens and closes when you click it.

- [ ] On 2026-12-18, Orders received shows 24.

### A day outside the plan

The plan covers 84 days, from 2026-12-14 to 2027-03-07.

1. Open the Production Gantt.

2. Click the date, then press Esc to close the calendar.

3. Type 2027-03-08 with the keyboard.

4. Check that red text appears: "Pick a day from 2026-12-14 to 2027-03-07".

5. Check that Run AI reschedule is greyed out.

6. Press an arrow. The red text goes away.

### Live AI rescheduling

- [ ] On the Overview, press **Run AI reschedule**: within 15 seconds, Late orders and Late penalty show numbers, the Production schedule fills with bars, and Cost by plan option appears.

- [ ] Production Gantt shows 4 plan tabs (`Minimum total cost` [Recommended], `Strict contract & VIP`, `Low changeover`, `SAP production plan` [Baseline]), a KPI strip, the whole plan as a timeline, the runs by day, and the Order outcomes table.

- [ ] On Cost comparison, the stacked cost bars, baseline marker, savings row, and plain-text explanation render cleanly.

### Negotiation

A what-if override is a test change, such as a later deadline. It goes to the engine with the next run.

1. Under Material delay, pick a PO and a new arrival day, then press Add delay. A row appears, and the sidebar shows 1 next to Negotiation.

2. Under Deadline negotiation, pick an order, set Extra days to 2, and press Add extension.

3. Pick the same order, set 5, and press Add extension again. One row remains, showing +5 d.

4. Under Priority weight, pick an order and press Add weight. The line under Run AI reschedule now says 3 what-if overrides.

5. Press the remove button on one row. The row goes away, and the counts drop by one.

6. Press the right arrow in the header. Your overrides stay, unless a delay date has passed.

### A broken scenario

1. In a third PowerShell window, make an empty scenario folder:

       New-Item -ItemType Directory data/scenarios/broken

2. Reload the app. It opens `broken` first, because the list is sorted.

3. Check that the app shows "Cannot load scenario broken", with one line per missing workbook.

4. Pick `example` in the Scenario picker. The app works again.

5. Delete the test folder:

       Remove-Item data/scenarios/broken

## Run the automated checks

Open Git Bash in the repo root. Do not use PowerShell here, because its `bash` command can start a different program.

    bash tools/verify.sh

The script runs these steps and stops at the first failure:

1. Creates `.venv` and installs the Python packages, if `.venv` is missing.

2. Installs the frontend packages, if they are missing.

3. Runs the backend tests.

4. Runs the frontend checks: types, lint (an automatic style check), tests, and the build.

If it ends without an error, every backend, AI engine contract, and frontend check passed (0 skipped).

If your Python command is `python3`, run:

    PYTHON=python3 bash tools/verify.sh

## Stop the app

Press Ctrl+C in the backend terminal, then in the frontend terminal.

## Troubleshooting

- "Cannot list scenarios": the backend is not running. Start it, then reload the page.

- Port 8000 is already in use: another backend is still running. Stop it with Ctrl+C, then start again. Keep the backend on 8000, because the frontend only talks to that port.

- 127.0.0.1:5173 does not load: open `localhost:5173` instead.

- Port 5173 is busy: the page server picks another port and prints it. Open that address.

- `npm ci` fails, or Windows blocks a tool: Windows security blocks some unsigned programs. Do not upgrade Vite, Rollup, or ESLint. See [docs/wiki/windows-toolchain.md](wiki/windows-toolchain.md).

- "No scenarios found": `data/scenarios` is empty, or the `APS_SCENARIOS_DIR` setting points to another folder.

- "No module named uvicorn": you ran plain `python` instead of `.venv/Scripts/python.exe`, or setup step 3 did not finish.

For anything about the AI engine, see [docs/DEVELOPING.md](DEVELOPING.md).
