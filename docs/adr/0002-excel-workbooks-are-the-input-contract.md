# ADR 0002: Four Excel Workbooks, Read by One Loader

Status: accepted, 2026-12-18

## Decision

- Four Excel workbooks feed the system: `input_context`, `input_orders`, `input_production`, and `input_materials`.

- Their sheet and column names must match the contract exactly.

- Every part of the system reads a scenario through one loader, `src/contract/inputs.py`. That includes the backend, the engine, and the data tools.

- The loader checks sheets, columns, and cell types once, then returns typed rows.

## Why

- The team agreed on the four workbooks. They replace the six CSV tables of an earlier plan.

- Nobody reads the workbooks a second way. So a renamed column fails in one place, and the error names the workbook, sheet, row, and column.

## Consequences

- The loader checks structure and types only. Checks across sheets belong to the Data Lead's checker, such as unknown keys, loops in the parts list, or unrealistic capacity.

- That checker should report problems in the same `DatasetIssue` shape as the loader.

- Extra columns are ignored, so adding a column never breaks anything. Renaming one does.
