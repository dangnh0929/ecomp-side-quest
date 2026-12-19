"""Layer 3: Deterministic Offline-Capable Order-Swap & Cost Narrator (v2.0).

AI Safety Compliance Rule (``AGENTS.md`` Section 2.3):
  - Never allow an LLM to compute schedules, material balances, or KPIs.
  - Every numerical figure quoted in executive summaries is read strictly from
    CP-SAT outputs, ``src/kpi/evaluator.py``, and ``src/solver/negotiation.py``.
  - Operates 100% deterministically offline so live competition demos succeed
    without internet connectivity or external API keys.
"""

from __future__ import annotations

from typing import Any

import pandas as pd


def _trace_affected_fg_items(
    delayed_materials: set[str],
    bom_df: pd.DataFrame,
    items_df: pd.DataFrame,
) -> set[str]:
    """Trace delayed RM/SF item_ids forward through the 2-stage BOM to affected FG SKUs."""
    if not delayed_materials or bom_df.empty:
        return set()

    item_types = dict(zip(items_df["item_id"].astype(str), items_df["type"].astype(str)))
    parents_by_child: dict[str, set[str]] = {}
    for r in bom_df.itertuples(index=False):
        parents_by_child.setdefault(str(r.child_id), set()).add(str(r.parent_id))

    visited: set[str] = set(delayed_materials)
    frontier: set[str] = set(delayed_materials)
    while frontier:
        next_frontier: set[str] = set()
        for node in frontier:
            for parent in parents_by_child.get(node, ()):
                if parent not in visited:
                    visited.add(parent)
                    next_frontier.add(parent)
        frontier = next_frontier

    return {iid for iid in visited if item_types.get(iid) == "FG"}


