# Theoretical Formulation & System Specification (`v0.1`)

> **Target Competition:** 2027 E-Business System Creative Application Competition (`ecomp2027`, CERPS & Feng Chia University)  
> **System Module:** AI-Enabled Advanced Planning & Scheduling (`AI-APS`) Integrated with Enterprise ERP (`SD`, `PP/MRP`, `MM/ASN`, `MES`)  
> **Problem Domain:** Two-Stage Dynamic Production Rescheduling and Shared-BOM Allocation for ODM TV Manufacturing under Supply Delay Uncertainty  
> **Version & Date:** `v0.1` — `2026-12-04` (Sprint 0 Baseline Specification)

---

## 1. Enterprise ERP Workflow & Dynamic Rescheduling Horizon (`T1.1`)

### 1.1. Event-Driven ERP–APS–MES Closed-Loop Trigger
In Original Design Manufacturing (ODM) television plants serving multiple competing brand accounts (`VIP`, `Standard`, `Economy`), static Material Requirements Planning (`MRP`) runs in legacy ERP systems break down whenever inbound imported components (such as Display Driver ICs `DRV_IC`, Power Boards `PWR_BRD`, or Open-Cell LCD Panels) suffer port congestion or vendor shipment delays. Because multiple TV SKUs share common subassemblies and raw electronic components (**Shared BOM**), a single delayed Purchase Order (`PO`) triggers cascading starvation across both **Stage 1 Semi-Finished (`SF`)** lines (Panel Module & SMT PCBA assembly) and **Stage 2 Finished Goods (`FG`)** lines (Final TV assembly and testing).

Our proposed **3-Layer AI-APS Engine** operates as an event-driven decision support extension atop four standard ERP/execution modules:

```mermaid
sequenceDiagram
    participant MM as ERP MM / ASN Module
    participant L1 as Layer 1: Quantile ML Predictor
    participant SD as ERP SD & PP/MRP Modules
    participant L2 as Layer 2: Risk-Aware Two-Stage CP-SAT
    participant L3 as Layer 3: Interactive DSS & Narrator
    participant MES as Shop-Floor MES

    MM->>L1: Inbound PO log & Advance Shipping Notice (ASN) alert at day t0
    L1->>L2: Predicted arrival delay quantiles (P50, P80, P90) -> Effective PO availability days
    SD->>L2: Customer orders, ODM tiers, Shared BOM, yields, line capacities & baseline plan
    L2->>L3: 3 Pareto Trade-off Schedules (Option A, Option B, Option C) + 3 Baselines
    L3->>MES: Planner reviews KPI deltas & approves target schedule -> Released Work Orders [t0, H-1]
```

### 1.2. Rolling Horizon Partitioning ($t_0$ Trigger)
Let the tactical planning horizon consist of $H$ discrete production days indexed by $d \in D = \{0, 1, \dots, H-1\}$ (default $H = 14$ days). Suppose an inbound supply disruption or scheduled planning run occurs at the start of **current rescheduling day $t_0 \in \{0, 1, \dots, H-1\}$**:

1. **Initial Baseline Planning ($t_0 = 0$):**
   - The entire horizon $D = \{0, \dots, H-1\}$ is open for optimization.
   - A nominal reference plan $x^{\text{base}}_{i, l, d}$ is first generated under deterministic expected arrivals so downstream risk-aware options can quantify schedule deviation even at $t_0 = 0$.
2. **Event-Driven Dynamic Rescheduling ($t_0 > 0$):**
   - **Frozen Execution Window $D_{\text{frozen}} = \{0, 1, \dots, t_0 - 1\}$:** Shop-floor Work Orders already executed in `MES` prior to day $t_0$ are locked to the active pre-disruption baseline schedule ($x_{i, l, d} = x^{\text{base}}_{i, l, d}$ for all $d < t_0$, subject to physical material availability if a retroactive unrecorded shortage occurred).
   - **Active Rescheduling Window $D_{\text{active}} = \{t_0, t_0 + 1, \dots, H - 1\}$:** Line allocations, shared-component reservations, and model campaign sequences from day $t_0$ onward are dynamically re-optimized while penalizing *schedule nervousness* ($\delta_{i, l, d} = |x_{i, l, d} - x^{\text{base}}_{i, l, d}|$) so material kitting and labor shift disruptions are minimized.

