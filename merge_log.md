# Merge Log (`main`)

## 2026-12-20 — Unified Integration (`ai_system` + `web_app_system` -> `main`)

### Merged Branches
- **`ai_system` (`0d95642` -> merge commit `3128b61`):** AI-APS v2.1 engine (`data_2` Excel adapter, auto lot-scaling, seconds-based capacity, pre-delivery QC/customs buffers, `$17,000` economic changeover cost, `partial_allowed = 0` binary shipment OTD, Original SAP Production Plan baseline, negotiation engine, deterministic swap narrator, frozen Day 5 benchmark tables).
- **`web_app_system` (`e9d51d5` -> merge commit `8822c78`):** FastAPI backend (`src/api/`), React + Vite + TypeScript frontend (`frontend/`), strict input & engine contracts (`src/contract/`), example scenario (`data/scenarios/example/`), ADRs, and developer docs.

### Conflicts Resolved
- **`requirements.txt`:** Merged both dependency sets cleanly; kept Web Lead pinned backend packages (`fastapi==0.168.3`, `pydantic==2.14.4`, `uvicorn==0.58.0`, `openpyxl==3.1.5`, `httpx2==2.18.1`) alongside AI solver dependencies (`ortools`, `pandas`, `numpy`, `scikit-learn`, `lightgbm`, `pytest`).

### Post-Merge Integration (`55d24c4`)
- **`src/engine.py`:** Connected AI-APS v2.1 solver to `run_daily_reschedule(dataset, request) -> RescheduleResult` strictly in-memory (ADR 0003 compliant, zero disk reads), returning 4 `PlanOption`s (`option_b` recommended, `option_a`, `option_c`, `sap_baseline` with `is_baseline=True`) and plain-text explanations.
- **`tests/test_api.py`:** Isolated `test_unimplemented_engine_answers_not_implemented` with an `EngineNotConnected` mock dependency override.
- **`tests/test_engine_adapter_e2e.py`:** Added multi-day (`Day 0`, `Day 5`, `Day 7`, `Day 83`) and live FastAPI `/api/scenarios/example/reschedule` E2E tests.
- **`DEVLOGS.md`:** Logged unified `main` merge and engine connection.

### Verification Summary (`main`)
- **Web App & Engine Contract tests (`test_inputs.py`, `test_api.py`, `test_openapi_snapshot.py`, `test_engine_contract.py`):** 70 passed, 0 skipped.
- **Multi-day & Live FastAPI E2E tests (`test_engine_adapter_e2e.py`):** 5 passed (`<= 15s` per call).
- **AI System core tests (7 test files):** 33 passed.
- **Total:** **108 passed, 0 skipped, 0 failed**.
