# Whole-Home Energy and Utility Metering Dashboard
**Bringing every utility into one metering and cost view, the way a BMS energy module does: smart-meter electricity and gas, tariffs and cost tracking, EV charging, mains water and sewerage, and circuit-level sub-metering from current clamps. KPIs like baseload, heating gas per degree-day and cost per day turn the data into decisions.**

[![YouTube](https://img.shields.io/badge/YouTube-The%20Control%20Cabinet-red?logo=youtube)](https://www.youtube.com/channel/UC5Cupmz7vlfcodpCX7k8iuQ)
[![Portfolio](https://img.shields.io/badge/Portfolio-the--control--cabinet-24292f?logo=github)](https://github.com/the-control-cabinet)
![Domain](https://img.shields.io/badge/BMS-energy%20%26%20metering-blue)
![Status](https://img.shields.io/badge/Status-Planned%20%E2%80%A2%20data%20sources%20live-yellow)

> **The short version:**
> - **Live already:** the data sources (smart-meter data, the energy supplier's tariffs and cost trackers, the EV charger, mains water metering, and current clamps on several circuits).
> - **This project:** a **metering hierarchy**, tariff-correct **costs**, **KPIs** and a dashboard.
> - **Prerequisite:** the supplier integration's entries need tidying up (161 config entries, with duplicate cost trackers).
>
> **Where it stands (10 Dec 2026):** planned, data sources live: smart-meter, supplier, EV, water and carbon feeds in HA; the calorific-value error fixed and the gas history **corrected** (11 Aug-29 Nov, 10 Dec, `tools/gasfix.py`); gas vs expected tracked daily; the dashboard itself still to build (161 supplier entries to tidy).

**Portfolio position:** Management level · energy and metering. Related: [Mains water metering](https://github.com/the-control-cabinet/mains-water-metering-modbus-rtu) · [Heating plant monitoring](https://github.com/the-control-cabinet/heating-plant-monitoring-esphome) · [HA integration schedule](https://github.com/the-control-cabinet/home-assistant-integration-schedule) · [Optimum start/stop](https://github.com/the-control-cabinet/optimum-start-stop-supervisory) · [Demand-side energy management](https://github.com/the-control-cabinet/demand-side-energy-management) · [OpenTherm control](https://github.com/the-control-cabinet/opentherm-boiler-control-esphome)

---

## 1. Metering hierarchy (planned)

```mermaid
flowchart TB
    E["Electricity import<br/>(smart meter, DCC)"] --> EV["EV charger<br/>(vendor cloud)"]
    E --> SUB["Sub-metered circuits (CT clamps)<br/>boiler · UFH pump · cooker · VPin rails"]
    E --> REST["Unmetered remainder<br/>(calculated)"]
    G["Gas<br/>(smart meter, DCC)"] --> H["Heating + hot water<br/>(boiler states from plant monitoring)"]
    W["Mains water<br/>(clamp-on ultrasonic)"] --> WS["Sub-metered uses<br/>shower · washing machine"]
    T["Tariffs<br/>(supplier API)"] --> C["Costs per utility / per circuit"]
```

The pattern, as in a BMS: **main meter → sub-meters → calculated remainder**, so every kWh and litre is accounted for, and unmetered load is visible.

## 2. Data sources

| Source | Data | Path | Status |
|---|---|---|---|
| Smart-meter data service (DCC) | Electricity and gas import, near-real-time | Cloud | ✅ Live |
| Energy supplier API | Tariffs, consumption, cost trackers | Cloud | ✅ Live · ⚠️ 161 entries to tidy |
| EV charger | Charging sessions, energy | Cloud | ✅ Live |
| Mains water meter | Flow, totals, per-draw, costs (water + sewerage) | Local (Modbus RTU) | ✅ Live |
| CT clamps | Boiler, UFH pump, cooker, VPin rails | Local (ESPHome) | 🚧 Partly fitted |
| Grid carbon intensity | gCO₂/kWh | Public API | ✅ Live |
| Outdoor temperature | Degree-day calculation | Weather | ✅ Live |

## 3. KPIs (planned)

| KPI | Definition | Why |
|---|---|---|
| **Electrical baseload** | Minimum overnight import (W) | Finds always-on waste |
| **Cost per day** (per utility) | Tariff-correct, including standing charges | The bill, in advance |
| **Heating gas per degree-day** | Gas kWh ÷ heating degree-days (base 15.5 °C) | Weather-normalised heating efficiency; shows the effect of OpenTherm and controls changes |
| **Boiler cycles per hour** | From the plant monitoring states | Short-cycling indicator (before/after OpenTherm) |
| **Water per person per day / overnight flow** | From the water meter | Leak and usage indicator |
| **Unmetered remainder** | Main minus sub-meters | Coverage of the metering |
| **Carbon** | kWh × grid intensity | Shift flexible loads (EV) to low-carbon periods |

## Findings already (Nov 2026)

- **Every gas kWh in Home Assistant was ~1.9× high.** Half-hourly m³ against kWh gave ~21.8 kWh/m³ (should be ~11.2); the energy integration's calorific value was set to **76.6 MJ/m³** against the bill's **40.1**. Fixed 29 Nov; readings before the fix stay high in history (scale × 0.5235 in any analysis). The bill's own formula (m³ × 1.02264 × CV ÷ 3.6) was the check ([plant doc 20](https://github.com/the-control-cabinet/heating-plant-monitoring-esphome/blob/main/docs/20-gas-use-vs-weather-and-condensing.md)).
- **History corrected (10 Dec).** The wrong calorific value turned out to cover **~11 Aug-29 Nov** (correct before and after), so every Octopus gas kWh and cost statistic in that window was rescaled ×40.1/76.6 and every later running total stepped down by the same amount, without a cliff. Done with [`tools/gasfix.py`](tools/gasfix.py): it finds the wrong window per statistic from the data (kWh per m³ in the same hour: ~21.8 wrong, ~11.4 right), skips anything mixed, zeroes the integration's own re-calculation of 29 Nov (−123 kWh, otherwise that day is corrected twice), rewrites through Home Assistant's statistics import, then shifts later totals with "adjust sum" (long-term and 5-minute rows). Preview by default; writes only after a backup and a typed YES. Verified: every month Jun-Dec now 11.39-11.42 kWh/m³; October 1,935-1,984 kWh against the bill's 2,112 (the gap is m³ never received). A ~16 kWh August residual (a start-of-window re-calculation) accepted.
- **Gas baseline:** ~11.9 kWh per degree-day + 20 kWh/day (base 15.5 °C, residual SD ~17 kWh), now a daily **gas vs expected** sensor; the first M&V reference for the heating changes.
- **Method:** daily counters from long-term statistics need the **23:00 hourly bucket**; the 00:00 bucket repeats the previous day.

## 4. Tidy-up first: the supplier integration
- **161 config entries** for the energy supplier integration, most likely **duplicate cost trackers or target-rate sensors** from earlier set-up attempts.
- Plan:
  1. List them.
  2. Keep one cost tracker per meter, per purpose.
  3. Delete the duplicates.
  4. Document the naming.
- Then build the costs on the clean set.

## 5. Implementation plan
1. Tidy the supplier entries; confirm the meter entities (electricity, gas).
2. Configure HA's **Energy dashboard**: grid import, gas, water, individual devices (EV, CT circuits).
3. **Utility-meter helpers** for daily/monthly/billing-period totals (example: [config/utility-meters.example.yaml](config/utility-meters.example.yaml)).
4. **Template KPIs:** baseload, degree-days, gas per degree-day, cost per day.
5. A dashboard: a Sections layout with per-utility cards, KPI tiles and comparisons.
6. Alerts: high baseload, an unusual daily cost, overnight water flow.

## 6. Roadmap
- [ ] **Step F:** the before/after report for the heating sequence (baseline → optimum start/stop → OpenTherm), using gas per degree-day and cycles per hour.
- [ ] Supplier entry tidy-up.
- [ ] Energy dashboard configuration.
- [ ] KPIs and dashboard.
- [ ] Long-term storage (InfluxDB + Grafana) for year-on-year comparisons.
- [ ] Before/after report for the OpenTherm stage (gas per degree-day, cycles per hour).

## 7. Skills demonstrated (on completion)

| Skill | Evidence |
|---|---|
| Metering hierarchy | Main → sub → remainder across electricity, gas and water |
| Tariff and cost modelling | Unit rates, standing charges, billing periods |
| Energy KPIs | Baseload, degree-day normalisation, cycles per hour |
| M&V thinking | Before/after measurement for controls changes |

📺 [The Control Cabinet on YouTube](https://www.youtube.com/channel/UC5Cupmz7vlfcodpCX7k8iuQ)

*Built and documented by James · part of [The Control Cabinet BMS portfolio](https://github.com/the-control-cabinet). MIT Licence.*
