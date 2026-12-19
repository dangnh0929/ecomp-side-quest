# Example Scenario

Facts about `data/scenarios/example`, checked by script on 2026-12-18 and 2026-12-19. The loader enforces the structure. The patterns are observed, not enforced.

## The four workbooks

- input_context.xlsx: `customers`, `fg_items`, `sf_items`, `bom`, `lines`, `materials`, `changeover_cost`, `cost_parameters`

- input_orders.xlsx: `cau_hinh` (Vietnamese for settings: start date and horizon), `orders`, `shipments`

- input_production.xlsx: `production_plan`, `line_calendar`, `stock_sf_fg`

- input_materials.xlsx: `material_plan` (the purchase orders), `material_plan_updates` (arrival date changes), `stock_rm`

Notes:

- Each workbook also has a README sheet. It mentions a sheet named `mo_ta_cot` that no workbook has.

- The loader does not read `changeover_cost` or `cost_parameters` yet.

## Size

- Plan: starts 2026-12-14, runs 84 days to 2027-03-07

- Master data: 6 customers, 6 FG items, 5 SF items, 8 materials

- Lines: 5 (SF_L1, SF_L2, FG_L1, FG_L2, FG_L3)

- Orders: 40, with 82 shipments

- Purchase orders: 68, with 21 arrival updates

- BOM: 31 rows

- Production plan: 28 rows

- Line calendar: 420 rows, one per line per day

- Stock: 11 rows for SF and FG items, 8 rows for raw materials

## Dates

- Orders arrive from 2026-12-14 to 2026-12-21. On the first day, 5 orders are known and 35 are not.

- Arrival updates are dated from 2026-12-14 to 2027-01-07.

- Example: PO0057 was planned for 2026-12-16. On 2026-12-14 its latest date is 2026-12-26, 10 days late, because the carrier updated it. It affects TV65_VIP.

- Some days have no line capacity. For example, SF_L1 is down on the first day.

## Patterns

- For all 40 orders, ready-by day = ETD minus pre-ship test days minus customs days.

- The shipments of each order add up to the order amount.

- The only shipping mode is sea.

- 42 shipments leave later than their order's ETD, for example ORD023-S2.

## Vietnamese values

The app translates these in `frontend/src/lib/labels.ts`.

- Segment: Lớn = Large, Nhỏ = Small

- PO status: đã duyệt = Approved, đề xuất = Proposed

- Arrival reasons:

  - chờ thông quan = Awaiting customs clearance

  - tàu trễ lịch = Vessel behind schedule

  - đổi tuyến = Route change

  - hãng tàu cập nhật ETA = Carrier updated ETA

  - tắc cảng = Port congestion

## Units

- Penalties and material costs are in USD.

- Labour and fixed line costs are in VND.

- The `changeover_cost` sheet gives 12.58 to 39.30 USD per changeover. Its labour rates imply about 25,700 VND per USD.
