#!/usr/bin/env python3
"""Build an offline dashboard preview from the current production source."""

import argparse
import base64
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]





def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--lang", choices=("en", "zh"), default="en")
    args = parser.parse_args()

    src = (ROOT / "dashboard_source.html" if args.lang == "en"
           else ROOT / "zh-CN" / "dashboard_source_zh-CN.html")
    html = src.read_text(encoding="utf-8")
    for filename, url in (
        ("geist-latin.woff2", "/fonts/geist-lab.woff2"),
        ("geist-mono-latin.woff2", "/fonts/geist-mono-lab.woff2"),
    ):
        data = base64.b64encode((ROOT / "fonts" / filename).read_bytes()).decode("ascii")
        html = html.replace(url, "data:font/woff2;base64," + data)

    # Prefer the offline shim that ships with the published demo; it implements
    # the full current API surface. Fall back to the older simulator.
    shim_path = ROOT / "tools" / "demo_api_snippet.js"
    mock = (shim_path if shim_path.is_file()
            else ROOT / "tools" / "v38_preview_mock.js").read_text(encoding="utf-8")
    # The preview sidebar is gone. It injected an "AP state" control that
    # the firmware never had, which made the demo look different from the
    # product. The page now starts at the real first-boot setup instead.
    html = html.replace(
        "</head>",
        '<script id="v38-production-preview-api">\n' + mock + "</script>\n</head>",
        1,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(html, encoding="utf-8")
    print(f"preview={args.output} bytes={args.output.stat().st_size}")


if __name__ == "__main__":
    main()