---

## 2. Mathematical Notation

### 2.1. Sets and Indices

| Symbol | Description | ERP Source Table |
| :--- | :--- | :--- |
| $I = I_{\text{RM}} \cup I_{\text{SF}} \cup I_{\text{FG}}$ | Set of all items partitioned into Raw Materials ($I_{\text{RM}}$), Semi-Finished subassemblies ($I_{\text{SF}}$), and Finished TVs ($I_{\text{FG}}$); $I_{\text{prod}} = I_{\text{SF}} \cup I_{\text{FG}}$ | `items.csv` (`PP/MM`) |
| $L = L_{\text{SF}} \cup L_{\text{FG}}$ | Set of production lines partitioned into Stage-1 subassembly lines ($L_{\text{SF}}$) and Stage-2 final TV assembly lines ($L_{\text{FG}}$) | `lines.csv` (`PP`) |
| $D = \{0, 1, \dots, H - 1\}$ | Discrete daily planning horizon of length $H$ days, split at rescheduling day $t_0$ | APS Config |
| $O$ | Set of firm ODM customer sales orders $o \in O$ | `orders.csv` (`SD`) |
| $C = \{\text{VIP}, \text{STD}, \text{ECO}\}$ | Set of ODM customer tiers (or distinct customer accounts), with $O_c \subseteq O$ denoting orders belonging to tier $c \in C$ | `orders.csv` (`SD`) |
| $P$ | Set of active inbound Purchase Orders (`PO`) $p \in P$, with $P_k = \{p \in P : \text{item}(p) = k\}$ for item $k \in I_{\text{RM}} \cup I_{\text{SF}}$ | `po_arrivals.csv` (`MM`) |

### 2.2. Input Parameters

| Parameter | Domain / Units | Description |
| :--- | :--- | :--- |
| $\text{OH}_k$ | $\mathbb{Z}_{\ge 0}$ (units) | Initial unrestricted on-hand inventory of item $k \in I$ at the start of day $0$ |
| $\eta_i$ | $\{1, \dots, 100\}$ (%) | Integer process yield percentage (`yield_pct`) of producible item $i \in I_{\text{prod}}$ |
| $\tau_k$ | $\mathbb{Z}_{\ge 0}$ (days) | Inter-stage `transfer_lag` (cooling, inspection, and kitting lead time) before good `SF` item $k \in I_{\text{SF}}$ can feed `FG` lines |
| $h_k$ | $\mathbb{R}_{\ge 0}$ (\$/unit/day) | Daily inventory / WIP holding cost per unit of item $k \in I$ |
| $\text{BOM}_{i, k}$ | $\mathbb{Z}_{\ge 0}$ (units/unit) | Quantity (`qty_per`) of child component $k \in I_{\text{RM}} \cup I_{\text{SF}}$ required per started unit of parent item $i \in I_{\text{prod}}$ |
| $\text{Cap}_l$ | $\mathbb{Z}_{> 0}$ (units/day) | Maximum daily production start capacity (`capacity_per_day`) of line $l \in L$ |
| $\kappa_l$ | $\mathbb{Z}_{\ge 0}$ (units/setup) | Capacity loss in units (`changeover_loss_units`) incurred per mid-day model changeover on line $l \in L$ |
| $\text{Cost}^{\text{op}}_l$ | $\mathbb{R}_{\ge 0}$ (\$/day) | Daily operating cost of active production line $l \in L$ |
| $f(o), Q_o, \text{due}_o$ | $I_{\text{FG}}, \mathbb{Z}_{> 0}, D$ | Requested finished TV SKU `fg_id`, order quantity `qty`, and contractual `due_day` of order $o \in O$ |
| $w_o$ | $\mathbb{Z}_{> 0}$ | Strategic priority weight (`priority_weight`) assigned to order $o \in O$ |
| $\pi_o$ | $\mathbb{R}_{\ge 0}$ (\$/unit) | Contractual SLA late-delivery penalty cost (`late_penalty_per_unit`) for each unfulfilled on-time unit of order $o \in O$ |
| $\alpha_c$ | $[0, 1]$ | Contractual minimum on-time fill-rate floor (`min_fill_rate`, $\epsilon$-fairness threshold) for ODM customer tier $c \in C$ |
| $d^{\text{plan}}_p, \text{Qty}_p$ | $\mathbb{Z}_{\ge 0}, \mathbb{Z}_{> 0}$ | Scheduled ERP arrival day (`planned_arrival_day`) and shipment quantity (`qty`) of inbound PO $p \in P$ |
| $\xi_p$ | $\mathbb{Z}_{\ge 0}$ (days) | Exogenous ASN disruption delay shock applied to PO $p \in P$ in What-If simulation scenarios (default $\xi_p = 0$) |
| $x^{\text{base}}_{i, l, d}$ | $\mathbb{Z}_{\ge 0}$ (units) | Baseline scheduled starts of item $i$ on line $l$ on day $d$ prior to rescheduling |

