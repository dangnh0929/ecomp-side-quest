<!--
  ecomp2027 Manuscript Section Draft — Owned by AI System Lead (Member 3)
  Target Pages: 3.5 A4 pages inside Chapter 3 (pp. 10–18; 2 cm margins; Times New Roman / 標楷體 12 pt; 1.15 spacing; APA 7th ed.)
  Cross-Team Alignment: Verified against Member 2's Ch. 3.1–3.2 API/Web Architecture (ADR 0001–0003, src/contract/reschedule.py, src/engine.py)
                        and Member 1's Ch. 3.4 Official 4-Workbook Schema (data_2/input_context, input_orders, input_production, input_materials).
-->

## 3.3 AI Optimization & Negotiation Formulation (AI 成本最佳化排程與交期協商數學模型)

Building on the FastAPI/React architecture (Sections 3.1–3.2) and four-workbook ERP data contract (Section 3.4), this section formulates the core **AI-APS Optimization and Negotiation Engine** (`src/solver/cpsat_rescheduler.py`, `src/solver/negotiation.py`, `src/engine.py`). For enterprise auditability, **100% of schedules, BOM balances, changeover costs, and negotiation savings are computed strictly by Google OR-Tools CP-SAT and the deterministic evaluator**—never by an LLM.

---

### 3.3.1 Daily Rescheduling Horizon & Pre-Delivery Lead-Time Shift (每日滾動重排視窗與交前緩衝移位)

Let the horizon span $H$ discrete days $D = \{0, \dots, H - 1\}$ anchored at `input_orders.xlsx -> cau_hinh.planning_start_date` ($H = 84$ days in `data_2/`). On rescheduling epoch $t_0 \in D$, Member 2's backend enforces a **strict causal information cutoff** (`Dataset.known_on(current_day)`, ADR 0003): only orders with `order_day <= t0`, their child `shipments`, and ETA notices in `input_materials.xlsx -> material_plan_updates` with `update_day <= t0` enter CP-SAT. The horizon partitions into: (1) the **Frozen MES Window** $D_{\text{frozen}} = \{0, \dots, t_0 - 1\}$ locking executed work orders ($x_{i,l,d} = x^{\text{base}}_{i,l,d}$, relaxing to $\le x^{\text{base}}_{i,l,d}$ only under retroactive shortages), and (2) the **Active Rescheduling Window** $D_{\text{active}} = \{t_0, \dots, H - 1\}$ re-optimizing `SF`/`FG` campaigns while penalizing nervousness.

For each open PO $p \in P$ (`material_plan`), confirmed delay $\delta^{\text{rep}}_p(t_0)$ (`u_p = 1`) and planner shock $\xi_p$ (`DelayOverride`) define effective arrival day $d^{\text{eff}}_{p,q}(t_0) = d^{\text{plan}}_p$ if already received prior to $t_0$, else $\max(t_0,\, d^{\text{plan}}_p + \delta^{\text{rep}}_p(t_0) + (1 - u_p)\lceil\hat{\Delta}_{p,q}\rceil + \xi_p)$—gating any optional ML quantile buffer so confirmed delays are never double-counted.

```mermaid
flowchart LR
    F1["Frozen MES Window [0..t0-1]<br/>Locked: x = x_base"] -->|"Setup State"| T0["Daily Trigger t0<br/>(ADR 0003: update_day <= t0)"]
    T0 -->|"Shared-BOM RM"| SF["Stage 1: SF Lines<br/>yield_pct & transfer_lag"]
    SF -->|"Lagged SF"| FG["Stage 2: FG Lines<br/>~$17k Switch Optimization"]
    FG -->|"Done by D_eff_s"| BUF["Pre-Delivery Buffer<br/>7d QC Test + Customs"]
    BUF -->|"partial = 0"| ETD["Contractual ETD<br/>(etd_day + ext_days)"]
```

**Figure 3.X.** *Daily Rolling Horizon, Causal Cutoff ($t_0$), Two-Stage `SF` $\to$ `FG` Flow, and Pre-Delivery QC/Customs Buffer Shift.*

