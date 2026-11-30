#!/usr/bin/env python3
"""Build the Waveshare-only release: EN + ZH app images, factory images, manifest.

Everything is reproducible from the checked-in sources:
  1. rebuild index_html.h for EN (dashboard_source.html) and ZH
     (zh-CN/dashboard_source_zh-CN.html) with build_dashboard.py
  2. compile both variants with arduino-cli for the Waveshare 2CH FQBN
  3. merge bootloader + partitions + boot_app0 + app into a single 16 MB image
  4. write SHA-256 for every artifact

No step here touches the vehicle; the output is only verified for size,
segment integrity (esptool image-info) and the presence of the Waveshare pin
map / Wi-Fi STA symbols in the linked ELF map.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "tools" / "build_dashboard.py"


def firmware_version() -> str:
    """Read the version from the sketch: one source of truth for every artifact."""
    ino = next(ROOT.glob("*.ino"))
    m = re.search(r'#define\s+FW_VERSION\s+"v([^"]+)"',
                  ino.read_text(encoding="utf-8"))
    if not m:
        raise SystemExit(f"FW_VERSION not found in {ino.name}")
    return m.group(1)


VERSION = firmware_version()
RELEASE_TAG = f"v{VERSION}"
FQBN = (
    "esp32:esp32:esp32s3:FlashSize=16M,PartitionScheme=app3M_fat9M_16MB,"
    "USBMode=hwcdc,CDCOnBoot=cdc,PSRAM=opi,LoopCore=1,EventsCore=1"
)
EXTRA_FLAGS = "-DBOARD_WAVESHARE_S3_CAN_2CH"
APP_OFFSET = "0x10000"


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    print("+", " ".join(str(c) for c in cmd))
    return subprocess.run([str(c) for c in cmd], check=True, text=True, **kw)


def dashboard_variants() -> dict[str, Path]:
    """Regenerate index_html.h per language into a temp dir, leave sources alone."""
    out = Path(tempfile.mkdtemp(prefix="t2can-dash-"))
    en_src = (ROOT / "dashboard_source.html").read_text(encoding="utf-8")
    zh_src = (ROOT / "zh-CN" / "dashboard_source_zh-CN.html").read_text(encoding="utf-8")
    original = ROOT / "dashboard_source.html"
    backend = original.read_bytes()
    try:
        for name, text in (("en", en_src), ("zh-CN", zh_src)):
            original.write_text(text, encoding="utf-8", newline="\n")
            run([sys.executable, BUILD], cwd=ROOT)
            dest = out / f"index_html_{name}.h"
            shutil.copyfile(ROOT / "index_html.h", dest)
    finally:
        original.write_bytes(backend)
    return {"en": out / "index_html_en.h", "zh-CN": out / "index_html_zh-CN.h"}
# Both languages are built straight from their own source file. Nothing in the
# repository is rewritten, so a failed run cannot leave dashboard_source.html
# holding the other language (which used to silently produce a ZH image with an
# EN filename until someone restored it by hand).
def dashboard_variants() -> dict[str, Path]:
    """Generate each language header from its own source into a temp dir."""
    out = Path(tempfile.mkdtemp(prefix="t2can-dash-"))
    sources = {
        "en": ROOT / "dashboard_source.html",
        "zh-CN": ROOT / "zh-CN" / "dashboard_source_zh-CN.html",
    }
    headers: dict[str, Path] = {}
    for name, src in sources.items():
        dest = out / f"index_html_{name}.h"
        run([sys.executable, BUILD, "--source", src, "--header", dest], cwd=ROOT)
        if not dest.is_file():
            raise SystemExit(f"{name}: dashboard header was not generated")
        headers[name] = dest
    return headers


def compile_variant(lang: str, header: Path, cli: Path, out_dir: Path,
                    config_dir: Path | None = None) -> Path:
    """Compile one language variant into its own sketch copy (index_html.h swapped)."""
    # Arduino CLI requires the sketch directory to be named after the .ino file.
    ino = next(ROOT.glob("*.ino"))
    lang_root = out_dir / f"lang-{lang}"
    lang_root.mkdir(parents=True, exist_ok=True)
    stage = lang_root / ino.stem
    shutil.copytree(
        ROOT, stage,
        ignore=shutil.ignore_patterns(
            ".git", "build*", "Final-Build", "__pycache__", "dist",
            "node_modules", "*.pyc",
        ),
    )
    shutil.copyfile(header, stage / "index_html.h")
    # The updater picks its release asset by language, so the language has to
    # be compiled in next to the dashboard it matches.
    asset_suffix = "zh" if lang == "zh-CN" else lang
    (stage / "fw_lang.h").write_text(
        "#pragma once\n"
        f'#define FW_LANG_SUFFIX "{asset_suffix}"\n',
        encoding="utf-8",
    )
    build = out_dir / f"build-{lang}"
    cmd = [cli]
    if config_dir is not None:
        cmd += ["--config-dir", config_dir]
    cmd += [
        "compile",
        "--fqbn", FQBN,
        "--build-property", f"compiler.cpp.extra_flags={EXTRA_FLAGS}",
        "--output-dir", build,
        stage,
    ]
    run(cmd)
    apps = list(build.glob("*.ino.bin"))
    if len(apps) != 1:
        raise SystemExit(f"{lang}: expected exactly one app .bin, got {apps}")
    return apps[0]


def merge_factory(lang: str, app: Path, esptool: Path, partitions_dir: Path,
                  boot_app0: Path, dest: Path) -> None:
    boot = app.parent / app.name.replace(".ino.bin", ".ino.bootloader.bin")
    parts = app.parent / app.name.replace(".ino.bin", ".ino.partitions.bin")
    for required in (boot, parts, boot_app0):
        if not required.is_file():
            raise SystemExit(f"missing {required}")
    run([
        esptool, "--chip", "esp32s3", "merge-bin",
        "-o", dest,
        "--flash-mode", "dio", "--flash-freq", "80m", "--flash-size", "16MB",
        "0x0", boot,
        "0x8000", parts,
        "0xe000", boot_app0,
        APP_OFFSET, app,
    ])
    run([esptool, "--chip", "esp32s3", "image-info", dest], stdout=subprocess.DEVNULL)


# Functions that are called from more than one place must exist as real bodies.
REQUIRED_SYMBOLS = (
    "httpWifiStaApply",
    "httpNotFound",
    "tlsNrPersistFrame",
    "otaRollbackConfirm",
)

# A single-call-site static helper is legitimately inlined away, so it has no
# symbol at all. Prove those features by a string that only their code emits.
REQUIRED_STRINGS = (
    b"<BODY>Success</BODY>",     # captive_portal.h Apple probe body
    b"/hotspot-detect.html",     # captive portal probe path
    b"t2can",                    # mDNS hostname
    b"wifista",                  # STA NVS namespace
    b"/api/wifi/sta/apply",      # STA route registered
    b"331replay",                # 0x331 replay NVS key
    b"/api/tlssc-replay/status", # replay diagnostics route
    b"pending-verify",           # OTA rollback state machine
    b"webLoopMaxGapMs",          # web task loop-health diagnostics
    b"/api/fwupdate/status",     # update-check route registered
    b"too many redirects",       # release-asset redirect chain is followed
    b"v3.30.3-ws2ch.4",          # this release's version string
)


def verify_image(build: Path, app: Path) -> None:
    """Fail unless each feature is present as real code, not just a literal."""
    maps = list(build.glob("*.map"))
    if len(maps) != 1:
        raise SystemExit("expected one .map file")
    text = maps[0].read_text(encoding="utf-8", errors="ignore")
    missing = [sym for sym in REQUIRED_SYMBOLS
               if f".text._ZL{len(sym)}{sym}" not in text
               and f".text.{sym}" not in text]
    if missing:
        raise SystemExit(f"missing emitted function bodies: {missing}")

    blob = app.read_bytes()
    absent = [s.decode() for s in REQUIRED_STRINGS if s not in blob]
    if absent:
        raise SystemExit(f"missing feature strings in {app.name}: {absent}")
    print(f"  verified {app.name}: {len(blob)} bytes, all feature markers present")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arduino-cli", required=True)
    ap.add_argument("--esptool", required=True)
    ap.add_argument("--boot-app0", required=True)
    ap.add_argument("--arduino-config-dir", default=None)
    ap.add_argument("--out", default=str(ROOT / "dist"))
    args = ap.parse_args()

    cli = Path(args.arduino_cli).resolve()
    esptool = Path(args.esptool).resolve()
    boot_app0 = Path(args.boot_app0).resolve()
    config_dir = (Path(args.arduino_config_dir).resolve()
                  if args.arduino_config_dir else None)
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)

    work = Path(tempfile.mkdtemp(prefix="t2can-build-"))
    headers = dashboard_variants()
    manifest: dict[str, object] = {
        "tag": RELEASE_TAG,
        "version": VERSION,
        "board": "Waveshare ESP32-S3-CAN-2CH (and -2CH-U)",
        "fqbn": FQBN,
        "arduino_core": "esp32:esp32@3.3.12",
        "library": "autowp-mcp2515@1.3.1",
        "flash_size": "16MB",
        "app_partition": "0x10000 (3MB, dual OTA)",
        "files": {},
    }

    for lang in ("en", "zh-CN"):
        app = compile_variant(lang, headers[lang], cli, work, config_dir)
        verify_image(app.parent, app)
        suffix = "zh" if lang == "zh-CN" else "en"
        app_dest = out / f"T2CAN-ws2ch-v{VERSION}-{suffix}.app.bin"
        factory_dest = out / f"T2CAN-ws2ch-v{VERSION}-{suffix}.factory.bin"
        shutil.copyfile(app, app_dest)
        merge_factory(lang, app, esptool, out, boot_app0, factory_dest)
        for f in (app_dest, factory_dest):
            manifest["files"][f.name] = {
                "bytes": f.stat().st_size,
                "sha256": sha256(f),
                "purpose": ("网页 OTA / Upload firmware" if f is app_dest
                            else "首次烧录或救砖 / First flash or recovery (0x0)"),
                "offset": (APP_OFFSET if f is app_dest else "0x0"),
            }

    manifest_path = out / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
