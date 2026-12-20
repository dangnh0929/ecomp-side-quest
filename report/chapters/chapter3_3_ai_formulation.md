<!--
  ecomp2027 Manuscript Section Draft — Owned by AI System Lead (Member 3)
  Target Pages: 3.5 A4 pages inside Chapter 3 (pp. 10–18; 2 cm margins; Times New Roman / 標楷體 12 pt; 1.15 spacing; APA 7th ed.)
  Cross-Team Alignment: Verified against Member 2's Ch. 3.1–3.2 API/Web Architecture (ADR 0001–0003, src/contract/reschedule.py, src/engine.py)
                        and Member 1's Ch. 3.4 Official 4-Workbook Schema (data_2/input_context, input_orders, input_production, input_materials).
  Data Compliance: All metrics cited herein derive from frozen publicly calibrated synthetic datasets (report/tables/HEADLINE_RESULTS.md).
-->

## 3.3 AI Optimization & Negotiation Formulation (AI 成本最佳化排程與交期協商數學模型)

Building directly upon the full-stack FastAPI/React web architecture (Section 3.1–3.2) and the two-tier four-workbook ERP data contract (Section 3.4), this section formulates the core **AI-APS Optimization and Negotiation Engine** (`src/solver/cpsat_rescheduler.py`, `src/solver/negotiation.py`, and `src/engine.py`). To keep all numerical decisions auditable for enterprise deployment, **100% of schedules, shared-BOM material balances, changeover costs, and negotiation savings are computed strictly by Google OR-Tools CP-SAT and the deterministic KPI evaluator**—never by a probabilistic Large Language Model (LLM).

---

### 3.3.1 Daily Rescheduling Horizon & Pre-Delivery Lead-Time Shift (每日滾動重排視窗與交前緩衝移位)

#### Strict Causal Daily Cutoff & Rolling Horizon Partitioning
Let the tactical planning horizon span $H$ discrete days $D = \{0, 1, \dots, H - 1\}$ anchored at `input_orders.xlsx -> cau_hinh.planning_start_date` (e.g., $H = 84$ days in `data_2/`). Whenever a planner runs daily rescheduling on epoch $t_0 \in D$, Member 2's FastAPI backend applies a **strict causal information boundary** (`Dataset.known_on(current_day)`, ADR 0003) before invoking the solver: only firm orders with `order_day` $\le t_0$, their child rows in `shipments`, and Purchasing/Logistics ETA updates in `input_materials.xlsx -> material_plan_updates` with `update_day` $\le t_0$ are visible to the engine. Future orders or unreported delays are structurally inaccessible, preventing look-ahead bias during both live operation and 30-day rolling benchmarks.

At epoch $t_0$, the horizon divides into two non-overlapping windows:
1. **Frozen MES Execution Window ($D_{\text{frozen}} = \{0, \dots, t_0 - 1\}$):** Work orders already released to shop-floor MES prior to $t_0$ remain locked to the active baseline schedule ($x_{i, l, d} = x^{\text{base}}_{i, l, d}$), falling back to an upper bound ($x_{i, l, d} \le x^{\text{base}}_{i, l, d}$) with a high guard penalty only if an unrecorded retroactive shortage invalidates exact equality.
2. **Active Rescheduling Window ($D_{\text{active}} = \{t_0, \dots, H - 1\}$):** Stage-1 (`SF`) and Stage-2 (`FG`) production lots, campaign sequences, and shared-BOM allocations are re-optimized jointly while penalizing schedule nervousness relative to $x^{\text{base}}_{i, l, d}$.

For each active open Purchase Order $p \in P$ (`input_materials.xlsx -> material_plan`, excluding received/closed/cancelled POs), confirmed exogenous delay offsets $\delta^{\text{rep}}_p(t_0)$ from `material_plan_updates` and interactive planner shocks $\xi_p$ (`DelayOverride`) determine the effective material availability day:

$$d^{\text{eff}}_{p, q}(t_0) = \begin{cases} d^{\text{plan}}_p, & \text{if } d^{\text{plan}}_p < t_0,\; \xi_p = 0,\; u_p(t_0) = 0, \\[3pt] \max\!\big(t_0,\; d^{\text{plan}}_p + \delta^{\text{rep}}_p(t_0) + (1 - u_p(t_0))\lceil \hat{\Delta}_{p, q} \rceil + \xi_p\big), & \text{otherwise,} \end{cases}$$

