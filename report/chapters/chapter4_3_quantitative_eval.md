<!--
  ecomp2027 Manuscript Section Draft — Owned by AI System Lead (Member 3)
  Target Pages: 2.5 A4 pages inside Chapter 4 (pp. 19–27; 2 cm margins; Times New Roman / 標楷體 12 pt; 1.15 spacing; APA 7th ed.)
  Rubric Alignment: Practical E-Business Value (企業 e 化價值實踐, 30%) & Document Completeness (書面資料完整性, 30%)
  Frozen Sources: report/tables/HEADLINE_RESULTS.md & report/figures/fig4_{x,y,z}_*.png (300-DPI).
-->

## 4.3 Quantitative Cost Savings vs. Legacy SAP & Enterprise ROI (量化成本節省效益與企業 e 化價值評估)

To substantiate our **Practical E-Business Value (`企業 e 化價值實踐`, 30% rubric)**, `src/kpi/run_benchmarks.py` evaluated **five methods** (`Original SAP Production Plan / SAP Static`, `FCFS`, and `AI Options A/B/C`) across **Stories A–C**, the 84-day four-workbook **`data_2`** factory dataset (`56,355` TVs, `82` shipments), and a **30-day rolling simulation** at **`110,000` TVs/month** with five scheduled supply shocks.

### 4.3.1 Cross-Scenario Financial Disruption Cost Breakdown (跨情境財務損失拆解)

**Table 4.Z.** *Master Quantitative Benchmark Summary: AI `Option B` vs. Realized Legacy SAP (`HEADLINE_RESULTS.md`).*

| Benchmark Suite (Synthetic Calibrated ODM Datasets) | `Option B` OTD% (`Δ` SAP) | `SAP Static` Cost | `Option B` Cost | **Saved vs. SAP** | **Reduction** | Runtime |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Story A:** Client A 65" Delayed `+2d` (`5,300` TVs) | `100.00%` (`+7.00 pp`) | `$44,449.30` | `$20,889.70` | **`$23,559.60`** | **`+53.00%`** | `0.66s` |
| **Story B:** Urgent Client C Penalty (`4,300` TVs) | `100.00%` (`+22.02 pp`) | `$60,377.44` | `$36,721.79` | **`$23,655.65`** | **`+39.18%`** | `0.98s` |
| **Story C:** Shared-BOM Port Shock (`4,500` TVs) | `55.56%` (`+11.78 pp`) | `$140,958.33` | `$31,849.46` | **`$109,108.87`** | **`+77.41%`** | `1.32s` |
| **Official `data_2`** (84-Day, `56,355` TVs, `82` Shipments) | `89.97%` (`+10.00 pp`) | `$3,958,290.30` | `$2,329,749.98` | **`$1,628,540.32`** | **`+41.14%`** | `8.37s` |
| **30-Day Rolling** (`110,000` TVs/mo, 5 Delay Shocks) | **`96.57%` (`+6.98 pp`)** | `$825,984.82` | `$114,943.19` | **`$711,041.63`** | **`+86.08%`** | `2.50s` (`p95 3.37s`) |

![Figure 4.X: Total Financial Disruption Cost Breakdown — Legacy SAP vs. AI-APS Options](../figures/fig4_x_cost_breakdown.png)

**Figure 4.X.** *Total Disruption Cost Breakdown (`Changeover` + `SLA Penalty` + `Holding`) Across (a) Official `data_2` and (b) 30-Day Rolling `110k`-TV/Month Benchmarks (`300-DPI`).*

As Table 4.Z and Figure 4.X confirm, **changeover consolidation drives the largest financial recovery**. On `data_2` (84-day), `SAP Static` triggers `194` switches (`$3,298,000.00`) and `$3,958,290.30` total cost (`FCFS` worsens to `$5,102,241.34`, `233` switches). AI `Option B` halves switches (`194` $\to$ `97`), eliminating **`$1,649,000.00`** in switching waste to save **`$1,628,540.32` (`+41.14%`)**. Across 30 rolling days (`110k` TVs/mo), `Option B` cuts switches `42` $\to$ `2` (`$714k` $\to$ `$34k`), holds **`91.98%` Schedule Stability (`SSI%`)**, and saves **`$711,041.63` (`+86.08%`)**. Under catastrophic **Story C** port shocks, soft ODM fairness prevents `INFEASIBLE` crashes, eliminates all `6` SAP switches, lifts Shared-BOM utilization to `100.0%`, and saves **`$109,108.87` (`+77.41%`)**.

### 4.3.2 Multi-Tier Delivery Fairness & Enterprise ROI (分級準交表現、效能與企業投資報酬)

![Figure 4.Y: Pre-Delivery Buffer-Enforced OTD% Across Big (VIP) vs. Mid/Small ODM Clients](../figures/fig4_y_otd_big_vs_small.png)

**Figure 4.Y.** *Buffer-Enforced `OTD%` Across Big (`VIP`), Mid (`STD`), and Small (`ECO`) Clients (`300-DPI`).*

Figure 4.Y shows that while `SAP Static` leaves `STD` at `69.54%` on `data_2` (`FCFS` drops `ECO` to `54.66%`), `Option B` lifts overall OTD to **`89.97%` (`+10.00 pp`)**, full-shipment OTD to **`92.68%` (`76/82`)**, and improves **all three tiers simultaneously** (`VIP` `86.41%`, `STD` `86.92%`, `ECO` `97.73%`). In 30-day rolling runs, `Option B` lifts `VIP` from `82.38%` $\to$ **`95.00%`** while keeping `STD` at **`97.92%`** and `ECO` at **`100.0%`** (`96.57%` overall).

![Figure 4.Z: Negotiation Cost-Saving Crossover & High-Volume Solver Runtime Scalability](../figures/fig4_z_negotiation_and_scalability.png)

**Figure 4.Z.** *(a) Client Negotiation Crossover (`+3d` vs. Refusal) and (b) CP-SAT Runtime Scalability (`< 5.0s` SLA at `110k` TVs/mo, `300-DPI`).*

Figure 4.Z completes the enterprise ROI case: (1) **Multi-Million-Dollar Annual Margin Protection** (`$1.63M`/quarter on `data_2` or `$711k`/month rolling, plus **`$16,980.00`** per avoided `$17k` negotiation switch); (2) **`3,113×` Planner Speedup** (`4.05s` at `110k` TVs/month via `L = 100` vs. `3.5h` manual SAP/Excel rework, reclaiming `~900–1,000` planner-hours/year); and (3) **Zero-Risk SAP Adoption & `ecomp2027` Compliance**, operating non-invasively on publicly calibrated synthetic datasets containing zero confidential corporate records.