### 2.3. Decision Variables (Layer 2 CP-SAT)

| Variable | Domain | Description |
| :--- | :--- | :--- |
| $x_{i, l, d}$ | $\mathbb{Z}_{\ge 0} \cap [0, \text{Cap}_l]$ | Units of item $i \in I_{\text{prod}}$ started on compatible line $l$ on day $d \in D$ |
| $y_{i, l, d}$ | $\{0, 1\}$ | Binary setup indicator equal to $1$ iff line $l$ produces item $i$ on day $d$ ($x_{i, l, d} > 0$) |
| $g_{i, d}$ | $\mathbb{Z}_{\ge 0}$ | Good output units of item $i \in I_{\text{prod}}$ completed on day $d$ after process yield loss $\eta_i$ |
| $c^{\text{intra}}_{l, d}$ | $\mathbb{Z}_{\ge 0}$ | Number of intra-day model changeovers on line $l$ on day $d$, equal to $\max\big(0, \sum_i y_{i, l, d} - 1\big)$ |
| $c^{\text{inter}}_{i, l, d}$ | $\{0, 1\}$ | Inter-day campaign setup switch indicator on line $l$ for item $i$ on day $d \ge 1$ ($y_{i, l, d} - y_{i, l, d-1} \le c^{\text{inter}}_{i, l, d}$) |
| $\text{ot}_o$ | $\mathbb{Z}_{\ge 0} \cap [0, Q_o]$ | On-time fulfilled units of customer order $o \in O$ delivered on or before $\text{due}_o$ |
| $\text{fill}_o$ | $\mathbb{Z}_{\ge 0} \cap [0, Q_o]$ | Total fulfilled units of customer order $o \in O$ completed within the planning horizon $H$ ($\text{ot}_o \le \text{fill}_o$) |
| $s_c$ | $\mathbb{Z}_{\ge 0}$ | Non-negative soft slack variable (in units) absorbing shortfall below ODM customer tier $c$'s contractual minimum fill rate $\alpha_c$ |
| $\delta_{i, l, d}$ | $\mathbb{Z}_{\ge 0}$ | Absolute schedule deviation $|x_{i, l, d} - x^{\text{base}}_{i, l, d}|$ on day $d \ge t_0$ (*Schedule Nervousness*) |

---

## 3. Layer 1 Formulation: Quantile ML Arrival Delay Prediction (`T1.2`)

