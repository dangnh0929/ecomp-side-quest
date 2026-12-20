"""High-Resolution 300-DPI Report Figure Generator (Day 9 — Dec 24).

Reads strictly from the frozen experimental CSV tables under ``report/tables/`` and
exports three publication-grade 300-DPI PNG figures under ``report/figures/`` for
Chapter 4.3 of the ``ecomp2027`` report:

  1. ``report/figures/fig4_x_cost_breakdown.png``
     Total Financial Loss Breakdown (Changeover + SLA Penalty + WIP Holding)
     comparing Legacy SAP Static, FCFS, and AI Options A/B/C across Official
     data_2 (84-day) and 30-Day Rolling (110,000 TVs/month) benchmarks.
  2. ``report/figures/fig4_y_otd_big_vs_small.png``
     Order On-Time Delivery (with 7-day QC testing & customs buffers enforced)
     across Big (VIP), Mid (STD), and Small (ECO) clients.
  3. ``report/figures/fig4_z_negotiation_and_scalability.png``
     Client Negotiation Cost-Saving Curve ($17,000 switch crossover) and
     High-Volume Solver Runtime Scalability (< 5s at >100k units/month).

Run via CLI:
    conda deactivate; .\\.venv\\Scripts\\python.exe -m src.kpi.plot_report_figures
"""

from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
TABLES_DIR = ROOT / "report" / "tables"
FIGURES_DIR = ROOT / "report" / "figures"

METHOD_ORDER = ["SAP Static", "FCFS", "Option A", "Option B", "Option C"]
METHOD_LABELS = ["SAP Static\n(Baseline)", "FCFS", "AI Option A\n(Strict VIP)", "AI Option B\n(Recommended)", "AI Option C\n(Low-Switch)"]

DISCLOSURE_NOTE = (
    "Source: Frozen synthetic ODM TV manufacturing benchmarks (report/tables/, 2026-12-20; "
    "publicly calibrated, zero confidential corporate records — ecomp2027 compliance)."
)


def _configure_style() -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 9.5,
            "axes.titlesize": 11.0,
            "axes.titleweight": "bold",
            "axes.labelsize": 9.5,
            "axes.edgecolor": "#334155",
            "axes.linewidth": 0.8,
            "xtick.labelsize": 8.5,
            "ytick.labelsize": 8.5,
            "legend.fontsize": 8.5,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "savefig.facecolor": "white",
            "savefig.dpi": 300,
        }
    )


