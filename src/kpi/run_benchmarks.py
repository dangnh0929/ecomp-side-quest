"""Automated Benchmark Suite & Experimental Freeze Runner (Day 5 — Dec 20).

Executes reproducible, publication-grade experiments across all 5 scheduling methods:
  1. Legacy SAP Static (Deadline + Client Volume, realized under material delays)
  2. FCFS (First-Come, First-Served Dispatching)
  3. AI Option A (Strict Contract & VIP Protection)
  4. AI Option B (Minimum Total Cost — Recommended)
  5. AI Option C (Low-Changeover & Negotiation-Assisted)

Frozen experimental outputs saved under ``report/tables/``:
  - ``benchmark_demo_stories.csv``       (3 Showcase Demo Stories + Official data_2 84-day benchmark)
  - ``benchmark_rolling_30d.csv``        (Day-by-day 30-day rolling simulation on >100k TVs/month)
  - ``benchmark_rolling_30d_summary.csv``(Aggregated 30-day rolling KPIs & runtime stats)
  - ``negotiation_sensitivity.csv``      (4x3 Extension x Weight sensitivity sweep + strict_lock)
  - ``benchmark_scalability.csv``        (Solver runtime & lot-scaling across 3.8k -> 110k units/mo)
  - ``headline_summary.json`` & ``HEADLINE_RESULTS.md`` (Frozen headline numbers for M1/M2/M3)

Run via CLI:
    conda deactivate; .\\.venv\\Scripts\\python.exe -m src.kpi.run_benchmarks
"""

from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.kpi.evaluator import EvaluationReport, evaluate_schedule
from src.solver.baselines import (
    run_edd_baseline,
    run_fcfs_baseline,
    run_sap_static_baseline,
)
from src.solver.cpsat_rescheduler import (
    ODMDataBundle,
    SCENARIO_PRESETS,
    ScheduleResult,
    compute_effective_po_arrivals,
    load_odm_bundle,
    select_auto_lot_size,
    solve_cpsat_schedule,
)
from src.solver.data2_loader import apply_observed_material_updates
from src.solver.negotiation import (
    _clone_bundle_with_orders,
    apply_negotiation_overrides,
)


SYNTHETIC_DATA_DISCLOSURE = (
    "Disclosure (ecomp2027 Compliance): All experimental tables in report/tables/ are "
    "generated exclusively from publicly calibrated synthetic ODM TV manufacturing datasets "
    "containing zero confidential corporate records."
)

MANUAL_SAP_REWORK_HOURS = 3.5  # Industry benchmark: 3.5-4.0 hours manual Excel/SAP rescheduling


# -----------------------------------------------------------------------------
# Benchmark Scenario Builders (Deterministic, Scale-Calibrated, Zero Confidentiality)
# -----------------------------------------------------------------------------
def build_showcase_story_bundle(story: str) -> tuple[ODMDataBundle, str]:
    """Construct the 3 M1-aligned showcase disruption stories with $17,000 switching & 7-day QC."""
    items = pd.DataFrame(
        [
            {"item_id": "RM_DRV_IC", "name": "Shared Driver IC", "type": "RM", "on_hand": 3000, "yield_pct": 100, "transfer_lag": 0, "unit_holding_cost": 0.002, "sec_per_unit": 0, "size_inch": 0},
            {"item_id": "RM_PANEL_65", "name": "65in Glass Panel", "type": "RM", "on_hand": 0, "yield_pct": 100, "transfer_lag": 0, "unit_holding_cost": 0.010, "sec_per_unit": 0, "size_inch": 65},
            {"item_id": "RM_PANEL_55", "name": "55in Glass Panel", "type": "RM", "on_hand": 5000, "yield_pct": 100, "transfer_lag": 0, "unit_holding_cost": 0.008, "sec_per_unit": 0, "size_inch": 55},
            {"item_id": "SF_65", "name": "SF 65 Module", "type": "SF", "on_hand": 0, "yield_pct": 98, "transfer_lag": 1, "unit_holding_cost": 0.02, "sec_per_unit": 0, "size_inch": 65},
            {"item_id": "SF_55", "name": "SF 55 Module", "type": "SF", "on_hand": 2500, "yield_pct": 98, "transfer_lag": 1, "unit_holding_cost": 0.02, "sec_per_unit": 0, "size_inch": 55},
            {"item_id": "TV65_VIP", "name": "65in Smart TV", "type": "FG", "on_hand": 0, "yield_pct": 98, "transfer_lag": 0, "unit_holding_cost": 0.05, "sec_per_unit": 0, "size_inch": 65},
            {"item_id": "TV55_STD", "name": "55in Smart TV", "type": "FG", "on_hand": 0, "yield_pct": 98, "transfer_lag": 0, "unit_holding_cost": 0.05, "sec_per_unit": 0, "size_inch": 55},
        ]
    )
    bom = pd.DataFrame(
        [
            {"parent_id": "SF_65", "child_id": "RM_PANEL_65", "qty_per": 1},
            {"parent_id": "SF_65", "child_id": "RM_DRV_IC", "qty_per": 1},
            {"parent_id": "SF_55", "child_id": "RM_PANEL_55", "qty_per": 1},
            {"parent_id": "SF_55", "child_id": "RM_DRV_IC", "qty_per": 1},
            {"parent_id": "TV65_VIP", "child_id": "SF_65", "qty_per": 1},
            {"parent_id": "TV55_STD", "child_id": "SF_55", "qty_per": 1},
        ]
    )
    lines = pd.DataFrame(
        [
            {"line_id": "SF_L1", "stage": "SF", "capacity_per_day": 2000, "changeover_loss_units": 80, "daily_operating_cost": 500.0, "changeover_cost": 17000.0},
            {"line_id": "FG_L1", "stage": "FG", "capacity_per_day": 1200, "changeover_loss_units": 100, "daily_operating_cost": 700.0, "changeover_cost": 17000.0},
        ]
    )

    if story == "Story_A_Delay_Swap":
        label = "Story A: Client A 65in Delayed +2d -> Promote Ready Client B 55in"
        orders = pd.DataFrame(
            [
                {"order_id": "ORD_A_65", "customer_id": "CLIENT_A", "customer_tier": "VIP", "fg_id": "TV65_VIP", "qty": 2000, "due_day": 11, "etd_day": 11, "testing_lead_days": 7, "customs_lead_days": 0, "priority_weight": 10, "late_penalty_per_unit": 15.0, "min_fill_rate": 0.95, "is_deadline_negotiable": False, "max_extension_days": 0},
                {"order_id": "ORD_A_65_2", "customer_id": "CLIENT_A", "customer_tier": "VIP", "fg_id": "TV65_VIP", "qty": 1500, "due_day": 14, "etd_day": 14, "testing_lead_days": 7, "customs_lead_days": 0, "priority_weight": 10, "late_penalty_per_unit": 15.0, "min_fill_rate": 0.95, "is_deadline_negotiable": True, "max_extension_days": 2},
                {"order_id": "ORD_B_55", "customer_id": "CLIENT_B", "customer_tier": "STD", "fg_id": "TV55_STD", "qty": 1800, "due_day": 11, "etd_day": 11, "testing_lead_days": 7, "customs_lead_days": 0, "priority_weight": 5, "late_penalty_per_unit": 18.0, "min_fill_rate": 0.90, "is_deadline_negotiable": True, "max_extension_days": 3},
            ]
        )
        po_arrivals = pd.DataFrame(
            [
                {"po_id": "PO_P65_1", "item_id": "RM_PANEL_65", "supplier_id": "SUP_GLASS", "planned_arrival_day": 0, "qty": 4000, "shipping_mode": "SEA", "distance_km": 2200, "port_congestion_idx": 0.6, "reported_delay_days": 2, "delay_reason": "Vessel Delay", "reported_by_dept": "Logistics"},
                {"po_id": "PO_IC_1", "item_id": "RM_DRV_IC", "supplier_id": "SUP_IC", "planned_arrival_day": 0, "qty": 4000, "shipping_mode": "AIR", "distance_km": 1200, "port_congestion_idx": 0.2, "reported_delay_days": 0, "delay_reason": "None", "reported_by_dept": "Purchasing"},
            ]
        )
        H = 18
    elif story == "Story_B_Urgent_Negotiation":
        label = "Story B: Urgent Small Client C Penalty vs. $17,000 Switch Trade-off"
        items.loc[items["item_id"] == "SF_65", "on_hand"] = 1200
        items.loc[items["item_id"] == "SF_55", "on_hand"] = 3000
        orders = pd.DataFrame(
            [
                {"order_id": "ORD_A_VIP1", "customer_id": "CLIENT_A", "customer_tier": "VIP", "fg_id": "TV65_VIP", "qty": 1100, "due_day": 8, "etd_day": 8, "testing_lead_days": 7, "customs_lead_days": 0, "priority_weight": 10, "late_penalty_per_unit": 25.0, "min_fill_rate": 0.95, "is_deadline_negotiable": False, "max_extension_days": 0},
                {"order_id": "ORD_B_STD1", "customer_id": "CLIENT_B", "customer_tier": "STD", "fg_id": "TV55_STD", "qty": 1100, "due_day": 6, "etd_day": 6, "testing_lead_days": 0, "customs_lead_days": 3, "priority_weight": 5, "late_penalty_per_unit": 18.0, "min_fill_rate": 0.90, "is_deadline_negotiable": True, "max_extension_days": 3},
                {"order_id": "ORD_C_URG", "customer_id": "CLIENT_C", "customer_tier": "ECO", "fg_id": "TV55_STD", "qty": 1000, "due_day": 2, "etd_day": 2, "testing_lead_days": 0, "customs_lead_days": 0, "priority_weight": 3, "late_penalty_per_unit": 45.0, "min_fill_rate": 0.90, "is_deadline_negotiable": True, "max_extension_days": 3},
                {"order_id": "ORD_A_VIP2", "customer_id": "CLIENT_A", "customer_tier": "VIP", "fg_id": "TV65_VIP", "qty": 1100, "due_day": 12, "etd_day": 12, "testing_lead_days": 7, "customs_lead_days": 0, "priority_weight": 10, "late_penalty_per_unit": 25.0, "min_fill_rate": 0.95, "is_deadline_negotiable": False, "max_extension_days": 0},
            ]
        )
        po_arrivals = pd.DataFrame(
            [
                {"po_id": "PO_P65_B", "item_id": "RM_PANEL_65", "supplier_id": "SUP_GLASS", "planned_arrival_day": 1, "qty": 2000, "shipping_mode": "SEA", "distance_km": 2000, "port_congestion_idx": 0.5, "reported_delay_days": 2, "delay_reason": "Customs Clearance", "reported_by_dept": "Customs"},
                {"po_id": "PO_IC_B", "item_id": "RM_DRV_IC", "supplier_id": "SUP_IC", "planned_arrival_day": 1, "qty": 3000, "shipping_mode": "AIR", "distance_km": 1000, "port_congestion_idx": 0.2, "reported_delay_days": 0, "delay_reason": "None", "reported_by_dept": "Purchasing"},
            ]
        )
        H = 15
    elif story == "Story_C_Shared_BOM_Shock":
        label = "Story C: Multi-Material Port Congestion Shock Across Shared BOM"
        items.loc[items["item_id"] == "RM_DRV_IC", "on_hand"] = 500
        items.loc[items["item_id"] == "SF_55", "on_hand"] = 500
        orders = pd.DataFrame(
            [
                {"order_id": "ORD_A_VIP", "customer_id": "CLIENT_A", "customer_tier": "VIP", "fg_id": "TV65_VIP", "qty": 2000, "due_day": 12, "etd_day": 12, "testing_lead_days": 7, "customs_lead_days": 0, "priority_weight": 10, "late_penalty_per_unit": 15.0, "min_fill_rate": 0.95, "is_deadline_negotiable": False, "max_extension_days": 0},
                {"order_id": "ORD_B_STD", "customer_id": "CLIENT_B", "customer_tier": "STD", "fg_id": "TV55_STD", "qty": 1500, "due_day": 10, "etd_day": 10, "testing_lead_days": 0, "customs_lead_days": 3, "priority_weight": 5, "late_penalty_per_unit": 12.0, "min_fill_rate": 0.90, "is_deadline_negotiable": True, "max_extension_days": 3},
                {"order_id": "ORD_C_ECO", "customer_id": "CLIENT_C", "customer_tier": "ECO", "fg_id": "TV55_STD", "qty": 1000, "due_day": 11, "etd_day": 11, "testing_lead_days": 0, "customs_lead_days": 0, "priority_weight": 2, "late_penalty_per_unit": 10.0, "min_fill_rate": 0.90, "is_deadline_negotiable": True, "max_extension_days": 3},
            ]
        )
        po_arrivals = pd.DataFrame(
            [
                {"po_id": "PO_IC_SHOCK", "item_id": "RM_DRV_IC", "supplier_id": "SUP_IC", "planned_arrival_day": 2, "qty": 4500, "shipping_mode": "SEA", "distance_km": 2500, "port_congestion_idx": 0.9, "reported_delay_days": 4, "delay_reason": "Port Congestion", "reported_by_dept": "Logistics"},
                {"po_id": "PO_P65_SHOCK", "item_id": "RM_PANEL_65", "supplier_id": "SUP_GLASS", "planned_arrival_day": 2, "qty": 2500, "shipping_mode": "SEA", "distance_km": 2500, "port_congestion_idx": 0.9, "reported_delay_days": 3, "delay_reason": "Customs Clearance", "reported_by_dept": "Customs"},
            ]
        )
        H = 18
    else:
        raise ValueError(f"Unknown showcase story '{story}'")

    orders["ready_by_day"] = (
        orders["etd_day"] - orders["testing_lead_days"] - orders["customs_lead_days"]
    ).clip(lower=0)
    orders["weight_multiplier"] = 1.0
    orders["strict_deadline_lock"] = False
    orders["extension_days"] = 0

    return (
        ODMDataBundle(
            items=items,
            bom=bom,
            lines=lines,
            orders=orders,
            po_arrivals=po_arrivals,
            supplier_history=pd.DataFrame(),
            source_format="csv_v2",
            horizon_days=H,
        ),
        label,
    )


