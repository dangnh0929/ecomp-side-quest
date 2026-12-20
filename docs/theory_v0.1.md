# Theoretical Formulation & System Specification (`v2.1`)

> **Target Competition:** 2027 E-Business System Creative Application Competition (`ecomp2027`, CERPS & Feng Chia University)  
> **System Module:** AI-Enabled Dynamic Two-Stage Production Rescheduling & Shared-BOM Allocation DSS (`AI-APS`) Complementing Enterprise ERP (`SAP SD / PP-MRP / MM / MES`)  
> **Problem Domain:** High-Volume (>100,000 TVs/month) Daily Dynamic Two-Stage (`SF` $\to$ `FG`) Production Rescheduling, Economic Changeover Optimization, and Human-in-the-Loop Client Deadline Negotiation  
> **Version & Date:** `v2.1` — `2026-12-21` *(Supersedes Sprint 0 `v0.1` [`2026-12-04`]; aligned 1-to-1 with finalized Data Contract `v2.1`, official `data_2/*.xlsx` 4-workbook schema, `src/solver/cpsat_rescheduler.py`, `src/solver/negotiation.py`, `src/solver/baselines.py`, and `src/kpi/evaluator.py`)*  
> **Synthetic Data Disclosure (`ecomp2027` Compliance):** All validation datasets and experimental benchmarks referenced alongside this formulation are publicly calibrated synthetic ODM TV manufacturing datasets containing zero confidential corporate records.

---

## 1. Enterprise ERP Workflow, Two-Tier Data Contract & Daily Rolling Horizon

### 1.1. Two-Tier 4-Workbook Enterprise ERP Integration (`data_2/*.xlsx`)
In high-volume Original Design Manufacturing (ODM) television plants producing over **100,000 units/month** across heterogeneous brand accounts (large accounts ordering 60,000–70,000 units/month vs. mid-tier/small accounts ordering 10,000–20,000 units/month), legacy **SAP PP/MRP** executes static weekly production plans (`production_plan`) and prioritizes demand by raw contractual ETD and total client volume. When upstream imported components—such as Display Driver ICs (`RM_DRV_IC`), Power Boards (`RM_PWR_BRD`), or Open-Cell LCD Panels—suffer carrier congestion, weather, or customs clearance delays, static ERP schedules fail across four coupled operational dimensions:

1. **Two-Stage Shared-BOM Cascading Starvation:** Multiple finished TV SKUs (`FG`) share Stage-1 Semi-Finished (`SF`) subassemblies and raw electronic components (`RM`), with process scrap (`yield_pct`) and inter-stage transfer lead times (`transfer_lag_days`).
2. **Client-Specific Pre-Delivery Buffers & Full-Shipment Compliance:** Export and tier-1 accounts enforce mandatory pre-shipment random QC testing (e.g., 7 days) and customs clearance lead times prior to vessel ETD, alongside strict all-or-nothing container shipment rules (`partial_allowed = 0` per `shipment_id`).
3. **High Economic Line Changeover Costs (`~$17,000` per Model Switch):** Switching an assembly line between TV sizes/models (e.g., 65-inch $\leftrightarrow$ 55-inch) incurs both productive time loss (`changeover_min`) and a substantial configurable economic switching cost (`~$17,000` USD/switch, combining equipment reconfiguration, material restaging, ramp-up scrap, and lost contribution margin alongside direct changeover labor).
4. **Human-in-the-Loop Commercial Negotiation:** Planners must quantify whether negotiating a $+1$ to $+3$ day delivery extension with a flexible client avoids a `~$17,000` line switch or cascading contractual penalties—and react immediately when a client refuses an extension (`strict_lock = True`).

To mirror real factory IT governance cleanly without altering core SAP transactional tables, our **AI-APS Companion Engine** consumes a **Two-Tier 4-Workbook Data Contract** (`data_2/`):

| Tier & Update Cadence | Official Workbook | Core ERP Sheets | Operational Role in AI-APS |
| :--- | :--- | :--- | :--- |
| **Tier 1: Stable Master Context** *(rarely changes)* | `input_context.xlsx` | `customers`, `fg_items`, `sf_items`, `bom`, `lines`, `materials`, `changeover_cost`, `cost_parameters` | Defines customer pre-ship test/customs buffers, `partial_allowed`, SLA penalty rates, cycle times (`sec_per_unit`), `yield_pct`, `transfer_lag_days`, 2-stage BOM, line changeover minutes, direct labor changeover cost, and configurable economic switch cost (`~$17,000` USD). |
| **Tier 2a: Daily Order Planning** *(updated daily)* | `input_orders.xlsx` | `cau_hinh`, `orders`, `shipments` | Supplies horizon configuration (`planning_start_date`, `horizon_days`), firm ODM sales orders (`order_id`), and canonical shipment lots (`shipment_id`, `ship_qty`, `etd_day`, `ready_by_day`). |
| **Tier 2b: Weekly MES / SAP Plan** *(updated weekly)* | `input_production.xlsx` | `production_plan`, `line_calendar`, `stock_sf_fg` | Provides the canonical **Original SAP Production Plan** baseline (`production_plan`), seconds-based daily line availability (`available_sec`, `0` on Sundays/holidays), and unrestricted `SF`/`FG` on-hand stock. |
| **Tier 2c: Daily Purchasing / Logistics** *(updated daily)* | `input_materials.xlsx` | `material_plan`, `material_plan_updates`, `stock_rm` | Provides active inbound POs (excluding closed/received/cancelled POs), exogenous daily ETA delay notices (`update_day`, `new_eta_day`, `reason`, `channel`), and `RM` stock. |

```mermaid
sequenceDiagram
    participant CTX as Tier 1: input_context.xlsx<br/>(Master BOM, Lines, ~$17k Cost, Buffers)
    participant OPS as Tier 2: Daily/Weekly Workbooks<br/>(Orders/Shipments, SAP Plan, Material Updates)
    participant L1 as Layer 1: Exogenous Delay Filter<br/>(+ Optional Quantile ML Buffer)
    participant L2 as Layer 2: Cost-Minimizing Lot-Scaled<br/>Two-Stage CP-SAT & Negotiation Engine
    participant BASE as Canonical Baseline<br/>(Original SAP Plan Realized)
    participant L3 as Layer 3: Deterministic Swap Narrator<br/>& Web App DSS (FastAPI + React)

    CTX->>L2: Master BOM, sec_per_unit, yield, ~$17k switch cost, QC/customs buffers
    OPS->>L1: Open POs & material_plan_updates strictly filtered to update_day <= t0
    L1->>L2: Confirmed exogenous ETAs (+ optional P50/P80/P90 buffer if unconfirmed)
    OPS->>BASE: Weekly Original SAP production_plan realized under actual delayed POs
    L2->>L3: 3 Pareto Schedules (Options A, B, C), Negotiation Counterfactuals & KPIs
    BASE->>L3: Realized SAP Baseline Cost, OTD% & Switch Count for Delta Comparison
    L3->>L2: Interactive Planner Overrides (Extend +k days, Weight Multiplier, Strict Lock)
```