def plot_fig4_x_cost_breakdown(out_path: Path) -> None:
    """Figure 4.X: Stacked Total Financial Loss Breakdown across data_2 (84d) and 30d Rolling (110k/mo)."""
    demo_df = pd.read_csv(TABLES_DIR / "benchmark_demo_stories.csv")
    d2_df = (
        demo_df[demo_df["scenario_id"] == "Official_Data2_84d"]
        .set_index("short_code")
        .reindex(METHOD_ORDER)
    )
    roll_df = (
        pd.read_csv(TABLES_DIR / "benchmark_rolling_30d_summary.csv")
        .set_index("short_code")
        .reindex(METHOD_ORDER)
    )

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.6, 5.2), dpi=300)
    x = np.arange(len(METHOD_ORDER))
    w = 0.56

    c_chg = "#1D4ED8"   # Cobalt blue — Economic Changeover Cost
    c_sla = "#DC2626"   # Crimson red — Contractual SLA Late Penalty
    c_hold = "#94A3B8"  # Cool slate — WIP / Inventory Holding Cost

    # Panel (a): Official data_2 (84-Day, 56,355 TVs) in $ Millions
    chg_a = d2_df["Changeover_Cost_USD"].to_numpy() / 1e6
    sla_a = d2_df["SLA_Penalty_Cost_USD"].to_numpy() / 1e6
    hold_a = d2_df["Holding_Cost_USD"].to_numpy() / 1e6
    tot_a = d2_df["Total_Disruption_Cost_USD"].to_numpy() / 1e6
    sav_a = d2_df["Cost_Saved_Pct_vs_SAP"].to_numpy()

    ax1.bar(x, chg_a, w, label="Economic Changeover Cost (~$17k/switch)", color=c_chg, edgecolor="white", linewidth=0.6)
    ax1.bar(x, sla_a, w, bottom=chg_a, label="Contractual SLA Late Penalty", color=c_sla, edgecolor="white", linewidth=0.6)
    ax1.bar(x, hold_a, w, bottom=chg_a + sla_a, label="WIP & Inventory Holding Cost", color=c_hold, edgecolor="white", linewidth=0.6)

    # Highlight recommended Option B column subtly
    ax1.axvspan(3 - 0.37, 3 + 0.37, color="#EFF6FF", zorder=0)
    ax1.set_title("(a) Official data_2 (84-Day, 56,355 TVs, 82 Shipments)", pad=10)
    ax1.set_ylabel("Total Disruption Cost (USD Millions)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(METHOD_LABELS)
    ax1.set_ylim(0, max(tot_a) * 1.24)
    ax1.yaxis.set_major_formatter(mtick.FormatStrFormatter("$%.1fM"))
    ax1.grid(axis="y", linestyle="--", alpha=0.35, zorder=0)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    for idx, (tv, sp) in enumerate(zip(tot_a, sav_a)):
        tag = f"${tv:.2f}M"
        if idx == 0:
            sub = "(Baseline)"
            col = "#334155"
        elif sp >= 0:
            sub = f"(-{sp:.1f}%)"
            col = "#047857" if idx == 3 else "#0F766E"
        else:
            sub = f"(+{abs(sp):.1f}%)"
            col = "#B91C1C"
        weight = "bold" if idx == 3 else "normal"
        ax1.text(idx, tv + 0.08, f"{tag}\n{sub}", ha="center", va="bottom", fontsize=8.0, fontweight=weight, color=col)

    # Panel (b): 30-Day Rolling Simulation (110,000 TVs/month) in $ Thousands
    chg_b = roll_df["final_Changeover_Cost_USD"].to_numpy() / 1e3
    sla_b = roll_df["final_SLA_Penalty_Cost_USD"].to_numpy() / 1e3
    hold_b = roll_df["final_Holding_Cost_USD"].to_numpy() / 1e3
    tot_b = roll_df["final_Total_Disruption_Cost_USD"].to_numpy() / 1e3
    sav_b = roll_df["final_Cost_Saved_Pct_vs_SAP"].to_numpy()

    ax2.bar(x, chg_b, w, color=c_chg, edgecolor="white", linewidth=0.6)
    ax2.bar(x, sla_b, w, bottom=chg_b, color=c_sla, edgecolor="white", linewidth=0.6)
    ax2.bar(x, hold_b, w, bottom=chg_b + sla_b, color=c_hold, edgecolor="white", linewidth=0.6)

    ax2.axvspan(3 - 0.37, 3 + 0.37, color="#EFF6FF", zorder=0)
    ax2.set_title("(b) 30-Day Rolling Factory Simulation (110,000 TVs/mo)", pad=10)
    ax2.set_ylabel("Total Disruption Cost (USD Thousands)")
    ax2.set_xticks(x)
    ax2.set_xticklabels(METHOD_LABELS)
    ax2.set_ylim(0, max(tot_b) * 1.24)
    ax2.yaxis.set_major_formatter(mtick.FormatStrFormatter("$%.0fk"))
    ax2.grid(axis="y", linestyle="--", alpha=0.35, zorder=0)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    for idx, (tv, sp) in enumerate(zip(tot_b, sav_b)):
        tag = f"${tv:.1f}k"
        sub = "(Baseline)" if idx == 0 else f"(-{sp:.1f}%)"
        col = "#334155" if idx == 0 else ("#047857" if idx == 3 else "#0F766E")
        weight = "bold" if idx == 3 else "normal"
        ax2.text(idx, tv + 14.0, f"{tag}\n{sub}", ha="center", va="bottom", fontsize=8.0, fontweight=weight, color=col)

    handles, labels = ax1.get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 0.96), ncol=3, frameon=False)
    fig.suptitle("Figure 4.X: Total Financial Disruption Cost Breakdown — Legacy SAP vs. AI-APS Options", y=0.995, fontsize=12.0, fontweight="bold")
    fig.text(0.5, 0.01, DISCLOSURE_NOTE, ha="center", fontsize=7.5, color="#475569", style="italic")

    plt.tight_layout(rect=[0.0, 0.035, 1.0, 0.89])
    fig.savefig(out_path, dpi=300)
    plt.close(fig)