where $u_p(t_0) \in \{0, 1\}$ flags whether Purchasing/Logistics has already confirmed an exact revised ETA—gating any optional auxiliary ML quantile buffer $\lceil \hat{\Delta}_{p, q} \rceil$ ($P_{50}/P_{80}/P_{90}$) so confirmed delays are never double-counted.

```mermaid
flowchart LR
    subgraph FROZEN["Frozen MES Window [0 .. t0 - 1]"]
        F1["Executed Work Orders<br/>Locked: x = x_base"]
    end

    subgraph ACTIVE["Active Rescheduling Window [t0 .. H - 1]"]
        T0["Daily Trigger t0<br/>(update_day <= t0,<br/>order_day <= t0)"]
        SF["Stage 1: SF Lines<br/>(SMT / Panel Mod)<br/>yield_pct & transfer_lag"]
        FG["Stage 2: FG Lines<br/>(Final TV Assembly)<br/>~$17k Switch Optimization"]
        BUF["Mandatory Pre-Delivery Buffer<br/>7-Day Random QC Testing<br/>+ Customs Clearance"]
        ETD["Contractual ETD<br/>(etd_day + ext_days)<br/>Full Shipment (partial = 0)"]
    end

    F1 -->|"Persistent Setup State"| T0
    T0 -->|"Shared-BOM RM Supply"| SF
    SF -->|"Lagged Good SF Output"| FG
    FG -->|"Completed by D_eff_s (ready_by_day)"| BUF
    BUF -->|"Vessel Departure"| ETD
```

**Figure 3.X.** *Daily Rolling Rescheduling Horizon, Causal Cutoff ($t_0$), Two-Stage `SF` $\to$ `FG` Flow, and Pre-Delivery QC/Customs Buffer Shift.*

#### Pre-Delivery QC Testing & Customs Lead-Time Shift
Unlike legacy SAP plans that sequence orders against raw vessel departure dates (`etd_day`), ODM TV accounts in `input_context.xlsx -> customers` enforce mandatory pre-shipment random quality testing ($\tau^{\text{test}}_s$, e.g., 7 days for tier-1 export accounts) and customs declaration clearance ($\tau^{\text{cust}}_s$). Accordingly, the solver shifts every canonical shipment $s \in S$ (`input_orders.xlsx -> shipments`) backward to its **effective assembly completion deadline**:

$$D^{\text{eff}}_s = \max\Big(0,\; \text{etd}_s - \big(\tau^{\text{test}}_s + \tau^{\text{cust}}_s\big) + \Delta^{\text{ext}}_s\Big) \qquad \forall s \in S$$

where $\Delta^{\text{ext}}_s$ denotes any client-approved deadline extension (aligned 1-to-1 with `shipments.ready_by_day + extra_days`). Both raw `etd_day` and effective `ready_by_day` ($D^{\text{eff}}_s$) are returned to Member 2's Gantt board (`#/schedule`) so planners visually verify buffer compliance.

---

### 3.3.2 Cost-Minimizing Two-Stage CP-SAT & Lot-Scaling Model (成本極小化兩階段 CP-SAT 與批次縮放數學模型)

#### Compact Model Notation Aligned with the Official 4-Workbook Schema
To maintain notation clarity while avoiding collision with the integer lot-scaling factor $L$, Table 3.X maps every model symbol directly to Member 1's four official Excel workbooks (`data_2/*.xlsx`).

**Table 3.X.** *Core Mathematical Notation and Direct Mapping to Official `data_2/*.xlsx` Schema Tables.*

