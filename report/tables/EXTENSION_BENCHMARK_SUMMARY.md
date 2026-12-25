# Extension Benchmark Summary (Data Lead Requests — Non-Destructive Extension)

> **Note:** Direct-labor scenarios (`$13` Low / `$26` Medium / `$39` High / `$12.58–$39.30` sheet) are treated strictly as **reference assumptions (direct labor only)** alongside the full economic changeover cost (`$17,000/switch`). `input_production -> production_plan` is evaluated strictly as an aggregated **weekly reference target** (`Weekly_Target_Attainment_Pct`), while rule-based **FCFS** and **EDD** serve as the primary performance baselines.

## 1. Changeover Cost Sensitivity (`customer_rule` Policy, Official `data_2`, `t0=5`)

| Changeover Scenario | Method | OTD% | Total Cost (USD) | Changeover Cost | SLA Penalty | Switches | Weekly Target Attain% | Saved vs. FCFS | Saved vs. EDD |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Direct Labor Reference — Low ($13/switch) | FCFS | 69.83% | \$884,474.81 | \$3,289.00 | \$778,911.00 | 253 | 22.90% | \$0.00 (+0.0%) | \$-611,855.84 (-224.4%) |
| Direct Labor Reference — Low ($13/switch) | EDD | 93.59% | \$272,618.97 | \$3,185.00 | \$187,399.50 | 245 | 39.11% | \$611,855.84 (+69.2%) | \$0.00 (+0.0%) |
| Direct Labor Reference — Low ($13/switch) | Option B | 97.66% | \$270,041.93 | \$4,810.00 | \$186,854.00 | 370 | 47.03% | \$614,432.88 (+69.5%) | \$2,577.04 (+0.9%) |
| Direct Labor Reference — Medium ($26/switch) | FCFS | 69.83% | \$887,763.81 | \$6,578.00 | \$778,911.00 | 253 | 22.90% | \$0.00 (+0.0%) | \$-611,959.84 (-221.9%) |
| Direct Labor Reference — Medium ($26/switch) | EDD | 93.59% | \$275,803.97 | \$6,370.00 | \$187,399.50 | 245 | 39.11% | \$611,959.84 (+68.9%) | \$0.00 (+0.0%) |
| Direct Labor Reference — Medium ($26/switch) | Option B | 97.59% | \$275,721.84 | \$9,646.00 | \$187,180.00 | 371 | 47.03% | \$612,041.97 (+68.9%) | \$82.13 (+0.0%) |
| Direct Labor Reference — High ($39/switch) | FCFS | 69.83% | \$891,052.81 | \$9,867.00 | \$778,911.00 | 253 | 22.90% | \$0.00 (+0.0%) | \$-612,063.84 (-219.4%) |
| Direct Labor Reference — High ($39/switch) | EDD | 93.59% | \$278,988.97 | \$9,555.00 | \$187,399.50 | 245 | 39.11% | \$612,063.84 (+68.7%) | \$0.00 (+0.0%) |
| Direct Labor Reference — High ($39/switch) | Option B | 97.59% | \$280,204.65 | \$14,430.00 | \$187,013.50 | 370 | 47.03% | \$610,848.16 (+68.5%) | \$-1,215.68 (-0.4%) |
| Direct Labor Reference — Per-Line Sheet ($12.58-$39.30) | FCFS | 69.83% | \$887,019.21 | \$5,833.40 | \$778,911.00 | 253 | 22.90% | \$0.00 (+0.0%) | \$-611,823.90 (-222.3%) |
| Direct Labor Reference — Per-Line Sheet ($12.58-$39.30) | EDD | 93.59% | \$275,195.31 | \$5,761.34 | \$187,399.50 | 245 | 39.11% | \$611,823.90 (+69.0%) | \$0.00 (+0.0%) |
| Direct Labor Reference — Per-Line Sheet ($12.58-$39.30) | Option B | 97.66% | \$273,794.43 | \$8,564.19 | \$186,748.00 | 372 | 47.03% | \$613,224.78 (+69.1%) | \$1,400.88 (+0.5%) |
| Full Economic Changeover Cost ($17,000/switch) | FCFS | 69.83% | \$5,182,185.81 | \$4,301,000.00 | \$778,911.00 | 253 | 22.90% | \$0.00 (+0.0%) | \$-747,751.84 (-16.9%) |
| Full Economic Changeover Cost ($17,000/switch) | EDD | 93.59% | \$4,434,433.97 | \$4,165,000.00 | \$187,399.50 | 245 | 39.11% | \$747,751.84 (+14.4%) | \$0.00 (+0.0%) |
| Full Economic Changeover Cost ($17,000/switch) | Option B | 91.20% | \$2,089,860.39 | \$1,649,000.00 | \$353,606.50 | 97 | 42.57% | \$3,092,325.42 (+59.7%) | \$2,344,573.58 (+52.9%) |

## 2. Partial Delivery Evaluation Policy Comparison (`customer_rule` vs. `strict_shipment`, `Option B`)

| Policy & Cost Regime | Method | Eval Units | OTD% | SLA Penalty (USD) | Total Cost (USD) | Switches |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| customer_rule | Direct Labor Medium ($26) | FCFS | 82 | 69.83% | \$778,911.00 | \$887,763.81 | 253 |
| customer_rule | Direct Labor Medium ($26) | EDD | 82 | 93.59% | \$187,399.50 | \$275,803.97 | 245 |
| customer_rule | Direct Labor Medium ($26) | Option B | 82 | 97.11% | \$226,413.50 | \$314,661.40 | 369 |
| strict_shipment | Direct Labor Medium ($26) | FCFS | 82 | 63.55% | \$1,176,701.50 | \$1,291,877.66 | 253 |
| strict_shipment | Direct Labor Medium ($26) | EDD | 82 | 87.37% | \$467,972.00 | \$562,029.17 | 245 |
| strict_shipment | Direct Labor Medium ($26) | Option B | 82 | 90.66% | \$401,753.50 | \$494,915.90 | 367 |
| customer_rule | Full Economic ($17,000) | FCFS | 82 | 69.83% | \$778,911.00 | \$5,182,185.81 | 253 |
| customer_rule | Full Economic ($17,000) | EDD | 82 | 93.59% | \$187,399.50 | \$4,434,433.97 | 245 |
| customer_rule | Full Economic ($17,000) | Option B | 82 | 91.20% | \$353,606.50 | \$2,089,860.39 | 97 |
| strict_shipment | Full Economic ($17,000) | FCFS | 82 | 63.55% | \$1,176,701.50 | \$5,586,299.66 | 253 |
| strict_shipment | Full Economic ($17,000) | EDD | 82 | 87.37% | \$467,972.00 | \$4,720,659.17 | 245 |
| strict_shipment | Full Economic ($17,000) | Option B | 82 | 89.97% | \$591,118.00 | \$2,329,749.98 | 97 |