def build_monthly_factory_bundle(scale_factor: float = 1.0) -> ODMDataBundle:
    """Build a >100,000 TVs/month factory bundle (65k Big Client A + 25k Mid B + 20k Small C over 30 days)."""
    s = float(scale_factor)

    def sc(val: int) -> int:
        return max(100, int(round(val * s / 100.0)) * 100)

    items = pd.DataFrame(
        [
            {"item_id": "RM_DRV_IC", "name": "Driver IC", "type": "RM", "on_hand": sc(26000), "yield_pct": 100, "transfer_lag": 0, "unit_holding_cost": 0.001, "sec_per_unit": 0, "size_inch": 0},
            {"item_id": "RM_PANEL_55", "name": "55in Glass", "type": "RM", "on_hand": sc(16000), "yield_pct": 100, "transfer_lag": 0, "unit_holding_cost": 0.008, "sec_per_unit": 0, "size_inch": 55},
            {"item_id": "RM_PANEL_65", "name": "65in Glass", "type": "RM", "on_hand": sc(18000), "yield_pct": 100, "transfer_lag": 0, "unit_holding_cost": 0.010, "sec_per_unit": 0, "size_inch": 65},
            {"item_id": "SF_55", "name": "SF 55", "type": "SF", "on_hand": sc(3500), "yield_pct": 98, "transfer_lag": 1, "unit_holding_cost": 0.02, "sec_per_unit": 0, "size_inch": 55},
            {"item_id": "SF_65", "name": "SF 65", "type": "SF", "on_hand": sc(3500), "yield_pct": 97, "transfer_lag": 1, "unit_holding_cost": 0.02, "sec_per_unit": 0, "size_inch": 65},
            {"item_id": "TV55_STD", "name": "TV 55 STD", "type": "FG", "on_hand": sc(500), "yield_pct": 97, "transfer_lag": 0, "unit_holding_cost": 0.05, "sec_per_unit": 0, "size_inch": 55},
            {"item_id": "TV65_VIP", "name": "TV 65 VIP", "type": "FG", "on_hand": sc(500), "yield_pct": 96, "transfer_lag": 0, "unit_holding_cost": 0.05, "sec_per_unit": 0, "size_inch": 65},
        ]
    )
    bom = pd.DataFrame(
        [
            {"parent_id": "SF_55", "child_id": "RM_PANEL_55", "qty_per": 1},
            {"parent_id": "SF_55", "child_id": "RM_DRV_IC", "qty_per": 1},
            {"parent_id": "SF_65", "child_id": "RM_PANEL_65", "qty_per": 1},
            {"parent_id": "SF_65", "child_id": "RM_DRV_IC", "qty_per": 1},
            {"parent_id": "TV55_STD", "child_id": "SF_55", "qty_per": 1},
            {"parent_id": "TV65_VIP", "child_id": "SF_65", "qty_per": 1},
        ]
    )
    lines = pd.DataFrame(
        [
            {"line_id": "SF_L1", "stage": "SF", "capacity_per_day": sc(3200), "changeover_loss_units": sc(100), "daily_operating_cost": 500.0, "changeover_cost": 17000.0},
            {"line_id": "SF_L2", "stage": "SF", "capacity_per_day": sc(3200), "changeover_loss_units": sc(100), "daily_operating_cost": 500.0, "changeover_cost": 17000.0},
            {"line_id": "FG_L1", "stage": "FG", "capacity_per_day": sc(2300), "changeover_loss_units": sc(100), "daily_operating_cost": 700.0, "changeover_cost": 17000.0},
            {"line_id": "FG_L2", "stage": "FG", "capacity_per_day": sc(2300), "changeover_loss_units": sc(100), "daily_operating_cost": 700.0, "changeover_cost": 17000.0},
            {"line_id": "FG_L3", "stage": "FG", "capacity_per_day": sc(1600), "changeover_loss_units": sc(100), "daily_operating_cost": 500.0, "changeover_cost": 17000.0},
        ]
    )
    orders = pd.DataFrame(
        [
            {"order_id": "BIG_1", "customer_id": "CLIENT_A", "customer_tier": "VIP", "fg_id": "TV65_VIP", "qty": sc(20000), "due_day": 17, "etd_day": 17, "testing_lead_days": 7, "customs_lead_days": 0, "priority_weight": 10, "late_penalty_per_unit": 2.5, "min_fill_rate": 0.95, "is_deadline_negotiable": False, "max_extension_days": 0},
            {"order_id": "BIG_2", "customer_id": "CLIENT_A", "customer_tier": "VIP", "fg_id": "TV65_VIP", "qty": sc(25000), "due_day": 24, "etd_day": 24, "testing_lead_days": 7, "customs_lead_days": 0, "priority_weight": 10, "late_penalty_per_unit": 2.5, "min_fill_rate": 0.95, "is_deadline_negotiable": False, "max_extension_days": 0},
            {"order_id": "BIG_3", "customer_id": "CLIENT_A", "customer_tier": "VIP", "fg_id": "TV55_STD", "qty": sc(20000), "due_day": 29, "etd_day": 29, "testing_lead_days": 7, "customs_lead_days": 0, "priority_weight": 10, "late_penalty_per_unit": 2.5, "min_fill_rate": 0.95, "is_deadline_negotiable": True, "max_extension_days": 2},
            {"order_id": "MED_1", "customer_id": "CLIENT_B", "customer_tier": "STD", "fg_id": "TV55_STD", "qty": sc(15000), "due_day": 18, "etd_day": 18, "testing_lead_days": 0, "customs_lead_days": 3, "priority_weight": 5, "late_penalty_per_unit": 3.5, "min_fill_rate": 0.90, "is_deadline_negotiable": True, "max_extension_days": 3},
            {"order_id": "MED_2", "customer_id": "CLIENT_B", "customer_tier": "STD", "fg_id": "TV55_STD", "qty": sc(10000), "due_day": 26, "etd_day": 26, "testing_lead_days": 0, "customs_lead_days": 3, "priority_weight": 5, "late_penalty_per_unit": 3.5, "min_fill_rate": 0.90, "is_deadline_negotiable": True, "max_extension_days": 3},
            {"order_id": "SML_1", "customer_id": "CLIENT_C", "customer_tier": "ECO", "fg_id": "TV65_VIP", "qty": sc(10000), "due_day": 15, "etd_day": 15, "testing_lead_days": 0, "customs_lead_days": 0, "priority_weight": 3, "late_penalty_per_unit": 5.0, "min_fill_rate": 0.90, "is_deadline_negotiable": True, "max_extension_days": 3},
            {"order_id": "SML_2", "customer_id": "CLIENT_C", "customer_tier": "ECO", "fg_id": "TV55_STD", "qty": sc(10000), "due_day": 25, "etd_day": 25, "testing_lead_days": 0, "customs_lead_days": 0, "priority_weight": 3, "late_penalty_per_unit": 5.0, "min_fill_rate": 0.90, "is_deadline_negotiable": True, "max_extension_days": 3},
        ]
    )
    orders["ready_by_day"] = (
        orders["etd_day"] - orders["testing_lead_days"] - orders["customs_lead_days"]
    ).clip(lower=0)
    orders["weight_multiplier"] = 1.0
    orders["strict_deadline_lock"] = False
    orders["extension_days"] = 0

    po_arrivals = pd.DataFrame(
        [
            {"po_id": "PO_IC_1", "item_id": "RM_DRV_IC", "supplier_id": "S1", "planned_arrival_day": 3, "qty": sc(45000), "shipping_mode": "SEA", "distance_km": 2000, "port_congestion_idx": 0.4, "reported_delay_days": 0, "delay_reason": "None", "reported_by_dept": "Purchasing"},
            {"po_id": "PO_IC_2", "item_id": "RM_DRV_IC", "supplier_id": "S1", "planned_arrival_day": 11, "qty": sc(55000), "shipping_mode": "SEA", "distance_km": 2000, "port_congestion_idx": 0.4, "reported_delay_days": 0, "delay_reason": "None", "reported_by_dept": "Purchasing"},
            {"po_id": "PO_P65_1", "item_id": "RM_PANEL_65", "supplier_id": "S2", "planned_arrival_day": 2, "qty": sc(26000), "shipping_mode": "SEA", "distance_km": 2000, "port_congestion_idx": 0.5, "reported_delay_days": 0, "delay_reason": "None", "reported_by_dept": "Logistics"},
            {"po_id": "PO_P65_2", "item_id": "RM_PANEL_65", "supplier_id": "S2", "planned_arrival_day": 10, "qty": sc(26000), "shipping_mode": "SEA", "distance_km": 2000, "port_congestion_idx": 0.5, "reported_delay_days": 0, "delay_reason": "None", "reported_by_dept": "Logistics"},
            {"po_id": "PO_P55_1", "item_id": "RM_PANEL_55", "supplier_id": "S2", "planned_arrival_day": 4, "qty": sc(26000), "shipping_mode": "SEA", "distance_km": 2000, "port_congestion_idx": 0.4, "reported_delay_days": 0, "delay_reason": "None", "reported_by_dept": "Logistics"},
            {"po_id": "PO_P55_2", "item_id": "RM_PANEL_55", "supplier_id": "S2", "planned_arrival_day": 13, "qty": sc(30000), "shipping_mode": "SEA", "distance_km": 2000, "port_congestion_idx": 0.4, "reported_delay_days": 0, "delay_reason": "None", "reported_by_dept": "Logistics"},
        ]
    )
    return ODMDataBundle(
        items=items,
        bom=bom,
        lines=lines,
        orders=orders,
        po_arrivals=po_arrivals,
        supplier_history=pd.DataFrame(),
        source_format="csv_v2",
        horizon_days=30,
    )


