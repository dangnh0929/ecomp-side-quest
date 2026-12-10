# Master Project Plan (v2.0) — `ecomp2027` Web App & 3-Member Team Roadmap

> **Exclusive Target Competition:** **2027 E化系統創意應用競賽 (`ecomp2027`)** (`https://cerps.org.tw/zh-TW/article/seminar/ecomp2027`)  
> **Organizers:** Feng Chia University (逢甲大學) & Chinese Enterprise Resource Planning Society (CERPS, 中華企業資源規劃學會)  
> **Plan Revision Date:** **2026-12-10 (v2.0 — Post Team Alignment Discussion)** *(Kickoff v0.1 completed `2026-12-04`)*  
> **Preliminary Submission Deadline:** **2026-12-31** *(**21 days** remaining)*  
> **Preliminary Results Announcement:** Expected **2027-01-29**  
> **Final Round & In-Person Live Demo:** **2027-03-20 (Saturday)** at Feng Chia University, Taichung  

---

## 0. How This Modular Planning System Works (Self-Editable Team Plans)

To allow all **3 team members** to manage, customize, and update their own schedules, tech choices, and task breakdowns independently **without causing Git merge conflicts**, the project plan is split into **1 Shared Master Hub** + **3 Dedicated Member Plan Files**:

| Role / Workstream | Dedicated Self-Editable Plan File | Primary Code & Folder Ownership | Core Responsibility |
| :--- | :--- | :--- | :--- |
| **Shared Master Hub** *(All 3 Members)* | `docs/PLANNING.md` *(this file)* | Cross-team contracts & `report/` | Shared domain scope, frozen data/API contracts, integration dates, and 30-page report budget. |
| **Member 1: Data Lead** | [`docs/plans/PLAN_DATA.md`](./plans/PLAN_DATA.md) | `data/`, `src/data_gen/` | High-volume daily SAP-style synthetic data generation (>100k units/mo scale), public data calibration, validation & disclosure docs. |
| **Member 2: Frontend / Backend Lead** | [`docs/plans/PLAN_WEB_APP.md`](./plans/PLAN_WEB_APP.md) | `backend/` (or `src/api/`), `frontend/` (or `app.py`) | Full Web Application (UI/UX + REST API/state), daily SAP & delay import views, Gantt charts, cost cards & interactive deadline-negotiation console. |
| **Member 3: AI System Lead** | [`docs/plans/PLAN_AI_SYSTEM.md`](./plans/PLAN_AI_SYSTEM.md) | `src/solver/`, `src/ml/`, `src/kpi/`, `src/explain/`, `tests/` | Daily cost-minimizing dynamic rescheduling engine (changeover cost ~17,000, pre-delivery buffers, negotiation weight tuning), SAP baselines & explanations. |

> **Collaboration Rule:** Each member is free to edit, reorder, or expand their own file under `docs/plans/PLAN_*.md` at any time. Only modify `docs/PLANNING.md` when all 3 members agree to change a **shared interface contract (CSV columns / JSON API schema)** or a **hard competition milestone**.

---

## 1. Updated Problem Scope & Domain Refinements (From `docs/draft_conversation.md`)

Based on the team's `2026-12-10` factory workflow review (`docs/draft_conversation.md`), the v2.0 system incorporates six real-world operational mechanics from TV manufacturing:

1. **Overcoming Legacy SAP Scheduling Limitations (High-Volume Daily Cadence):**
   - In real TV plants handling **>100,000 units/month** (tier-1 clients ordering ~60,000–70,000 units vs. smaller clients ordering ~10,000–20,000 units), the Sales team imports confirmed orders into **SAP**.
   - **Pain Point:** Standard SAP scheduling statically sorts orders by **delivery deadline (Earliest Due Date)** and falls back to **client order volume** during conflicts. It fails to dynamically optimize **daily line capacities**, **mid-process (WIP) bottlenecks**, **line switching costs**, and **client-specific pre-delivery lead times** when raw materials arrive late.
   - **Cadence:** Our Web Application operates on a **Daily Rescheduling Cadence**, ingesting daily sales orders and daily material delay updates to produce an actionable daily line schedule and cost-impact report.