| Symbol | Domain / Type | Meaning & Official Workbook / Sheet Source |
| :--- | :--- | :--- |
| $I_{\text{RM}}, I_{\text{SF}}, I_{\text{FG}}$ | Disjoint item sets | Raw materials (`materials`), Stage-1 subassemblies (`sf_items`), Finished TVs (`fg_items`); $I_{\text{prod}} = I_{\text{SF}} \cup I_{\text{FG}}$. |
| $\mathcal{L}, W_l$ | Lines & workdays | Stage-1/Stage-2 lines (`lines`) and active workdays $W_l = \{d \in D : A_{l,d} > 0\}$ from `input_production.line_calendar`. |
| $S, S_c, S^{(f)}$ | Shipments | Canonical delivery shipments (`input_orders.shipments`) grouped by customer tier $c \in \{\text{VIP}, \text{STD}, \text{ECO}\}$ and SKU $f$. |
| $A_{l, d}, t^{\text{unit}}_i, t^{\text{chg}}_l$ | Seconds ($\mathbb{Z}_{\ge 0}$) | Daily line `available_sec`, item `sec_per_unit`, and intra-day changeover downtime $60 \cdot \text{changeover\_min}_l$. |
| $\eta_i, \tau_k, \text{BOM}_{p, k}$ | Yield, lag, recipe | Integer `yield_pct` $\in [1, 100]$, `transfer_lag_days`, and `qty_per` from `input_context.bom`. |
| $C^{\text{chg}}_l, \pi^{\text{day}}_s, h_k$ | USD parameters | Configurable economic switch cost (`~$17,000`/switch via `cost_parameters`), daily SLA penalty `penalty_usd_unit_day`, and holding cost `holding_usd_day`. |
| $L, x^{\text{lot}}_{i, l, d}, y_{i, l, d}$ | Lot factor & vars | Auto lot-scaling factor $L \in \mathbb{Z}_{>0}$, integer lot starts ($x_{i,l,d} = L x^{\text{lot}}_{i,l,d}$), and binary setup indicator $y_{i,l,d} \in \{0,1\}$. |
| $g_{i, d}, \sigma_{i, l, d}$ | Exact-unit & state | Exact-unit daily good output $g_{i,d} \in \mathbb{Z}_{\ge 0}$ and pure-linear persistent tooling setup state $\sigma_{i,l,d} \in \{0,1\}$. |
| $z^{\text{ot}}_s, z^{\text{fill}}_s, s_c$ | Delivery & slack | Binary full-shipment indicators (`partial_allowed = 0`) and soft ODM tier fairness slack $s_c \in \mathbb{Z}_{\ge 0}$. |

#### Core Constraint System (`C1`–`C6`)
Decision variables $(x^{\text{lot}}_{i,l,d}, y_{i,l,d})$ are created strictly for stage-compatible pairs on active workdays $d \in W_l$ with lot upper bound $U^{\text{lot}}_{i,l,d} = \lfloor A_{l,d} / (t^{\text{unit}}_i L) \rfloor > 0$, automatically pruning zero-capacity Sundays and holidays.

1. **Exact-Unit Integer Yield Loss & $O(H)$ Prefix Balances (`C2`):** Keeping good output $g_{i,d}$ in exact TV units eliminates cumulative rounding loss when $L > 1$, while recursive prefix sums ($CS^{\text{lot}}_{i,d}, CG_{i,d}$) reduce BOM constraints from $O(H^2)$ to $O(H)$:
   $$100 \cdot g_{i, d} \le (\eta_i \cdot L) \sum_{l \in \mathcal{L}_{\text{stage}(i)} :\, d \in W_l} x^{\text{lot}}_{i, l, d} \qquad \forall i \in I_{\text{prod}},\; \forall d \in D$$
2. **Seconds-Based `line_calendar` Capacity & Pure-Linear Setup Persistence (`C3`):** Binary setups link tightly via $y_{i,l,d} \le x^{\text{lot}}_{i,l,d} \le U^{\text{lot}}_{i,l,d} y_{i,l,d}$, intra-day switches satisfy $c^{\text{intra}}_{l,d} \ge \sum_{i} y_{i,l,d} - 1$, and daily line seconds respect:
   $$\sum_{i \in I_{l, d}} (t^{\text{unit}}_i \cdot L) \, x^{\text{lot}}_{i, l, d} + t^{\text{chg}}_l \cdot c^{\text{intra}}_{l, d} \le A_{l, d} \qquad \forall l \in \mathcal{L},\; \forall d \in W_l$$
   To prevent false switching charges after Sundays or idle gaps without expensive indicator constraints, pure linear inequalities carry each line's active tooling state $\sigma_{i,l,d}$ from predecessor workday $d^- \in W_l$ using activity flag $a_{l,d}$ and cumulative startup flag $r_{l,d}$:
   $$\sigma_{i, l, d} \le y_{i, l, d} + (1 - a_{l, d}), \qquad \sigma_{i, l, d} \le \sigma_{i, l, d^-} + a_{l, d}, \qquad c^{\text{inter}}_{i, l, d} \ge y_{i, l, d} - \sigma_{i, l, d^-} - (1 - r_{l, d^-})$$
   Under switch-cost minimization, CP-SAT changeover counts match enterprise accounting **1-to-1**.