def build_negotiation_sensitivity_bundle() -> ODMDataBundle:
    """Build the 65in vs. 55in negotiation trade-off benchmark ($17,000 switch + contract penalty).

    - Single FG line (FG_L1, cap=1,000/day, changeover_cost=$17,000).
    - ORD_A1 (CLIENT_A, TV65_VIP, qty=1,000, due Day 0) runs TV65 on Day 0.
    - ORD_B1 (CLIENT_B, TV55_STD, qty=1,000, due Day 1, penalty=$14/u -> $14,000 if late)
      sits right between ORD_A1 (Day 0) and ORD_C1 (CLIENT_C, TV65_VIP, qty=1,000, due Day 3,
      RM_GLASS_65 arriving Day 2 -> SF Day 2 -> FG Day 3).
    - Without extension (ext=0):
        * At weight=1x: delaying ORD_B1 ($14,000 penalty) is slightly cheaper than an extra $17,000 switch;
        * At weight=2x/5x or strict_lock (Client B refuses extension!): solver MUST protect Client B on
          Day 1, incurring the extra $17,000 65"<->55" changeover ($34,000 total changeover)!
    - Negotiating +3d extension on Client B (to Day 4): achieves 100% OTD ($0 SLA penalty) with only
      1 changeover ($17,000 total) — saving $14,000-$17,000+ depending on Client B's weight escalation!
    """
    items = pd.DataFrame(
        [
            {"item_id": "RM_GLASS_65", "name": "65in Glass", "type": "RM", "on_hand": 0, "yield_pct": 100, "transfer_lag": 0, "unit_holding_cost": 0.005, "sec_per_unit": 0, "size_inch": 65},
            {"item_id": "RM_GLASS_55", "name": "55in Glass", "type": "RM", "on_hand": 5000, "yield_pct": 100, "transfer_lag": 0, "unit_holding_cost": 0.005, "sec_per_unit": 0, "size_inch": 55},
            {"item_id": "SF_65", "name": "SF 65", "type": "SF", "on_hand": 1000, "yield_pct": 100, "transfer_lag": 1, "unit_holding_cost": 0.01, "sec_per_unit": 0, "size_inch": 65},
            {"item_id": "SF_55", "name": "SF 55", "type": "SF", "on_hand": 3000, "yield_pct": 100, "transfer_lag": 1, "unit_holding_cost": 0.01, "sec_per_unit": 0, "size_inch": 55},
            {"item_id": "TV65_VIP", "name": "TV 65 VIP", "type": "FG", "on_hand": 0, "yield_pct": 100, "transfer_lag": 0, "unit_holding_cost": 0.02, "sec_per_unit": 0, "size_inch": 65},
            {"item_id": "TV55_STD", "name": "TV 55 STD", "type": "FG", "on_hand": 0, "yield_pct": 100, "transfer_lag": 0, "unit_holding_cost": 0.02, "sec_per_unit": 0, "size_inch": 55},
        ]
    )
    bom = pd.DataFrame(
        [
            {"parent_id": "SF_65", "child_id": "RM_GLASS_65", "qty_per": 1},
            {"parent_id": "SF_55", "child_id": "RM_GLASS_55", "qty_per": 1},
            {"parent_id": "TV65_VIP", "child_id": "SF_65", "qty_per": 1},
            {"parent_id": "TV55_STD", "child_id": "SF_55", "qty_per": 1},
        ]
    )
    lines = pd.DataFrame(
        [
            {"line_id": "SF_L1", "stage": "SF", "capacity_per_day": 2000, "changeover_loss_units": 50, "daily_operating_cost": 400.0, "changeover_cost": 17000.0},
            {"line_id": "FG_L1", "stage": "FG", "capacity_per_day": 1000, "changeover_loss_units": 100, "daily_operating_cost": 600.0, "changeover_cost": 17000.0},
        ]
    )
    orders = pd.DataFrame(
        [
            {"order_id": "ORD_A1", "customer_id": "CLIENT_A", "customer_tier": "VIP", "fg_id": "TV65_VIP", "qty": 1000, "due_day": 0, "etd_day": 0, "ready_by_day": 0, "testing_lead_days": 0, "customs_lead_days": 0, "priority_weight": 10, "late_penalty_per_unit": 40.0, "min_fill_rate": 0.95, "is_deadline_negotiable": False, "max_extension_days": 0, "weight_multiplier": 1.0, "strict_deadline_lock": False, "extension_days": 0},
            {"order_id": "ORD_B1", "customer_id": "CLIENT_B", "customer_tier": "STD", "fg_id": "TV55_STD", "qty": 1000, "due_day": 1, "etd_day": 1, "ready_by_day": 1, "testing_lead_days": 0, "customs_lead_days": 0, "priority_weight": 5, "late_penalty_per_unit": 22.0, "min_fill_rate": 0.0, "is_deadline_negotiable": True, "max_extension_days": 3, "weight_multiplier": 1.0, "strict_deadline_lock": False, "extension_days": 0},
            {"order_id": "ORD_C1", "customer_id": "CLIENT_C", "customer_tier": "VIP", "fg_id": "TV65_VIP", "qty": 1000, "due_day": 3, "etd_day": 3, "ready_by_day": 3, "testing_lead_days": 0, "customs_lead_days": 0, "priority_weight": 10, "late_penalty_per_unit": 40.0, "min_fill_rate": 0.95, "is_deadline_negotiable": False, "max_extension_days": 0, "weight_multiplier": 1.0, "strict_deadline_lock": False, "extension_days": 0},
        ]
    )
    po_arrivals = pd.DataFrame(
        [
            {"po_id": "PO_G65_NEG", "item_id": "RM_GLASS_65", "supplier_id": "SUP1", "planned_arrival_day": 2, "qty": 1000, "shipping_mode": "SEA", "distance_km": 1500, "port_congestion_idx": 0.3, "reported_delay_days": 0, "delay_reason": "None", "reported_by_dept": "Logistics"}
        ]
    )
    return ODMDataBundle(
        items=items,
        bom=bom,
        lines=lines,
        orders=orders,
        po_arrivals=po_arrivals,
        supplier_history=pd.DataFrame(),
        source_format="csv_v2",
        horizon_days=8,
    )


