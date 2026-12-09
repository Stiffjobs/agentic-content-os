#!/usr/bin/env python3
"""Config-Driven Offline Creative Simulator, Hard Gate, Tournament & Real-to-Sim Calibration CLI.

Commands:
    python3 tools/eval_creative.py check <draft.md> [--platform threads|ig_reel|ig_carousel] [--account official|secondary] [--json]
    python3 tools/eval_creative.py tournament <file1.md> [<file2.md> ...] [--top 2] [--llm-judge] [--fast]
    python3 tools/eval_creative.py calibrate [--platform all|threads|ig] [--llm-judge] [--fast] [--write]
    python3 tools/eval_creative.py log-outcome --id <id> --file <draft.md> --verdict <HIT|ITERATE|FLOP> --views N [...]

Implements the Real-to-Sim-to-Real inner loop:
  1. Hard Gates + 5-Dimension Empirical Scorer (0-100) driven by `config.json`.
  2. Optional Blind Pairwise LLM Judge (with A/B order-swap bias cancellation)
     invoking any local CLI configured in `config.json` -> `llmJudge.commandTemplate`.
  3. Real-to-Sim Calibration (`calibrate`): benchmarks deterministic & LLM judges
     against published HIT vs FLOP pairs in `state/creative_eval_gold.json`.
  4. Outcome Logging (`log-outcome`): records finalized 48h+ post telemetry (Zero PII).
"""
from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = REPO_ROOT / "config.json"
DEFAULT_GOLD_PATH = REPO_ROOT / "state" / "creative_eval_gold.json"

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lint_copy import find_simplified, find_terms, load_config  # noqa: E402

PII_PATTERNS = [
    re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    re.compile(r"\bcus_[A-Za-z0-9]{8,}\b"),
    re.compile(r"\bsub_[A-Za-z0-9]{8,}\b"),
]
URL_RE = re.compile(r"https?://\S+", re.I)
EMOJI_RE = re.compile(
    r"[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u2705\u274C\u2714\u2716]"
)
CONCRETE_ANCHOR_RE = re.compile(
    r"(?:\d+%|\d+x|\$\d+|\d+\s*(?:steps?|days?|hours?|mins?|sec|posts?|slides?|tools?|accounts?|步|個|次|天|小時|秒|倍|篇|套|人|組|平台)|NT\$[\d,]+)",
    re.I,
)
DM_KEYWORD_RE = re.compile(
    r"(?:comment|reply|留言)\s*[「『\"'‘]([A-Za-z0-9_\u4e00-\u9fff-]{1,20})[」』\"'’]",
    re.I,
)
QUESTION_CUES = ("?", "？")


@dataclass
class CreativeCandidate:
    id: str
    platform: str  # "threads" | "ig_reel" | "ig_carousel"
    account: str = "official"
    format: str = "text_chain"  # "text_chain" | "carousel" | "video_announcement" | "voiced_reel" | "silent_reel" | "static_carousel" | "hl08_wireframe"
    root: str = ""
    reply1: str = ""
    reply2: str = ""
    duration_sec: float | None = None
    voiced: bool | None = None
    custom_cover: bool | None = None
    dm_keyword: str | None = None
    dm_offers_freebie: bool | None = None
    paid_ad: bool = False
    source_path: str | None = None

    @property
    def full_text(self) -> str:
        parts = [p.strip() for p in (self.root, self.reply1, self.reply2) if p and p.strip()]
        return "\n\n---\n\n".join(parts)

    @property
    def first_line(self) -> str:
        for line in self.root.splitlines():
            s = line.strip()
            if s:
                return s
        return ""


@dataclass
class EvalResult:
    candidate_id: str
    platform: str
    account: str
    passed_hard_gates: bool
    hard_failures: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    subscores: dict[str, float] = field(default_factory=dict)
    total_score: float = 0.0
    rewrite_suggestions: list[str] = field(default_factory=list)


def check_zero_pii(text: str, label: str = "input") -> list[str]:
    hits = []
    for pat in PII_PATTERNS:
        if pat.search(text):
            hits.append(f"PII_DETECTED in {label}")
    return hits


def load_gold(gold_path: Path = DEFAULT_GOLD_PATH) -> dict[str, Any]:
    with gold_path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_gold(data: dict[str, Any], gold_path: Path = DEFAULT_GOLD_PATH) -> None:
    serialized = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if check_zero_pii(serialized, str(gold_path)):
        raise ValueError(f"Zero-PII violation detected when writing {gold_path}")
    gold_path.parent.mkdir(parents=True, exist_ok=True)
    gold_path.write_text(serialized, encoding="utf-8")


def item_to_candidate(item: dict[str, Any]) -> CreativeCandidate:
    return CreativeCandidate(
        id=str(item["id"]),
        platform=str(item["platform"]),
        account=str(item.get("account", "official")),
        format=str(item.get("format", "text_chain" if item["platform"] == "threads" else "voiced_reel")),
        root=str(item.get("root", "")),
        reply1=str(item.get("reply1", "")),
        reply2=str(item.get("reply2", "")),
        duration_sec=item.get("durationSec"),
        voiced=item.get("voiced"),
        custom_cover=item.get("customCover"),
        dm_keyword=item.get("dmKeyword"),
        dm_offers_freebie=item.get("dmOffersFreebie"),
        paid_ad=bool(item.get("paidAd", False)),
    )


def _strip_blockquote(text: str) -> str:
    return "\n".join(re.sub(r"^\s*>\s?", "", line) for line in text.splitlines()).strip()


