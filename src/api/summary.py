from __future__ import annotations

import datetime as dt
from collections import Counter, defaultdict

from pydantic import BaseModel

from src.contract.inputs import Dataset, EtaUpdate

CUSTOMER_TERMS = {"segment", "pre_ship_test_days", "customs_days", "penalty_usd_unit_day"}


class OrderView(BaseModel):
    order_id: str
    customer_id: str
    segment: str | None
    fg_id: str
    qty: int
    order_day: dt.date
    etd_day: dt.date
    ready_by_day: dt.date
    priority_class: int
    pre_ship_test_days: int | None
    customs_days: int | None
    penalty_usd_unit_day: float | None
    shipment_count: int


class InboundPo(BaseModel):
    po_id: str
    material_id: str
    supplier_id: str
    mode: str
    status: str
    qty: int
    planned_arrival_day: dt.date
    eta_day: dt.date
    delay_days: int
    eta_reason: str | None
    eta_reported_day: dt.date | None
    affected_fg_ids: list[str]


class LineView(BaseModel):
    line_id: str
    stage: str
    shifts: int
    headcount: int
    changeover_min: float
    available_sec: int | None


class DailySummary(BaseModel):
    planning_start_date: dt.date
    horizon_days: int
    current_day: dt.date
    orders: list[OrderView]
    orders_not_yet_received: int
    inbound_pos: list[InboundPo]
    lines: list[LineView]


def build_daily_summary(dataset: Dataset, current_day: dt.date) -> DailySummary:
    return DailySummary(
        planning_start_date=dataset.config.planning_start_date,
        horizon_days=dataset.config.horizon_days,
        current_day=current_day,
        orders=_received_orders(dataset, current_day),
        orders_not_yet_received=sum(order.order_day > current_day for order in dataset.orders),
        inbound_pos=_inbound_pos(dataset, current_day),
        lines=_lines(dataset, current_day),
    )


def _received_orders(dataset: Dataset, current_day: dt.date) -> list[OrderView]:
    customers = {customer.customer_id: customer for customer in dataset.customers}
    shipments = Counter(shipment.order_id for shipment in dataset.shipments)
    views = []
    for order in dataset.orders:
        if order.order_day > current_day:
            continue
        customer = customers.get(order.customer_id)
        terms = customer.model_dump(include=CUSTOMER_TERMS) if customer else dict.fromkeys(CUSTOMER_TERMS)
        views.append(OrderView(**order.model_dump(), **terms, shipment_count=shipments[order.order_id]))
    return sorted(views, key=lambda view: (view.ready_by_day, view.order_id))


def _inbound_pos(dataset: Dataset, current_day: dt.date) -> list[InboundPo]:
    latest: dict[str, EtaUpdate] = {}
    for update in dataset.material_plan_updates:
        known = latest.get(update.po_id)
        if update.update_day <= current_day and (known is None or update.update_day >= known.update_day):
            latest[update.po_id] = update

    parents: defaultdict[str, set[str]] = defaultdict(set)
    for bom_line in dataset.bom:
        parents[bom_line.child_id].add(bom_line.parent_id)
    fg_ids = {item.item_id for item in dataset.fg_items}

    def fg_items_using(material_id: str) -> list[str]:
        users: set[str] = set()
        pending = [material_id]
        while pending:
            for parent in parents.get(pending.pop(), ()):
                if parent not in users:
                    users.add(parent)
                    pending.append(parent)
        return sorted(users & fg_ids)

    pos = []
    for po in dataset.material_plan:
        update = latest.get(po.po_id)
        eta = update.new_eta_day if update else po.planned_arrival_day
        if eta < current_day:
            continue
        pos.append(
            InboundPo(
                po_id=po.po_id,
                material_id=po.material_id,
                supplier_id=po.supplier_id,
                mode=po.mode,
                status=po.status,
                qty=po.qty,
                planned_arrival_day=po.planned_arrival_day,
                eta_day=eta,
                delay_days=(eta - po.planned_arrival_day).days,
                eta_reason=update.reason if update else None,
                eta_reported_day=update.update_day if update else None,
                affected_fg_ids=fg_items_using(po.material_id),
            )
        )
    return sorted(pos, key=lambda po: (po.eta_day, po.po_id))


def _lines(dataset: Dataset, current_day: dt.date) -> list[LineView]:
    capacity = {day.line_id: day.available_sec for day in dataset.line_calendar if day.day == current_day}
    return [
        LineView(
            line_id=line.line_id,
            stage=line.stage,
            shifts=line.shifts,
            headcount=line.headcount,
            changeover_min=line.changeover_min,
            available_sec=capacity.get(line.line_id),
        )
        for line in dataset.lines
    ]
