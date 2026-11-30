# T2CAN · Waveshare ESP32-S3-CAN-2CH

One board only: **Waveshare ESP32-S3-CAN-2CH / -2CH-U** (ESP32-S3R8, 16 MB flash + 8 MB OPI PSRAM).

Based on upstream [06066060606060/t2can-universal-unlock](https://github.com/06066060606060/t2can-universal-unlock) v3.30.3
(commit `7463e08`), with the 0x331 no-reboot module from
[baicyber/t2can-no-reboot](https://github.com/baicyber/t2can-no-reboot), plus Waveshare pin
support, an optional external Wi-Fi uplink, and a few stability changes.

> ⚠️ Research / educational use only. This firmware writes to a vehicle CAN bus and sends
> frames to vehicle controllers. **Do not use it on public roads or anywhere a fault could
> put people or property at risk.** Wiring, configuration and compliance are your own
> responsibility.

[中文](README.zh-CN.md) · [X179 wiring](docs/WIRING_X179.md) · [0x331 no-reboot](NO_REBOOT.md) · [Changelog](docs/CHANGELOG.md)

> **Wi-Fi note**: this is not an NAPT repeater. The module joins an existing 2.4 GHz
> network (car hotspot, home router, phone hotspot); your phone joins the same network and
> keeps its own internet, and the module stops hijacking DNS once it has an uplink. The
> P4 project's "Wi-Fi repeater" is the other approach — phone stays on the module's AP and
> the module forwards its traffic.

## Board to firmware bus map

| Board terminal | Controller | Firmware role | Pins |
|---|---|---|---|
| `CAN_1` | ESP32-S3 internal TWAI (isolated) | **CAN B · Chassis** | TX=15, RX=16 |
| `CAN_2` | XL2515QF20 (MCP2515-compatible, 16 MHz) | **CAN A · Body** | CS=17, SCLK=21, MOSI=41, MISO=42 |

The dashboard shows `CAN A = BODY` and `CAN B = CHASSIS`, i.e. the reverse order of the
silkscreen. That is expected, not a wiring bug.

## What this repository adds

1. **Waveshare 2CH pins** (`BOARD_WAVESHARE_S3_CAN_2CH`) as the single build target.
2. **0x331 replay no-reboot** (`tlssc_replay.h`), including the NVS flush fix and a UI toggle.
3. **External Wi-Fi (STA)**: join a home router, the car hotspot or a phone hotspot; the
   on-board AP is never torn down.
4. **OTA rollback** (`ota_rollback.h`): a new image must survive 30 s and reach CAN + web init.
5. **Captive portal** (`captive_portal.h`): the dashboard pops up when joining the AP, and the
   DNS lure stops as soon as the uplink is up.
6. **Web loop-health counters** in `/api/system`, measurement only — no timing changes.

See [docs/CHANGELOG.md](docs/CHANGELOG.md) for details.

## Flashing

### Dashboard, demo and update check

The dashboard uses an iOS-style grouped layout, with a settings filter strip
(`All / Assist / Lane & steering / R79 / Body & climate / Lab / System`) that only
hides rows and never changes a value.

Nothing to flash to look around — both are pure front-end mocks:

- Feature overview: <https://halfbilt.github.io/t2can-waveshare-2ch/demo/>
- Offline console: <https://halfbilt.github.io/t2can-waveshare-2ch/demo/dashboard.html>

The console follows the real boot order: pick a vehicle, pick the CAN topology
that matches the wiring you actually installed, save, and only then does the
normal dashboard appear. What you see in the demo is what the flashed unit
shows.

**Check for updates** lives under Settings → Firmware Update. `Check now` only
reads release metadata; `Install update` stops CAN first, verifies size and
SHA-256 while streaming, and reboots only on a match. The daily check is off by
default and needs a joined 2.4 GHz network.

The About page now lists this repository first, the site/demo second, and
upstream as a note.

- Browser (Chrome / Edge): the installer on the repository Pages site, or the `web/` folder
- Full image: `esptool.py --chip esp32s3 -p <COM> write_flash 0x0 ...-en.factory.bin`
- OTA from the dashboard: upload `...-en.app.bin`

SHA-256 for every artifact is in `dist/manifest.json`.

## Build

```powershell
powershell -File Compile-T2CAN-Variants.ps1 -ArduinoCli <arduino-cli.exe> -Python <python.exe>
```

Or the release script, which also checks size, `esptool image-info` segments and feature markers:

```powershell
python tools/release.py --arduino-cli <arduino-cli.exe> --esptool <esptool.exe> --boot-app0 <core>/tools/partitions/boot_app0.bin
```

Requires Arduino CLI 1.5+, `esp32:esp32@3.3.12`, `autowp-mcp2515@1.3.1`, Python 3 + `zopfli`.

## Credits & license

- Upstream: [06066060606060/t2can-universal-unlock](https://github.com/06066060606060/t2can-universal-unlock) (GPL-3.0)
- No-reboot: [baicyber/t2can-no-reboot](https://github.com/baicyber/t2can-no-reboot)
- Waveshare support: [YemaoLuo/t2can-universal-unlock](https://github.com/YemaoLuo/t2can-universal-unlock) PR #34
- Hardware: [waveshareteam/ESP32-S3-CAN-2CH](https://github.com/waveshareteam/ESP32-S3-CAN-2CH)

Upstream `LICENSE.txt` and disclaimer are kept; the whole repository stays GPL-3.0.

## Disclaimer and scope

This project is an open technical effort for **CAN bus protocol research, embedded development
study and bench validation**. Source, firmware, documentation and the web installer are provided
"AS IS", without warranty of any kind, express or implied, including merchantability, fitness for a
particular purpose and non-infringement.

1. **Scope.** Closed courses, test benches, offline environments, or study on a vehicle you own.
2. **Prohibited use.** Not for public roads, highways, or any situation that could endanger people
   or property; not for commercial fleets, rental, test-drive, car-sharing or third-party vehicles.
3. **Not a cracking tool.** This is a protocol-research and interoperability tool. It does not
   provide or endorse circumvention of manufacturer security controls, paid feature licensing,
   regional restrictions or regulatory requirements, and offers no paid unlocking or retrofit
   service.
4. **Safety-critical systems.** Driver assistance and vehicle control are safety-critical. Any
   non-OEM frame injection can put a system into a state the manufacturer never validated.
   Accidents, injury, property damage, voided warranty, inspection or insurance disputes are the
   user's responsibility.
5. **Compliance.** You are responsible for local law, radio and EMC rules, and the manufacturer's
   service and warranty terms. This project makes no compliance determination and is not legal
   advice.
6. **Liability.** To the maximum extent permitted by law, authors and contributors accept no
   liability for direct, indirect, incidental, special or consequential damages. Back up your
   partitions and NVS, and confirm you can roll back, before flashing.
7. **Trademarks.** Tesla, Model 3/Y/S/X, Autopilot and FSD are trademarks of their respective
   owners. This project is not affiliated with, authorised, sponsored or endorsed by Tesla, Inc.

Rights holders who believe content here infringes their rights may open an issue; we will review
and act promptly.

## Not verified

Nothing here has been validated on a real car. CAN timing, task priorities and the
TWAI/XL2515 parameters are untouched from upstream.