3. **Shared-BOM & Lagged Two-Stage (`SF` $\to$ `FG`) Conservation (`C4`):** Across every child component $k \in I_{\text{RM}} \cup I_{\text{SF}}$ and day $d \in D$, cumulative consumption across all parent TV models cannot exceed initial stock (`stock_rm` / `stock_sf_fg`) plus cumulative arrivals and lagged Stage-1 good output:
   $$L \sum_{p \in \text{Parents}(k)} \text{BOM}_{p, k} \cdot CS^{\text{lot}}_{p, d} \;\le\; \text{Sup}^{(q)}_{k, d} + \mathbb{I}(k \in I_{\text{SF}}) \cdot CG_{k,\, d - \tau_k}$$
4. **Shipment-Level Binary Full-Shipment OTD (`C5`):** Enforcing `partial_allowed = 0` sets $\text{ot}_s = Q_s z^{\text{ot}}_s$ and $\text{fill}_s = Q_s z^{\text{fill}}_s$ ($z^{\text{ot}}_s \le z^{\text{fill}}_s \in \{0,1\}$), bounded at every unique effective deadline cutoff $D_{\text{cut}} \in \{D^{\text{eff}}_s : s \in S^{(f)}\}$:
   $$\sum_{s \in S^{(f)} :\, D^{\text{eff}}_s \le D_{\text{cut}}} Q_s z^{\text{ot}}_s \;\le\; \text{OH}_f + CG_{f,\, \min(D_{\text{cut}},\, H - 1)}$$
5. **High-Penalty Soft ODM $\epsilon$-Fairness (`C6`) & Schedule Stability (`C7`):** Protecting each tier's minimum service floor $\alpha_c$ (`customers.min_service`) with non-negative slack $s_c \ge 0$ guarantees crash-free feasibility even under severe multi-material port shocks, while $\delta^{\text{lot}}_{i,l,d} \ge |x^{\text{lot}}_{i,l,d} - b^{\text{lot}}_{i,l,d}|$ dampens active-window churn ($d \ge t_0$):
   $$\sum_{s \in S_c} Q_s z^{\text{ot}}_s + s_c \;\ge\; \left\lceil \alpha_c \sum_{s \in S_c} Q_s \right\rceil \qquad \forall c \in C$$

#### Integer-Cent Monetary Cost Objective & Three Trade-Off Presets
CP-SAT minimizes an exact integer-cent ($\text{scale} = 100 \equiv \$1.00$ USD) monetary disruption objective:

$$\begin{aligned}
\min \; Z(\Theta) &= \underbrace{\sum_{l \in \mathcal{L}} \omega_{\text{chg}} C^{\text{chg}}_l \Big(\sum_{d \in W_l} c^{\text{intra}}_{l,d} + \sum_{d \in W_l \setminus \{W_l[0]\}} \sum_i c^{\text{inter}}_{i,l,d}\Big)}_{\text{Economic Changeover Cost (\textasciitilde\$17,000 / switch)}} \;+\; \underbrace{\sum_{s \in S} \tilde{\pi}^{\text{late}}_s(\Theta)(Q_s - \text{ot}_s) + \sum_{f, m \in \mathcal{M}_f} \omega_{\text{late}} \bar{\pi}^{\text{day}}_f \Delta m \, B_{f, m}}_{\text{Contractual SLA Late Penalty \& Sparse Checkpoint Backlog}} \\
&\quad +\; \underbrace{\omega_{\text{hold}} \, \text{Hold}^{\text{tele}}(g, x^{\text{lot}}, \text{ot})}_{\text{Exact Telescoped WIP/Inv. Holding}} \;+\; \underbrace{\rho_{\text{fair}}(\Theta)\sum_{c \in C} s_c}_{\text{Soft ODM Fairness}} \;+\; \underbrace{\rho_{\text{stab}}(\Theta)\sum_{d \ge t_0} \sum_{i, l} L\,\delta^{\text{lot}}_{i,l,d}}_{\text{Anti-Nervousness Stability}}
\end{aligned}$$

