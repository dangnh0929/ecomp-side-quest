<!--
  ecomp2027 Manuscript Section Draft — Owned by AI System Lead (Member 3)
  Target Pages: 2.5 A4 pages inside Chapter 4 (pp. 19–27; 2 cm margins; Times New Roman / 標楷體 12 pt; 1.15 spacing; APA 7th ed.)
  Cross-Team Alignment: Matches Web App UI walkthrough screenshots in Section 4.1 (Member 2) and frozen tables in
                        report/tables/benchmark_demo_stories.csv, negotiation_sensitivity.csv, and HEADLINE_RESULTS.md.
  Data Compliance: All scenario tables and dollar figures derive from publicly calibrated synthetic datasets
                   containing zero confidential corporate records (ecomp2027 compliance).
-->

## 4.2 Daily Crisis & Negotiation Case Study (每日缺料危機排程與客戶交期協商個案分析)

Following the interactive Web Application walkthrough in Section 4.1 (`#/feed`, `#/schedule`, `#/what-if`, `#/report`), this section dissects two flagship operational scenarios from our frozen synthetic benchmark suite (`report/tables/benchmark_demo_stories.csv` and `negotiation_sensitivity.csv`) to demonstrate step-by-step how the AI-APS engine outperforms legacy static SAP scheduling and quantifies real-time commercial negotiation trade-offs.

---

### 4.2.1 Material Delay Order-Swap Walkthrough (缺料延遲換單排程演練)

#### Scenario Setup & Exogenous Delay Trigger (`Story A`)
Consider a high-pressure daily rescheduling event on a two-stage ODM TV production line pair—Stage-1 `SF_L1` (`2,000` units/day, `98%` yield, `1`-day inter-stage transfer lag) feeding Stage-2 `FG_L1` (`1,200` units/day, `98%` yield)—where switching between 65-inch and 55-inch television models incurs an economic changeover cost of **`$17,000.00` USD per switch**. Three firm full-container shipments (`5,300` TVs total, `partial_allowed = 0`) compete for `FG_L1`, and every shipment carries a mandatory **7-day pre-shipment random QC testing buffer** ($\tau^{\text{test}} = 7$ days):

- **`ORD_A_65` (`CLIENT_A`, `VIP`, `TV65_VIP`):** `2,000` units, raw vessel ETD Day `11` $\to$ effective assembly deadline $D^{\text{eff}} = \text{Day } 4$ (`$15`/unit SLA penalty, non-negotiable).
- **`ORD_A_65_2` (`CLIENT_A`, `VIP`, `TV65_VIP`):** `1,500` units, raw ETD Day `14` $\to$ $D^{\text{eff}} = \text{Day } 7$ (`$15`/unit SLA penalty).
- **`ORD_B_55` (`CLIENT_B`, `STD`, `TV55_STD`):** `1,800` units, raw ETD Day `11` $\to$ $D^{\text{eff}} = \text{Day } 4$ (`$18`/unit SLA penalty), backed by `2,500` ready `SF_55` subassemblies and `5,000` `RM_PANEL_55` panels already on hand on Day `0`.

At the morning rescheduling epoch ($t_0 = 0$), Logistics posts an exogenous upstream delay alert: **`PO_P65_1` (`RM_PANEL_65`, `4,000` units)** is delayed **`+2 days`** (`Vessel Delay`, moving arrival from Day `0` to Day `2`). Because `SF_65` starts with zero on-hand inventory and requires a `1`-day transfer lag to reach Stage 2, **no `TV65_VIP` unit can legally begin final assembly on `FG_L1` until Day `3`**.

#### Why Legacy Static SAP Fails vs. How AI-APS Executes the Optimal Swap
Under **Legacy Static SAP** (`SAP Static`), the nominal weekly release sorts orders by raw delivery ETD (tying `ORD_A_65` and `ORD_B_55` at Day `11`) and breaks the conflict by **total client volume** (`CLIENT_A` `3,500` units $>$ `CLIENT_B` `1,800` units), locking `TV65_VIP` first without modeling either the 7-day QC buffer or the `$17,000` switching penalty. When realized shop-floor execution (`simulate_realized_execution()`) hits the `+2`-day `RM_PANEL_65` delay, `FG_L1` starves waiting for `SF_65`, fragments assembly across **2 model changeovers (`$34,000.00`)**, and pushes `CLIENT_B`'s 55-inch shipment past its Day `4` QC assembly cutoff—dropping `STD` OTD to `79.39%`, incurring **`$6,678.00`** in contractual SLA penalties, and driving total disruption cost to **`$44,449.30`**.