### 1.2. Daily Rolling Horizon Partitioning & Strict Causal Information Cutoff ($t_0$)
Let the discrete daily planning horizon be $D = \{0, 1, \dots, H - 1\}$ anchored at `planning_start_date` (e.g., $H = 84$ days in `data_2/`, or $H = 30$ days in rolling monthly factory benchmarks). At daily rescheduling epoch $t_0 \in D$:

1. **Strict Causal Information Boundary (ADR 0003):** Only operational records observable on or before day $t_0$ enter the decision engine—specifically, orders with `order_day` $\le t_0$ and material delay updates in `material_plan_updates` with `update_day` $\le t_0$. Future updates (`update_day` $> t_0$) are strictly masked so rolling benchmarks never leak future foresight.
2. **Frozen Execution Window $D_{\text{frozen}} = \{0, \dots, t_0 - 1\}$:** Prior shop-floor Work Orders released to MES are locked to the pre-disruption baseline ($x_{i, l, d} = x^{\text{base}}_{i, l, d}$ for $d < t_0$) whenever physically supported by realized pre-$t_0$ inventory; if a retroactive shortage invalidates exact equality, starts are bounded above by $x^{\text{base}}_{i, l, d}$ with a guard penalty minimizing frozen shortfall.
3. **Active Rescheduling Window $D_{\text{active}} = \{t_0, \dots, H - 1\}$:** Stage-1 `SF` and Stage-2 `FG` lot starts, campaign sequences, and shared-BOM allocations are re-optimized jointly to minimize total monetary disruption cost while penalizing schedule nervousness relative to $x^{\text{base}}_{i, l, d}$.

---

## 2. Mathematical Notation (`v2.1`)

> **Notation Convention:** To prevent symbol collision with the integer **lot-scaling factor $L \in \mathbb{Z}_{>0}$**, the set of production lines is denoted by calligraphic $\mathcal{L} = \mathcal{L}_{\text{SF}} \cup \mathcal{L}_{\text{FG}}$ (indexed by $l \in \mathcal{L}$).

### 2.1. Sets and Indices

| Symbol | Description | Official `data_2/` Source |
| :--- | :--- | :--- |
| $I = I_{\text{RM}} \cup I_{\text{SF}} \cup I_{\text{FG}}$ | All items partitioned into Raw Materials ($I_{\text{RM}}$), Semi-Finished subassemblies ($I_{\text{SF}}$), and Finished TVs ($I_{\text{FG}}$); producible items $I_{\text{prod}} = I_{\text{SF}} \cup I_{\text{FG}}$; shared components $I_{\text{shared}} = \{k : |\text{Parents}(k)| \ge 2\}$ | `input_context.xlsx` (`materials`, `sf_items`, `fg_items`, `bom`) |
| $\mathcal{L} = \mathcal{L}_{\text{SF}} \cup \mathcal{L}_{\text{FG}}$ | Production lines partitioned into Stage-1 (`SF`) and Stage-2 (`FG`) lines, with stage mapping $\text{stage}(l) \in \{\text{SF}, \text{FG}\}$ | `input_context.xlsx` (`lines`) |
| $D = \{0, \dots, H - 1\}$ | Discrete daily planning horizon of length $H$ days, partitioned at rescheduling day $t_0$ | `input_orders.xlsx` (`cau_hinh`) |
| $W_l \subseteq D$ | Ordered set of active workdays on line $l \in \mathcal{L}$ with positive available seconds ($A_{l, d} > 0$), automatically pruning Sundays/holidays | `input_production.xlsx` (`line_calendar`) |
| $O, S$ | Firm customer sales orders $o \in O$ and canonical delivery shipments $s \in S$; each shipment $s$ maps to parent order $o(s)$, customer $\text{cust}(s)$, SKU $f(s) \in I_{\text{FG}}$, and tier $\text{tier}(s) \in C$ | `input_orders.xlsx` (`orders`, `shipments`) |
| $C = \{\text{VIP}, \text{STD}, \text{ECO}\}$ | ODM customer priority tiers (`Lớn`/`VIP`, `Trung bình`/`STD`, `Nhỏ`/`ECO`), with $S_c = \{s \in S : \text{tier}(s) = c\}$ and $S^{(f)} = \{s \in S : f(s) = f\}$ | `input_context.xlsx` (`customers`) |
| $P$ | Active open/approved inbound Purchase Orders (`PO`), deduplicated to exclude received/closed/cancelled POs, with $P_k = \{p \in P : \text{item}(p) = k\}$ | `input_materials.xlsx` (`material_plan`) |

### 2.2. Input Parameters