def detect_order_swaps(
    ai_schedule_df: pd.DataFrame,
    sap_schedule_df: pd.DataFrame,
    bundle: Any,
    active_delay_alerts: list[dict[str, Any]] | None = None,
    t0: int = 0,
) -> dict[str, Any]:
    """Detect concrete order/SKU postponements and promotions between AI and Legacy SAP Static.

    Compares FG line schedules on ``day >= t0`` and cross-references ``active_delay_alerts``
    through the 2-stage BOM to identify:
      - Delayed/postponed orders pushed back while waiting for upstream materials, and
      - Material-ready orders promoted earlier onto assembly lines to prevent line starvation.
    """
    alerts = active_delay_alerts or []
    delayed_mats = {
        str(a.get("material_id", "")).strip()
        for a in alerts
        if int(a.get("reported_delay_days", 0)) > 0 and str(a.get("material_id", "")).strip()
    }
    affected_fgs = _trace_affected_fg_items(delayed_mats, bundle.bom, bundle.items)

    def _fg_stats(sched_df: pd.DataFrame) -> dict[str, dict[str, float]]:
        stats: dict[str, dict[str, float]] = {}
        if sched_df is None or sched_df.empty:
            return stats
        fg_df = sched_df[(sched_df["stage"] == "FG") & (sched_df["day"] >= t0)]
        for fg_id, grp in fg_df.groupby("item_id"):
            fg_s = str(fg_id)
            tot_q = float(grp["start_qty"].sum())
            if tot_q <= 0:
                continue
            first_d = int(grp["day"].min())
            weighted_d = float((grp["day"] * grp["start_qty"]).sum()) / tot_q
            early_q = float(grp[grp["day"] <= t0 + 5]["start_qty"].sum())
            lines_used = sorted(grp["line_id"].astype(str).unique().tolist())
            stats[fg_s] = {
                "first_day": float(first_d),
                "weighted_day": round(weighted_d, 2),
                "total_qty": tot_q,
                "early_qty": early_q,
                "lines": lines_used,  # type: ignore[dict-item]
            }
        return stats

    ai_stats = _fg_stats(ai_schedule_df)
    sap_stats = _fg_stats(sap_schedule_df)
    all_fgs = sorted(set(ai_stats.keys()) | set(sap_stats.keys()))

    # Map each FG SKU to representative urgent/largest orders & customer IDs
    orders_df = bundle.orders
    orders_by_fg: dict[str, list[dict[str, Any]]] = {}
    if not orders_df.empty:
        sort_cols = ["due_day", "qty", "order_id"]
        for r in orders_df.sort_values(sort_cols, ascending=[True, False, True]).itertuples(index=False):
            orders_by_fg.setdefault(str(r.fg_id), []).append(
                {
                    "order_id": str(r.order_id),
                    "customer_id": str(r.customer_id),
                    "customer_tier": str(r.customer_tier),
                    "qty": int(r.qty),
                    "due_day": int(r.due_day),
                }
            )

    postponed: list[dict[str, Any]] = []
    promoted: list[dict[str, Any]] = []

    for fg in all_fgs:
        ai_s = ai_stats.get(fg)
        sap_s = sap_stats.get(fg)
        rep_orders = orders_by_fg.get(fg, [])
        rep_ord = rep_orders[0] if rep_orders else {"order_id": fg, "customer_id": "N/A", "customer_tier": "STD"}
        is_mat_delayed = fg in affected_fgs

        if ai_s is not None and sap_s is not None:
            first_delta = int(ai_s["first_day"]) - int(sap_s["first_day"])
            wday_delta = round(ai_s["weighted_day"] - sap_s["weighted_day"], 2)
            early_delta = int(round(ai_s["early_qty"] - sap_s["early_qty"]))

            entry = {
                "fg_id": fg,
                "order_id": rep_ord["order_id"],
                "customer_id": rep_ord["customer_id"],
                "customer_tier": rep_ord["customer_tier"],
                "ai_first_day": int(ai_s["first_day"]),
                "sap_first_day": int(sap_s["first_day"]),
                "first_day_shift": first_delta,
                "weighted_day_shift": wday_delta,
                "early_qty_delta": early_delta,
                "material_delayed": is_mat_delayed,
                "lines": ai_s["lines"],
            }
            if first_delta < 0 or (early_delta > 0 and wday_delta <= -0.25) or (wday_delta <= -0.5):
                promoted.append(entry)
            elif first_delta > 0 or wday_delta >= 0.5 or (is_mat_delayed and early_delta < 0):
                postponed.append(entry)
            elif is_mat_delayed:
                # Even if SAP suffered identical material starvation, tag as delay-constrained
                postponed.append(entry)
        elif ai_s is not None and sap_s is None:
            promoted.append(
                {
                    "fg_id": fg,
                    "order_id": rep_ord["order_id"],
                    "customer_id": rep_ord["customer_id"],
                    "customer_tier": rep_ord["customer_tier"],
                    "ai_first_day": int(ai_s["first_day"]),
                    "sap_first_day": None,
                    "first_day_shift": -1,
                    "weighted_day_shift": -1.0,
                    "early_qty_delta": int(round(ai_s["early_qty"])),
                    "material_delayed": is_mat_delayed,
                    "lines": ai_s["lines"],
                }
            )
        elif sap_s is not None and ai_s is None:
            postponed.append(
                {
                    "fg_id": fg,
                    "order_id": rep_ord["order_id"],
                    "customer_id": rep_ord["customer_id"],
                    "customer_tier": rep_ord["customer_tier"],
                    "ai_first_day": None,
                    "sap_first_day": int(sap_s["first_day"]),
                    "first_day_shift": 1,
                    "weighted_day_shift": 1.0,
                    "early_qty_delta": -int(round(sap_s["early_qty"])),
                    "material_delayed": is_mat_delayed,
                    "lines": [],
                }
            )

    promoted.sort(key=lambda x: (-int(x["early_qty_delta"]), int(x["first_day_shift"]), x["fg_id"]))
    postponed.sort(
        key=lambda x: (
            not bool(x["material_delayed"]),
            -int(x["first_day_shift"]),
            -float(x["weighted_day_shift"]),
            x["fg_id"],
        )
    )

    ai_early_total = int(round(sum(s["early_qty"] for s in ai_stats.values())))
    sap_early_total = int(round(sum(s["early_qty"] for s in sap_stats.values())))
    early_recovered = ai_early_total - sap_early_total

    # Build concise deterministic summary sentence for Action bullet
    parts: list[str] = []
    if postponed:
        top_post = ", ".join(
            f"{p['order_id']} ({p['customer_id']} / {p['fg_id']}"
            + (f", Day {p['sap_first_day']}->{p['ai_first_day']}" if p["ai_first_day"] is not None and p["sap_first_day"] is not None and p["first_day_shift"] > 0 else ", material-gated")
            + ")"
            for p in postponed[:2]
        )
        parts.append(f"deferred/re-sequenced delayed order(s) {top_post}")
    if promoted:
        top_prom = ", ".join(
            f"{p['order_id']} ({p['customer_id']} / {p['fg_id']}"
            + (f", pulled to Day {p['ai_first_day']}" if p["sap_first_day"] is not None and p["first_day_shift"] < 0 else f", +{p['early_qty_delta']:,} early units")
            + ")"
            for p in promoted[:2]
        )
        parts.append(f"promoted material-ready order(s) {top_prom} onto active lines")

    if parts:
        action_summary = "AI rescheduler " + " and ".join(parts)
        if early_recovered > 0:
            action_summary += f" (recovering +{early_recovered:,} early-window TV units vs. Legacy SAP)."
        else:
            action_summary += " while batching model campaigns to curb changeover losses."
    else:
        action_summary = (
            "AI rescheduler preserved core line allocation while re-batching campaigns to "
            "respect pre-shipment QC/customs buffers and minimize changeover costs."
        )

    return {
        "affected_materials": sorted(delayed_mats),
        "affected_fg_skus": sorted(affected_fgs),
        "postponed_orders": postponed[:4],
        "promoted_orders": promoted[:4],
        "early_window_units_recovered": early_recovered,
        "action_summary": action_summary,
    }


