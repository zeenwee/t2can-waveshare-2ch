#!/usr/bin/env python3
"""Assemble the GitHub Pages tree (web/) from the installer, showcase and demo.

`web/` is published to the `gh-pages` branch and is also served from the
repository root of that branch, so every link here is relative:
  /            installer (ESP Web Tools)
  /demo/       feature showcase (index.html, index-en.html)
  /demo/dashboard.html  offline dashboard mock
"""
from __future__ import annotations

import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
DEMO = WEB / "demo"


def run(script: str, *args: str) -> None:
    subprocess.run([sys.executable, str(ROOT / "tools" / script), *args],
                   check=True, cwd=ROOT)


def main() -> None:
    run("build_showcase.py")
    run("build_demo_preview.py", str(DEMO / "dashboard.html"), "--lang", "zh")
    run("build_demo_preview.py", str(DEMO / "dashboard-en.html"), "--lang", "en")
    (DEMO / "index.html").write_text(
        (DEMO / "index.html").read_text(encoding="utf-8")
        .replace('href="dashboard.html"', 'href="dashboard.html"'),
        encoding="utf-8")
    for name in ("index.html", "index-en.html"):
        path = DEMO / name
        print(f"{path.relative_to(ROOT)}: {path.stat().st_size} bytes")


if __name__ == "__main__":
    main()
