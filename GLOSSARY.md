# Glossary

The words we use in code, tests, and docs. Use the main word, not the ones listed under Avoid.

The system helps a TV factory planner replan production when purchased parts arrive late. Production has two stages: SF subassemblies first, then FG TV assembly.

## Inputs

- Scenario: one full set of the four input workbooks. It describes one factory situation. The app plans one scenario at a time. Avoid: dataset, case.

- Input workbook: one of the four Excel files in a scenario: context, orders, production, and materials. A sheet is a tab inside a workbook. Avoid: input file.

- Planning start date: the first day of the plan, set in the orders workbook.

- Horizon: the number of days in the plan, counted from the planning start date.

- Current day: the day the planner replans on. Only orders received and arrival updates reported by then are known. Avoid: as-of date, today, t0.

## Demand

- Customer: a TV brand the factory builds for. Each has its own pre-ship rules and late penalty. Avoid: client, account.

- Segment: a customer's size class, Large or Small (Lớn and Nhỏ in the workbooks). VIP, STD, and ECO are part of an FG item's name, not a customer class. Avoid: tier.

- Order: a customer's request for an amount of one FG item. It has an ETD and a ready-by day.

- Shipment: one planned part delivery of an order. An order's shipments add up to its amount.

- ETD (estimated time of departure): the day goods must leave the factory for the customer. Avoid: due date, delivery date.

- Ready-by day: the last day an order may finish production. It is the ETD minus the customer's pre-ship test days and customs days. Avoid: deadline, effective due day.

- Priority class: a priority from 1 to 3, set by the order planning team for each order.

## Production

- FG item (finished goods): a finished TV model, such as TV55_VIP, built on an FG line.

- SF item (semi-finished): a subassembly built on an SF line, such as a panel module or a main board. FG items use them.

- Raw material: a bought part, such as RM_DRV_IC.

- Shared BOM (bill of materials): a parts list where one SF item or raw material feeds several FG items. So one late delivery can stop many orders.

- Line: a production line. It belongs to one stage, SF or FG.

- Changeover: switching a line from one item to another. It costs the line's changeover minutes.

## Materials

- Purchase order (PO): a planned delivery of one raw material from one supplier. It is either approved or proposed.

- ETA update (estimated time of arrival): a report from logistics that moves a PO's expected arrival day, with a reason. Avoid: delay notification, because an update can also bring a PO earlier.

- Delay: a PO's latest known arrival day minus its planned arrival day, in days. A negative delay means early.

## Replanning

- Engine: the AI part that turns a scenario and a reschedule request into plan options. Avoid: solver (the solver is one part of the engine), model.

- Reschedule request: the current day plus the planner's what-if overrides, sent to the engine.

- What-if override: a test change sent with a reschedule request. It is a delay override, a deadline extension, or a priority weight override.

- Deadline extension: extra days agreed with a customer for one order. It moves the order's ready-by day later.

- Plan option: one full production schedule with its costs and key numbers. The engine returns several, so the planner can compare them.

- Baseline plan: the plan option that copies how SAP plans today: deadline first, then largest order. It is the reference for savings. Avoid: SAP plan, as-is plan.

- Production run: an amount of one item made on one line on one day.
