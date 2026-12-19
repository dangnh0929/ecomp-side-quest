# ADR 0001: FastAPI Backend and React Frontend

Status: accepted, 2026-12-18

An ADR (architecture decision record) notes one design choice and why we made it.

## Decision

- Backend: FastAPI, a Python web framework. It lives in `src/api` and calls the engine directly.

- Frontend: a React page built with Vite, TypeScript, and Tailwind. It lives in `frontend`.

## Why

- An earlier plan used Streamlit, which reruns the whole script on every click. That gives too little control for the Gantt board, the negotiation forms, and the cost views.

- A Python backend can import the engine and the input loader directly, so no second service is needed.

## Consequences

- The team needs two toolchains: Python for the backend and engine, Node for the frontend.

- The frontend's data types are generated from the backend's API description. A backend test fails when the saved copy is out of date. So a contract change shows up as a type error, not a broken screen.

- Windows security blocks some native tools on our machines. So the frontend uses Vite 7 with the WebAssembly build of Rollup, and ESLint for style checks.

- TypeScript stays at 5.9. The type generator needs a part that TypeScript 7 removed.
