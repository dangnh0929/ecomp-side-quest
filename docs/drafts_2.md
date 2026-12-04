# Idea Analysis, Research Gap Audit & Dataset Evaluation for CERPS 2027

> **Last Updated:** 2026-12-04  
> **Submission Deadline (Both Links):** **2026-12-31** *(**27 days** remaining)*  
> **Reference Document:** `docs/drafts.md` (Ideation Thread Q1–Q7)

---

## Executive Summary

1. **Critical Finding Regarding the Two Competition Links:** The two URLs provided by the team **do not point to the same competition**. Instead, they represent **two distinct, parallel events** held on the same date (**2027-03-20**) at Feng Chia University (逢甲大學), organized by the Chinese Enterprise Resource Planning Society (CERPS, 中華企業資源規劃學會), with the same submission deadline (**2026-12-31**):
   - **Link 1 (`2027_icbderm_call_for_papers` — ICBDERP 2027):** An **International Academic & Practical Conference** requiring an **anonymous full paper (up to 20 pages)**, offering Best Paper Awards and **Fast Track Review to SCI/SSCI Q1 journals** (notably *Industrial Management & Data Systems - IMDS*). This event was not analyzed in `docs/drafts.md`.
   - **Link 2 (`ecomp2027` — 2027 E化系統創意應用競賽):** A **Student E-Business System Creative Application Competition** requiring **teams of 3–6 enrolled students**, a **named project report (up to 30 pages)**, and a mandatory **in-person live system demonstration** (worth 25% of the Final Round score).
2. **Evaluation of the Current Idea (Two-Stage Dynamic Production Rescheduling in ODM TV Manufacturing with Shared BOMs & Material Arrival Uncertainty):**
   - **Competition Fit:** Topic alignment is strong for both events (Tracks 01 & 03 of `ICBDERP 2027`; ERP/AI themes of `ecomp2027`). However, to score highly in `ecomp2027`, the current concept still lacks **business/ERP KPI translation** and an explicit **ERP module integration workflow**. Conversely, for `ICBDERP 2027`, the simplified MVP proposed in `docs/drafts.md` disconnects the ML prediction layer from the CP-SAT optimization layer and lacks rigorous academic benchmarking.
   - **Research Gap (Novelty):** At the Q1–Q6 level, the research gap is **insufficient**. Once elevated to the Q7 setting (*Two-stage `SF`–`FG` production + Shared-BOM component competition across ODM customers + process `yield` loss + uncertain material arrivals*), the project achieves a **strong Domain/Problem Gap**, yet still lacks a **Methodological Gap** because the current CP-SAT formulation treats material arrivals deterministically and ignores *schedule nervousness*. Upgrading to an **Uncertainty-Aware Predict-and-Reallocate** framework (*Quantile/Conformal Prediction* tightly coupled with *Risk-Aware Two-Stage CP-SAT* incorporating ODM fairness and schedule stability) closes this gap decisively.
3. **Verdict on the Two Candidate Datasets:**
   - **`https://zenodo.org/records/8392704` → NOT SUITABLE (~15% fit):** Models **ideal safety stock levels and cold-storage warehouse energy consumption** in a **pharmaceutical** supply chain. Its 60-day production schedule is fixed exogenously as a static input (`N_it.csv`), with no production lines, no two-stage BOM, no customer orders, and no historical Purchase Order (PO) arrival logs.
   - **`https://osf.io/sejb5/files/osfstorage` → NOT SUITABLE AS PRIMARY DATASET (~10% operational fit, plus `No License` copyright risk):** Contains **monthly U.S. macroeconomic industry-level data** (3-digit NAICS) processed via Stata/R scripts, with zero factory- or ERP-level entities. Only published maritime schedule delay statistics referenced in `Fromseaintelligence.xlsx` should be cited to calibrate realistic disruption bounds (3–8 days).
