"""Unified Data Schema Adapter for Official ``data_2/*.xlsx`` Workbooks & v2.0 CSV Defaults.

Translates Member 1's 4 official Excel workbooks in ``data_2/``:
  1. ``input_context.xlsx``     (Master data: customers, fg_items, sf_items, bom, lines,
                                 materials, changeover_cost, cost_parameters)
  2. ``input_orders.xlsx``      (Daily orders: cau_hinh, orders, shipments)
  3. ``input_production.xlsx``  (MES/weekly plan: production_plan, line_calendar, stock_sf_fg)
  4. ``input_materials.xlsx``   (Purchasing/logistics: material_plan, material_plan_updates, stock_rm)

Also provides backward-compatible v2.0 fallback default injection for legacy CSV bundles
(e.g., ``data/odm_tv_v1/``) so downstream solver, KPI, and Web API layers always see a
consistent v2.0 schema without hardcoding IDs, line counts, or fixed horizons.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pandas as pd


DATA2_CONTEXT_FILE: str = "input_context.xlsx"
DATA2_OPERATIONAL_FILES: tuple[str, ...] = (
    "input_orders.xlsx",
    "input_production.xlsx",
    "input_materials.xlsx",
)
DATA2_REQUIRED_FILES: tuple[str, ...] = (
    DATA2_CONTEXT_FILE,
    *DATA2_OPERATIONAL_FILES,
)

SEGMENT_MAP: dict[str, str] = {
    "lớn": "LARGE",
    "lon": "LARGE",
    "large": "LARGE",
    "vip": "LARGE",
    "nhỏ": "SMALL",
    "nho": "SMALL",
    "small": "SMALL",
    "vừa": "MEDIUM",
    "vua": "MEDIUM",
    "medium": "MEDIUM",
    "std": "MEDIUM",
    "eco": "SMALL",
}

PO_STATUS_MAP: dict[str, str] = {
    "đã duyệt": "approved",
    "da duyet": "approved",
    "approved": "approved",
    "đề xuất": "proposed",
    "de xuat": "proposed",
    "proposed": "proposed",
    "pending": "proposed",
    "đã nhập kho": "received",
    "da nhap kho": "received",
    "received": "received",
    "completed": "received",
    "closed": "closed",
    "đã đóng": "closed",
    "da dong": "closed",
    "đã hủy": "cancelled",
    "da huy": "cancelled",
    "cancelled": "cancelled",
    "canceled": "cancelled",
}

INACTIVE_PO_STATUSES: frozenset[str] = frozenset({"received", "closed", "cancelled"})

DELAY_REASON_MAP: dict[str, str] = {
    "chờ thông quan": "Customs Clearance",
    "cho thong quan": "Customs Clearance",
    "tàu trễ lịch": "Vessel Delay",
    "tau tre lich": "Vessel Delay",
    "đổi tuyến": "Route Change",
    "doi tuyen": "Route Change",
    "hãng tàu cập nhật eta": "Carrier ETA Update",
    "hang tau cap nhat eta": "Carrier ETA Update",
    "tắc cảng": "Port Congestion",
    "tac cang": "Port Congestion",
    "none": "None",
    "": "None",
}

CHANNEL_MAP: dict[str, str] = {
    "vận chuyển": "Logistics",
    "van chuyen": "Logistics",
    "mua hàng": "Purchasing",
    "mua hang": "Purchasing",
    "hải quan": "Customs",
    "hai quan": "Customs",
}

PRIORITY_CLASS_TO_TIER: dict[int, str] = {
    1: "VIP",
    2: "STD",
    3: "ECO",
}

TIER_TO_PRIORITY_CLASS: dict[str, int] = {
    "VIP": 1,
    "STD": 2,
    "ECO": 3,
}

PRIORITY_CLASS_TO_WEIGHT: dict[int, int] = {
    1: 10,
    2: 5,
    3: 2,
}

DEFAULT_CHANGEOVER_COST_USD: float = 17000.0
DEFAULT_MAX_EXTENSION_DAYS: int = 3
DEFAULT_CHANGEOVER_MIN: int = 40
DEFAULT_SUPPORTED_SIZES: str = "43,50,55,65"

# Reference changeover cost presets:
# - "economic": Full economic switching cost (~$17,000/switch incl. downtime & opportunity cost)
# - "direct_labor_*": Direct labor only reference assumptions ($13 Low / $26 Medium / $39 High / sheet $12.58-$39.30)
CHANGEOVER_COST_PRESETS: dict[str, float] = {
    "economic": DEFAULT_CHANGEOVER_COST_USD,
    "direct_labor_sheet": 0.0,
    "direct_labor_low": 13.0,
    "direct_labor_medium": 26.0,
    "direct_labor_high": 39.0,
}

VALID_PARTIAL_DELIVERY_POLICIES: tuple[str, ...] = ("strict_shipment", "customer_rule")


FALLBACK_SCENARIO_DIR = Path("data") / "scenarios" / "example"


def _resolve_base_data2_dir(data_dir: str | Path | None) -> Path:
    """Resolve ``data_dir``, falling back to tracked ``data/scenarios/example`` on fresh clones."""
    base = Path(data_dir) if data_dir is not None else Path("data_2")
    if base == Path("data_2") and not base.is_dir() and FALLBACK_SCENARIO_DIR.is_dir():
        return FALLBACK_SCENARIO_DIR
    return base


def is_data2_excel_dir(
    data_dir: str | Path,
    *,
    context_path: str | Path | None = None,
) -> bool:
    """Return True if ``data_dir`` provides the 4 ``data_2`` workbooks (or 3 operational + context)."""
    base = _resolve_base_data2_dir(data_dir)
    if not base.is_dir():
        return False
    if all((base / fname).is_file() for fname in DATA2_REQUIRED_FILES):
        return True
    has_operational = all((base / fname).is_file() for fname in DATA2_OPERATIONAL_FILES)
    if not has_operational:
        return False
    if context_path is not None and Path(context_path).is_file():
        return True
    for candidate_ctx in (Path("data_2") / DATA2_CONTEXT_FILE, FALLBACK_SCENARIO_DIR / DATA2_CONTEXT_FILE):
        if candidate_ctx.is_file():
            return True
    return False


def resolve_data2_workbook_paths(
    data_dir: str | Path | None = "data_2",
    *,
    context_path: str | Path | None = None,
    orders_path: str | Path | None = None,
    production_path: str | Path | None = None,
    materials_path: str | Path | None = None,
) -> tuple[Path, Path, Path, Path]:
    """Resolve ``(input_context, input_orders, input_production, input_materials)`` workbook paths.

    Supports either a single directory holding all 4 files OR decoupled stable ``input_context.xlsx``
    paired with daily/weekly updated operational workbooks.
    """
    base = _resolve_base_data2_dir(data_dir)

    if context_path is not None:
        ctx_p = Path(context_path)
    elif (base / DATA2_CONTEXT_FILE).is_file():
        ctx_p = base / DATA2_CONTEXT_FILE
    elif (Path("data_2") / DATA2_CONTEXT_FILE).is_file():
        ctx_p = Path("data_2") / DATA2_CONTEXT_FILE
    elif (FALLBACK_SCENARIO_DIR / DATA2_CONTEXT_FILE).is_file():
        ctx_p = FALLBACK_SCENARIO_DIR / DATA2_CONTEXT_FILE
    else:
        ctx_p = base / DATA2_CONTEXT_FILE

    ord_p = Path(orders_path) if orders_path is not None else (base / "input_orders.xlsx")
    prd_p = Path(production_path) if production_path is not None else (base / "input_production.xlsx")
    mat_p = Path(materials_path) if materials_path is not None else (base / "input_materials.xlsx")

    missing = [
        f"{label} ('{p}')"
        for label, p in (
            ("input_context.xlsx", ctx_p),
            ("input_orders.xlsx", ord_p),
            ("input_production.xlsx", prd_p),
            ("input_materials.xlsx", mat_p),
        )
        if not p.is_file()
    ]
    if missing:
        raise FileNotFoundError(f"Missing required data_2 workbook(s): {', '.join(missing)}")
    return ctx_p, ord_p, prd_p, mat_p


def _parse_numeric_cost_param(
    cost_params: dict[str, str],
    keys: tuple[str, ...],
    default: float | None = None,
) -> float | None:
    """Parse an exact numeric scalar from ``cost_parameters`` (ignoring descriptive range strings)."""
    for k in keys:
        raw = cost_params.get(k)
        if raw is None:
            continue
        cleaned = str(raw).strip().replace(",", "")
        try:
            return float(cleaned)
        except ValueError:
            continue
    return default


def _norm_text(val: Any) -> str:
    if pd.isna(val):
        return ""
    return str(val).strip()


def normalize_segment(val: Any) -> str:
    raw = _norm_text(val)
    if not raw:
        return "MEDIUM"
    return SEGMENT_MAP.get(raw.lower(), raw.upper())


def normalize_po_status(val: Any) -> str:
    raw = _norm_text(val)
    if not raw:
        return "approved"
    return PO_STATUS_MAP.get(raw.lower(), raw.lower())


def normalize_delay_reason(val: Any) -> str:
    raw = _norm_text(val)
    if not raw:
        return "None"
    return DELAY_REASON_MAP.get(raw.lower(), raw)


def normalize_channel(val: Any) -> str:
    raw = _norm_text(val)
    if not raw:
        return "Purchasing"
    return CHANNEL_MAP.get(raw.lower(), raw)


def extract_size_inch(item_id: str) -> int:
    """Extract TV/panel diagonal size in inches (e.g., ``TV65_VIP`` -> 65, ``SF_PANEL_43`` -> 43)."""
    match = re.search(r"(?:TV|PANEL_?|GLASS_?)(\d{2})(?:\D|$)", str(item_id).upper())
    if match:
        return int(match.group(1))
    return 0


def parse_excel_date(val: Any) -> pd.Timestamp:
    """Parse an Excel serial number, datetime, Timestamp, or ISO string into a normalized Timestamp."""
    if pd.isna(val):
        return pd.NaT
    if isinstance(val, (int, float)) and not isinstance(val, bool) and val > 20000:
        return pd.Timestamp("1899-12-30") + pd.to_timedelta(float(val), unit="D")
    return pd.to_datetime(val).normalize()


def date_series_to_day_index(series: pd.Series, start_date: pd.Timestamp) -> pd.Series:
    """Convert a date/serial column to integer day offsets relative to ``start_date``."""
    parsed = series.apply(parse_excel_date)
    return (parsed - start_date).dt.days.astype(int)


def apply_v2_defaults_to_tables(
    items: pd.DataFrame,
    bom: pd.DataFrame,
    lines: pd.DataFrame,
    orders: pd.DataFrame,
    po_arrivals: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Inject safe v2.0 default columns into CSV or Excel tables without overwriting existing data."""
    items_df = items.copy()
    bom_df = bom.copy()
    lines_df = lines.copy()
    orders_df = orders.copy()
    po_df = po_arrivals.copy()

    # 1. Items v2.0 defaults
    if "size_inch" not in items_df.columns:
        items_df["size_inch"] = items_df["item_id"].astype(str).map(extract_size_inch)
    if "sec_per_unit" not in items_df.columns:
        items_df["sec_per_unit"] = 0

    # 2. Lines v2.0 defaults
    if "changeover_cost" not in lines_df.columns:
        lines_df["changeover_cost"] = DEFAULT_CHANGEOVER_COST_USD
    if "changeover_min" not in lines_df.columns:
        lines_df["changeover_min"] = DEFAULT_CHANGEOVER_MIN
    if "supported_sizes" not in lines_df.columns:
        lines_df["supported_sizes"] = DEFAULT_SUPPORTED_SIZES

    # 3. Orders v2.0 defaults
    if "order_date" not in orders_df.columns:
        orders_df["order_date"] = ""
    if "order_day" not in orders_df.columns:
        orders_df["order_day"] = 0
    if "testing_lead_days" not in orders_df.columns:
        orders_df["testing_lead_days"] = 0
    if "customs_lead_days" not in orders_df.columns:
        orders_df["customs_lead_days"] = 0
    if "etd_day" not in orders_df.columns:
        orders_df["etd_day"] = orders_df["due_day"].astype(int)
    if "ready_by_day" not in orders_df.columns:
        orders_df["ready_by_day"] = (
            orders_df["etd_day"].astype(int)
            - orders_df["testing_lead_days"].astype(int)
            - orders_df["customs_lead_days"].astype(int)
        ).clip(lower=0)
    if "is_deadline_negotiable" not in orders_df.columns:
        orders_df["is_deadline_negotiable"] = True
    if "max_extension_days" not in orders_df.columns:
        orders_df["max_extension_days"] = DEFAULT_MAX_EXTENSION_DAYS
    if "priority_class" not in orders_df.columns:
        orders_df["priority_class"] = (
            orders_df["customer_tier"].astype(str).map(TIER_TO_PRIORITY_CLASS).fillna(2).astype(int)
        )
    if "customer_segment" not in orders_df.columns:
        orders_df["customer_segment"] = (
            orders_df["customer_tier"].astype(str).map(normalize_segment)
        )
    if "partial_allowed" not in orders_df.columns:
        orders_df["partial_allowed"] = True
    if "weight_multiplier" not in orders_df.columns:
        orders_df["weight_multiplier"] = 1.0
    if "strict_deadline_lock" not in orders_df.columns:
        orders_df["strict_deadline_lock"] = False
    if "extension_days" not in orders_df.columns:
        orders_df["extension_days"] = 0

    # 4. PO arrivals v2.0 defaults
    if "reported_delay_days" not in po_df.columns:
        po_df["reported_delay_days"] = 0
    if "delay_reason" not in po_df.columns:
        po_df["delay_reason"] = "None"
    if "reported_by_dept" not in po_df.columns:
        po_df["reported_by_dept"] = "Purchasing"
    if "status" not in po_df.columns:
        po_df["status"] = "approved"

    return items_df, bom_df, lines_df, orders_df, po_df


