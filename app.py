"""Enterprise ERP-Integrated AI-APS Decision Support System (Streamlit Web App).

Target Competition: 2027 E-Business System Creative Application Competition (ecomp2027)
Architecture:
  - Tab 1: ERP Master Data & Shared-BOM Explorer (SD, PP/MRP, MM)
  - Tab 2: AI Supplier Delay Risk Radar (Layer 1 Quantile LightGBM / GBR)
  - Tab 3: Baseline Schedule & 3 Trade-Off Options (Layer 2 Risk-Aware CP-SAT)
  - Tab 4: Disruption What-If Simulator (Dynamic Rolling-Horizon Rescheduling)
"""

from __future__ import annotations

import plotly.express as px
import plotly.graph_objects as go
import pandas as pd
import streamlit as st

from src.explain.trade_off_narrator import generate_tradeoff_narrative
from src.kpi.evaluator import EvaluationReport, build_comparison_table, evaluate_schedule
from src.ml.delay_predictor import DelayPredictionResult, QuantileDelayPredictor
from src.solver.baselines import run_all_baselines
from src.solver.cpsat_rescheduler import (
    ODMDataBundle,
    ScheduleResult,
    build_item_disruption_map,
    compute_effective_po_arrivals,
    load_odm_bundle,
    solve_three_tradeoff_options,
)


st.set_page_config(
    page_title="ODM TV AI-APS Decision Support System",
    page_icon="📺",
    layout="wide",
    initial_sidebar_state="expanded",
)


# -----------------------------------------------------------------------------
# Cached Data, ML, and Optimization Pipelines
# -----------------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def get_odm_bundle(data_dir: str = "data/odm_tv_v1") -> ODMDataBundle:
    return load_odm_bundle(data_dir)


@st.cache_data(show_spinner=False)
def get_ml_predictions(backend_choice: str) -> DelayPredictionResult:
    bundle = get_odm_bundle()
    predictor = QuantileDelayPredictor(backend=backend_choice, random_state=2027)
    return predictor.fit_and_predict(bundle.supplier_history, bundle.po_arrivals)


@st.cache_data(show_spinner=False)
def run_initial_planning_suite(
    backend_choice: str,
    horizon_days: int,
    solver_time_limit: float,
) -> tuple[dict[str, ScheduleResult], dict[str, EvaluationReport], pd.DataFrame]:
    bundle = get_odm_bundle()
    ml_res = get_ml_predictions(backend_choice)

    baselines = run_all_baselines(
        bundle=bundle,
        po_predictions=ml_res.po_predictions,
        t0=0,
        horizon_days=horizon_days,
        max_time_in_seconds=solver_time_limit,
    )
    nominal_base_sched = baselines["Deterministic CP-SAT"].schedule_df

    options = solve_three_tradeoff_options(
        bundle=bundle,
        po_predictions=ml_res.po_predictions,
        t0=0,
        horizon_days=horizon_days,
        baseline_schedule_df=nominal_base_sched,
        max_time_in_seconds=solver_time_limit,
    )

    all_results: dict[str, ScheduleResult] = {**baselines, **options}
    realized_p80_po = compute_effective_po_arrivals(
        ml_res.po_predictions, arrival_mode="p80", t0=0
    )

    reports: dict[str, EvaluationReport] = {}
    for code, res in all_results.items():
        reports[code] = evaluate_schedule(
            result=res,
            bundle=bundle,
            realized_po_df=realized_p80_po,
            baseline_schedule_df=nominal_base_sched,
            simulate_realized=True,
        )

    comp_df = build_comparison_table(list(reports.values()))
    return all_results, reports, comp_df