4. **Recommended Alternative Dataset Strategy (within the remaining 27 days):** Build an **Empirically-Grounded Composite Benchmark Dataset** combining **Microsoft AdventureWorks Manufacturing & Purchasing** (`MIT License` — multi-level shared BOMs, Work Orders, scrap/yield rates, vendor lead-time delays), **SynDelay (University of Cambridge, 2025)** / **DataCo (`DOI: 10.17632/8gx2fvg2k6.5`, `CC BY 4.0`)** for Layer 1 ML supplier delay prediction, and **Stadtler & Sürie MLCLSP** / **SupplyGraph (2024)** structures for algorithmic validation.

---

## Part 1. Analysis of the Current Idea (`docs/drafts.md`)

### 1.1. Synthesis of the Team's Current Concept (Evolved through Q7)
Across Q1–Q7 in `docs/drafts.md`, the team's concept evolved from three broad academic titles into a concrete industrial decision-support problem:
- **Industrial Context:** An **ODM Electronics Manufacturing** plant assembling displays and TVs (e.g., 55" 4K, 65" 4K, 55" HD) for multiple downstream brand customers.
- **Core Operational Characteristics:**
  1. **Two-Stage Production:** Semi-finished goods (`SF`, such as panel modules and assembled mainboards/PCBAs) feed Finished Goods (`FG`, final TV assembly lines) subject to a `transfer_lag`.
  2. **Shared BOM (Component Commonality):** Multiple ODM TV models across competing customers share critical components (e.g., `DRV_IC`, power boards, raw open-cell panels). When supply deliveries are delayed or short, the planner faces **shared-inventory allocation conflicts** across orders with varying priority weights (`weight`).
  3. **Shop-Floor Realism:** Daily line capacity limits (`capacity_per_day`), process scrap/yield rates (`yield_pct`), and model changeover losses (`changeover`).
- **Proposed Three-Layer System Architecture:**
  - **Layer 1 (AI / Machine Learning):** Predicts supplier delivery delay probabilities or arrival time distributions.
  - **Layer 2 (Optimization / Dynamic Rescheduling):** Uses Google OR-Tools `CP-SAT` to dynamically reschedule lines when material arrival plans change, generating **three trade-off schedule options** (VIP-First / Balanced / Cost-Minimization or ODM-Fair).
  - **Layer 3 (Decision Support UI & Optional LLM):** A lightweight Streamlit web dashboard comparing pre- vs. post-disruption schedules and generating natural-language explanations of the trade-offs.

---

### 1.2. Direct Comparison Against Official Rules of the Two `cerps.org.tw` Events

In `docs/drafts.md`, only the second URL (`ecomp2027`) was reviewed. Inspecting both official CERPS announcements reveals fundamentally different formats, eligibility rules, and evaluation rubrics:

| Comparison Dimension | Link 1: ICBDERP 2027 Conference (`2027_icbderm_call_for_papers`) | Link 2: E-System Creative Competition (`ecomp2027`) |
| :--- | :--- | :--- |
| **Official Event Title** | 2027 國際大數據與 ERP 學術及實務研討會 暨中華 ERP 學會年會 (*2027 International Conference on Big Data and ERP*) | 2027 E化系統創意應用競賽 (*2027 E-Business System Creative Application Competition*) |
| **Event Nature** | **Academic & Practical Research Conference** (Best Paper Awards + **Journal Fast Track Review** to SCI/SSCI/TSSCI journals) | **Student System Development & Application Competition** (Cash prizes up to NT\$20,000 + trophies) |
| **Eligibility** | Researchers, faculty, graduate/undergraduate students, practitioners (requires CERPS member login) | **Teams of 3–6 currently enrolled university/graduate students** (max 1 team per student; **insufficient if the team currently has only 2 members**) |
| **Key Dates & Venue** | Submission Deadline: **2026-12-31** (*rolling review / 隨到隨審*)<br>Conference Presentation: **2027-03-20** at Feng Chia University | Preliminary Deadline: **2026-12-31** (Results: **2027-01-29**)<br>Final Round: **2027-03-20** at Feng Chia University |
| **Submission Format** | **1 anonymous full-paper `.docx`**, max **20 pages** using `JEB-Form.docx`; abstract ≤ 300 words, ≤ 5 keywords | **1 `.docx` + 1 identical `.pdf`** (named `隊伍名稱_作品名稱`), max **30 pages** A4, APA 7th ed., 2 cm margins, 12 pt font |
| **Core Evaluation Criteria** | Academic novelty (Research Gap), theoretical rigor, mathematical/AI methodology, strong empirical baselines (targeting **IMDS - SCI Q1**, **JGIM - SSCI Q1**, **JOCEC - SCI Q3**, **JEB - TSSCI**) | **Preliminary:** Practical E-Business Value (30%), Document Completeness (30%), Creative Application (30%), Formatting Compliance (10%).<br>**Finals:** E-Business Value (25%), Creative Application (25%), Case Document (25%), **Presentation & Live System Demo (25%)** |
| **Special Rules & Penalties** | No copyright transfer required for full text (only abstract published in ISBN proceedings); IMDS-nominated papers require revised submission by **2027-03-01** and English presentation before IMDS Editor-in-Chief | **100% of team members must attend Finals in person** (absence incurs a 2-year competition ban and forfeits certificates). Strictly prohibits copying or excerpting any published **or unpublished** concepts/works |

#### Criteria Fit Assessment of the Current Idea:

1. **Fit for `ecomp2027` Student System Competition (Current Fit: ~75% — Strong Direction, Needs Stronger "ERP Integration" Framing):**
   - **What Already Fits:**
     - Directly aligns with official competition themes (*ERP, AI & e-Business integration, digital transformation*).
     - Building a **working Streamlit + CP-SAT prototype generating three trade-off schedules** directly targets *Creative Application (30%)* and *Final Live System Demo (25%)*.
   - **Critical Gaps to Address:**
     - **Missing ERP Module Integration Architecture:** The judging panel comes from the Taiwan ERP Society (CERPS). Presenting a standalone Python script reading flat CSVs looks like an isolated algorithm rather than an enterprise system. The report must explicitly depict an **ERP–APS Integration Architecture** mapping how data flows from ERP modules (*SD / Sales Orders* → `orders`, *PP / MRP* → `BOM` & `Work Centers`, *MM / Purchasing* → `PO` & `ASN - Advance Shipping Notice`) into the **AI-APS Engine**, and how approved schedules release updated `Work Orders` back to *MES / Shop-Floor Control*.
     - **Missing Enterprise KPI Translation (30% Preliminary Weight):** Mathematical objective values (`weighted on-time units`) must be translated into executive ERP KPIs: *On-Time Delivery (OTD%)*, *SLA Late-Penalty Cost Saved (\$)*, *WIP Inventory Holding Cost*, *Line Capacity Utilization (%)*, and *Planner Rescheduling Lead Time (reduced from ~4 hours of manual Excel rework to < 15 seconds)*.
     - **Team Size Requirement:** The team must recruit at least **3 enrolled students** (3–6 total) prior to registration and verify full attendance availability for **2027-03-20** in Taichung.

2. **Fit for `ICBDERP 2027` Conference (Current Fit: ~55% — Right Track, Insufficient Academic Rigor in Current MVP):**
   - **What Fits:** Aligns with **Track 01** (*AI Empowerment, AI Applications, and AI Agents in Enterprises*) and **Track 03** (*ERP System Implementation, Upgrade, and Application*), matching the scope of *Industrial Management & Data Systems (IMDS, SCI Q1)*.
   - **What Falls Short:** In `docs/drafts.md` (Q5–Q7), the ML layer was downscoped to an optional or assumed statistical distribution, and the A7 CP-SAT code remained purely deterministic. Without tight ML-to-OR uncertainty propagation, ablation studies, and strong baselines, a conference manuscript would lack academic competitiveness.
   - **Dual-Submission Warning:** Because `ecomp2027` explicitly forbids excerpting even *unpublished* works (`不得抄襲或節錄任何已發表或未發表之概念、創意與作品`), submitting overlapping manuscripts to both events without prior written clearance from `elva@cerps.org.tw` / `conf@cerps.org.tw` poses a serious disqualification risk. Focusing exclusively on one target eliminates this risk.

---

### 1.3. In-Depth Audit: Does the Idea Have a Sufficient Research / Innovation Gap?

#### A. Candid Diagnosis of Current Gap Weaknesses
1. **At the Q1–Q6 Level (Dynamic rescheduling + material shortage + customer priority + generic AI) → INSUFFICIENT GAP:**
   - Between 2022 and 2026, extensive literature has already addressed *Dynamic Job-Shop / Flow-Shop Rescheduling under Material Disruptions* using Deep Reinforcement Learning (PPO + GNN), evolutionary many-objective algorithms (NSGA-III), and rolling-horizon MILP/CP-SAT.
   - If "AI" merely predicts a **single point estimate** of arrival delay and plugs that deterministic number into CP-SAT, it forms a *naive sequential predict-then-optimize pipeline*. A single day of under-predicted delay on a bottleneck component renders the downstream assembly schedule infeasible on the shop floor.

2. **At the Q7 Level (Two-stage `SF`–`FG` ODM TV assembly + Shared BOM competition + Process `yield` + Material arrival uncertainty) → STRONG DOMAIN GAP, BUT MISSING METHODOLOGICAL LINKAGE:**
   - Modeling **multi-customer Shared-BOM component competition across two coupled production stages with yield loss** captures a genuine pain point in Taiwanese and Vietnamese electronics ODM plants that standard single-stage job-shop models overlook.
   - **However, three methodological links remain missing in `docs/drafts.md`:**
     1. **Disconnected AI & Optimization:** The CP-SAT code in A7 treats `arrivals.csv` deterministically, ignoring predictive uncertainty from Layer 1.
     2. **Ignored Schedule Nervousness (Stability):** In electronics assembly (SMT/Panel/FA), frequent last-minute line reassignments disrupt material kitting, feeder setups, and labor shifts. Practical rescheduling must penalize deviations from the baseline plan.
     3. **Unresolved ODM Allocation Conflict (VIP Priority vs. Inter-Customer Fairness):** Pure weighted tardiness optimization starves lower-weight ODM customers completely during component shortages, risking long-term contract loss.

#### B. Proposed Three-Pillar Upgrade to Establish a Defensible Innovation Gap

We position the system around an **Uncertainty-Aware Predict-and-Reallocate Framework for Two-Stage ODM Electronics Manufacturing**:

| Upgrade Pillar | Current Approach in `docs/drafts.md` | Upgraded Design Creating a Clear Gap |
| :--- | :--- | :--- |
| **1. AI → OR Uncertainty Coupling** | Point prediction (or static assumed arrival day) fed deterministically into `arrivals.csv` | **Quantile Gradient Boosting / Conformal Prediction** forecasting arrival delay quantiles ($P_{50}, P_{80}, P_{90}$) per PO, directly parameterizing **Risk-Aware / Multi-Scenario CP-SAT** availability windows |
| **2. ODM Shared-BOM Allocation Policy** | Pure maximization of `weight * ontime` (starves smaller ODM accounts) | **Soft $\epsilon$-Fairness / Minimum Fill-Rate Guarantee** across competing ODM customers sharing `DRV_IC` / `Power_Board`, accounting for cumulative two-stage `yield` loss |
| **3. Anti-Nervousness Rescheduling** | Full re-optimization of remaining days without penalizing line/model churn | **Schedule Stability Penalty** minimizing absolute deviations $|x_{i,l,d} - x^{\text{base}}_{i,l,d}|$ alongside binary model **Changeover Loss** within a slushy horizon |

> **Recommended Gap Statement (Ready for Report Introduction):**  
> *"While dynamic production rescheduling has been widely studied, existing approaches largely assume single-stage manufacturing without multi-customer component commonality or decouple point predictions of supply delays from downstream optimization. This project introduces an ERP-integrated Decision Support System that couples Quantile Machine Learning delay forecasting with a Risk-Aware Two-Stage Constraint Programming (CP-SAT) model—simultaneously resolving shared-BOM allocation fairness across ODM customers, multi-stage yield losses, model changeover overhead, and schedule nervousness under material arrival uncertainty."*

> **Refined Project Titles:**  
> - **Academic / Technical Framing:** *Uncertainty-Aware Dynamic Two-Stage Production Rescheduling with Shared BOMs in ODM Electronics Manufacturing: A Quantile-Prediction and Constraint Programming Approach*  
> - **`ecomp2027` System Framing:** *AI-Enabled Two-Stage Dynamic Production Rescheduling and Shared-BOM Allocation Decision Support System for ODM TV Manufacturing under Supply Delay Uncertainty*

---

## Part 2. Detailed Evaluation of the Two Candidate Datasets

### 2.1. Candidate Dataset 1: `https://zenodo.org/records/8392704`
- **Official Title:** *Sustainable Many-Objective Ideal Stock Optimization of a Multi-Storage Supply Chain*
- **Authors & Affiliations:** João A.M. Santos, Miguel S.E. Martins, André F. Ferreira, Susana M. Vieira (Published October 2, 2023) — **Hovione Farmaciencia S.A.** & IDMEC, Instituto Superior Técnico, Universidade de Lisboa (associated with *Algorithms*, 2024).
- **License:** Creative Commons Attribution 4.0 International (`CC BY 4.0`).
- **Exact Repository File Structure (`136.2 kB` total):**
  - Two Python stock-optimization scripts: `eso_opt_separated2.py` (`8.6 kB`), `eso_opt_temporal.py` (`9.2 kB`).
  - One archive `data.zip` (`118.4 kB`) containing **7 anonymized parameter matrices**:
    - `N_it.csv` (`283.6 kB`): Daily material consumption requirement of material $i$ on day $t$ (derived from a fixed 60-day production plan).
    - `A_ik.csv` (`33.7 kB`): Compatibility matrix mapping material $i$ to storage facility type $k$ (general warehouse, storage tanks, cold storage).
    - `H_k.csv` (`470 B`) & `Lim_k.csv` (`465 B`): Holding cost / fullness-based energy consumption parameters and capacity limits per storage type $k$.
    - `L_i.csv` (`881 B`), `sigma_i.csv` (`3.5 kB`), `gamma.csv` (`431 B`): Replenishment lead-time and static shortage-risk dispersion parameters per material $i$.

#### Verdict on Dataset 1: **DOES NOT MEET REQUIREMENTS (~15% Fit)**
1. **Inverted Problem Formulation:** Treats the **60-day production schedule as a fixed exogenous constant** (`N_it.csv`) in order to optimize *ideal warehouse safety stock and cold-storage electricity usage* in a **pharmaceutical** plant. Conversely, our problem treats material arrivals/inventory as dynamic inputs to **reschedule production lines**.
2. **Missing All Shop-Floor & BOM Entities:** Contains zero production lines (`lines`), machine capacities, changeover times, `yield` rates, two-stage `SF`–`FG` BOM trees, or customer orders (`orders`, `due_day`, `priority`).
3. **Cannot Train Layer 1 ML:** Contains no historical PO shipment records, supplier attributes, or logistics features—uncertainty is pre-collapsed into a static `sigma_i.csv` vector.
- *Only Reusable Element:* Reference `eso_opt_temporal.py` for structuring a rolling-horizon simulation loop.

---

### 2.2. Candidate Dataset 2: `https://osf.io/sejb5/files/osfstorage`
- **Official OSF Project Title:** *GN: Message in a Bottleneck: Supply Chain Disruptions and Manufacturing Output in the United States*
- **Contributor & Date:** Jingping Gu (Updated July 31, 2025).
- **License:** **`No License`** — poses copyright/compliance risks if raw files are bundled directly into an `ecomp2027` competition entry.
- **Exact Repository File Structure:**
  - `data_GN/code/`: 2 Stata scripts (`combine_data.do`, `do_empirical_value_irf_texout.do`) and 2 R scripts (`irf_IP_down.R`, `irf_IP_up.R`) estimating macroeconomic Impulse Response Functions (IRFs).
  - `data_GN/raw_data/`: **12 Excel (`.xlsx`) files of monthly U.S. macroeconomic industry-level time series (2012–2022)** aggregated by 3-digit NAICS manufacturing sectors (including NAICS 334 — Computer & Electronic Product Manufacturing):
    - Industrial Production (`IP.xlsx`), employment (`emp.xlsx`), Producer Price Index (`ppi.xlsx`), aggregate industry inventories & shipments (`inv.xlsx`, `invship.xlsx`), state-level containerized imports/exports (`imp.xlsx`, `exp.xlsx`), and BEA Input-Output import matrices (`ImportMatrices_Before_Redefinitions_SUM_1997-2021.xlsx`).
    - `Fromseaintelligence.xlsx` (`14.8 kB`): Contains 4 columns (`YM` | `Reliability` | `Average of delay` | `Average of late_delay`) tracking global ocean carrier schedule reliability and average vessel arrival delays (e.g., `201201`: `77.3%` on-time reliability, `3.68 days` average delay among late vessels, surging sharply during supply chain bottlenecks).

#### Verdict on Dataset 2: **NOT SUITABLE AS PRIMARY DATASET (~10% Operational Fit)**
1. **Severe Granularity Mismatch:** Aggregates data **monthly across entire U.S. manufacturing industries**. Contains zero plant-level or ERP-level records (no SKUs, orders, assembly lines, BOMs, or individual PO shipments).
2. **Unlicensed (`No License`)** and undocumented (empty OSF Wiki, no README/codebook).
- *Valid Secondary Calibration Use:* Cite published **Sea-Intelligence Global Liner Performance** statistics (reflected in `Fromseaintelligence.xlsx`) and electronics import dependency (NAICS 334) as empirical literature support when parameterizing ocean-freight component delay scenarios (e.g., 3–8 days delay on imported panels/ICs).

---

## Part 3. Recommended Alternative Datasets & Optimal Data Architecture

### 3.1. Industrial Reality of Open Datasets for ODM Electronics Scheduling
In commercial ODM electronics manufacturing (TVs, monitors, PCBAs), integrated datasets containing **multi-level shared BOMs + line-level capacities/yields + VIP customer orders + supplier PO delay logs** represent highly confidential ERP/MES trade secrets. Consequently, **no single plug-and-play public CSV bundle natively contains all five tables specifically for a TV assembly factory**.

However, standard academic and ERP competition best practice solves this cleanly by constructing a transparent **Empirically-Grounded Composite Benchmark** anchored in reputable, open-licensed datasets.

### 3.2. Comparison Matrix of Top Verified Open Datasets

| Dataset Source & Verified Link | License | Target Layer Covered | Key Strengths | Limitations to Note |
| :--- | :--- | :--- | :--- | :--- |
| **1. Microsoft AdventureWorks (Manufacturing & Purchasing ERP Database)**<br>`https://github.com/microsoft/sql-server-samples/tree/master/samples/databases/adventure-works` *(CSV extracts widely available)* | **MIT License** (Safe for all uses) | **End-to-End ERP Schema:**<br>- `BillOfMaterials` (multi-level BOM with shared components)<br>- `WorkOrder` & `WorkOrderRouting` (work centers, `ScrappedQty` / yield)<br>- `PurchaseOrderDetail` (vendor lead times, late/rejected qty)<br>- `SalesOrderDetail` (orders, `DueDate`) | The gold-standard open relational ERP database linking **Sales – Multi-level BOM – Production Routing – Purchasing** via foreign keys, including real scrap/yield fields (`ScrappedQty`). | Native product domain is discrete mechanical assembly (bicycles & subassemblies) rather than TVs; requires domain parameter calibration if keeping the ODM TV case. |
| **2. SupplyGraph Benchmark Dataset (2024)**<br>`https://github.com/CIOL-SUST/SupplyGraph`<br>Paper: `https://arxiv.org/abs/2401.15299` | Open Academic | **Production Network & Shared Raw Materials:**<br>- 221-day real industrial time series<br>- Explicit graph edges for shared `Raw Materials`, `Plant`, and `Storage`<br>- Daily `Production`, `Sales Order`, `Factory Issue` | 100% real corporate operational data explicitly modeling **shared raw-material dependencies across products** and plant disruptions. | FMCG manufacturing domain; lacks explicit electronics model-changeover durations. |
| **3. SynDelay: Synthetic Dataset for Delivery Delay Prediction (Univ. of Cambridge, 2025)**<br>`https://github.com/lx249/syndelay`<br>Paper: `https://arxiv.org/abs/2509.05325`<br>Portal: `https://supplychaindatahub.org/` | Open Access | **Dedicated Layer 1 (ML Supplier Delivery Delay Prediction):**<br>- Structured specifically for supplier arrival delay forecasting | Created by Cambridge's Supply Chain AI lab (2025) specifically to benchmark ML models for delivery delay prediction—enables a 100% genuine Layer 1 ML pipeline. | Covers inbound supply delay prediction (Layer 1) only; must be paired with BOM & line tables for Layer 2. |
| **4. DataCo Smart Supply Chain Dataset (Mendeley Data)**<br>`https://data.mendeley.com/datasets/8gx2fvg2k6/5`<br>`DOI: 10.17632/8gx2fvg2k6.5` | **CC BY 4.0** | **Layer 1 (ML Delay Prediction) & Customer Tiering:**<br>- 180,519 transaction records<br>- `Days for shipping (real)` vs. `scheduled`, `Late_delivery_risk`<br>- `Customer Segment` (`Corporate` / `Consumer` / `Home Office`) | Large-scale, DOI-backed dataset ideal for training **Quantile LightGBM** delay distributions by shipping mode/route and deriving VIP customer priority tiers. | Focuses on commercial order fulfillment/shipping rather than internal multi-stage shop-floor BOMs. |
| **5. Stadtler & Sürie MLCLSP Benchmark / LotSizingProblems.jl**<br>`http://www.suerie.de` & `https://github.com/rafaelmartinelli/LotSizingProblems.jl` | Academic Benchmark | **Dedicated Layer 2 (Multi-Level Lot-Sizing & Scheduling with Shared BOMs & Setups):**<br>- Multi-Level Capacitated Lot-Sizing with *general BOMs*, capacity limits, and *setup times* | Canonical Operations Research benchmark for validating multi-stage scheduling solvers with shared component commonality and setup losses. | Pure mathematical test instances without ERP order metadata or supplier ML features. |
| **6. TU/e Assembly Job-Shop Benchmark (FAJSP) & SMT2020 (PySCFabSim)**<br>`https://github.com/ai-for-decision-making-tue/Job_Shop_Scheduling_Benchmark_Environments_and_Instances`<br>`https://github.com/prosysscience/PySCFabSim-release` | Open Source | **Multi-Stage Assembly & Electronics/SMT Changeover Benchmarks:**<br>- Multi-level assembly precedence constraints<br>- Sequence-dependent setups & machine breakdowns | Closely mirrors electronics/SMT high-mix changeover mechanics; includes MILP, CP-SAT, heuristic, and DRL baselines. | Full SMT2020 wafer/fab scale (hundreds of machines) is too heavy for a 27-day sprint unless downsampled. |

---

### 3.3. Recommended Data Strategy for the Remaining 27 Days (2026-12-04 to 2026-12-31)

Given the imminent **2026-12-31** deadline, waiting for corporate NDA clearance to obtain proprietary TV factory logs is impractical. Two clean, defensible options exist:

#### Option A (Recommended #1 — Retains the ODM TV Factory Problem): Empirically-Grounded Composite Benchmark
Anchor each architectural layer in verified open datasets with full provenance documentation:
1. **Layer 1 — Inbound Supplier Delay Training Data (`supplier_history.csv`, `po_arrivals.csv`):**
   - Source directly from **SynDelay (`lx249/syndelay`)** and/or **DataCo (`DOI: 10.17632/8gx2fvg2k6.5`)**, calibrating maritime delay magnitudes (3–8 days) against published **Sea-Intelligence** liner reliability data.
   - Train a genuine **Quantile LightGBM / Gradient Boosting** model outputting $P_{50}, P_{80}, P_{90}$ arrival delay quantiles for incoming POs (`DRV_IC`, `PWR_BRD`, `OC_PANEL_55`, `OC_PANEL_65`, `MAIN_SOC`).
2. **Layer 2 — Two-Stage Shared BOM & Production Lines (`items.csv`, `bom.csv`, `lines.csv`, `orders.csv`):**
   - Structure relational tables following **Microsoft AdventureWorks (`BillOfMaterials`, `WorkOrderRouting`, `SalesOrderDetail`)** and component commonality ratios from **Stadtler & Sürie MLCLSP**, calibrated to realistic ODM TV assembly engineering parameters (`SF` Panel Module & PCBA lines → `FG` TV Final Assembly lines, 250–450 units/day capacity, 30–60 min model changeover loss, 96%–99% process yield).
   - Include an explicit **Data Provenance & Engineering Calibration Table** in Chapter 3 of the report so judges can distinguish empirical distributions from calibrated TV line specifications.

#### Option B (Alternative — 100% Native Single-Database ERP): Direct Microsoft AdventureWorks Manufacturing + Purchasing
- Switch the industry case study from TVs to **discrete electromechanical/mobility assembly** using `AdventureWorks` (`MIT License`) tables verbatim (`BillOfMaterials`, `WorkOrder` with native `ScrappedQty`, `Location`, `PurchaseOrderDetail`, `SalesOrderDetail`), injecting disruption scenarios derived from historical `ProductVendor` lead-time variances.

---

## Part 4. Immediate Action Checklist

1. **Lock Competition Scope & Team Eligibility Within 48 Hours:**
   - Decide whether to focus exclusively on **`ecomp2027` (30-page system report + Live Demo)**, **`ICBDERP 2027` (20-page anonymous paper)**, or inquire with CERPS before attempting both.
   - For `ecomp2027`: Ensure **3–6 currently enrolled student members**, appoint a team leader, download the official Word template, and confirm international student eligibility & language rules via `elva@cerps.org.tw`.
2. **Upgrade the Core Model to Close the Innovation Gap:**
   - Couple **Quantile ML ($P_{50}, P_{80}, P_{90}$)** arrival predictions directly into **Layer 2 Risk-Aware CP-SAT** material availability constraints.
   - Add **soft ODM $\epsilon$-Fairness constraints** for shared-component contention and a **Schedule Stability (anti-nervousness) penalty** plus **model changeover losses**.
   - Implement **3 rigorous baselines**: `FCFS`, `EDD / VIP-Priority Dispatching`, and `Naive Deterministic CP-SAT (Point Forecast)`.
3. **Package "Enterprise ERP Value" for the Report & Live Demo:**
   - Design an **ERP Module Integration Diagram** (`SD` / `MM` / `PP` / `MES` ↔ `AI-APS`).
   - Display executive business KPIs on the Streamlit dashboard before and after rescheduling: **OTD% per ODM customer tier**, **SLA Late-Penalty Cost Saved (\$)**, **Shared-BOM Utilization (%)**, **Model Changeover Count**, and **Schedule Stability Index (%)**.
