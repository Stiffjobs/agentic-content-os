#!/usr/bin/env python3
"""Render HTML/SVG social carousel slides to exact-dimension PNGs via headless Chrome/Chromium.

Usage:
    python3 tools/render_carousel.py <dir_or_html> [<dir_or_html2> ...] [--width 1080] [--height 1350]

Works cross-platform (macOS + Linux) with zero third-party Python dependencies:
validates exact output pixel dimensions by parsing the PNG IHDR header directly.
"""
from __future__ import annotations

import argparse
import os
import pathlib
import shutil
import struct
import subprocess
import sys
import tempfile

CHROME_CANDIDATES = [
    os.environ.get("CHROME_BIN", ""),
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    shutil.which("google-chrome") or "",
    shutil.which("chromium") or "",
    shutil.which("chromium-browser") or "",
]


def find_chrome() -> str:
    for path in CHROME_CANDIDATES:
        if path and os.path.exists(path):
            return path
    raise SystemExit(
        "Chrome/Chromium not found. Install Google Chrome/Chromium or set CHROME_BIN=/path/to/chrome."
    )


def collect_html(targets: list[str]) -> list[pathlib.Path]:
    slides: list[pathlib.Path] = []
    for raw in targets:
        p = pathlib.Path(raw).resolve()
        if p.is_dir():
            slides.extend(sorted(p.glob("slide-*.html")))
        elif p.is_file() and p.suffix.lower() == ".html":
            slides.append(p)
        else:
            raise SystemExit(f"Invalid target: {raw}")
    if not slides:
        raise SystemExit("No .html slides found.")
    return slides


def png_dimensions(png_path: pathlib.Path) -> tuple[int, int]:
    header = png_path.read_bytes()[:24]
    if len(header) < 24 or header[:8] != b"\x89PNG\r\n\x1a\n" or header[12:16] != b"IHDR":
        raise RuntimeError(f"Invalid PNG header: {png_path}")
    return struct.unpack(">II", header[16:24])


def render_slide(chrome: str, html_path: pathlib.Path, width: int, height: int) -> pathlib.Path:
    png_path = html_path.with_suffix(".png")
    base_cmd = [
        chrome,
        "--headless=new",
        "--disable-gpu",
        "--no-first-run",
        "--no-default-browser-check",
        "--hide-scrollbars",
        f"--window-size={width},{height}",
        "--force-device-scale-factor=1",
    ]
    with tempfile.TemporaryDirectory(dir=png_path.parent) as work:
        output = pathlib.Path(work) / "slide.png"
        cmd = base_cmd + [
            f"--user-data-dir={work}/profile",
            f"--screenshot={output}",
            html_path.as_uri(),
        ]
        subprocess.run(cmd, check=True, timeout=120, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if not output.exists():
            raise RuntimeError(f"Failed to produce PNG: {output}")
        w, h = png_dimensions(output)
        if (w, h) != (width, height):
            raise RuntimeError(f"{output}: expected {width}x{height}, got {w}x{h}")
        output.replace(png_path)
    size_kb = png_path.stat().st_size / 1024.0
    print(f"OK  {png_path} -> {w}x{h} ({size_kb:.1f} KB)")
    return png_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render HTML/SVG carousel slides to verified PNGs")
    parser.add_argument("targets", nargs="+", help="Directory containing slide-*.html or explicit .html files")
    parser.add_argument("--width", type=int, default=1080)
    parser.add_argument("--height", type=int, default=1350)
    args = parser.parse_args(argv)

    chrome = find_chrome()
    for slide in collect_html(args.targets):
        render_slide(chrome, slide, args.width, args.height)
    return 0


if __name__ == "__main__":
    sys.exit(main())