@st.cache_data(show_spinner=False)
def run_disruption_whatif_suite(
    backend_choice: str,
    horizon_days: int,
    solver_time_limit: float,
    target_item: str,
    t0_day: int,
    extra_delay_days: int,
) -> tuple[
    ScheduleResult,
    dict[str, ScheduleResult],
    dict[str, EvaluationReport],
    pd.DataFrame,
    dict[str, int],
]:
    bundle = get_odm_bundle()
    ml_res = get_ml_predictions(backend_choice)
    init_results, _, _ = run_initial_planning_suite(
        backend_choice, horizon_days, solver_time_limit
    )

    pre_shock_opt_b = init_results["Option B"]
    shock_map = build_item_disruption_map(
        ml_res.po_predictions,
        target_item_id=target_item,
        extra_delay_days=extra_delay_days,
        t0=t0_day,
    )
    realized_shock_po = compute_effective_po_arrivals(
        ml_res.po_predictions,
        arrival_mode="p80",
        t0=t0_day,
        disruption_delays=shock_map,
    )

    # 0. Evaluate what happens if the factory keeps the unrescheduled pre-shock plan
    unrescheduled_placeholder = ScheduleResult(
        scenario_name="Unrescheduled Pre-Shock Plan (Stalled)",
        short_code="Pre-Shock (No Reschedule)",
        status="STATIC",
        arrival_mode="p80",
        horizon_days=pre_shock_opt_b.horizon_days,
        t0=t0_day,
        schedule_df=pre_shock_opt_b.schedule_df,
        effective_po_df=realized_shock_po,
        runtime_sec=0.0,
    )

    baselines_post = run_all_baselines(
        bundle=bundle,
        po_predictions=ml_res.po_predictions,
        t0=t0_day,
        horizon_days=horizon_days,
        baseline_schedule_df=pre_shock_opt_b.schedule_df,
        disruption_delays=shock_map,
        max_time_in_seconds=solver_time_limit,
    )
    options_post = solve_three_tradeoff_options(
        bundle=bundle,
        po_predictions=ml_res.po_predictions,
        t0=t0_day,
        horizon_days=horizon_days,
        baseline_schedule_df=pre_shock_opt_b.schedule_df,
        disruption_delays=shock_map,
        max_time_in_seconds=solver_time_limit,
    )

    all_post: dict[str, ScheduleResult] = {
        "Pre-Shock (No Reschedule)": unrescheduled_placeholder,
        "FCFS": baselines_post["FCFS"],
        "EDD / VIP": baselines_post["EDD / VIP"],
        "Deterministic CP-SAT": baselines_post["Deterministic CP-SAT"],
        **options_post,
    }

    reports_post: dict[str, EvaluationReport] = {}
    for code, res in all_post.items():
        reports_post[code] = evaluate_schedule(
            result=res,
            bundle=bundle,
            realized_po_df=realized_shock_po,
            baseline_schedule_df=pre_shock_opt_b.schedule_df,
            simulate_realized=True,
        )

    comp_post_df = build_comparison_table(list(reports_post.values()))
    return pre_shock_opt_b, all_post, reports_post, comp_post_df, shock_map


# -----------------------------------------------------------------------------
# Plotly Visualization Helpers
# -----------------------------------------------------------------------------
def plot_shared_bom_sankey(bundle: ODMDataBundle) -> go.Figure:
    """Render a 3-column RM -> SF -> FG Sankey diagram highlighting Shared-BOM contention."""
    items_df = bundle.items
    bom_df = bundle.bom

    type_map = dict(zip(items_df["item_id"], items_df["type"]))
    ordered_nodes = (
        items_df[items_df["type"] == "RM"]["item_id"].tolist()
        + items_df[items_df["type"] == "SF"]["item_id"].tolist()
        + items_df[items_df["type"] == "FG"]["item_id"].tolist()
    )
    node_idx = {item_id: idx for idx, item_id in enumerate(ordered_nodes)}

    parent_counts = bom_df.groupby("child_id")["parent_id"].nunique().to_dict()
    node_colors = []
    for item_id in ordered_nodes:
        t = type_map[item_id]
        is_shared = parent_counts.get(item_id, 0) >= 2
        if t == "RM":
            node_colors.append("#dc2626" if is_shared else "#f59e0b")
        elif t == "SF":
            node_colors.append("#2563eb" if is_shared else "#60a5fa")
        else:
            if "VIP" in item_id:
                node_colors.append("#16a34a")
            elif "STD" in item_id:
                node_colors.append("#0d9488")
            else:
                node_colors.append("#64748b")

    sources, targets, values, link_colors = [], [], [], []
    for r in bom_df.itertuples(index=False):
        c_id = str(r.child_id)
        p_id = str(r.parent_id)
        sources.append(node_idx[c_id])
        targets.append(node_idx[p_id])
        values.append(int(r.qty_per))
        link_colors.append(
            "rgba(220, 38, 38, 0.28)"
            if parent_counts.get(c_id, 0) >= 2
            else "rgba(100, 116, 139, 0.22)"
        )

    fig = go.Figure(
        data=[
            go.Sankey(
                node=dict(
                    pad=14,
                    thickness=18,
                    line=dict(color="#1e293b", width=0.6),
                    label=ordered_nodes,
                    color=node_colors,
                ),
                link=dict(
                    source=sources,
                    target=targets,
                    value=values,
                    color=link_colors,
                ),
            )
        ]
    )
    fig.update_layout(
        title="Two-Stage Shared-BOM Dependency Flow (Red/Dark-Blue = Shared Bottleneck Components)",
        height=440,
        margin=dict(l=15, r=15, t=45, b=15),
    )
    return fig