2. **Exogenous Material Delay Feed (Clear System Boundary):**
   - Our system **does not investigate root causes** of supplier delays. Upstream departments (Purchasing / Logistics / SAP MM) feed **material delay notifications and delay reasons** (carrier congestion, weather, geopolitical/customs policy) directly into the platform.
   - When prioritized **Client A** suffers a component delay (e.g., 2 days late) and cannot be assembled, the AI shifts/extends Client A's window and promotes a material-ready order (e.g., **Client B**) onto the line to avoid idle starvation while minimizing total financial loss. *(Note: The v0.1 `QuantileDelayPredictor` remains available as an optional risk-buffer estimator when exact delay length is uncertain.)*
3. **Client-Specific Pre-Delivery Buffers (7-Day Testing & Customs Clearance):**
   - Certain clients mandate **at least 7 days of random quality testing/inspection** prior to delivery, while specific domestic/bonded or export orders require **customs declaration** lead times.
   - Effective production completion deadline for order $o$:
     $$D^{\text{eff}}_o = \text{due\_day}_o - \left(\text{testing\_lead\_days}_o + \text{customs\_lead\_days}_o\right)$$
4. **Explicit Line Changeover / Switching Cost (`~17,000` per Model Switch):**
   - Switching a line between TV sizes/models (e.g., **65-inch → 55-inch**) requires equipment reconfiguration, material restaging, and staff reassignment—incurring both **transfer/changeover capacity lag** and an explicit switching cost of **~17,000** cost units per switch.
   - Because some financial loss is inevitable during supply disruptions, the AI solver explicitly **minimizes total disruption cost** (`Changeover Switching Cost + Contractual Late-Delivery Penalty Cost + WIP/Holding Cost`).
5. **Human-in-the-Loop Deadline Negotiation & Priority Weight Override:**
   - Smaller or mid-tier clients (e.g., Client B or C) may have imminent deadlines carrying **strict contractual penalties**, whereas running another client first saves substantial changeover cost.
   - The Web App enables planners to **evaluate deadline-extension negotiation savings** ("How much cost do we save if Client B extends their deadline by $k$ days?") and adjust **priority weights / strict-deadline locks** based on the client's response (if Client B refuses to extend, boosting their weight forces the AI to schedule Client B ahead of lower-urgency orders).
6. **Official `ecomp2027` Synthetic Data Compliance (`Checklist A2` Resolved!):**
   - Competition organizers (`elva@cerps.org.tw`) officially confirmed via email that **synthetic datasets are permitted**, provided that:
     1. The team **explicitly discloses** in the report and application that synthetic data is used.
     2. **Zero confidential company data or proprietary corporate patterns** are leaked—all synthetic generators must be built strictly from public open datasets and general industry engineering benchmarks.

---

## 2. System Architecture & 3-Member Integration Flow

```mermaid
flowchart LR
    subgraph DATA["Workstream 1: Data Pipeline (Member 1)"]
        SAP_IN["Daily SAP Order & WIP Feeds<br/>(>100k/mo scale, 60k-70k vs 10k-20k clients)"]
        DELAY_IN["Upstream Dept Material Delay Feed<br/>(Delay Days & Carrier/Weather/Customs Reason)"]
        MSTR["Master Tables: Lines (~17k switch cost),<br/>2-Stage Shared BOM, 7-Day Test & Customs Buffers"]
    end

    subgraph AI["Workstream 3: AI Optimization System (Member 3)"]
        SOLVER["Daily Cost-Minimizing CP-SAT Rescheduler<br/>Minimizes Switching + Penalty + Delay Loss"]
        NEG["Negotiation & Priority-Weight Evaluator<br/>(Extend Deadline Savings vs. Strict Contract Lock)"]
        BASE["Benchmarks & Deterministic Narrator<br/>(vs. Static SAP EDD+Volume & FCFS)"]
    end

    subgraph WEB["Workstream 2: Web Application — Frontend & Backend (Member 2)"]
        API["Backend API & Session State<br/>(FastAPI / Python Service Layer)"]
        UI["Interactive Web Frontend Dashboard<br/>- Daily SAP Order & Delay Console<br/>- Line Gantt & Cost Breakdown Cards<br/>- Client Negotiation & Weight Sliders"]
    end

    SAP_IN --> API
    DELAY_IN --> API
    MSTR --> API
    API <-->|"JSON / Python Service Contract"| SOLVER
    SOLVER <--> NEG
    SOLVER --> BASE
    BASE --> API
    API <--> UI
```

---

## 3. Frozen Cross-Team Interface Contracts (v2.0 Schema)

