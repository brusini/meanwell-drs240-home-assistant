# Changelog

Notable changes to the guide and the Home Assistant package. Dates are in ISO format.

## 1.1.0 - 2026-11-30

- New optional package `drs240_charge_restart.yaml`: when the unit reports the constant-current stage while the battery discharges, it interrupts AC power for 15 seconds through a smart plug or relay, with a guard that switches the AC input on again.
- LiFePO4 charging: a third failed restart on site, the fix for it (a short interruption of AC power), and the automation.
- Testing and results: totals for 16 days on site.
- Checks: the charge restart package runs in Home Assistant against a simulated unit.

## 1.0.1 - 2026-11-29

- README: what the setup is for, what it powers, how long a battery lasts, and why the internet connection stays up during an outage.
- Testing and results: internet availability during outages.

## 1.0.0 - 2026-11-27

First public version.

- Guide: hardware and wiring, operating modes, LiFePO4 charging, Modbus register map, Home Assistant setup, state of charge and alerts, dashboard, testing and results, troubleshooting.
- Home Assistant package `drs240.yaml`: Modbus sensors, status flags, state-of-charge counter, alerts, guarded register write.
- Optional package `drs240_battery_cold.yaml`.
- Dashboard `drs240.yaml`.
- Test data from the bench (October 12–28, 2026) and from the first two weeks on site.