def plot_po_risk_intervals(po_preds: pd.DataFrame) -> go.Figure:
    """Plot planned arrival day vs. P50 / P80 / P90 quantile effective arrival windows."""
    df = po_preds.sort_values(["planned_arrival_day", "po_id"], ascending=[False, False]).copy()
    df["po_label"] = df["po_id"] + " (" + df["item_id"] + " | " + df["shipping_mode"] + ")"

    fig = go.Figure()
    for _, row in df.iterrows():
        fig.add_trace(
            go.Scatter(
                x=[row["planned_arrival_day"], row["eff_arrival_p90"]],
                y=[row["po_label"], row["po_label"]],
                mode="lines",
                line=dict(
                    color="#ef4444" if row["risk_tier"] == "HIGH" else "#94a3b8",
                    width=3,
                ),
                showlegend=False,
                hoverinfo="skip",
            )
        )

    for col, label, color, symbol in [
        ("planned_arrival_day", "ERP Planned Day", "#0f172a", "circle"),
        ("eff_arrival_p50", "ML P50 (Median)", "#3b82f6", "diamond"),
        ("eff_arrival_p80", "ML P80 (Option B/C)", "#f59e0b", "square"),
        ("eff_arrival_p90", "ML P90 (Option A)", "#dc2626", "triangle-right"),
    ]:
        fig.add_trace(
            go.Scatter(
                x=df[col],
                y=df["po_label"],
                mode="markers",
                name=label,
                marker=dict(size=10, color=color, symbol=symbol),
            )
        )

    fig.update_layout(
        title="Inbound PO Arrival Uncertainty Windows (ERP Planned vs. Quantile ML P50 / P80 / P90)",
        xaxis_title="Planning Horizon Day",
        yaxis_title="Purchase Order (Item | Mode)",
        height=500,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=15, r=15, t=65, b=20),
    )
    return fig