To ensure all 3 members can develop in parallel without breaking each other's code, the following **backward-compatible v2.0 table schemas** (`data/odm_tv_v1/` or `data/odm_tv_v2_daily/`) act as the shared contract:

### 3.1. Data Contract (Member 1 → Member 2 & Member 3)
All v0.1 columns remain supported so existing tests pass, extended with the v2.0 fields from `docs/draft_conversation.md`:

| Table | Existing Core Columns (v0.1) | New / Upgraded v2.0 Columns (Dec 10 Alignment) | Purpose |
| :--- | :--- | :--- | :--- |
| **`orders.csv`** | `order_id, customer_id, customer_tier, fg_id, qty, due_day, priority_weight, late_penalty_per_unit, min_fill_rate` | `order_date, testing_lead_days, customs_lead_days, is_deadline_negotiable, max_extension_days` | Captures high-volume daily SAP order imports, **7-day pre-delivery random testing**, **customs clearance lag**, and negotiation flexibility. |
| **`lines.csv`** | `line_id, stage, capacity_per_day, changeover_loss_units, daily_operating_cost` | `changeover_cost, supported_sizes` | Captures explicit **~17,000 switching cost** (e.g., 65" → 55" equipment/material/staff changeover) alongside capacity lag. |
| **`po_arrivals.csv`** *(Material Delay Feed)* | `po_id, item_id, supplier_id, planned_arrival_day, qty, shipping_mode, distance_km, port_congestion_idx` | `reported_delay_days, delay_reason, reported_by_dept` | Represents exogenous **material delay alerts** received directly from Purchasing/Logistics (`Carrier`, `Weather`, `Customs/Policy`, `None`). |
| **`items.csv` & `bom.csv`** | `item_id, name, type (RM|SF|FG), on_hand, yield_pct, transfer_lag, unit_holding_cost` + `parent_id, child_id, qty_per` | `size_inch` (on `FG`/`SF` items, e.g., `55`, `65`, `43`) | Tracks WIP (`SF`) and TV (`FG`) sizes for size-dependent changeover tracking and Shared-BOM component contention. |

### 3.2. Backend ↔ AI Engine Service Contract (Member 3 ↔ Member 2)
Member 3 exposes clean, stateless Python functions (in `src/solver/` & `src/kpi/`) that Member 2's Backend API (`FastAPI` or Streamlit controller) calls directly:
1. **`run_daily_reschedule(dataset, current_day, delay_overrides, weight_overrides, deadline_extensions) -> RescheduleResult`**
   - Returns:
     - `schedules`: Daily line-by-line production blocks (`line_id, day, item_id, order_id, start_qty, good_qty, is_changeover`).
     - `cost_summary`: `total_cost`, `changeover_cost_total`, `late_penalty_cost_total`, `holding_cost_total`, `cost_saved_vs_sap_static`.
     - `order_status`: Per-order `effective_assembly_due_day` (accounting for 7-day test + customs), `projected_completion_day`, `on_time_qty`, `shortfall_qty`, `contract_penalty`, and `negotiation_recommendation`.
     - `tradeoff_options`: `Option A (Strict Contract / VIP Priority)`, `Option B (Minimum Total Cost — Recommended)`, `Option C (Low-Changeover / Negotiation-Assisted)`.
     - `sap_baseline_comparison`: Side-by-side KPI comparison against **Legacy SAP Static Rule (Deadline + Order Volume)** and **FCFS**.
     - `explanation_text`: Deterministic bullet-point summary explaining *which orders were swapped, why, and how much cost was saved*.

---

## 4. Alignment with `ecomp2027` Scoring Criteria