Here, $\text{Hold}^{\text{tele}}$ substitutes the exact algebraic identity $\sum_{d=0}^{H-1} CG_{i,d} = \sum_{d=0}^{H-1}(H-d)g_{i,d}$ (minus child consumption and on-time shipment holding credits), avoiding $O(|I|\cdot H)$ daily inventory variables, while sparse checkpoints $\mathcal{M}_f$ (deadline cutoffs plus weekly grid) cut daily backlog variables by $\sim 8\times$. By varying $\Theta$, the backend solves **three Pareto options concurrently** alongside the realized **`Original SAP Production Plan`** (`is_baseline = True`): **Option A** (*Strict Contract & VIP Protection*, `allow_ext = False`, $\omega_{\text{late}} = 2.5$), **Option B** (*Minimum Total Cost — Recommended*, true 1:1 USD cost minimization, $\rho_{\text{fair}} = \$250$), and **Option C** (*Low-Changeover & Negotiation-Assisted*, $\omega_{\text{chg}} = 2.5$, $\rho_{\text{stab}} = \$1.50$).

#### Automatic Lot-Scaling Acceleration for `>100,000` TVs/Month
To sustain `< 5–10s` interactive latency across both 84-day `data_2` horizons and `110,000`-TV/month factory workloads, `select_auto_lot_size()` automatically selects $L \in \{1, 10, 50, 100\}$ from monthly volume $V_{\text{mo}} = \frac{30}{H}\sum_o Q_o$ while clamping $L \le \lfloor \text{MinCap}_{\text{FG}} / 10 \rfloor$ (keeping capacity quantization loss strictly `< 10%`). Seeded with an $L$-quantized two-pass campaign-batched EDF warm-start, C++ `WeightedSum` objective assembly, and single-pass presolve on $H > 40$ (`max_presolve_iterations = 1`, `num_workers = 8`, `relative_gap_limit = 0.01`), CP-SAT solves `110,000` TVs/month in **`4.05s`** (`3,113x` faster than 3.5-hour manual SAP/Excel rework) and the full 84-day `data_2` workload in **`8.37s`**.

---

### 3.3.3 Interactive Deadline Negotiation & Priority-Weight Override Mechanism (互動式交期協商與優先權重覆寫機制)

Because commercial customer agreements evolve dynamically during supply disruptions, our AI engine couples mathematical optimization directly to Member 2's interactive Negotiation Console (`#/what-if`) through non-mutating real-time parameter updates (`src/solver/negotiation.py`):

1. **Negotiated Deadline Extension (`Extend +k days`):** When a sales representative secures a $+k$-day grace period ($k \in \{1, \dots, 5\}$) from a flexible client, the engine shifts both $\text{etd}_s$ and $D^{\text{eff}}_s$ forward by $+k$ across all child shipments $s \in S_{o}$ without mutating the source Excel workbooks:
   $$D^{\text{eff}'}_s = D^{\text{eff}}_s + k, \qquad \text{etd}'_s = \text{etd}_s + k \qquad \forall s \in S_o$$
   Widening the feasible assembly window enables CP-SAT to absorb delayed components within an existing SKU campaign instead of triggering an emergency `$17,000` model switch.
2. **Client Refusal & Priority-Weight Escalation (`Refuse -> Boost Weight / Strict Lock`):** When a client declines an extension and insists on contractual SLA compliance, applying a weight multiplier $\mu_o > 1$ (or engaging `strict_lock = True`, which enforces $\mu_o \ge 5.0$, $\gamma^{\text{lock}}_s = 2.0$, and $\Delta^{\text{ext}}_s = 0$) transforms the shipment's effective priority weight and late-penalty coefficient in real time:
   $$w'_s = \max\!\big(1,\; \text{round}(w_s \cdot \mu_s)\big), \qquad \tilde{\pi}^{\text{late}'}_s = \mu_s \cdot \gamma^{\text{lock}}_s \cdot \tilde{\pi}^{\text{late}}_s, \qquad \Delta^{\text{ext}}_s = 0 \text{ (if locked)}$$
   This immediately forces CP-SAT to elevate the locked order ahead of lower-urgency shipments while transparently reporting the incremental changeover cost incurred to defend that contract.
