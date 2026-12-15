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
> **Where it stands (15 Dec 2026):** data sources live; gas history corrected (`tools/gasfix.py`); **sub-metering live: gas by circuit from the smart meter's actual kWh, split per minute between circuits (validated against a half-hourly regression), by underfloor and radiator zone, in kWh and £ with week/month/quarter totals**, checked by a data-quality monitor; next: the metering hierarchy and tariff-correct costs across electricity, EV and water.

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

## Findings, Dec 2026: gas by use and condensing

**Virtual sub-metering of gas (12-14 Dec).** One gas meter, so the split is inferred as a BMS does without heat meters, now from the **smart meter's actual kWh**: each burner minute is divided equally between the circuits calling (underfloor, radiators, hot water), so the circuits always sum to the meter. Checked against measurement: a regression of 576 supplier half-hours on underfloor manifold heat plus radiator and hot-water burner minutes put daily totals within 2-10 % of the meter, and its split agreed with the per-minute split within ~4 kWh a day. Underfloor zones get their share by demand, and the 12 radiator zones by TRV demand while the radiator relay fires; week, month and quarter totals close each night. A midnight carry-over (the meter holding yesterday's total for ~30 min) was found from the bar chart and fixed ([plant doc 23](https://github.com/the-control-cabinet/heating-plant-monitoring-esphome/blob/main/docs/23-ufh-primary-probe-mixing-condensing-and-gas-split.md)).

**Condensing by circuit (3-12 Dec):** underfloor 66 %, radiators 41 % (97 % on mild days, 20 % at ~0 °C), hot water 27 %; the boiler condensed 22 % of the day with the underfloor off. The radiators stop condensing when they work hardest: weather compensation is the lever ([plant doc 23](https://github.com/the-control-cabinet/heating-plant-monitoring-esphome/blob/main/docs/23-ufh-primary-probe-mixing-condensing-and-gas-split.md)).

**Who the zone split says uses the gas (14-15 Dec).** The Lounge took 41 % of underfloor gas on a Sunday and 4 % on a Monday: its weekend schedule, not a fault. One radiator zone took 63 % of radiator gas, and it was genuine - it is the zone calling at each recovery while the others are satisfied, so each call runs the whole radiator circuit for one room; its setpoint is now on trial. A data-quality monitor checks the split every 5 min (circuits against the meter, gas charged to a zone at or above setpoint, a zone dominating) ([plant doc 24](https://github.com/the-control-cabinet/heating-plant-monitoring-esphome/blob/main/docs/24-room-thermal-performance-and-heating-strategy.md)).

**M&V note.** The lagging (in phases from ~21 Nov to 10 Dec), pump setting (25 Nov), flow temperature (28 Nov) and schedule changes overlap, so gas per degree-day after 10 Dec against the 20 Oct-20 Nov baseline (23.5 + 11.53 kWh/DD) will measure them together; individual effects come from local measurements (loft, control room, cylinders).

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
