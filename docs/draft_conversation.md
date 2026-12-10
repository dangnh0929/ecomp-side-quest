# Draft Idea Summary (From Team Discussion)

## 1. Current Industry Workflow & SAP Pain Points
- **Operational Scope:** Focuses on mid-process / work-in-process (WIP) production planning in TV manufacturing.
- **Current SAP Process:**
  - The Sales department collects client orders (confirmed by department leaders) and imports them into **SAP** (including delivery deadline, order quantity, client, and material type).
  - Real-world factories handle high monthly volumes (e.g., >100,000 units/month), with large clients ordering ~60,000–70,000 units and smaller clients ordering ~10,000–20,000 units.
- **Limitations of Existing SAP Scheduling:**
  - SAP primarily arranges orders statically based on **delivery deadlines** (earliest due date) and falls back to **client order volume** when conflicts occur.
  - It is not intelligent enough to dynamically balance **production line capacity**, **raw material arrival delays**, and **client-specific pre-delivery constraints**, such as:
    - Mandatory **7-day random quality testing/inspection** prior to shipment for certain clients.
    - **Customs declaration** lead times required for specific domestic/bonded or export clients.

## 2. Proposed Solution: AI-Driven Dynamic Production Rescheduling
- **Core Objective:** Build an AI-assisted **production replanning/rescheduling system** that reacts to external **raw material delays** (caused by carriers, weather, geopolitics, etc.) by rearranging production timelines and order priorities to **minimize total operational loss and cost**.
- **Trigger & Scope Boundary:**
  - The system does **not** investigate why a material is delayed; it receives delay updates and reasons directly from other departments (e.g., Purchasing/Logistics) and immediately calculates the optimal rescheduling response.
- **Dynamic Rescheduling Logic (Example):**
  - If prioritized **Client A** faces a material arrival delay (e.g., a 2-day delay on required components) and cannot be assembled on schedule, the system shifts/extends Client A's production window and promotes a ready order (e.g., **Client B**) to the top of the line schedule.

## 3. Cost Structure, Constraints & Priority Trade-Offs
- **Line Changeover / Switching Cost:**
  - Switching a production line between different TV models (e.g., from **65-inch to 55-inch**) requires reconfiguring equipment, staging different materials, and reassigning staff.
  - This introduces **transfer/changeover lag** and high switching costs (approximately **17,000** per changeover).
- **Loss Minimization:**
  - When material disruptions occur, some financial loss is inevitable; the AI selects the order sequence and line allocation that **minimizes total switching and delay costs**.
- **Deadline Negotiation vs. Contractual Penalty Weighting:**
  - Lower-priority clients (e.g., Client C) may still have urgent deadlines carrying **contractual late-delivery penalties**.
  - The system supports evaluating whether to **negotiate a deadline extension** with an urgent client to preserve a more cost-efficient schedule, or—if the client refuses to extend—**increase that order's priority weight** in the optimization objective so it is prioritized to avoid contract penalties.

## 4. System Inputs, Operating Cadence & Outputs
- **Inputs:**
  - Current production plan and daily sales orders (quantities, delivery deadlines for the current week/upcoming month).
  - Production line capacities and changeover costs/lags.
  - Client priority tiers, contractual penalty weights, and pre-delivery lead-time requirements (e.g., 7-day testing, customs clearance).
  - Material delay notifications from upstream departments.
- **Operating Cadence:** **Daily** (preferred over weekly, as high-volume TV factories receive and adjust large order volumes every day).
- **Outputs:**
  - Updated daily production schedule showing re-prioritized orders, revised timelines, and cost-minimized line assignments with adjustable priority weights.

## 5. Dataset Strategy & Competition Compliance
- **Organizer Confirmation:** The competition organizer confirmed via email that **synthetic datasets are permitted**, provided that:
  - The team **explicitly discloses** the use of synthetic data.
  - **No confidential company data or proprietary corporate patterns** are leaked.
- **Data Generation Approach:**
  - Generate realistic **synthetic daily data** grounded in public data/patterns so it closely resembles the high-volume daily order and scheduling operations of a real TV manufacturing plant without exposing any proprietary factory records.