Because clients in `input_context.xlsx -> customers` enforce mandatory **7-day random QC testing** ($\tau^{\text{test}}_s$) and **customs clearance** ($\tau^{\text{cust}}_s$) prior to vessel departure, every shipment $s \in S$ (`shipments`) shifts backward to its **effective assembly deadline**:

$$D^{\text{eff}}_s = \max\Big(0,\; \text{etd}_s - \big(\tau^{\text{test}}_s + \tau^{\text{cust}}_s\big) + \Delta^{\text{ext}}_s\Big) \qquad \forall s \in S$$

---

### 3.3.2 Cost-Minimizing Two-Stage CP-SAT & Lot-Scaling Model (成本極小化兩階段 CP-SAT 與批次縮放數學模型)

Table 3.X maps core notation directly to Member 1's four official Excel workbooks (`data_2/*.xlsx`), using calligraphic $\mathcal{L}$ for lines and $L$ for the integer lot-scaling factor.

**Table 3.X.** *Core Notation Mapped Directly to Official `data_2/*.xlsx` Schema Tables.*

| Symbol | Meaning & Official Workbook / Sheet Source |
| :--- | :--- |
| $I_{\text{RM}}, I_{\text{SF}}, I_{\text{FG}}$ | Raw materials (`materials`), Stage-1 `SF` (`sf_items`), Finished TVs (`fg_items`); $I_{\text{prod}} = I_{\text{SF}} \cup I_{\text{FG}}$. |
| $\mathcal{L}, W_l, A_{l,d}$ | Production lines (`lines`) and active workdays $W_l = \{d : A_{l,d} > 0\}$ with `available_sec` (`input_production.line_calendar`). |
| $S, S_c, S^{(f)}$ | Canonical shipments (`input_orders.shipments`) grouped by tier $c \in \{\text{VIP}, \text{STD}, \text{ECO}\}$ and SKU $f$. |
| $t^{\text{unit}}_i, t^{\text{chg}}_l, \eta_i, \tau_k$ | Cycle time `sec_per_unit`, switch time $60 \cdot \text{changeover\_min}_l$, `yield_pct`, and `transfer_lag_days`. |
| $C^{\text{chg}}_l, \pi^{\text{day}}_s, h_k$ | Configurable economic switch cost (`~$17,000`/switch), `penalty_usd_unit_day`, and `holding_usd_day`. |
| $L, x^{\text{lot}}_{i,l,d}, y_{i,l,d}, g_{i,d}$ | Auto lot factor $L$, integer lot starts ($x = L x^{\text{lot}}$), binary setup $y$, and exact-unit good output $g_{i,d}$. |
| $\sigma_{i,l,d}, z^{\text{ot}}_s, z^{\text{fill}}_s, s_c$ | Persistent tooling state $\sigma$, binary full-shipment OTD indicators (`partial_allowed = 0`), and soft fairness slack $s_c$. |

#### Core Constraint System (`C1`–`C7`)
Variables $(x^{\text{lot}}_{i,l,d}, y_{i,l,d})$ are created only on active workdays $d \in W_l$ (pruning zero-second off-days) with $U^{\text{lot}}_{i,l,d} = \lfloor A_{l,d}/(t^{\text{unit}}_i L)\rfloor$ and setup linking $y_{i,l,d} \le x^{\text{lot}}_{i,l,d} \le U^{\text{lot}}_{i,l,d} y_{i,l,d}$.

1. **Exact-Unit Yield (`C2`) & Seconds-Based Capacity with Persistent Setup State (`C3`):** Keeping $g_{i,d}$ in exact units eliminates lot-rounding scrap loss, while pure-linear setup states $\sigma_{i,l,d}$ carry tooling across Sundays and idle workdays from predecessor $d^- \in W_l$ (matching accounting 1-to-1 without `OnlyEnforceIf`):
   $$100\,g_{i,d} \le (\eta_i L)\sum_{l \in \mathcal{L}_{\text{stage}(i)}} x^{\text{lot}}_{i,l,d}, \qquad \sum_{i \in I_{l,d}} (t^{\text{unit}}_i L)\, x^{\text{lot}}_{i,l,d} + t^{\text{chg}}_l c^{\text{intra}}_{l,d} \le A_{l,d}$$
   $$\sigma_{i,l,d} \le y_{i,l,d} + (1 - a_{l,d}), \qquad \sigma_{i,l,d} \le \sigma_{i,l,d^-} + a_{l,d}, \qquad c^{\text{inter}}_{i,l,d} \ge y_{i,l,d} - \sigma_{i,l,d^-} - (1 - r_{l,d^-})$$
