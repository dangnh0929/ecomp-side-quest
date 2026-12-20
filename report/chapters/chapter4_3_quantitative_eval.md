<!--
  ecomp2027 Manuscript Section Draft — Owned by AI System Lead (Member 3)
  Target Pages: 2.5 A4 pages inside Chapter 4 (pp. 19–27; 2 cm margins; Times New Roman / 標楷體 12 pt; 1.15 spacing; APA 7th ed.)
  Rubric Alignment: Practical E-Business Value (企業 e 化價值實踐, 30%) & Document Completeness (書面資料完整性, 30%)
  Frozen Sources: report/tables/HEADLINE_RESULTS.md, benchmark_demo_stories.csv, benchmark_rolling_30d_summary.csv,
                  negotiation_sensitivity.csv, benchmark_scalability.csv; Figures 4.X, 4.Y, 4.Z (300-DPI PNGs in report/figures/).
  Data Compliance: All quantitative benchmarks herein derive exclusively from publicly calibrated synthetic ODM TV
                   manufacturing datasets containing zero confidential corporate records (ecomp2027 compliance).
-->

## 4.3 Quantitative Cost Savings vs. Legacy SAP & Enterprise ROI (量化成本節省效益與企業 e 化價值評估)

To rigorously quantify the **Practical E-Business Value (`企業 e 化價值實踐`, 30% rubric)** of our AI-APS Companion DSS, we executed an automated, reproducible benchmark suite (`src/kpi/run_benchmarks.py`) comparing **five scheduling methods**—the realized **Original SAP Production Plan / Legacy SAP Static Baseline**, **FCFS**, and **AI Options A, B, and C**—across five progressively demanding stress suites: three targeted showcase disruption stories (**Stories A–C**), the official 84-day four-workbook **`data_2`** factory dataset (`56,355` TVs, `82` full-container shipments), and a **30-day rolling daily simulation** at full ODM scale (**`110,000` TVs/month** subjected to five scheduled exogenous material delay shocks).

---

### 4.3.1 Cross-Scenario Financial Disruption Cost Breakdown (跨情境財務損失拆解分析)

Table 4.Z consolidates the frozen headline results across all five benchmark suites (`report/tables/HEADLINE_RESULTS.md`), while Figure 4.X decomposes total disruption cost into its three auditable monetary components: **Economic Changeover Cost** (`~$17,000`/switch), **Contractual SLA Late Penalty**, and **WIP/Inventory Holding Cost**.

**Table 4.Z.** *Master Quantitative Benchmark Summary: Recommended AI `Option B` vs. Realized Legacy SAP Baseline (`report/tables/HEADLINE_RESULTS.md`).*

| Benchmark Suite (Synthetic Calibrated ODM Datasets) | `Option B` OTD% (Delta vs. SAP) | `SAP Static` Total Cost (USD) | `Option B` Total Cost (USD) | **Net Cost Saved vs. SAP (USD)** | **Cost Reduction (%)** | Solver Runtime |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Story A:** Client A 65" Delayed `+2d` (`5,300` TVs) | `100.00%` (`+7.00 pp`) | `$44,449.30` | `$20,889.70` | **`$23,559.60`** | **`+53.00%`** | `0.66s` |
| **Story B:** Urgent Client C Penalty (`4,300` TVs) | `100.00%` (`+22.02 pp`) | `$60,377.44` | `$36,721.79` | **`$23,655.65`** | **`+39.18%`** | `0.98s` |
| **Story C:** Shared-BOM Port Shock (`4,500` TVs) | `55.56%` (`+11.78 pp`) | `$140,958.33` | `$31,849.46` | **`$109,108.87`** | **`+77.41%`** | `1.32s` |
| **Official `data_2`** (84-Day, `56,355` TVs, `82` Shipments) | `89.97%` (`+10.00 pp`) | `$3,958,290.30` | `$2,329,749.98` | **`$1,628,540.32`** | **`+41.14%`** | `8.37s` |
| **30-Day Rolling** (`110,000` TVs/mo, 5 Delay Shocks) | **`96.57%` (`+6.98 pp`)** | `$825,984.82` | `$114,943.19` | **`$711,041.63`** | **`+86.08%`** | `mean 2.50s` (`p95 3.37s`) |

