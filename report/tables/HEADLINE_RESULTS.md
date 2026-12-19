# Frozen Experimental Headline Results (`ecomp2027` — Day 5 Freeze)

> **Frozen Date:** `2026-12-20` | **Branch:** `ai_system` | **Owner:** AI System Lead (M3)  
> **Compliance:** Disclosure (ecomp2027 Compliance): All experimental tables in report/tables/ are generated exclusively from publicly calibrated synthetic ODM TV manufacturing datasets containing zero confidential corporate records.

## 1. Cross-Team Headline Numbers (Quote Identically Across Ch. 1–5 & Web App)

| Benchmark Suite | `Option B` OTD% | `SAP Static` Cost (USD) | `Option B` Cost (USD) | **Saved vs. SAP (USD)** | **Cost Reduction (%)** | Solver Runtime |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Story A — Client A 65" Delay Swap | 100.00% | \$44,449.30 | \$20,889.70 | **\$23,559.60** | **+53.00%** | 0.66s |
| Story B — Urgent Client C Penalty | 100.00% | \$60,377.44 | \$36,721.79 | **\$23,655.65** | **+39.18%** | 0.98s |
| Story C — Multi-Material Shared-BOM Shock | 55.56% | \$140,958.33 | \$31,849.46 | **\$109,108.87** | **+77.41%** | 1.32s |
| Official `data_2` (84-Day, 56,355 TVs) | 89.97% | \$3,958,290.30 | \$2,329,749.98 | **\$1,628,540.32** | **+41.14%** | 8.37s |
| **30-Day Rolling Simulation (`110,000` TVs/mo)** | **96.57%** | \$825,984.82 | \$114,943.19 | **\$711,041.63** | **+86.08%** | mean 2.50s (p95 3.37s) |

## 2. Negotiation Sensitivity Proof (`65"↔55"` `\$17,000` Switch Cost)
- **Client Refusal (`strict_lock=True`, 5x weight, +0d):** Total Cost `\$34,440.00` (`2` line switches).
- **Negotiated Extension (`+3d`, 1x weight):** Total Cost `\$17,460.00` (`1` switch, `100.0%` OTD).
- **Proven Net Cost Savings:** **`\$16,980.00`** saved vs. client refusal (avoiding 1 × `\$17,000` switch) and **`\$4,990.00`** saved vs. unnegotiated baseline.

## 3. Enterprise Speedup vs. Manual SAP/Excel Rescheduling
- **110,000 TVs/month (`lot_size=100`):** Solves in **`4.05s`** vs. `3.5–4.0 hours` manual ERP/Excel rework (**`3,113x` speedup**).

## 4. Frozen CSV Artifacts
- `report/tables/benchmark_demo_stories.csv`
- `report/tables/benchmark_rolling_30d.csv`
- `report/tables/benchmark_rolling_30d_summary.csv`
- `report/tables/negotiation_sensitivity.csv`
- `report/tables/benchmark_scalability.csv`
- `report/tables/headline_summary.json`
