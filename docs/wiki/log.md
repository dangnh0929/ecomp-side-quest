# Wiki Log

Add new entries at the bottom. Never change old ones. Each entry heading holds the date, the kind of change, and the subject.

## [2026-12-18] ingest | Web app foundation

- Sources: the three team plans, the README, the dataset notes, and the four example workbooks.

- Pages made: index, sources, dataset-example, web-app, windows-toolchain, open-questions.

- Conflicts found:

  1. The plans described CSV tables and a Streamlit app. The repo uses Excel workbooks and a FastAPI and React app.

  2. The plans expected a changeover cost column that the lines sheet lacks.

  3. The workbook README sheets mention a missing sheet, `mo_ta_cot`.

## [2026-12-19] ingest | Adversarial review

- Two reviewers found 15 problems. Each was proven, fixed test-first, and checked again with the reviewer's own script.

- Pages changed: web-app, windows-toolchain.

- New decision: ADR 0003, the engine sees only what is known on the current day.

## [2026-12-19] ingest | Visual redesign

- The first interface looked like a default template. All four pages, the shell, and the Gantt board were redesigned, with no change to features or data.

- Checks: the full check and three browser test scripts passed.

- Page changed: web-app.

## [2026-12-19] ingest | Backend review

- A third review found five backend problems and six weak tests. All were fixed and proven. The full check passed with 68 tests and 2 skipped.

- It also raised open questions about cost sheets, exchange rates, shipment dates, and slow workbooks. They are in docs/DEVELOPING.md.

- Page changed: web-app.

## [2026-12-19] lint | Plain writing pass

- All human docs were rewritten in plain words.

- The sources and open-questions pages were merged into dataset-example and docs/DEVELOPING.md.

## [2026-12-19] lint | Readable markdown pass

- Every markdown file was rewritten with clear headings, bullet lists, and code blocks, including the agent instructions.

- docs/RUN.md is now the only setup guide. docs/DEVELOPING.md is only the handoff.

- llm-wiki.md is now a short adaptation of Karpathy's idea file, focused on how this repo uses it.

- The team plans and dataset notes were deleted before the first push. Their open points already live in docs/DEVELOPING.md.

## [2026-12-19] lint | No stars, more spacing

- Removed every bold and italic marker from all markdown files. Titles are headings only.

- Added a blank line between list items so the raw files are easy to read.

## [2026-12-19] ingest | Engine handoff context

- Added context.md at the repo root: the full system context for the AI engineer.

- Sources: src/contract, src/engine.py, src/api, and the ai_system branch (service.py, data2_loader.py, API_CONTRACT_V2.md).

- Conflicts found:

  1. The ai_system engine takes a day number and extra delay days. Our contract uses dates.

  2. It returns schedules for one option only. Our contract needs runs for every option.

  3. It reads the workbooks from disk and does not drop orders received after the current day. ADR 0003 needs the filtered Dataset.

  4. It uses the changeover_cost and cost_parameters sheets, which the input contract does not load yet.

- Removed the last table from docs/DEVELOPING.md.

## [2026-12-24] ingest | Overview page

- Source: a teammate's mockup of a planning dashboard.

- Added the Overview page and the timeline. Renamed three pages: Daily feed, Gantt board, and Cost report are now Materials and orders, Production Gantt, and Cost comparison. Their links did not change.

- Left out of the mockup, because the API has no data for them: Planning History, Planner and Manager views, user accounts, and an EDD plan.

- Pages changed: web-app, windows-toolchain.

- Conflict found: web-app still said the engine was a placeholder. It has been connected since 2026-12-20.
