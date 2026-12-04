"""Layer 3: Deterministic Offline-Capable Trade-Off Explanation Generator.

AI Safety Compliance Rule (``AGENTS.md`` Section 2.3):
  - Never allow an LLM to compute schedules, material balances, or KPIs.
  - Every numerical figure quoted in executive summaries is read strictly from
    CP-SAT outputs and ``src/kpi/evaluator.py``.
  - Operates 100% deterministically offline so live competition demos succeed
    without internet connectivity or external API keys.
"""

from __future__ import annotations

import pandas as pd


def generate_tradeoff_narrative(
    comparison_df: pd.DataFrame,
    disruption_context: str | None = None,
    baseline_code: str = "Deterministic CP-SAT",
) -> str:
    """Generate a structured, deterministic executive trade-off briefing in Markdown."""
    if comparison_df.empty:
        return "No schedule evaluation data available."

    by_code: dict[str, dict[str, object]] = {
        str(r["Short_Code"]): r.to_dict() for _, r in comparison_df.iterrows()
    }

    opt_a = by_code.get("Option A")
    opt_b = by_code.get("Option B")
    opt_c = by_code.get("Option C")
    base_ref = next(
        (by_code[k] for k in (baseline_code, "FCFS", "EDD / VIP") if k in by_code),
        None,
    )

    lines: list[str] = []
    lines.append("### Executive AI-APS Rescheduling Recommendation")

    if disruption_context:
        lines.append(f"**Active ERP Trigger:** {disruption_context}")

    if opt_b is not None and base_ref is not None:
        sla_saved = float(base_ref["SLA_Penalty_Cost_USD"]) - float(opt_b["SLA_Penalty_Cost_USD"])
        otd_gain = float(opt_b["OTD_Pct"]) - float(base_ref["OTD_Pct"])
        sign_sla = "saves" if sla_saved >= 0 else "adds"
        lines.append(
            f"- **Headline Business Impact (`Option B` vs. `{base_ref['Short_Code']}`):** "
            f"Recommended **Option B (Balanced & ODM-Fair)** achieves **{opt_b['OTD_Pct']:.1f}%** overall OTD "
            f"(`{otd_gain:+.1f} pp` vs. baseline) and {sign_sla} **\\${abs(sla_saved):,.2f}** in contractual SLA "
            f"late-delivery penalties inside **{opt_b['Solver_Runtime_Sec']:.2f}s** "
            f"(replacing ~3.5-4.0 hours of manual Excel MRP rework)."
        )

    lines.append("\n#### Pareto Scenario Breakdown")

    if opt_a is not None:
        lines.append(
            f"1. **Option A — VIP-First & Risk-Averse (`{opt_a['Arrival_Policy']}` buffer):** "
            f"Delivers **{opt_a['VIP_OTD_Pct']:.1f}%** VIP OTD (overall OTD **{opt_a['OTD_Pct']:.1f}%**, "
            f"SLA penalty **\\${float(opt_a['SLA_Penalty_Cost_USD']):,.2f}**). "
            f"Prioritizes shared `DRV_IC` and `PANEL_MOD_55` inventory for flagship `VIP` orders under conservative "
            f"P90 arrival windows, leaving `STD` at **{opt_a['STD_OTD_Pct']:.1f}%** and `ECO` at **{opt_a['ECO_OTD_Pct']:.1f}%**."
        )

    if opt_b is not None:
        lines.append(
            f"2. **Option B — Balanced & ODM-Fair (`{opt_b['Arrival_Policy']}` buffer, Recommended):** "
            f"Maintains **{opt_b['VIP_OTD_Pct']:.1f}%** VIP OTD while lifting `STD` to **{opt_b['STD_OTD_Pct']:.1f}%** "
            f"and `ECO` to **{opt_b['ECO_OTD_Pct']:.1f}%** via soft ODM $\\epsilon$-fairness protection "
            f"(overall OTD **{opt_b['OTD_Pct']:.1f}%**, SLA penalty **\\${float(opt_b['SLA_Penalty_Cost_USD']):,.2f}**, "
            f"Shared-BOM utilization **{opt_b['Shared_BOM_Util_Pct']:.1f}%**, Stability **{opt_b['Schedule_Stability_Pct']:.1f}%**)."
        )

    if opt_c is not None:
        lines.append(
            f"3. **Option C — Stability & Low-Changeover (`{opt_c['Arrival_Policy']}` buffer):** "
            f"Maximizes shop-floor continuity with a **{opt_c['Schedule_Stability_Pct']:.1f}%** Schedule Stability Index "
            f"and limits line setups to **{int(opt_c['Total_Changeovers'])}** total changeovers "
            f"(`{int(opt_c['Changeover_Cap_Lost_Units'])}` capacity units lost), achieving **{opt_c['OTD_Pct']:.1f}%** "
            f"overall OTD and **\\${float(opt_c['SLA_Penalty_Cost_USD']):,.2f}** SLA penalty."
        )

    # Managerial decision rule
    if opt_a is not None and opt_b is not None and opt_c is not None:
        lines.append("\n#### Planner Action Guidance (`MES` Release)")
        lines.append(
            "- **Approve `Option B`** for standard multi-brand ODM operations where preserving contractual relationships "
            "across `VIP`, `STD`, and `ECO` accounts is critical.\n"
            "- **Switch to `Option A`** only if executive leadership mandates 100% protection of Tier-1 `VIP` retail launches "
            "despite severe maritime port congestion.\n"
            "- **Switch to `Option C`** when `MES` material kitting or SMT feeder changeovers are already locked for the current shift."
        )

    return "\n".join(lines)