### 3.1. Contextual Supplier & Logistics Feature Vector
For each historical shipment record $n \in \{1, \dots, N_{\text{hist}}\}$ in `supplier_history.csv`, the realized arrival delay (in days) is observed as:

$$\Delta_n = \max\big(0,\; \text{actual\_days}_n - \text{scheduled\_days}_n\big)$$

To avoid target leakage while capturing vendor reliability heterogeneity in ERP `MM`, vendor-level historical statistics ($\bar{\Delta}_v$, $\text{OTR}_v$, and empirical $P_{90, v}$) are aggregated strictly over historical records per `supplier_id` $v$ and joined with shipment-level logistics covariates (`shipping_mode` one-hot encoded across `Ocean`, `Air`, `Truck`; route `distance_km`; `port_congestion_idx`; and `qty` / `scheduled_days`) to construct feature vector $\mathbf{z}_p \in \mathbb{R}^m$.

### 3.2. Pinball Loss Minimization & Monotone Quantile Estimation
Rather than feeding a fragile point forecast ($\mathbb{E}[\Delta_p | \mathbf{z}_p]$) into the downstream scheduler, Layer 1 trains gradient-boosted decision trees (`LightGBM` or `GradientBoostingRegressor(loss="quantile")`) separately for target risk quantiles $q \in \{0.50, 0.80, 0.90\}$ by minimizing the expected **Pinball (Quantile) Loss**:

$$\min_{f_q} \; \frac{1}{N_{\text{hist}}} \sum_{n=1}^{N_{\text{hist}}} \mathcal{L}_q\big(\Delta_n, f_q(\mathbf{z}_n)\big), \qquad \text{where } \mathcal{L}_q(y, \hat{y}) = \max\Big(q (y - \hat{y}),\; (q - 1)(y - \hat{y})\Big)$$

For every active inbound PO $p \in P$, raw quantile estimates are post-processed via isotonic clamping to guarantee non-negativity and strict quantile monotonicity:

$$0 \le \hat{\Delta}_{p, 0.50} \le \hat{\Delta}_{p, 0.80} \le \hat{\Delta}_{p, 0.90}$$

### 3.3. Risk-Adjusted Effective PO Material Availability Window
Given risk tolerance quantile $q \in \{0.50, 0.80, 0.90\}$ selected by a scheduling policy (or deterministic point offset $\hat{\Delta}^{\text{det}}_p = 0$ for nominal MRP planning), the **effective available day** $d^{\text{eff}}_{p, q}$ on which PO $p$'s material enters usable shop-floor inventory at rescheduling epoch $t_0$ is:

$$d^{\text{eff}}_{p, q} = \begin{cases} d^{\text{plan}}_p, & \text{if } d^{\text{plan}}_p < t_0 \text{ and } \xi_p = 0 \quad (\text{already received prior to } t_0), \\[4pt] \max\big(t_0,\; d^{\text{plan}}_p + \lceil \hat{\Delta}_{p, q} \rceil + \xi_p\big), & \text{otherwise.} \end{cases}$$

Accordingly, cumulative exogenous supply $\text{Sup}_{k, d}^{(q)}$ of component $k \in I_{\text{RM}} \cup I_{\text{SF}}$ available up to and including day $d \in D$ under quantile $q$ is:

$$\text{Sup}_{k, d}^{(q)} = \text{OH}_k + \sum_{p \in P_k :\, d^{\text{eff}}_{p, q} \le d} \text{Qty}_p$$

---

## 4. Layer 2 Formulation: Risk-Aware Two-Stage CP-SAT Optimization (`T1.3`)

### 4.1. Constraint System

#### (C1) Stage-Compatible Assignment & Frozen Horizon Locking
Each item $i \in I_{\text{prod}}$ may only be assigned to lines matching its manufacturing stage ($\text{stage}(l) = \text{type}(i)$). For dynamic rescheduling at $t_0 > 0$, executed schedules on $d \in \{0, \dots, t_0 - 1\}$ are locked whenever physically supported by confirmed pre-$t_0$ inventory (and bounded above by $x^{\text{base}}_{i, l, d}$ if an extreme retroactive shortage shock is tested):