In contrast, **AI-APS (`Option B` — Recommended)** detects the material-gated blockage across the two-stage BOM immediately and solves to proven **`OPTIMAL`** in **`0.66 seconds`**:
1. **Defer Material-Blocked VIP Order:** Postpones `ORD_A_65` (`TV65_VIP`) cleanly until `SF_65` clears transfer lag on Day `3`, eliminating idle line starvation.
2. **Promote Material-Ready Order:** Pulls `ORD_B_55` (`CLIENT_B`, `TV55_STD`, `1,800` units) immediately onto `FG_L1` on Days `0–1`, completing final assembly three days ahead of its Day `4` QC testing cutoff (`100.0%` STD OTD).
3. **Batch 65-Inch Campaign:** Executes a single 55" $\to$ 65" changeover (`$17,000.00`) and runs both `ORD_A_65` and `ORD_A_65_2` (`3,500` units) consecutively, delivering **`100.00%` OTD (`3/3` full shipments)**, `$0.00` SLA penalty, and **`$20,889.70`** total cost—saving **`$23,559.60` (`+53.00%`)** vs. Legacy SAP (Table 4.X). On the full 84-day official `data_2` dataset (`56,355` TVs, `82` shipments, Day `5` alerts), this exact order-swap and campaign-batching mechanism defers material-blocked `ORD040`/`ORD027`, promotes ready `ORD013`/`ORD025`, halves line switches (`194` $\to$ `97`), and saves **`$1,628,540.32` (`+41.14%`)**.

**Table 4.X.** *Story A (`Client A 65" Delayed +2d`) Execution Comparison: Legacy SAP Static vs. AI-APS Options (`report/tables/benchmark_demo_stories.csv`).*

| Scheduling Method | Solver Status & Time | Overall / STD OTD% | Full Shipments On-Time | Line Switches | Changeover Cost (USD) | SLA Penalty (USD) | Holding Cost (USD) | Total Disruption Cost (USD) | Saved vs. SAP (USD / %) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Legacy SAP Static** | `HEURISTIC` (`0.09s`) | `93.00%` / `79.39%` | `2 / 3` (`66.67%`) | `2` | `$34,000.00` | `$6,678.00` | `$3,771.30` | `$44,449.30` | Baseline (`0.0%`) |
| **AI Option A** *(Strict VIP)* | `OPTIMAL` (`0.98s`) | `100.00%` / `100.00%` | `3 / 3` (`100.0%`) | `1` | `$17,000.00` | `$0.00` | `$3,895.89` | `$20,895.89` | `$23,553.41` (`+52.99%`) |
| **AI Option B** *(Recommended)* | `OPTIMAL` (`0.66s`) | **`100.00%` / `100.00%`** | **`3 / 3` (`100.0%`)** | **`1`** | **`$17,000.00`** | **`$0.00`** | **`$3,889.70`** | **`$20,889.70`** | **`$23,559.60` (`+53.00%`)** |
| **AI Option C** *(Low-Switch)* | `OPTIMAL` (`0.86s`) | `100.00%` / `100.00%` | `3 / 3` (`100.0%`) | `1` | `$17,000.00` | `$0.00` | `$3,889.58` | `$20,889.58` | `$23,559.72` (`+53.00%`) |

---

### 4.2.2 Client B vs. Client C Negotiation Trade-Off Analysis (客戶交期協商與權重鎖定權衡分析)

#### Commercial Tension Between Urgent Deadlines & `$17,000` Line Switches
When material delays compress multi-client capacity, pure mathematical rescheduling frequently hits a sharp commercial fork. In **Story B (`Story_B_Urgent_Negotiation`)**, where small `CLIENT_C` (`ORD_C_URG`, `1,000` units, `$45`/u penalty) collides with `CLIENT_B` (`ORD_B_STD1`, 3-day customs buffer) and `CLIENT_A` (`VIP`, 7-day QC buffer) under a `+2d` `RM_PANEL_65` customs delay, `SAP Static` incurs **`$60,377.44`** (`77.98%` OTD, `$23,675.00` penalty). `Option B` (`0.98s`) eliminates all penalties (`100.0%` OTD, `$36,721.79`, saving **`$23,655.65` / `+39.18%`**), yet still pays `$34,000.00` for `2` switches; conversely, `Option C` cuts switching to `1` (`$17,000.00`) only by accepting `$16,632.00` in STD penalties (`$36,134.85` total).

To prove how **Human-in-the-Loop deadline negotiation** breaks this cost ceiling, Table 4.Y summarizes our frozen `4 × 3` negotiation sensitivity sweep (`report/tables/negotiation_sensitivity.csv`) on a canonical 65"$\leftrightarrow$55" bottleneck: `CLIENT_B`'s 55-inch order (`ORD_B1`, `1,000` units, due Day `1`, `$22,000` contractual SLA penalty) sits directly between two non-negotiable 65-inch VIP orders (`ORD_A1` Day `0` and `ORD_C1` Day `3` on `FG_L1`, `1,000` units/day, `$17,000` per switch).

