# Individual Workstream Plan — Member 2: Frontend / Backend Lead (Web App)

> **Parent Master Plan:** [`docs/PLANNING.md`](../PLANNING.md)  
> **Self-Editing Notice:** *This file belongs exclusively to the **Frontend / Backend Lead**. You may freely choose your preferred web stack, adjust UI/UX layouts, and edit your tasks and timeline in this document without affecting your teammates' plan files.*

---

## 1. Owner Profile & Tech Stack Preferences *(Editable by Member 2)*
- **Owner Name:** `[Fill in Name]`
- **Git Branch Convention:** `feat/web-*` (e.g., `feat/web-backend-api`, `feat/web-negotiation-ui`)
- **Owned Directories & Files:**
  - `backend/` (or `src/api/`) — Backend API & data/session orchestration
  - `frontend/` (or upgraded multi-page `app.py`) — Interactive Web User Interface
- **Flexible Architecture Choice *(Pick & Edit Your Preferred Option)*:**
  - **Option A (Modern Full-Stack Web App — Recommended):** **FastAPI (Python)** backend calling `src/solver/` directly + **React / Next.js (Vite + Tailwind CSS + Plotly/Recharts)** frontend *(keep `app.py` Streamlit v0.1 intact as an emergency backup)*.
  - **Option B (Unified Python Web App):** Modular **FastAPI + Jinja/HTMX** or customized **Multi-Page Streamlit / Reflex** web application with custom CSS theme.
  - **Selected Stack:** `[Edit here: e.g., FastAPI + React/Vite]`

---

## 2. Role Mission (Aligned with Dec 10 Team Discussion)

Build an intuitive, enterprise-grade **SAP Companion Web Application** for TV factory production planners operating on a **Daily Cadence**:
1. **Daily SAP Order & Material Delay Intake Console:**
   - Display incoming daily sales orders imported from SAP (highlighting high-volume >100k/mo scale, client tiers, **7-day pre-shipment testing**, and **customs clearance** lead times).
   - Allow planners (or upstream Purchasing/Logistics feeds) to input/trigger **raw material delay notifications** (e.g., *"Client A's material delayed by 2 days due to carrier/weather"*).
2. **Visual Production Replanning & Cost Comparison Workspace:**
   - Visualize **Before vs. After (SAP Static Schedule vs. AI Cost-Minimized Schedule)** on interactive daily line Gantt timelines (clearly flagging **65-inch → 55-inch model changeovers** and their **~17,000 switching cost**).
   - Present executive **Financial Cost & Loss Cards**: `Total Cost`, `Changeover Switching Cost`, `Contractual Late-Penalty Cost`, and `Net Cost Saved vs. Legacy SAP`.
3. **Interactive Client Deadline Negotiation & Weight-Override Console:**
   - Allow planners to test *"What if we negotiate with Client B to extend their deadline by $k$ days?"* vs. *"Client B refused—lock deadline / boost Client B's priority weight"* and trigger instant (< 10s) AI recalculation.
4. **Synthetic Data Disclosure Banner:**
   - Include a clean footer/about badge explicitly stating that the demo operates on a **publicly calibrated synthetic TV ODM dataset** (per `ecomp2027` rules).

---

## 3. Cross-Team Interface Contract *(Keep Synced with Teammates)*

- **Inputs Consumed from Member 1 (Data Lead):**
  - Canonical CSV tables in `data/odm_tv_v1/` (or `data/odm_tv_v2_daily/`) + pre-configured showcase scenarios (`Scenario A/B/C`).
- **Service Contract with Member 3 (AI System Lead):**
  - Your Backend wraps Member 3's Python function `run_daily_reschedule(...)` via REST endpoints, for example:
    - `GET /api/dashboard/daily-summary` → Daily orders, line utilization, active material delay alerts.
    - `POST /api/reschedule` → Accepts `{ current_day, delay_overrides, weight_overrides, deadline_extensions }` and returns `{ schedules, cost_summary, order_status, tradeoff_options, sap_baseline_comparison, explanation_text }`.
    - `POST /api/scenarios/load` → Resets state to one of Member 1's pre-built demo scenarios for smooth 1-click stage presentation.

---

## 4. Editable Sprint Backlog (`2026-12-10` → `2026-12-31`)

### Phase 1: Web Stack Scaffolding & API Contract (`Dec 10 – Dec 13`)
- [ ] Review existing `app.py` (`MVP v0.1`) to reuse data-loading patterns and chart ideas.
- [ ] Lock Backend ↔ AI JSON payload structure with Member 3 and CSV column names with Member 1.
- [ ] Scaffold Backend API (`FastAPI` or Python controller) and Frontend layout shell with navigation for 4 core views:
  1. **Daily SAP Orders & Material Delay Feed**
  2. **AI Dynamic Rescheduling & Line Gantt Board**
  3. **Client Negotiation & Priority Weight Simulator**
  4. **SAP Baseline vs. AI Cost-Saving Analytics Report**

### Phase 2: Full UI/UX Implementation & Solver Integration (`Dec 14 – Dec 19`)
- [ ] Wire Backend endpoints directly to Member 3's upgraded v2.0 CP-SAT rescheduler and Member 1's v2.0 daily dataset.
- [ ] Build the **Interactive Line Gantt Timeline** showing model switches (e.g., 65" → 55" changeover markers), effective assembly deadlines (delivery date minus 7-day testing & customs buffer), and delayed-material lockouts.
- [ ] Build the **Client Negotiation & Priority Weight Drawer/Panel**:
  - Toggle `Extend Deadline (+days)` or adjust `Priority Weight Slider` per client order.
  - Show immediate cost delta (`Changeover Cost` vs. `Contract Penalty`) and AI recommendation text.
- [ ] Add 1-click **"Load Live Demo Crisis"** preset buttons so the `2027-03-20` Finals live demo is effortless and error-proof.

### Phase 3: UI Polish, Screenshots & Report Writing (`Dec 20 – Dec 25`)
- [ ] Polish visual hierarchy, color palette, loading indicators, and error handling; ensure one-command startup (`README.md`).
- [ ] Capture high-resolution annotated Web App screenshots for every step of the user journey.
- [ ] Draft **Chapter 3.1–3.2 (As-Is SAP vs. To-Be AI Workflow, Full-Stack Web Architecture & API/ERD — 3.5 pages)**.
- [ ] Draft **Chapter 4.1 (System Implementation & Interactive Web App Walkthrough — 4.0 pages)**.

### Phase 4: Demo Packaging, Backup Video & QA (`Dec 26 – Dec 31`)
- [ ] Record a crisp **4–5 minute Backup Demo Video** walking through the daily SAP import → Client A material delay → AI cost-minimizing swap → Client B deadline negotiation flow.
- [ ] Verify startup instructions on Windows (remembering `conda deactivate` before `.venv` per `AGENTS.md`) so any teammate can run the full web app locally.

---

## 5. My Custom Adjustments, Sub-Tasks & Weekly Notes *(Free-Edit Zone)*

> *Use this space to sketch wireframes, list API routes, customize your frontend components, or adjust your personal milestones.*

- **UI/UX & Stack Notes:**
  - `[Add your own notes, component checklist, or custom tasks here]`
- **Questions / Sync Items for Member 1 (Data) & Member 3 (AI):**
  - `[Add items to discuss at next team sync]`