| Parameter | Domain / Units | Description |
| :--- | :--- | :--- |
| $\text{OH}_k$ | $\mathbb{Z}_{\ge 0}$ (units) | Initial unrestricted on-hand stock of item $k \in I$ at the start of day $0$ (`stock_rm`, `stock_sf_fg`) |
| $\eta_i$ | $\{1, \dots, 100\}$ (%) | Integer process yield percentage (`yield_pct`) of producible item $i \in I_{\text{prod}}$ |
| $\tau_k$ | $\mathbb{Z}_{\ge 0}$ (days) | Inter-stage `transfer_lag_days` before completed `SF` item $k \in I_{\text{SF}}$ can feed `FG` lines |
| $h_k$ | $\mathbb{R}_{\ge 0}$ (USD/unit/day) | Daily inventory / WIP holding cost per unit of item $k \in I$ (`holding_usd_day` / `cost_parameters`) |
| $\text{BOM}_{i, k}$ | $\mathbb{Z}_{\ge 0}$ (units/unit) | Quantity (`qty_per`) of child component $k \in I_{\text{RM}} \cup I_{\text{SF}}$ consumed per started unit of parent $i \in I_{\text{prod}}$ |
| $A_{l, d}$ | $\mathbb{Z}_{\ge 0}$ (seconds) | Daily available production time (`available_sec`) on line $l \in \mathcal{L}$ on day $d \in D$ ($A_{l, d} = 0$ on off-days) |
| $t^{\text{unit}}_i, t^{\text{chg}}_l$ | $\mathbb{Z}_{>0}, \mathbb{Z}_{\ge 0}$ (sec) | Cycle time `sec_per_unit` of item $i \in I_{\text{prod}}$ and changeover downtime $t^{\text{chg}}_l = 60 \cdot \text{changeover\_min}_l$ on line $l$ |
| $\text{Cap}_l, \kappa_l$ | $\mathbb{Z}_{>0}, \mathbb{Z}_{\ge 0}$ (units) | Legacy unit-based daily capacity and intra-day changeover unit loss (used only when `line_calendar` is absent) |
| $C^{\text{chg}}_l$ | $\mathbb{R}_{\ge 0}$ (USD/switch) | Configurable **economic changeover cost** per model switch on line $l$ (default **`$17,000.00` USD** via `cost_parameters` or API `economic_changeover_cost_usd`; direct changeover labor cost $C^{\text{labor}}_l$ tracked transparently alongside) |
| $L$ | $\mathbb{Z}_{> 0}$ (units/lot) | Automatic integer **lot-scaling factor** (`select_auto_lot_size()`), mapping quantized lot starts $x^{\text{lot}}_{i,l,d}$ to exact unit starts $x_{i,l,d} = L \cdot x^{\text{lot}}_{i,l,d}$ |
| $Q_s, \text{etd}_s$ | $\mathbb{Z}_{> 0}, \mathbb{Z}_{\ge 0}$ | Shipment quantity (`ship_qty`) and contractual vessel departure / delivery ETD (`etd_day`) of shipment $s \in S$ |
| $\tau^{\text{test}}_s, \tau^{\text{cust}}_s$ | $\mathbb{Z}_{\ge 0}$ (days) | Client-specific mandatory pre-shipment QC testing buffer (`pre_ship_test_days`, e.g., 7 days) and customs clearance lead time (`customs_days`) |
| $\text{partial}_s$ | $\{0, 1\}$ | Partial shipment flag (`partial_allowed`); **`0` by default in `v2.1`** enforcing strict binary all-or-nothing shipment fulfillment |
| $\Delta^{\text{ext}}_s$ | $\{-5, \dots, +5\}$ (days) | Human-in-the-loop negotiated deadline extension applied to shipment $s$ (forced to $0$ if $\lambda^{\text{lock}}_s = 1$) |
| $\mu_s, \lambda^{\text{lock}}_s$ | $\mathbb{R}_{>0}, \{0, 1\}$ | Dynamic priority weight multiplier (`weight_multiplier`) and contractual refusal lock (`strict_deadline_lock`; enforces $\mu_s \ge 5.0$ and $\Delta^{\text{ext}}_s = 0$) |
| $w_s, w'_s$ | $\mathbb{Z}_{> 0}$ | Base priority weight $w_s$ and dynamically adjusted weight $w'_s = \max(1, \text{round}(w_s \cdot \mu_s))$ for shipment $s \in S$ |
| $\pi^{\text{day}}_s$ (or $\pi_s$) | $\mathbb{R}_{\ge 0}$ (USD) | Daily contractual tardiness penalty rate `penalty_usd_unit_day` (USD/unit/day late) in `data_2/` (or flat $\pi_s$ USD/unit on legacy CSVs) |
| $\alpha_c$ | $[0, 1]$ | Contractual minimum on-time fill-rate floor (`min_service` / `min_fill_rate`) for ODM customer tier $c \in C$ |
| $d^{\text{plan}}_p, \text{Qty}_p$ | $\mathbb{Z}_{\ge 0}, \mathbb{Z}_{> 0}$ | Scheduled nominal ERP arrival day (`planned_arrival_day`) and inbound shipment quantity of PO $p \in P$ |
| $\delta^{\text{rep}}_p(t_0), \xi_p$ | $\mathbb{Z}$ (days) | Confirmed exogenous delay update (`new_eta_day - planned_arrival_day`) observed from `material_plan_updates` with `update_day` $\le t_0$, plus interactive planner override $\xi_p$ |
| $x^{\text{base}}_{i, l, d}$ | $\mathbb{Z}_{\ge 0}$ (units) | Baseline scheduled starts prior to rescheduling (from previous day's approved plan or nominal baseline) |

### 2.3. Decision Variables (Layer 2 CP-SAT)

| Variable | Domain | Description |
| :--- | :--- | :--- |
| $x^{\text{lot}}_{i, l, d}$ | $\mathbb{Z}_{\ge 0} \cap [0, U^{\text{lot}}_{i, l, d}]$ | Integer production lots of size $L$ of item $i \in I_{\text{prod}}$ started on compatible line $l \in \mathcal{L}_{\text{stage}(i)}$ on active workday $d \in W_l$ (exact starts $x_{i, l, d} = L \cdot x^{\text{lot}}_{i, l, d}$) |
| $y_{i, l, d}$ | $\{0, 1\}$ | Binary setup indicator equal to $1$ iff line $l$ runs item $i$ on workday $d \in W_l$ ($x^{\text{lot}}_{i, l, d} \ge 1$) |
| $g_{i, d}$ | $\mathbb{Z}_{\ge 0}$ | **Exact-unit** good output of item $i \in I_{\text{prod}}$ completed on day $d \in D$ after integer yield loss $\eta_i$ |
| $CS^{\text{lot}}_{i, d}, CG_{i, d}$ | $\mathbb{Z}_{\ge 0}$ | $O(H)$ prefix cumulative lot starts and cumulative exact-unit good output of item $i$ up to day $d$ |
| $a_{l, d}, r_{l, d}$ | $\{0, 1\}$ | Pure-linear workday activity indicator (`line_active`: $1$ iff line $l$ runs any item on $d \in W_l$) and cumulative startup flag (`has_run`: $1$ iff line $l$ has ever run on or before $d$) |
| $\sigma_{i, l, d}$ | $\{0, 1\}$ | Pure-linear persistent setup state (`setup_state`) recording the active tooling setup carried across idle workdays and Sundays on line $l$ |
| $c^{\text{intra}}_{l, d}, c^{\text{inter}}_{i, l, d}$ | $\mathbb{Z}_{\ge 0}, \{0, 1\}$ | Intra-day model changeovers on line $l$ on $d \in W_l$, and inter-day tooling switches relative to the last active workday's setup state $\sigma_{i, l, d^-}$ |
| $z^{\text{ot}}_s, z^{\text{fill}}_s$ | $\{0, 1\}$ | Binary full-shipment on-time and horizon fulfillment indicators when $\text{partial}_s = 0$, defining $\text{ot}_s = Q_s z^{\text{ot}}_s$ and $\text{fill}_s = Q_s z^{\text{fill}}_s$ *(for $\text{partial}_s = 1$, continuous integer variables $\text{ot}_s \le \text{fill}_s \in [0, Q_s]$)* |
| $B_{f, m}$ | $\mathbb{Z}_{\ge 0}$ | Sparse checkpoint tardiness backlog for FG SKU $f \in I_{\text{FG}}$ at checkpoint day $m \in \mathcal{M}_f$ |
| $s_c$ | $\mathbb{Z}_{\ge 0}$ | Non-negative soft slack (units) absorbing shortfall below tier $c$'s contractual minimum service floor $\alpha_c$ |
| $\delta^{\text{lot}}_{i, l, d}$ | $\mathbb{Z}_{\ge 0}$ | Absolute lot-start deviation $|x^{\text{lot}}_{i, l, d} - b^{\text{lot}}_{i, l, d}|$ on active days $d \ge t_0$ (*Schedule Nervousness*) |

---

## 3. Layer 1 Formulation: Exogenous Daily Material Delays & Optional Quantile ML Buffer

### 3.1. Exogenous-First Delay Boundary (`material_plan_updates`)
Consistent with real ODM TV plant boundaries, Layer 1 **does not attempt to diagnose upstream supplier root causes**. Instead, Purchasing and Logistics publish daily ETA updates (`po_id, update_day, new_eta_day, reason, channel`) into `input_materials.xlsx -> material_plan_updates`. At epoch $t_0$, the latest update observed on or before $t_0$ determines the confirmed exogenous delay offset $\delta^{\text{rep}}_p(t_0)$ and boolean flag $u_p(t_0) \in \{0, 1\}$ indicating whether PO $p$ has a confirmed exogenous update (`reported_delay_days != 0` or `delay_reason != "None"`).

### 3.2. Optional Auxiliary Quantile ML Risk Buffer (Zero Double-Counting)
When historical supplier logs (`supplier_history.csv`) are present and the planner enables `use_ml_risk_buffer = True`, Layer 1 trains gradient-boosted quantile regressors (`LightGBM` / `GradientBoostingRegressor`) for target risk quantiles $q \in \{0.50, 0.80, 0.90\}$ minimizing **Pinball Loss**:

$$\min_{f_q} \; \frac{1}{N_{\text{hist}}} \sum_{n=1}^{N_{\text{hist}}} \mathcal{L}_q\big(\Delta_n, f_q(\mathbf{z}_n)\big), \qquad \mathcal{L}_q(y, \hat{y}) = \max\Big(q (y - \hat{y}),\; (q - 1)(y - \hat{y})\Big)$$

with isotonic monotonicity clamping $0 \le \hat{\Delta}_{p, 0.50} \le \hat{\Delta}_{p, 0.80} \le \hat{\Delta}_{p, 0.90}$. To prevent double-counting uncertain statistical buffers on POs whose revised ETA has already been confirmed by Purchasing/Logistics, the ML buffer is gated by $(1 - u_p(t_0))$:

$$\tilde{\Delta}_{p, q}(t_0) = \begin{cases} 0, & \text{if } u_p(t_0) = 1 \text{ or } q = \text{planned} \text{ or } \neg \text{use\_ml\_risk\_buffer}, \\[4pt] \lceil \hat{\Delta}_{p, q} \rceil, & \text{otherwise.} \end{cases}$$

### 3.3. Effective PO Availability Day & Cumulative Exogenous Supply
Let $d^{\text{raw}}_p = d^{\text{plan}}_p + \delta^{\text{rep}}_p(t_0) + \tilde{\Delta}_{p, q}(t_0) + \xi_p$. The **effective available day** $d^{\text{eff}}_{p, q}(t_0)$ on which PO $p$ enters usable shop-floor inventory is:

$$d^{\text{eff}}_{p, q}(t_0) = \begin{cases} d^{\text{plan}}_p, & \text{if } d^{\text{plan}}_p < t_0,\; \xi_p = 0,\; u_p(t_0) = 0 \quad (\text{received prior to } t_0), \\[4pt] d^{\text{raw}}_p, & \text{if } u_p(t_0) = 1,\; \xi_p = 0,\; d^{\text{raw}}_p < t_0 \quad (\text{confirmed received prior to } t_0), \\[4pt] \max\big(t_0,\; d^{\text{raw}}_p\big), & \text{otherwise.} \end{cases}$$

Cumulative exogenous supply $\text{Sup}_{k, d}^{(q)}$ of component $k \in I_{\text{RM}} \cup I_{\text{SF}}$ available through day $d \in D$ is precomputed in $O(|P| + H)$:

$$\text{Sup}_{k, d}^{(q)} = \text{OH}_k + \sum_{p \in P_k :\, d^{\text{eff}}_{p, q}(t_0) \le d} \text{Qty}_p$$

---

## 4. Layer 2 Formulation: Cost-Minimizing Lot-Scaled Two-Stage CP-SAT & Negotiation Engine

### 4.1. Pre-Delivery Buffer Shift & Automatic Lot-Scaling Factor ($L$)

#### (C0) Shipment-Level Effective Assembly Deadline ($D^{\text{eff}}_s$)
Each shipment $s \in S$ must complete final TV assembly early enough to pass mandatory client pre-shipment random QC testing ($\tau^{\text{test}}_s$, e.g., 7 days) and export/bonded customs clearance ($\tau^{\text{cust}}_s$) prior to vessel ETD, shifted by any negotiated client extension $\Delta^{\text{ext}}_s$:

$$D^{\text{eff}}_s = \max\Big(0,\; \text{etd}_s - \big(\tau^{\text{test}}_s + \tau^{\text{cust}}_s\big) + \Delta^{\text{ext}}_s\Big) \qquad \forall s \in S$$

*(When `input_orders.xlsx -> shipments` directly specifies `ready_by_day`$_s = \text{etd}_s - \tau^{\text{test}}_s - \tau^{\text{cust}}_s$, the formula evaluates identically to $D^{\text{eff}}_s = \max(0, \text{ready\_by\_day}_s + \Delta^{\text{ext}}_s)$.)*

#### Automatic Integer Lot-Scaling (`select_auto_lot_size`)
To guarantee `< 4–10s` interactive solve times even at full ODM factory scale ($>100,000$ TVs/month), production start variables are quantized into integer lots of size $L \in \mathbb{Z}_{>0}$ (`x[i, l, d] = L * x_lot[i, l, d]`), while **good output $g_{i, d}$, BOM balances, and shipment fulfillment remain in exact TV units** to prevent cumulative yield floor-truncation loss. Given monthly equivalent order volume $V_{\text{mo}} = \frac{30}{H} \sum_{o \in O} Q_o$ and minimum active-day FG line unit capacity $\text{MinCap}_{\text{FG}}$:

$$L_{\text{target}} = \begin{cases} 1, & V_{\text{mo}} < 20{,}000, \\ 50, & 20{,}000 \le V_{\text{mo}} < 80{,}000, \\ 100, & V_{\text{mo}} \ge 80{,}000, \end{cases} \qquad L = \max\Big\{ c \in \{100, 50, 25, 20, 10, 5, 1\} : c \le \min\!\big(L_{\text{target}},\, \max(1, \lfloor \text{MinCap}_{\text{FG}} / 10 \rfloor)\big) \Big\}$$

Clamping $L \le \lfloor \text{MinCap}_{\text{FG}} / 10 \rfloor$ keeps per-day capacity quantization loss strictly below $10\%$ (yielding $L = 10$ on 84-day `data_2` and $L = 100$ on `110,000` TVs/month benchmarks). Whenever $t_0 > 0$ and frozen baseline starts in $[0, t_0 - 1]$ are not divisible by $L$, the engine automatically falls back to $L = 1$ to preserve exact frozen-window fidelity.

---

### 4.2. Core Constraint System (`C1`–`C7`)

#### (C1) Stage Compatibility, Active-Workday Pruning & Frozen Window Locking
Decision variables $(x^{\text{lot}}_{i, l, d}, y_{i, l, d})$ are instantiated **only** for stage-compatible pairs ($\text{stage}(l) = \text{type}(i)$) and active workdays $d \in W_l$ with positive lot upper bound $U^{\text{lot}}_{i, l, d} = \lfloor A_{l, d} / (t^{\text{unit}}_i \cdot L) \rfloor > 0$ (or $\lfloor \text{Cap}_l / L \rfloor$ in unit mode). Zero-capacity Sundays/holidays produce zero variables. Over the frozen window $d < t_0$ with baseline lots $b^{\text{lot}}_{i, l, d} = \min(U^{\text{lot}}_{i, l, d}, \lfloor x^{\text{base}}_{i, l, d} / L \rfloor)$:

$$x^{\text{lot}}_{i, l, d} = b^{\text{lot}}_{i, l, d} \quad (\text{if pre-}t_0 \text{ feasible}), \qquad \text{else } x^{\text{lot}}_{i, l, d} \le b^{\text{lot}}_{i, l, d} \quad \forall d \in W_l \cap [0, t_0 - 1]$$

#### (C2) Exact-Unit Integer Process Yield Loss & $O(H)$ Cumulative Prefix Variables
Let $S^{\text{lot}}_{i, d} = \sum_{l \in \mathcal{L}_{\text{stage}(i)} :\, d \in W_l} x^{\text{lot}}_{i, l, d}$. Good completed output $g_{i, d}$ is bounded in exact integer units, and cumulative starts/completions are tracked recursively in $O(H)$ rather than $O(H^2)$:

$$100 \cdot g_{i, d} \le (\eta_i \cdot L) \cdot S^{\text{lot}}_{i, d} \qquad \forall i \in I_{\text{prod}},\; \forall d \in D$$

$$CS^{\text{lot}}_{i, d} = CS^{\text{lot}}_{i, d - 1} + S^{\text{lot}}_{i, d}, \qquad CG_{i, d} = CG_{i, d - 1} + g_{i, d} \qquad (CS^{\text{lot}}_{i, -1} = CG_{i, -1} = 0)$$

#### (C3) Seconds-Based `line_calendar` Capacity & Pure-Linear Setup-State Persistence
On every active workday $d \in W_l$ with compatible item set $I_{l, d} = \{i : (i, l, d) \text{ instantiated}\}$, binary setup linking ($y_{i, l, d} = 1 \iff x^{\text{lot}}_{i, l, d} \ge 1$) and seconds-based daily capacity (including intra-day changeover downtime $t^{\text{chg}}_l$) are enforced via:

$$y_{i, l, d} \le x^{\text{lot}}_{i, l, d} \le U^{\text{lot}}_{i, l, d} \cdot y_{i, l, d} \qquad \forall i \in I_{l, d}$$

$$c^{\text{intra}}_{l, d} \ge \sum_{i \in I_{l, d}} y_{i, l, d} - 1, \qquad c^{\text{intra}}_{l, d} \in \mathbb{Z}_{\ge 0}$$

$$\sum_{i \in I_{l, d}} (t^{\text{unit}}_i \cdot L) \, x^{\text{lot}}_{i, l, d} + t^{\text{chg}}_l \cdot c^{\text{intra}}_{l, d} \le A_{l, d} \qquad \forall l \in \mathcal{L},\; \forall d \in W_l$$

*(In unit-capacity fallback mode on legacy CSVs, the capacity inequality becomes $L \sum_{i \in I_{l, d}} x^{\text{lot}}_{i, l, d} + \kappa_l \cdot c^{\text{intra}}_{l, d} \le \text{Cap}_l$.)*

**Pure-Linear Setup Persistence Across Idle Days & Off-Days (Zero `OnlyEnforceIf`):** Naïve inter-day switching constraints ($c^{\text{inter}}_{i, l, d} \ge y_{i, l, d} - y_{i, l, d-1}$) suffer two fatal flaws in multi-week factories: (i) they trigger false changeover charges after every Sunday off-day or idle workday, and (ii) they allow "idle-gap cheating" where leaving a line idle for one day erases the previous SKU's tooling state. Letting $d^-$ denote the immediately preceding active workday before $d$ in the ordered sequence $W_l$, our formulation tracks line activity $a_{l, d}$, cumulative startup $r_{l, d}$, and persistent tooling setup state $\sigma_{i, l, d}$ using **pure linear inequalities**:

$$a_{l, d} \ge y_{i, l, d} \;\; (\forall i \in I_{l, d}), \qquad a_{l, d} \le \sum_{i \in I_{l, d}} y_{i, l, d}$$

For the first workday $d = W_l[0]$: $r_{l, d} = a_{l, d}$ and $\sigma_{i, l, d} = y_{i, l, d}$ (zero initial startup switch charge). For every subsequent workday $d \in W_l \setminus \{W_l[0]\}$ with predecessor $d^-$:

$$r_{l, d} \ge r_{l, d^-}, \qquad r_{l, d} \ge a_{l, d}$$

$$\sigma_{i, l, d} \le y_{i, l, d} + (1 - a_{l, d}), \qquad \sigma_{i, l, d} \le \sigma_{i, l, d^-} + a_{l, d} \qquad \forall i \in I_{\text{stage}(l)}$$

$$c^{\text{inter}}_{i, l, d} \ge y_{i, l, d} - \sigma_{i, l, d^-} - \big(1 - r_{l, d^-}\big) \qquad \forall i \in I_{l, d}$$

Under minimization of $c^{\text{inter}}_{i, l, d}$, these linear upper bounds are **exact**: when line $l$ is active on day $d$ ($a_{l, d} = 1$), $\sigma_{i, l, d} \le y_{i, l, d}$ updates the tooling state to today's active SKUs; when line $l$ is idle ($a_{l, d} = 0$), $\sigma_{i, l, d} \le \sigma_{i, l, d^-}$ carries the prior tooling state forward without resetting it across idle gaps or Sundays. Consequently, CP-SAT changeover counts match `evaluator.py` **1-to-1**.

#### (C4) Shared-BOM Raw Material & Lagged Two-Stage (`SF` $\to$ `FG`) Conservation ($O(H)$)
For every child component $k \in I_{\text{RM}} \cup I_{\text{SF}}$ appearing in `bom` and every day $d \in D$, exact-unit cumulative downstream consumption across all parent SKUs cannot exceed cumulative risk-adjusted exogenous supply plus lagged Stage-1 `SF` completions:

$$L \sum_{p \in \text{Parents}(k)} \text{BOM}_{p, k} \cdot CS^{\text{lot}}_{p, d} \;\le\; \text{Sup}_{k, d}^{(q)} + \mathbb{I}(k \in I_{\text{SF}}) \cdot CG_{k,\, d - \tau_k} \qquad \forall k,\; \forall d \in D$$

where $CG_{k, \tau} = 0$ for $\tau < 0$.

#### (C5) Shipment-Level EDF Fulfillment with Strict Binary Full-Shipment OTD (`partial_allowed = 0`)
Each canonical shipment $s \in S$ defines on-time delivered units $\text{ot}_s$ and horizon-filled units $\text{fill}_s$:

$$\text{If } \text{partial}_s = 0 \text{ (v2.1 default):} \quad \text{ot}_s = Q_s \cdot z^{\text{ot}}_s, \quad \text{fill}_s = Q_s \cdot z^{\text{fill}}_s, \quad z^{\text{ot}}_s \le z^{\text{fill}}_s \in \{0, 1\}$$

$$\text{If } \text{partial}_s = 1 \text{ (legacy CSVs):} \quad 0 \le \text{ot}_s \le \text{fill}_s \le Q_s, \quad \text{ot}_s, \text{fill}_s \in \mathbb{Z}_{\ge 0}$$

For each finished TV model $f \in I_{\text{FG}}$, cumulative on-time shipment allocations at every distinct effective assembly deadline cutoff $D_{\text{cut}} \in \{D^{\text{eff}}_s : s \in S^{(f)}\}$ and end-of-horizon completions satisfy:

$$\sum_{s \in S^{(f)} :\, D^{\text{eff}}_s \le D_{\text{cut}}} \text{ot}_s \;\le\; \text{OH}_f + CG_{f,\, \min(D_{\text{cut}},\, H - 1)} \qquad \forall D_{\text{cut}}$$

$$\sum_{s \in S^{(f)}} \text{fill}_s \;\le\; \text{OH}_f + CG_{f, H - 1} \;\le\; \max\!\Big(\text{OH}_f,\; \sum_{s \in S^{(f)}} Q_s + M^{\text{lot}}_f\Big)$$

where $M^{\text{lot}}_f = \max(L \cdot \max(4, 2|S^{(f)}|), 200)$ provides a small lot-rounding headroom ensuring multi-shipment warm-starts remain strictly feasible while preventing superfluous overproduction.

#### (C6) High-Penalty Soft ODM $\epsilon$-Fairness Constraint (Zero `INFEASIBLE` Crashes)
Across all shipments belonging to customer tier $c \in C$, minimum service floors $\alpha_c$ are protected via non-negative slack variables $s_c \in \mathbb{Z}_{\ge 0}$ so even catastrophic port-congestion shocks always return a feasible, auditable recovery plan:

$$\sum_{s \in S_c} \text{ot}_s + s_c \;\ge\; \left\lceil \alpha_c \sum_{s \in S_c} Q_s \right\rceil \qquad \forall c \in C$$

#### (C7) Schedule Stability (Anti-Nervousness) Over Active Window $[t_0, H - 1]$
When a baseline plan $x^{\text{base}}_{i, l, d}$ is supplied, absolute lot deviations over $d \in W_l \cap [t_0, H - 1]$ are linearized via:

$$\delta^{\text{lot}}_{i, l, d} \ge x^{\text{lot}}_{i, l, d} - b^{\text{lot}}_{i, l, d}, \qquad \delta^{\text{lot}}_{i, l, d} \ge b^{\text{lot}}_{i, l, d} - x^{\text{lot}}_{i, l, d}$$

---

### 4.3. Integer-Cent Monetary Cost Objective Function & Three Trade-Off Presets

Unlike `v0.1`'s abstract dimensionless weights, `v2.1` minimizes a **true integer-cent monetary disruption objective** ($\text{COST\_SCALE} = 100 \equiv \$1.00$ USD) assembled via C++ `LinearExpr.WeightedSum`:

$$\begin{aligned}
\min \; Z(\Theta) &= \underbrace{\sum_{l \in \mathcal{L}} \omega_{\text{chg}} C^{\text{chg}}_l \left(\sum_{d \in W_l} c^{\text{intra}}_{l, d} + \sum_{d \in W_l \setminus \{W_l[0]\}} \sum_{i \in I_{l, d}} c^{\text{inter}}_{i, l, d}\right)}_{\text{(1) Economic Line Changeover Cost (\textasciitilde\$17,000/switch)}} \\
&\quad + \underbrace{\sum_{s \in S} \Big[ \tilde{\pi}^{\text{late}}_s(\Theta)\,(Q_s - \text{ot}_s) + \tilde{\pi}^{\text{unfill}}_s(\Theta)\,(Q_s - \text{fill}_s) \Big] + \sum_{f \in I_{\text{FG}}} \sum_{m \in \mathcal{M}_f} \omega_{\text{late}} \bar{\pi}^{\text{day}}_f \cdot \Delta m \cdot B_{f, m}}_{\text{(2) Contractual SLA Late-Penalty \& Sparse Checkpoint Tardiness Cost}} \\
&\quad + \underbrace{\omega_{\text{hold}} \left[ \sum_{i \in I_{\text{prod}}} \sum_{d \in D} h_i (H - d) g_{i, d} - \sum_{(i, l, d)} \left(\sum_{k} \text{BOM}_{i, k} h_k\right) L (H - d) x^{\text{lot}}_{i, l, d} - \sum_{s \in S} h_{f(s)} (H - \min(\text{etd}_s, H)) \, \text{ot}_s \right]}_{\text{(3) Exact Algebraically Telescoped WIP \& Inventory Holding Cost}} \\
&\quad + \underbrace{\rho_{\text{fair}}(\Theta) \sum_{c \in C} s_c}_{\text{(4) Soft ODM Fairness}} + \underbrace{\rho_{\text{stab}}(\Theta) \sum_{d \ge t_0} \sum_{i, l} L \, \delta^{\text{lot}}_{i, l, d}}_{\text{(5) Schedule Stability}} + \underbrace{\varepsilon_{\text{tie}} \sum_{i, l, d} x^{\text{lot}}_{i, l, d}}_{\text{(6) \$0.01/lot Tiebreaker}}
\end{aligned}$$

Key structural properties of Terms (2) and (3):
- **Sparse Checkpoint Tardiness Backlog (`has_daily_pen`):** When daily contractual penalties $\pi^{\text{day}}_s$ (`penalty_usd_unit_day`) are active, missing a full shipment incurs both a minimum 3-day full-shipment miss cost ($\tilde{\pi}^{\text{late}}_s = \omega_{\text{late}} \cdot 3 \pi^{\text{day}}_s \cdot \mu_s \cdot \gamma^{\text{tier}}_s \cdot \gamma^{\text{lock}}_s + w'_s/100$, where $\gamma^{\text{lock}}_s = 2$ if $\lambda^{\text{lock}}_s = 1$) and ongoing tardiness across a sparse checkpoint grid $\mathcal{M}_f = \{D^{\text{eff}}_s : s \in S^{(f)}\} \cup \{0, 7, 14, \dots\} \cup \{H-1\}$ with span $\Delta m = m_{\text{next}} - m$ and linear backlog bound $B_{f, m} \ge \big(\sum_{s \in S^{(f)}: D^{\text{eff}}_s \le m} Q_s - \text{OH}_f\big) - CG_{f, m}$ (reducing backlog variables by $\sim 8\times$ on 84-day horizons).
- **Algebraic Holding-Cost Telescoping:** Rather than introducing $O(|I| \cdot H)$ explicit daily inventory variables, substituting the identity $\sum_{d=0}^{H-1} CG_{i, d} = \sum_{d=0}^{H-1} (H - d) g_{i, d}$ (and symmetrically for cumulative child consumption and on-time finished shipments) yields the **exact** net variable WIP/inventory holding cost in pure linear form over $(g_{i,d}, x^{\text{lot}}_{i,l,d}, \text{ot}_s)$.

By varying the managerial policy vector $\Theta = (q, \omega_{\text{late}}, \gamma_{\text{VIP}}, \omega_{\text{chg}}, \omega_{\text{hold}}, \rho_{\text{fair}}, \rho_{\text{stab}}, \text{allow\_ext})$, CP-SAT generates **three Pareto trade-off schedules** concurrently:

| Scenario Preset | Arrival Policy $q$ | Late Mult. $\omega_{\text{late}}$ | VIP Mult. $\gamma_{\text{VIP}}$ | Changeover Mult. $\omega_{\text{chg}}$ | Fairness $\rho_{\text{fair}}$ (USD/u) | Stability $\rho_{\text{stab}}$ (USD/u) | Extensions Allowed | Managerial Intent |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **Option A** *(Strict Contract & VIP Protection)* | $P_{90}$ | `2.5` | `2.50` | `0.5` | `$15` | `$0.10` | **No** (`False`) | Enforces zero deadline extensions and aggressive VIP/contract protection, accepting extra line switches to defend critical ETDs. |
| **Option B** *(Minimum Total Cost — Recommended)* | $P_{80}$ | `1.0` | `1.15` | `1.0` | `$250` | `$0.25` | **Yes** (`True`) | True 1:1 monetary minimization balancing `~$17,000` line switches against contractual SLA penalties, holding costs, and ODM tier fairness. |
| **Option C** *(Low-Changeover & Negotiation-Assisted)* | $P_{80}$ | `0.75` | `1.00` | `2.5` | `$20` | `$1.50` | **Yes** (`True`) | Heavily penalizes 65"$\leftrightarrow$55" equipment re-tooling switches and schedule churn, maximizing multi-day campaign batching. |

---

### 4.4. Human-in-the-Loop Client Negotiation & Counterfactual Engine (`src/solver/negotiation.py`)

Planners interact directly with the solver via three non-mutating commercial levers keyed hierarchically by `shipment_id` $>$ `order_id` $>$ `customer_id`:
1. **Negotiated Deadline Extension ($\Delta^{\text{ext}}_s \in \{+1, \dots, +5\}$):** Shifts $\text{etd}_s$ and $D^{\text{eff}}_s$ forward by $+\Delta^{\text{ext}}_s$ days when the customer agrees to relax delivery timing.
2. **Priority Weight Override ($\mu_s \in [0.1, 10.0]$):** Scales effective late-penalty emphasis by $\mu_s$ and updates $w'_s = \max(1, \text{round}(w_s \cdot \mu_s))$.
3. **Strict Contractual Deadline Lock ($\lambda^{\text{lock}}_s = 1$):** Invoked when a client refuses an extension and threatens SLA enforcement; locks $\Delta^{\text{ext}}_s = 0$, enforces $\mu_s \ge 5.0$, doubles objective lock emphasis ($\gamma^{\text{lock}}_s = 2$), and flags `is_deadline_negotiable = False`.

To proactively recommend which 1–3 clients sales representatives should contact first, `recommend_deadline_negotiations()` selects top bottleneck orders experiencing either active SLA penalties or changeover pressure on FG lines, and runs **parallel warm-started CP-SAT counterfactuals** ($\Delta^{\text{ext}}_o = +k, k \in \{1, 2, 3\}$) to quantify exact solver-verified monetary savings:

$$\Delta \text{Cost}^{\text{neg}}(o, k) = \text{Cost}_{\text{total}}(\text{Base}) - \text{Cost}_{\text{total}}\big(\text{Base} \oplus \{\Delta^{\text{ext}}_o = +k\}\big)$$

decomposed explicitly into avoided changeover cost ($\Delta \text{Cost}_{\text{chg}}$), avoided SLA penalty ($\Delta \text{Cost}_{\text{SLA}}$), and avoided line switches ($\Delta N_{\text{chg}}$).

### 4.5. High-Volume Runtime Engineering (`<= 4–10s` SLA)
To meet interactive Web DSS response budgets across both 30-day `110,000`-TV/month profiles and 84-day `data_2` horizons, Layer 2 combines four exact solver accelerations:
1. **Auto Lot-Scaling ($L$)** shrinking integer start domains by $10\times\text{–}100\times$ with exact-unit BOM/yield conservation.
2. **Two-Pass Campaign-Batched Warm-Start:** On $L > 1$ problems, an internal $O(H)$ greedy EDF dispatcher builds a 100% feasible, $L$-quantized warm-start with separated on-time vs. late-fill passes (`separate_late_pass=True`) and multi-day SF/FG campaign batching (`prefer_campaign_batching=True`), hinting every primal variable (`x_lot`, `y`, `g_u`, `setup_state`, `z_ot`, `z_fill`, `B`, `s_c`) so CP-SAT starts immediately from a strong incumbent.
3. **C++ `LinearExpr.WeightedSum` Assembly & Sparse Checkpoints:** Eliminates Python expression-tree overhead during model construction.
4. **Long-Horizon Presolve Capping ($H > 40$):** Sets `cp_model_probing_level = 0`, `max_presolve_iterations = 1`, `symmetry_level = 0`, `num_workers = 8`, and `relative_gap_limit = 0.01`, trimming presolve overhead from `~1.65s` to `~0.4s` so parallel LNS workers optimize immediately.

---

## 5. Executive Monetary KPIs, Canonical Baselines & Deterministic Narrator (`v2.1`)

### 5.1. Standardized Monetary & Operational KPIs (`src/kpi/evaluator.py`)
Every schedule—whether generated by CP-SAT or by a benchmark baseline—is audited by the same deterministic `evaluate_schedule()` ledger against realized PO arrivals:

1. **Unit On-Time Delivery Rate ($\text{OTD}\%$) & Full-Shipment Count OTD ($\text{ShipOTD}\%$):**
   $$\text{OTD}\% = \frac{\sum_{s \in S} \text{ot}_s}{\sum_{s \in S} Q_s} \times 100\%, \qquad \text{ShipOTD}\% = \frac{\sum_{s \in S} \mathbb{I}(\text{ot}_s = Q_s)}{|S|} \times 100\%$$
   *(plus tier-specific $\text{OTD}_c\%$ for $c \in \{\text{VIP}, \text{STD}, \text{ECO}\}$ and backward-compatible roll-up to `order_id`).*
2. **Contractual SLA Late-Penalty Cost ($\text{Cost}_{\text{SLA}}$, USD):** For each late shipment $s$ with projected full-shipment completion day $d^{\text{comp}}_s$ (or horizon cutoff $H$ if unfilled), tardiness is $\text{Late}_s = \max(1, d^{\text{comp}}_s - D^{\text{eff}}_s)$ when $\text{ot}_s < Q_s$ (and $0$ otherwise):
   $$\text{Cost}_{\text{SLA}} = \sum_{s \in S} \pi^{\text{day}}_s \cdot (Q_s - \text{ot}_s) \cdot \text{Late}_s \qquad \Big(\text{or } \sum_{s \in S} \pi_s (Q_s - \text{ot}_s) \text{ on flat-penalty CSVs}\Big)$$
3. **Economic Model Changeover Cost ($\text{Cost}_{\text{chg}}$, USD) & Total Switches ($N_{\text{chg}}$):** Evaluated strictly over active production days per line (ignoring off-days and persisting setup state across idle days, matching constraint `C3` 1-to-1):
   $$N_{\text{chg}} = \sum_{l \in \mathcal{L}} \sum_{d \in W^{\text{act}}_l} \big(c^{\text{intra}}_{l, d} + c^{\text{inter}}_{l, d}\big), \qquad \text{Cost}_{\text{chg}} = \sum_{l \in \mathcal{L}} C^{\text{chg}}_l \sum_{d \in W^{\text{act}}_l} \big(c^{\text{intra}}_{l, d} + c^{\text{inter}}_{l, d}\big)$$
4. **Daily Inventory & WIP Holding Cost ($\text{Cost}_{\text{hold}}$, USD) & Shared-BOM Utilization ($\text{Util}_{\text{BOM}}\%$):**
   $$\text{Cost}_{\text{hold}} = \sum_{k \in I} \sum_{d=0}^{H-1} h_k \cdot \text{Inv}_{k, d}, \qquad \text{Util}_{\text{BOM}}\% = \frac{\sum_{k \in I_{\text{shared}}} \sum_{d=0}^{H-1} \text{Consumed}_{k, d}}{\sum_{k \in I_{\text{shared}}} \text{Sup}^{\text{tot}}_{k}} \times 100\%$$
5. **Total Disruption Cost ($\text{Cost}_{\text{total}}$, USD) & Financial Savings vs. SAP ($\Delta \text{Cost}_{\text{SAP}}$):**
   $$\text{Cost}_{\text{total}} = \text{Cost}_{\text{chg}} + \text{Cost}_{\text{SLA}} + \text{Cost}_{\text{hold}}, \qquad \Delta \text{Cost}_{\text{SAP}} = \text{Cost}^{\text{SAP}}_{\text{total}} - \text{Cost}^{\text{AI}}_{\text{total}}$$
6. **Schedule Stability Index ($\text{SSI}\%$) & Automated Turnaround Runtime ($T_{\text{solve}}$, s):**
   $$\text{SSI}\% = \left(1 - \frac{\sum_{d = t_0}^{H-1} \sum_{i, l} |x_{i, l, d} - x^{\text{base}}_{i, l, d}|}{\sum_{d = t_0}^{H-1} \sum_{i, l} (x_{i, l, d} + x^{\text{base}}_{i, l, d})}\right) \times 100\%$$
   with wall-clock $T_{\text{solve}}$ benchmarked against $3.5\text{–}4.0$ hours of manual cross-departmental SAP/Excel rescheduling.

### 5.2. Canonical Benchmark Baselines (`src/solver/baselines.py`)
1. **Canonical Baseline 0 — `Original SAP Production Plan` (`run_sap_static_baseline()`):**
   - **Phase 1 (Nominal Weekly SAP Plan):** When `input_production.xlsx -> production_plan` is present (`data_2/`), releases the exact weekly planned FG buckets (`fg_id, week_start, planned_good_qty`) and required upstream BOM `SF` subassemblies onto active `line_calendar` workdays under nominal planned PO arrivals (`reported_delay_days = 0`). When `production_plan` is absent (legacy CSVs), falls back to static SAP MRP order sequencing sorted by `(etd_day ASC, total_client_volume DESC, order_id ASC)`, ignoring pre-ship QC/customs buffers and `~$17,000` changeover batching.
   - **Phase 2 (Realized Shop-Floor Execution):** Feeds the frozen nominal SAP schedule into `simulate_realized_execution()` under actual delayed POs (`material_plan_updates` / `delay_overrides`). Any planned start lacking physical raw material or lagged `SF` subassemblies is deferred into a line-level backlog queue and executed on the earliest subsequent workday with both material and capacity availability—faithfully capturing line starvation, cascading tardiness, and fragmented emergency changeovers while preserving 100% physical feasibility.
2. **Baseline 1 — `FCFS`:** Greedy two-stage dispatcher ordered by ascending `order_id`.
3. **Baseline 2 — `EDD / VIP-Priority`:** Greedy heuristic ordered by `(tier_rank, due_day, -priority_weight)`.
4. **Baseline 3 — `Naive Deterministic CP-SAT`:** Exact two-stage CP-SAT using unbuffered nominal planned arrivals with zero ODM fairness ($\rho_{\text{fair}} = 0$) and zero stability penalty ($\rho_{\text{stab}} = 0$).

### 5.3. Layer 3 Deterministic Order-Swap Narrator & Zero-Hallucination ERP Safety (`src/explain/trade_off_narrator.py`)
To satisfy enterprise ERP auditability, **no Large Language Model (LLM) is ever permitted to compute production schedules, BOM balances, changeover counts, or dollar figures**. All numerical outputs originate strictly from CP-SAT and `evaluator.py`. Layer 3's offline deterministic narrator (`detect_order_swaps()` + `generate_v2_explanation_bullets()`) traces delayed materials through the 2-stage BOM, compares AI vs. SAP line execution, and synthesizes four auditable executive bullets—**(1) Trigger**, **(2) Action (Postponed vs. Promoted Orders)**, **(3) Cost Impact**, and **(4) Negotiation Advice**—with zero network dependency and zero hallucination risk.