def load_data2_excel_tables(
    data_dir: str | Path | None = "data_2",
    *,
    context_path: str | Path | None = None,
    orders_path: str | Path | None = None,
    production_path: str | Path | None = None,
    materials_path: str | Path | None = None,
    economic_changeover_cost_usd: float | None = None,
    changeover_cost_preset: str | None = None,
    enforce_full_shipments: bool = True,
    partial_delivery_policy: str = "strict_shipment",
) -> dict[str, Any]:
    """Read and normalize all 4 official ``data_2/*.xlsx`` workbooks into canonical DataFrames.

    Parameters
    ----------
    data_dir:
        Base directory containing the 4 workbooks (or the 3 daily/weekly operational workbooks).
    context_path, orders_path, production_path, materials_path:
        Optional explicit file overrides allowing stable ``input_context.xlsx`` to remain fixed
        while operational files (``input_orders``, ``input_production``, ``input_materials``)
        are refreshed daily or weekly.
    economic_changeover_cost_usd:
        Configurable economic changeover cost in USD (incorporating downtime/opportunity cost,
        calibrated around ``~$17,000`` per switch). When ``None``, resolves ``changeover_cost_preset``
        if provided, otherwise reads ``economic_changeover_cost_usd`` / ``changeover_cost_usd``
        from ``cost_parameters`` if present, uses ``changeover_cost.cost_per_changeover_usd`` if
        already ``>= $1,000``, or defaults to ``DEFAULT_CHANGEOVER_COST_USD`` (``$17,000.0``).
        Pass ``0.0`` (or negative) to price switches strictly at direct labor cost only.
    changeover_cost_preset:
        Optional named preset from ``CHANGEOVER_COST_PRESETS`` (``"economic"``,
        ``"direct_labor_sheet"``, ``"direct_labor_low"`` [$13], ``"direct_labor_medium"`` [$26],
        ``"direct_labor_high"`` [$39]). Ignored if ``economic_changeover_cost_usd`` is explicitly set.
    enforce_full_shipments:
        When True and ``partial_delivery_policy == "strict_shipment"`` (existing v2.1 default),
        sets ``partial_allowed = False`` (``0``) across all shipments so OTD and SLA penalties
        enforce 100% full shipment delivery per ``shipment_id``.
    partial_delivery_policy:
        Controls how ``customers.partial_allowed`` is evaluated:
          - ``"strict_shipment"`` (default): existing v2.1 behavior (all shipments binary full-shipment
            when ``enforce_full_shipments=True``).
          - ``"customer_rule"``: honors ``customers.partial_allowed`` per customer — when ``1``,
            evaluates OTD and late penalties per ``shipment_id`` independently; when ``0``,
            evaluates OTD and late penalties per ``order_id`` using a strict all-or-nothing rule.
    """
    if partial_delivery_policy not in VALID_PARTIAL_DELIVERY_POLICIES:
        raise ValueError(
            f"Unsupported partial_delivery_policy '{partial_delivery_policy}'. "
            f"Expected one of {VALID_PARTIAL_DELIVERY_POLICIES}."
        )
    if economic_changeover_cost_usd is None and changeover_cost_preset is not None:
        preset_key = str(changeover_cost_preset).strip().lower()
        if preset_key not in CHANGEOVER_COST_PRESETS:
            raise ValueError(
                f"Unsupported changeover_cost_preset '{changeover_cost_preset}'. "
                f"Expected one of {tuple(CHANGEOVER_COST_PRESETS.keys())}."
            )
        economic_changeover_cost_usd = CHANGEOVER_COST_PRESETS[preset_key]
    ctx_path, ord_path, prd_path, mat_path = resolve_data2_workbook_paths(
        data_dir,
        context_path=context_path,
        orders_path=orders_path,
        production_path=production_path,
        materials_path=materials_path,
    )

    # 1. Config & horizon anchor from input_orders.xlsx -> cau_hinh
    cfg_df = pd.read_excel(ord_path, sheet_name="cau_hinh")
    cfg_map = dict(zip(cfg_df["key"].astype(str).str.strip(), cfg_df["value"]))
    start_ts = parse_excel_date(cfg_map.get("planning_start_date", "2026-12-14"))
    start_str = start_ts.strftime("%Y-%m-%d")
    horizon_days = int(cfg_map.get("horizon_days", 84))

    # 2. Master context sheets
    customers_raw = pd.read_excel(ctx_path, sheet_name="customers")
    fg_raw = pd.read_excel(ctx_path, sheet_name="fg_items")
    sf_raw = pd.read_excel(ctx_path, sheet_name="sf_items")
    bom_raw = pd.read_excel(ctx_path, sheet_name="bom")
    lines_raw = pd.read_excel(ctx_path, sheet_name="lines")
    materials_raw = pd.read_excel(ctx_path, sheet_name="materials")

    ctx_xl = pd.ExcelFile(ctx_path)
    chg_cost_df = (
        pd.read_excel(ctx_path, sheet_name="changeover_cost")
        if "changeover_cost" in ctx_xl.sheet_names
        else pd.DataFrame()
    )
    cost_params_dict: dict[str, str] = {}
    if "cost_parameters" in ctx_xl.sheet_names:
        cp_df = pd.read_excel(ctx_path, sheet_name="cost_parameters")
        if {"parameter", "value"}.issubset(cp_df.columns):
            cost_params_dict = {
                str(r.parameter).strip(): str(r.value).strip()
                for r in cp_df.itertuples(index=False)
                if pd.notna(r.parameter)
            }

    fx_vnd_per_usd = float(
        _parse_numeric_cost_param(cost_params_dict, ("fx_vnd_per_usd",), 25700.0) or 25700.0
    )
    sf_hold_usd_day = float(
        _parse_numeric_cost_param(cost_params_dict, ("sf_holding_usd_day",), 0.02) or 0.02
    )
    fg_hold_usd_day = float(
        _parse_numeric_cost_param(cost_params_dict, ("fg_holding_usd_day",), 0.05) or 0.05
    )
    max_ext_days_cfg = int(
        round(
            _parse_numeric_cost_param(
                cost_params_dict,
                ("max_extension_days", "default_max_extension_days"),
                float(DEFAULT_MAX_EXTENSION_DAYS),
            )
            or DEFAULT_MAX_EXTENSION_DAYS
        )
    )
    p_weights_cfg: dict[int, int] = {
        1: int(round(_parse_numeric_cost_param(cost_params_dict, ("priority_weight_class_1",), float(PRIORITY_CLASS_TO_WEIGHT[1])) or PRIORITY_CLASS_TO_WEIGHT[1])),
        2: int(round(_parse_numeric_cost_param(cost_params_dict, ("priority_weight_class_2",), float(PRIORITY_CLASS_TO_WEIGHT[2])) or PRIORITY_CLASS_TO_WEIGHT[2])),
        3: int(round(_parse_numeric_cost_param(cost_params_dict, ("priority_weight_class_3",), float(PRIORITY_CLASS_TO_WEIGHT[3])) or PRIORITY_CLASS_TO_WEIGHT[3])),
    }
    cfg_econ_chg_usd = _parse_numeric_cost_param(
        cost_params_dict,
        ("economic_changeover_cost_usd", "changeover_cost_usd", "economic_switch_cost_usd"),
        None,
    )

    # Normalize customers
    customers_df = customers_raw.copy()
    customers_df["customer_id"] = customers_df["customer_id"].astype(str).str.strip()
    customers_df["segment_raw"] = customers_df["segment"].astype(str).str.strip()
    customers_df["segment"] = customers_df["segment"].map(normalize_segment)
    customers_df["partial_allowed"] = customers_df["partial_allowed"].astype(int).astype(bool)
    customers_df["pre_ship_test_days"] = customers_df["pre_ship_test_days"].fillna(0).astype(int)
    customers_df["customs_days"] = customers_df["customs_days"].fillna(0).astype(int)
    customers_df["penalty_usd_unit_day"] = (
        customers_df["penalty_usd_unit_day"].fillna(1.5).astype(float)
    )
    customers_df["min_service"] = customers_df["min_service"].fillna(0.9).astype(float)

    # 3. Stock levels & production sheets
    stock_rm_df = pd.read_excel(mat_path, sheet_name="stock_rm")
    stock_sf_fg_df = pd.read_excel(prd_path, sheet_name="stock_sf_fg")
    stock_lookup: dict[str, int] = {}
    for df_stock in (stock_rm_df, stock_sf_fg_df):
        for r in df_stock.itertuples(index=False):
            stock_lookup[str(r.item_id).strip()] = int(r.on_hand)

    line_cal_raw = pd.read_excel(prd_path, sheet_name="line_calendar")
    line_calendar_df = line_cal_raw.copy()
    line_calendar_df["line_id"] = line_calendar_df["line_id"].astype(str).str.strip()
    line_calendar_df["date"] = line_calendar_df["day"].apply(parse_excel_date).dt.strftime("%Y-%m-%d")
    line_calendar_df["day_idx"] = date_series_to_day_index(line_calendar_df["day"], start_ts)
    line_calendar_df["available_sec"] = line_calendar_df["available_sec"].fillna(0).astype(int)

    prod_plan_raw = pd.read_excel(prd_path, sheet_name="production_plan")
    production_plan_df = prod_plan_raw.copy()
    production_plan_df["fg_id"] = production_plan_df["fg_id"].astype(str).str.strip()
    production_plan_df["week_start_date"] = (
        production_plan_df["week_start"].apply(parse_excel_date).dt.strftime("%Y-%m-%d")
    )
    production_plan_df["week_start_day"] = date_series_to_day_index(
        production_plan_df["week_start"], start_ts
    )

    # 4. Build unified items table (RM + SF + FG)
    item_rows: list[dict[str, Any]] = []
    for r in materials_raw.itertuples(index=False):
        mid = str(r.material_id).strip()
        item_rows.append(
            {
                "item_id": mid,
                "name": mid.replace("_", " "),
                "type": "RM",
                "on_hand": stock_lookup.get(mid, 0),
                "yield_pct": 100,
                "transfer_lag": 0,
                "unit_holding_cost": float(getattr(r, "holding_usd_day", 0.002)),
                "sec_per_unit": 0,
                "size_inch": extract_size_inch(mid),
                "unit_cost_usd": float(getattr(r, "unit_cost_usd", 0.0)),
                "moq": int(getattr(r, "moq", 0)),
            }
        )

    for r in sf_raw.itertuples(index=False):
        iid = str(r.item_id).strip()
        item_rows.append(
            {
                "item_id": iid,
                "name": iid.replace("_", " "),
                "type": "SF",
                "on_hand": stock_lookup.get(iid, 0),
                "yield_pct": int(r.yield_pct),
                "transfer_lag": int(r.transfer_lag_days),
                "unit_holding_cost": float(getattr(r, "holding_usd_day", sf_hold_usd_day)),
                "sec_per_unit": int(r.sec_per_unit),
                "size_inch": extract_size_inch(iid),
                "unit_cost_usd": 0.0,
                "moq": 0,
            }
        )

    for r in fg_raw.itertuples(index=False):
        iid = str(r.item_id).strip()
        item_rows.append(
            {
                "item_id": iid,
                "name": iid.replace("_", " "),
                "type": "FG",
                "on_hand": stock_lookup.get(iid, 0),
                "yield_pct": int(r.yield_pct),
                "transfer_lag": int(r.transfer_lag_days),
                "unit_holding_cost": float(getattr(r, "holding_usd_day", fg_hold_usd_day)),
                "sec_per_unit": int(r.sec_per_unit),
                "size_inch": extract_size_inch(iid),
                "unit_cost_usd": 0.0,
                "moq": 0,
            }
        )

    items_df = pd.DataFrame(item_rows)

    # 5. BOM table
    bom_df = bom_raw[["parent_id", "child_id", "qty_per"]].copy()
    bom_df["parent_id"] = bom_df["parent_id"].astype(str).str.strip()
    bom_df["child_id"] = bom_df["child_id"].astype(str).str.strip()
    bom_df["qty_per"] = bom_df["qty_per"].astype(int)

    # 6. Lines table (preserving time-based parameters + unit-equivalent fallback for v0.1 solver)
    stage_avg_sec = {
        "SF": max(1.0, float(sf_raw["sec_per_unit"].mean())),
        "FG": max(1.0, float(fg_raw["sec_per_unit"].mean())),
    }
    mean_avail_sec = line_calendar_df.groupby("line_id")["available_sec"].mean().to_dict()
    chg_usd_map: dict[str, float] = {}
    chg_vnd_map: dict[str, float] = {}
    if not chg_cost_df.empty and "line_id" in chg_cost_df.columns:
        for r in chg_cost_df.itertuples(index=False):
            lid = str(r.line_id).strip()
            chg_usd_map[lid] = float(getattr(r, "cost_per_changeover_usd", 0.0))
            chg_vnd_map[lid] = float(getattr(r, "cost_per_changeover_vnd", 0.0))

    line_rows: list[dict[str, Any]] = []
    for r in lines_raw.itertuples(index=False):
        lid = str(r.line_id).strip()
        stage = str(r.stage).strip().upper()
        chg_min = int(getattr(r, "changeover_min", DEFAULT_CHANGEOVER_MIN))
        avg_sec = stage_avg_sec.get(stage, 160.0)
        avg_avail = float(mean_avail_sec.get(lid, int(getattr(r, "shifts", 1)) * 28800))
        cap_units = max(1, int(round(avg_avail / avg_sec)))
        chg_loss_units = max(1, int(round((chg_min * 60.0) / avg_sec)))
        fixed_vnd = float(getattr(r, "fixed_cost_day_vnd", 0.0))
        daily_op_usd = round(fixed_vnd / fx_vnd_per_usd, 2) if fx_vnd_per_usd > 0 else 0.0

        # Direct labor changeover cost from changeover_cost sheet (or labor_rate * headcount fallback)
        labor_vnd = float(getattr(r, "labor_vnd_per_hour", 40400.0))
        hc = int(getattr(r, "headcount", 20))
        calc_chg_vnd = (chg_min / 60.0) * labor_vnd * hc
        chg_vnd = chg_vnd_map.get(lid, calc_chg_vnd)
        direct_labor_chg_usd = chg_usd_map.get(lid, round(chg_vnd / fx_vnd_per_usd, 2))

        # Resolve configurable economic changeover cost (~$17,000 per switch)
        if economic_changeover_cost_usd is not None:
            eff_chg_usd = (
                float(economic_changeover_cost_usd)
                if float(economic_changeover_cost_usd) > 0.0
                else direct_labor_chg_usd
            )
        elif cfg_econ_chg_usd is not None and cfg_econ_chg_usd > 0.0:
            eff_chg_usd = float(cfg_econ_chg_usd)
        elif direct_labor_chg_usd >= 1000.0:
            eff_chg_usd = direct_labor_chg_usd
        else:
            eff_chg_usd = DEFAULT_CHANGEOVER_COST_USD

        line_rows.append(
            {
                "line_id": lid,
                "stage": stage,
                "capacity_per_day": cap_units,
                "changeover_loss_units": chg_loss_units,
                "daily_operating_cost": daily_op_usd,
                "changeover_cost": round(eff_chg_usd, 2),
                "cost_per_changeover_usd": round(eff_chg_usd, 2),
                "direct_labor_changeover_cost_usd": round(direct_labor_chg_usd, 2),
                "cost_per_changeover_vnd": round(chg_vnd, 2),
                "changeover_min": chg_min,
                "shifts": int(getattr(r, "shifts", 1)),
                "headcount": hc,
                "labor_vnd_per_hour": labor_vnd,
                "fixed_cost_day_vnd": fixed_vnd,
                "supported_sizes": DEFAULT_SUPPORTED_SIZES,
            }
        )
    lines_df = pd.DataFrame(line_rows)

    # 7. Orders & Shipments (with v2.1 partial_allowed=0 full-shipment OTD per shipment_id)
    orders_raw = pd.read_excel(ord_path, sheet_name="orders")
    shipments_raw = pd.read_excel(ord_path, sheet_name="shipments")

    cust_idx = customers_df.set_index("customer_id")
    order_rows: list[dict[str, Any]] = []
    for r in orders_raw.itertuples(index=False):
        oid = str(r.order_id).strip()
        cid = str(r.customer_id).strip()
        fg_id = str(r.fg_id).strip()
        p_cls = int(getattr(r, "priority_class", 2))
        tier = PRIORITY_CLASS_TO_TIER.get(p_cls, "STD")
        p_weight = p_weights_cfg.get(p_cls, PRIORITY_CLASS_TO_WEIGHT.get(p_cls, 5))

        order_ts = parse_excel_date(r.order_day)
        etd_ts = parse_excel_date(r.etd_day)
        ready_ts = parse_excel_date(r.ready_by_day)

        order_day_idx = int((order_ts - start_ts).days)
        etd_day_idx = int((etd_ts - start_ts).days)
        ready_by_idx = int((ready_ts - start_ts).days)

        if cid in cust_idx.index:
            c_row = cust_idx.loc[cid]
            test_days = int(c_row["pre_ship_test_days"])
            customs_days = int(c_row["customs_days"])
            pen_usd = float(c_row["penalty_usd_unit_day"])
            min_svc = float(c_row["min_service"])
            seg = str(c_row["segment"])
            cust_partial = bool(c_row["partial_allowed"])
        else:
            test_days, customs_days, pen_usd, min_svc, seg, cust_partial = 0, 0, 2.0, 0.9, "MEDIUM", True

        eff_partial = (
            cust_partial
            if partial_delivery_policy == "customer_rule"
            else (False if enforce_full_shipments else cust_partial)
        )

        order_rows.append(
            {
                "order_id": oid,
                "customer_id": cid,
                "customer_tier": tier,
                "fg_id": fg_id,
                "qty": int(r.qty),
                "due_day": etd_day_idx,
                "priority_weight": p_weight,
                "late_penalty_per_unit": pen_usd,
                "penalty_usd_unit_day": pen_usd,
                "min_fill_rate": min_svc,
                "order_date": order_ts.strftime("%Y-%m-%d"),
                "order_day": order_day_idx,
                "etd_day": etd_day_idx,
                "ready_by_day": ready_by_idx,
                "testing_lead_days": test_days,
                "customs_lead_days": customs_days,
                "is_deadline_negotiable": True,
                "max_extension_days": max_ext_days_cfg,
                "priority_class": p_cls,
                "customer_segment": seg,
                "customer_partial_allowed": cust_partial,
                "partial_allowed": eff_partial,
            }
        )
    orders_df = pd.DataFrame(order_rows).sort_values("order_id").reset_index(drop=True)

    ord_lookup = orders_df.set_index("order_id")
    shipment_rows: list[dict[str, Any]] = []
    for r_sh in shipments_raw.itertuples(index=False):
        sid = str(r_sh.shipment_id).strip()
        oid = str(r_sh.order_id).strip()
        cid = str(r_sh.customer_id).strip()
        fg_id = str(r_sh.fg_id).strip()
        s_qty = int(r_sh.ship_qty)
        s_etd_ts = parse_excel_date(r_sh.etd_day)
        s_rdy_ts = parse_excel_date(r_sh.ready_by_day)
        s_etd_idx = int((s_etd_ts - start_ts).days)
        s_rdy_idx = int((s_rdy_ts - start_ts).days)

        if oid in ord_lookup.index:
            o_meta = ord_lookup.loc[oid]
            tier = str(o_meta["customer_tier"])
            seg = str(o_meta["customer_segment"])
            p_cls = int(o_meta["priority_class"])
            p_weight = int(o_meta["priority_weight"])
            pen_usd = float(o_meta["penalty_usd_unit_day"])
            min_svc = float(o_meta["min_fill_rate"])
            test_days = int(o_meta["testing_lead_days"])
            customs_days = int(o_meta["customs_lead_days"])
            ord_day_idx = int(o_meta["order_day"])
            cust_partial = bool(o_meta["customer_partial_allowed"])
            is_neg = bool(o_meta["is_deadline_negotiable"])
            max_ext = int(o_meta["max_extension_days"])
        else:
            if cid in cust_idx.index:
                c_row = cust_idx.loc[cid]
                test_days = int(c_row["pre_ship_test_days"])
                customs_days = int(c_row["customs_days"])
                pen_usd = float(c_row["penalty_usd_unit_day"])
                min_svc = float(c_row["min_service"])
                seg = str(c_row["segment"])
                cust_partial = bool(c_row["partial_allowed"])
            else:
                test_days, customs_days, pen_usd, min_svc, seg, cust_partial = 0, 0, 2.0, 0.9, "MEDIUM", True
            p_cls = 2
            tier = "STD"
            p_weight = p_weights_cfg.get(2, 5)
            ord_day_idx = 0
            is_neg = True
            max_ext = max_ext_days_cfg

        eff_partial = (
            cust_partial
            if partial_delivery_policy == "customer_rule"
            else (False if enforce_full_shipments else cust_partial)
        )
        shipment_rows.append(
            {
                "shipment_id": sid,
                "order_id": oid,
                "customer_id": cid,
                "customer_tier": tier,
                "customer_segment": seg,
                "fg_id": fg_id,
                "ship_qty": s_qty,
                "qty": s_qty,
                "order_day": ord_day_idx,
                "due_day": s_etd_idx,
                "etd_day": s_etd_idx,
                "ready_by_day": s_rdy_idx,
                "etd_day_idx": s_etd_idx,
                "ready_by_day_idx": s_rdy_idx,
                "etd_date": s_etd_ts.strftime("%Y-%m-%d"),
                "ready_by_date": s_rdy_ts.strftime("%Y-%m-%d"),
                "testing_lead_days": test_days,
                "customs_lead_days": customs_days,
                "priority_class": p_cls,
                "priority_weight": p_weight,
                "late_penalty_per_unit": pen_usd,
                "penalty_usd_unit_day": pen_usd,
                "min_fill_rate": min_svc,
                "customer_partial_allowed": cust_partial,
                "partial_allowed": eff_partial,
                "is_deadline_negotiable": is_neg,
                "max_extension_days": max_ext,
                "weight_multiplier": 1.0,
                "strict_deadline_lock": False,
                "extension_days": 0,
            }
        )
    shipments_df = pd.DataFrame(shipment_rows)
    if not shipments_df.empty:
        shipments_df = shipments_df.sort_values(
            ["ready_by_day", "etd_day", "shipment_id"]
        ).reset_index(drop=True)

    # 8. Material plan & daily exogenous ETA updates
    mp_raw = pd.read_excel(mat_path, sheet_name="material_plan")
    mpu_raw = pd.read_excel(mat_path, sheet_name="material_plan_updates")

    updates_df = mpu_raw.copy()
    if not updates_df.empty:
        updates_df["po_id"] = updates_df["po_id"].astype(str).str.strip()
        updates_df["update_date"] = (
            updates_df["update_day"].apply(parse_excel_date).dt.strftime("%Y-%m-%d")
        )
        updates_df["update_day_idx"] = date_series_to_day_index(updates_df["update_day"], start_ts)
        updates_df["new_eta_date"] = (
            updates_df["new_eta_day"].apply(parse_excel_date).dt.strftime("%Y-%m-%d")
        )
        updates_df["new_eta_day_idx"] = date_series_to_day_index(
            updates_df["new_eta_day"], start_ts
        )
        updates_df["reason_raw"] = updates_df["reason"].astype(str).str.strip()
        updates_df["reason_en"] = updates_df["reason"].map(normalize_delay_reason)
        updates_df["channel_raw"] = updates_df["channel"].astype(str).str.strip()
        updates_df["channel_en"] = updates_df["channel"].map(normalize_channel)

    po_rows: list[dict[str, Any]] = []
    for r in mp_raw.itertuples(index=False):
        po_id = str(r.po_id).strip()
        mat_id = str(r.material_id).strip()
        sup_id = str(r.supplier_id).strip()
        mode = str(getattr(r, "mode", "sea")).strip().upper()
        arr_ts = parse_excel_date(r.planned_arrival_day)
        ord_ts = parse_excel_date(r.order_day)
        app_ts = parse_excel_date(r.approval_day)
        arr_idx = int((arr_ts - start_ts).days)
        ord_idx = int((ord_ts - start_ts).days) if pd.notna(ord_ts) else arr_idx
        app_idx = int((app_ts - start_ts).days) if pd.notna(app_ts) else ord_idx
        status_raw = _norm_text(getattr(r, "status", "approved"))
        norm_status = normalize_po_status(status_raw)
        if norm_status in INACTIVE_PO_STATUSES:
            # Skip already-received/closed/cancelled POs so rolling operational snapshots never double-count stock_rm
            continue

        snap_val = getattr(r, "snapshot_date", pd.NaT)
        snap_ts = parse_excel_date(snap_val) if pd.notna(snap_val) else start_ts
        snap_idx = int((snap_ts - start_ts).days) if pd.notna(snap_ts) else 0

        po_rows.append(
            {
                "po_id": po_id,
                "item_id": mat_id,
                "supplier_id": sup_id,
                "planned_arrival_day": arr_idx,
                "qty": int(r.qty),
                "shipping_mode": mode,
                "distance_km": 2500.0 if mode == "SEA" else 1200.0,
                "port_congestion_idx": 0.4,
                "order_day": ord_idx,
                "approval_day": app_idx,
                "snapshot_day": snap_idx,
                "status": norm_status,
                "status_raw": status_raw,
                "reported_delay_days": 0,
                "delay_reason": "None",
                "reported_by_dept": "Purchasing",
            }
        )
    po_df = pd.DataFrame(po_rows)

    supplier_history_df = pd.DataFrame(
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

    items_df, bom_df, lines_df, orders_df, po_df = apply_v2_defaults_to_tables(
        items_df, bom_df, lines_df, orders_df, po_df
    )

    return {
        "items": items_df,
        "bom": bom_df,
        "lines": lines_df,
        "orders": orders_df,
        "po_arrivals": po_df,
        "supplier_history": supplier_history_df,
        "source_format": "excel_data2",
        "planning_start_date": start_str,
        "horizon_days": horizon_days,
        "customers": customers_df,
        "shipments": shipments_df,
        "line_calendar": line_calendar_df,
        "production_plan": production_plan_df,
        "material_plan_updates": updates_df,
        "changeover_cost_table": chg_cost_df,
        "cost_parameters": cost_params_dict,
        "partial_delivery_policy": partial_delivery_policy,
    }


def apply_observed_material_updates(
    po_arrivals: pd.DataFrame,
    material_plan_updates: pd.DataFrame | None,
    current_day: int = 0,
) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    """Apply all exogenous ``material_plan_updates`` observed on or before ``current_day``.

    Returns an updated copy of ``po_arrivals`` (with ``reported_delay_days``, ``delay_reason``,
    and ``reported_by_dept`` populated) plus a structured list of active delay alerts for the UI.
    """
    po_df = po_arrivals.copy()
    active_alerts: list[dict[str, Any]] = []

    if material_plan_updates is None or material_plan_updates.empty:
        # Also surface exogenous delays populated directly in v2 CSV po_arrivals (reported_delay_days != 0)
        if "reported_delay_days" in po_df.columns:
            for row in po_df.itertuples(index=False):
                rep_d = int(getattr(row, "reported_delay_days", 0))
                reason_raw = str(getattr(row, "delay_reason", "None")).strip() or "None"
                if rep_d != 0 or reason_raw.lower() != "none":
                    planned_d = int(row.planned_arrival_day)
                    active_alerts.append(
                        {
                            "po_id": str(row.po_id),
                            "material_id": str(row.item_id),
                            "supplier_id": str(getattr(row, "supplier_id", "")),
                            "qty": int(row.qty),
                            "update_day": int(current_day),
                            "update_date": None,
                            "planned_arrival_day": planned_d,
                            "new_eta_day": planned_d + rep_d,
                            "new_eta_date": None,
                            "reported_delay_days": rep_d,
                            "delay_reason": normalize_delay_reason(reason_raw),
                            "delay_reason_raw": reason_raw,
                            "channel": normalize_channel(getattr(row, "reported_by_dept", "Purchasing")),
                        }
                    )
            active_alerts.sort(key=lambda a: (a["new_eta_day"], -a["reported_delay_days"], a["po_id"]))
        return po_df, active_alerts

    observed = material_plan_updates[
        material_plan_updates["update_day_idx"] <= int(current_day)
    ].sort_values(["po_id", "update_day_idx"])

    if observed.empty:
        return po_df, active_alerts

    # Keep the most recent update per PO observed up to current_day
    latest_by_po = observed.groupby("po_id", as_index=False).last()
    update_map = {
        str(r.po_id): r for r in latest_by_po.itertuples(index=False)
    }

    for idx, row in po_df.iterrows():
        po_id = str(row["po_id"])
        if po_id in update_map:
            upd = update_map[po_id]
            planned_day = int(row["planned_arrival_day"])
            new_eta = int(upd.new_eta_day_idx)
            delay_days = new_eta - planned_day
            po_df.at[idx, "reported_delay_days"] = delay_days
            po_df.at[idx, "delay_reason"] = str(upd.reason_en)
            po_df.at[idx, "reported_by_dept"] = str(upd.channel_en)
            active_alerts.append(
                {
                    "po_id": po_id,
                    "material_id": str(row["item_id"]),
                    "supplier_id": str(row["supplier_id"]),
                    "qty": int(row["qty"]),
                    "update_day": int(upd.update_day_idx),
                    "update_date": str(upd.update_date),
                    "planned_arrival_day": planned_day,
                    "new_eta_day": new_eta,
                    "new_eta_date": str(upd.new_eta_date),
                    "reported_delay_days": delay_days,
                    "delay_reason": str(upd.reason_en),
                    "delay_reason_raw": str(upd.reason_raw),
                    "channel": str(upd.channel_en),
                }
            )

    active_alerts.sort(key=lambda a: (a["new_eta_day"], -a["reported_delay_days"], a["po_id"]))
    return po_df, active_alerts