![Figure 4.X: Total Financial Disruption Cost Breakdown — Legacy SAP vs. AI-APS Options](../figures/fig4_x_cost_breakdown.png)

**Figure 4.X.** *Total Financial Disruption Cost Breakdown (`Changeover Cost` + `Contractual SLA Penalty` + `WIP Holding Cost`) Across (a) Official 84-Day `data_2` and (b) 30-Day Rolling `110,000`-TV/Month Factory Benchmarks (`300-DPI`, `report/figures/fig4_x_cost_breakdown.png`).*

Three structural financial findings stand out in Figure 4.X and Table 4.Z:
1. **Changeover Consolidation Drives the Largest Margin Recovery:** On the 84-day official `data_2` dataset, executing the weekly `Original SAP Production Plan` under realized Day 5 material updates triggers **`194` line switches (`$3,298,000.00`)** alongside `$571,876.50` in SLA penalties and `$88,413.80` in holding costs (`$3,958,290.30` total). Naive `FCFS` dispatching degrades performance further to `$5,102,241.34` (`233` switches, `-28.9%`). By contrast, AI `Option B` consolidates multi-day campaigns to **cut line switches exactly in half (`194` $\to$ `97`)**, eliminating **`$1,649,000.00`** in switching waste and lowering total disruption cost to **`$2,329,749.98` (`+41.14%` savings)**. Across the 30-day rolling `110,000`-TV/month benchmark, `Option B` reduces cumulative switches from **`42` $\to$ `2`** (`$714,000` $\to$ `$34,000`) and cuts SLA penalties by `65.3%` (`$28,635.00` $\to$ `$9,941.50`), delivering **`$711,041.63` (`+86.08%`)** in single-month cost savings while maintaining a **`91.98%` Schedule Stability Index (`SSI%`)**.
2. **Resilience Under Catastrophic Shared-BOM Shocks (`Story C`):** When simultaneous port congestion (`+4d` on shared `RM_DRV_IC`) and customs clearance (`+3d` on `RM_PANEL_65`) make 100% OTD physically impossible, legacy static SAP burns `$102,000.00` across `6` fragmented switches (`$140,958.33` total loss, `43.78%` OTD). Soft ODM $\epsilon$-fairness ensures `Option B` never crashes with `INFEASIBLE`, eliminates all superfluous switches (`0` switches = `$0.00`), pushes Shared-BOM utilization to **`100.0%`** (vs. `83.64%` SAP), and cuts financial loss by **`$109,108.87` (`+77.41%`)**.
3. **Actionable Pareto Differentiation Across Options A, B, and C:** Managers can explicitly choose between `Option A` (maximizing VIP OTD to `100.0%` in rolling tests at `$307,838.59`), `Option B` (globally minimum total cost `$114,943.19`), and `Option C` (prioritizing low changeover churn under client negotiation).

---

### 4.3.2 Multi-Tier Delivery Fairness Under Pre-Delivery Buffers (交前檢驗/報關緩衝下之分級準交表現)

Because real ODM television plants must protect high-volume `VIP` accounts (`60k–70k` units/month) without starving mid-tier (`STD`) and small (`ECO`) accounts (`10k–20k` units/month), Figure 4.Y evaluates buffer-enforced OTD (`7`-day QC testing + customs clearance, `partial_allowed = 0`) across customer tiers.

![Figure 4.Y: Pre-Delivery Buffer-Enforced OTD% Across Big (VIP) vs. Mid/Small ODM Clients](../figures/fig4_y_otd_big_vs_small.png)

**Figure 4.Y.** *Buffer-Enforced On-Time Delivery Rate (`OTD%`) Across Overall, Big (`VIP`), Mid (`STD`), and Small (`ECO`) ODM Clients on (a) Official 84-Day `data_2` and (b) 30-Day Rolling `110,000`-TV/Month Benchmarks (`300-DPI`, `report/figures/fig4_y_otd_big_vs_small.png`).*