def plot_fig4_y_otd_big_vs_small(out_path: Path) -> None:
    """Figure 4.Y: On-Time Delivery % Across Big (VIP), Mid (STD), and Small (ECO) Clients."""
    demo_df = pd.read_csv(TABLES_DIR / "benchmark_demo_stories.csv")
    d2_df = (
        demo_df[demo_df["scenario_id"] == "Official_Data2_84d"]
        .set_index("short_code")
        .reindex(METHOD_ORDER)
    )
    roll_df = (
        pd.read_csv(TABLES_DIR / "benchmark_rolling_30d_summary.csv")
        .set_index("short_code")
        .reindex(METHOD_ORDER)
    )

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.6, 5.2), dpi=300)
    x = np.arange(len(METHOD_ORDER))
    bw = 0.17

    colors = {
        "Overall": "#0F172A",
        "VIP": "#1D4ED8",
        "STD": "#0D9488",
        "ECO": "#D97706",
    }

    def _draw_panel(ax, df: pd.DataFrame, cols: tuple[str, str, str, str], title: str) -> None:
        ax.axvspan(3 - 0.42, 3 + 0.42, color="#EFF6FF", zorder=0)
        offsets = [-1.65 * bw, -0.55 * bw, 0.55 * bw, 1.65 * bw]
        names = [
            ("Overall", "Overall OTD%"),
            ("VIP", "Big Clients (VIP)"),
            ("STD", "Mid Clients (STD)"),
            ("ECO", "Small Clients (ECO)"),
        ]
        for off, col_name, (ckey, lbl) in zip(offsets, cols, names):
            vals = df[col_name].to_numpy()
            bars = ax.bar(x + off, vals, bw, label=lbl, color=colors[ckey], edgecolor="white", linewidth=0.5, zorder=3)
            for idx_b, (bar, v) in enumerate(zip(bars, vals)):
                if ckey == "Overall" or idx_b == 3:
                    y_off = 1.4 if ckey != "STD" else 2.2
                    ax.text(
                        bar.get_x() + bar.get_width() / 2.0,
                        v + y_off,
                        f"{v:.1f}",
                        ha="center",
                        va="bottom",
                        fontsize=6.5,
                        fontweight="bold" if ckey == "Overall" else "normal",
                        color=colors[ckey],
                    )

        ax.axhline(90.0, color="#64748B", linestyle="--", linewidth=1.0, zorder=2, label="90% ODM Service Target")
        ax.set_title(title, pad=10)
        ax.set_ylabel("On-Time Delivery Rate (OTD %, Buffer-Enforced)")
        ax.set_xticks(x)
        ax.set_xticklabels(METHOD_LABELS)
        ax.set_ylim(45, 108)
        ax.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
        ax.grid(axis="y", linestyle=":", alpha=0.4, zorder=0)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

    _draw_panel(
        ax1,
        d2_df,
        ("OTD_Pct", "VIP_OTD_Pct", "STD_OTD_Pct", "ECO_OTD_Pct"),
        "(a) Official data_2 (84-Day, Full-Shipment Binary OTD)",
    )
    _draw_panel(
        ax2,
        roll_df,
        ("final_OTD_Pct", "final_VIP_OTD_Pct", "final_STD_OTD_Pct", "final_ECO_OTD_Pct"),
        "(b) 30-Day Rolling (110k TVs/mo, 7d QC + 3d Customs)",
    )

    handles, labels = ax1.get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 0.96), ncol=5, frameon=False)
    fig.suptitle("Figure 4.Y: Pre-Delivery Buffer-Enforced OTD% Across Big (VIP) vs. Mid/Small ODM Clients", y=0.995, fontsize=12.0, fontweight="bold")
    fig.text(0.5, 0.01, DISCLOSURE_NOTE, ha="center", fontsize=7.5, color="#475569", style="italic")

    plt.tight_layout(rect=[0.0, 0.035, 1.0, 0.89])
    fig.savefig(out_path, dpi=300)
    plt.close(fig)


