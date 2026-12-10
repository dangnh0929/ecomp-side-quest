# Individual Workstream Plan — Member 3: AI System Lead

> **Parent Master Plan:** [`docs/PLANNING.md`](../PLANNING.md)  
> **Self-Editing Notice:** *This file belongs exclusively to the **AI System Lead**. You may freely edit solver formulations, objective weights, heuristic accelerations, and personal milestones in this document without affecting your teammates' plan files.*

---

## 1. Owner Profile & Working Preferences *(Editable by Member 3)*
- **Owner Name:** `[Fill in Name]`
- **Git Branch Convention:** `feat/ai-*` (e.g., `feat/ai-cost-objective`, `feat/ai-negotiation-weights`)
- **Owned Directories & Files:**
  - `src/solver/cpsat_rescheduler.py` & `src/solver/baselines.py`
  - `src/kpi/evaluator.py` & `src/explain/trade_off_narrator.py`
  - `src/ml/delay_predictor.py` *(optional auxiliary arrival-risk buffer estimator)*
  - `tests/test_feasibility.py` & `docs/theory_v0.1.md` (upgrading to `v2.0`)
- **Core Tech Stack:** Python, Google OR-Tools (`cp_model`), `scikit-learn` / `lightgbm`, `pytest`

---

## 2. Role Mission (Aligned with Dec 10 Team Discussion)

Evolve the `MVP v0.1` engine into a fast, financially grounded **Daily Cost-Minimizing Production Rescheduling & Negotiation AI Engine**:
1. **Explicit Monetary Loss/Cost Minimization under Material Delays:**
   - Receive exogenous material delay notifications from upstream departments (`reported_delay_days`, `delay_reason`). When prioritized **Client A** lacks material, automatically delay/extend Client A's assembly and promote material-ready orders (e.g., **Client B**) to minimize total inevitable financial loss:
     $$\min \; \text{TotalChangeoverCost} + \text{WeightedContractPenalty} + \text{WIPHoldingCost} + \text{StabilityPenalty}$$
   - Incorporate explicit **model/size switching costs** (e.g., **~17,000** cost units when switching a line from **65-inch to 55-inch** TVs due to equipment, material, and staff reconfiguration, alongside `changeover_loss_units`).
2. **Pre-Delivery Testing & Customs Lead-Time Enforcement:**
   - Enforce client-specific pre-shipment buffers (`testing_lead_days`, e.g., **7-day random quality testing**, plus `customs_lead_days`) by shifting each order's effective assembly completion deadline:
     $$D^{\text{eff}}_o = \text{due\_day}_o - \left(\text{testing\_lead\_days}_o + \text{customs\_lead\_days}_o\right)$$
3. **Interactive Deadline Negotiation & Priority Weighting Mechanism:**
   - Support dynamic per-order `priority_weight` overrides and `deadline_extension` evaluation:
     - Quantify the **exact cost saved** if Sales negotiates a $k$-day deadline extension with an urgent client (e.g., Client B) to avoid expensive line switches.
     - Conversely, if the client refuses to extend (or if a smaller client like Client C carries a severe imminent contractual penalty), allow boosting that order's weight / locking its deadline so the solver prioritizes it immediately.
4. **Realistic Legacy SAP Baseline & Deterministic Trade-Off Narrator:**
   - Implement a **Legacy SAP Static Baseline (`SAP_EDD_Volume`)** that mimics how current SAP schedules orders (sorting strictly by delivery deadline first, then breaking ties by largest client order volume without optimizing line changeover costs or dynamic material readiness).
   - Keep `trade_off_narrator.py` 100% deterministic and offline-safe (zero LLM hallucination of costs or quantities).

---

## 3. Cross-Team Interface Contract *(Keep Synced with Teammates)*

- **Inputs Consumed from Member 1 (Data Lead):**
  - v2.0 CSV tables (`orders.csv` with `testing_lead_days, customs_lead_days, is_deadline_negotiable`; `lines.csv` with `changeover_cost ~ 17000`; `po_arrivals.csv` with `reported_delay_days, delay_reason`; `items.csv` & `bom.csv`).
