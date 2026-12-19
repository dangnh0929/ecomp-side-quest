# ADR 0003: The Engine Sees Only What Is Known on the Current Day

Status: accepted, 2026-12-19

## Decision

The API gives the engine the scenario as known on the current day, not the whole scenario. `Dataset.known_on` does this.

The engine gets only:

- orders received by that day,

- their shipments,

- arrival updates reported by then.

## Why

At first the engine got every row and had to filter by date itself. A review showed nothing checked that filter. So a demo that steps through the days could quietly plan with future orders.

Filtering in one place keeps the demo honest, whatever the engine does.

## Consequences

- The AI Lead does not filter by date. The engine may plan any order it sees.

- What-if overrides may only name orders received by the current day. A later order gets a 422 error.

- The engine contract test calls the engine with the same filtered data.