2. **Shared-BOM & Lagged Two-Stage Conservation (`C4`, $O(H)$ Prefix Balances):**
   $$L \sum_{p \in \text{Parents}(k)} \text{BOM}_{p,k} CS^{\text{lot}}_{p,d} \;\le\; \text{Sup}^{(q)}_{k,d} + \mathbb{I}(k \in I_{\text{SF}}) CG_{k,\, d - \tau_k} \qquad \forall k \in I_{\text{RM}} \cup I_{\text{SF}},\; \forall d \in D$$
3. **Binary Full-Shipment OTD (`C5`, `partial_allowed = 0`) & Soft ODM $\epsilon$-Fairness (`C6`):** Setting $\text{ot}_s = Q_s z^{\text{ot}}_s$, $\text{fill}_s = Q_s z^{\text{fill}}_s$ ($z^{\text{ot}}_s \le z^{\text{fill}}_s \in \{0,1\}$) enforces all-or-nothing container delivery at every cutoff $D_{\text{cut}} \in \{D^{\text{eff}}_s\}$, while non-negative slack $s_c \ge 0$ protects `customers.min_service` ($\alpha_c$) with zero `INFEASIBLE` crashes:
   $$\sum_{s \in S^{(f)} : D^{\text{eff}}_s \le D_{\text{cut}}} Q_s z^{\text{ot}}_s \le \text{OH}_f + CG_{f, \min(D_{\text{cut}}, H-1)}, \qquad \sum_{s \in S_c} Q_s z^{\text{ot}}_s + s_c \ge \left\lceil \alpha_c \sum_{s \in S_c} Q_s \right\rceil$$

#### Monetary Cost Objective & High-Volume Auto Lot-Scaling ($L$)
CP-SAT minimizes an integer-cent ($\text{scale} = 100 \equiv \$1.00$ USD) monetary disruption objective uniting configurable `~$17,000` switching costs, daily/sparse-checkpoint SLA penalties ($B_{f,m}$ over grid $\mathcal{M}_f$), algebraically telescoped WIP/inventory holding ($\sum_d CG_{i,d} = \sum_d (H-d)g_{i,d}$), soft fairness, and active-window stability ($\delta^{\text{lot}}_{i,l,d} \ge |x^{\text{lot}}_{i,l,d} - b^{\text{lot}}_{i,l,d}|$):

$$\min\; Z(\Theta) = \sum_{l} \omega_{\text{chg}} C^{\text{chg}}_l \sum_{d \in W_l}\!\Big(c^{\text{intra}}_{l,d} + \sum_i c^{\text{inter}}_{i,l,d}\Big) + \sum_{s} \tilde{\pi}^{\text{late}}_s(Q_s - \text{ot}_s) + \sum_{f, m \in \mathcal{M}_f} \omega_{\text{late}}\bar{\pi}^{\text{day}}_f \Delta m\, B_{f,m} + \omega_{\text{hold}}\text{Hold}^{\text{tele}} + \rho_{\text{fair}}\sum_c s_c + \rho_{\text{stab}}\sum_{d \ge t_0} L\delta^{\text{lot}}_{i,l,d}$$