| Official Criterion | Prelim | Finals | How Our 3-Member Web App Maximizes Points |
| :--- | :---: | :---: | :--- |
| **企業 e 化價值實踐**<br>*(Practical E-Business Value)* | **30%** | **25%** | Directly addresses a real **SAP production planning bottleneck** in >100k-unit/month TV plants (7-day QC testing, customs buffers, ~17,000 switching cost, client deadline negotiation). Quantifies financial cost savings vs. legacy SAP scheduling. |
| **創意應用**<br>*(Creative Application)* | **30%** | **25%** | Combines **AI Cost-Minimizing Two-Stage CP-SAT Rescheduling** with an interactive **Human-in-the-Loop Client Negotiation & Weight-Tuning Engine** and deterministic natural-language decision explanations. |
| **書面資料 / 個案文件完整性**<br>*(Document & Case Completeness)* | **30%** | **25%** | Full-scale daily synthetic dataset transparently disclosed per CERPS guidelines, SAP As-Is vs. AI-APS To-Be process diagrams, full Web App architecture, and rigorous baseline cost comparisons. |
| **投稿格式符合規範**<br>*(Formatting Compliance)* | **10%** | — | Strictly **≤ 30 A4 pages**, 2 cm margins, *標楷體* + *Times New Roman* 12 pt, 1.15 spacing, **APA 7th ed.**, identical `.docx` + `.pdf` named `隊伍名稱_作品名稱`. |
| **簡報或演示表達能力**<br>*(Presentation & Live Demo)* | — | **25%** | Polished Web Application demonstrating a live daily crisis: *"Client A's 65-inch material delayed 2 days → AI promotes Client B, evaluates ~17,000 changeover vs. Client C penalty, tests deadline negotiation slider in real time."* |

---

## 5. Master Timeline & Shared Milestones (`2026-12-10` → `2027-03-20`)

> **Completed Foundation (`2026-12-04` – `2026-12-10`):**
> - `[x]` `MVP v0.1` Python engine (`src/`), `docs/theory_v0.1.md`, unit tests (`tests/test_feasibility.py`), and initial Streamlit prototype (`app.py`).
> - `[x]` **3-Member Team Roster Formed** (Data Lead, Frontend/Backend Lead, AI System Lead — satisfies 3–6 student rule).
> - `[x]` **Official Organizer Reply Received (`elva@cerps.org.tw`)**: Synthetic data officially approved with explicit disclosure and zero confidential leakage.
> - `[x]` **Domain Workflow Finalized (`2026-12-10`)**: SAP pain points, daily cadence, >100k/mo scale, 7-day testing/customs buffers, ~17,000 changeover cost, and negotiation weighting locked (`docs/draft_conversation.md`).

| Sprint / Phase | Dates | Shared Integration Milestone | Member 1 (Data) | Member 2 (Web App: FE/BE) | Member 3 (AI System) |
| :--- | :---: | :--- | :--- | :--- | :--- |
| **Phase 1: Schema v2 & Architecture Lock** | **Dec 10 – Dec 13** *(4 days)* | Freeze v2.0 CSV columns & Backend↔AI JSON payload; download official CERPS Word template | Design v2.0 daily high-volume generator (>100k/mo scale, 7-day test/customs, ~17k changeover, dept delays) | Scaffold Web App stack (Backend API + Frontend UI shell) & define API endpoints with mock/v0.1 data | Upgrade CP-SAT objective to explicit monetary cost minimization (~17k switch + penalty) & effective due dates |
| **Phase 2: Core Build & Integration** | **Dec 14 – Dec 19** *(6 days)* | End-to-end integration of v2.0 Data + AI Engine + Web App UI | Generate realistic 30-day daily benchmark suite + disruption scenarios & Data Provenance tables | Connect Backend to real AI solver; build Gantt timeline, Cost Cards & Interactive Negotiation / Weight Sliders | Implement `Legacy SAP (Deadline+Volume)` baseline, Negotiation What-If evaluator & updated tests/narrator |
| **Phase 3: Experiments & 30-Page Report Draft** | **Dec 20 – Dec 25** *(6 days)* | Freeze all experimental numbers, high-res Web App screenshots & complete full 30-page draft | Run data quality stats & write **Ch. 1 (SAP Context)** + **Ch. 3.4 (Synthetic Data Disclosure & Calibration)** | Capture polished UI walkthrough screenshots & write **Ch. 3.1–3.2 (Web/ERP Architecture)** + **Ch. 4.1 (UI Demo)** | Run full cost-saving benchmarks vs. SAP Static & write **Ch. 2**, **Ch. 3.3 (AI Formulation)** & **Ch. 4.2–4.3 (Results)** |
| **Phase 4: Formatting, QA & Submission** | **Dec 26 – Dec 31** *(6 days)* | Strict ≤ 30-page formatting audit, backup demo video & early Ragic upload (Dec 29–30) | Cross-check data disclosure compliance & APA 7 citations | Deploy/package reproducible local/cloud demo & record 4–5 min backup video | Verify 100% number consistency across UI, tables, and report text; co-review final `.docx` + `.pdf` |
| **Phase 5: Finals Live Demo Prep** | **Jan 29 – Mar 20, 2027** | In-person pitch & live Web App demo at Feng Chia University (`2027-03-20`) | Present SAP business problem & realistic data scale | Drive live interactive Web App demo on stage | Present AI optimization mechanics & handle technical Q&A |

