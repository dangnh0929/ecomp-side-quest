# Individual Workstream Plan — Member 1: Data Lead

> **Parent Master Plan:** [`docs/PLANNING.md`](../PLANNING.md)  
> **Self-Editing Notice:** *This file belongs exclusively to the **Data Lead**. You may freely edit, reorder, split, or customize any tasks, scripts, and schedules in this document without affecting your teammates' plan files.*

---

## 1. Owner Profile & Working Preferences *(Editable by Member 1)*
- **Owner Name:** `[Fill in Name]`
- **Git Branch Convention:** `feat/data-*` (e.g., `feat/data-daily-sap-scale`, `feat/data-scenarios`)
- **Owned Directories & Files:**
  - `data/odm_tv_v1/` (and/or `data/odm_tv_v2_daily/`)
  - `data/raw/` *(git-ignored staging area for public reference datasets)*
  - `src/data_gen/build_odm_dataset.py` *(plus any helper validation scripts)*
- **Preferred Tools:** Python (`pandas`, `numpy`), public reference datasets (`DataCo CC BY 4.0`, `SynDelay`, `AdventureWorks MIT`)

---

## 2. Role Mission (Aligned with Dec 10 Team Discussion)

Design and generate a **realistic, high-volume daily synthetic dataset** representing a TV ODM factory running **SAP**, while strictly satisfying `ecomp2027` competition compliance rules:
1. **High-Volume Daily Factory Realism:** Reflect a real factory processing **>100,000 TVs/month** with daily order imports from the Sales department—capturing the contrast between **major clients (~60,000–70,000 units)** and **smaller clients (~10,000–20,000 units)** competing for daily assembly capacity.
2. **Real Operational Friction Fields:**
   - **Pre-Delivery Client Buffers:** Mandatory **7-day random quality testing/inspection** before delivery for specific clients, plus **customs declaration** lead times (`testing_lead_days`, `customs_lead_days`).
   - **Size/Model Switching Costs:** Line parameters reflecting **65-inch ↔ 55-inch** equipment, material, and staff reconfiguration (`changeover_cost` calibrated around **~17,000** per switch + `changeover_loss_units`).
   - **Upstream Material Delay Feeds:** Realistic daily raw material delay notifications sent from Purchasing/Logistics (`reported_delay_days`, `delay_reason`: carrier bottleneck, weather, customs/geopolitical policy).
   - **Client Negotiation Metadata:** Flags indicating whether a client's deadline can be negotiated (`is_deadline_negotiable`, `max_extension_days`) vs. strict contractual late-penalty rates.
3. **100% Competition Compliance (Organizer Email Rule):**
   - **Explicitly disclose** that all factory records are synthetic.
   - **Zero Confidential Leakage:** Never copy or reverse-engineer any real employer's confidential records or proprietary patterns; derive all distributions strictly from **publicly available open data** and published industry engineering benchmarks.

---

## 3. Cross-Team Interface Contract *(Keep Synced with Teammates)*

- **What You Deliver to Member 2 (Web App) & Member 3 (AI System):**
  - Clean, validated CSV (or JSON/SQLite) tables matching Section 3.1 of [`docs/PLANNING.md`](../PLANNING.md):
    1. `orders.csv`: Includes `order_date, testing_lead_days, customs_lead_days, is_deadline_negotiable, max_extension_days` alongside core fields (`order_id, customer_id, customer_tier, fg_id, qty, due_day, priority_weight, late_penalty_per_unit, min_fill_rate`).
    2. `lines.csv`: Includes `changeover_cost` (~17,000), `supported_sizes`, `capacity_per_day`, `changeover_loss_units`, `daily_operating_cost`.
    3. `po_arrivals.csv` (Daily Material Delay Feed): Includes `reported_delay_days, delay_reason, reported_by_dept` alongside planned arrival quantities and dates.
    4. `items.csv` & `bom.csv`: Two-stage WIP (`SF`) and Finished TV (`FG`) items with `size_inch` (`43`, `50`, `55`, `65`), `yield_pct`, `transfer_lag`, and shared BOM dependencies.
  - **2–3 Ready-to-Demo Disruption Scenarios** (e.g., *Scenario 1: Prioritized Client A 65" panel/IC delayed 2 days → promote Client B vs. urgent Client C contract penalty*).

---

## 4. Editable Sprint Backlog (`2026-12-10` → `2026-12-31`)

### Phase 1: Schema v2 & Public Reference Calibration (`Dec 10 – Dec 13`)
- [ ] Review existing `src/data_gen/build_odm_dataset.py` and `data/odm_tv_v1/*.csv` from `MVP v0.1`.
- [ ] Finalize exact v2.0 column names and data types with Member 2 and Member 3.
- [ ] Define realistic scaling profiles:
  - **Full Monthly Factory Scale (>100,000 units/month across daily sales order batches)** for realistic daily dashboard analytics and stress testing.
  - **Tactical Daily Rolling Window Subset** (e.g., 14–30 day rolling horizon or aggregated order lots) so CP-SAT solves in `< 10 seconds` during live web demos.
- [ ] Document public reference distributions (`DataCo` shipping delay & customer segment ratios, `Sea-Intelligence` maritime delay bounds, public TV assembly capacity benchmarks).

### Phase 2: Synthetic Generator Upgrade & Scenario Suite (`Dec 14 – Dec 19`)
- [ ] Upgrade `src/data_gen/build_odm_dataset.py` to generate v2.0 columns (`testing_lead_days = 7` for selected strict clients, `customs_lead_days`, `changeover_cost = 17000`, `delay_reason`).
- [ ] Build a **Data Sanity & Integrity Checker** (verifying zero missing keys, valid BOM DAGs, realistic daily capacity-to-demand ratios, and non-negative dates).
- [ ] Curate **3 Showcase Demo Scenarios** for the Web App:
  - *Scenario A:* High-volume Client A (65" TV) hit by 2-day material delay → evaluate promoting Client B (55" TV) with `17,000` switching cost.
  - *Scenario B:* Small Client C hits imminent deadline with heavy contract penalty → test deadline-extension negotiation vs. weight boost.
  - *Scenario C:* Multi-material port congestion shock across shared components.

### Phase 3: Data Analytics & Report Writing (`Dec 20 – Dec 25`)
- [ ] Generate summary statistics tables & charts describing dataset scale (>100k monthly throughput, client tier breakdown, delay reason distribution).
- [ ] Draft **Chapter 1 (Industry Context & Legacy SAP Pain Points — 3 pages)** of the `ecomp2027` report.
- [ ] Draft **Chapter 3.4 (Synthetic Dataset Design, Public Calibration & Official Disclosure Statement — 2 pages)** explicitly fulfilling the CERPS email disclosure requirement.

### Phase 4: Final Audit & Submission Support (`Dec 26 – Dec 31`)
- [ ] Verify every number and table in Chapters 1 & 3.4 matches the final CSV files in Git.
- [ ] Audit report text to confirm **100% disclosure of synthetic data** and **zero proprietary/company-specific terminology leakage**.
- [ ] Format APA 7th Edition references for all cited public datasets and industry statistics.

---

## 5. My Custom Adjustments, Sub-Tasks & Weekly Notes *(Free-Edit Zone)*

> *Use this space to customize your own schedule, add personal reminders, log parameter tweaks, or adjust sub-deadlines.*

- **Custom Notes / Parameter Tweaks:**
  - `[Add your own notes or task modifications here]`
- **Questions / Sync Items for Member 2 (Web) & Member 3 (AI):**
  - `[Add items to discuss at next team sync]`