def _format_trigger_text(
    active_delay_alerts: list[dict[str, Any]] | None,
    disruption_context: str | None,
) -> str:
    alerts = [a for a in (active_delay_alerts or []) if int(a.get("reported_delay_days", 0)) > 0]
    if alerts:
        top_items = []
        for a in alerts[:3]:
            mat = str(a.get("material_id", "UNKNOWN"))
            po = str(a.get("po_id", ""))
            d_days = int(a.get("reported_delay_days", 0))
            reason = str(a.get("delay_reason", "Upstream Delay"))
            po_tag = f" ({po})" if po else ""
            top_items.append(f"{mat}{po_tag} delayed +{d_days}d [{reason}]")
        extra = f" (+{len(alerts) - 3} more alert(s))" if len(alerts) > 3 else ""
        return "; ".join(top_items) + extra
    if disruption_context:
        return disruption_context
    return "Nominal daily planning run (zero active upstream material delay alerts)"


def generate_v2_explanation_bullets(
    comparison_df: pd.DataFrame,
    *,
    selected_option: str = "Option B",
    baseline_code: str = "SAP Static",
    disruption_context: str | None = None,
    active_delay_alerts: list[dict[str, Any]] | None = None,
    swap_analysis: dict[str, Any] | None = None,
    negotiation_candidates: list[dict[str, Any]] | None = None,
    escape_dollar: bool = False,
) -> list[str]:
    """Generate the 4 structured v2 executive bullets: Trigger, Action, Cost Impact, Negotiation Advice."""
    d_sym = "\\$" if escape_dollar else "$"
    by_code: dict[str, dict[str, Any]] = (
        {str(r["Short_Code"]): r.to_dict() for _, r in comparison_df.iterrows()}
        if not comparison_df.empty
        else {}
    )

    sel_row = by_code.get(selected_option) or by_code.get("Option B")
    base_row = next(
        (by_code[k] for k in (baseline_code, "SAP Static", "Deterministic CP-SAT", "FCFS") if k in by_code),
        None,
    )

    # (a) Trigger
    trigger_text = _format_trigger_text(active_delay_alerts, disruption_context)
    bullets: list[str] = [f"Trigger: {trigger_text}."]

    # (b) Action
    if swap_analysis and swap_analysis.get("action_summary"):
        bullets.append(f"Action: {swap_analysis['action_summary']}")
    elif sel_row is not None:
        bullets.append(
            f"Action: Selected {selected_option} batches production into "
            f"{int(sel_row['Total_Changeovers'])} line switch(es) while enforcing pre-delivery QC/customs buffers."
        )

    # (c) Cost Impact
    if sel_row is not None:
        sel_chg = float(sel_row.get("Changeover_Cost_USD", 0.0))
        sel_sla = float(sel_row.get("SLA_Penalty_Cost_USD", 0.0))
        sel_hold = float(sel_row.get("Holding_Cost_USD", 0.0))
        sel_tot = float(sel_row.get("Total_Disruption_Cost_USD", sel_chg + sel_sla + sel_hold))
        sel_otd = float(sel_row.get("OTD_Pct", 0.0))
        sel_sw = int(sel_row.get("Total_Changeovers", 0))

        if base_row is not None:
            b_chg = float(base_row.get("Changeover_Cost_USD", 0.0))
            b_sla = float(base_row.get("SLA_Penalty_Cost_USD", 0.0))
            b_hold = float(base_row.get("Holding_Cost_USD", 0.0))
            b_tot = float(base_row.get("Total_Disruption_Cost_USD", b_chg + b_sla + b_hold))
            b_name = str(base_row.get("Short_Code", baseline_code))

            tot_saved = b_tot - sel_tot
            chg_saved = b_chg - sel_chg
            sla_saved = b_sla - sel_sla
            otd_delta = sel_otd - float(base_row.get("OTD_Pct", 0.0))
            saved_verb = "saves" if tot_saved >= 0 else "adds"
            saved_pct = (100.0 * tot_saved / b_tot) if b_tot > 0 else 0.0

            bullets.append(
                f"Cost Impact ({selected_option} vs. {b_name}): Total disruption cost {d_sym}{sel_tot:,.2f} "
                f"(Changeover {d_sym}{sel_chg:,.2f} [{sel_sw} switches] + Contract Penalty {d_sym}{sel_sla:,.2f} "
                f"+ Holding {d_sym}{sel_hold:,.2f}) — {saved_verb} {d_sym}{abs(tot_saved):,.2f} ({saved_pct:+.1f}%) "
                f"[Changeover delta: {d_sym}{chg_saved:+,.2f}, Penalty delta: {d_sym}{sla_saved:+,.2f}], "
                f"delivering {sel_otd:.1f}% OTD ({otd_delta:+.1f} pp) in {float(sel_row['Solver_Runtime_Sec']):.2f}s."
            )
        else:
            bullets.append(
                f"Cost Impact ({selected_option}): Total disruption cost {d_sym}{sel_tot:,.2f} "
                f"(Changeover {d_sym}{sel_chg:,.2f} + Contract Penalty {d_sym}{sel_sla:,.2f} + Holding {d_sym}{sel_hold:,.2f}) "
                f"with {sel_otd:.1f}% OTD in {float(sel_row['Solver_Runtime_Sec']):.2f}s."
            )

    # (d) Negotiation Advice
    cands = negotiation_candidates or []
    if cands:
        top = cands[0]
        oid = str(top["order_id"])
        cid = str(top["customer_id"])
        fg = str(top["fg_id"])
        ext = int(top.get("suggested_extension_days", 2))
        sav = float(top.get("projected_cost_saving", top.get("projected_cost_saving_est", 0.0)))
        chg_sav = float(top.get("projected_changeover_saving", 0.0))
        pen_sav = float(top.get("projected_penalty_saving", 0.0))
        sw_av = int(top.get("changeovers_avoided", 0))
        if sav > 0:
            bullets.append(
                f"Negotiation Advice: Request a +{ext}-day deadline extension from {cid} on {oid} ({fg}) "
                f"to save {d_sym}{sav:,.2f} (Changeover saving: {d_sym}{chg_sav:,.2f} [{sw_av} switch(es) avoided], "
                f"SLA penalty saving: {d_sym}{pen_sav:,.2f}); if the client refuses, lock the deadline or boost its priority weight."
            )
        else:
            bullets.append(
                f"Negotiation Advice: Bottleneck order {oid} ({cid}, {fg}) is constrained by upstream material ETA; "
                f"confirm expediting or request a +{ext}-day buffer if secondary delays materialize."
            )
    else:
        bullets.append(
            "Negotiation Advice: All negotiable orders are on track within their pre-shipment testing and customs windows — no client extension required."
        )

    return bullets


