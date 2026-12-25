"""Layer 2: Risk-Aware Two-Stage CP-SAT Production Rescheduler.

Implements the exact mathematical model specified in ``docs/theory_v0.1.md``:
  - Two-stage production flow (SF -> FG) with inter-stage transfer_lag
  - Exact integer process yield scaling (100 * good <= yield_pct * start)
  - Shared-BOM raw material & lagged semi-finished inventory conservation
  - Daily line capacity with binary setup linking & changeover losses
  - High-penalty soft ODM epsilon-fairness with non-negative slack variables (s_c >= 0)
  - Schedule Stability (anti-nervousness) penalty relative to baseline schedule
  - Rolling-horizon dynamic rescheduling at day t0 (freezing [0, t0 - 1])
  - Generates 3 trade-off options: Option A, Option B, and Option C
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import pandas as pd
from ortools.sat.python import cp_model

from src.solver.data2_loader import (
    apply_v2_defaults_to_tables,
    is_data2_excel_dir,
    load_data2_excel_tables,
)


ArrivalMode = Literal["planned", "p50", "p80", "p90"]


@dataclass
class ODMDataBundle:
    """In-memory container for ODM TV planning tables (v0.1 CSV & v2.0 data_2 Excel)."""

    items: pd.DataFrame
    bom: pd.DataFrame
    lines: pd.DataFrame
    orders: pd.DataFrame
    po_arrivals: pd.DataFrame
    supplier_history: pd.DataFrame
    source_format: str = "csv_v1"
    planning_start_date: str | None = None
    horizon_days: int | None = None
    customers: pd.DataFrame | None = None
    shipments: pd.DataFrame | None = None
    line_calendar: pd.DataFrame | None = None
    production_plan: pd.DataFrame | None = None
    material_plan_updates: pd.DataFrame | None = None
    changeover_cost_table: pd.DataFrame | None = None
    cost_parameters: dict[str, str] = field(default_factory=dict)
    partial_delivery_policy: str = "strict_shipment"


def load_odm_bundle(
    data_dir: str | Path = "data/odm_tv_v1",
    *,
    context_path: str | Path | None = None,
    orders_path: str | Path | None = None,
    production_path: str | Path | None = None,
    materials_path: str | Path | None = None,
    economic_changeover_cost_usd: float | None = None,
    changeover_cost_preset: str | None = None,
    enforce_full_shipments: bool = True,
    partial_delivery_policy: str = "strict_shipment",
) -> ODMDataBundle:
    """Load ODM TV planning data from either ``data_2/*.xlsx`` or canonical CSV files.

    Automatically detects the 4-workbook ``data_2/`` Excel layout (including split stable
    ``input_context.xlsx`` + 3 daily/weekly operational workbooks) or falls back to the
    CSV layout (``items.csv``, ``bom.csv``, ``lines.csv``, ``orders.csv``, ``po_arrivals.csv``,
    and optional ``supplier_history.csv``), injecting safe v2.0 default columns whenever any
    v2.0 field is not yet present.
    """
    base = Path(data_dir)
    has_explicit_xlsx = any(
        p is not None for p in (context_path, orders_path, production_path, materials_path)
    )
    if has_explicit_xlsx or is_data2_excel_dir(base, context_path=context_path):
        payload = load_data2_excel_tables(
            base,
            context_path=context_path,
            orders_path=orders_path,
            production_path=production_path,
            materials_path=materials_path,
            economic_changeover_cost_usd=economic_changeover_cost_usd,
            changeover_cost_preset=changeover_cost_preset,
            enforce_full_shipments=enforce_full_shipments,
            partial_delivery_policy=partial_delivery_policy,
        )
        return ODMDataBundle(**payload)

    items_raw = pd.read_csv(base / "items.csv")
    bom_raw = pd.read_csv(base / "bom.csv")
    lines_raw = pd.read_csv(base / "lines.csv")
    orders_raw = pd.read_csv(base / "orders.csv")
    po_raw = pd.read_csv(base / "po_arrivals.csv")

    sup_hist_path = base / "supplier_history.csv"
    if sup_hist_path.is_file():
        supplier_history = pd.read_csv(sup_hist_path)
    else:
        supplier_history = pd.DataFrame(
            columns=[
                "po_id",
                "supplier_id",
                "shipping_mode",
                "distance_km",
                "port_congestion_idx",
                "scheduled_days",
                "actual_days",
                "delay_days",
            ]
        )

    is_v2_csv = (
        "testing_lead_days" in orders_raw.columns
        or "changeover_cost" in lines_raw.columns
        or "reported_delay_days" in po_raw.columns
    )
    items_df, bom_df, lines_df, orders_df, po_df = apply_v2_defaults_to_tables(
        items_raw, bom_raw, lines_raw, orders_raw, po_raw
    )
    if economic_changeover_cost_usd is not None and float(economic_changeover_cost_usd) > 0.0:
        lines_df["changeover_cost"] = round(float(economic_changeover_cost_usd), 2)
    return ODMDataBundle(
        items=items_df,
        bom=bom_df,
        lines=lines_df,
        orders=orders_df,
        po_arrivals=po_df,
        supplier_history=supplier_history,
        source_format="csv_v2" if is_v2_csv else "csv_v1",
        horizon_days=int(orders_df["due_day"].max()) + 1 if not orders_df.empty else 14,
    )


@dataclass(frozen=True)
class ScenarioWeights:
    """Hyperparameter & monetary cost multiplier profile defining a scheduling scenario."""

    name: str
    short_code: str
    arrival_mode: ArrivalMode
    w_short: int
    vip_multiplier: float
    w_unfill: int
    w_fair: int
    w_chg: int
    w_stab: int
    w_wip: int = 1
    late_cost_weight: float = 1.0
    chg_cost_weight: float = 1.0
    hold_cost_weight: float = 1.0
    fairness_penalty_usd: float = 40.0
    unfill_penalty_mult: float = 0.35
    stab_cost_usd_per_unit: float = 0.25
    allow_deadline_extensions: bool = True


SCENARIO_PRESETS: dict[str, ScenarioWeights] = {
    "Option A": ScenarioWeights(
        name="Option A (Strict Contract & VIP Protection)",
        short_code="Option A",
        arrival_mode="p90",
        w_short=120,
        vip_multiplier=2.5,
        w_unfill=25,
        w_fair=10,
        w_chg=12,
        w_stab=4,
        late_cost_weight=2.5,
        chg_cost_weight=0.5,
        hold_cost_weight=0.5,
        fairness_penalty_usd=15.0,
        unfill_penalty_mult=0.5,
        stab_cost_usd_per_unit=0.10,
        allow_deadline_extensions=False,
    ),
    "Option B": ScenarioWeights(
        name="Option B (Minimum Total Cost — Recommended)",
        short_code="Option B",
        arrival_mode="p80",
        w_short=80,
        vip_multiplier=1.15,
        w_unfill=30,
        w_fair=240,
        w_chg=18,
        w_stab=12,
        late_cost_weight=1.0,
        chg_cost_weight=1.0,
        hold_cost_weight=1.0,
        fairness_penalty_usd=250.0,
        unfill_penalty_mult=0.35,
        stab_cost_usd_per_unit=0.25,
        allow_deadline_extensions=True,
    ),
    "Option C": ScenarioWeights(
        name="Option C (Low-Changeover & Negotiation-Assisted)",
        short_code="Option C",
        arrival_mode="p80",
        w_short=60,
        vip_multiplier=1.0,
        w_unfill=25,
        w_fair=90,
        w_chg=70,
        w_stab=50,
        late_cost_weight=0.75,
        chg_cost_weight=2.5,
        hold_cost_weight=1.0,
        fairness_penalty_usd=20.0,
        unfill_penalty_mult=0.30,
        stab_cost_usd_per_unit=1.50,
        allow_deadline_extensions=True,
    ),
}


@dataclass
class ScheduleResult:
    """Standardized output of CP-SAT or heuristic scheduling engines."""

    scenario_name: str
    short_code: str
    status: str
    arrival_mode: ArrivalMode
    horizon_days: int
    t0: int
    schedule_df: pd.DataFrame
    effective_po_df: pd.DataFrame
    runtime_sec: float
    fairness_slacks: dict[str, int] = field(default_factory=dict)
    objective_value: float = 0.0
    lot_size: int = 1
    capacity_mode: str = "unit"
    order_ot_alloc: dict[str, int] = field(default_factory=dict)
    order_fill_alloc: dict[str, int] = field(default_factory=dict)
    shipment_ot_alloc: dict[str, int] = field(default_factory=dict)
    shipment_fill_alloc: dict[str, int] = field(default_factory=dict)


def compute_effective_due_series(orders_df: pd.DataFrame) -> pd.Series:
    """Compute effective assembly completion deadline ``D_eff = max(0, due - test - customs)``."""
    raw_due = (
        orders_df["etd_day"].astype(int)
        if "etd_day" in orders_df.columns
        else orders_df["due_day"].astype(int)
    )
    test_days = (
        orders_df["testing_lead_days"].fillna(0).astype(int)
        if "testing_lead_days" in orders_df.columns
        else pd.Series(0, index=orders_df.index, dtype=int)
    )
    customs_days = (
        orders_df["customs_lead_days"].fillna(0).astype(int)
        if "customs_lead_days" in orders_df.columns
        else pd.Series(0, index=orders_df.index, dtype=int)
    )
    return (raw_due - test_days - customs_days).clip(lower=0).astype(int)


def build_effective_shipments_table(bundle: ODMDataBundle) -> tuple[pd.DataFrame, bool]:
    """Return a canonical per-``shipment_id`` DataFrame synchronized with order overrides.

    When ``bundle.shipments`` is populated (official ``data_2`` 4-workbook layout or v2.1
    shipment datasets), synchronizes parent order overrides (``extension_days``,
    ``weight_multiplier``, ``strict_deadline_lock``, ``partial_allowed``) onto child shipments
    without double-applying shipment-specific extensions, and returns ``(ship_df, True)``.

    When ``bundle.shipments`` is absent (legacy v0.1/v2.0 CSV datasets), synthesizes a 1-to-1
    shipment view from ``bundle.orders`` and returns ``(ship_df, False)``.
    """
    orders_df = bundle.orders
    if bundle.shipments is not None and not bundle.shipments.empty:
        sh = bundle.shipments.copy()
        sh["shipment_id"] = sh["shipment_id"].astype(str).str.strip()
        sh["order_id"] = sh["order_id"].astype(str).str.strip()
        sh["ship_qty"] = sh["ship_qty"].astype(int)
        sh["qty"] = sh["ship_qty"]

        if "etd_day" not in sh.columns and "etd_day_idx" in sh.columns:
            sh["etd_day"] = sh["etd_day_idx"].astype(int)
        if "due_day" not in sh.columns:
            sh["due_day"] = sh["etd_day"].astype(int)
        if "ready_by_day" not in sh.columns and "ready_by_day_idx" in sh.columns:
            sh["ready_by_day"] = sh["ready_by_day_idx"].astype(int)

        if "extension_days" not in sh.columns:
            sh["extension_days"] = 0
        if "weight_multiplier" not in sh.columns:
            sh["weight_multiplier"] = 1.0
        if "strict_deadline_lock" not in sh.columns:
            sh["strict_deadline_lock"] = False

        if not orders_df.empty:
            ord_meta = orders_df.set_index("order_id")
            oids_s = sh["order_id"]

            for col, fallback in (
                ("customer_tier", "STD"),
                ("customer_segment", "MEDIUM"),
                ("testing_lead_days", 0),
                ("customs_lead_days", 0),
                ("priority_weight", 5),
                ("late_penalty_per_unit", 2.0),
                ("min_fill_rate", 0.9),
                ("is_deadline_negotiable", True),
                ("max_extension_days", 3),
            ):
                mapped = oids_s.map(ord_meta[col]) if col in ord_meta.columns else pd.Series(fallback, index=sh.index)
                if col not in sh.columns:
                    sh[col] = mapped.fillna(fallback)
                else:
                    sh[col] = sh[col].where(sh[col].notna(), mapped.fillna(fallback))

            if "penalty_usd_unit_day" in ord_meta.columns:
                mapped_pen = oids_s.map(ord_meta["penalty_usd_unit_day"])
                if "penalty_usd_unit_day" not in sh.columns:
                    sh["penalty_usd_unit_day"] = mapped_pen
                else:
                    sh["penalty_usd_unit_day"] = sh["penalty_usd_unit_day"].where(
                        sh["penalty_usd_unit_day"].notna(), mapped_pen
                    )

            # Propagate order-level negotiation overrides onto child shipments without double-applying
            if "extension_days" in ord_meta.columns:
                ord_ext_s = oids_s.map(ord_meta["extension_days"]).fillna(0).astype(int)
                ship_ext_s = sh["extension_days"].fillna(0).astype(int)
                apply_mask = (ship_ext_s == 0) & (ord_ext_s != 0)
                if apply_mask.any():
                    delta_s = ord_ext_s.where(apply_mask, 0)
                    sh["etd_day"] = (sh["etd_day"].astype(int) + delta_s).clip(lower=0)
                    sh["due_day"] = (sh["due_day"].astype(int) + delta_s).clip(lower=0)
                    if "ready_by_day" in sh.columns:
                        sh["ready_by_day"] = (sh["ready_by_day"].astype(int) + delta_s).clip(lower=0)
                    sh["extension_days"] = ship_ext_s.where(~apply_mask, ord_ext_s)

            if "weight_multiplier" in ord_meta.columns:
                ord_wm_s = oids_s.map(ord_meta["weight_multiplier"]).fillna(1.0).astype(float)
                ship_wm_s = sh["weight_multiplier"].fillna(1.0).astype(float)
                wm_mask = (ship_wm_s == 1.0) & (ord_wm_s != 1.0)
                if wm_mask.any():
                    sh["weight_multiplier"] = ship_wm_s.where(~wm_mask, ord_wm_s)
                    if "priority_weight" in ord_meta.columns:
                        ord_pw_s = oids_s.map(ord_meta["priority_weight"]).fillna(5).astype(int)
                        sh["priority_weight"] = sh["priority_weight"].astype(int).where(~wm_mask, ord_pw_s)

            if "strict_deadline_lock" in ord_meta.columns:
                ord_lk_s = oids_s.map(ord_meta["strict_deadline_lock"]).fillna(False).astype(bool)
                if ord_lk_s.any():
                    sh["strict_deadline_lock"] = sh["strict_deadline_lock"].astype(bool) | ord_lk_s
                    sh["is_deadline_negotiable"] = sh["is_deadline_negotiable"].astype(bool) & (~ord_lk_s)

            if "partial_allowed" not in sh.columns:
                if "partial_allowed" in ord_meta.columns:
                    sh["partial_allowed"] = oids_s.map(ord_meta["partial_allowed"]).fillna(False).astype(bool)
                else:
                    sh["partial_allowed"] = False

        if "partial_allowed" not in sh.columns:
            sh["partial_allowed"] = False
        else:
            sh["partial_allowed"] = sh["partial_allowed"].astype(bool)

        if "ready_by_day" in sh.columns:
            sh["eff_due_day"] = sh["ready_by_day"].astype(int).clip(lower=0)
        else:
            sh["eff_due_day"] = compute_effective_due_series(sh)

        # Customer-rule extension:
        # - partial_allowed == 1 (True): keep each shipment_id independently (evaluation_unit="shipment_id")
        # - partial_allowed == 0 (False): collapse to 1 all-or-nothing evaluation unit per order_id
        if getattr(bundle, "partial_delivery_policy", "strict_shipment") == "customer_rule":
            part_mask = sh["partial_allowed"].astype(bool)
            part_rows = sh[part_mask].copy()
            part_rows["evaluation_unit"] = "shipment_id"

            strict_sh = sh[~part_mask]
            strict_order_rows: list[dict[str, Any]] = []
            if not strict_sh.empty:
                ord_meta_strict = orders_df.set_index("order_id") if not orders_df.empty else pd.DataFrame()
                for oid_s, grp_s in strict_sh.groupby("order_id", sort=True):
                    oid_str = str(oid_s)
                    first_r = grp_s.iloc[0]
                    if not ord_meta_strict.empty and oid_str in ord_meta_strict.index:
                        om = ord_meta_strict.loc[oid_str]
                        tot_q = int(om["qty"])
                        etd_v = int(om.get("etd_day", om["due_day"]))
                        rdy_v = int(om.get("ready_by_day", max(0, etd_v - int(om.get("testing_lead_days", 0)) - int(om.get("customs_lead_days", 0)))))
                        ext_v = int(om.get("extension_days", 0))
                        wm_v = float(om.get("weight_multiplier", 1.0))
                        pw_v = int(om.get("priority_weight", first_r["priority_weight"]))
                        lk_v = bool(om.get("strict_deadline_lock", False))
                    else:
                        tot_q = int(grp_s["ship_qty"].sum())
                        etd_v = int(grp_s["etd_day"].max())
                        rdy_v = int(grp_s["ready_by_day"].max()) if "ready_by_day" in grp_s.columns else int(grp_s["eff_due_day"].max())
                        ext_v = int(grp_s["extension_days"].max())
                        wm_v = float(grp_s["weight_multiplier"].max())
                        pw_v = int(grp_s["priority_weight"].max())
                        lk_v = bool(grp_s["strict_deadline_lock"].any())

                    row_o = first_r.to_dict()
                    row_o.update(
                        {
                            "shipment_id": oid_str,
                            "order_id": oid_str,
                            "ship_qty": tot_q,
                            "qty": tot_q,
                            "due_day": etd_v,
                            "etd_day": etd_v,
                            "ready_by_day": rdy_v,
                            "eff_due_day": max(0, rdy_v),
                            "partial_allowed": False,
                            "evaluation_unit": "order_id",
                            "extension_days": ext_v,
                            "weight_multiplier": wm_v,
                            "priority_weight": pw_v,
                            "strict_deadline_lock": lk_v,
                        }
                    )
                    strict_order_rows.append(row_o)

            parts_list = []
            if not part_rows.empty:
                parts_list.append(part_rows)
            if strict_order_rows:
                parts_list.append(pd.DataFrame(strict_order_rows))
            combined = (
                pd.concat(parts_list, ignore_index=True)
                .sort_values(["eff_due_day", "etd_day", "shipment_id"])
                .reset_index(drop=True)
                if parts_list
                else sh.iloc[0:0].copy()
            )
            return combined, True

        sh["evaluation_unit"] = "shipment_id"
        return sh.reset_index(drop=True), True

    # Synthesize 1-to-1 shipment table from orders_df for backward-compatible CSV datasets
    sh_rows: list[dict[str, Any]] = []
    eff_series = compute_effective_due_series(orders_df) if not orders_df.empty else pd.Series(dtype=int)
    for idx_o, r_o in orders_df.iterrows():
        oid = str(r_o["order_id"])
        raw_due = int(r_o["etd_day"]) if "etd_day" in orders_df.columns else int(r_o["due_day"])
        eff_d = int(eff_series.loc[idx_o])
        qty_o = int(r_o["qty"])
        row_dict: dict[str, Any] = {
            "shipment_id": oid,
            "order_id": oid,
            "customer_id": str(r_o["customer_id"]),
            "customer_tier": str(r_o.get("customer_tier", "STD")),
            "customer_segment": str(r_o.get("customer_segment", "MEDIUM")),
            "fg_id": str(r_o["fg_id"]),
            "ship_qty": qty_o,
            "qty": qty_o,
            "due_day": raw_due,
            "etd_day": raw_due,
            "ready_by_day": eff_d,
            "eff_due_day": eff_d,
            "testing_lead_days": int(r_o.get("testing_lead_days", 0)),
            "customs_lead_days": int(r_o.get("customs_lead_days", 0)),
            "priority_weight": int(r_o.get("priority_weight", 5)),
            "late_penalty_per_unit": float(r_o.get("late_penalty_per_unit", 2.0)),
            "min_fill_rate": float(r_o.get("min_fill_rate", 0.9)),
            "partial_allowed": bool(r_o.get("partial_allowed", True)),
            "is_deadline_negotiable": bool(r_o.get("is_deadline_negotiable", True)),
            "max_extension_days": int(r_o.get("max_extension_days", 3)),
            "weight_multiplier": float(r_o.get("weight_multiplier", 1.0)),
            "strict_deadline_lock": bool(r_o.get("strict_deadline_lock", False)),
            "extension_days": int(r_o.get("extension_days", 0)),
        }
        if "penalty_usd_unit_day" in orders_df.columns and pd.notna(r_o.get("penalty_usd_unit_day")):
            row_dict["penalty_usd_unit_day"] = float(r_o["penalty_usd_unit_day"])
        sh_rows.append(row_dict)

    return pd.DataFrame(sh_rows), False


def build_time_capacity_lookup(
    bundle: ODMDataBundle,
    horizon_days: int,
) -> tuple[bool, dict[tuple[str, int], int], dict[str, int], dict[str, int]]:
    """Determine whether seconds-based ``line_calendar`` capacity applies and build fast lookups.

    Returns ``(use_time_cap, avail_sec[(line_id, day)], sec_per_unit[item_id], chg_sec[line_id])``.
    """
    if bundle.line_calendar is None or bundle.line_calendar.empty:
        return False, {}, {}, {}
    if "sec_per_unit" not in bundle.items.columns:
        return False, {}, {}, {}

    prod_mask = bundle.items["type"].isin(["SF", "FG"])
    prod_items_df = bundle.items[prod_mask]
    if prod_items_df.empty or (prod_items_df["sec_per_unit"].fillna(0).astype(int) <= 0).any():
        return False, {}, {}, {}

    sec_per_unit = {
        str(r.item_id): int(r.sec_per_unit)
        for r in prod_items_df.itertuples(index=False)
    }
    chg_sec = {
        str(r.line_id): int(getattr(r, "changeover_min", 40)) * 60
        for r in bundle.lines.itertuples(index=False)
    }

    cal = bundle.line_calendar
    avail_sec: dict[tuple[str, int], int] = {}
    nonzero_by_line: dict[str, list[int]] = {}
    for r in cal.itertuples(index=False):
        lid = str(r.line_id)
        d_idx = int(r.day_idx)
        sec_val = max(0, int(r.available_sec))
        if 0 <= d_idx < horizon_days:
            avail_sec[lid, d_idx] = sec_val
        if sec_val > 0:
            nonzero_by_line.setdefault(lid, []).append(sec_val)

    # Fill any days beyond calendar range (e.g., after deadline extensions) with typical workday capacity
    for r in bundle.lines.itertuples(index=False):
        lid = str(r.line_id)
        typical = (
            int(sorted(nonzero_by_line[lid])[len(nonzero_by_line[lid]) // 2])
            if lid in nonzero_by_line
            else int(getattr(r, "shifts", 1)) * 28800
        )
        for d in range(horizon_days):
            if (lid, d) not in avail_sec:
                # Preserve 6-day workweek cadence for extended days
                avail_sec[lid, d] = 0 if (d % 7 == 0) else typical

    return True, avail_sec, sec_per_unit, chg_sec


def select_auto_lot_size(
    bundle: ODMDataBundle,
    lot_size: int | None = None,
    horizon_days: int | None = None,
) -> int:
    """Select integer production lot quantization ``L`` based on total order volume & line capacity.

    - Small test sets (``total_qty < 20,000``): ``L = 1`` (exact unit-level optimization).
    - Medium-large sets (``20,000 <= total_qty < 80,000``): target ``L = 50``.
    - Factory scale (``total_qty >= 80,000``, e.g., >100k TVs/month): target ``L = 100``.
    Automatically clamps ``L`` so even the smallest single-shift FG line can run at least 2 lots/day.
    """
    if lot_size is not None:
        return max(1, int(lot_size))
    if bundle.orders.empty:
        return 1

    total_qty = int(bundle.orders["qty"].sum())
    H = int(horizon_days) if horizon_days is not None else int(bundle.horizon_days or 30)
    monthly_qty = total_qty * (30.0 / max(1, H))
    if monthly_qty < 20_000:
        return 1

    target = 100 if monthly_qty >= 80_000 else 50

    # Compute minimum active-day FG line unit capacity so quantization loss stays < 10%
    use_time_cap, avail_sec, sec_per_unit, _ = build_time_capacity_lookup(bundle, H)
    fg_lines = [str(l) for l in bundle.lines[bundle.lines["stage"] == "FG"]["line_id"].tolist()]
    fg_items = [str(i) for i in bundle.items[bundle.items["type"] == "FG"]["item_id"].tolist()]

    min_fg_line_cap = 10**9
    if use_time_cap and fg_lines and fg_items:
        max_fg_sec = max(sec_per_unit[i] for i in fg_items)
        for lid in fg_lines:
            pos_secs = [avail_sec[lid, d] for d in range(H) if avail_sec.get((lid, d), 0) > 0]
            if pos_secs:
                min_fg_line_cap = min(min_fg_line_cap, min(pos_secs) // max_fg_sec)
    elif fg_lines:
        min_fg_line_cap = int(bundle.lines[bundle.lines["stage"] == "FG"]["capacity_per_day"].min())

    if min_fg_line_cap >= 10**9:
        return target

    max_safe = max(1, min_fg_line_cap // 10)
    if target <= max_safe:
        return target

    for cand in (100, 50, 25, 20, 10, 5, 1):
        if cand <= max_safe:
            return cand
    return 1


def compute_effective_po_arrivals(
    po_df: pd.DataFrame,
    arrival_mode: ArrivalMode = "p80",
    t0: int = 0,
    disruption_delays: dict[str, int] | None = None,
    use_ml_risk_buffer: bool = True,
) -> pd.DataFrame:
    """Compute effective PO arrival days at rescheduling epoch ``t0``.

    Priority rules for upstream material arrivals:
      1. Exogenous daily updates from Purchasing/Logistics (``reported_delay_days`` /
         ``delay_reason``) are ingested natively as exact confirmed delays without
         double-counting uncertain ML quantile buffers.
      2. When no exogenous update is reported for a PO, optional ML quantile buffers
         (``P50/P80/P90`` via ``delay_predictor.py``) apply if ``use_ml_risk_buffer=True``
         and ``arrival_mode != "planned"``.
      3. Interactive planner overrides (``disruption_delays``) apply additively.
    """
    disruption_delays = disruption_delays or {}
    df = po_df.copy()

    delay_col_map = {
        "planned": None,
        "p50": "ceil_delay_p50",
        "p80": "ceil_delay_p80",
        "p90": "ceil_delay_p90",
    }
    delay_col = delay_col_map[arrival_mode] if use_ml_risk_buffer else None

    eff_days: list[int] = []
    applied_shocks: list[int] = []
    quantile_offsets: list[int] = []
    reported_offsets: list[int] = []
    delay_reasons: list[str] = []
    delay_sources: list[str] = []

    has_reported_delay = "reported_delay_days" in df.columns
    has_delay_reason = "delay_reason" in df.columns

    for row in df.itertuples(index=False):
        planned_day = int(row.planned_arrival_day)
        po_id = str(row.po_id)
        shock = int(disruption_delays.get(po_id, 0))
        reported = int(getattr(row, "reported_delay_days", 0)) if has_reported_delay else 0
        raw_reason = getattr(row, "delay_reason", "None") if has_delay_reason else "None"
        reason_str = "None" if pd.isna(raw_reason) or not str(raw_reason).strip() else str(raw_reason).strip()
        has_exogenous_update = (reported != 0) or (reason_str.lower() != "none")

        raw_q = int(getattr(row, delay_col, 0)) if (delay_col and hasattr(row, delay_col)) else 0
        # Avoid double-counting ML risk buffer when Purchasing/Logistics already confirmed exact ETA
        q_offset = 0 if has_exogenous_update else raw_q

        if planned_day < t0 and shock == 0 and not has_exogenous_update:
            # Already received into ERP MM inventory prior to rescheduling day t0
            eff_day = planned_day
        else:
            raw_eff = planned_day + reported + q_offset + shock
            eff_day = raw_eff if (has_exogenous_update and shock == 0 and raw_eff < t0) else max(t0, raw_eff)

        if shock != 0:
            src = "planner_override"
        elif has_exogenous_update:
            src = "exogenous_update"
        elif q_offset > 0:
            src = "ml_quantile_buffer"
        else:
            src = "on_schedule"

        eff_days.append(eff_day)
        applied_shocks.append(shock)
        quantile_offsets.append(q_offset)
        reported_offsets.append(reported)
        delay_reasons.append(reason_str)
        delay_sources.append(src)

    df["reported_delay_days"] = reported_offsets
    df["delay_reason"] = delay_reasons
    df["quantile_delay_days"] = quantile_offsets
    df["shock_delay_days"] = applied_shocks
    df["delay_source"] = delay_sources
    df["effective_arrival_day"] = eff_days
    return df


def build_item_disruption_map(
    po_df: pd.DataFrame,
    target_item_id: str,
    extra_delay_days: int,
    t0: int = 0,
    first_unarrived_only: bool = False,
) -> dict[str, int]:
    """Create a PO delay dictionary targeting inbound POs of ``target_item_id`` at/after ``t0``."""
    if extra_delay_days <= 0:
        return {}
    candidates = po_df[
        (po_df["item_id"] == target_item_id) & (po_df["planned_arrival_day"] >= t0)
    ].sort_values("planned_arrival_day")
    if candidates.empty:
        candidates = po_df[po_df["item_id"] == target_item_id].sort_values("planned_arrival_day")
    if first_unarrived_only and not candidates.empty:
        candidates = candidates.iloc[[0]]
    return {str(po_id): int(extra_delay_days) for po_id in candidates["po_id"].tolist()}


def _extract_baseline_lookup(
    baseline_schedule_df: pd.DataFrame | None,
) -> dict[tuple[str, str, int], int]:
    """Convert a schedule DataFrame into a fast (item_id, line_id, day) -> start_qty lookup."""
    if baseline_schedule_df is None or baseline_schedule_df.empty:
        return {}
    lookup: dict[tuple[str, str, int], int] = {}
    for row in baseline_schedule_df.itertuples(index=False):
        key = (str(row.item_id), str(row.line_id), int(row.day))
        lookup[key] = lookup.get(key, 0) + int(row.start_qty)
    return lookup


def _is_frozen_window_material_feasible(
    bundle: ODMDataBundle,
    eff_po_df: pd.DataFrame,
    base_lookup: dict[tuple[str, str, int], int],
    t0: int,
) -> bool:
    """Verify whether locking [0, t0 - 1] verbatim satisfies updated pre-t0 material arrivals."""
    if t0 <= 0 or not base_lookup:
        return True

    info = bundle.items.set_index("item_id")
    typ = info["type"].to_dict()
    oh = info["on_hand"].fillna(0).astype(int).to_dict()
    yld = info["yield_pct"].fillna(100).astype(int).to_dict()
    lag = info["transfer_lag"].fillna(0).astype(int).to_dict()
    lines_by_stage = bundle.lines.groupby("stage")["line_id"].apply(list).to_dict()

    def base_start(item_id: str, day: int) -> int:
        return sum(base_lookup.get((item_id, lid, day), 0) for lid in lines_by_stage.get(typ[item_id], []))

    def base_good(item_id: str, day: int) -> int:
        return (yld[item_id] * base_start(item_id, day)) // 100

    for child_id in bundle.bom["child_id"].unique():
        parents = bundle.bom[bundle.bom["child_id"] == child_id]
        for d in range(t0):
            used = sum(
                int(r.qty_per) * base_start(str(r.parent_id), tau)
                for tau in range(d + 1)
                for r in parents.itertuples(index=False)
            )
            arrived = int(
                eff_po_df[
                    (eff_po_df["item_id"] == child_id) & (eff_po_df["effective_arrival_day"] <= d)
                ]["qty"].sum()
            )
            supply = oh.get(child_id, 0) + arrived
            if typ[child_id] == "SF":
                upto = d - lag.get(child_id, 0)
                if upto >= 0:
                    supply += sum(base_good(child_id, tau) for tau in range(upto + 1))
            if used > supply:
                return False
    return True


def solve_cpsat_schedule(
    bundle: ODMDataBundle,
    po_predictions: pd.DataFrame | None = None,
    weights: ScenarioWeights = SCENARIO_PRESETS["Option B"],
    t0: int = 0,
    horizon_days: int | None = None,
    baseline_schedule_df: pd.DataFrame | None = None,
    disruption_delays: dict[str, int] | None = None,
    max_time_in_seconds: float = 12.0,
    num_workers: int = 8,
    warm_start_schedule_df: pd.DataFrame | None = None,
    lot_size: int | None = None,
    relative_gap_limit: float = 0.01,
    use_ml_risk_buffer: bool = True,
) -> ScheduleResult:
    """Solve the Risk-Aware Two-Stage CP-SAT rescheduling problem.

    Supports:
      - Automatic integer lot-scaling (``L = lot_size``) with strict floor/ceiling BOM &
        capacity conservation so high-volume (>100k TVs/month) datasets solve in ``< 4s``.
      - Exact seconds-based ``line_calendar`` capacity (honoring 0-sec off-days) when present,
        or backward-compatible unit-based ``capacity_per_day`` otherwise.
      - Pre-delivery client QC testing & customs buffers via ``effective_assembly_due_day``.
    """
    start_wall = time.perf_counter()

    max_time_in_seconds = min(float(max_time_in_seconds), 15.0)
    orders_df = bundle.orders.copy()
    items_df = bundle.items
    bom_df = bundle.bom
    lines_df = bundle.lines
    raw_po_df = po_predictions if po_predictions is not None else bundle.po_arrivals

    orders_df["eff_due_day"] = compute_effective_due_series(orders_df)
    ship_df, _ = build_effective_shipments_table(bundle)
    max_order_day = 13
    if not orders_df.empty:
        max_order_day = max(int(orders_df["due_day"].max()), int(orders_df["eff_due_day"].max()))
    if not ship_df.empty:
        max_order_day = max(
            max_order_day,
            int(ship_df["etd_day"].max()),
            int(ship_df["eff_due_day"].max()),
        )
    H = int(horizon_days) if horizon_days is not None else max_order_day + 1
    H = max(H, max_order_day + 1)
    days = range(H)

    eff_po_df = compute_effective_po_arrivals(
        po_df=raw_po_df,
        arrival_mode=weights.arrival_mode,
        t0=t0,
        disruption_delays=disruption_delays,
        use_ml_risk_buffer=use_ml_risk_buffer,
    )

    info = items_df.set_index("item_id")
    typ = info["type"].to_dict()
    oh = info["on_hand"].fillna(0).astype(int).to_dict()
    yld = info["yield_pct"].fillna(100).astype(int).to_dict()
    lag = info["transfer_lag"].fillna(0).astype(int).to_dict()

    cap = dict(zip(lines_df["line_id"], lines_df["capacity_per_day"].astype(int)))
    chg_loss = dict(zip(lines_df["line_id"], lines_df["changeover_loss_units"].astype(int)))
    line_stage = dict(zip(lines_df["line_id"], lines_df["stage"].astype(str)))

    use_time_cap, avail_sec, sec_per_unit, chg_sec = build_time_capacity_lookup(bundle, H)
    capacity_mode = "seconds" if use_time_cap else "unit"

    prod_items = [str(i) for i in info.index if typ[i] in ("SF", "FG")]
    fg_items = [str(i) for i in info.index if typ[i] == "FG"]
    all_lines = [str(l) for l in lines_df["line_id"].tolist()]

    base_lookup = _extract_baseline_lookup(baseline_schedule_df)
    strict_freeze = _is_frozen_window_material_feasible(bundle, eff_po_df, base_lookup, t0)

    L = select_auto_lot_size(bundle, lot_size=lot_size, horizon_days=H)
    # Preserve exact frozen window [0, t0 - 1] if baseline starts aren't quantized to L
    if L > 1 and t0 > 0 and base_lookup:
        if any(d < t0 and (val % L != 0) for (_, _, d), val in base_lookup.items()):
            L = 1

    model = cp_model.CpModel()

    # Decision variables x_lot[i, l, d] (integer lots of size L) and setup binary y[i, l, d]
    x_lot: dict[tuple[str, str, int], cp_model.IntVar] = {}
    y: dict[tuple[str, str, int], cp_model.IntVar] = {}
    max_lots_ub: dict[tuple[str, str, int], int] = {}

    for i in prod_items:
        for l in all_lines:
            if line_stage[l] == typ[i]:
                for d in days:
                    if use_time_cap:
                        day_sec = avail_sec.get((l, d), 0)
                        ub_lots = day_sec // (sec_per_unit[i] * L) if day_sec > 0 else 0
                    else:
                        ub_lots = cap[l] // L

                    if ub_lots <= 0:
                        # Off-day / zero capacity: skip creating active decision variables
                        continue

                    max_lots_ub[i, l, d] = ub_lots
                    x_lot[i, l, d] = model.NewIntVar(0, ub_lots, f"x_{i}_{l}_{d}")
                    y[i, l, d] = model.NewBoolVar(f"y_{i}_{l}_{d}")
                    # Tight binary setup linking: y = 1 <=> x_lot >= 1
                    model.Add(x_lot[i, l, d] <= ub_lots * y[i, l, d])
                    model.Add(x_lot[i, l, d] >= y[i, l, d])

    # (C1) Frozen execution window [0, t0 - 1]
    frozen_shortfall_terms: list[cp_model.LinearExpr] = []
    if t0 > 0 and base_lookup:
        for (i, l, d), x_var in x_lot.items():
            if d < t0:
                b_lots = base_lookup.get((i, l, d), 0) // L
                b_lots = min(b_lots, max_lots_ub[i, l, d])
                if strict_freeze:
                    model.Add(x_var == b_lots)
                else:
                    # Retroactive shock fallback: never exceed baseline and preserve maximum possible starts
                    model.Add(x_var <= b_lots)
                    frozen_shortfall_terms.append(L * (b_lots - x_var))

    def daily_starts_lots(item_id: str, day: int) -> cp_model.LinearExpr | int:
        vars_d = [x_lot[item_id, l, day] for l in all_lines if (item_id, l, day) in x_lot]
        return sum(vars_d) if vars_d else 0

    # (C2) Exact integer process yield loss in units: 100 * g[i, d] <= yield_pct[i] * L * starts_lots(i, d)
    # Keeping g[i, d] in exact units eliminates floor-truncation loss when L > 1 while x_lot stays quantized
    g_u: dict[tuple[str, int], cp_model.IntVar] = {}
    cum_s_lot: dict[tuple[str, int], cp_model.IntVar] = {}
    cum_g_u: dict[tuple[str, int], cp_model.IntVar] = {}

    for i in prod_items:
        daily_ub_lots = [
            sum(max_lots_ub.get((i, l, d), 0) for l in all_lines if line_stage[l] == typ[i])
            for d in days
        ]
        cum_s_ub = max(1, sum(daily_ub_lots))
        cum_g_ub = max(1, cum_s_ub * L)
        for d in days:
            d_ub_lots = daily_ub_lots[d]
            d_starts = daily_starts_lots(i, d)
            g_u[i, d] = model.NewIntVar(0, d_ub_lots * L, f"g_{i}_{d}")
            if d_ub_lots == 0:
                model.Add(g_u[i, d] == 0)
            else:
                model.Add(100 * g_u[i, d] <= (yld[i] * L) * d_starts)

            cum_s_lot[i, d] = model.NewIntVar(0, cum_s_ub, f"cs_{i}_{d}")
            cum_g_u[i, d] = model.NewIntVar(0, cum_g_ub, f"cg_{i}_{d}")
            if d == 0:
                model.Add(cum_s_lot[i, d] == d_starts)
                model.Add(cum_g_u[i, d] == g_u[i, d])
            else:
                model.Add(cum_s_lot[i, d] == cum_s_lot[i, d - 1] + d_starts)
                model.Add(cum_g_u[i, d] == cum_g_u[i, d - 1] + g_u[i, d])

    # (C3) Daily line capacity (seconds-based line_calendar or unit-based) & pure-linear setup-state changeovers
    c_intra: dict[tuple[str, int], cp_model.IntVar] = {}
    c_inter: dict[tuple[str, str, int], cp_model.IntVar] = {}
    line_active: dict[tuple[str, int], cp_model.IntVar] = {}
    has_run: dict[tuple[str, int], cp_model.IntVar] = {}
    setup_state: dict[tuple[str, str, int], cp_model.IntVar] = {}
    workdays_by_line: dict[str, list[int]] = {}

    for l in all_lines:
        stage_items = [i for i in prod_items if line_stage[l] == typ[i]]
        workdays_l: list[int] = []
        for d in days:
            active_items_d = [i for i in stage_items if (i, l, d) in x_lot]
            if not active_items_d:
                continue

            workdays_l.append(d)
            c_intra[l, d] = model.NewIntVar(
                0, max(0, len(active_items_d) - 1), f"c_intra_{l}_{d}"
            )
            model.Add(c_intra[l, d] >= sum(y[i, l, d] for i in active_items_d) - 1)

            if use_time_cap:
                day_sec = avail_sec[l, d]
                model.Add(
                    sum((sec_per_unit[i] * L) * x_lot[i, l, d] for i in active_items_d)
                    + chg_sec[l] * c_intra[l, d]
                    <= day_sec
                )
            else:
                model.Add(
                    L * sum(x_lot[i, l, d] for i in active_items_d)
                    + chg_loss[l] * c_intra[l, d]
                    <= cap[l]
                )

            l_act = model.NewBoolVar(f"l_act_{l}_{d}")
            for i in active_items_d:
                model.Add(l_act >= y[i, l, d])
            model.Add(l_act <= sum(y[i, l, d] for i in active_items_d))
            line_active[l, d] = l_act

            if len(workdays_l) == 1:
                has_run[l, d] = l_act
                for i in stage_items:
                    if (i, l, d) in y:
                        setup_state[i, l, d] = y[i, l, d]
                    else:
                        z_var = model.NewBoolVar(f"st0_{i}_{l}_{d}")
                        model.Add(z_var == 0)
                        setup_state[i, l, d] = z_var
            else:
                prev_d = workdays_l[-2]
                hr_var = model.NewBoolVar(f"hrun_{l}_{d}")
                model.Add(hr_var >= has_run[l, prev_d])
                model.Add(hr_var >= l_act)
                has_run[l, d] = hr_var

                for i in stage_items:
                    prev_st = setup_state[i, l, prev_d]
                    curr_y = y.get((i, l, d))
                    st_var = model.NewBoolVar(f"st_{i}_{l}_{d}")
                    # Pure linear upper bounds (sufficient & exact under c_inter minimization):
                    # active day (l_act=1) => st_var <= curr_y; idle day (l_act=0) => st_var <= prev_st
                    if curr_y is not None:
                        model.Add(st_var <= curr_y + (1 - l_act))
                    else:
                        model.Add(st_var <= 1 - l_act)
                    model.Add(st_var <= prev_st + l_act)
                    setup_state[i, l, d] = st_var

                    if curr_y is not None:
                        c_inter[i, l, d] = model.NewBoolVar(f"c_inter_{i}_{l}_{d}")
                        model.Add(c_inter[i, l, d] >= curr_y - prev_st - (1 - has_run[l, prev_d]))

        workdays_by_line[l] = workdays_l

    # Precompute exogenous supply Sup[k, d] in O(H) per item (in exact units)
    exo_supply: dict[str, list[int]] = {}
    for item_id in info.index:
        k = str(item_id)
        base_oh = oh.get(k, 0)
        k_pos = eff_po_df[eff_po_df["item_id"] == k]
        arrivals_by_day = [0] * H
        pre_start_qty = 0
        for r_po in k_pos.itertuples(index=False):
            arr_d = int(r_po.effective_arrival_day)
            q_po = int(r_po.qty)
            if arr_d <= 0:
                pre_start_qty += q_po
            elif arr_d < H:
                arrivals_by_day[arr_d] += q_po
        running = base_oh + pre_start_qty
        sup_list: list[int] = []
        for d in range(H):
            if d > 0:
                running += arrivals_by_day[d]
            sup_list.append(running)
        exo_supply[k] = sup_list

    def cum_good_units(item_id: str, upto_day: int) -> cp_model.IntVar | int:
        if upto_day < 0:
            return 0
        clipped = min(upto_day, H - 1)
        return cum_g_u[item_id, clipped]

    # (C4) Shared-BOM raw material & lagged SF -> FG inventory conservation (O(H) sparse, exact in units)
    for child_id in bom_df["child_id"].unique():
        child_id = str(child_id)
        parents = [
            (str(r.parent_id), int(r.qty_per))
            for r in bom_df[bom_df["child_id"] == child_id].itertuples(index=False)
        ]
        sup_series = exo_supply.get(child_id, [oh.get(child_id, 0)] * H)
        for d in days:
            cum_consumed = L * sum(q_per * cum_s_lot[p_id, d] for p_id, q_per in parents)
            sup = sup_series[d]
            if typ[child_id] == "SF":
                model.Add(cum_consumed <= sup + cum_good_units(child_id, d - lag[child_id]))
            else:
                model.Add(cum_consumed <= sup)

    # (C5) EDF cumulative shipment fulfillment per shipment_id (with binary all-or-nothing when partial_allowed == 0)
    ot_ship_expr: dict[str, cp_model.LinearExpr | cp_model.IntVar] = {}
    fill_ship_expr: dict[str, cp_model.LinearExpr | cp_model.IntVar] = {}
    z_ot_ship: dict[str, cp_model.IntVar] = {}
    z_fl_ship: dict[str, cp_model.IntVar] = {}
    ot_ship_var: dict[str, cp_model.IntVar] = {}
    fill_ship_var: dict[str, cp_model.IntVar] = {}
    ship_qty_map: dict[str, int] = {}
    ship_order_map: dict[str, str] = {}

    for r_sh in ship_df.itertuples(index=False):
        sid = str(r_sh.shipment_id)
        oid = str(r_sh.order_id)
        qty_s = int(r_sh.ship_qty)
        is_partial = bool(getattr(r_sh, "partial_allowed", True))
        ship_qty_map[sid] = qty_s
        ship_order_map[sid] = oid

        if not is_partial:
            # Strict full-shipment rule (partial_allowed = 0): ot_s in {0, ship_qty}
            z_ot = model.NewBoolVar(f"z_ot_{sid}")
            z_fl = model.NewBoolVar(f"z_fl_{sid}")
            model.Add(z_ot <= z_fl)
            z_ot_ship[sid] = z_ot
            z_fl_ship[sid] = z_fl
            ot_ship_expr[sid] = qty_s * z_ot
            fill_ship_expr[sid] = qty_s * z_fl
        else:
            ot_v = model.NewIntVar(0, qty_s, f"ot_{sid}")
            fl_v = model.NewIntVar(0, qty_s, f"fill_{sid}")
            model.Add(ot_v <= fl_v)
            ot_ship_var[sid] = ot_v
            fill_ship_var[sid] = fl_v
            ot_ship_expr[sid] = ot_v
            fill_ship_expr[sid] = fl_v

    for f in fg_items:
        f_ships = ship_df[ship_df["fg_id"] == f]
        if f_ships.empty:
            for d in days:
                ds_f = daily_starts_lots(f, d)
                if not isinstance(ds_f, int):
                    model.Add(ds_f == 0)
            continue

        for eff_cut in sorted(f_ships["eff_due_day"].astype(int).unique()):
            eligible_sids = [
                str(sid) for sid in f_ships[f_ships["eff_due_day"] <= eff_cut]["shipment_id"]
            ]
            model.Add(
                sum(ot_ship_expr[sid] for sid in eligible_sids)
                <= oh.get(f, 0) + cum_good_units(f, eff_cut)
            )

        all_f_sids = [str(sid) for sid in f_ships["shipment_id"]]
        total_f_demand = int(f_ships["ship_qty"].sum())
        model.Add(
            sum(fill_ship_expr[sid] for sid in all_f_sids)
            <= oh.get(f, 0) + cum_good_units(f, H - 1)
        )
        # Cap total FG completions with generous lot-rounding margin so multi-shipment warm-starts are always accepted
        lot_margin = max(L * max(4, len(f_ships) * 2), 200)
        model.Add(
            oh.get(f, 0) + cum_good_units(f, H - 1) <= max(oh.get(f, 0), total_f_demand + lot_margin)
        )

    # (C6) Soft ODM epsilon-fairness per customer tier across shipment_id (non-negative slack guarantees feasibility)
    s_tier: dict[str, cp_model.IntVar] = {}
    if not ship_df.empty:
        for tier, grp in ship_df.groupby("customer_tier"):
            tier_str = str(tier)
            alpha_c = float(grp["min_fill_rate"].iloc[0])
            tier_demand = int(grp["ship_qty"].sum())
            min_required_units = int(math.ceil(alpha_c * tier_demand))
            s_tier[tier_str] = model.NewIntVar(0, min_required_units, f"slack_fair_{tier_str}")
            tier_sids = [str(sid) for sid in grp["shipment_id"]]
            model.Add(sum(ot_ship_expr[sid] for sid in tier_sids) + s_tier[tier_str] >= min_required_units)

    # (C7) Schedule Stability (anti-nervousness) penalty over active window [t0, H - 1]
    delta_terms: list[cp_model.LinearExpr] = []
    dev_vars: dict[tuple[str, str, int], tuple[cp_model.IntVar, int]] = {}
    if base_lookup:
        for (i, l, d), x_var in x_lot.items():
            if d >= t0:
                b_lots = min(max_lots_ub[i, l, d], base_lookup.get((i, l, d), 0) // L)
                dev = model.NewIntVar(0, max_lots_ub[i, l, d], f"delta_{i}_{l}_{d}")
                model.Add(dev >= x_var - b_lots)
                model.Add(dev >= b_lots - x_var)
                dev_vars[i, l, d] = (dev, b_lots)
                delta_terms.append(L * dev)

    # Explicit Monetary Cost Objective (scaled to integer cents: 100 = $1.00 USD)
    # Minimizes: Changeover Switching Cost + Contractual SLA Late-Penalty Cost + WIP Holding Cost
    #            + Soft ODM Fairness Slack Penalty + Schedule Stability Penalty
    COST_SCALE = 100
    hold_cost_map = info["unit_holding_cost"].fillna(0.0).astype(float).to_dict()
    chg_cost_usd_map: dict[str, float] = {}
    for r_l in lines_df.itertuples(index=False):
        lid_l = str(r_l.line_id)
        chg_cost_usd_map[lid_l] = float(
            getattr(r_l, "changeover_cost", getattr(r_l, "cost_per_changeover_usd", 17000.0))
        )

    shortage_expr_terms: list[cp_model.LinearExpr] = []
    unfill_expr_terms: list[cp_model.LinearExpr] = []
    fg_ship_hold_credit_terms: list[cp_model.LinearExpr] = []

    has_daily_pen = (
        "penalty_usd_unit_day" in ship_df.columns
        and not ship_df.empty
        and (ship_df["penalty_usd_unit_day"].fillna(0.0).astype(float) > 0.0).any()
    )
    backlog_vars: dict[tuple[str, int], tuple[cp_model.IntVar, int]] = {}

    for r_sh in ship_df.itertuples(index=False):
        sid = str(r_sh.shipment_id)
        qty_s = int(r_sh.ship_qty)
        base_w = int(r_sh.priority_weight)
        pen_usd = float(getattr(r_sh, "late_penalty_per_unit", 2.0))
        w_mult = float(getattr(r_sh, "weight_multiplier", 1.0))
        is_locked = bool(getattr(r_sh, "strict_deadline_lock", False))
        tier_mult = weights.vip_multiplier if str(r_sh.customer_tier) == "VIP" else 1.0
        lock_mult = 2.0 if is_locked else 1.0

        if has_daily_pen:
            pen_day = float(getattr(r_sh, "penalty_usd_unit_day", pen_usd))
            eff_d_s = int(r_sh.eff_due_day)
            # Missing a full shipment (partial_allowed = 0) forfeits at least a 3-day shipment window
            eff_late_cents = max(
                1,
                int(round(COST_SCALE * weights.late_cost_weight * pen_day * 3.0 * w_mult * tier_mult * lock_mult)),
            ) + base_w
            rem_h_days = max(15, H - min(eff_d_s, H - 1))
            eff_unfill_cents = max(
                100,
                int(round(COST_SCALE * weights.late_cost_weight * pen_day * rem_h_days * w_mult * lock_mult)),
            )
        else:
            eff_late_cents = max(
                1,
                int(round(COST_SCALE * weights.late_cost_weight * pen_usd * w_mult * tier_mult * lock_mult)),
            ) + base_w
            eff_unfill_cents = max(
                1,
                int(round(COST_SCALE * weights.unfill_penalty_mult * pen_usd * w_mult * lock_mult)),
            )

        shortage_expr_terms.append(eff_late_cents * (qty_s - ot_ship_expr[sid]))
        unfill_expr_terms.append(eff_unfill_cents * (qty_s - fill_ship_expr[sid]))

        if weights.hold_cost_weight > 0:
            fg_s = str(r_sh.fg_id)
            raw_due_s = int(getattr(r_sh, "etd_day", r_sh.due_day))
            hold_days_saved = max(0, H - min(raw_due_s, H))
            fg_h_cents = int(round(COST_SCALE * weights.hold_cost_weight * hold_cost_map.get(fg_s, 0.0) * hold_days_saved))
            if fg_h_cents > 0:
                fg_ship_hold_credit_terms.append(-fg_h_cents * ot_ship_expr[sid])

    # Sparse checkpoint backlog tardiness penalty (deadline cutoffs + weekly grid -> 8x fewer vars)
    if has_daily_pen:
        for f in fg_items:
            f_ships = ship_df[ship_df["fg_id"] == f]
            if f_ships.empty:
                continue
            tot_q_f = max(1, int(f_ships["ship_qty"].sum()))
            weighted_pen_day = float(
                (
                    f_ships["penalty_usd_unit_day"].astype(float)
                    * f_ships["ship_qty"].astype(float)
                    * f_ships["weight_multiplier"].astype(float)
                ).sum()
                / tot_q_f
            )
            oh_f = oh.get(f, 0)
            ship_cuts = {min(max(0, int(d_c)), H - 1) for d_c in f_ships["eff_due_day"].astype(int)}
            checkpoints = sorted(ship_cuts | set(range(0, H, 7)) | {H - 1})
            for idx_cp, cp_d in enumerate(checkpoints):
                next_cp = checkpoints[idx_cp + 1] if idx_cp + 1 < len(checkpoints) else H
                span_days = max(1, next_cp - cp_d)
                due_cum_d = int(f_ships[f_ships["eff_due_day"] <= cp_d]["ship_qty"].sum())
                ub_back = due_cum_d - oh_f
                if ub_back > 0:
                    b_var = model.NewIntVar(0, ub_back, f"back_{f}_{cp_d}")
                    model.Add(b_var >= ub_back - cum_g_u[f, cp_d])
                    backlog_vars[f, cp_d] = (b_var, ub_back)
                    cp_pen_cents = max(
                        1, int(round(COST_SCALE * weights.late_cost_weight * weighted_pen_day * span_days))
                    )
                    shortage_expr_terms.append(cp_pen_cents * b_var)

    # Monetary changeover cost: exact lines.changeover_cost per intra-day and inter-day model switch
    chg_cost_cents_by_line = {
        l: (
            max(1, int(round(COST_SCALE * weights.chg_cost_weight * chg_cost_usd_map[l])))
            if (weights.chg_cost_weight > 0 and chg_cost_usd_map[l] > 0)
            else 0
        )
        for l in all_lines
    }
    chg_vars: list[cp_model.IntVar] = []
    chg_coeffs: list[int] = []
    for (l, d), ci_var in c_intra.items():
        c_val = chg_cost_cents_by_line[l]
        if c_val > 0:
            chg_vars.append(ci_var)
            chg_coeffs.append(c_val)
    for (i, l, d), cinter_var in c_inter.items():
        c_val = chg_cost_cents_by_line[l]
        if c_val > 0:
            chg_vars.append(cinter_var)
            chg_coeffs.append(c_val)
    changeover_expr = cp_model.LinearExpr.WeightedSum(chg_vars, chg_coeffs) if chg_vars else 0

    # Exact linear WIP & inventory holding cost via algebraic telescoping:
    # sum_{d=0}^{H-1} cum_g_u[i, d] == sum_{d=0}^{H-1} (H - d) * g_u[i, d]
    # Built via C++ WeightedSum to eliminate Python LinearExpr tree construction overhead!
    hold_vars: list[cp_model.IntVar] = []
    hold_coeffs: list[int] = []
    if weights.hold_cost_weight > 0:
        for i in prod_items:
            h_i = hold_cost_map.get(i, 0.0)
            if h_i > 0:
                for d in days:
                    coeff = int(round(COST_SCALE * weights.hold_cost_weight * h_i * (H - d)))
                    if coeff > 0:
                        hold_vars.append(g_u[i, d])
                        hold_coeffs.append(coeff)
        child_hold_per_parent: dict[str, float] = {}
        for r_b in bom_df.itertuples(index=False):
            p_id = str(r_b.parent_id)
            c_id = str(r_b.child_id)
            q_per = int(r_b.qty_per)
            h_c = hold_cost_map.get(c_id, 0.0)
            if h_c > 0:
                child_hold_per_parent[p_id] = child_hold_per_parent.get(p_id, 0.0) + h_c * q_per
        for (i, l, d), x_var in x_lot.items():
            h_child_sum = child_hold_per_parent.get(i, 0.0)
            if h_child_sum > 0:
                cred_cents = int(round(COST_SCALE * weights.hold_cost_weight * h_child_sum * L * (H - d)))
                if cred_cents > 0:
                    hold_vars.append(x_var)
                    hold_coeffs.append(-cred_cents)
    holding_core_expr = cp_model.LinearExpr.WeightedSum(hold_vars, hold_coeffs) if hold_vars else 0
    holding_ship_credit_expr = sum(fg_ship_hold_credit_terms) if fg_ship_hold_credit_terms else 0
    holding_expr = holding_core_expr + holding_ship_credit_expr

    eff_fair_usd = 0.0 if weights.w_fair == 0 else float(weights.fairness_penalty_usd)
    fair_cents = int(round(COST_SCALE * eff_fair_usd))
    fairness_expr = (
        cp_model.LinearExpr.Sum(list(s_tier.values())) * fair_cents
        if (fair_cents > 0 and s_tier)
        else 0
    )

    eff_stab_usd = 0.0 if weights.w_stab == 0 else float(weights.stab_cost_usd_per_unit)
    stab_cents = int(round(COST_SCALE * eff_stab_usd))
    stability_expr = stab_cents * sum(delta_terms) if (stab_cents > 0 and delta_terms) else 0

    # Tiny tiebreaker ($0.01 per lot started) prevents superfluous production when holding cost is 0
    wip_tiebreak_expr = cp_model.LinearExpr.Sum(list(x_lot.values())) if x_lot else 0
    frozen_guard_expr = 10_000_000 * sum(frozen_shortfall_terms) if frozen_shortfall_terms else 0

    model.Minimize(
        sum(shortage_expr_terms)
        + sum(unfill_expr_terms)
        + fairness_expr
        + changeover_expr
        + holding_expr
        + stability_expr
        + wip_tiebreak_expr
        + frozen_guard_expr
    )

    # Auto-generate an L-quantized feasible EDF warm-start on lot-scaled problems (L > 1) when none provided
    effective_warm_start_df = warm_start_schedule_df
    if (
        effective_warm_start_df is None
        and L > 1
        and baseline_schedule_df is None
    ):
        from src.solver.baselines import _run_greedy_two_stage_dispatcher

        ws_ships = ship_df.copy()
        ws_ships["_past_due"] = (ws_ships["eff_due_day"] < t0).astype(int)
        ws_ships = (
            ws_ships.sort_values(
                by=["_past_due", "eff_due_day", "late_penalty_per_unit", "priority_weight", "shipment_id"],
                ascending=[True, True, False, False, True],
            )
            .drop(columns=["_past_due"])
            .reset_index(drop=True)
        )
        avg_chg_cost_ws = (
            sum(chg_cost_usd_map.values()) / len(chg_cost_usd_map)
            if chg_cost_usd_map
            else 0.0
        )
        use_campaign_ws = bool(avg_chg_cost_ws >= 500.0)
        ws_res = _run_greedy_two_stage_dispatcher(
            bundle=bundle,
            sorted_orders=ws_ships,
            scenario_name="Internal EDF Warm-Start",
            short_code="WarmStart",
            po_predictions=raw_po_df,
            arrival_mode=weights.arrival_mode,
            t0=t0,
            horizon_days=H,
            disruption_delays=disruption_delays,
            use_effective_due=True,
            lot_size=L,
            separate_late_pass=True,
            prefer_campaign_batching=use_campaign_ws,
        )
        effective_warm_start_df = ws_res.schedule_df

    # Apply complete warm-start hint only when hint is unit-compatible with L
    if effective_warm_start_df is not None and not effective_warm_start_df.empty:
        ws_lookup = _extract_baseline_lookup(effective_warm_start_df)
        hint_compatible = L == 1 or all(v % L == 0 for v in ws_lookup.values())
        if hint_compatible:
            y_hint: dict[tuple[str, str, int], int] = {}
            for (i, l, d), x_var in x_lot.items():
                h_lot = min(max_lots_ub[i, l, d], ws_lookup.get((i, l, d), 0) // L)
                y_val = 1 if h_lot > 0 else 0
                y_hint[i, l, d] = y_val
                model.AddHint(x_var, h_lot)
                model.AddHint(y[i, l, d], y_val)
                if (i, l, d) in dev_vars:
                    d_var, b_l = dev_vars[i, l, d]
                    model.AddHint(d_var, abs(h_lot - b_l))

            cum_g_hint_u: dict[tuple[str, int], int] = {}
            for i in prod_items:
                run_s_l = 0
                run_g_u = 0
                for d in days:
                    ds_l = sum(
                        min(max_lots_ub[i, l, d], ws_lookup.get((i, l, d), 0) // L)
                        for l in all_lines
                        if (i, l, d) in x_lot
                    )
                    dg_u = (yld[i] * L * ds_l) // 100
                    run_s_l += ds_l
                    run_g_u += dg_u
                    cum_g_hint_u[i, d] = run_g_u
                    model.AddHint(g_u[i, d], dg_u)
                    model.AddHint(cum_s_lot[i, d], run_s_l)
                    model.AddHint(cum_g_u[i, d], run_g_u)

            for l in all_lines:
                stage_items = [i for i in prod_items if line_stage[l] == typ[i]]
                prev_hrun = 0
                prev_st_map: dict[str, int] = {i: 0 for i in stage_items}
                for idx_w, d in enumerate(workdays_by_line[l]):
                    active_items_d = [i for i in stage_items if (i, l, d) in x_lot]
                    active_cnt = sum(y_hint[i, l, d] for i in active_items_d)
                    act_h = 1 if active_cnt > 0 else 0
                    model.AddHint(c_intra[l, d], max(0, active_cnt - 1))
                    model.AddHint(line_active[l, d], act_h)

                    if idx_w == 0:
                        curr_hrun = act_h
                        curr_st_map = {i: y_hint.get((i, l, d), 0) for i in stage_items}
                        for i in stage_items:
                            if (i, l, d) not in y:
                                model.AddHint(setup_state[i, l, d], 0)
                    else:
                        curr_hrun = 1 if (prev_hrun == 1 or act_h == 1) else 0
                        model.AddHint(has_run[l, d], curr_hrun)
                        curr_st_map = {}
                        for i in stage_items:
                            yi = y_hint.get((i, l, d), 0)
                            st_h = yi if act_h == 1 else prev_st_map[i]
                            curr_st_map[i] = st_h
                            model.AddHint(setup_state[i, l, d], st_h)
                            if (i, l, d) in c_inter:
                                model.AddHint(
                                    c_inter[i, l, d],
                                    max(0, yi - prev_st_map[i] - (1 - prev_hrun)),
                                )

                    prev_hrun = curr_hrun
                    prev_st_map = curr_st_map

            ot_hint: dict[str, int] = {}
            fg_ot_used: dict[str, int] = {}
            sorted_ship_rows = list(
                ship_df.sort_values(
                    ["eff_due_day", "priority_weight", "shipment_id"],
                    ascending=[True, False, True],
                ).itertuples(index=False)
            )
            # Pass 1: allocate on-time fulfillment ot_hint (enforcing binary full shipment when partial_allowed == 0)
            for r_sh in sorted_ship_rows:
                sid = str(r_sh.shipment_id)
                f = str(r_sh.fg_id)
                qty_s = int(r_sh.ship_qty)
                eff_d = min(int(r_sh.eff_due_day), H - 1)
                avail_due = oh.get(f, 0) + (cum_g_hint_u.get((f, eff_d), 0) if eff_d >= 0 else 0)
                free_due = max(0, avail_due - fg_ot_used.get(f, 0))
                if sid in z_ot_ship:
                    if free_due >= qty_s and qty_s > 0:
                        z_ot_val = 1
                        ot_v = qty_s
                    elif qty_s == 0:
                        z_ot_val = 1
                        ot_v = 0
                    else:
                        z_ot_val = 0
                        ot_v = 0
                    model.AddHint(z_ot_ship[sid], z_ot_val)
                else:
                    ot_v = min(qty_s, free_due)
                    model.AddHint(ot_ship_var[sid], ot_v)
                fg_ot_used[f] = fg_ot_used.get(f, 0) + ot_v
                ot_hint[sid] = ot_v

            # Pass 2: allocate remaining horizon FG supply to fill_hint without exceeding avail_end
            fg_rem_fill: dict[str, int] = {
                f: max(0, oh.get(f, 0) + cum_g_hint_u.get((f, H - 1), 0) - fg_ot_used.get(f, 0))
                for f in fg_items
            }
            for r_sh in sorted_ship_rows:
                sid = str(r_sh.shipment_id)
                f = str(r_sh.fg_id)
                qty_s = int(r_sh.ship_qty)
                ot_v = ot_hint[sid]
                if sid in z_fl_ship:
                    if ot_v == qty_s:
                        z_fl_val = 1
                    elif fg_rem_fill.get(f, 0) >= qty_s:
                        z_fl_val = 1
                        fg_rem_fill[f] = fg_rem_fill.get(f, 0) - qty_s
                    else:
                        z_fl_val = 0
                    model.AddHint(z_fl_ship[sid], z_fl_val)
                else:
                    extra = min(qty_s - ot_v, fg_rem_fill.get(f, 0))
                    fg_rem_fill[f] = fg_rem_fill.get(f, 0) - extra
                    model.AddHint(fill_ship_var[sid], ot_v + extra)

            for (f, d), (b_var, ub_back) in backlog_vars.items():
                model.AddHint(b_var, max(0, ub_back - cum_g_hint_u.get((f, d), 0)))

            if not ship_df.empty:
                for tier, grp in ship_df.groupby("customer_tier"):
                    tier_str = str(tier)
                    alpha_c = float(grp["min_fill_rate"].iloc[0])
                    min_req = int(math.ceil(alpha_c * int(grp["ship_qty"].sum())))
                    achieved = sum(ot_hint.get(str(sid), 0) for sid in grp["shipment_id"])
                    model.AddHint(s_tier[tier_str], max(0, min_req - achieved))

    solver = cp_model.CpSolver()
    build_elapsed = time.perf_counter() - start_wall
    if H > 40:
        deduct = min(build_elapsed, max_time_in_seconds * 0.55)
        remaining_budget = max(1.15, max_time_in_seconds - deduct - 0.05)
    elif max_time_in_seconds >= 2.0:
        deduct = min(build_elapsed, max_time_in_seconds * 0.25)
        remaining_budget = max(1.5, max_time_in_seconds - deduct - 0.05)
    else:
        remaining_budget = max(0.5, max_time_in_seconds - min(build_elapsed, max_time_in_seconds * 0.20))
    solver.parameters.max_time_in_seconds = remaining_budget
    solver.parameters.relative_gap_limit = 0.0 if (H <= 20 and L == 1) else float(relative_gap_limit)
    solver.parameters.num_workers = num_workers
    solver.parameters.random_seed = 2027
    if H > 40:
        # Cap presolve to 1 pass (~0.4s instead of 1.65s) so validated warm-start & LNS run immediately
        solver.parameters.cp_model_probing_level = 0
        solver.parameters.max_presolve_iterations = 1
        solver.parameters.symmetry_level = 0

    raw_status = solver.Solve(model)
    elapsed = time.perf_counter() - start_wall

    status_map = {
        cp_model.OPTIMAL: "OPTIMAL",
        cp_model.FEASIBLE: "FEASIBLE",
        cp_model.INFEASIBLE: "INFEASIBLE",
        cp_model.MODEL_INVALID: "MODEL_INVALID",
        cp_model.UNKNOWN: "UNKNOWN",
    }
    status_str = status_map.get(raw_status, "UNKNOWN")

    rows = []
    if raw_status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        # First collect unscaled start quantities per (i, l, d)
        starts_units_map: dict[tuple[str, str, int], int] = {}
        tot_starts_by_id: dict[tuple[str, int], int] = {}
        for (i, l, d), x_var in x_lot.items():
            lots_val = int(solver.Value(x_var))
            if lots_val > 0:
                s_units = L * lots_val
                starts_units_map[i, l, d] = s_units
                tot_starts_by_id[i, d] = tot_starts_by_id.get((i, d), 0) + s_units

        # Compute exact unscaled daily good_qty = (yld * tot_starts_units) // 100 >= L * g_lot
        exact_good_by_id: dict[tuple[str, int], int] = {
            (i, d): (yld[i] * tot_s) // 100 for (i, d), tot_s in tot_starts_by_id.items()
        }

        for (i, l, d), s_val in starts_units_map.items():
            tot_s = tot_starts_by_id[i, d]
            tot_g = exact_good_by_id[i, d]
            line_good = int(round(tot_g * s_val / tot_s)) if tot_s > 0 else 0
            rows.append(
                {
                    "day": d,
                    "line_id": l,
                    "stage": line_stage[l],
                    "item_id": i,
                    "start_qty": s_val,
                    "good_qty": line_good,
                }
            )

        sched_df = pd.DataFrame(
            rows, columns=["day", "line_id", "stage", "item_id", "start_qty", "good_qty"]
        )
        if not sched_df.empty:
            sched_df = sched_df.sort_values(["day", "stage", "line_id", "item_id"]).reset_index(
                drop=True
            )
            for (i, d), grp in sched_df.groupby(["item_id", "day"]):
                exact_good = exact_good_by_id[str(i), int(d)]
                diff = exact_good - int(grp["good_qty"].sum())
                if diff != 0:
                    first_idx = grp.index[0]
                    sched_df.loc[first_idx, "good_qty"] += diff
        slacks_out = {k: int(solver.Value(v)) for k, v in s_tier.items()}
        ship_ot_out: dict[str, int] = {}
        ship_fill_out: dict[str, int] = {}
        ot_alloc_out: dict[str, int] = {str(oid): 0 for oid in orders_df["order_id"]}
        fill_alloc_out: dict[str, int] = {str(oid): 0 for oid in orders_df["order_id"]}

        for sid, q_s in ship_qty_map.items():
            if sid in z_ot_ship:
                ot_val = q_s * int(solver.Value(z_ot_ship[sid]))
                fl_val = q_s * int(solver.Value(z_fl_ship[sid]))
            else:
                ot_val = int(solver.Value(ot_ship_var[sid]))
                fl_val = int(solver.Value(fill_ship_var[sid]))
            ship_ot_out[sid] = ot_val
            ship_fill_out[sid] = fl_val
            oid_p = ship_order_map[sid]
            ot_alloc_out[oid_p] = ot_alloc_out.get(oid_p, 0) + ot_val
            fill_alloc_out[oid_p] = fill_alloc_out.get(oid_p, 0) + fl_val
        obj_val = float(solver.ObjectiveValue())
    else:
        sched_df = pd.DataFrame(
            columns=["day", "line_id", "stage", "item_id", "start_qty", "good_qty"]
        )
        slacks_out = {}
        ot_alloc_out = {}
        fill_alloc_out = {}
        ship_ot_out = {}
        ship_fill_out = {}
        obj_val = float("nan")

    return ScheduleResult(
        scenario_name=weights.name,
        short_code=weights.short_code,
        status=status_str,
        arrival_mode=weights.arrival_mode,
        horizon_days=H,
        t0=t0,
        schedule_df=sched_df,
        effective_po_df=eff_po_df,
        runtime_sec=round(elapsed, 3),
        fairness_slacks=slacks_out,
        objective_value=obj_val,
        lot_size=L,
        capacity_mode=capacity_mode,
        order_ot_alloc=ot_alloc_out,
        order_fill_alloc=fill_alloc_out,
        shipment_ot_alloc=ship_ot_out,
        shipment_fill_alloc=ship_fill_out,
    )


def solve_three_tradeoff_options(
    bundle: ODMDataBundle,
    po_predictions: pd.DataFrame | None = None,
    t0: int = 0,
    horizon_days: int | None = None,
    baseline_schedule_df: pd.DataFrame | None = None,
    disruption_delays: dict[str, int] | None = None,
    max_time_in_seconds: float = 10.0,
) -> dict[str, ScheduleResult]:
    """Generate Option A, Option B, and Option C trade-off schedules."""
    results: dict[str, ScheduleResult] = {}
    for key in ("Option A", "Option B", "Option C"):
        results[key] = solve_cpsat_schedule(
            bundle=bundle,
            po_predictions=po_predictions,
            weights=SCENARIO_PRESETS[key],
            t0=t0,
            horizon_days=horizon_days,
            baseline_schedule_df=baseline_schedule_df,
            disruption_delays=disruption_delays,
            max_time_in_seconds=max_time_in_seconds,
        )
    return results