$$x_{i, l, d} = x^{\text{base}}_{i, l, d} \qquad \forall i \in I_{\text{prod}},\; \forall l \in L_{\text{stage}(i)},\; \forall d \in \{0, \dots, t_0 - 1\}$$

#### (C2) Exact Integer Process Yield Loss
To prevent fractional rounding errors inside CP-SAT, scrap loss from `yield_pct` ($\eta_i \in \{1, \dots, 100\}$) scales total daily starts across compatible lines into good completed output $g_{i, d}$ via exact integer arithmetic:

$$100 \cdot g_{i, d} \le \eta_i \sum_{l \in L_{\text{stage}(i)}} x_{i, l, d} \qquad \forall i \in I_{\text{prod}},\; \forall d \in D$$

#### (C3) Daily Line Capacity, Setup Linking & Changeover Capacity Loss
Binary setup indicators $y_{i, l, d}$ are tightly coupled with production starts so $y_{i, l, d} = 1 \iff x_{i, l, d} \ge 1$:

$$y_{i, l, d} \le x_{i, l, d} \le \text{Cap}_l \cdot y_{i, l, d} \qquad \forall i \in I_{\text{prod}},\; \forall l \in L_{\text{stage}(i)},\; \forall d \in D$$

Splitting a line across multiple models within the same day incurs intra-day setup loss $\text{ChangeoverLoss}_{l, d} = \kappa_l \cdot c^{\text{intra}}_{l, d}$, reducing net productive capacity:

$$c^{\text{intra}}_{l, d} \ge \sum_{i \in I_{\text{stage}(l)}} y_{i, l, d} - 1, \qquad c^{\text{intra}}_{l, d} \ge 0 \qquad \forall l \in L,\; \forall d \in D$$

$$\sum_{i \in I_{\text{stage}(l)}} x_{i, l, d} + \kappa_l \cdot c^{\text{intra}}_{l, d} \le \text{Cap}_l \qquad \forall l \in L,\; \forall d \in D$$

To encourage contiguous multi-day model campaigns on SMT and TV assembly lines, inter-day model switches $c^{\text{inter}}_{i, l, d} \in \{0, 1\}$ track new model activations relative to day $d - 1$:

$$c^{\text{inter}}_{i, l, d} \ge y_{i, l, d} - y_{i, l, d - 1} \qquad \forall i \in I_{\text{prod}},\; \forall l \in L_{\text{stage}(i)},\; \forall d \in \{1, \dots, H - 1\}$$

#### (C4) Shared-BOM Raw Material & Lagged Two-Stage (`SF` $\to$ `FG`) Conservation
For every shared child item $k \in I_{\text{RM}} \cup I_{\text{SF}}$ appearing in `bom.csv` and every day $d \in D$, cumulative downstream consumption across all parent models cannot exceed cumulative risk-adjusted supply plus (for Semi-Finished subassemblies $k \in I_{\text{SF}}$) cumulative Stage-1 good output completed on or before day $d - \tau_k$:

$$\sum_{t = 0}^{d} \sum_{i \in I_{\text{prod}}} \text{BOM}_{i, k} \sum_{l \in L_{\text{stage}(i)}} x_{i, l, t} \;\le\; \text{Sup}_{k, d}^{(q)} + \mathbb{I}(k \in I_{\text{SF}}) \sum_{t = 0}^{d - \tau_k} g_{k, t} \qquad \forall k \in I_{\text{RM}} \cup I_{\text{SF}},\; \forall d \in D$$

where empty sums ($d - \tau_k < 0$) evaluate to $0$. This single family of linear inequalities enforces **non-negative inventory on every day**, **multi-customer Shared-BOM contention**, and **two-stage `SF` $\to$ `FG` precedence with transfer lag $\tau_k$**.

