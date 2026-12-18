"""Day 5 unit tests: Verify frozen experimental CSV tables, headline JSON consistency, and sensitivity matrix."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from src.kpi.run_benchmarks import run_negotiation_sensitivity_sweep


TABLES_DIR = Path("report/tables")


def test_frozen_master_csv_and_headline_files_exist() -> None:
    expected_files = (
        "benchmark_demo_stories.csv",
        "benchmark_rolling_30d.csv",
        "benchmark_rolling_30d_summary.csv",
        "negotiation_sensitivity.csv",
        "benchmark_scalability.csv",
        "headline_summary.json",
        "HEADLINE_RESULTS.md",
    )
    for fname in expected_files:
        fpath = TABLES_DIR / fname
        assert fpath.is_file(), f"Missing frozen benchmark artifact: {fpath}"


def test_frozen_demo_stories_and_rolling_tables_integrity() -> None:
    demo_df = pd.read_csv(TABLES_DIR / "benchmark_demo_stories.csv")
    assert set(demo_df["short_code"].unique()) == {"SAP Static", "FCFS", "Option A", "Option B", "Option C"}
    assert {"Story_A_Delay_Swap", "Story_B_Urgent_Negotiation", "Story_C_Shared_BOM_Shock", "Official_Data2_84d"}.issubset(
        set(demo_df["scenario_id"].unique())
    )

    # Option B saves positive cost vs Legacy SAP Static across every frozen story and official data_2
    opt_b_demo = demo_df[demo_df["short_code"] == "Option B"]
    assert (opt_b_demo["Cost_Saved_vs_SAP_USD"] > 0.0).all()

    rolling_df = pd.read_csv(TABLES_DIR / "benchmark_rolling_30d.csv")
    rolling_sum = pd.read_csv(TABLES_DIR / "benchmark_rolling_30d_summary.csv")
    assert len(rolling_df) == 30 * 5
    assert len(rolling_sum) == 5

    roll_b = rolling_sum[rolling_sum["short_code"] == "Option B"].iloc[0]
    assert float(roll_b["final_Cost_Saved_vs_SAP_USD"]) > 0.0
    assert float(roll_b["final_OTD_Pct"]) >= 95.0
    assert float(roll_b["p95_Runtime_Sec"]) < 5.0


def test_frozen_negotiation_sensitivity_and_scalability_consistency() -> None:
    sens_df = pd.read_csv(TABLES_DIR / "negotiation_sensitivity.csv")
    # 4 extensions x 3 weights + 1 strict_lock refusal row = 13 rows
    assert len(sens_df) == 13
    assert set(sens_df["extension_days"].unique()) == {0, 1, 2, 3}
    assert set(sens_df["weight_multiplier"].unique()) == {1.0, 2.0, 5.0}

    ext3 = sens_df[(sens_df["extension_days"] == 3) & (sens_df["weight_multiplier"] == 1.0)].iloc[0]
    refusal = sens_df[sens_df["strict_lock"] == True].iloc[0]
    assert float(ext3["Cost_Saved_vs_Baseline_USD"]) > 0.0
    assert float(ext3["Cost_Saved_vs_Refusal_USD"]) >= 16900.0
    assert int(refusal["Total_Changeovers"]) == 2
    assert int(ext3["Total_Changeovers"]) == 1

    scale_df = pd.read_csv(TABLES_DIR / "benchmark_scalability.csv")
    row_110k = scale_df[scale_df["profile"] == "Factory_Scale_110k_mo"].iloc[0]
    assert int(row_110k["auto_lot_size"]) == 100
    assert float(row_110k["Solver_Runtime_Sec"]) < 5.0

    # Cross-check JSON headline matches CSVs exactly
    headline = json.loads((TABLES_DIR / "headline_summary.json").read_text(encoding="utf-8"))
    assert "synthetic" in headline["disclosure"].lower()
    assert abs(
        float(headline["negotiation_sensitivity_highlight"]["saved_vs_refusal_usd"])
        - float(ext3["Cost_Saved_vs_Refusal_USD"])
    ) < 1e-6


def test_sensitivity_sweep_live_reproducibility() -> None:
    live_df = run_negotiation_sensitivity_sweep(extensions=(0, 3), weight_multipliers=(1.0, 5.0))
    assert len(live_df) == 5  # 2x2 + strict_lock
    ext3_row = live_df[(live_df["extension_days"] == 3) & (live_df["weight_multiplier"] == 1.0)].iloc[0]
    assert float(ext3_row["Changeover_Saved_vs_Refusal_USD"]) == 17000.0
    assert float(ext3_row["OTD_Pct"]) == 100.0