def plot_two_stage_gantt(
    sched_df: pd.DataFrame,
    title: str,
    horizon_days: int = 14,
    t0_marker: int | None = None,
) -> go.Figure:
    """Plot a daily line-by-line Two-Stage (SF + FG) campaign Gantt chart."""
    if sched_df.empty:
        fig = go.Figure()
        fig.update_layout(title=f"{title} (No Scheduled Runs)", height=360)
        return fig

    df = sched_df.copy()
    df["line_label"] = df["stage"] + " | " + df["line_id"]
    line_order = ["SF | SF_L1", "SF | SF_L2", "FG | FG_L1", "FG | FG_L2", "FG | FG_L3"]

    fig = go.Figure()
    palette = px.colors.qualitative.Bold + px.colors.qualitative.Safe
    items_sorted = sorted(df["item_id"].unique())
    color_map = {item: palette[idx % len(palette)] for idx, item in enumerate(items_sorted)}

    for item_id in items_sorted:
        sub = df[df["item_id"] == item_id]
        fig.add_trace(
            go.Bar(
                y=sub["line_label"],
                x=[0.88] * len(sub),
                base=sub["day"],
                orientation="h",
                name=item_id,
                marker_color=color_map[item_id],
                text=sub["start_qty"].astype(str) + "u",
                textposition="inside",
                customdata=sub[["day", "stage", "good_qty"]],
                hovertemplate=(
                    "<b>%{y}</b> — "
                    + item_id
                    + "<br>Day: %{customdata[0]}"
                    + "<br>Start Qty: %{text}"
                    + "<br>Good Output: %{customdata[2]} units<extra></extra>"
                ),
            )
        )

    if t0_marker is not None and t0_marker > 0:
        fig.add_vrect(
            x0=-0.2,
            x1=t0_marker - 0.05,
            fillcolor="rgba(148, 163, 184, 0.22)",
            line_width=0,
            annotation_text="Frozen MES Window",
            annotation_position="top left",
        )
        fig.add_vline(
            x=t0_marker - 0.05,
            line_dash="dash",
            line_color="#dc2626",
            line_width=2.5,
            annotation_text=f"ASN Trigger t0 = Day {t0_marker}",
            annotation_position="top right",
        )

    fig.update_layout(
        title=title,
        barmode="stack",
        xaxis=dict(title="Production Day", dtick=1, range=[-0.2, horizon_days + 0.2]),
        yaxis=dict(
            title="Stage | Line",
            categoryorder="array",
            categoryarray=list(reversed(line_order)),
        ),
        height=410,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
        margin=dict(l=15, r=15, t=70, b=25),
    )
    return fig