#### (C5) Earliest-Due-First (EDF) Cumulative Order Fulfillment & Demand Cap
For each finished TV model $f \in I_{\text{FG}}$, let $O^{(f)} = \{o \in O : f(o) = f\}$. At every distinct due-date cutoff $D_{\text{cut}} \in \{\text{due}_o : o \in O^{(f)}\}$, cumulative on-time allocations cannot exceed initial finished-goods stock plus cumulative good Stage-2 completions up to $\min(D_{\text{cut}}, H - 1)$:

$$\sum_{o \in O^{(f)} :\, \text{due}_o \le D_{\text{cut}}} \text{ot}_o \;\le\; \text{OH}_f + \sum_{t = 0}^{\min(D_{\text{cut}},\, H - 1)} g_{f, t} \qquad \forall f \in I_{\text{FG}},\; \forall D_{\text{cut}}$$

Similarly, total fulfilled units within the planning horizon satisfy $\text{ot}_o \le \text{fill}_o \le Q_o$, bounded by end-of-horizon availability and capped to avoid building unrequested finished goods:

$$\sum_{o \in O^{(f)}} \text{fill}_o \;\le\; \text{OH}_f + \sum_{t = 0}^{H - 1} g_{f, t} \;\le\; \text{OH}_f + \sum_{o \in O^{(f)}} Q_o \qquad \forall f \in I_{\text{FG}}$$

#### (C6) High-Penalty Soft ODM $\epsilon$-Fairness Constraint (Guaranteed Feasibility)
To prevent pure priority-weighted optimization from completely starving Standard (`STD`) and Economy (`ECO`) ODM accounts during `DRV_IC` or panel shortages—while **guaranteeing the solver never crashes with `INFEASIBLE`** under catastrophic supply shocks—minimum tier fill rates $\alpha_c$ are enforced using non-negative slack variables $s_c \in \mathbb{Z}_{\ge 0}$:

$$\sum_{o \in O_c} \text{ot}_o + s_c \;\ge\; \left\lceil \alpha_c \sum_{o \in O_c} Q_o \right\rceil \qquad \forall c \in C$$

#### (C7) Schedule Stability (Anti-Nervousness) Linearization
Absolute deviations from the baseline schedule $x^{\text{base}}_{i, l, d}$ over the active rescheduling window $d \in \{t_0, \dots, H - 1\}$ are linearized via:

$$\delta_{i, l, d} \ge x_{i, l, d} - x^{\text{base}}_{i, l, d}, \qquad \delta_{i, l, d} \ge x^{\text{base}}_{i, l, d} - x_{i, l, d} \qquad \forall i \in I_{\text{prod}},\; \forall l \in L_{\text{stage}(i)},\; \forall d \ge t_0$$

---

### 4.2. Multi-Scenario Weighted Objective Function (3 Trade-Off Schedule Options)

Layer 2 minimizes a unified parameterized cost-and-disruption objective:

$$\begin{aligned}
\min \; Z(\Theta) &= W_{\text{short}} \sum_{o \in O} \tilde{w}_o (Q_o - \text{ot}_o) \;+\; W_{\text{unfill}} \sum_{o \in O} w_o (Q_o - \text{fill}_o) \;+\; W_{\text{fair}} \sum_{c \in C} s_c \\
&\quad +\; W_{\text{chg}} \sum_{l \in L} \sum_{d \in D} \left(\kappa_l c^{\text{intra}}_{l, d} + \gamma_{\text{seq}} \sum_{i \in I_{\text{stage}(l)}} c^{\text{inter}}_{i, l, d}\right) \;+\; W_{\text{stab}} \sum_{d = t_0}^{H - 1} \sum_{i, l} \delta_{i, l, d} \;+\; W_{\text{wip}} \sum_{i, d} g_{i, d}
\end{aligned}$$