- **Python Service API Exposed to Member 2 (Frontend / Backend Lead):**
  - Clean entry point `run_daily_reschedule(...)` returning structured Python dicts / dataclasses easily serializable to JSON (`schedules`, `cost_summary`, `order_status`, `tradeoff_options`, `sap_baseline_comparison`, `explanation_text`).
  - **Strict Performance Guarantee:** Interactive Web App rescheduling calls MUST return in **`<= 10–15 seconds`** (use lot-scaling or rolling tactical window aggregation when daily factory order volume exceeds 100,000 units/month!).

---

## 4. Editable Sprint Backlog (`2026-12-10` → `2026-12-31`)

### Phase 1: Formulation v2.0 & Service Signature Lock (`Dec 10 – Dec 13`)
- [ ] Update `docs/theory_v0.1.md` (or add v2.0 section) incorporating effective assembly due dates ($D^{\text{eff}}_o$), explicit `17,000` switching cost, exogenous delay feeds, and negotiation weight multipliers.
- [ ] Lock the `run_daily_reschedule(...)` input/output dictionary schema with Member 2 so Frontend/Backend development can proceed immediately without waiting.
- [ ] Design **Lot-Scaling / Batching Strategy** for high-volume orders (e.g., modeling 60,000-unit orders in standard production lots of 100 or 500 TVs) so CP-SAT solves >100k-unit monthly plans in `< 5 seconds` with zero precision loss.

### Phase 2: Solver v2.0, SAP Baseline & Negotiation Evaluator (`Dec 14 – Dec 19`)
- [ ] Upgrade `src/solver/cpsat_rescheduler.py` & `src/kpi/evaluator.py`:
  - Compute explicit monetary `changeover_cost_total` (`~17,000` per model/size switch) + `late_penalty_cost_total`.
  - Enforce `effective_due_day = max(0, due_day - testing_lead_days - customs_lead_days)`.
  - Support per-order `weight_overrides` and `deadline_extensions` passed from Member 2's UI.
- [ ] Build the **Negotiation Recommender Helper**: For urgent orders causing high switching costs, compute marginal cost savings of a `+1` to `+3` day deadline extension to guide client negotiation.
- [ ] Implement **`run_sap_static_baseline`** in `src/solver/baselines.py` (mimicking legacy SAP deadline + big-client volume sorting) alongside `FCFS`.
- [ ] Upgrade `src/explain/trade_off_narrator.py` and `tests/test_feasibility.py` (ensuring 100% pass rate via `pytest`).

### Phase 3: Experimental Benchmarks & Report Writing (`Dec 20 – Dec 25`)
- [ ] Run comprehensive experiments across Member 1's daily disruption scenarios comparing **AI Cost-Minimizing Rescheduler** vs. **Legacy SAP Static Scheduling** and **FCFS**.
- [ ] Draft **Chapter 2 (E-Business Technology & AI Dynamic Rescheduling Value — 3.0 pages)**.
- [ ] Draft **Chapter 3.3 (Mathematical Optimization, Changeover Cost & Negotiation Weighting Model — 3.5 pages)**.
- [ ] Draft **Chapter 4.2–4.3 (Disruption Case Analysis, Negotiation Trade-Offs & Financial Cost-Saving Results — 5.0 pages)**.

### Phase 4: Number Audit & Final QA (`Dec 26 – Dec 31`)
- [ ] Cross-check 100% of cost figures, changeover counts, and OTD percentages across solver logs, Web App UI screenshots, and the 30-page report manuscript.
- [ ] Prepare concise technical Q&A notes for future Finals defense (`2027-03-20`).

---

## 5. My Custom Adjustments, Sub-Tasks & Weekly Notes *(Free-Edit Zone)*

> *Use this space to test objective weights, track solver runtimes, refine mathematical constraints, or customize your personal sprint tasks.*

- **Solver Tuning & Formulation Notes:**
  - `[Add your own notes, objective weight experiments, or custom tasks here]`
- **Questions / Sync Items for Member 1 (Data) & Member 2 (Web):**
  - `[Add items to discuss at next team sync]`