---

## 6. 30-Page `ecomp2027` Report Budget & Co-Writing Split

> **Strict Competition Formatting:** Max **30 A4 pages total** (including cover, abstract, TOC, figures, tables, references), 2 cm margins, Chinese *標楷體* + English *Times New Roman* 12 pt, 1.15 line spacing, **APA 7th Edition**, identical `隊伍名稱_作品名稱.docx` and `.pdf`.

| Section / Chapter | Key Contents | Page Budget | Lead Author | Support |
| :--- | :--- | :---: | :---: | :---: |
| **Cover, Abstract & TOC** | Team info, executive summary of SAP pain points, AI Web App & cost savings (≤ 1 p), TOC. | **3 pp.** *(1–3)* | All (Team Lead) | All |
| **Ch. 1. Industry Context & SAP Pain Points (緒論)** | High-volume TV plant reality (>100k units/mo); why static SAP deadline/volume sorting fails under material delays, 7-day testing, customs & 65"→55" switching costs. | **3 pp.** *(4–6)* | **Member 1 (Data)** | Member 3 |
| **Ch. 2. E-Business Tech & AI Rescheduling Value (相關技術與創新價值)** | Legacy ERP/SAP MRP vs. AI Dynamic Cost-Minimizing Rescheduling; human-in-the-loop client deadline negotiation positioning. | **3 pp.** *(7–9)* | **Member 3 (AI)** | Member 2 |
| **Ch. 3. Web System Architecture, Data & AI Design (系統分析與架構設計)** | - *3.1–3.2:* SAP As-Is vs. To-Be daily workflow, Full-Stack Web App (FE/BE) architecture & API/ERD (3.5 pp)<br>- *3.3:* AI Cost-Minimization formulation (~17k changeover, 7-day test/customs lag, negotiation weights) (3.5 pp)<br>- *3.4:* Synthetic dataset design (>100k/mo scale), public data calibration & **official synthetic data disclosure** (2.0 pp) | **9 pp.** *(10–18)* | **Co-authored:**<br>M2 (3.1–3.2)<br>M3 (3.3)<br>M1 (3.4) | All |
| **Ch. 4. Web App Walkthrough & Cost-Saving Evaluation (系統實作展示與企業價值評估)** | - *4.1:* Daily Web App UI walkthrough (SAP order/delay feed, Gantt chart, Client Negotiation & Weight Override console) (4.0 pp)<br>- *4.2–4.3:* Case study (Client A delayed → promote Client B vs. Client C contract penalty) & quantitative cost savings vs. Static SAP Baseline (5.0 pp) | **9 pp.** *(19–27)* | **Co-authored:**<br>M2 (4.1)<br>M3 (4.2–4.3) | Member 1 |
| **Ch. 5. Conclusion, SAP Integration Roadmap & References (結論與參考文獻)** | Practical enterprise deployment roadmap (1.5 pp); **APA 7th Edition** references (1.5 pp). | **3 pp.** *(28–30)* | All | All |
| **TOTAL** | **Hard Competition Ceiling** | **30 / 30 pp.** | — | — |

---

## 7. Shared Master Checklist (Cross-Team Gatekeepers)

- [x] **M1.** Confirm 3-member student team structure (Data, Frontend/Backend, AI System). *(Done `2026-12-10`)*
- [x] **M2.** Obtain organizer confirmation on synthetic dataset usage & disclosure rules (`elva@cerps.org.tw`). *(Done `2026-12-10`)*
- [ ] **M3.** Download official `ecomp2027` Word submission template (`投稿範本`) and confirm report language (English vs. Traditional Chinese) & 100% in-person attendance on `2027-03-20`.
- [ ] **M4.** Freeze v2.0 CSV & JSON API contract across all 3 branches (`2026-12-13`).
- [ ] **M5.** Complete end-to-end Web App + Daily Synthetic Data + Cost-Minimizing AI integration (`2026-12-19`).
- [ ] **M6.** Complete full 30-page report draft with explicit synthetic data disclosure (`2026-12-25`).
- [ ] **M7.** Record 4–5 min backup demo video and submit identical `.docx` + `.pdf` on Ragic (`2026-12-29 / 12-30`).