# -----------------------------------------------------------------------------
# Main Streamlit Application Layout
# -----------------------------------------------------------------------------
def main() -> None:
    bundle = get_odm_bundle()

    with st.sidebar:
        st.markdown("## 🏭 ODM TV AI-APS Engine")
        st.caption(
            "ERP-Integrated Decision Support Module (`SD` • `PP/MRP` • `MM/ASN` • `MES`)"
        )
        st.divider()

        backend_label = st.selectbox(
            "Layer 1 Quantile ML Engine",
            options=["auto", "lightgbm", "sklearn"],
            index=0,
            help="Select LightGBM or scikit-learn GradientBoostingRegressor with Pinball Loss.",
        )
        horizon_days = st.slider(
            "Tactical Horizon (Days)", min_value=14, max_value=18, value=14, step=1
        )
        solver_time_limit = st.slider(
            "CP-SAT Max Time per Scenario (s)",
            min_value=2.0,
            max_value=15.0,
            value=4.0,
            step=1.0,
            help="Capped at <= 15s for real-time interactive ERP decision support.",
        )

        st.divider()
        st.markdown("### 📊 Active Plant Snapshot")
        c1, c2 = st.columns(2)
        c1.metric("Customer Orders", f"{len(bundle.orders)}")
        c2.metric("Total TV Demand", f"{int(bundle.orders['qty'].sum()):,}")
        c3, c4 = st.columns(2)
        c3.metric("SF / FG Lines", "2 / 3")
        c4.metric("Inbound POs", f"{len(bundle.po_arrivals)}")

    st.title("AI-Enabled Two-Stage Dynamic Production Rescheduling & Shared-BOM DSS")
    st.markdown(
        "**ODM Television Manufacturing Case (`ecomp2027`)** — Coupling **Quantile ML Supply Delay Prediction** "
        "with **Risk-Aware Two-Stage CP-SAT** (`SF` Panel/PCBA $\\rightarrow$ `FG` TV Assembly, Shared BOMs, Yield Loss, "
        "ODM $\\epsilon$-Fairness & Schedule Stability)."
    )

    ml_res = get_ml_predictions(backend_label)

    tab1, tab2, tab3, tab4 = st.tabs(
        [
            "1. ERP Master Data & Shared-BOM",
            "2. AI Supplier Delay Risk Radar",
            "3. Baseline & 3 Trade-Off Schedules",
            "4. Disruption What-If Simulator",
        ]
    )

    # =========================================================================
    # TAB 1: ERP Master Data & Shared-BOM Explorer
    # =========================================================================
    with tab1:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Finished TV SKUs (`FG`)", f"{len(bundle.items[bundle.items['type'] == 'FG'])}")
        m2.metric("Subassemblies (`SF`)", f"{len(bundle.items[bundle.items['type'] == 'SF'])}")
        m3.metric("Raw Components (`RM`)", f"{len(bundle.items[bundle.items['type'] == 'RM'])}")
        shared_cnt = int((bundle.bom.groupby("child_id")["parent_id"].nunique() >= 2).sum())
        m4.metric("Shared-BOM Bottlenecks", f"{shared_cnt} Items")

        st.plotly_chart(plot_shared_bom_sankey(bundle), width="stretch")

        col_left, col_right = st.columns([3, 2])
        with col_left:
            st.subheader("ERP `SD` — ODM Customer Sales Orders (`orders.csv`)")
            st.dataframe(bundle.orders, width="stretch", hide_index=True)
        with col_right:
            st.subheader("ERP `PP` — Two-Stage Production Lines (`lines.csv`)")
            st.dataframe(bundle.lines, width="stretch", hide_index=True)
            st.subheader("ERP `PP/MM` — Item Master (`items.csv`)")
            st.dataframe(bundle.items, width="stretch", height=260, hide_index=True)

    # =========================================================================
    # TAB 2: AI Supplier Delay Risk Radar (Layer 1 Quantile ML)
    # =========================================================================
    with tab2:
        po_preds = ml_res.po_predictions
        high_risk_cnt = int((po_preds["risk_tier"] == "HIGH").sum())

        r1, r2, r3, r4 = st.columns(4)
        r1.metric("Active ML Backend", ml_res.backend_used.upper())
        r2.metric("Training Shipments", f"{len(bundle.supplier_history):,}")
        r3.metric("High-Risk Inbound POs", f"{high_risk_cnt} / {len(po_preds)}")
        r4.metric(
            "Max P90 Predicted Delay",
            f"+{int(po_preds['ceil_delay_p90'].max())} days",
        )

        st.plotly_chart(plot_po_risk_intervals(po_preds), width="stretch")

        v_col1, v_col2 = st.columns(2)
        with v_col1:
            st.subheader("Out-of-Sample Pinball Loss & Coverage")
            st.dataframe(ml_res.validation_metrics, width="stretch", hide_index=True)
        with v_col2:
            st.subheader("Feature Importance (P80 Quantile Model)")
            fig_imp = px.bar(
                ml_res.feature_importances.head(8).iloc[::-1],
                x="importance_pct",
                y="feature",
                orientation="h",
                labels={"importance_pct": "Relative Importance (%)", "feature": "Feature"},
                color_discrete_sequence=["#2563eb"],
            )
            fig_imp.update_layout(height=270, margin=dict(l=10, r=10, t=15, b=15))
            st.plotly_chart(fig_imp, width="stretch")

        st.subheader("ERP `MM/ASN` — Active PO Risk Forecast Table")
        st.dataframe(po_preds, width="stretch", hide_index=True)

    # =========================================================================
    # TAB 3: Baseline Schedule & 3 Trade-Off Options (t0 = 0)
    # =========================================================================
    with tab3:
        with st.spinner("Solving 3 Baselines and 3 Risk-Aware CP-SAT Options..."):
            init_results, init_reports, init_comp_df = run_initial_planning_suite(
                backend_label, horizon_days, solver_time_limit
            )

        opt_b_kpi = init_reports["Option B"].kpi_summary
        det_kpi = init_reports["Deterministic CP-SAT"].kpi_summary
        sla_delta = float(det_kpi["SLA_Penalty_Cost_USD"]) - float(opt_b_kpi["SLA_Penalty_Cost_USD"])
        otd_delta = float(opt_b_kpi["OTD_Pct"]) - float(det_kpi["OTD_Pct"])

        k1, k2, k3, k4 = st.columns(4)
        k1.metric(
            "Option B Realized OTD%",
            f"{opt_b_kpi['OTD_Pct']:.1f}%",
            delta=f"{otd_delta:+.1f} pp vs. Deterministic CP-SAT",
        )
        k2.metric(
            "Option B SLA Penalty ($)",
            f"${float(opt_b_kpi['SLA_Penalty_Cost_USD']):,.0f}",
            delta=f"-${sla_delta:,.0f} saved" if sla_delta >= 0 else f"+${abs(sla_delta):,.0f}",
            delta_color="normal" if sla_delta >= 0 else "inverse",
        )
        k3.metric("Schedule Stability Index", f"{opt_b_kpi['Schedule_Stability_Pct']:.1f}%")
        k4.metric("Option B Solver Runtime", f"{opt_b_kpi['Solver_Runtime_Sec']:.2f} s")

        st.subheader("Executive KPI Benchmark (Evaluated under Realized P80 Supply Delays)")
        st.dataframe(init_comp_df, width="stretch", hide_index=True)

        g_col1, g_col2 = st.columns([2, 1])
        with g_col1:
            selected_view = st.selectbox(
                "Inspect Two-Stage (`SF` + `FG`) Line Gantt Schedule:",
                options=list(init_reports.keys()),
                index=list(init_reports.keys()).index("Option B"),
            )
            st.plotly_chart(
                plot_two_stage_gantt(
                    init_reports[selected_view].executed_schedule_df,
                    title=f"Executed Two-Stage Schedule — {init_reports[selected_view].scenario_name}",
                    horizon_days=horizon_days,
                ),
                width="stretch",
            )
        with g_col2:
            tier_melt = init_comp_df[
                ["Short_Code", "VIP_OTD_Pct", "STD_OTD_Pct", "ECO_OTD_Pct"]
            ].melt(
                id_vars=["Short_Code"],
                value_vars=["VIP_OTD_Pct", "STD_OTD_Pct", "ECO_OTD_Pct"],
                var_name="Tier",
                value_name="Tier_OTD_Pct",
            )
            tier_melt["Tier"] = tier_melt["Tier"].str.replace("_OTD_Pct", "", regex=False)
            fig_tier = px.bar(
                tier_melt,
                x="Short_Code",
                y="Tier_OTD_Pct",
                color="Tier",
                barmode="group",
                title="ODM Customer Tier OTD% Comparison",
                labels={"Tier_OTD_Pct": "On-Time Delivery (%)", "Short_Code": "Scenario"},
                color_discrete_map={"VIP": "#16a34a", "STD": "#2563eb", "ECO": "#f59e0b"},
            )
            fig_tier.update_layout(height=410, xaxis_title="", yaxis_range=[0, 105])
            st.plotly_chart(fig_tier, width="stretch")

        st.info(
            generate_tradeoff_narrative(
                init_comp_df,
                disruption_context="Initial Horizon Planning (t0 = Day 0) evaluated against P80 supply arrival delays.",
            )
        )

        csv_bytes = init_reports[selected_view].executed_schedule_df.to_csv(index=False).encode("utf-8")
        st.download_button(
            label=f"⬇️ Export Released MES Work Orders ({selected_view}) as CSV",
            data=csv_bytes,
            file_name=f"mes_work_orders_{selected_view.lower().replace(' ', '_')}.csv",
            mime="text/csv",
        )

    # =========================================================================
    # TAB 4: Disruption What-If Simulator (Live Finals Demo Workflow)
    # =========================================================================
    with tab4:
        st.subheader("🚨 Inbound ASN Supply Disruption Simulator (`MM` $\\rightarrow$ `AI-APS` $\\rightarrow$ `MES`)")
        sim_c1, sim_c2, sim_c3 = st.columns(3)
        with sim_c1:
            shock_item = st.selectbox(
                "Delayed Bottleneck Component (`item_id`)",
                options=["DRV_IC", "OC_PANEL_55", "PWR_BRD", "MAIN_SOC_4K", "OC_PANEL_65"],
                index=0,
            )
        with sim_c2:
            t0_sim = st.slider(
                "ASN Alert Rescheduling Day (`t0`)",
                min_value=1,
                max_value=6,
                value=2,
                help="Days [0, t0 - 1] are frozen in MES; days [t0, H - 1] are dynamically rescheduled.",
            )
        with sim_c3:
            extra_delay = st.slider(
                "Additional Vessel / Customs Delay (`+X` days)",
                min_value=1,
                max_value=8,
                value=4,
            )

        with st.spinner(
            f"Simulating {shock_item} +{extra_delay}d shock at Day {t0_sim} & re-optimizing Options A/B/C..."
        ):
            pre_opt_b, post_results, post_reports, post_comp_df, shock_map = (
                run_disruption_whatif_suite(
                    backend_label,
                    horizon_days,
                    solver_time_limit,
                    shock_item,
                    t0_sim,
                    extra_delay,
                )
            )

        stalled_kpi = post_reports["Pre-Shock (No Reschedule)"].kpi_summary
        res_opt_b_kpi = post_reports["Option B"].kpi_summary
        saved_sla = float(stalled_kpi["SLA_Penalty_Cost_USD"]) - float(
            res_opt_b_kpi["SLA_Penalty_Cost_USD"]
        )
        recovered_otd = float(res_opt_b_kpi["OTD_Pct"]) - float(stalled_kpi["OTD_Pct"])

        d1, d2, d3, d4 = st.columns(4)
        d1.metric(
            "Rescheduled Option B OTD%",
            f"{res_opt_b_kpi['OTD_Pct']:.1f}%",
            delta=f"{recovered_otd:+.1f} pp vs. Unrescheduled Stall",
        )
        d2.metric(
            "SLA Penalty Mitigated ($)",
            f"${saved_sla:,.0f}",
            delta=f"Down to ${float(res_opt_b_kpi['SLA_Penalty_Cost_USD']):,.0f}",
        )
        d3.metric(
            "Option B Stability Index",
            f"{res_opt_b_kpi['Schedule_Stability_Pct']:.1f}%",
            delta=f"Option C: {post_reports['Option C'].kpi_summary['Schedule_Stability_Pct']:.1f}%",
        )
        d4.metric(
            "Rescheduling Turnaround",
            f"{res_opt_b_kpi['Solver_Runtime_Sec']:.2f} s",
            delta="vs. ~4.0 hrs manual ERP rework",
        )

        affected_pos_str = ", ".join(f"{k} (+{v}d)" for k, v in shock_map.items()) or "None"
        st.caption(f"**Impacted Inbound POs:** {affected_pos_str}")

        gantt_left, gantt_right = st.columns(2)
        with gantt_left:
            st.plotly_chart(
                plot_two_stage_gantt(
                    post_reports["Pre-Shock (No Reschedule)"].executed_schedule_df,
                    title="Before Rescheduling: Stalled Shop-Floor Execution",
                    horizon_days=horizon_days,
                    t0_marker=t0_sim,
                ),
                width="stretch",
            )
        with gantt_right:
            post_choice = st.selectbox(
                "Compare Rescheduled Scenario:",
                options=["Option B", "Option A", "Option C", "FCFS", "EDD / VIP"],
                index=0,
            )
            st.plotly_chart(
                plot_two_stage_gantt(
                    post_reports[post_choice].executed_schedule_df,
                    title=f"After AI-APS Rescheduling: {post_reports[post_choice].scenario_name}",
                    horizon_days=horizon_days,
                    t0_marker=t0_sim,
                ),
                width="stretch",
            )

        st.subheader("Post-Disruption KPI Comparison Across Scenarios & Baselines")
        st.dataframe(post_comp_df, width="stretch", hide_index=True)

        st.success(
            generate_tradeoff_narrative(
                post_comp_df,
                disruption_context=(
                    f"Inbound ASN Alert at Day t0 = {t0_sim}: `{shock_item}` POs ({affected_pos_str}) "
                    f"delayed by +{extra_delay} days beyond ML P80 forecast."
                ),
                baseline_code="Pre-Shock (No Reschedule)",
            )
        )

        with st.expander("Inspect Order-by-Order Fulfillment & SLA Penalty Breakdown"):
            st.dataframe(
                post_reports[post_choice].order_fulfillment_df,
                width="stretch",
                hide_index=True,
            )


if __name__ == "__main__":
    main()