where $\tilde{w}_o$ combines strategic priority weight $w_o$ and tier emphasis, $\gamma_{\text{seq}} = 10$ converts inter-day campaign switches to equivalent unit scale, and $W_{\text{wip}} = 1$ serves as a tie-breaker preventing superfluous early `SF` overproduction when not needed by `FG` orders.

By varying the hyperparameter vector $\Theta = (q, W_{\text{short}}, W_{\text{fair}}, W_{\text{chg}}, W_{\text{stab}})$, the engine generates **three actionable Pareto trade-off schedules** for ERP planners:

| Schedule Scenario | Arrival Quantile $q$ | Priority & SLA Weight $W_{\text{short}}$ | ODM Fairness Weight $W_{\text{fair}}$ | Changeover Weight $W_{\text{chg}}$ | Stability Weight $W_{\text{stab}}$ | Managerial Intent |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **Option A (`VIP-First & Risk-Averse`)** | **$P_{90}$** | **High (`120`, VIP $2\times$)** | Low (`15`) | Moderate (`12`) | Low (`4`) | Shields flagship `VIP` orders against severe tail delays ($P_{90}$) and high SLA penalties, accepting lower `ECO`/`STD` fill rates. |
| **Option B (`Balanced & ODM-Fair` — Recommended)** | **$P_{80}$** | **Balanced (`80`)** | **Very High (`220`)** | Moderate (`18`) | Moderate (`12`) | Balances $P_{80}$ delay protection with strict contractual ODM $\epsilon$-fairness across all customer tiers and reasonable shop-floor stability. |
| **Option C (`Stability & Low-Changeover`)** | **$P_{80}$** | Moderate (`65`) | Moderate (`90`) | **Very High (`65`)** | **Very High (`45`)** | Minimizes model changeovers and line reassignments relative to the baseline plan, preserving kitting and labor shift continuity. |

---

## 5. Executive Business KPIs & Benchmark Baselines (`T1.4`)

### 5.1. Six Standardized Executive ERP KPIs (`src/kpi/evaluator.py`)
To evaluate schedules under **realized (or stress-tested) material arrivals**, every generated schedule is evaluated against six auditable business metrics:

1. **On-Time Delivery Rate ($\text{OTD}\%$, Overall and by Tier $c \in C$):**
   $$\text{OTD}\% = \frac{\sum_{o \in O} \text{ot}_o}{\sum_{o \in O} Q_o} \times 100\%, \qquad \text{OTD}_c\% = \frac{\sum_{o \in O_c} \text{ot}_o}{\sum_{o \in O_c} Q_o} \times 100\%$$
2. **Contractual SLA Late-Penalty Cost ($\text{Cost}_{\text{SLA}}, \$$):**
   $$\text{Cost}_{\text{SLA}} = \sum_{o \in O} \pi_o \cdot (Q_o - \text{ot}_o)$$
   *(Financial value created is reported directly as $\Delta \text{Cost}_{\text{SLA}} = \text{Cost}^{\text{baseline}}_{\text{SLA}} - \text{Cost}^{\text{option}}_{\text{SLA}}$).*
3. **Shared-BOM Bottleneck Utilization ($\text{Util}_{\text{BOM}}\%$) & Total Holding Cost ($\text{Cost}_{\text{hold}}, \$$):**
   $$\text{Util}_{\text{BOM}}\% = \frac{\sum_{k \in I_{\text{shared}}} \sum_{t=0}^{H-1} \text{Consumed}_{k, t}}{\sum_{k \in I_{\text{shared}}} \text{Sup}_{k, H-1}} \times 100\%, \qquad \text{Cost}_{\text{hold}} = \sum_{k \in I} \sum_{d=0}^{H-1} h_k \cdot \text{Inv}_{k, d}$$
   where $I_{\text{shared}}$ denotes components appearing in $\ge 2$ parent BOM recipes (e.g., `DRV_IC`, `PWR_BRD`, `PANEL_MOD_55`, `PCBA_MAIN_4K`) and $\text{Inv}_{k, d}$ is end-of-day inventory on day $d$.
