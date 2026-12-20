<!--
  ecomp2027 Manuscript Section Draft — Owned by AI System Lead (Member 3)
  Target Pages: 2.5 A4 pages inside Chapter 4 (pp. 19–27; 2 cm margins; Times New Roman / 標楷體 12 pt; 1.15 spacing; APA 7th ed.)
  Cross-Team Alignment: Matches Web App UI walkthrough screenshots in Section 4.1 (Member 2) and frozen tables in
                        report/tables/benchmark_demo_stories.csv, negotiation_sensitivity.csv, and HEADLINE_RESULTS.md.
-->

## 4.2 Daily Crisis & Negotiation Case Study (每日缺料危機排程與客戶交期協商個案分析)

Following the Web App walkthrough in Section 4.1 (`#/feed`, `#/schedule`, `#/what-if`, `#/report`), this section traces two flagship scenarios from our frozen synthetic suite (`benchmark_demo_stories.csv` and `negotiation_sensitivity.csv`) showing how AI-APS outperforms static SAP and quantifies live client negotiation.

---

### 4.2.1 Material Delay Order-Swap Walkthrough (缺料延遲換單排程演練)

In **Story A (`Story_A_Delay_Swap`)**, Stage-1 `SF_L1` (`2,000`/day, `98%` yield, `1`-day transfer lag) feeds Stage-2 `FG_L1` (`1,200`/day, `98%` yield) at **`$17,000.00` USD per 65"$\leftrightarrow$55" switch**. Three full-container shipments (`5,300` TVs, `partial_allowed = 0`) all enforce a **7-day pre-shipment QC testing buffer**: `ORD_A_65` (`CLIENT_A`, `VIP`, `TV65_VIP`, `2,000` units, ETD Day `11` $\to$ $D^{\text{eff}} = \text{Day } 4$, `$15`/u), `ORD_A_65_2` (`1,500` units, ETD Day `14` $\to$ Day `7`), and `ORD_B_55` (`CLIENT_B`, `STD`, `TV55_STD`, `1,800` units, ETD Day `11` $\to$ Day `4`, `$18`/u, with `2,500` `SF_55` ready on Day `0`). On Day `0`, Logistics reports **`PO_P65_1` (`RM_PANEL_65`) delayed `+2 days`** (`Vessel Delay`, ETA Day `2`). Because `SF_65` has zero stock and a `1`-day lag, `TV65_VIP` assembly is blocked until **Day `3`**.

**Legacy Static SAP** breaks the Day `11` ETD tie by client volume (`CLIENT_A` `3,500` $>$ `CLIENT_B` `1,800`) without modeling the 7-day QC buffer or `$17,000` switch cost. Under realized execution, `FG_L1` starves waiting for `SF_65`, incurs **`2` switches (`$34,000.00`)**, misses `CLIENT_B`'s Day `4` QC cutoff (`79.39%` STD OTD, `$6,678.00` SLA penalty, `$3,771.30` holding), and totals **`$44,449.30`**. Conversely, **AI `Option B`** solves to **`OPTIMAL`** in **`0.66s`**: it defers material-blocked `ORD_A_65` until Day `3`, **promotes ready `ORD_B_55` onto Days `0–1`**, and batches `ORD_A_65` + `ORD_A_65_2` into one unbroken 65-inch campaign—cutting switches `2` $\to$ `1`, eliminating all penalties (`$0.00`), reaching **`100.00%` OTD (`3/3` shipments)**, and lowering total cost to **`$20,889.70`** (saving **`$23,559.60` / `+53.00%`**, Table 4.X). On the 84-day `data_2` dataset (`56,355` TVs, Day `5` alerts), this same swap mechanism defers `ORD040`/`ORD027`, promotes `ORD013`/`ORD025`, halves switches (`194` $\to$ `97`), and saves **`$1,628,540.32` (`+41.14%`)**.

**Table 4.X.** *Story A (`Client A 65" Delayed +2d`) Execution Comparison (`report/tables/benchmark_demo_stories.csv`).*

| Scheduling Method | Status (`Time`) | Overall / STD OTD% | Shipments On-Time | Switches | Changeover (USD) | SLA Penalty (USD) | Holding (USD) | Total Cost (USD) | Saved vs. SAP |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Legacy SAP Static** | `HEURISTIC` (`0.09s`) | `93.00%` / `79.39%` | `2/3` (`66.67%`) | `2` | `$34,000.00` | `$6,678.00` | `$3,771.30` | `$44,449.30` | Baseline |
| **AI Option A** *(Strict VIP)* | `OPTIMAL` (`0.98s`) | `100.00%` / `100.0%` | `3/3` (`100.0%`) | `1` | `$17,000.00` | `$0.00` | `$3,895.89` | `$20,895.89` | `$23,553.41` (`+52.99%`) |
| **AI Option B** *(Recommended)* | `OPTIMAL` (`0.66s`) | **`100.00%` / `100.0%`** | **`3/3` (`100.0%`)** | **`1`** | **`$17,000.00`** | **`$0.00`** | **`$3,889.70`** | **`$20,889.70`** | **`$23,559.60` (`+53.00%`)** |
| **AI Option C** *(Low-Switch)* | `OPTIMAL` (`0.86s`) | `100.00%` / `100.0%` | `3/3` (`100.0%`) | `1` | `$17,000.00` | `$0.00` | `$3,889.58` | `$20,889.58` | `$23,559.72` (`+53.00%`) |