def plot_fig4_z_negotiation_and_scalability(out_path: Path) -> None:
    """Figure 4.Z: Negotiation Cost-Saving Curve & Solver Runtime Scalability (< 5s at >100k/mo)."""
    neg_df = pd.read_csv(TABLES_DIR / "negotiation_sensitivity.csv")
    scal_df = pd.read_csv(TABLES_DIR / "benchmark_scalability.csv")
    roll_df = pd.read_csv(TABLES_DIR / "benchmark_rolling_30d_summary.csv").set_index("short_code")

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.6, 5.2), dpi=300)

    # Panel (a): Negotiation Cost-Saving Curve (Extension 0..+3d x Weight 1x / 2x / 5x + Strict Lock)
    non_lock = neg_df[neg_df["strict_lock"] == False]  # noqa: E712
    lock_row = neg_df[neg_df["strict_lock"] == True].iloc[0]  # noqa: E712

    w1 = non_lock[non_lock["weight_multiplier"] == 1.0].sort_values("extension_days")
    w2 = non_lock[non_lock["weight_multiplier"] == 2.0].sort_values("extension_days")
    w5 = non_lock[non_lock["weight_multiplier"] == 5.0].sort_values("extension_days")

    ax1.plot(w1["extension_days"], w1["Total_Disruption_Cost_USD"] / 1e3, marker="o", linewidth=2.2, color="#1D4ED8", label="Standard Priority (1.0x Weight)")
    ax1.plot(w2["extension_days"], w2["Total_Disruption_Cost_USD"] / 1e3, marker="s", linewidth=2.0, linestyle="--", color="#D97706", label="Escalated Priority (2.0x Weight)")
    ax1.plot(w5["extension_days"], w5["Total_Disruption_Cost_USD"] / 1e3, marker="^", linewidth=1.8, linestyle=":", color="#DC2626", label="High Pressure (5.0x Weight)")
    ax1.scatter(
        [0],
        [lock_row["Total_Disruption_Cost_USD"] / 1e3],
        s=120,
        color="#991B1B",
        marker="D",
        zorder=5,
        label="Client Refusal (strict_lock, 5x, +0d)",
    )

    ax1.annotate(
        "Refusal: $34.44k\n(2 switches = $34k)",
        xy=(0, 34.44),
        xytext=(0.25, 38.2),
        fontsize=8.0,
        fontweight="bold",
        color="#991B1B",
        arrowprops={"arrowstyle": "->", "color": "#991B1B", "lw": 1.1},
    )
    ax1.annotate(
        "Optimal +3d Negotiation:\n$17.46k (100% OTD, 1 switch)\nSaves $16,980 vs. Refusal!",
        xy=(3, 17.46),
        xytext=(0.75, 10.6),
        fontsize=8.0,
        fontweight="bold",
        color="#047857",
        bbox={"boxstyle": "round,pad=0.35", "fc": "#ECFDF5", "ec": "#10B981", "lw": 1.0},
        arrowprops={"arrowstyle": "->", "color": "#047857", "lw": 1.2},
    )

    ax1.set_title("(a) Client Negotiation Cost-Saving Curve (65\"↔55\", $17k Switch)", pad=10)
    ax1.set_xlabel("Negotiated Client B Deadline Extension (Days)")
    ax1.set_ylabel("Total Disruption Cost (USD Thousands)")
    ax1.set_xticks([0, 1, 2, 3])
    ax1.set_xticklabels(["+0d\n(None)", "+1d", "+2d", "+3d\n(Optimal)"])
    ax1.set_ylim(8, 45)
    ax1.yaxis.set_major_formatter(mtick.FormatStrFormatter("$%.0fk"))
    ax1.grid(True, linestyle="--", alpha=0.35)
    ax1.legend(loc="upper right", frameon=True, facecolor="white", framealpha=0.94, fontsize=7.6)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    # Panel (b): Solver Runtime Scalability (< 5s Interactive Web SLA at >100k TVs/month)
    labels_b = [
        "Small Test\n3.8k units\n(L=1)",
        "Mid Factory\n33k / mo\n(L=50)",
        "Official data_2\n56.4k / 84d\n(L=10)",
        "Factory Scale\n110k / mo\n(L=100)",
        "30d Rolling\n110k / mo\n(Mean / p95)",
    ]
    runtimes = list(scal_df["Solver_Runtime_Sec"].to_numpy()) + [float(roll_df.loc["Option B", "mean_Runtime_Sec"])]
    p95_roll = float(roll_df.loc["Option B", "p95_Runtime_Sec"])
    xb = np.arange(len(labels_b))
    bar_colors = ["#64748B", "#3B82F6", "#2563EB", "#1D4ED8", "#047857"]

    bars = ax2.bar(xb, runtimes, width=0.52, color=bar_colors, edgecolor="white", linewidth=0.7, zorder=3)
    # Add p95 whisker marker on the 30d Rolling bar
    ax2.plot([4, 4], [runtimes[4], p95_roll], color="#065F46", linewidth=2.0, zorder=4)
    ax2.scatter([4], [p95_roll], color="#065F46", marker="_", s=160, linewidths=2.2, zorder=5)

    ax2.axhline(5.0, color="#DC2626", linestyle="--", linewidth=1.3, zorder=2, label="5.0s Interactive Web SLA Target")

    for idx, (bar, rt) in enumerate(zip(bars, runtimes)):
        if idx == 4:
            ax2.text(idx, p95_roll + 0.14, f"mean {rt:.2f}s\np95 {p95_roll:.2f}s", ha="center", va="bottom", fontsize=7.8, fontweight="bold", color="#065F46")
        else:
            ax2.text(idx, rt + 0.12, f"{rt:.2f}s", ha="center", va="bottom", fontsize=8.3, fontweight="bold" if idx == 3 else "normal", color="#0F172A")

    speedup_110k = float(scal_df.loc[scal_df["profile"] == "Factory_Scale_110k_mo", "Speedup_vs_Manual_3_5h_x"].iloc[0])
    ax2.text(
        0.03,
        0.93,
        f"Factory Scale (110k TVs/mo): 4.05s\nvs. 3.5h Manual SAP/Excel ({speedup_110k:,.0f}× faster)",
        transform=ax2.transAxes,
        va="top",
        ha="left",
        fontsize=8.0,
        fontweight="bold",
        color="#1E3A8A",
        bbox={"boxstyle": "round,pad=0.35", "fc": "#EFF6FF", "ec": "#3B82F6", "lw": 0.9},
    )

    ax2.set_title("(b) CP-SAT Runtime Scalability via Auto Lot-Scaling (L)", pad=10)
    ax2.set_ylabel("Wall-Clock Solver Runtime (Seconds)")
    ax2.set_xticks(xb)
    ax2.set_xticklabels(labels_b)
    ax2.set_ylim(0, 6.2)
    ax2.grid(axis="y", linestyle="--", alpha=0.35, zorder=0)
    ax2.legend(loc="upper right", frameon=True, facecolor="white", framealpha=0.92, fontsize=8.0)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.suptitle("Figure 4.Z: Negotiation Cost-Saving Crossover & High-Volume Solver Runtime Scalability", y=0.985, fontsize=12.0, fontweight="bold")
    fig.text(0.5, 0.01, DISCLOSURE_NOTE, ha="center", fontsize=7.5, color="#475569", style="italic")

    plt.tight_layout(rect=[0.0, 0.035, 1.0, 0.93])
    fig.savefig(out_path, dpi=300)
    plt.close(fig)


def generate_all_report_figures() -> list[Path]:
    _configure_style()
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    outputs = [
        FIGURES_DIR / "fig4_x_cost_breakdown.png",
        FIGURES_DIR / "fig4_y_otd_big_vs_small.png",
        FIGURES_DIR / "fig4_z_negotiation_and_scalability.png",
    ]
    plot_fig4_x_cost_breakdown(outputs[0])
    plot_fig4_y_otd_big_vs_small(outputs[1])
    plot_fig4_z_negotiation_and_scalability(outputs[2])
    return outputs


if __name__ == "__main__":
    paths = generate_all_report_figures()
    for p in paths:
        print(f"Exported 300-DPI figure: {p}")
