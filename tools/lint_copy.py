#!/usr/bin/env python3
"""Config-driven copy hygiene & channel compliance gate for Agentic Content OS.

Usage:
    python3 tools/lint_copy.py <file.md> [<file2.md> ...] [--config config.json]

Checks:
  1. Optional Traditional Chinese (TW) glyph purity via OpenCC s2tw (when
     `language.strictTraditionalChinese` is true in config.json).
  2. Forbidden regional terms (`language.forbiddenRegionalTerms`).
  3. Banned AI cliches (`language.bannedCliches`).
  4. Forbidden URLs (`brand.forbiddenUrls`, e.g. POST-only endpoints).
  5. Fenced social copy blocks (```threads-root-*, ```threads-reply-1*, ```ig-caption-*):
     - Character cap (`platforms.threads.maxCharsPerPost`)
     - Link-free root / reply-1 rule (`platforms.threads.banUrlInRootAndReply1`)
     - Emoji policy (`language.allowEmojiInCopyBlocks`)
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = REPO_ROOT / "config.json"

URL_RE = re.compile(r"https?://\S+", re.I)
EMOJI_RE = re.compile(
    r"[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u2705\u274C\u2714\u2716]"
)


def load_config(config_path: Path = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    with config_path.open("r", encoding="utf-8") as f:
        return json.load(f)


def find_simplified(text: str, allowed_phrases: list[str] | None = None) -> dict[str, int]:
    """Return {char: count} for glyphs OpenCC s2tw maps to a different form."""
    try:
        from opencc import OpenCC
    except ImportError as exc:
        raise RuntimeError(
            "language.strictTraditionalChinese is enabled, but 'opencc' is not installed. "
            "Install via `pip install opencc-python-reimplemented` or disable strictTraditionalChinese in config.json."
        ) from exc

    converter = OpenCC("s2tw")
    phrases = [p for p in (allowed_phrases or []) if p]
    flags: dict[str, int] = defaultdict(int)
    for line in text.splitlines():
        masked = line
        for phrase in phrases:
            if phrase in masked:
                masked = masked.replace(phrase, " " * len(phrase))
        conv = converter.convert(masked)
        if conv == masked:
            continue
        sm = difflib.SequenceMatcher(None, masked, conv)
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                continue
            src = masked[i1:i2]
            dst = conv[j1:j2]
            if len(src) == len(dst):
                for a, b in zip(src, dst):
                    if a != b and "\u4e00" <= a <= "\u9fff":
                        flags[a] += 1
            else:
                for a in src:
                    if "\u4e00" <= a <= "\u9fff":
                        flags[a] += 1
    return dict(flags)


def with_context(text: str, needle: str, n: int = 2) -> list[str]:
    out = []
    for m in list(re.finditer(re.escape(needle), text, re.I))[:n]:
        i = m.start()
        out.append(text[max(0, i - 14): i + len(needle) + 14].replace("\n", " "))
    return out


def find_terms(text: str, terms: list[str]) -> list[str]:
    lower = text.lower()
    hits = []
    for term in terms:
        if not term:
            continue
        if term.lower() in lower:
            hits.append(term)
    return hits


def check_file(path: Path, cfg: dict[str, Any]) -> bool:
    text = path.read_text(encoding="utf-8")
    lang_cfg = cfg.get("language", {})
    brand_cfg = cfg.get("brand", {})
    threads_cfg = cfg.get("platforms", {}).get("threads", {})

    ok = True
    print(f"\n### {path}")

    # 1. Optional Traditional Chinese glyph audit
    if lang_cfg.get("strictTraditionalChinese", False):
        tw_ok = lang_cfg.get("twAllowedVariants", {})
        tw_phrases = lang_cfg.get("twAllowedPhrases", [])
        all_simp = find_simplified(text, allowed_phrases=tw_phrases)
        simp = {ch: n for ch, n in all_simp.items() if ch not in tw_ok}
        allowed = {ch: n for ch, n in all_simp.items() if ch in tw_ok}
        if allowed:
            print("  [NOTE] Allowed TW-standard variants:")
            for ch, n in sorted(allowed.items()):
                print(f"    '{ch}' x{n} -- {tw_ok[ch]}")
        if simp:
            ok = False
            print("  [FAIL] Simplified-form glyphs:")
            for ch, n in sorted(simp.items()):
                print(f"    '{ch}' x{n} in: {' | '.join(with_context(text, ch))}")
        else:
            print("  [PASS] Zero Simplified-form glyphs (OpenCC s2tw)")

    # 2. Forbidden regional terms & banned AI cliches
    for label, terms in (
        ("Forbidden regional terms", lang_cfg.get("forbiddenRegionalTerms", [])),
        ("Banned AI cliches", lang_cfg.get("bannedCliches", [])),
    ):
        hits = find_terms(text, terms)
        if hits:
            ok = False
            print(f"  [FAIL] {label}: {hits}")
        else:
            print(f"  [PASS] No {label.lower()}")

    # 3. Forbidden URLs
    forbidden_urls = brand_cfg.get("forbiddenUrls", [])
    bad_url_hits = []
    for bad in forbidden_urls:
        pat = re.compile(re.escape(bad.rstrip("/")) + r"/?(?=$|[\s?#)\]」』,。])", re.I)
        if pat.search(text):
            bad_url_hits.append(bad)
    if bad_url_hits:
        ok = False
        print(f"  [FAIL] Forbidden URLs found: {bad_url_hits}")
    else:
        print("  [PASS] No forbidden URLs")

    # 4. Fenced social copy blocks
    max_chars = int(threads_cfg.get("maxCharsPerPost", 500))
    ban_root_links = bool(threads_cfg.get("banUrlInRootAndReply1", True))
    blocks = re.findall(r"```((?:threads|ig|x|linkedin)[a-z0-9_-]*)\n(.*?)\n[ \t]*```", text, re.S | re.I)
    for name, body in blocks:
        body_clean = body.strip()
        n = len(body_clean)
        links = URL_RE.findall(body_clean)
        line = f"  [BLOCK] {name}: {n} chars"
        lname = name.lower()
        if "threads" in lname:
            if n >= max_chars:
                ok = False
                line += f" [FAIL >={max_chars}]"
            elif n > int(max_chars * 0.8):
                line += f" [WARN >{int(max_chars * 0.8)}]"
            else:
                line += f" [OK <{max_chars}]"
            if ban_root_links and ("root" in lname or "reply-1" in lname or "reply1" in lname) and links:
                ok = False
                line += f" [FAIL links={len(links)} in link-free block]"
            else:
                line += f" links={len(links)}"
        print(line)

    # 5. Emoji check inside copy blocks
    if not lang_cfg.get("allowEmojiInCopyBlocks", False):
        combined_blocks = "".join(body for _, body in blocks)
        emojis = EMOJI_RE.findall(combined_blocks)
        if emojis:
            ok = False
            print(f"  [FAIL] Emojis in copy blocks: {sorted(set(emojis))}")
        else:
            print("  [PASS] Zero emojis in copy blocks")

    print(f"  => {'PASS' if ok else 'FAIL'}")
    return ok


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Config-driven copy hygiene linter")
    parser.add_argument("files", nargs="+", type=Path, help="Draft markdown/text files to check")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH)
    args = parser.parse_args(argv)

    cfg = load_config(args.config)
    results = []
    for p in args.files:
        if not p.exists():
            print(f"ERROR: file not found: {p}", file=sys.stderr)
            return 2
        results.append(check_file(p, cfg))

    if all(results):
        print("\nALL FILES PASS COPY HYGIENE GATE")
        return 0
    print("\nGATE FAILED -- fix flagged issues before staging or publishing.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