def parse_draft_markdown(
    path: Path,
    platform_override: str | None = None,
    account_override: str | None = None,
    duration_override: float | None = None,
    voiced_override: bool | None = None,
    custom_cover_override: bool | None = None,
    paid_ad_override: bool = False,
    format_override: str | None = None,
) -> list[CreativeCandidate]:
    """Parse one markdown draft (or multi-candidate tournament file)."""
    raw = path.read_text(encoding="utf-8")
    variant_splits = re.split(r"(?m)^##\s+(?:Candidate|Variant|變體|候選)\s+([^\n]+)$", raw)
    if len(variant_splits) > 2:
        candidates: list[CreativeCandidate] = []
        for i in range(1, len(variant_splits), 2):
            label = variant_splits[i].strip()
            body = variant_splits[i + 1]
            slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", label).strip("_").lower() or f"cand_{i // 2 + 1}"
            candidates.append(
                _parse_single_section(
                    body,
                    default_id=f"{path.stem}:{slug}",
                    source_path=str(path),
                    platform_override=platform_override,
                    account_override=account_override,
                    duration_override=duration_override,
                    voiced_override=voiced_override,
                    custom_cover_override=custom_cover_override,
                    paid_ad_override=paid_ad_override,
                    format_override=format_override,
                )
            )
        return candidates

    return [
        _parse_single_section(
            raw,
            default_id=path.stem,
            source_path=str(path),
            platform_override=platform_override,
            account_override=account_override,
            duration_override=duration_override,
            voiced_override=voiced_override,
            custom_cover_override=custom_cover_override,
            paid_ad_override=paid_ad_override,
            format_override=format_override,
        )
    ]


def _parse_single_section(
    raw: str,
    default_id: str,
    source_path: str,
    platform_override: str | None = None,
    account_override: str | None = None,
    duration_override: float | None = None,
    voiced_override: bool | None = None,
    custom_cover_override: bool | None = None,
    paid_ad_override: bool = False,
    format_override: str | None = None,
) -> CreativeCandidate:
    blocks = re.findall(r"```([a-zA-Z0-9_-]*)\n(.*?)\n[ \t]*```", raw, re.S)

    threads_root = threads_r1 = threads_r2 = ig_caption = dm_message = first_plain_block = ""
    for tag, body in blocks:
        t = tag.lower().strip()
        b = body.strip()
        if not b:
            continue
        if not first_plain_block and t in ("", "text", "markdown"):
            first_plain_block = b
        if "threads" in t and "root" in t and not threads_root:
            threads_root = b
        elif "threads" in t and ("reply-1" in t or "reply1" in t) and not threads_r1:
            threads_r1 = b
        elif "threads" in t and ("reply-2" in t or "reply2" in t) and not threads_r2:
            threads_r2 = b
        elif "ig" in t and "caption" in t and not ig_caption:
            ig_caption = b
        elif t in ("dm", "ig-dm", "text") and not dm_message and (ig_caption or "dm" in t):
            dm_message = b

    platform = platform_override
    if not platform:
        if threads_root and not ig_caption:
            platform = "threads"
        elif ig_caption and not threads_root:
            if re.search(r"carousel|輪播|slide-01", raw, re.I) and not re.search(r"reel|\.mp4", raw, re.I):
                platform = "ig_carousel"
            else:
                platform = "ig_reel"
        elif re.search(r"reel|9:16|\.mp4", raw[:500], re.I):
            platform = "ig_reel"
        elif re.search(r"ig_carousel|ig\s+carousel", raw[:500], re.I):
            platform = "ig_carousel"
        else:
            platform = "threads"

    account = account_override or "official"

    root = reply1 = reply2 = ""
    if platform == "threads":
        root, reply1, reply2 = threads_root, threads_r1, threads_r2
        if not root:
            m_root = re.search(r"###\s*Root[^\n]*\n(.*?)(?=\n###|\n---|\Z)", raw, re.S | re.I)
            m_r1 = re.search(r"###\s*Reply\s*1[^\n]*\n(.*?)(?=\n###|\n---|\Z)", raw, re.S | re.I)
            m_r2 = re.search(r"###\s*Reply\s*2[^\n]*\n(.*?)(?=\n###|\n---|\Z)", raw, re.S | re.I)
            if m_root:
                root = _strip_blockquote(m_root.group(1))
            if m_r1:
                reply1 = _strip_blockquote(m_r1.group(1))
            if m_r2:
                reply2 = _strip_blockquote(m_r2.group(1))
        if not root:
            root = first_plain_block or raw.strip()
    else:
        root = ig_caption or first_plain_block or raw.strip()
        reply2 = dm_message

    duration = duration_override
    if duration is None and platform == "ig_reel":
        m_dur = re.search(r"(?:~|\b)(\d+(?:\.\d+)?)\s*s\b", raw)
        if m_dur:
            val = float(m_dur.group(1))
            if 5.0 <= val <= 300.0:
                duration = val

    voiced = voiced_override
    if voiced is None and platform == "ig_reel":
        if re.search(r"\bsilent\b|無旁白|無聲", raw, re.I):
            voiced = False
        elif re.search(r"\bvoiced\b|voiceover|旁白|tts", raw, re.I):
            voiced = True

    custom_cover = custom_cover_override
    if custom_cover is None and platform == "ig_reel":
        if re.search(r"seg0\.png|frame0\.png|custom\s*cover|自訂封面", raw, re.I):
            custom_cover = True

    paid_ad = paid_ad_override or bool(re.search(r"paid\s*ad|meta\s*ads", raw[:500], re.I))

    fmt = format_override
    if not fmt:
        if platform == "threads":
            if re.search(r"video\s*announcement|影片公告", raw[:500], re.I):
                fmt = "video_announcement"
            elif re.search(r"carousel|slide-01|輪播|\b[567]\s*slides?\b", raw[:700], re.I):
                fmt = "carousel"
            else:
                fmt = "text_chain"
        elif platform == "ig_carousel":
            fmt = "static_carousel"
        else:
            if re.search(r"hl-?08|wireframe", raw[:600], re.I):
                fmt = "hl08_wireframe"
            elif voiced is False:
                fmt = "silent_reel"
            else:
                fmt = "voiced_reel"

    m_kw = DM_KEYWORD_RE.search(root)
    dm_kw = m_kw.group(1).strip() if m_kw else None

    return CreativeCandidate(
        id=default_id,
        platform=platform,
        account=account,
        format=fmt,
        root=root,
        reply1=reply1,
        reply2=reply2,
        duration_sec=duration,
        voiced=voiced,
        custom_cover=custom_cover,
        dm_keyword=dm_kw,
        paid_ad=paid_ad,
        source_path=source_path,
    )


def evaluate_candidate(c: CreativeCandidate, cfg: dict[str, Any]) -> EvalResult:
    """Stage 1: Config-Driven Hard Gates + Empirical 5-Dimension Scorer (0-100)."""
    hard_failures: list[str] = []
    warnings: list[str] = []
    suggestions: list[str] = []

    brand_cfg = cfg.get("brand", {})
    lang_cfg = cfg.get("language", {})
    score_cfg = cfg.get("scoring", {})
    plat_cfg = cfg.get("platforms", {})

    all_text = c.full_text
    root = c.root.strip()
    first_line = c.first_line
    lower_all = all_text.lower()
    lower_root = root.lower()
    lower_first = first_line.lower()

    # ── Global Hard Gates ──
    hard_failures.extend(check_zero_pii(all_text, c.id))

    simp: dict[str, int] = {}
    if lang_cfg.get("strictTraditionalChinese", False):
        tw_ok = lang_cfg.get("twAllowedVariants", {})
        simp = {ch: n for ch, n in find_simplified(all_text).items() if ch not in tw_ok}
        if simp:
            hard_failures.append(f"SIMPLIFIED_GLYPHS: {sorted(simp.keys())[:8]}")
            suggestions.append("Fix Simplified glyphs to Taiwan Traditional Chinese (run tools/lint_copy.py).")

    regional_hits = find_terms(all_text, lang_cfg.get("forbiddenRegionalTerms", []))
    if regional_hits:
        hard_failures.append(f"FORBIDDEN_REGIONAL_TERMS: {regional_hits}")
        suggestions.append(f"Replace forbidden regional terms: {regional_hits}.")

    cliche_hits = find_terms(all_text, lang_cfg.get("bannedCliches", []))
    if cliche_hits:
        hard_failures.append(f"BANNED_AI_CLICHES: {cliche_hits}")
        suggestions.append(f"Remove banned AI cliches: {cliche_hits}.")

    opener_dilutions = find_terms(root[:140], lang_cfg.get("bannedHookOpenerDilutions", []))
    farm_hits = find_terms(all_text, lang_cfg.get("bannedFarmAndFluffTerms", []))
    dilution_hits = opener_dilutions + farm_hits
    if dilution_hits:
        hard_failures.append(f"HOOK_DILUTION_BANNED: {dilution_hits}")
        suggestions.append(f"Remove polite hook dilutions or hype fluff: {dilution_hits}.")

    for bad_url in brand_cfg.get("forbiddenUrls", []):
        pat = re.compile(re.escape(bad_url.rstrip("/")) + r"/?(?=$|[\s?#)\]」』,。])", re.I)
        if pat.search(all_text):
            hard_failures.append(f"FORBIDDEN_URL: {bad_url}")
            suggestions.append(f"Replace forbidden URL {bad_url} with an HTTP 200 human-readable route.")

    monthly_anchor = str(brand_cfg.get("monthlyPriceAnchor", "")).strip()
    yearly_prices = brand_cfg.get("yearlyPricesToAvoidLeading", [])
    if yearly_prices and find_terms(all_text, yearly_prices) and (
        not monthly_anchor or monthly_anchor.lower() not in lower_all
    ):
        hard_failures.append("YEARLY_LEAD_WITHOUT_MONTHLY: mentions yearly price without monthly anchor")
        suggestions.append(f"Lead with monthly anchor ({monthly_anchor or 'monthly pricing'}) instead of annual upfront.")

    brand_name = str(brand_cfg.get("name", "")).strip()
    self_openers = score_cfg.get("selfCentricOpeners", [])
    pricing_tokens = score_cfg.get("pricingBrochureTokens", [])
    self_centric_hit = bool(find_terms(root[:140], self_openers))
    brand_in_root = bool(brand_name and brand_name.lower() in lower_root)
    pricing_count_root = len(find_terms(root, pricing_tokens))

    # ── Platform Hard Gates ──
    if c.platform == "threads":
        tcfg = plat_cfg.get("threads", {})
        if tcfg.get("banVideoAnnouncements", True) and c.format == "video_announcement":
            hard_failures.append("THREADS_VIDEO_ANNOUNCEMENT: announcement videos underperform on Threads")
            suggestions.append("Switch Threads root from announcement video to a visual carousel or sharp text hook.")
        if tcfg.get("banUrlInRootAndReply1", True) and (URL_RE.search(root) or URL_RE.search(c.reply1)):
            hard_failures.append("THREADS_URL_IN_ROOT_OR_REPLY1: external URL suppresses feed reach")
            suggestions.append("Move all external URLs strictly into Reply 2 (keep Root and Reply 1 link-free).")
        max_chars = int(tcfg.get("maxCharsPerPost", 500))
        for idx, blk in enumerate((root, c.reply1, c.reply2)):
            if blk and len(blk) >= max_chars:
                hard_failures.append(f"THREADS_OVER_CHAR_CAP: part {idx} has {len(blk)} chars (>={max_chars})")
                suggestions.append(f"Trim part {idx + 1} under {max_chars} chars.")
        if tcfg.get("readerFirstOfficialRoot", True) and c.account == "official":
            if self_centric_hit or (brand_in_root and pricing_count_root >= 2):
                hard_failures.append("THREADS_SELF_CENTRIC_ROOT: Reader-First Gate violated (brand/pricing pitch in root)")
                suggestions.append("Remove brand/pricing pitch from Root; lead with reader pain and save soft mention for Reply 2.")
        elif self_centric_hit:
            hard_failures.append("THREADS_SELF_CENTRIC_OPENER: opens with company/product announcement")

    elif c.platform == "ig_carousel":
        icfg = plat_cfg.get("ig_carousel", {})
        if not c.paid_ad and not icfg.get("allowOrganic", False):
            hard_failures.append("IG_ORGANIC_STATIC_CAROUSEL: static IG carousels reserved for Paid Ads")
            suggestions.append("Use a voiced <=60s Reel for organic IG, or mark --paid-ad for paid campaigns.")

    elif c.platform == "ig_reel":
        rcfg = plat_cfg.get("ig_reel", {})
        if rcfg.get("requireVoiced", True) and (c.voiced is False or c.format == "silent_reel"):
            hard_failures.append("IG_SILENT_REEL: silent reels underperform voiced explainers")
            suggestions.append("Add clear human/TTS voiceover instead of silent motion clips.")
        max_dur = float(rcfg.get("maxDurationSec", 65))
        if c.duration_sec is not None and c.duration_sec > max_dur and c.format != "hl08_wireframe":
            hard_failures.append(f"IG_REEL_TOO_LONG: {c.duration_sec:.1f}s > {max_dur:.0f}s cap")
            suggestions.append(f"Tighten Reel runtime under {max_dur:.0f}s.")
        max_dm = int(rcfg.get("maxDmChars", 640))
        if c.reply2 and len(c.reply2.strip()) > max_dm:
            hard_failures.append(f"IG_DM_OVER_LIMIT: DM text is {len(c.reply2.strip())} chars (>{max_dm})")
            suggestions.append(f"Shorten DM copy below {max_dm} chars.")

    # ── Empirical 5-Dimension Scoring (0-100) ──
    # 1. scroll_stop_bite (0-25)
    bite = 8.0
    if first_line:
        if len(first_line) <= 95:
            bite += 4.0
        else:
            bite -= 3.0
            warnings.append(f"LONG_LINE1: opening line is {len(first_line)} chars")
        if any(m.lower() in lower_first for m in score_cfg.get("hardHookMarkers", [])):
            bite += 7.0
        else:
            suggestions.append("Strengthen Line 1 verb force with a hard imperative or tension hook.")
        if CONCRETE_ANCHOR_RE.search(root[:200]):
            bite += 6.0
        else:
            warnings.append("WEAK_CONCRETE_ANCHOR: opening lacks a specific number, artifact, or proof anchor")
            suggestions.append("Add a concrete number, metric, or specific artifact in the first 2 lines.")
    if self_centric_hit:
        bite -= 14.0
    if dilution_hits:
        bite -= 8.0
    bite = max(0.0, min(25.0, bite))

    # 2. reader_first_value (0-25)
    rfv = 12.0
    if c.platform == "threads":
        if not brand_in_root:
            rfv += 7.0
        elif c.account == "official":
            rfv -= 8.0
            warnings.append("BRAND_IN_OFFICIAL_ROOT: cold readers bounce on early brand pitches")
        if pricing_count_root >= 3:
            rfv -= 8.0
            warnings.append("PRICING_WALL_IN_ROOT: root reads like a pricing brochure")
        if re.search(r"(?:^|\n)\s*(?:1\.|1/|①|- )", c.reply1 or root):
            rfv += 4.0
        if c.format == "carousel":
            rfv += 5.0
    else:
        freebie_nouns = score_cfg.get("freebieNouns", [])
        offers_freebie = c.dm_offers_freebie
        if offers_freebie is None:
            offers_freebie = bool(find_terms(root, freebie_nouns))
        if offers_freebie:
            rfv += 9.0
        else:
            rfv -= 7.0
            warnings.append("NO_STEALABLE_FREEBIE: IG CTA should offer a concrete checklist/kit/template first")
            suggestions.append("Lead the Comment-to-DM CTA with a concrete free artifact; bridge to product in DM step 2.")
        if re.search(r"\b(?:checklist|template|kit|steps?|avoid|save|清單|腳本|範本|避坑|步驟)\b", lower_root):
            rfv += 4.0
    rfv = max(0.0, min(25.0, rfv))

    # 3. format_fit (0-20)
    fmt_score = 16.0
    if c.platform == "threads":
        tcfg = plat_cfg.get("threads", {})
        if c.format == "video_announcement":
            fmt_score = 0.0
        elif c.format == "carousel":
            fmt_score = 20.0
        else:
            lo = int(tcfg.get("idealRootMinChars", 80))
            hi = int(tcfg.get("idealRootMaxChars", 320))
            if lo <= len(root) <= hi:
                fmt_score += 4.0
            elif len(root) > hi + 80:
                fmt_score -= 4.0
        if URL_RE.search(root) or URL_RE.search(c.reply1):
            fmt_score -= 10.0
    elif c.platform == "ig_carousel":
        fmt_score = 16.0 if c.paid_ad else 2.0
    elif c.platform == "ig_reel":
        if c.voiced is False or c.format == "silent_reel":
            fmt_score -= 12.0
        elif c.voiced is True:
            fmt_score += 2.0
        if c.duration_sec is not None:
            max_dur = float(plat_cfg.get("ig_reel", {}).get("maxDurationSec", 65))
            if c.duration_sec <= max_dur:
                fmt_score += 2.0
            elif c.format != "hl08_wireframe":
                fmt_score -= 10.0
        if c.custom_cover is False:
            fmt_score -= 4.0
            warnings.append("MISSING_CUSTOM_COVER: attach high-contrast Frame-0 cover image")
    fmt_score = max(0.0, min(20.0, fmt_score))

    # 4. conversion_mechanic (0-15)
    conv = 7.0
    if c.platform == "threads":
        if any(q in (root + "\n" + c.reply2) for q in QUESTION_CUES):
            conv += 4.0
        else:
            warnings.append("NO_CONVERSATION_QUESTION: add a crisp reader question to spark replies")
        if "utm_source=" in c.reply2 or not URL_RE.search(all_text):
            conv += 2.0
        if not yearly_prices or not find_terms(all_text, yearly_prices) or (
            monthly_anchor and monthly_anchor.lower() in lower_all
        ):
            conv += 2.0
    else:
        kw = c.dm_keyword
        if not kw:
            m_kw = DM_KEYWORD_RE.search(root)
            kw = m_kw.group(1).strip() if m_kw else None
        if kw and " " not in kw and len(kw) <= 10:
            conv += 4.0
        else:
            warnings.append("MISSING_OR_CLUNKY_DM_KEYWORD: use a single short typo-proof keyword")
        if find_terms(root, score_cfg.get("followGateCues", [])):
            conv += 2.0
        if "utm_source=" in c.reply2 or not c.reply2:
            conv += 2.0
    conv = max(0.0, min(15.0, conv))

    # 5. voice_hygiene (0-15)
    hygiene = 15.0
    if simp:
        hygiene -= 8.0
    if regional_hits:
        hygiene -= 6.0
    if cliche_hits:
        hygiene -= 6.0
    if dilution_hits:
        hygiene -= 6.0
    if not lang_cfg.get("allowEmojiInCopyBlocks", False) and EMOJI_RE.search(all_text):
        hygiene -= 3.0
        warnings.append("EMOJI_IN_COPY: remove emojis per config.json")
    hygiene = max(0.0, min(15.0, hygiene))

    total = round(bite + rfv + fmt_score + conv + hygiene, 1)
    return EvalResult(
        candidate_id=c.id,
        platform=c.platform,
        account=c.account,
        passed_hard_gates=len(hard_failures) == 0,
        hard_failures=hard_failures,
        warnings=warnings,
        subscores={
            "scroll_stop_bite": round(bite, 1),
            "reader_first_value": round(rfv, 1),
            "format_fit": round(fmt_score, 1),
            "conversion_mechanic": round(conv, 1),
            "voice_hygiene": round(hygiene, 1),
        },
        total_score=total,
        rewrite_suggestions=list(dict.fromkeys(suggestions)),
    )


# ── Stage 2: Generic Blind Pairwise LLM Judge (Pluggable Local CLI) ──

def _build_judge_system_prompt(cfg: dict[str, Any]) -> str:
    jcfg = cfg.get("llmJudge", {})
    context = jcfg.get("domainContext", "Predict which organic social post performs better.")
    rules = jcfg.get("empiricalRules", [])
    rules_txt = "\n".join(f"- {r}" for r in rules)
    return (
        f"{context}\n\n"
        f"Empirically verified rules (apply strictly):\n{rules_txt}\n\n"
        'Output STRICT JSON ONLY (no markdown fence, no extra text):\n'
        '{"winner": "A" | "B" | "TIE", "confidence": 0.0-1.0, "reason": "one concise sentence"}'
    )


def _format_for_judge(c: CreativeCandidate) -> str:
    meta = [f"platform={c.platform}", f"account={c.account}", f"format={c.format}"]
    if c.duration_sec is not None:
        meta.append(f"duration_sec={c.duration_sec}")
    if c.voiced is not None:
        meta.append(f"voiced={c.voiced}")
    if c.custom_cover is not None:
        meta.append(f"custom_cover={c.custom_cover}")
    if c.dm_keyword:
        meta.append(f"dm_keyword={c.dm_keyword}")
    parts = [f"[Metadata: {', '.join(meta)}]", f"[Root / Caption]\n{c.root.strip()}"]
    if c.reply1.strip():
        parts.append(f"[Reply 1]\n{c.reply1.strip()}")
    if c.reply2.strip():
        parts.append(f"[Reply 2 / DM]\n{c.reply2.strip()}")
    return "\n\n".join(parts)


def _call_llm_judge_once(
    a: CreativeCandidate,
    b: CreativeCandidate,
    cfg: dict[str, Any],
    model_override: str | None = None,
) -> dict[str, Any]:
    jcfg = cfg.get("llmJudge", {})
    cmd_template = jcfg.get("commandTemplate")
    if not cmd_template or not isinstance(cmd_template, list):
        raise RuntimeError("config.json missing llmJudge.commandTemplate list.")

    model = model_override or str(jcfg.get("defaultModel", ""))
    system_prompt = _build_judge_system_prompt(cfg)
    cmd = [
        token.replace("{model}", model).replace("{system}", system_prompt)
        for token in cmd_template
    ]
    exe = shutil.which(cmd[0]) or (cmd[0] if Path(cmd[0]).exists() else "")
    if not exe:
        raise RuntimeError(
            f"LLM judge CLI '{cmd[0]}' not found in PATH. Configure llmJudge.commandTemplate in config.json "
            "or run without --llm-judge for deterministic-only mode."
        )
    cmd[0] = exe

    prompt = (
        "Compare Post A and Post B blindly (ignore IDs) and predict which performs better organically.\n\n"
        f"=== POST A ===\n{_format_for_judge(a)}\n\n"
        f"=== POST B ===\n{_format_for_judge(b)}\n\n"
        'Return strict JSON: {"winner": "A" | "B" | "TIE", "confidence": 0.0-1.0, "reason": "..."}'
    )
    proc = subprocess.run(cmd, input=prompt, text=True, capture_output=True, timeout=90, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"LLM judge CLI failed (exit {proc.returncode}): {proc.stderr.strip()[:300]}")
    m = re.search(r"\{.*\}", proc.stdout.strip(), re.S)
    if not m:
        raise RuntimeError(f"Non-JSON response from judge: {proc.stdout.strip()[:200]}")
    parsed = json.loads(m.group(0))
    winner = str(parsed.get("winner", "TIE")).upper()
    if winner not in ("A", "B", "TIE"):
        winner = "TIE"
    return {
        "winner": winner,
        "confidence": float(parsed.get("confidence", 0.5)),
        "reason": str(parsed.get("reason", "")).strip(),
    }


def blind_pairwise_judge(
    a: CreativeCandidate,
    b: CreativeCandidate,
    cfg: dict[str, Any],
    model_override: str | None = None,
    swap_check: bool = True,
) -> dict[str, Any]:
    """Compare A vs B with optional A/B order swap to cancel LLM position bias."""
    r1 = _call_llm_judge_once(a, b, cfg=cfg, model_override=model_override)
    if not swap_check:
        return r1
    r2 = _call_llm_judge_once(b, a, cfg=cfg, model_override=model_override)
    r2_mapped = {"A": "B", "B": "A", "TIE": "TIE"}[r2["winner"]]
    if r1["winner"] == r2_mapped:
        return {
            "winner": r1["winner"],
            "confidence": round((r1["confidence"] + r2["confidence"]) / 2.0, 2),
            "reason": r1["reason"],
            "swapConsistent": True,
        }
    return {
        "winner": "TIE",
        "confidence": 0.5,
        "reason": f"Order-swap inconsistent (fwd={r1['winner']}, rev={r2_mapped}): {r1['reason']}",
        "swapConsistent": False,
    }


# ── CLI Commands ──

def cmd_check(args: argparse.Namespace, cfg: dict[str, Any]) -> int:
    path = Path(args.file)
    if not path.exists():
        print(f"ERROR: file not found: {path}", file=sys.stderr)
        return 2
    voiced = True if args.voiced else (False if args.silent else None)
    custom_cover = True if args.custom_cover else (False if args.no_custom_cover else None)
    candidates = parse_draft_markdown(
        path,
        platform_override=args.platform,
        account_override=args.account,
        duration_override=args.duration_sec,
        voiced_override=voiced,
        custom_cover_override=custom_cover,
        paid_ad_override=args.paid_ad,
        format_override=args.format,
    )
    results = [evaluate_candidate(c, cfg) for c in candidates]
    if args.json:
        print(json.dumps([asdict(r) for r in results], ensure_ascii=False, indent=2))
    else:
        for r in results:
            status = "PASS" if r.passed_hard_gates else "FAIL (HARD GATE)"
            print(f"\n=== {r.candidate_id} [{r.platform} · {r.account}] => {status} · Score {r.total_score}/100 ===")
            print("  (Note: deterministic score checks copy hygiene/structure only -- verify topic breadth & visual craft separately)")
            print("  Subscores: " + " | ".join(f"{k}={v}" for k, v in r.subscores.items()))
            for f in r.hard_failures:
                print(f"    [FAIL] {f}")
            for w in r.warnings:
                print(f"    [WARN] {w}")
            for s in r.rewrite_suggestions:
                print(f"    -> {s}")
    return 0 if all(r.passed_hard_gates for r in results) else 1


def _platform_bucket(platform: str) -> str:
    return "threads" if platform == "threads" else "ig"


def cmd_calibrate(args: argparse.Namespace, cfg: dict[str, Any]) -> int:
    gold_path = Path(args.gold)
    data = load_gold(gold_path)
    items = data.get("items", [])
    target_pct = float(cfg.get("llmJudge", {}).get("calibrationTargetPct", 80.0))

    buckets: dict[str, dict[str, list[CreativeCandidate]]] = {
        "threads": {"HIT": [], "FLOP": []},
        "ig": {"HIT": [], "FLOP": []},
    }
    for it in items:
        verdict = str(it.get("verdict", "")).upper()
        if verdict not in ("HIT", "FLOP"):
            continue
        b = _platform_bucket(str(it["platform"]))
        if args.platform != "all" and b != args.platform:
            continue
        buckets[b][verdict].append(item_to_candidate(it))

    eval_cache = {
        c.id: evaluate_candidate(c, cfg)
        for groups in buckets.values()
        for lst in groups.values()
        for c in lst
    }

    det_correct = det_total = llm_correct = llm_ties = llm_total = 0
    det_errors: list[dict[str, Any]] = []
    llm_errors: list[dict[str, Any]] = []
    per_bucket_summary: dict[str, Any] = {}

    for b, groups in buckets.items():
        hits, flops = groups["HIT"], groups["FLOP"]
        if not hits or not flops:
            continue
        b_det_ok = b_pairs = b_llm_ok = b_llm_ties = 0
        pairs = [(h, fl) for h in hits for fl in flops]
        print(f"\n### Calibration Bucket: {b.upper()} ({len(hits)} HITs x {len(flops)} FLOPs = {len(pairs)} pairs)")
        for h, fl in pairs:
            rh, rf = eval_cache[h.id], eval_cache[fl.id]
            b_pairs += 1
            det_total += 1
            h_rank = (1 if rh.passed_hard_gates else 0, rh.total_score)
            f_rank = (1 if rf.passed_hard_gates else 0, rf.total_score)
            if h_rank > f_rank:
                b_det_ok += 1
                det_correct += 1
            else:
                det_errors.append({
                    "bucket": b, "hit": h.id, "hitScore": rh.total_score,
                    "flop": fl.id, "flopScore": rf.total_score,
                })

        if args.llm_judge:
            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
                fut_map = {
                    ex.submit(blind_pairwise_judge, h, fl, cfg, args.model, not args.fast): (h, fl)
                    for h, fl in pairs
                }
                for fut in concurrent.futures.as_completed(fut_map):
                    h, fl = fut_map[fut]
                    llm_total += 1
                    res = fut.result()
                    if res["winner"] == "A":
                        b_llm_ok += 1
                        llm_correct += 1
                    else:
                        if res["winner"] == "TIE":
                            b_llm_ties += 1
                            llm_ties += 1
                        llm_errors.append({
                            "bucket": b, "hit": h.id, "flop": fl.id,
                            "predicted": res["winner"], "reason": res["reason"],
                        })

        det_acc = round(100.0 * b_det_ok / b_pairs, 1)
        print(f"  Deterministic Pairwise Accuracy: {b_det_ok}/{b_pairs} ({det_acc}%)")
        entry: dict[str, Any] = {"pairs": b_pairs, "detCorrect": b_det_ok, "detAccuracyPct": det_acc}
        if args.llm_judge:
            llm_acc = round(100.0 * b_llm_ok / b_pairs, 1)
            print(f"  Blind LLM Judge Accuracy: {b_llm_ok}/{b_pairs} ({llm_acc}%, ties={b_llm_ties})")
            entry.update({"llmCorrect": b_llm_ok, "llmTies": b_llm_ties, "llmAccuracyPct": llm_acc})
        per_bucket_summary[b] = entry

    overall_det = round(100.0 * det_correct / max(1, det_total), 1)
    print("\n=== OVERALL CALIBRATION ===")
    status_label = f"CALIBRATED (>={target_pct:.0f}%)" if overall_det >= target_pct else f"DRIFT DETECTED (<{target_pct:.0f}%)"
    print(f"  Deterministic Scorer: {det_correct}/{det_total} ({overall_det}%) -- {status_label}")
    for e in det_errors:
        print(f"    - [{e['bucket']}] HIT {e['hit']} ({e['hitScore']}) vs FLOP {e['flop']} ({e['flopScore']})")

    overall_llm = None
    if args.llm_judge:
        overall_llm = round(100.0 * llm_correct / max(1, llm_total), 1)
        print(f"  Blind LLM Judge: {llm_correct}/{llm_total} ({overall_llm}%, ties={llm_ties})")

    if args.write:
        hist = data.setdefault("calibrationHistory", [])
        hist.append({
            "date": dt.date.today().isoformat(),
            "platformScope": args.platform,
            "detPairs": det_total,
            "detAccuracyPct": overall_det,
            "llmJudgeUsed": bool(args.llm_judge),
            "llmAccuracyPct": overall_llm,
            "buckets": per_bucket_summary,
        })
        data["updatedAt"] = dt.date.today().isoformat()
        save_gold(data, gold_path)
        print(f"  Saved calibration snapshot to {gold_path}")

    return 0 if overall_det >= target_pct else 1


def cmd_tournament(args: argparse.Namespace, cfg: dict[str, Any]) -> int:
    candidates: list[CreativeCandidate] = []
    voiced = True if args.voiced else (False if args.silent else None)
    custom_cover = True if args.custom_cover else (False if args.no_custom_cover else None)
    for f in args.files:
        p = Path(f)
        if not p.exists():
            print(f"ERROR: file not found: {p}", file=sys.stderr)
            return 2
        candidates.extend(
            parse_draft_markdown(
                p,
                platform_override=args.platform,
                account_override=args.account,
                duration_override=args.duration_sec,
                voiced_override=voiced,
                custom_cover_override=custom_cover,
                paid_ad_override=args.paid_ad,
                format_override=args.format,
            )
        )

    if len(candidates) < 2:
        print("ERROR: tournament requires >= 2 candidates.", file=sys.stderr)
        return 2

    scored = [(c, evaluate_candidate(c, cfg)) for c in candidates]
    survivors = sorted([(c, r) for c, r in scored if r.passed_hard_gates], key=lambda x: x[1].total_score, reverse=True)
    disqualified = sorted([(c, r) for c, r in scored if not r.passed_hard_gates], key=lambda x: x[1].total_score, reverse=True)
    llm_points: dict[str, float] = {c.id: 0.0 for c, _ in survivors}

    if args.llm_judge and len(survivors) >= 2:
        pool = survivors[:6]
        match_pairs = [(pool[i][0], pool[j][0]) for i in range(len(pool)) for j in range(i + 1, len(pool))]
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
            fut_map = {
                ex.submit(blind_pairwise_judge, ci, cj, cfg, args.model, not args.fast): (ci, cj)
                for ci, cj in match_pairs
            }
            for fut in concurrent.futures.as_completed(fut_map):
                ci, cj = fut_map[fut]
                res = fut.result()
                if res["winner"] == "A":
                    llm_points[ci.id] += 1.0
                elif res["winner"] == "B":
                    llm_points[cj.id] += 1.0
                else:
                    llm_points[ci.id] += 0.5
                    llm_points[cj.id] += 0.5
        survivors.sort(key=lambda x: (llm_points.get(x[0].id, -1.0), x[1].total_score), reverse=True)

    if args.json:
        print(json.dumps({
            "survivors": [{**asdict(r), "llmPoints": llm_points.get(c.id)} for c, r in survivors],
            "disqualified": [asdict(r) for _, r in disqualified],
        }, ensure_ascii=False, indent=2))
        return 0 if survivors else 1

    print(f"\n=== CREATIVE TOURNAMENT ({len(candidates)} candidates -> {len(survivors)} passed hard gates) ===")
    for rank, (c, r) in enumerate(survivors, start=1):
        tag = " [PICK]" if rank <= args.top else ""
        llm_str = f" | LLM pts={llm_points[c.id]:.1f}" if args.llm_judge else ""
        print(f"  #{rank}{tag} {c.id} -- Score {r.total_score}/100{llm_str}")
        print(f"      Opener: {c.first_line[:80]}")
        print(f"      Subscores: {r.subscores}")
    if disqualified:
        print("\n  Disqualified (Hard Gate Failures):")
        for c, r in disqualified:
            print(f"    [DQ] {c.id} (Score {r.total_score}/100) -- {'; '.join(r.hard_failures)}")
    return 0 if survivors else 1


def cmd_log_outcome(args: argparse.Namespace, cfg: dict[str, Any]) -> int:
    gold_path = Path(args.gold)
    data = load_gold(gold_path)
    items = data.setdefault("items", [])

    path = Path(args.file)
    if not path.exists():
        print(f"ERROR: file not found: {path}", file=sys.stderr)
        return 2

    voiced = True if args.voiced else (False if args.silent else None)
    custom_cover = True if args.custom_cover else (False if args.no_custom_cover else None)
    parsed = parse_draft_markdown(
        path,
        platform_override=args.platform,
        account_override=args.account,
        duration_override=args.duration_sec,
        voiced_override=voiced,
        custom_cover_override=custom_cover,
        paid_ad_override=args.paid_ad,
        format_override=args.format,
    )[0]

    new_item: dict[str, Any] = {
        "id": args.id,
        "date": args.date or dt.date.today().isoformat(),
        "platform": parsed.platform,
        "account": parsed.account,
        "format": parsed.format,
        "postId": args.post_id or "",
        "levers": [s.strip() for s in args.levers.split(",") if s.strip()] if args.levers else [],
        "verdict": args.verdict.upper(),
        "metrics": {
            "views": args.views,
            "reach": args.reach if args.reach is not None else args.views,
            "likes": args.likes,
            "externalReplies": args.external_replies,
            "saves": args.saves,
            "shares": args.shares,
            "dmTriggers": args.dm_triggers,
            "utmClicks": args.utm_clicks,
        },
        "root": parsed.root,
        "reply1": parsed.reply1,
        "reply2": parsed.reply2,
        "notes": args.notes or "",
    }
    if parsed.duration_sec is not None:
        new_item["durationSec"] = parsed.duration_sec
    if parsed.voiced is not None:
        new_item["voiced"] = parsed.voiced
    if parsed.custom_cover is not None:
        new_item["customCover"] = parsed.custom_cover
    if parsed.dm_keyword:
        new_item["dmKeyword"] = parsed.dm_keyword

    idx = next((i for i, it in enumerate(items) if it.get("id") == args.id), None)
    if idx is not None:
        items[idx] = new_item
    else:
        items.append(new_item)
    data["updatedAt"] = dt.date.today().isoformat()
    save_gold(data, gold_path)

    ev = evaluate_candidate(item_to_candidate(new_item), cfg)
    print(f"LOGGED {args.id} ({new_item['verdict']} · views={args.views}) -> {gold_path}")
    print(f"  Offline Eval Score: {ev.total_score}/100 (hard_gates={'PASS' if ev.passed_hard_gates else 'FAIL'})")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Agentic Content OS Creative Simulator & Tournament CLI")
    p.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH)
    sub = p.add_subparsers(dest="command", required=True)

    def add_common(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--platform", choices=["threads", "ig_reel", "ig_carousel"], default=None)
        sp.add_argument("--account", default=None)
        sp.add_argument("--format", default=None)
        sp.add_argument("--duration-sec", type=float, default=None)
        sp.add_argument("--voiced", action="store_true")
        sp.add_argument("--silent", action="store_true")
        sp.add_argument("--custom-cover", action="store_true")
        sp.add_argument("--no-custom-cover", action="store_true")
        sp.add_argument("--paid-ad", action="store_true")

    sp_check = sub.add_parser("check", help="Run hard gates + empirical score on one draft")
    sp_check.add_argument("file")
    add_common(sp_check)
    sp_check.add_argument("--json", action="store_true")
    sp_check.set_defaults(func=cmd_check)

    sp_cal = sub.add_parser("calibrate", help="Benchmark offline scorer & optional LLM judge against HIT/FLOP pairs")
    sp_cal.add_argument("--gold", default=str(DEFAULT_GOLD_PATH))
    sp_cal.add_argument("--platform", choices=["all", "threads", "ig"], default="all")
    sp_cal.add_argument("--llm-judge", action="store_true")
    sp_cal.add_argument("--model", default=None)
    sp_cal.add_argument("--fast", action="store_true")
    sp_cal.add_argument("--write", action="store_true")
    sp_cal.set_defaults(func=cmd_calibrate)

    sp_tourn = sub.add_parser("tournament", help="Rank N candidate drafts and pick top survivors")
    sp_tourn.add_argument("files", nargs="+")
    add_common(sp_tourn)
    sp_tourn.add_argument("--top", type=int, default=2)
    sp_tourn.add_argument("--llm-judge", action="store_true")
    sp_tourn.add_argument("--model", default=None)
    sp_tourn.add_argument("--fast", action="store_true")
    sp_tourn.add_argument("--json", action="store_true")
    sp_tourn.set_defaults(func=cmd_tournament)

    sp_log = sub.add_parser("log-outcome", help="Record a published 48h+ post into Golden Eval dataset")
    sp_log.add_argument("--gold", default=str(DEFAULT_GOLD_PATH))
    sp_log.add_argument("--id", required=True)
    sp_log.add_argument("--file", required=True)
    sp_log.add_argument("--verdict", required=True, choices=["HIT", "ITERATE", "FLOP"])
    sp_log.add_argument("--views", type=int, required=True)
    sp_log.add_argument("--reach", type=int, default=None)
    sp_log.add_argument("--likes", type=int, default=0)
    sp_log.add_argument("--external-replies", type=int, default=0)
    sp_log.add_argument("--saves", type=int, default=0)
    sp_log.add_argument("--shares", type=int, default=0)
    sp_log.add_argument("--dm-triggers", type=int, default=0)
    sp_log.add_argument("--utm-clicks", type=int, default=0)
    sp_log.add_argument("--post-id", default="")
    sp_log.add_argument("--levers", default="")
    sp_log.add_argument("--date", default=None)
    sp_log.add_argument("--notes", default="")
    add_common(sp_log)
    sp_log.set_defaults(func=cmd_log_outcome)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cfg = load_config(args.config)
    return int(args.func(args, cfg))


if __name__ == "__main__":
    sys.exit(main())