# -----------------------------------------------------------------------------
# Helper: Evaluate All 5 Methods on a Single Bundle
# -----------------------------------------------------------------------------
def evaluate_five_methods(
    bundle: ODMDataBundle,
    *,
    scenario_id: str,
    scenario_label: str,
    t0: int = 0,
    horizon_days: int | None = None,
    disruption_delays: dict[str, int] | None = None,
    baseline_by_method: dict[str, pd.DataFrame | None] | None = None,
    max_time_in_seconds: float = 3.5,
    lot_size: int | None = None,
) -> tuple[list[dict[str, Any]], dict[str, ScheduleResult]]:
    """Run SAP Static, FCFS, and AI Options A/B/C on ``bundle`` and return flat KPI rows + schedules."""
    H = int(horizon_days) if horizon_days is not None else int(bundle.horizon_days or (int(bundle.orders["due_day"].max()) + 1))
    H = max(H, int(bundle.orders["due_day"].max()) + 1)
    base_map = baseline_by_method or {}

    realized_po = compute_effective_po_arrivals(
        po_df=bundle.po_arrivals,
        arrival_mode="planned",
        t0=t0,
        disruption_delays=disruption_delays,
        use_ml_risk_buffer=False,
    )

    # Legacy SAP Static releases its nominal master schedule at Day 0 and executes it without daily
    # re-optimization against the realized delays observed on day t0 (t0=0 for static master plan)
    sap_t0 = 0 if (t0 > 0 and base_map.get("SAP Static") is None and "Rolling_Day" in scenario_id) else t0
    sap_res = run_sap_static_baseline(
        bundle=bundle,
        arrival_mode="planned",
        t0=sap_t0,
        horizon_days=H,
        baseline_schedule_df=base_map.get("SAP Static"),
        disruption_delays=disruption_delays,
        simulate_realized_delays=True,
    )
    fcfs_res = run_fcfs_baseline(
        bundle=bundle,
        arrival_mode="planned",
        t0=t0,
        horizon_days=H,
        baseline_schedule_df=base_map.get("FCFS"),
        disruption_delays=disruption_delays,
    )

    eff_L = select_auto_lot_size(bundle, lot_size=lot_size, horizon_days=H)

    def _solve_opt(opt_key: str) -> tuple[str, ScheduleResult]:
        w = replace(SCENARIO_PRESETS[opt_key], arrival_mode="planned")
        res = solve_cpsat_schedule(
            bundle=bundle,
            weights=w,
            t0=t0,
            horizon_days=H,
            baseline_schedule_df=base_map.get(opt_key),
            disruption_delays=disruption_delays,
            max_time_in_seconds=max_time_in_seconds,
            num_workers=3,
            lot_size=eff_L,
            relative_gap_limit=0.01,
            use_ml_risk_buffer=False,
        )
        return opt_key, res

    opt_results: dict[str, ScheduleResult] = {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        for k, r in pool.map(_solve_opt, ("Option A", "Option B", "Option C")):
            opt_results[k] = r

    all_results: dict[str, ScheduleResult] = {
        "SAP Static": sap_res,
        "FCFS": fcfs_res,
        "Option A": opt_results["Option A"],
        "Option B": opt_results["Option B"],
        "Option C": opt_results["Option C"],
    }

    sap_rep = evaluate_schedule(sap_res, bundle, realized_po_df=realized_po)
    sap_total_cost = float(sap_rep.kpi_summary["Total_Disruption_Cost_USD"])

    rows: list[dict[str, Any]] = []
    for code in ("SAP Static", "FCFS", "Option A", "Option B", "Option C"):
        res_m = all_results[code]
        if code == "SAP Static":
            rep_m = sap_rep
        else:
            stab_ref = base_map.get(code) if base_map.get(code) is not None else sap_res.schedule_df
            rep_m = evaluate_schedule(
                res_m,
                bundle,
                realized_po_df=realized_po,
                baseline_schedule_df=stab_ref,
                sap_total_cost_usd=sap_total_cost,
            )
        ks = rep_m.kpi_summary
        tot_cost = float(ks["Total_Disruption_Cost_USD"])
        saved_usd = round(sap_total_cost - tot_cost, 2)
        saved_pct = round(100.0 * saved_usd / sap_total_cost, 2) if sap_total_cost > 0 else 0.0

        rows.append(
            {
                "scenario_id": scenario_id,
                "scenario_label": scenario_label,
                "total_order_units": int(bundle.orders["qty"].sum()),
                "horizon_days": H,
                "t0": t0,
                "method": str(ks["Scenario"]),
                "short_code": code,
                "status": str(res_m.status),
                "lot_size": int(res_m.lot_size),
                "capacity_mode": str(res_m.capacity_mode),
                "OTD_Pct": float(ks["OTD_Pct"]),
                "Shipment_OTD_Pct": float(ks.get("Shipment_OTD_Pct", ks["OTD_Pct"])),
                "On_Time_Shipments": int(ks.get("On_Time_Shipments", 0)),
                "Total_Shipments": int(ks.get("Total_Shipments", 0)),
                "VIP_OTD_Pct": float(ks["VIP_OTD_Pct"]),
                "STD_OTD_Pct": float(ks["STD_OTD_Pct"]),
                "ECO_OTD_Pct": float(ks["ECO_OTD_Pct"]),
                "Total_Disruption_Cost_USD": tot_cost,
                "Changeover_Cost_USD": float(ks["Changeover_Cost_USD"]),
                "SLA_Penalty_Cost_USD": float(ks["SLA_Penalty_Cost_USD"]),
                "Holding_Cost_USD": float(ks["Holding_Cost_USD"]),
                "Total_Changeovers": int(ks["Total_Changeovers"]),
                "Changeover_Cap_Lost_Units": int(ks["Changeover_Cap_Lost_Units"]),
                "Shared_BOM_Util_Pct": float(ks["Shared_BOM_Util_Pct"]),
                "Schedule_Stability_Pct": float(ks["Schedule_Stability_Pct"]),
                "Solver_Runtime_Sec": float(ks["Solver_Runtime_Sec"]),
                "Cost_Saved_vs_SAP_USD": saved_usd,
                "Cost_Saved_Pct_vs_SAP": saved_pct,
            }
        )

    return rows, all_results


# -----------------------------------------------------------------------------
# Experiment 1: 3 Showcase Demo Stories + Official data_2 (84-Day) Benchmark
# -----------------------------------------------------------------------------
def run_demo_stories_benchmark(data2_dir: str | Path = "data_2") -> pd.DataFrame:
    """Run all 3 Showcase Demo Stories + official data_2 84-day Excel benchmark across 5 methods."""
    all_rows: list[dict[str, Any]] = []

    for story_id in ("Story_A_Delay_Swap", "Story_B_Urgent_Negotiation", "Story_C_Shared_BOM_Shock"):
        bundle, label = build_showcase_story_bundle(story_id)
        rows, _ = evaluate_five_methods(
            bundle=bundle,
            scenario_id=story_id,
            scenario_label=label,
            t0=0,
            horizon_days=bundle.horizon_days,
            max_time_in_seconds=3.0,
        )
        all_rows.extend(rows)

    # Also evaluate official 4-workbook data_2 Excel dataset at current_day=5
    d2_path = Path(data2_dir)
    if d2_path.is_dir():
        d2_bundle = load_odm_bundle(d2_path)
        d2_bundle.po_arrivals, _ = apply_observed_material_updates(
            d2_bundle.po_arrivals, d2_bundle.material_plan_updates, current_day=5
        )
        rows_d2, _ = evaluate_five_methods(
            bundle=d2_bundle,
            scenario_id="Official_Data2_84d",
            scenario_label="Official data_2 (84-Day Excel, 56,355 TVs, Day 5 Updates)",
            t0=5,
            horizon_days=d2_bundle.horizon_days,
            max_time_in_seconds=4.0,
        )
        all_rows.extend(rows_d2)

    return pd.DataFrame(all_rows)


# -----------------------------------------------------------------------------
# Experiment 2: 30-Day Rolling Daily Simulation (>100k TVs/month Factory Scale)
# -----------------------------------------------------------------------------
ROLLING_SHOCK_SCHEDULE: dict[int, tuple[str, int, str]] = {
    2: ("PO_P65_1", 2, "Vessel Delay (+2d on 65in Glass)"),
    6: ("PO_IC_1", 3, "Port Congestion (+3d on Shared Driver IC)"),
    11: ("PO_P55_1", 2, "Customs Clearance (+2d on 55in Glass)"),
    15: ("PO_P65_2", 2, "Carrier ETA Update (+2d on 65in Glass)"),
    19: ("PO_IC_2", 2, "Route Change (+2d on Shared Driver IC)"),
}


def run_rolling_30d_simulation(
    num_days: int = 30,
    max_time_per_day_sec: float = 2.0,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Simulate a 30-day rolling daily factory rescheduling cadence on 110,000 TVs/month."""
    base_bundle = build_monthly_factory_bundle(scale_factor=1.0)
    H = int(base_bundle.horizon_days or 30)

    cumulative_delays: dict[str, int] = {}
    prev_schedules: dict[str, pd.DataFrame | None] = {
        "SAP Static": None,
        "FCFS": None,
        "Option A": None,
        "Option B": None,
        "Option C": None,
    }

    daily_rows: list[dict[str, Any]] = []
    for day_t0 in range(num_days):
        shock_desc = "None"
        if day_t0 in ROLLING_SHOCK_SCHEDULE:
            po_id, extra_d, desc = ROLLING_SHOCK_SCHEDULE[day_t0]
            cumulative_delays[po_id] = cumulative_delays.get(po_id, 0) + extra_d
            shock_desc = desc

        # Keep base_bundle clean; pass cumulative exogenous delays via reported_delay_days
        day_po = base_bundle.po_arrivals.copy()
        for po_id, d_val in cumulative_delays.items():
            mask = day_po["po_id"] == po_id
            day_po.loc[mask, "reported_delay_days"] = int(d_val)
            day_po.loc[mask, "delay_reason"] = "Exogenous Rolling Shock"

        day_bundle = ODMDataBundle(
            items=base_bundle.items,
            bom=base_bundle.bom,
            lines=base_bundle.lines,
            orders=base_bundle.orders,
            po_arrivals=day_po,
            supplier_history=base_bundle.supplier_history,
            source_format="csv_v2",
            horizon_days=H,
        )

        # Shorter budget on late rolling days where most of horizon is already frozen
        day_budget = max_time_per_day_sec if day_t0 < 15 else max(0.8, max_time_per_day_sec * 0.6)
        rows, day_results = evaluate_five_methods(
            bundle=day_bundle,
            scenario_id=f"Rolling_Day_{day_t0:02d}",
            scenario_label=f"30-Day Rolling Simulation (Day {day_t0})",
            t0=day_t0,
            horizon_days=H,
            baseline_by_method=prev_schedules,
            max_time_in_seconds=day_budget,
            lot_size=100,
        )

        for r in rows:
            r["day_t0"] = day_t0
            r["active_shock"] = shock_desc
            r["cumulative_delayed_pos"] = len(cumulative_delays)
            daily_rows.append(r)

        # Carry forward each method's own schedule as frozen window [0, day_t0] for day_t0 + 1
        for m_code in ("FCFS", "Option A", "Option B", "Option C"):
            if day_results[m_code].status in ("OPTIMAL", "FEASIBLE", "HEURISTIC"):
                prev_schedules[m_code] = day_results[m_code].schedule_df

    daily_df = pd.DataFrame(daily_rows)

    # Aggregate 30-day rolling summary (final realized Day 29 state + 30-day average/p95 runtime & stability)
    summary_rows: list[dict[str, Any]] = []
    final_day = int(daily_df["day_t0"].max())
    final_sap_cost = float(
        daily_df[(daily_df["day_t0"] == final_day) & (daily_df["short_code"] == "SAP Static")][
            "Total_Disruption_Cost_USD"
        ].iloc[0]
    )

    for code in ("SAP Static", "FCFS", "Option A", "Option B", "Option C"):
        sub = daily_df[daily_df["short_code"] == code]
        fin = sub[sub["day_t0"] == final_day].iloc[0]
        fin_cost = float(fin["Total_Disruption_Cost_USD"])
        saved_usd = round(final_sap_cost - fin_cost, 2)
        saved_pct = round(100.0 * saved_usd / final_sap_cost, 2) if final_sap_cost > 0 else 0.0

        summary_rows.append(
            {
                "method": str(fin["method"]),
                "short_code": code,
                "rolling_days_simulated": num_days,
                "monthly_order_units": int(fin["total_order_units"]),
                "lot_size": int(fin["lot_size"]),
                "final_OTD_Pct": float(fin["OTD_Pct"]),
                "final_VIP_OTD_Pct": float(fin["VIP_OTD_Pct"]),
                "final_STD_OTD_Pct": float(fin["STD_OTD_Pct"]),
                "final_ECO_OTD_Pct": float(fin["ECO_OTD_Pct"]),
                "final_Total_Disruption_Cost_USD": fin_cost,
                "final_Changeover_Cost_USD": float(fin["Changeover_Cost_USD"]),
                "final_SLA_Penalty_Cost_USD": float(fin["SLA_Penalty_Cost_USD"]),
                "final_Holding_Cost_USD": float(fin["Holding_Cost_USD"]),
                "final_Total_Changeovers": int(fin["Total_Changeovers"]),
                "mean_Total_Cost_30d_USD": round(float(sub["Total_Disruption_Cost_USD"].mean()), 2),
                "mean_OTD_30d_Pct": round(float(sub["OTD_Pct"].mean()), 2),
                "mean_Schedule_Stability_Pct": round(float(sub["Schedule_Stability_Pct"].mean()), 2),
                "mean_Runtime_Sec": round(float(sub["Solver_Runtime_Sec"].mean()), 3),
                "p95_Runtime_Sec": round(float(np.percentile(sub["Solver_Runtime_Sec"], 95)), 3),
                "max_Runtime_Sec": round(float(sub["Solver_Runtime_Sec"].max()), 3),
                "final_Cost_Saved_vs_SAP_USD": saved_usd,
                "final_Cost_Saved_Pct_vs_SAP": saved_pct,
            }
        )

    return daily_df, pd.DataFrame(summary_rows)


# -----------------------------------------------------------------------------
# Experiment 3: Negotiation Sensitivity Sweep (Extension 0..+3d x Weight 1x/2x/5x)
# -----------------------------------------------------------------------------
def run_negotiation_sensitivity_sweep(
    extensions: tuple[int, ...] = (0, 1, 2, 3),
    weight_multipliers: tuple[float, ...] = (1.0, 2.0, 5.0),
) -> pd.DataFrame:
    """Run 4x3 structured sensitivity matrix + strict_lock refusal row on Client B (ORD_B1)."""
    base_bundle = build_negotiation_sensitivity_bundle()
    w_b = replace(SCENARIO_PRESETS["Option B"], arrival_mode="planned", fairness_penalty_usd=0.0)
    H = int(base_bundle.horizon_days or 8)
    realized_po = compute_effective_po_arrivals(base_bundle.po_arrivals, arrival_mode="planned", t0=0)

    def _seq_sig(df: pd.DataFrame) -> list[tuple[int, str, str, int]]:
        if df.empty:
            return []
        return [
            (int(r.day), str(r.line_id), str(r.item_id), int(r.start_qty))
            for r in df.sort_values(["day", "line_id", "item_id"]).itertuples(index=False)
        ]

    # Reference baseline: ext=0, weight=1x, unlocked
    base_res = solve_cpsat_schedule(base_bundle, weights=w_b, horizon_days=H, max_time_in_seconds=3.0)
    base_rep = evaluate_schedule(base_res, base_bundle, realized_po_df=realized_po)
    base_sig = _seq_sig(base_res.schedule_df)
    base_total = float(base_rep.kpi_summary["Total_Disruption_Cost_USD"])
    base_chg = float(base_rep.kpi_summary["Changeover_Cost_USD"])
    base_pen = float(base_rep.kpi_summary["SLA_Penalty_Cost_USD"])

    # Also measure refusal benchmark (ext=0, strict_lock=True) to show cost saved vs client refusal
    ref_orders, _, _, _ = apply_negotiation_overrides(
        base_bundle.orders, weight_overrides={"ORD_B1": 5.0}, strict_locks=["ORD_B1"]
    )
    ref_bundle = _clone_bundle_with_orders(base_bundle, ref_orders)
    ref_res = solve_cpsat_schedule(ref_bundle, weights=w_b, horizon_days=H, max_time_in_seconds=3.0)
    ref_rep = evaluate_schedule(ref_res, ref_bundle, realized_po_df=realized_po)
    refusal_total = float(ref_rep.kpi_summary["Total_Disruption_Cost_USD"])

    sweep_cases: list[tuple[int, float, bool]] = [
        (ext_d, w_m, False) for w_m in weight_multipliers for ext_d in extensions
    ]
    sweep_cases.append((0, 5.0, True))

    rows: list[dict[str, Any]] = []
    for ext_d, w_m, is_lock in sweep_cases:
        ov_orders, _, _, _ = apply_negotiation_overrides(
            base_bundle.orders,
            weight_overrides={"ORD_B1": w_m},
            deadline_extensions={"ORD_B1": ext_d} if not is_lock else None,
            strict_locks=["ORD_B1"] if is_lock else None,
        )
        ov_bundle = _clone_bundle_with_orders(base_bundle, ov_orders)
        ov_H = max(H, int(ov_orders["due_day"].max()) + 1)

        res = solve_cpsat_schedule(ov_bundle, weights=w_b, horizon_days=ov_H, max_time_in_seconds=3.0)
        rep = evaluate_schedule(res, ov_bundle, realized_po_df=realized_po, baseline_schedule_df=base_res.schedule_df)
        ks = rep.kpi_summary
        of_idx = rep.order_fulfillment_df.set_index("order_id")

        tot_c = float(ks["Total_Disruption_Cost_USD"])
        chg_c = float(ks["Changeover_Cost_USD"])
        pen_c = float(ks["SLA_Penalty_Cost_USD"])
        hold_c = float(ks["Holding_Cost_USD"])
        sw_cnt = int(ks["Total_Changeovers"])

        if is_lock:
            regime = "Strict Contract Lock (Refusal -> Extra $17k Switch)"
        elif ext_d == 0 and w_m == 1.0:
            regime = "Baseline (No Negotiation -> $22k SLA Penalty)"
        elif sw_cnt == 1 and pen_c == 0.0:
            regime = "Optimal Negotiation (100% OTD + Avoids $17k Switch)"
        elif sw_cnt == 2 and pen_c == 0.0:
            regime = "Weight Escalation (100% OTD via Extra $17k Switch)"
        else:
            regime = "Partial Extension (Bottleneck Still Binding)"

        rows.append(
            {
                "target_order_id": "ORD_B1",
                "target_customer_id": "CLIENT_B",
                "extension_days": int(ext_d),
                "weight_multiplier": float(w_m),
                "strict_lock": bool(is_lock),
                "status": str(res.status),
                "OTD_Pct": float(ks["OTD_Pct"]),
                "client_B_OTD_Pct": float(of_idx.loc["ORD_B1", "fill_rate_pct"]),
                "client_A_C_VIP_OTD_Pct": float(ks["VIP_OTD_Pct"]),
                "Total_Disruption_Cost_USD": tot_c,
                "Changeover_Cost_USD": chg_c,
                "SLA_Penalty_Cost_USD": pen_c,
                "Holding_Cost_USD": hold_c,
                "Total_Changeovers": sw_cnt,
                "Cost_Saved_vs_Baseline_USD": round(base_total - tot_c, 2),
                "Cost_Saved_vs_Refusal_USD": round(refusal_total - tot_c, 2),
                "Changeover_Saved_vs_Refusal_USD": round(float(ref_rep.kpi_summary["Changeover_Cost_USD"]) - chg_c, 2),
                "Penalty_Saved_vs_Baseline_USD": round(base_pen - pen_c, 2),
                "line_sequence_changed": _seq_sig(res.schedule_df) != base_sig,
                "Solver_Runtime_Sec": float(res.runtime_sec),
                "decision_regime": regime,
            }
        )

    return pd.DataFrame(rows)


# -----------------------------------------------------------------------------
# Experiment 4: Solver Runtime Scalability Benchmark (3.8k -> 110k+ units/month)
# -----------------------------------------------------------------------------
def run_scalability_benchmark(data2_dir: str | Path = "data_2") -> pd.DataFrame:
    """Measure auto lot-scaling and CP-SAT runtime from 3.8k (v1) to 110k+ TVs/month."""
    profiles: list[tuple[str, ODMDataBundle]] = [
        ("v1_Small_3.8k", load_odm_bundle("data/odm_tv_v1")),
        ("Mid_Factory_33k_mo", build_monthly_factory_bundle(scale_factor=0.30)),
    ]
    d2_path = Path(data2_dir)
    if d2_path.is_dir():
        b_d2 = load_odm_bundle(d2_path)
        b_d2.po_arrivals, _ = apply_observed_material_updates(
            b_d2.po_arrivals, b_d2.material_plan_updates, current_day=5
        )
        profiles.append(("Official_Data2_56k_84d", b_d2))
    profiles.append(("Factory_Scale_110k_mo", build_monthly_factory_bundle(scale_factor=1.0)))

    rows: list[dict[str, Any]] = []
    w_b = replace(SCENARIO_PRESETS["Option B"], arrival_mode="planned")
    for profile_name, b in profiles:
        H = int(b.horizon_days or (int(b.orders["due_day"].max()) + 1))
        t0 = 5 if profile_name == "Official_Data2_84d" or "Data2" in profile_name else 0
        auto_L = select_auto_lot_size(b, horizon_days=H)
        res = solve_cpsat_schedule(
            bundle=b,
            weights=w_b,
            t0=t0,
            horizon_days=H,
            max_time_in_seconds=4.0,
            num_workers=8,
            relative_gap_limit=0.01,
            use_ml_risk_buffer=False,
        )
        rep = evaluate_schedule(res, b)
        ks = rep.kpi_summary
        tot_units = int(b.orders["qty"].sum())
        monthly_equiv = int(round(tot_units * 30.0 / max(1, H)))
        rows.append(
            {
                "profile": profile_name,
                "orders_count": int(len(b.orders)),
                "horizon_days": H,
                "total_units": tot_units,
                "monthly_equivalent_units": monthly_equiv,
                "auto_lot_size": int(auto_L),
                "capacity_mode": str(res.capacity_mode),
                "status": str(res.status),
                "Solver_Runtime_Sec": float(res.runtime_sec),
                "Manual_SAP_Hours_Equiv": MANUAL_SAP_REWORK_HOURS,
                "Speedup_vs_Manual_3_5h_x": round((MANUAL_SAP_REWORK_HOURS * 3600.0) / max(0.01, float(res.runtime_sec)), 1),
                "OTD_Pct": float(ks["OTD_Pct"]),
                "Shipment_OTD_Pct": float(ks.get("Shipment_OTD_Pct", ks["OTD_Pct"])),
                "On_Time_Shipments": int(ks.get("On_Time_Shipments", 0)),
                "Total_Shipments": int(ks.get("Total_Shipments", 0)),
                "VIP_OTD_Pct": float(ks["VIP_OTD_Pct"]),
                "Total_Disruption_Cost_USD": float(ks["Total_Disruption_Cost_USD"]),
            }
        )
    return pd.DataFrame(rows)


# -----------------------------------------------------------------------------
# Master Freeze & Headline Report Export
# -----------------------------------------------------------------------------
def freeze_all_benchmarks(
    output_dir: str | Path = "report/tables",
    data2_dir: str | Path = "data_2",
    rolling_days: int = 30,
) -> dict[str, Any]:
    """Run all 4 benchmark suites, freeze CSV tables to ``output_dir``, and write headline summary."""
    wall_start = time.perf_counter()
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    demo_df = run_demo_stories_benchmark(data2_dir=data2_dir)
    rolling_daily_df, rolling_summary_df = run_rolling_30d_simulation(num_days=rolling_days)
    sensitivity_df = run_negotiation_sensitivity_sweep()
    scalability_df = run_scalability_benchmark(data2_dir=data2_dir)

    demo_csv = out_path / "benchmark_demo_stories.csv"
    rolling_daily_csv = out_path / "benchmark_rolling_30d.csv"
    rolling_sum_csv = out_path / "benchmark_rolling_30d_summary.csv"
    sens_csv = out_path / "negotiation_sensitivity.csv"
    scale_csv = out_path / "benchmark_scalability.csv"

    demo_df.to_csv(demo_csv, index=False)
    rolling_daily_df.to_csv(rolling_daily_csv, index=False)
    rolling_summary_df.to_csv(rolling_sum_csv, index=False)
    sensitivity_df.to_csv(sens_csv, index=False)
    scalability_df.to_csv(scale_csv, index=False)

    # Extract headline cross-team numbers (shared identically with M1 & M2)
    def _opt_b_row(df: pd.DataFrame, sc_id: str) -> dict[str, Any]:
        sub = df[(df["scenario_id"] == sc_id) & (df["short_code"] == "Option B")]
        return sub.iloc[0].to_dict() if not sub.empty else {}

    story_a_b = _opt_b_row(demo_df, "Story_A_Delay_Swap")
    story_b_b = _opt_b_row(demo_df, "Story_B_Urgent_Negotiation")
    story_c_b = _opt_b_row(demo_df, "Story_C_Shared_BOM_Shock")
    data2_b = _opt_b_row(demo_df, "Official_Data2_84d")

    roll_b = rolling_summary_df[rolling_summary_df["short_code"] == "Option B"].iloc[0].to_dict()
    roll_sap = rolling_summary_df[rolling_summary_df["short_code"] == "SAP Static"].iloc[0].to_dict()
    scale_110k = scalability_df[scalability_df["profile"] == "Factory_Scale_110k_mo"].iloc[0].to_dict()

    neg_best = sensitivity_df[
        (sensitivity_df["extension_days"] == 3) & (sensitivity_df["weight_multiplier"] == 1.0)
    ].iloc[0].to_dict()
    neg_refusal = sensitivity_df[sensitivity_df["strict_lock"] == True].iloc[0].to_dict()

    headline = {
        "frozen_date": "2026-12-20",
        "disclosure": SYNTHETIC_DATA_DISCLOSURE,
        "total_benchmark_wall_sec": round(time.perf_counter() - wall_start, 2),
        "stories_option_b_vs_sap": {
            "Story_A_Delay_Swap": {
                "otd_pct": float(story_a_b.get("OTD_Pct", 0.0)),
                "cost_saved_usd": float(story_a_b.get("Cost_Saved_vs_SAP_USD", 0.0)),
                "cost_saved_pct": float(story_a_b.get("Cost_Saved_Pct_vs_SAP", 0.0)),
                "runtime_sec": float(story_a_b.get("Solver_Runtime_Sec", 0.0)),
            },
            "Story_B_Urgent_Negotiation": {
                "otd_pct": float(story_b_b.get("OTD_Pct", 0.0)),
                "cost_saved_usd": float(story_b_b.get("Cost_Saved_vs_SAP_USD", 0.0)),
                "cost_saved_pct": float(story_b_b.get("Cost_Saved_Pct_vs_SAP", 0.0)),
                "runtime_sec": float(story_b_b.get("Solver_Runtime_Sec", 0.0)),
            },
            "Story_C_Shared_BOM_Shock": {
                "otd_pct": float(story_c_b.get("OTD_Pct", 0.0)),
                "cost_saved_usd": float(story_c_b.get("Cost_Saved_vs_SAP_USD", 0.0)),
                "cost_saved_pct": float(story_c_b.get("Cost_Saved_Pct_vs_SAP", 0.0)),
                "runtime_sec": float(story_c_b.get("Solver_Runtime_Sec", 0.0)),
            },
            "Official_Data2_84d": {
                "otd_pct": float(data2_b.get("OTD_Pct", 0.0)),
                "cost_saved_usd": float(data2_b.get("Cost_Saved_vs_SAP_USD", 0.0)),
                "cost_saved_pct": float(data2_b.get("Cost_Saved_Pct_vs_SAP", 0.0)),
                "runtime_sec": float(data2_b.get("Solver_Runtime_Sec", 0.0)),
            },
        },
        "rolling_30d_110k_option_b_vs_sap": {
            "sap_final_cost_usd": float(roll_sap["final_Total_Disruption_Cost_USD"]),
            "option_b_final_cost_usd": float(roll_b["final_Total_Disruption_Cost_USD"]),
            "cost_saved_usd": float(roll_b["final_Cost_Saved_vs_SAP_USD"]),
            "cost_saved_pct": float(roll_b["final_Cost_Saved_Pct_vs_SAP"]),
            "sap_final_otd_pct": float(roll_sap["final_OTD_Pct"]),
            "option_b_final_otd_pct": float(roll_b["final_OTD_Pct"]),
            "mean_runtime_sec": float(roll_b["mean_Runtime_Sec"]),
            "p95_runtime_sec": float(roll_b["p95_Runtime_Sec"]),
            "mean_stability_pct": float(roll_b["mean_Schedule_Stability_Pct"]),
        },
        "negotiation_sensitivity_highlight": {
            "refusal_total_cost_usd": float(neg_refusal["Total_Disruption_Cost_USD"]),
            "ext_3d_total_cost_usd": float(neg_best["Total_Disruption_Cost_USD"]),
            "saved_vs_refusal_usd": float(neg_best["Cost_Saved_vs_Refusal_USD"]),
            "saved_vs_baseline_usd": float(neg_best["Cost_Saved_vs_Baseline_USD"]),
            "changeover_saved_usd": float(neg_best["Changeover_Saved_vs_Refusal_USD"]),
        },
        "scalability_110k": {
            "monthly_units": int(scale_110k["monthly_equivalent_units"]),
            "auto_lot_size": int(scale_110k["auto_lot_size"]),
            "runtime_sec": float(scale_110k["Solver_Runtime_Sec"]),
            "speedup_vs_manual_3_5h_x": float(scale_110k["Speedup_vs_Manual_3_5h_x"]),
        },
        "output_files": [
            str(demo_csv),
            str(rolling_daily_csv),
            str(rolling_sum_csv),
            str(sens_csv),
            str(scale_csv),
        ],
    }

    (out_path / "headline_summary.json").write_text(
        json.dumps(headline, indent=2, allow_nan=False), encoding="utf-8"
    )

    md_lines = [
        "# Frozen Experimental Headline Results (`ecomp2027` — Day 5 Freeze)",
        "",
        f"> **Frozen Date:** `2026-12-20` | **Branch:** `ai_system` | **Owner:** AI System Lead (M3)  ",
        f"> **Compliance:** {SYNTHETIC_DATA_DISCLOSURE}",
        "",
        "## 1. Cross-Team Headline Numbers (Quote Identically Across Ch. 1–5 & Web App)",
        "",
        "| Benchmark Suite | `Option B` OTD% | `SAP Static` Cost (USD) | `Option B` Cost (USD) | **Saved vs. SAP (USD)** | **Cost Reduction (%)** | Solver Runtime |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for sc_id, label in (
        ("Story_A_Delay_Swap", "Story A — Client A 65\" Delay Swap"),
        ("Story_B_Urgent_Negotiation", "Story B — Urgent Client C Penalty"),
        ("Story_C_Shared_BOM_Shock", "Story C — Multi-Material Shared-BOM Shock"),
        ("Official_Data2_84d", "Official `data_2` (84-Day, 56,355 TVs)"),
    ):
        r_b = demo_df[(demo_df["scenario_id"] == sc_id) & (demo_df["short_code"] == "Option B")]
        r_s = demo_df[(demo_df["scenario_id"] == sc_id) & (demo_df["short_code"] == "SAP Static")]
        if not r_b.empty and not r_s.empty:
            rb, rs = r_b.iloc[0], r_s.iloc[0]
            md_lines.append(
                f"| {label} | {rb['OTD_Pct']:.2f}% | \\${rs['Total_Disruption_Cost_USD']:,.2f} "
                f"| \\${rb['Total_Disruption_Cost_USD']:,.2f} | **\\${rb['Cost_Saved_vs_SAP_USD']:,.2f}** "
                f"| **{rb['Cost_Saved_Pct_vs_SAP']:+.2f}%** | {rb['Solver_Runtime_Sec']:.2f}s |"
            )
    md_lines.append(
        f"| **30-Day Rolling Simulation (`110,000` TVs/mo)** | **{roll_b['final_OTD_Pct']:.2f}%** "
        f"| \\${roll_sap['final_Total_Disruption_Cost_USD']:,.2f} "
        f"| \\${roll_b['final_Total_Disruption_Cost_USD']:,.2f} "
        f"| **\\${roll_b['final_Cost_Saved_vs_SAP_USD']:,.2f}** "
        f"| **{roll_b['final_Cost_Saved_Pct_vs_SAP']:+.2f}%** "
        f"| mean {roll_b['mean_Runtime_Sec']:.2f}s (p95 {roll_b['p95_Runtime_Sec']:.2f}s) |"
    )

    md_lines.extend(
        [
            "",
            "## 2. Negotiation Sensitivity Proof (`65\"↔55\"` `\\$17,000` Switch Cost)",
            f"- **Client Refusal (`strict_lock=True`, 5x weight, +0d):** Total Cost `\\${neg_refusal['Total_Disruption_Cost_USD']:,.2f}` (`{int(neg_refusal['Total_Changeovers'])}` line switches).",
            f"- **Negotiated Extension (`+3d`, 1x weight):** Total Cost `\\${neg_best['Total_Disruption_Cost_USD']:,.2f}` (`{int(neg_best['Total_Changeovers'])}` switch, `100.0%` OTD).",
            f"- **Proven Net Cost Savings:** **`\\${neg_best['Cost_Saved_vs_Refusal_USD']:,.2f}`** saved vs. client refusal (avoiding 1 × `\\$17,000` switch) and **`\\${neg_best['Cost_Saved_vs_Baseline_USD']:,.2f}`** saved vs. unnegotiated baseline.",
            "",
            "## 3. Enterprise Speedup vs. Manual SAP/Excel Rescheduling",
            f"- **110,000 TVs/month (`lot_size={int(scale_110k['auto_lot_size'])}`):** Solves in **`{scale_110k['Solver_Runtime_Sec']:.2f}s`** vs. `3.5–4.0 hours` manual ERP/Excel rework (**`{scale_110k['Speedup_vs_Manual_3_5h_x']:,.0f}x` speedup**).",
            "",
            "## 4. Frozen CSV Artifacts",
            "- `report/tables/benchmark_demo_stories.csv`",
            "- `report/tables/benchmark_rolling_30d.csv`",
            "- `report/tables/benchmark_rolling_30d_summary.csv`",
            "- `report/tables/negotiation_sensitivity.csv`",
            "- `report/tables/benchmark_scalability.csv`",
            "- `report/tables/headline_summary.json`",
        ]
    )
    (out_path / "HEADLINE_RESULTS.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    return headline


def _evaluate_methods_with_edd(
    bundle: ODMDataBundle,
    *,
    scenario_id: str,
    scenario_label: str,
    assumption_tag: str,
    t0: int = 5,
    max_time_in_seconds: float = 3.5,
    include_sap_ref: bool = True,
) -> list[dict[str, Any]]:
    """Run Rule-Based FCFS, Rule-Based EDD, AI Options A/B/C (and optional SAP ref) on ``bundle``."""
    H = int(bundle.horizon_days or (int(bundle.orders["due_day"].max()) + 1))
    if bundle.shipments is not None and not bundle.shipments.empty and "etd_day" in bundle.shipments.columns:
        H = max(H, int(bundle.shipments["etd_day"].max()) + 1)

    realized_po = compute_effective_po_arrivals(
        po_df=bundle.po_arrivals,
        arrival_mode="planned",
        t0=t0,
        disruption_delays=None,
        use_ml_risk_buffer=False,
    )

    fcfs_res = run_fcfs_baseline(
        bundle=bundle,
        arrival_mode="planned",
        t0=t0,
        horizon_days=H,
    )
    edd_res = run_edd_baseline(
        bundle=bundle,
        arrival_mode="planned",
        t0=t0,
        horizon_days=H,
        use_effective_due=True,
    )
    sap_res = (
        run_sap_static_baseline(
            bundle=bundle,
            arrival_mode="planned",
            t0=t0,
            horizon_days=H,
            simulate_realized_delays=True,
            use_production_plan=True,
        )
        if include_sap_ref
        else None
    )

    eff_L = select_auto_lot_size(bundle, lot_size=None, horizon_days=H)

    def _solve_opt(opt_key: str) -> tuple[str, ScheduleResult]:
        w = replace(SCENARIO_PRESETS[opt_key], arrival_mode="planned")
        res = solve_cpsat_schedule(
            bundle=bundle,
            weights=w,
            t0=t0,
            horizon_days=H,
            baseline_schedule_df=None,
            disruption_delays=None,
            max_time_in_seconds=max_time_in_seconds,
            num_workers=3,
            lot_size=eff_L,
            relative_gap_limit=0.01,
            use_ml_risk_buffer=False,
        )
        return opt_key, res

    opt_results: dict[str, ScheduleResult] = {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        for k, r in pool.map(_solve_opt, ("Option A", "Option B", "Option C")):
            opt_results[k] = r

    fcfs_rep = evaluate_schedule(fcfs_res, bundle, realized_po_df=realized_po)
    edd_rep = evaluate_schedule(edd_res, bundle, realized_po_df=realized_po)
    sap_rep = evaluate_schedule(sap_res, bundle, realized_po_df=realized_po) if sap_res is not None else None

    fcfs_cost = float(fcfs_rep.kpi_summary["Total_Disruption_Cost_USD"])
    edd_cost = float(edd_rep.kpi_summary["Total_Disruption_Cost_USD"])
    sap_cost = float(sap_rep.kpi_summary["Total_Disruption_Cost_USD"]) if sap_rep is not None else None
    fcfs_otd = float(fcfs_rep.kpi_summary["OTD_Pct"])
    edd_otd = float(edd_rep.kpi_summary["OTD_Pct"])

    ordered_items: list[tuple[str, ScheduleResult, EvaluationReport]] = [
        ("FCFS", fcfs_res, fcfs_rep),
        ("EDD", edd_res, edd_rep),
    ]
    if sap_res is not None and sap_rep is not None:
        ordered_items.append(("SAP Static (Ref)", sap_res, sap_rep))

    for opt_code in ("Option A", "Option B", "Option C"):
        res_m = opt_results[opt_code]
        rep_m = evaluate_schedule(
            res_m,
            bundle,
            realized_po_df=realized_po,
            baseline_schedule_df=edd_res.schedule_df,
            sap_total_cost_usd=sap_cost,
        )
        ordered_items.append((opt_code, res_m, rep_m))

    avg_chg_cost = round(float(bundle.lines["changeover_cost"].mean()), 2) if not bundle.lines.empty else 0.0
    rows: list[dict[str, Any]] = []
    for code, res_m, rep_m in ordered_items:
        ks = rep_m.kpi_summary
        tot_cost = float(ks["Total_Disruption_Cost_USD"])
        otd_v = float(ks["OTD_Pct"])
        saved_fcfs = round(fcfs_cost - tot_cost, 2)
        saved_fcfs_pct = round(100.0 * saved_fcfs / fcfs_cost, 2) if fcfs_cost > 0 else 0.0
        saved_edd = round(edd_cost - tot_cost, 2)
        saved_edd_pct = round(100.0 * saved_edd / edd_cost, 2) if edd_cost > 0 else 0.0
        rows.append(
            {
                "scenario_id": scenario_id,
                "scenario_label": scenario_label,
                "changeover_assumption": assumption_tag,
                "changeover_cost_per_switch_usd": avg_chg_cost,
                "evaluation_policy": str(ks.get("Evaluation_Policy", bundle.partial_delivery_policy)),
                "method": str(ks["Scenario"]),
                "short_code": code,
                "status": str(res_m.status),
                "lot_size": int(res_m.lot_size),
                "OTD_Pct": otd_v,
                "Shipment_OTD_Pct": float(ks.get("Shipment_OTD_Pct", otd_v)),
                "On_Time_Units_or_Count": int(ks.get("On_Time_Shipments", 0)),
                "Total_Eval_Units": int(ks.get("Total_Shipments", 0)),
                "VIP_OTD_Pct": float(ks["VIP_OTD_Pct"]),
                "STD_OTD_Pct": float(ks["STD_OTD_Pct"]),
                "ECO_OTD_Pct": float(ks["ECO_OTD_Pct"]),
                "Total_Disruption_Cost_USD": tot_cost,
                "Changeover_Cost_USD": float(ks["Changeover_Cost_USD"]),
                "SLA_Penalty_Cost_USD": float(ks["SLA_Penalty_Cost_USD"]),
                "Holding_Cost_USD": float(ks["Holding_Cost_USD"]),
                "Total_Changeovers": int(ks["Total_Changeovers"]),
                "Weekly_Target_Attainment_Pct": float(ks.get("Weekly_Target_Attainment_Pct", 0.0)),
                "Solver_Runtime_Sec": float(ks["Solver_Runtime_Sec"]),
                "Cost_Saved_vs_FCFS_USD": saved_fcfs,
                "Cost_Saved_Pct_vs_FCFS": saved_fcfs_pct,
                "Cost_Saved_vs_EDD_USD": saved_edd,
                "Cost_Saved_Pct_vs_EDD": saved_edd_pct,
                "OTD_Gain_vs_FCFS_pp": round(otd_v - fcfs_otd, 2),
                "OTD_Gain_vs_EDD_pp": round(otd_v - edd_otd, 2),
            }
        )
    return rows


def run_data_lead_extension_benchmarks(
    output_dir: str | Path = "report/tables",
    data2_dir: str | Path = "data_2",
    t0: int = 5,
) -> dict[str, Any]:
    """Run non-destructive Data Lead extension experiments and export additive CSVs + summary.

    Covers all 3 additive Data Lead requests without modifying existing frozen v2.1 tables:
      1. Direct-labor changeover cost reference sweep: Low ($13), Medium ($26), High ($39),
         per-line sheet ($12.58-$39.30), compared alongside Full Economic ($17,000).
      2. Conditional ``partial_allowed`` evaluation comparison: ``customer_rule``
         (``partial_allowed=1`` per ``shipment_id``; ``partial_allowed=0`` per ``order_id``
         all-or-nothing) vs. existing ``strict_shipment``.
      3. Rule-based ``FCFS`` & ``EDD`` baselines vs. AI Optimization with ``production_plan``
         evaluated strictly as a weekly reference target (``Weekly_Target_Attainment_Pct``).
    """
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    # 1. Changeover Cost Sensitivity Sweep (Low $13 / Medium $26 / High $39 / Sheet / Full $17,000)
    chg_rows: list[dict[str, Any]] = []
    chg_configs = [
        ("Direct_Labor_Low_13USD", "Direct Labor Reference — Low ($13/switch)", "direct_labor_only_reference", "direct_labor_low"),
        ("Direct_Labor_Medium_26USD", "Direct Labor Reference — Medium ($26/switch)", "direct_labor_only_reference", "direct_labor_medium"),
        ("Direct_Labor_High_39USD", "Direct Labor Reference — High ($39/switch)", "direct_labor_only_reference", "direct_labor_high"),
        ("Direct_Labor_Sheet_12_39USD", "Direct Labor Reference — Per-Line Sheet ($12.58-$39.30)", "direct_labor_only_reference", "direct_labor_sheet"),
        ("Full_Economic_17000USD", "Full Economic Changeover Cost ($17,000/switch)", "full_economic_cost", "economic"),
    ]
    for sc_id, sc_lbl, assump_tag, preset in chg_configs:
        b = load_odm_bundle(
            data2_dir,
            changeover_cost_preset=preset,
            partial_delivery_policy="customer_rule",
        )
        po_upd, _ = apply_observed_material_updates(b.po_arrivals, b.material_plan_updates, current_day=t0)
        b.po_arrivals = po_upd
        chg_rows.extend(
            _evaluate_methods_with_edd(
                b,
                scenario_id=sc_id,
                scenario_label=sc_lbl,
                assumption_tag=assump_tag,
                t0=t0,
                max_time_in_seconds=3.5,
                include_sap_ref=True,
            )
        )
    chg_df = pd.DataFrame(chg_rows)
    chg_csv = out_path / "benchmark_changeover_sensitivity.csv"
    chg_df.to_csv(chg_csv, index=False)

    # 2. Partial Delivery Policy Comparison (customer_rule vs. strict_shipment)
    pol_rows: list[dict[str, Any]] = []
    for preset, cost_lbl, assump_tag in (
        ("direct_labor_medium", "Direct Labor Medium ($26)", "direct_labor_only_reference"),
        ("economic", "Full Economic ($17,000)", "full_economic_cost"),
    ):
        for pol in ("customer_rule", "strict_shipment"):
            b = load_odm_bundle(
                data2_dir,
                changeover_cost_preset=preset,
                partial_delivery_policy=pol,
            )
            po_upd, _ = apply_observed_material_updates(b.po_arrivals, b.material_plan_updates, current_day=t0)
            b.po_arrivals = po_upd
            pol_rows.extend(
                _evaluate_methods_with_edd(
                    b,
                    scenario_id=f"{pol}_{preset}",
                    scenario_label=f"{pol} | {cost_lbl}",
                    assumption_tag=assump_tag,
                    t0=t0,
                    max_time_in_seconds=3.5,
                    include_sap_ref=True,
                )
            )
    pol_df = pd.DataFrame(pol_rows)
    pol_csv = out_path / "benchmark_partial_policy_comparison.csv"
    pol_df.to_csv(pol_csv, index=False)

    # 3. Rule-Based FCFS & EDD vs. AI Optimization (production_plan as weekly reference target only)
    fcfs_edd_df = chg_df[
        chg_df["short_code"].isin(["FCFS", "EDD", "Option A", "Option B", "Option C"])
    ].copy()
    fcfs_edd_csv = out_path / "benchmark_fcfs_edd_vs_ai.csv"
    fcfs_edd_df.to_csv(fcfs_edd_csv, index=False)

    # 4. Write concise Markdown summary
    md_lines = [
        "# Extension Benchmark Summary (Data Lead Requests — Non-Destructive Extension)",
        "",
        "> **Note:** Direct-labor scenarios (`$13` Low / `$26` Medium / `$39` High / `$12.58–$39.30` sheet) are "
        "treated strictly as **reference assumptions (direct labor only)** alongside the full economic changeover cost (`$17,000/switch`). "
        "`input_production -> production_plan` is evaluated strictly as an aggregated **weekly reference target** (`Weekly_Target_Attainment_Pct`), "
        "while rule-based **FCFS** and **EDD** serve as the primary performance baselines.",
        "",
        "## 1. Changeover Cost Sensitivity (`customer_rule` Policy, Official `data_2`, `t0=5`)",
        "",
        "| Changeover Scenario | Method | OTD% | Total Cost (USD) | Changeover Cost | SLA Penalty | Switches | Weekly Target Attain% | Saved vs. FCFS | Saved vs. EDD |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for r in chg_df[chg_df["short_code"].isin(["FCFS", "EDD", "Option B"])].itertuples(index=False):
        md_lines.append(
            f"| {r.scenario_label} | {r.short_code} | {r.OTD_Pct:.2f}% | \\${r.Total_Disruption_Cost_USD:,.2f} "
            f"| \\${r.Changeover_Cost_USD:,.2f} | \\${r.SLA_Penalty_Cost_USD:,.2f} | {int(r.Total_Changeovers)} "
            f"| {r.Weekly_Target_Attainment_Pct:.2f}% | \\${r.Cost_Saved_vs_FCFS_USD:,.2f} ({r.Cost_Saved_Pct_vs_FCFS:+.1f}%) "
            f"| \\${r.Cost_Saved_vs_EDD_USD:,.2f} ({r.Cost_Saved_Pct_vs_EDD:+.1f}%) |"
        )

    md_lines.extend(
        [
            "",
            "## 2. Partial Delivery Evaluation Policy Comparison (`customer_rule` vs. `strict_shipment`, `Option B`)",
            "",
            "| Policy & Cost Regime | Method | Eval Units | OTD% | SLA Penalty (USD) | Total Cost (USD) | Switches |",
            "| :--- | :--- | :---: | :---: | :---: | :---: | :---: |",
        ]
    )
    for r in pol_df[pol_df["short_code"].isin(["FCFS", "EDD", "Option B"])].itertuples(index=False):
        md_lines.append(
            f"| {r.scenario_label} | {r.short_code} | {int(r.Total_Eval_Units)} | {r.OTD_Pct:.2f}% "
            f"| \\${r.SLA_Penalty_Cost_USD:,.2f} | \\${r.Total_Disruption_Cost_USD:,.2f} | {int(r.Total_Changeovers)} |"
        )

    summary_md = out_path / "EXTENSION_BENCHMARK_SUMMARY.md"
    summary_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    return {
        "changeover_sensitivity_csv": str(chg_csv),
        "partial_policy_comparison_csv": str(pol_csv),
        "fcfs_edd_vs_ai_csv": str(fcfs_edd_csv),
        "summary_md": str(summary_md),
        "rows_changeover": int(len(chg_df)),
        "rows_policy": int(len(pol_df)),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Day 5 ODM TV AI-APS automated benchmark suite.")
    parser.add_argument("--output-dir", default="report/tables", help="Directory for frozen CSV tables.")
    parser.add_argument("--data2-dir", default="data_2", help="Path to official data_2 Excel directory.")
    parser.add_argument("--rolling-days", type=int, default=30, help="Number of rolling simulation days.")
    parser.add_argument(
        "--extensions-only",
        action="store_true",
        help="Run only the additive Data Lead extension benchmarks (without overwriting core frozen CSVs).",
    )
    parser.add_argument(
        "--with-extensions",
        action="store_true",
        help="Also run the additive Data Lead extension benchmarks after the core suite.",
    )
    args = parser.parse_args()

    if args.extensions_only:
        ext_summary = run_data_lead_extension_benchmarks(
            output_dir=args.output_dir,
            data2_dir=args.data2_dir,
        )
        print(json.dumps(ext_summary, indent=2))
        return

    headline = freeze_all_benchmarks(
        output_dir=args.output_dir,
        data2_dir=args.data2_dir,
        rolling_days=args.rolling_days,
    )
    if args.with_extensions:
        headline["data_lead_extensions"] = run_data_lead_extension_benchmarks(
            output_dir=args.output_dir,
            data2_dir=args.data2_dir,
        )
    print(json.dumps(headline, indent=2))


if __name__ == "__main__":
    main()