**Table 4.Y.** *Negotiation Decision Regimes on `ORD_B1` (`CLIENT_B`, 55") Between `CLIENT_A` & `CLIENT_C` (65") (`report/tables/negotiation_sensitivity.csv`).*

| Commercial Decision Regime (`#/what-if` Input) | Extension / Weight / Lock | Overall / Client B OTD% | Line Switches | Changeover Cost (USD) | SLA Penalty (USD) | Holding Cost (USD) | Total Cost (USD) | Net Saving vs. Refusal / Baseline |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1. Unnegotiated Baseline** | `+0d` / `1.0x` / `False` | `66.67%` / `0.0%` | `0` | `$0.00` | `$22,000.00` | `$450.00` | `$22,450.00` | `$11,990.00` / `$0.00` |
| **2. Partial Extension (Too Short)** | `+1d` or `+2d` / `1.0x` / `False` | `66.67%` / `0.0%` | `0` | `$0.00` | `$22,000.00` | `$450.00` | `$22,450.00` | `$11,990.00` / `$0.00` |
| **3. Client B Refuses (`Strict Lock`)** | `+0d` / `5.0x` / **`True`** | `100.0%` / `100.0%` | **`2`** | **`$34,000.00`** | `$0.00` | `$440.00` | **`$34,440.00`** | `$0.00` / `-$11,990.00` |
| **4. Negotiated Extension Accepted** | **`+3d`** / `1.0x` / `False` | **`100.0%` / `100.0%`** | **`1`** | **`$17,000.00`** | **`$0.00`** | **`$460.00`** | **`$17,460.00`** | **`+$16,980.00` / `+$4,990.00`** |

Three clear managerial insights emerge from Table 4.Y (each row solved to `OPTIMAL` in `0.07s–0.12s`):
- **Non-Linear Extension Threshold (`+1d/+2d` vs. `+3d`):** Asking `CLIENT_B` for only `+1` or `+2` days yields zero savings because `ORD_C1` (Day `3`) still splits the 65-inch campaign. Only a **`+3`-day extension** (moving `ORD_B1` to Day `4`) clears the campaign boundary, unlocking **`100.0%` OTD** with just **1 switch (`$17,000.00`)** and cutting total cost to **`$17,460.00`**.
- **Exact Cost of Refusal (`strict_lock = True`):** If `CLIENT_B` declines an extension and insists on contractual delivery, engaging `strict_lock` (`5.0x` weight) immediately forces a 65" $\to$ 55" $\to$ 65" round-trip re-tooling (`2` switches = `$34,000.00`), pushing total cost to **`$34,440.00`**. Thus, a single successful 5-minute negotiation phone call saves **`$16,980.00`** vs. refusal and **`$4,990.00`** vs. accepting the `$22,000` SLA penalty.
- **Zero-Hallucination Executive Transparency:** Below is the exact four-bullet deterministic output produced offline by `src/explain/trade_off_narrator.py` and displayed on Member 2's Web App screens (`#/schedule` & `#/what-if`):

> **Deterministic AI-APS Decision Briefing (`trade_off_narrator.py` — Zero-LLM Verified Output)**
> - **Trigger:** `RM_PANEL_65` (`PO_P65_1`) delayed `+2d` [`Vessel Delay`].
> - **Action:** AI rescheduler deferred material-gated `ORD_A_65` (`CLIENT_A` / `TV65_VIP`, Day `0` $\to$ Day `3`) and promoted material-ready `ORD_B_55` (`CLIENT_B` / `TV55_STD`, pulled to Day `0`) onto `FG_L1` while batching the 65-inch campaign (`ORD_A_65` + `ORD_A_65_2`) to curb changeover losses.
> - **Cost Impact (`Option B` vs. `SAP Static`):** Total disruption cost `$20,889.70` (Changeover `$17,000.00` [`1` switch] + Contract Penalty `$0.00` + Holding `$3,889.70`) — saves **`$23,559.60` (`+53.0%`)** [Changeover delta: `+$17,000.00`, Penalty delta: `+$6,678.00`], delivering **`100.0%` OTD (`+7.0 pp`)** in `0.66s`.
> - **Negotiation Advice (`ORD_B1` Counterfactual):** Request a **`+3`-day** deadline extension from `CLIENT_B` on `ORD_B1` (`TV55_STD`) to save **`$16,980.00`** vs. refusal (Changeover saving: `$17,000.00` [`1` switch avoided], achieving `100.0%` OTD at `$17,460.00` total cost); if the client refuses, toggle `strict_lock` (`5x` weight) to protect delivery at `$34,440.00`.