Three Pareto presets run concurrently alongside the realized **`Original SAP Production Plan`** (`is_baseline = True`): **Option A** (*Strict VIP*, `allow_ext = False`), **Option B** (*Minimum Total Cost — Recommended*), and **Option C** (*Low-Changeover*). To scale past `100,000` TVs/month, `select_auto_lot_size()` chooses $L \in \{1, 10, 50, 100\}$ clamped to $\lfloor \text{MinCap}_{\text{FG}} / 10 \rfloor$ (`<10%` quantization loss), paired with a campaign-batched EDF warm-start and single-pass presolve on $H > 40$—solving `110,000` TVs/month in **`4.05s`** (`3,113×` speedup vs. `3.5h` manual SAP/Excel rework) and 84-day `data_2` in **`8.37s`**.

---

### 3.3.3 Interactive Deadline Negotiation & Priority-Weight Override Mechanism (互動式交期協商與優先權重覆寫機制)

Planners feed live customer responses from Member 2's Negotiation Console (`#/what-if`) directly into non-mutating model overrides (`src/solver/negotiation.py`):
- **Extension Accepted (`Extend +k days`):** Shifts $D^{\text{eff}'}_s = D^{\text{eff}}_s + k$ and $\text{etd}'_s = \text{etd}_s + k$ across child `shipments`, letting CP-SAT absorb delays inside existing SKU campaigns instead of paying a `$17,000` switch.
- **Refusal / Strict Lock (`WeightOverride` / `strict_lock = True`):** Scales priority $w'_s = \max(1, \text{round}(w_s \mu_s))$ and late penalty $\tilde{\pi}^{\text{late}'}_s = \mu_s \gamma^{\text{lock}}_s \tilde{\pi}^{\text{late}}_s$ (with $\mu_s \ge 5.0$, $\gamma^{\text{lock}}_s = 2.0$, and $\Delta^{\text{ext}}_s = 0$ when locked), forcing CP-SAT to defend the locked contract immediately.
- **Counterfactual Saving Recommender:** Parallel warm-started CP-SAT solves quantify exact marginal savings $\Delta \text{Cost}^{\text{neg}}(o, k) = \text{Cost}_{\text{total}}(\text{Base}) - \text{Cost}_{\text{total}}(\text{Base} \oplus \{\Delta^{\text{ext}}_o = +k\})$ for the top 1–3 bottleneck orders.

Table 3.Y links Member 2's FastAPI/Pydantic contract (`src/contract/reschedule.py`, `extra = "forbid"`, HTTP `422` on future targets per ADR 0003) directly to solver mechanics and frontend views (`#/feed`, `#/schedule`, `#/what-if`, `#/report`).

**Table 3.Y.** *End-to-End API-to-Model Bridge Between Member 2's Web App (Ch. 3.1–3.2) and Member 3's AI Engine.*

| Web UI Control (`frontend`) | FastAPI / Pydantic Schema (`reschedule.py`) | AI Engine Transformation (`src/engine.py`, `src/solver/`) | UI Screen Output |
| :--- | :--- | :--- | :--- |
| **Day Selector** (`#/feed`) | `RescheduleRequest.current_day` | Enforces `Dataset.known_on(current_day)` (ADR 0003) locking $t_0$. | Causal orders & alerts (`#/feed`). |
| **Delay What-If** (`#/what-if`) | `DelayOverride(po_id, new_eta_day)` | Sets exact $\xi_p$ in $d^{\text{eff}}_{p,q}(t_0)$ across Shared-BOM supply. | Updated feasibility & swap brief. |
| **Extension Slider** (`#/what-if`) | `DeadlineExtension(order_id, extra_days)` | Shifts $D^{\text{eff}}_s, \text{etd}_s$ by $+k$ on child `shipments`. | Counterfactual `$` delta (`#/schedule`). |
| **Refusal / Boost** (`#/what-if`) | `WeightOverride(order_id, multiplier)` | Scales $w'_s, \tilde{\pi}^{\text{late}}_s$ by $\mu_s$ ($\ge 5\times$, $\Delta^{\text{ext}}_s = 0$ if locked). | Re-sequenced runs & `OrderOutcome`. |
| **Run Reschedule** | `RescheduleResult(options, explanation_text)` | Solves `SAP Static` (`is_baseline = True`) + `Options A/B/C` (`<= 15s`) + offline narrator. | Gantt (`#/schedule`), Cost Report (`#/report`). |