---

### 4.2.2 Client B vs. Client C Negotiation Trade-Off Analysis (客戶交期協商與權重鎖定權衡分析)

In **Story B**, urgent small `CLIENT_C` (`$45`/u penalty) collides with `CLIENT_B` and `CLIENT_A` under a `+2d` customs delay: `Option B` (`0.98s`) cuts `SAP Static`'s `$60,377.44` (`$23,675.00` penalty) to **`$36,721.79`** (`100.0%` OTD, saving **`$23,655.65` / `+39.18%`**) but still pays `2` switches (`$34,000.00`), while `Option C` saves one switch only by incurring `$16,632.00` in STD penalties (`$36,134.85` total). Table 4.Y (`negotiation_sensitivity.csv`) proves how client negotiation breaks this ceiling when `ORD_B1` (`CLIENT_B`, 55", due Day `1`, `$22,000` SLA penalty) sits between 65" VIP runs `ORD_A1` (Day `0`) and `ORD_C1` (Day `3`).

**Table 4.Y.** *Negotiation Decision Regimes on `ORD_B1` (`CLIENT_B`, 55") (`report/tables/negotiation_sensitivity.csv`).*

| Decision Regime (`#/what-if`) | Ext. / Wt. / Lock | Overall / B OTD% | Switches | Changeover | SLA Penalty | Holding | Total Cost | Saved vs. Refusal / Base |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1. Unnegotiated Baseline** | `+0d` / `1.0x` / `False` | `66.67%` / `0.0%` | `0` | `$0.00` | `$22,000.00` | `$450.00` | `$22,450.00` | `$11,990.00` / `$0.00` |
| **2. Partial Ext. (Binding)** | `+1d/+2d` / `1.0x` / `False` | `66.67%` / `0.0%` | `0` | `$0.00` | `$22,000.00` | `$450.00` | `$22,450.00` | `$11,990.00` / `$0.00` |
| **3. Client B Refuses (`Lock`)** | `+0d` / `5.0x` / **`True`** | `100.0%` / `100.0%` | **`2`** | **`$34,000.00`** | `$0.00` | `$440.00` | **`$34,440.00`** | `$0.00` / `-$11,990.00` |
| **4. Extension Accepted** | **`+3d`** / `1.0x` / `False` | **`100.0%` / `100.0%`** | **`1`** | **`$17,000.00`** | **`$0.00`** | **`$460.00`** | **`$17,460.00`** | **`+$16,980.00` / `+$4,990.00`** |

Solved to `OPTIMAL` in `0.07s–0.12s`, Table 4.Y reveals a sharp **non-linear threshold**: `+1d/+2d` fails to clear `ORD_C1` (Day `3`), whereas **`+3d`** (moving `ORD_B1` to Day `4`) consolidates both 65" orders first (`1` switch, `100.0%` OTD, **`$17,460.00`**)—saving **`$16,980.00`** vs. `strict_lock` refusal (`$34,440.00`, `2` switches) and **`$4,990.00`** vs. baseline. The offline narrator (`trade_off_narrator.py`) displays these verified deltas directly on `#/schedule` and `#/what-if`:

> **Deterministic AI-APS Decision Briefing (`trade_off_narrator.py` — Zero-LLM Verified Output)**
> - **Trigger:** `RM_PANEL_65` (`PO_P65_1`) delayed `+2d` [`Vessel Delay`].
> - **Action:** Deferred material-gated `ORD_A_65` (`CLIENT_A` / `TV65_VIP`, Day `0` $\to$ `3`) and promoted ready `ORD_B_55` (`CLIENT_B` / `TV55_STD`, pulled to Day `0`) onto `FG_L1` while batching the 65-inch campaign.
> - **Cost Impact (`Option B` vs. `SAP Static`):** Total cost `$20,889.70` (Changeover `$17,000.00` [`1` switch] + Penalty `$0.00` + Holding `$3,889.70`) — saves **`$23,559.60` (`+53.0%`)**, delivering **`100.0%` OTD (`+7.0 pp`)** in `0.66s`.
> - **Negotiation Advice (`ORD_B1`):** Request **`+3d`** from `CLIENT_B` to save **`$16,980.00`** vs. refusal (avoiding 1 × `$17,000` switch; `100.0%` OTD at `$17,460.00`); if refused, engage `strict_lock` (`5x` weight, `$34,440.00`).
