# Windows Toolchain

Problems found on the Web Lead's Windows 11 machine on 2026-12-18, and how we work around them.

## Blocked tools

Smart App Control, a Windows security feature, blocks some unsigned native Node add-ons.

- Blocked: rolldown (used by Vite 8), oxlint, and the native build of Rollup.

- Allowed: esbuild, the Tailwind engine, and lightningcss.

Fix: we use Vite 7, the WebAssembly build of Rollup, and ESLint in place of oxlint. The Rollup swap is in the `overrides` field of `frontend/package.json`.

## TypeScript 7

TypeScript 7 has no JavaScript compiler API, and openapi-typescript needs it. So TypeScript stays at 5.9.

## Drive letter case

VS Code opens the folder with a lowercase `c:` drive letter. Vitest then loads itself twice, once per spelling, and every test fails.

Fix: `frontend/scripts/vitest.mjs` switches to the proper path before it starts Vitest.

## localhost

Vite listens on `localhost`, which Windows maps to the IPv6 address. So open `localhost:5173`, not `127.0.0.1:5173`.

The backend listens on `127.0.0.1:8000`, and the Vite proxy sends API calls there.

## Line endings

Git on this machine turns line endings into Windows style on checkout. That broke the API type check on a fresh copy, because it compares bytes.

Fix: `.gitattributes` forces Unix line endings.

## Other notes

- The esbuild install script is turned off in `frontend/package.json`. esbuild works without it.

- The agent guard hook runs by a relative path. An agent must never `cd` in Bash, and should use full paths.

- OR-Tools, LightGBM, scikit-learn, and pandas all install on Python 3.14.

- On 2026-12-19 Smart App Control blocked the OR-Tools DLL from loading on this machine (WinError 4551). So tests/test_feasibility.py cannot run here. It is a machine block, not a code bug.

- On 2026-12-23 OR-Tools 9.15 loaded fine on this machine, but Smart App Control blocked scikit-learn 1.10.0. The engine imports it, so the backend could not start. Fix: `.venv/Scripts/python.exe -m pip install scikit-learn==1.9.1`.