4. **Total Model Changeovers ($N_{\text{chg}}$) & Capacity Units Lost:**
   $$N_{\text{chg}} = \sum_{l \in L} \sum_{d \in D} c^{\text{intra}}_{l, d} + \sum_{l \in L} \sum_{d = 1}^{H - 1} \sum_{i \in I_{\text{stage}(l)}} c^{\text{inter}}_{i, l, d}, \qquad \text{CapLost} = \sum_{l \in L} \sum_{d \in D} \kappa_l c^{\text{intra}}_{l, d}$$
5. **Schedule Stability Index ($\text{SSI}\%$):**
   $$\text{SSI}\% = \begin{cases} 100\%, & \text{if } \sum_{d \ge t_0} \sum_{i, l} \big(x_{i, l, d} + x^{\text{base}}_{i, l, d}\big) = 0, \\[6pt] \left(1 - \dfrac{\sum_{d = t_0}^{H - 1} \sum_{i, l} |x_{i, l, d} - x^{\text{base}}_{i, l, d}|}{\sum_{d = t_0}^{H - 1} \sum_{i, l} \big(x_{i, l, d} + x^{\text{base}}_{i, l, d}\big)}\right) \times 100\%, & \text{otherwise.} \end{cases}$$
   Normalized strictly to $[0\%, 100\%]$, where $100\%$ indicates zero deviation from the baseline production plan.
6. **Automated Solver Turnaround Runtime ($T_{\text{solve}}$, seconds):**
   Wall-clock execution time of Layer 1 + Layer 2 (`max_time_in_seconds <= 15.0`s in interactive DSS mode), benchmarked against the industry baseline of $3.5\text{–}4.0$ hours of manual cross-departmental ERP/Excel rescheduling.

### 5.2. Three Mandatory Benchmark Baselines (`src/solver/baselines.py`)
1. **Baseline 1 — `FCFS` (First-Come, First-Served Rule-Based Dispatching):** Processes orders strictly in ascending `order_id` sequence; greedily schedules required Stage-1 `SF` subassemblies and Stage-2 `FG` units on the earliest available compatible lines whenever materials are physically on hand, ignoring priority weights, ODM fairness, and future shared-BOM contention.
2. **Baseline 2 — `EDD / VIP-Priority Dispatching` (Heuristic ERP Shop-Floor Rule):** Sorts orders lexicographically by `(customer_tier_rank, due_day, -priority_weight)` and greedily allocates shared components and line capacities. Demonstrates how greedy VIP-first rules starve `STD`/`ECO` accounts and suffer sub-optimal multi-stage staging compared to global CP-SAT optimization.
3. **Baseline 3 — `Naive Deterministic CP-SAT (Point Forecast)`:** Runs the exact two-stage CP-SAT optimization engine using **point-forecast arrival days** ($P_{50}$ / nominal planned arrival without tail buffer) and without risk-buffered availability windows. When evaluated against realized tail delays ($P_{80}/P_{90}$ or ASN delay shocks), materials promised to early `SF`/`FG` runs fail to arrive on time, causing cascading shop-floor execution stalls and elevated realized SLA penalties.

### 5.3. Layer 3 Deterministic AI Safety Architecture (`src/explain/trade_off_narrator.py`)
In compliance with enterprise ERP auditability standards, **all schedules, material balances, and KPI tables are computed exclusively by CP-SAT and `evaluator.py`**. Layer 3's default `trade_off_narrator.py` synthesizes structured natural-language executive recommendations deterministically from verified KPI deltas (100% offline-capable, zero hallucination risk), while treating any external LLM API strictly as an optional prose-polishing layer locked to read-only verified metrics.