def generate_tradeoff_narrative(
    comparison_df: pd.DataFrame,
    disruption_context: str | None = None,
    baseline_code: str = "Deterministic CP-SAT",
    *,
    selected_option: str = "Option B",
    active_delay_alerts: list[dict[str, Any]] | None = None,
    swap_analysis: dict[str, Any] | None = None,
    negotiation_candidates: list[dict[str, Any]] | None = None,
) -> str:
    """Generate a structured, deterministic executive trade-off briefing in Markdown."""
    if comparison_df.empty:
        return "No schedule evaluation data available."

    by_code: dict[str, dict[str, Any]] = {
        str(r["Short_Code"]): r.to_dict() for _, r in comparison_df.iterrows()
    }

    opt_a = by_code.get("Option A")
    opt_b = by_code.get("Option B")
    opt_c = by_code.get("Option C")

    lines: list[str] = []
    lines.append("### Executive AI-APS Rescheduling Recommendation")

    v2_bullets = generate_v2_explanation_bullets(
        comparison_df,
        selected_option=selected_option,
        baseline_code=baseline_code,
        disruption_context=disruption_context,
        active_delay_alerts=active_delay_alerts,
        swap_analysis=swap_analysis,
        negotiation_candidates=negotiation_candidates,
        escape_dollar=True,
    )
    for b in v2_bullets:
        prefix, _, body = b.partition(":")
        lines.append(f"- **{prefix}:**{body}")

    lines.append("\n#### Pareto Scenario Breakdown")

    if opt_a is not None:
        a_chg = float(opt_a.get("Changeover_Cost_USD", 0.0))
        a_sla = float(opt_a.get("SLA_Penalty_Cost_USD", 0.0))
        a_tot = float(opt_a.get("Total_Disruption_Cost_USD", a_chg + a_sla + float(opt_a.get("Holding_Cost_USD", 0.0))))
        lines.append(
            f"1. **Option A — Strict Contract & VIP Protection (`{opt_a['Arrival_Policy']}` policy):** "
            f"Delivers **{opt_a['VIP_OTD_Pct']:.1f}%** VIP OTD (overall OTD **{opt_a['OTD_Pct']:.1f}%**, "
            f"Total Cost **\\${a_tot:,.2f}** = Changeover **\\${a_chg:,.2f}** + SLA Penalty **\\${a_sla:,.2f}**). "
            f"Enforces zero deadline extensions and prioritizes strict VIP contractual windows, leaving `STD` at "
            f"**{opt_a['STD_OTD_Pct']:.1f}%** and `ECO` at **{opt_a['ECO_OTD_Pct']:.1f}%**."
        )

    if opt_b is not None:
        b_chg = float(opt_b.get("Changeover_Cost_USD", 0.0))
        b_sla = float(opt_b.get("SLA_Penalty_Cost_USD", 0.0))
        b_tot = float(opt_b.get("Total_Disruption_Cost_USD", b_chg + b_sla + float(opt_b.get("Holding_Cost_USD", 0.0))))
        lines.append(
            f"2. **Option B — Minimum Total Cost (`{opt_b['Arrival_Policy']}` policy, Recommended):** "
            f"Achieves Total Cost **\\${b_tot:,.2f}** (Changeover **\\${b_chg:,.2f}** [{int(opt_b['Total_Changeovers'])} switches] "
            f"+ SLA Penalty **\\${b_sla:,.2f}**) with **{opt_b['OTD_Pct']:.1f}%** overall OTD "
            f"(VIP **{opt_b['VIP_OTD_Pct']:.1f}%**, STD **{opt_b['STD_OTD_Pct']:.1f}%**, ECO **{opt_b['ECO_OTD_Pct']:.1f}%**), "
            f"Shared-BOM utilization **{opt_b['Shared_BOM_Util_Pct']:.1f}%**, and Stability **{opt_b['Schedule_Stability_Pct']:.1f}%**."
        )

    if opt_c is not None:
        c_chg = float(opt_c.get("Changeover_Cost_USD", 0.0))
        c_sla = float(opt_c.get("SLA_Penalty_Cost_USD", 0.0))
        c_tot = float(opt_c.get("Total_Disruption_Cost_USD", c_chg + c_sla + float(opt_c.get("Holding_Cost_USD", 0.0))))
        lines.append(
            f"3. **Option C — Low-Changeover & Negotiation-Assisted (`{opt_c['Arrival_Policy']}` policy):** "
            f"Minimizes 65\"/55\" line re-tooling to **{int(opt_c['Total_Changeovers'])}** total switches "
            f"(Changeover Cost **\\${c_chg:,.2f}**, `{int(opt_c['Changeover_Cap_Lost_Units'])}` capacity units lost, "
            f"Stability **{opt_c['Schedule_Stability_Pct']:.1f}%**), achieving **{opt_c['OTD_Pct']:.1f}%** OTD "
            f"and Total Cost **\\${c_tot:,.2f}**."
        )

    if opt_a is not None and opt_b is not None and opt_c is not None:
        lines.append("\n#### Planner Action Guidance (`MES` Release)")
        lines.append(
            "- **Approve `Option B`** for daily ODM operations to minimize total financial loss across changeover switching, contractual SLA penalties, and WIP holding while protecting multi-tier fairness.\n"
            "- **Switch to `Option A`** when key clients refuse deadline extensions and enforce strict contractual launch dates.\n"
            "- **Switch to `Option C`** when combining client deadline negotiations (`+1..+3` days) with minimal line changeover disruption on the shop floor."
        )

    return "\n".join(lines)
