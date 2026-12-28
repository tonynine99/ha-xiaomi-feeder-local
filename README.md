# Xiaomi Smart Pet Food Feeder 2 (Local) for Home Assistant

[![HACS Custom](https://shields.io)](https://github.com)
[![GitHub Release](https://shields.io)](https://github.com)
[![License: MIT](https://shields.io)](LICENSE)

100% local, cloud-free Home Assistant integration for the **Xiaomi Smart Pet Food Feeder 2** (`xiaomi.feeder.iv2001`, MIoT `urn:miot-spec-v2:device:pet-feeder:0000A06C:xiaomi-iv2001:2`), communicating directly over your local network using a static LAN IP and a 32-character device token.

---

## What This Integration Does

This project turns the **Xiaomi Smart Pet Food Feeder 2** into a self-contained, offline-capable smart feeding station inside Home Assistant—combining direct MIoT hardware telemetry, hardware schedule management, a multi-layered portion safety engine, and local feeding & inventory analytics.

### Key Capabilities & Smart Engineering

- **100% Local LAN Control (Zero Cloud)**
  - Talks directly to the feeder over local UDP (`python-miio`) using batched MIoT property reads (`8 properties per UDP packet`) for reliable, low-latency polling without cloud accounts, external servers, MQTT brokers, or internet access.
- **Explicit Portion Protocol & Multi-Portion Cycle (`Portions to Dispense` `1..5`)**
  - Every dispensing action sends an explicit MIoT parameter payload (`SIID 2 / AIID 1`, `[{"piid": 8, "value": 1}]`)—never relying on implicit firmware defaults or gram-to-portion guesses.
  - Need 2 to 5 portions at once? Select the count in **Portions to Dispense** and press **Feed Selected Portions**: the integration sequentially executes the verified 1-portion cycle `N` times with motor and load-cell stabilization pauses between cycles, halting immediately if any hardware fault occurs.
- **Single-Flight Transaction Engine & Atomic Audit Journal**
  - Every feeding command runs through a strict state machine (`IDLE → VALIDATE → PREPARE → SEND_ONCE → WAIT_FOR_DEVICE → VERIFY_EVENT_AND_STATE`) backed by an atomic disk journal in `.storage/`.
  - **Zero Blind Retries:** If Wi-Fi drops mid-command or Home Assistant restarts while a dispense is in flight, the transaction is locked as `UNKNOWN` and blocks subsequent dispenses until you physically inspect the bowl and press **Acknowledge Unknown Transaction**.
- **Layered Overfeed & Hardware Guards**
  - **Dispense Safety Lock:** Master switch enabled by default to prevent accidental taps or automation misfires during setup.
  - **Enforced Local Limits:** Configurable `Max Single Feed Limit`, `Daily Portion Limit`, `Daily Gram Limit`, post-reboot uptime guard (`60s`), and automatic hardware interlocks (`Device Fault`, `Food Jam`, `Bowl Error`, `Food Heap`).
- **Live Weighing Tray & Smart Bowl Telemetry**
  - Real-time bowl weight in grams (`SIID 2 / PIID 22`), eaten food tracking (`PIID 18`), daily bowl intake (`PIID 20`), hopper level (`PIID 6`), bowl status (`Empty`, `Has Food`, `Bowl Error`, `Overflow Warning`), and empty-bowl scale calibration (`SIID 2 / AIID 2`).
- **Non-Volatile Hardware EEPROM Schedule (`SIID 5 / PIID 1`)**
  - Reads, decodes, validates, and writes the feeder's onboard EEPROM schedule (up to 35 entries, running offline on the feeder's own RTC even if Home Assistant or Wi-Fi goes down) plus mismatch detection if the device schedule changes unexpectedly.
- **Local Feeding & Hopper Inventory Analytics**
  - Tracks `Portions Dispensed Today`, `Grams Dispensed Today`, `Meals Today`, `Average Portion Weight` (learned from actual bowl weight deltas), `Minutes Since Last Meal`, configurable `Hopper Capacity` with one-click **Refill Hopper (Full)** reset, `Estimated Hopper Remaining (g / days)`, and a local **Desiccant Replacement Tracker**.
---

## Entities & Controls Overview

### Controls
- `button.feeder_feed_one_portion` — Dispense **1 explicit portion** through the protected transaction engine.
- `select.feeder_selected_portions` — Choose **1 to 5** portions for multi-portion dispensing.
- `button.feeder_feed_selected_portions` — Sequentially execute the verified 1-portion cycle `N` times.
- `switch.feeder_child_lock` — Lock/unlock the physical button on the feeder (`SIID 3 / PIID 1`).
- `switch.feeder_do_not_disturb` — Toggle Do Not Disturb mode (`SIID 3 / PIID 3`).
- `switch.feeder_schedule_enabled` — Enable/disable the onboard EEPROM schedule (`SIID 5 / PIID 8`).

### Sensors & Binary Sensors
- **Weighing & Consumption:** `Bowl Weight (g)`, `Bowl Status`, `Eaten Food Measure (g)`, `Daily Bowl Food (g)`, `Intake Difference (g)`, `Food Left Level`.
- **Daily Analytics & Inventory:** `Portions Dispensed Today`, `Grams Dispensed Today (Est.)`, `Meals Today`, `Minutes Since Last Meal`, `Average Portion Weight (g)`, `Estimated Hopper Remaining (g)`, `Estimated Hopper Days Remaining`, `Hopper Refill Required`.
- **Hardware Health & Safety:** `Device Fault`, `Food Jam`, `Bowl Error`, `Food Heap Status`, `Dispensation Active`, `Bowl Overflow Warning`, `Hardware Schedule` (`[Active]` / `[Disabled]`), `Unknown Transaction Latch`, `Daily Portion Limit Reached`, `Unsafe Target Measure Warning (PIID 7 >= 10)`, `LAN Connected`, `LAN Response Time`, `Firmware Version`.

### Configuration & Maintenance
- `switch.feeder_dispense_safety_lock` — Master software safety latch (enabled by default).
- `number.feeder_max_single_feed`, `number.feeder_daily_portion_limit`, `number.feeder_daily_gram_limit`, `number.feeder_grams_per_portion_cal`, `number.feeder_hopper_capacity`.
- `button.feeder_refill_hopper_full`, `button.feeder_calibrate_scale`, `button.feeder_reset_desiccant`, `button.feeder_acknowledge_unknown`, `button.feeder_clear_schedule`.
- Hardware tuning controls (`SIID 5`): `Food Intake Threshold`, `Meal Refill Reminder Cycle`, `Display Mode`, `Automatic Grain Compensation`, `Prevent Food Stacking`, `Meal Refill Reminder`, `Plan Progress Display`, `Low Intake Alert`.

---

## Services

| Service | Description |
| :--- | :--- |
| `xiaomi_feeder_local.dispense` | Dispense an explicitly validated integer number of portions (`portions: 1..5`). |
| `xiaomi_feeder_local.set_schedule` | Validate and write schedule entries (`hour`, `minute`, `portions`, `enabled`) to non-volatile EEPROM. |
| `xiaomi_feeder_local.calibrate_scale` | Calibrate the empty weighing tray (`confirm_empty_bowl: true`). |
| `xiaomi_feeder_local.acknowledge_unknown_transaction` | Clear the `UNKNOWN` transaction lock after physically inspecting the bowl. |
| `xiaomi_feeder_local.reset_desiccant_tracker` | Reset the local desiccant cartridge replacement tracker to today. |
| `xiaomi_feeder_local.refresh` | Force an immediate LAN poll of all supported MIoT properties. |

---

## Installation via HACS

1. Open **HACS** in your Home Assistant instance.
2. Click the three dots (`⋮`) in the top-right corner → **Custom repositories**.
3. Add repository URL: `https://github.com` and select category **Integration** → click **Add**.
4. Search for **Xiaomi Smart Pet Food Feeder 2 (Local)** in HACS and click **Download**.
5. Restart Home Assistant.

---

## Configuration

1. Go to **Settings → Devices & Services → + Add Integration**.
2. Search for **Xiaomi Smart Pet Food Feeder 2 (Local)**.
3. Enter the feeder's **Local IP Address** and **32-Character Device Token**.
4. Once added, review your safety limits in **Configuration** and turn off **Dispense Safety Lock** when you are ready to dispense.

---

## Disclaimer

This project is an independent, community-developed integration by `@tonynine99` and is **not affiliated with, endorsed by, sponsored by, or officially connected to Xiaomi Corporation** or any of its subsidiaries or affiliates. All product names, model numbers (`xiaomi.feeder.iv2001`), trademarks, and brand names (`Xiaomi`, `MIoT`, `Mi Home`, `Home Assistant`) are the property of their respective owners and are used strictly for identification and compatibility purposes.

---

## License

This project is licensed under the [MIT License](LICENSE).
