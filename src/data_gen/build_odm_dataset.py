"""Reproducible ODM TV dataset builder and empirical calibration pipeline.

Generates the canonical 6-table CSV benchmark suite under ``data/odm_tv_v1/``:
  - items.csv            (RM, SF, FG item master with yields & transfer lags)
  - bom.csv              (Two-stage shared Bill of Materials: RM -> SF -> FG)
  - lines.csv            (SF & FG assembly lines with capacities & changeover losses)
  - orders.csv           (18 ODM customer orders across VIP, STD, ECO tiers)
  - po_arrivals.csv      (Active inbound Purchase Orders with logistics covariates)
  - supplier_history.csv (Historical PO shipment records for Layer 1 Quantile ML)

Provenance & Calibration Note:
  - Relational structure follows Microsoft AdventureWorks (MIT License) ERP tables
    (Product, BillOfMaterials, WorkOrderRouting, PurchaseOrderDetail, SalesOrderDetail)
    and Stadtler & Surie MLCLSP component commonality structure.
  - Inbound shipping delay distributions are calibrated to Sea-Intelligence maritime
    liner reliability bounds (3-8 day tail delays under port congestion) and optionally
    blend empirical late-delivery residuals if DataCo (CC BY 4.0) or SynDelay (Open Access)
    files are present under ``data/raw/``.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd


DEFAULT_OUTPUT_DIR = Path("data/odm_tv_v1")
DEFAULT_RAW_DIR = Path("data/raw")
DEFAULT_SEED = 2027


def _load_empirical_delay_pool(raw_dir: Optional[Path]) -> Optional[np.ndarray]:
    """Optionally extract empirical non-negative shipping delay days from data/raw/."""
    if raw_dir is None or not raw_dir.exists():
        return None

    # 1. Check DataCo Smart Supply Chain Dataset (CC BY 4.0)
    dataco_candidates = list((raw_dir / "dataco").glob("*.csv")) if (raw_dir / "dataco").exists() else []
    for csv_path in dataco_candidates:
        try:
            df = pd.read_csv(
                csv_path,
                usecols=["Days for shipping (real)", "Days for shipment (scheduled)"],
                encoding="latin1",
            )
            delays = (
                df["Days for shipping (real)"].astype(float)
                - df["Days for shipment (scheduled)"].astype(float)
            ).clip(lower=0.0)
            if len(delays) >= 100:
                return delays.to_numpy()
        except Exception:
            continue

    # 2. Check Cambridge SynDelay Dataset (Open Access)
    syndelay_candidates = list((raw_dir / "syndelay").rglob("*.csv")) if (raw_dir / "syndelay").exists() else []
    for csv_path in syndelay_candidates:
        try:
            df = pd.read_csv(csv_path)
            for col in ("delay_days", "arrival_delay", "delay"):
                if col in df.columns:
                    vals = pd.to_numeric(df[col], errors="coerce").dropna().clip(lower=0.0)
                    if len(vals) >= 100:
                        return vals.to_numpy()
        except Exception:
            continue

    return None


def build_items_df() -> pd.DataFrame:
    """Build Item Master table (RM, SF, FG) calibrated to ODM TV manufacturing."""
    rows = [
        # --- Raw Materials (RM) ---
        ("DRV_IC", "Display Source Driver IC (Shared Bottleneck)", "RM", 4200, 100, 0, 0.08),
        ("PWR_BRD", "Universal ODM Power Supply Board", "RM", 1150, 100, 0, 0.35),
        ("MAIN_SOC_4K", "4K UHD Smart TV SoC Chipset", "RM", 950, 100, 0, 0.55),
        ("MAIN_SOC_FHD", "Full-HD TV Controller SoC", "RM", 650, 100, 0, 0.30),
        ("OC_PANEL_43", "43-inch Open-Cell LCD Glass", "RM", 480, 100, 0, 1.10),
        ("OC_PANEL_55", "55-inch Open-Cell LCD Glass (Shared)", "RM", 680, 100, 0, 1.65),
        ("OC_PANEL_65", "65-inch Open-Cell LCD Glass", "RM", 320, 100, 0, 2.25),
        ("CHASSIS_PACK", "Rear Bezel, Stand & Carton Kit", "RM", 2200, 100, 0, 0.25),
        # --- Semi-Finished Subassemblies (SF, transfer_lag = 1 day, yield_pct = 98%) ---
        ("PANEL_MOD_43", "43-inch Backlight & Panel Module", "SF", 180, 98, 1, 1.85),
        ("PANEL_MOD_55", "55-inch Backlight & Panel Module (Shared)", "SF", 260, 98, 1, 2.60),
        ("PANEL_MOD_65", "65-inch Backlight & Panel Module", "SF", 110, 98, 1, 3.40),
        ("PCBA_MAIN_4K", "4K Mainboard SMT Subassembly (Shared)", "SF", 310, 98, 1, 1.45),
        ("PCBA_MAIN_FHD", "FHD Mainboard SMT Subassembly (Shared)", "SF", 210, 99, 1, 0.95),
        # --- Finished Goods: 6 ODM TV Models (FG, 43"-65", yield_pct = 96%-98%) ---
        ("TV43_FHD_ECO", "43-inch FHD Entry TV (Economy ODM)", "FG", 40, 98, 0, 3.20),
        ("TV43_4K_STD", "43-inch 4K Smart TV (Standard ODM)", "FG", 30, 98, 0, 3.80),
        ("TV55_FHD_ECO", "55-inch FHD Commercial Display (Economy ODM)", "FG", 25, 98, 0, 4.30),
        ("TV55_4K_STD", "55-inch 4K UHD Smart TV (Standard ODM)", "FG", 35, 97, 0, 4.90),
        ("TV55_4K_VIP", "55-inch 4K QLED Flagship TV (VIP ODM)", "FG", 30, 97, 0, 5.80),
        ("TV65_4K_VIP", "65-inch 4K Mini-LED Flagship TV (VIP ODM)", "FG", 20, 96, 0, 7.10),
    ]
    return pd.DataFrame(
        rows,
        columns=[
            "item_id",
            "name",
            "type",
            "on_hand",
            "yield_pct",
            "transfer_lag",
            "unit_holding_cost",
        ],
    )


def build_bom_df() -> pd.DataFrame:
    """Build Two-Stage Shared Bill of Materials (RM -> SF -> FG)."""
    rows = [
        # Stage 1: RM -> SF (Panel Modules & SMT Mainboards)
        ("PANEL_MOD_43", "OC_PANEL_43", 1),
        ("PANEL_MOD_43", "DRV_IC", 2),
        ("PANEL_MOD_55", "OC_PANEL_55", 1),
        ("PANEL_MOD_55", "DRV_IC", 4),
        ("PANEL_MOD_65", "OC_PANEL_65", 1),
        ("PANEL_MOD_65", "DRV_IC", 6),
        ("PCBA_MAIN_4K", "MAIN_SOC_4K", 1),
        ("PCBA_MAIN_FHD", "MAIN_SOC_FHD", 1),
        # Stage 2: SF + Shared RM -> FG (6 ODM TV SKUs)
        ("TV43_FHD_ECO", "PANEL_MOD_43", 1),
        ("TV43_FHD_ECO", "PCBA_MAIN_FHD", 1),
        ("TV43_FHD_ECO", "PWR_BRD", 1),
        ("TV43_FHD_ECO", "CHASSIS_PACK", 1),
        ("TV43_4K_STD", "PANEL_MOD_43", 1),
        ("TV43_4K_STD", "PCBA_MAIN_4K", 1),
        ("TV43_4K_STD", "PWR_BRD", 1),
        ("TV43_4K_STD", "CHASSIS_PACK", 1),
        ("TV55_FHD_ECO", "PANEL_MOD_55", 1),
        ("TV55_FHD_ECO", "PCBA_MAIN_FHD", 1),
        ("TV55_FHD_ECO", "PWR_BRD", 1),
        ("TV55_FHD_ECO", "CHASSIS_PACK", 1),
        ("TV55_4K_STD", "PANEL_MOD_55", 1),
        ("TV55_4K_STD", "PCBA_MAIN_4K", 1),
        ("TV55_4K_STD", "PWR_BRD", 1),
        ("TV55_4K_STD", "CHASSIS_PACK", 1),
        ("TV55_4K_VIP", "PANEL_MOD_55", 1),
        ("TV55_4K_VIP", "PCBA_MAIN_4K", 1),
        ("TV55_4K_VIP", "PWR_BRD", 1),
        ("TV55_4K_VIP", "DRV_IC", 1),  # Dedicated local-dimming / T-Con driver IC
        ("TV55_4K_VIP", "CHASSIS_PACK", 1),
        ("TV65_4K_VIP", "PANEL_MOD_65", 1),
        ("TV65_4K_VIP", "PCBA_MAIN_4K", 1),
        ("TV65_4K_VIP", "PWR_BRD", 1),
        ("TV65_4K_VIP", "DRV_IC", 2),  # Dual high-refresh T-Con driver ICs
        ("TV65_4K_VIP", "CHASSIS_PACK", 1),
    ]
    return pd.DataFrame(rows, columns=["parent_id", "child_id", "qty_per"])


def build_lines_df() -> pd.DataFrame:
    """Build 2 Stage-1 SF lines and 3 Stage-2 FG lines (250-450 units/day)."""
    rows = [
        ("SF_L1", "SF", 450, 40, 5200.0),
        ("SF_L2", "SF", 380, 35, 4600.0),
        ("FG_L1", "FG", 320, 40, 4800.0),
        ("FG_L2", "FG", 280, 35, 4200.0),
        ("FG_L3", "FG", 250, 30, 3800.0),
    ]
    return pd.DataFrame(
        rows,
        columns=[
            "line_id",
            "stage",
            "capacity_per_day",
            "changeover_loss_units",
            "daily_operating_cost",
        ],
    )


def build_orders_df() -> pd.DataFrame:
    """Build 18 ODM customer orders interleaved chronologically by ERP booking order_id."""
    rows = [
        # Chronological ERP Sales Order arrivals (interleaving ECO, STD, and urgent VIP orders)
        ("ORD_001", "Brand_C_ECO", "ECO", "TV55_FHD_ECO", 210, 6, 2, 12.0, 0.50),
        ("ORD_002", "Brand_B_STD", "STD", "TV43_4K_STD", 220, 4, 5, 24.0, 0.70),
        ("ORD_003", "Brand_C_ECO", "ECO", "TV43_FHD_ECO", 220, 5, 2, 11.0, 0.50),
        ("ORD_004", "Brand_A_VIP", "VIP", "TV55_4K_VIP", 240, 4, 10, 48.0, 0.85),
        ("ORD_005", "Brand_B_STD", "STD", "TV55_4K_STD", 240, 6, 5, 26.0, 0.70),
        ("ORD_006", "Brand_A_VIP", "VIP", "TV65_4K_VIP", 180, 5, 10, 55.0, 0.85),
        ("ORD_007", "Brand_C_ECO", "ECO", "TV43_FHD_ECO", 230, 8, 2, 11.0, 0.50),
        ("ORD_008", "Brand_B_STD", "STD", "TV43_4K_STD", 210, 8, 5, 24.0, 0.70),
        ("ORD_009", "Brand_A_VIP", "VIP", "TV55_4K_VIP", 260, 7, 10, 48.0, 0.85),
        ("ORD_010", "Brand_C_ECO", "ECO", "TV55_FHD_ECO", 200, 10, 2, 12.0, 0.50),
        ("ORD_011", "Brand_B_STD", "STD", "TV55_4K_STD", 260, 9, 5, 26.0, 0.70),
        ("ORD_012", "Brand_A_VIP", "VIP", "TV65_4K_VIP", 210, 9, 10, 55.0, 0.85),
        ("ORD_013", "Brand_C_ECO", "ECO", "TV43_FHD_ECO", 210, 12, 2, 11.0, 0.50),
        ("ORD_014", "Brand_B_STD", "STD", "TV43_4K_STD", 200, 11, 5, 24.0, 0.70),
        ("ORD_015", "Brand_A_VIP", "VIP", "TV55_4K_VIP", 250, 11, 10, 48.0, 0.85),
        ("ORD_016", "Brand_B_STD", "STD", "TV55_4K_STD", 230, 12, 5, 26.0, 0.70),
        ("ORD_017", "Brand_C_ECO", "ECO", "TV55_FHD_ECO", 190, 13, 2, 12.0, 0.50),
        ("ORD_018", "Brand_A_VIP", "VIP", "TV65_4K_VIP", 190, 13, 10, 55.0, 0.85),
    ]
    return pd.DataFrame(
        rows,
        columns=[
            "order_id",
            "customer_id",
            "customer_tier",
            "fg_id",
            "qty",
            "due_day",
            "priority_weight",
            "late_penalty_per_unit",
            "min_fill_rate",
        ],
    )


def build_po_arrivals_df() -> pd.DataFrame:
    """Build active inbound Purchase Orders with vendor and logistics risk features."""
    rows = [
        # Shared DRV_IC replenishment waves (high-risk Ocean + fast Air buffer)
        ("PO_101", "DRV_IC", "SUP_KR_SEMI", 2, 4200, "Ocean", 1480, 0.78),
        ("PO_102", "DRV_IC", "SUP_TW_IC", 5, 4500, "Air", 320, 0.22),
        ("PO_103", "DRV_IC", "SUP_KR_SEMI", 8, 4200, "Ocean", 1480, 0.72),
        # Shared Power Supply Boards
        ("PO_104", "PWR_BRD", "SUP_VN_ELEC", 2, 1100, "Truck", 185, 0.18),
        ("PO_105", "PWR_BRD", "SUP_CN_PSU", 5, 1250, "Ocean", 1120, 0.68),
        ("PO_106", "PWR_BRD", "SUP_VN_ELEC", 8, 1150, "Truck", 185, 0.15),
        # Smart TV SoCs
        ("PO_107", "MAIN_SOC_4K", "SUP_TW_IC", 2, 950, "Air", 320, 0.20),
        ("PO_108", "MAIN_SOC_4K", "SUP_TW_IC", 6, 1100, "Air", 320, 0.25),
        ("PO_109", "MAIN_SOC_FHD", "SUP_CN_PSU", 3, 850, "Ocean", 1120, 0.58),
        # Open-Cell LCD Panels
        ("PO_110", "OC_PANEL_43", "SUP_CN_DISP", 2, 550, "Ocean", 1360, 0.65),
        ("PO_111", "OC_PANEL_43", "SUP_CN_DISP", 6, 650, "Ocean", 1360, 0.60),
        ("PO_112", "OC_PANEL_55", "SUP_CN_DISP", 2, 720, "Ocean", 1360, 0.80),
        ("PO_113", "OC_PANEL_55", "SUP_TW_PANEL", 6, 850, "Ocean", 890, 0.38),
        ("PO_114", "OC_PANEL_65", "SUP_KR_SEMI", 3, 350, "Ocean", 1480, 0.70),
        ("PO_115", "OC_PANEL_65", "SUP_TW_PANEL", 7, 360, "Ocean", 890, 0.35),
        # Mechanical & Packaging Kits
        ("PO_116", "CHASSIS_PACK", "SUP_VN_ELEC", 3, 1400, "Truck", 140, 0.12),
        ("PO_117", "CHASSIS_PACK", "SUP_VN_ELEC", 7, 1400, "Truck", 140, 0.14),
    ]
    return pd.DataFrame(
        rows,
        columns=[
            "po_id",
            "item_id",
            "supplier_id",
            "planned_arrival_day",
            "qty",
            "shipping_mode",
            "distance_km",
            "port_congestion_idx",
        ],
    )


def build_supplier_history_df(
    n_records: int = 600,
    seed: int = DEFAULT_SEED,
    empirical_delays: Optional[np.ndarray] = None,
) -> pd.DataFrame:
    """Generate historical PO shipment records with heteroscedastic logistics delays."""
    rng = np.random.default_rng(seed)

    supplier_profiles = {
        # supplier_id: (default_modes, dist_range, base_delay_mean, tail_scale, items)
        "SUP_KR_SEMI": (
            ["Ocean", "Air"],
            [0.82, 0.18],
            (1350, 1600),
            1.35,
            1.65,
            ["DRV_IC", "OC_PANEL_65"],
        ),
        "SUP_CN_DISP": (
            ["Ocean", "Air"],
            [0.88, 0.12],
            (1200, 1500),
            1.55,
            1.80,
            ["OC_PANEL_43", "OC_PANEL_55"],
        ),
        "SUP_CN_PSU": (
            ["Ocean", "Truck"],
            [0.75, 0.25],
            (950, 1250),
            1.15,
            1.35,
            ["PWR_BRD", "MAIN_SOC_FHD"],
        ),
        "SUP_TW_PANEL": (
            ["Ocean", "Air"],
            [0.70, 0.30],
            (780, 980),
            0.65,
            0.90,
            ["OC_PANEL_55", "OC_PANEL_65"],
        ),
        "SUP_TW_IC": (
            ["Air", "Ocean"],
            [0.85, 0.15],
            (280, 450),
            0.25,
            0.55,
            ["DRV_IC", "MAIN_SOC_4K"],
        ),
        "SUP_VN_ELEC": (
            ["Truck"],
            [1.0],
            (110, 240),
            0.15,
            0.40,
            ["PWR_BRD", "CHASSIS_PACK"],
        ),
    }

    supplier_ids = list(supplier_profiles.keys())
    records = []

    for idx in range(1, n_records + 1):
        sup_id = supplier_ids[rng.integers(0, len(supplier_ids))]
        modes, mode_probs, dist_bounds, base_mu, tail_sigma, sup_items = supplier_profiles[sup_id]

        mode = str(rng.choice(modes, p=mode_probs))
        item_id = str(rng.choice(sup_items))
        distance_km = int(rng.integers(dist_bounds[0], dist_bounds[1] + 1))

        if mode == "Ocean":
            port_congestion = float(np.round(rng.beta(3.2, 2.2), 2))
            scheduled_days = int(rng.integers(6, 12))
            mode_factor = 1.45
        elif mode == "Air":
            port_congestion = float(np.round(rng.beta(1.6, 4.5), 2))
            scheduled_days = int(rng.integers(2, 5))
            mode_factor = 0.35
        else:  # Truck
            port_congestion = float(np.round(rng.beta(1.4, 5.0), 2))
            scheduled_days = int(rng.integers(1, 4))
            mode_factor = 0.25

        qty = int(rng.integers(300, 4800)) if item_id == "DRV_IC" else int(rng.integers(250, 1600))

        # Heteroscedastic right-skewed delay generation calibrated to Sea-Intelligence (0-8 days)
        systematic = (
            base_mu * mode_factor
            + 2.85 * port_congestion * (1.25 if mode == "Ocean" else 0.35)
            + 0.00045 * distance_km
        )
        dispersion = tail_sigma * (0.45 + 1.15 * port_congestion) * (1.2 if mode == "Ocean" else 0.45)
        shock = rng.gamma(shape=1.6, scale=max(0.15, dispersion / 1.6))

        if empirical_delays is not None and len(empirical_delays) > 0:
            emp_sample = float(rng.choice(empirical_delays))
            raw_delay = 0.65 * (systematic + shock - 0.55) + 0.35 * emp_sample
        else:
            raw_delay = systematic + shock - 0.65

        delay_days = int(np.clip(np.rint(max(0.0, raw_delay)), 0, 9))
        actual_days = scheduled_days + delay_days

        records.append(
            {
                "shipment_id": f"HIST_{idx:04d}",
                "supplier_id": sup_id,
                "item_id": item_id,
                "shipping_mode": mode,
                "distance_km": distance_km,
                "port_congestion_idx": port_congestion,
                "qty": qty,
                "scheduled_days": scheduled_days,
                "actual_days": actual_days,
                "delay_days": delay_days,
            }
        )

    return pd.DataFrame(records)


def generate_odm_tv_dataset(
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    raw_dir: Optional[Path] = DEFAULT_RAW_DIR,
    n_history: int = 600,
    seed: int = DEFAULT_SEED,
) -> dict[str, pd.DataFrame]:
    """Generate and persist all 6 canonical ODM TV CSV datasets."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    empirical_pool = _load_empirical_delay_pool(raw_dir)

    datasets = {
        "items": build_items_df(),
        "bom": build_bom_df(),
        "lines": build_lines_df(),
        "orders": build_orders_df(),
        "po_arrivals": build_po_arrivals_df(),
        "supplier_history": build_supplier_history_df(
            n_records=n_history,
            seed=seed,
            empirical_delays=empirical_pool,
        ),
    }

    for name, df in datasets.items():
        df.to_csv(output_dir / f"{name}.csv", index=False)

    return datasets


def main() -> None:
    parser = argparse.ArgumentParser(description="Build canonical ODM TV v1 CSV dataset.")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    parser.add_argument("--n-history", type=int, default=600)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = parser.parse_args()

    datasets = generate_odm_tv_dataset(
        output_dir=args.output_dir,
        raw_dir=args.raw_dir,
        n_history=args.n_history,
        seed=args.seed,
    )
    print(f"Generated ODM TV benchmark suite in: {args.output_dir.resolve()}")
    for name, df in datasets.items():
        print(f"  - {name}.csv: {len(df)} rows")


if __name__ == "__main__":
    main()