3. **Proactive Counterfactual Saving Recommender (`recommend_deadline_negotiations()`):** Before planners place any customer calls, the engine ranks the top 1–3 bottleneck orders (active SLA penalties or FG changeover pressure) and solves parallel warm-started CP-SAT counterfactuals ($\Delta^{\text{ext}}_o \in \{+1, +2, +3\}$) to quantify exact solver-verified marginal savings:
   $$\Delta \text{Cost}^{\text{neg}}(o, k) = \text{Cost}_{\text{total}}(\text{Base}) - \text{Cost}_{\text{total}}\big(\text{Base} \oplus \{\Delta^{\text{ext}}_o = +k\}\big) = \Delta \text{Cost}_{\text{chg}} + \Delta \text{Cost}_{\text{SLA}} + \Delta \text{Cost}_{\text{hold}}$$

#### Direct Integration Bridge with Member 2's FastAPI Specification (Sections 3.1–3.2)
Every negotiation lever connects end-to-end to Member 2's stateless FastAPI backend (`POST /api/scenarios/{scenario_id}/reschedule`, strict Pydantic schemas in `src/contract/reschedule.py` with `extra = "forbid"`, and `src/engine.py`), as summarized in Table 3.Y. Requests referencing future orders (`order_day > current_day`) or duplicate targets are rejected deterministically with HTTP `422` before reaching CP-SAT, and all four returned options (`SAP Static` baseline + `Option A/B/C`) pass schema validation (`check_result()`) alongside a zero-hallucination plain-text swap explanation (`explanation_text`).

**Table 3.Y.** *End-to-End API-to-Model Contract Bridge Between Member 2's Web App (Ch. 3.1–3.2) and Member 3's AI Engine (Ch. 3.3).*

| Web UI Control & Route (`frontend`) | FastAPI / Pydantic Schema (`src/contract/reschedule.py`) | AI Engine Mathematical Transformation (`src/engine.py` & `src/solver/`) | Rendered Output & Screen |
| :--- | :--- | :--- | :--- |
| **Current Day Selector** (`#/feed`) | `RescheduleRequest.current_day` | Enforces ADR 0003 causal cutoff (`Dataset.known_on(current_day)`), locking $t_0$ and visible PO updates. | Active alerts & causal order list (`#/feed`). |
| **Material Delay What-If** (`#/what-if`) | `DelayOverride(po_id, new_eta_day)` | Sets exact override $\xi_p = \text{new\_eta\_day} - d^{\text{plan}}_p - \delta^{\text{rep}}_p(t_0)$ in $d^{\text{eff}}_{p,q}(t_0)$. | Updated Shared-BOM feasibility & swap brief. |
| **Client Extension Slider** (`#/what-if`) | `DeadlineExtension(order_id, extra_days)` | Shifts $D^{\text{eff}}_s \leftarrow D^{\text{eff}}_s + k$ & $\text{etd}_s \leftarrow \text{etd}_s + k$ across child `shipments`. | Counterfactual `$` cost delta & Gantt shift (`#/schedule`). |
| **Refusal / Priority Boost** (`#/what-if`) | `WeightOverride(order_id, multiplier)` (+ `strict_locks`) | Scales $w'_s = \text{round}(w_s \mu_s)$ and $\tilde{\pi}^{\text{late}}_s$ by $\mu_s$ ($\ge 5\times$ & $\Delta^{\text{ext}}_s = 0$ when locked). | Re-sequenced line runs & `OrderOutcome` tardiness. |
| **Run Reschedule Button** | `RescheduleResult(options, recommended_option_id, explanation_text)` | Solves `Original SAP Plan` (`is_baseline = True`) + concurrent `Options A/B/C` (`<= 15s` SLA) + offline swap narrator. | Gantt (`#/schedule`), Cost & Savings Report (`#/report`). |
