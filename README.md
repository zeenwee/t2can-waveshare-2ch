# T2CAN · Waveshare ESP32-S3-CAN-2CH

**English** · [中文说明手册](README.zh-CN.md) · [X179 wiring](docs/WIRING_X179.md) · [0x331 no-reboot](NO_REBOOT.md) · [Changelog](docs/CHANGELOG.md)

One board is supported: **Waveshare ESP32-S3-CAN-2CH / -2CH-U** (ESP32-S3R8, 16 MB flash + 8 MB OPI PSRAM).

> **This repository is written by AI.** Firmware, pin adaptation, web console, installer and docs
> are generated, built and released by an AI agent (OpenAI Codex) under the maintainer's
> direction. The maintainer reviews the output and verifies releases on his own car. The goal is a
> T2CAN build for this board that one person can keep maintaining: if something is wrong, open an
> issue with your car model, wiring, firmware version, symptom and logs.

Based on upstream [06066060606060/t2can-universal-unlock](https://github.com/06066060606060/t2can-universal-unlock)
v3.30.3 (commit `7463e08`), with the 0x331 no-reboot module from
[baicyber/t2can-no-reboot](https://github.com/baicyber/t2can-no-reboot), plus Waveshare pin support,
an optional external Wi-Fi uplink and a few stability fixes.

> ⚠️ **Bench testing, code review and research only.** This firmware writes frames to vehicle
> CAN buses. Full terms: [Disclaimer](#disclaimer-and-scope).

## What it does

The dashboard is a single-screen console served by the board itself, no app and no cloud:
pick the car model and wiring on first boot, then everything (feature toggles, NAG, R79, TLSSC,
Battery Preheat, Wi-Fi, firmware update) lives under one grouped settings page. The module also
joins an existing 2.4 GHz network — car hotspot, home router, phone hotspot — so your phone keeps
its own internet while still reaching the console.

| First boot | Running console | Settings |
|---|---|---|
| ![Setup](docs/images/preview-setup.png) | ![Dashboard](docs/images/preview-dashboard.png) | ![Settings](docs/images/preview-settings.png) |

Desktop browsers work too (screenshots come from the demo page, data is mock):

![Desktop](docs/images/preview-desktop.png)

Nothing to flash if you only want to look around:
[feature overview](https://halfbilt.github.io/t2can-waveshare-2ch/demo/) ·
[offline console](https://halfbilt.github.io/t2can-waveshare-2ch/demo/dashboard.html)

## Which project to use

| Project | Fits this board? |
|---|---|
| **This repository** | ✅ Waveshare 2CH only, one build target, web installer included |
| `06066060606060/t2can-universal-unlock` | ⚠️ Most features, but no Waveshare pin map — the board will not work |
| `baicyber/t2can-no-reboot` | ⚠️ Source of the no-reboot logic, still targets LilyGO T-2CAN |
| `zhangjunhou/t2can-waveshare-s3-can-2ch` | ❌ Core rolled back to 2.0.17, rewritten BLE security, XL2515 not really stopped during OTA |
| `YemaoLuo/t2can-universal-unlock` PR #34 | ⚠️ Adds Waveshare pins, no no-reboot and no STA uplink |
| `hypery11/flipper-tesla-fsd` | ❌ Flipper Zero accessory, not T2CAN firmware; only its OTA rollback and portal ideas are borrowed |

## Board to firmware bus map

| Board terminal | Controller | Firmware role | Pins |
|---|---|---|---|
| `CAN_1` | ESP32-S3 internal TWAI (isolated) | **CAN B · Chassis** | TX=15, RX=16 |
| `CAN_2` | XL2515QF20 (MCP2515-compatible, 16 MHz) | **CAN A · Body** | CS=17, SCLK=21, MOSI=41, MISO=42 |

The console shows `CAN A = BODY` and `CAN B = CHASSIS`, the reverse of the silkscreen. That is
expected, not a wiring bug. The XL2515 has no reset pin (`MCP2515_RST = -1`), so every reset goes
over SPI; INT (GPIO 18) is unused and the driver polls.

## How it works

Two buses, one decision layer. Every feature follows the same rule: read a real OEM frame, modify
only the target bits, recompute the Tesla additive checksum and 4-bit counter, then put one frame
back on the bus. Nothing is ever synthesised from a guessed payload.

```mermaid
flowchart LR
  subgraph CAR["Vehicle"]
    CH["Chassis CAN<br/>X179-13 / 14"]
    BD["Body CAN<br/>X179-9 / 10"]
  end
  subgraph T2["T2CAN"]
    B["CAN B · TWAI<br/>Chassis"]
    A["CAN A · XL2515<br/>Body"]
    L["Feature logic<br/>freshness · epoch · template"]
    W["Web / Wi-Fi / OTA"]
  end
  CH <--> B
  BD <--> A
  B --> L
  A --> L
  L --> B
  L --> A
  W --- L
```

**Which bus a feature uses**

| Feature | Bus | Key frame | Direction |
|---|---|---|---|
| R79 / Summon unlock | B | `0x3FD` mux1 | read → modify → send |
| TLSSC Restore | YL, S/X: **A**; 3/Y: **B** | `0x331` | read → modify → send |
| 0x331 no-reboot replay | B (Body + Chassis only) | `0x331` | proactive send |
| TLSSC cruise bit | B | `0x3FD` mux0 | read → modify → send |
| NAG torque method | A (Party) | `0x370`, `0x257`, `0x399` | read → modify → send |
| NAG TSL9 / ISA | YL: A `0x399`; legacy 3/Y: A `0x39B`; standard: B `0x399` | `0x399` / `0x39B` | read → modify → send |
| Auto blinker | YL: A `0x24A` → B `0x249`; standard: A `0x249` | `0x24A` / `0x249` | read → send |
| Lane change (ALC / ULC) | B (Model S: A `0x3E8`) | `0x3F8` | read → modify → send |
| Continuous AP | B + gesture bus | `0x399`, `0x3C2` | latch last valid state |
| Country override | follows source bus | `0x238`, `0x7FF` | read → write back |
| Battery preheat | reads both, writes per model | reads `0x201/0x3A1/0x321`; writes `0x082`/`0x347` | read + send |
| Vision speed limit | B | `0x3FD` mux1 | read → modify → send |
| S3XY BLE | none (converted to CAN) | generates `0x249` / `0x3C2` | BLE → CAN |
| Capture / diagnostics | A + B | all frames | read only |

**Recovery rules.** A heartbeat older than 3 s restarts the CAN subsystem; both buses silent for
5 s means the car is asleep and the module waits instead of reporting a fault; a single silent bus
is reinitialised with a 10 s cooldown; bus-off (TWAI `BUS_OFF` / XL2515 TXBO) is recovered and
counted in NVS. Bus-off, re-init and maintenance all advance the epoch, which invalidates old
decisions automatically.

**Power-on, sleep and 0x331 replay.** With a valid profile the module resets the XL2515 over SPI,
starts TWAI at 500 kbit/s, then runs `canA` → `canB` → `canSup` → `web`. A new image must survive
30 s with CAN and web both initialised before the bootloader confirms it. The replay window opens
for 60 s at power-on (10 Hz), re-arms after a sleep/wake, and yields as soon as the car sends its
own fresh `0x331` within 2 s.

**Wi-Fi.** One radio, so AP and uplink share a channel: the AP comes up first on a fixed channel,
the uplink joins on the same channel, and scanning uses 40 ms slices so the phone viewing the
console is never dropped. The hotspot name is always `T2CAN-XXXX`; when it is parked it reopens
every 20 s. Firmware update has two gates — a 30 s survival check plus completed CAN and web init,
otherwise the bootloader rolls back.

## Install

Six steps, no car disassembly, no wire cutting.

| You need | Notes |
|---|---|
| Board | Waveshare ESP32-S3-CAN-2CH or -2CH-U (the only supported board) |
| Cable | USB-C **data** cable (charge-only cables cannot be detected) |
| Browser | Chrome or Edge (Web Serial) |
| Connector | X179 `1042620-02-A` housing + `1099529-00-A` terminals, or a ready-made harness |

1. Open the [web installer](https://halfbilt.github.io/t2can-waveshare-2ch/) in Chrome or Edge.
2. Plug in USB-C, hold **BOOT**, tap **RST**, release BOOT — the board enters download mode.
3. Click *Connect* and pick the port (`COMx`, `cu.usbmodem*`, `/dev/ttyUSB*`).
4. Choose Chinese or English firmware.
5. Click *Install* and wait for 100%. Do not unplug.
6. The board reboots; join `T2CAN-XXXX` and the console opens automatically at
   `http://192.168.4.1`.

Command-line full image, if the browser flasher fails:

```bash
esptool.py --chip esp32s3 -p <COM> write_flash 0x0 T2CAN-ws2ch-v3.30.3-ws2ch.10-en.factory.bin
```

Flashing wipes NVS: vehicle profile, Wi-Fi and S3XY pairing must be set again.

## Wiring · Model Y X179

EAP-class features need only four wires:

| Signal | X179 pin | Board terminal |
|---|---:|---|
| Chassis CAN H | 13 | `CAN_1` · H |
| Chassis CAN L | 14 | `CAN_1` · L |
| Body CAN H | 9 | `CAN_2` · H |
| Body CAN L | 10 | `CAN_2` · L |

Party CAN (2/3) is not connected for this topology. `X179-1` is not 12 V, `X179-20` must not be
tied to module logic ground, and the 120 Ω terminators stay unpopulated for a mid-bus tap. Full
detail: [docs/WIRING_X179.md](docs/WIRING_X179.md).

## First run

1. Join `T2CAN-XXXX` and open the console.
2. Pick the car model, pick *Body + Chassis*, save and restart.
3. On the car, confirm `CAN A RUNNING · BODY` and `CAN B RUNNING · CHASSIS`.
4. For internet access, open *Settings → Wireless* and enter the car hotspot or home 2.4 GHz
   network; the module remembers it and joins automatically after every boot.
5. For no-reboot behaviour, enable **TLSSC Restore** and **Banned Car · 0x331 no-reboot**, then
   drive once so the car itself sends `0x331` and the payload is cached.

## Updates

Dashboard → Firmware Update → upload `...-en.app.bin`. A new image must survive 30 s or the
bootloader rolls back. SHA-256 for every artifact is in `dist/manifest.json`.

The in-firmware *Check for updates* only follows GitHub **full releases**. Builds the maintainer
has verified on a real car are promoted to full releases; anything unverified ships as a
**pre-release** and is never pushed to your device automatically.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Installer cannot see a port | Try another data cable; hold BOOT and tap RST; install the CP210x/USB-JTAG driver |
| Reboots after flashing | Reflash the full `factory.bin` at `0x0`, not only the app image |
| `T2CAN-XXXX` not visible | Wait 10 s for the AP self-heal to rebuild it; otherwise reflash over USB |
| Console opens but CAN is not LIVE | Check `CAN_1`/`CAN_2` are not swapped, terminators, X179 pins |
| Car needs a restart every drive | Confirm TLSSC Restore is on, see [0x331 no-reboot](NO_REBOOT.md) |

## Build

```powershell
powershell -File Compile-T2CAN-Variants.ps1 -ArduinoCli <arduino-cli.exe> -Python <python.exe>
```

Or the release script, which also checks image size, `esptool image-info` segments and feature
markers:

```powershell
python tools/release.py --arduino-cli <arduino-cli.exe> --esptool <esptool.exe> --boot-app0 <core>/tools/partitions/boot_app0.bin
```

Requires Arduino CLI 1.5+, `esp32:esp32@3.3.12`, `autowp-mcp2515@1.3.1`, Python 3 with `zopfli`.
Details: [docs/BUILD.md](docs/BUILD.md).

## Credits & license

- Upstream: [06066060606060/t2can-universal-unlock](https://github.com/06066060606060/t2can-universal-unlock) (GPL-3.0)
- No-reboot: [baicyber/t2can-no-reboot](https://github.com/baicyber/t2can-no-reboot)
- Waveshare support: [YemaoLuo/t2can-universal-unlock](https://github.com/YemaoLuo/t2can-universal-unlock) PR #34
- Hardware: [waveshareteam/ESP32-S3-CAN-2CH](https://github.com/waveshareteam/ESP32-S3-CAN-2CH)

Distributed under GPL-3.0; upstream `LICENSE.txt` and notices are kept.

## Disclaimer and scope

This project is for **CAN protocol research, embedded study and bench validation only** — on a
closed course, a test bench, or your own car. Source, firmware, docs and the installer are provided
**AS IS**, without warranty of any kind.

- **Not for road use.** Never use it on public roads, in traffic, or anywhere a fault could
  endanger people or property, and never on rental, fleet, shared or third-party vehicles.
- **Not a cracking tool.** It exists for interoperability research. It does not provide, condone
  or support bypassing manufacturer security, paid feature licensing, regional restrictions or
  regulation, and no unlocking service is offered.
- **You own the risk.** Driver assistance and vehicle control are safety-critical. Any non-OEM
  frame injection can drive a system into a state the manufacturer never validated. Accidents,
  injury, damage, voided warranty, inspection and insurance consequences are yours.
- **You own compliance.** Local law, radio and EMC rules, and the manufacturer's service and
  warranty terms are your responsibility. Nothing here is legal advice.
- **No liability.** To the maximum extent permitted by law, authors and contributors accept no
  liability for any direct or indirect damage. Back up partitions and NVS, and confirm you can
  roll back, before flashing.
- **Trademarks.** Tesla, Model 3/Y/S/X, Autopilot and FSD belong to their owners. This project is
  not affiliated with, authorised or endorsed by Tesla, Inc.

Rights holders who believe content here infringes their rights may open an issue; it will be
reviewed and acted on promptly.