As Figure 4.Y confirms, legacy static SAP and `FCFS` systematically fail multi-tier service obligations: on `data_2`, `SAP Static` leaves `STD` accounts at just `69.54%` OTD (`79.97%` overall, `71/82` full shipments on time = `86.59%`), while `FCFS` collapses `ECO` accounts to `54.66%`. AI `Option B` lifts overall unit OTD by **`+10.00 pp`** (`89.97%`) and full-shipment count OTD to **`92.68%` (`76/82` shipments)** while raising **every single client tier simultaneously** (`VIP`: `84.20%` $\to$ `86.41%`; `STD`: `69.54%` $\to$ **`86.92%`** [`+17.38 pp`]; `ECO`: `80.70%` $\to$ **`97.73%`** [`+17.03 pp`]). Likewise, in the 30-day `110,000`-TV/month rolling benchmark, `Option B` elevates overall OTD from `89.59%` $\to$ **`96.57%` (`+6.98 pp`)**, lifting Big Client (`VIP`) OTD by `+12.62 pp` (`82.38%` $\to$ **`95.00%`**) while holding `STD` at **`97.92%`** and `ECO` at **`100.0%`**.

---

### 4.3.3 Negotiation ROI, Scalability & Practical Enterprise E-Business Value (協商投資報酬、高吞吐效能與企業實務價值)

Figure 4.Z synthesizes the two remaining pillars of enterprise readiness: **commercial negotiation leverage** and **high-volume interactive runtime scalability**.

![Figure 4.Z: Negotiation Cost-Saving Crossover & High-Volume Solver Runtime Scalability](../figures/fig4_z_negotiation_and_scalability.png)

**Figure 4.Z.** *(a) Client Negotiation Cost-Saving Crossover Curve Under `$17,000` 65"$\leftrightarrow$55" Switching Pressure and (b) CP-SAT Wall-Clock Runtime Scalability Across `3.8k → 110k` TVs/Month via Auto Lot-Scaling $L$ (`300-DPI`, `report/figures/fig4_z_negotiation_and_scalability.png`).*

Together, Figures 4.X–4.Z establish four concrete enterprise ROI takeaways for ODM electronics manufacturers:
1. **Multi-Million-Dollar Annual Disruption Avoidance:** Scaling either the conservative quarterly `data_2` savings (`$1.63M` per 84-day horizon) or the 30-day `110,000`-TV/month rolling savings (`$711k/month`) indicates **multi-million-dollar annual operating margin protection per manufacturing site**, complemented by **`$16,980.00`** saved per single negotiated `+3`-day client extension that averts an unnecessary `$17,000` line changeover (Figure 4.Z-a).
2. **`3,113×` Planner Productivity Acceleration:** Automatic lot-scaling (`L = 1` $\to$ `L = 100`) keeps wall-clock CP-SAT turnaround strictly below the `5.0s` interactive Web SLA across a nearly `30×` jump in production volume—solving `110,000` TVs/month in **`4.05 seconds`** (`mean 2.50s / p95 3.37s` across 30 rolling days, Figure 4.Z-b). Replacing `3.5–4.0 hours` of daily manual SAP/Excel rework reclaims **~900–1,000 planner-hours per year** per plant while allowing rapid live client negotiation during morning stand-ups.
3. **High Shop-Floor Stability & Zero-Risk SAP Companion Deployment:** Achieving `91.98%` `SSI%` prevents kitting and shift-roster chaos on the shop floor, while the non-invasive two-tier 4-workbook interface (`ADR 0002–0003`) and zero-LLM deterministic narrator enable rapid enterprise pilot rollouts alongside existing SAP PP/MRP systems without costly ERP core customization.
4. **Synthetic Data Compliance Disclosure (`ecomp2027`):** In strict accordance with CERPS organizer guidelines, all experimental tables (`report/tables/*.csv`) and 300-DPI charts (`report/figures/*.png`) reported in Chapter 4 were generated exclusively from publicly calibrated synthetic ODM TV manufacturing datasets containing zero confidential corporate records.
