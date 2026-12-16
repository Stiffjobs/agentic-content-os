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
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = REPO_ROOT / "config.json"
DEFAULT_GOLD_PATH = REPO_ROOT / "state" / "creative_eval_gold.json"
DEFAULT_HOOK_LAB_PATH = REPO_ROOT / "HOOK_LAB.md"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import feedback
from content_core import classify_hook_family, extract_opener_stem
from lint_copy import (  # noqa: E402
    find_invisible_chars,
    find_simplified,
    find_structural_ai_tells,
    find_terms,
    load_config,
)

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
    r"(?:\d+(?:,\d+)*%|\d+x|\$[\d,]+|\d+(?:,\d+)*[\s-]*(?:steps?|days?|hours?|mins?|sec|posts?|slides?|tools?|accounts?|words?|步|個|次|天|小時|秒|倍|篇|套|人|組|平台|家|款|字|萬|張|條|週|月)|NT\$[\d,]+)",
    re.I,
)
DM_KEYWORD_RE = re.compile(
    r"(?:comment|reply|留言)\s*[「『\"'‘]([A-Za-z0-9_\u4e00-\u9fff-]{1,20})[」』\"'’]",
    re.I,
)
QUESTION_CUES = ("?", "？")

# Bilingual leading opener stems tracked for rolling repetition cooldown (prevents mode-collapse)
DEFAULT_SCENARIO_HOOK_FAMILIES: dict[str, list[str]] = {
    "launch": ["news_shock", "proof_number", "contrarian_truth"],
    "myth": ["contrarian_truth", "proof_number"],
    "teardown": ["proof_number", "contrarian_truth"],
    "workflow": ["pain_question", "proof_number", "contrarian_truth"],
    "safety_trap": ["imperative_stop", "contrarian_truth"],
    "story": ["contrarian_truth", "proof_number", "pain_question"],
}

# ── IG Caption Fold / Hashtag / One-Ask Linter ──
IG_HASHTAG_CAP = 5
IG_FOLD_DISPLAY_WIDTH = 125
IG_HASHTAG_RE = re.compile(r"(?:^|\s)(#[A-Za-z0-9_\u4e00-\u9fff]+)")
IG_FILLER_HASHTAGS = frozenset({
    "#viral", "#fyp", "#explore", "#explorepage", "#foryou", "#foryoupage",
    "#trending", "#instagood", "#love", "#follow", "#like4like", "#reels",
    "#reelsinstagram", "#viralreels", "#instadaily", "#熱門", "#流量", "#推薦", "#爆紅",
})
IG_ASK_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("dm_keyword", re.compile(r"留言[「『\"']?[^」』\"'\n]{1,16}[」』\"']?|comment\s+(?:the\s+word\s+)?[\"']?[A-Z0-9]{2,}", re.I)),
    ("link_in_bio", re.compile(r"(?:點擊?|去看)?主頁連結|簡介連結|link\s+in\s+(?:my\s+)?bio", re.I)),
    ("save", re.compile(r"(?:先|記得|馬上)?收藏(?:這篇|這支|起來)?|\bsave\s+(?:this|it)\b", re.I)),
    ("share", re.compile(r"(?:轉發|分享)給(?:你的|身邊|朋友|團隊)?|\bshare\s+(?:this|it)\b", re.I)),
)
WEAK_HOOK_BOTTLENECK_FLOOR = 13.0

# ── Pre-TTS Beat Sheet Constants ──
BEAT_EN_WORD_RE = re.compile(r"[A-Za-z0-9$%'’]+")
BEAT_EN_STOPWORDS = frozenset({
    "the", "a", "an", "and", "or", "but", "if", "of", "to", "in", "on", "for",
    "with", "that", "this", "it", "is", "are", "was", "were", "be", "been",
    "you", "your", "i", "my", "me", "we", "our", "they", "them", "he", "she",
    "so", "just", "not", "no", "do", "did", "does", "have", "has", "had",
    "will", "can", "at", "as", "by", "from", "out", "up", "off", "one", "all",
})
BEAT_ZH_STOP_BIGRAMS = frozenset({
    "這個", "那個", "一個", "我們", "你們", "他們", "因為", "所以", "如果", "但是",
    "可以", "就是", "真的", "其實", "今天", "現在", "大家", "什麼", "怎麼", "這樣",
    "只要", "不是", "沒有", "已經", "直接", "自己", "一下", "然後", "時候", "東西",
})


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
    ig_caption_lint: dict[str, Any] | None = None
    hook_family: str = "other"
    opener_stem: str | None = None
    scenario: str | None = None
    scenario_fit: bool | None = None


def load_recent_openers_from_hook_lab(
    hook_lab_path: Path = DEFAULT_HOOK_LAB_PATH,
    platform: str | None = None,
    limit: int = 3,
    profile: str | None = None,
) -> list[str]:
    """Read the last `limit` Hook Summary strings from HOOK_LAB.md active log table."""
    if not hook_lab_path.exists() or limit <= 0:
        return []
    bucket = _platform_bucket(platform) if platform else None
    rows: list[str] = []
    for raw_line in hook_lab_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 5 or not re.match(r"^20\d{2}-\d{2}-\d{2}$", cells[0]):
            continue
        acct_plat = cells[1].lower()
        if profile and f"[{profile}]" not in acct_plat:
            continue
        if bucket == "threads" and "threads" not in acct_plat:
            continue
        if bucket == "ig" and ("ig" not in acct_plat and "instagram" not in acct_plat):
            continue
        hook_summary = cells[4].strip().strip("`")
        if hook_summary and not hook_summary.startswith("*("):
            rows.append(hook_summary)
    return rows[-limit:]


def _display_width(ch: str) -> int:
    return 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1


def ig_visible_fold(text: str, max_width: int = IG_FOLD_DISPLAY_WIDTH) -> tuple[str, bool]:
    s = text.strip()
    width = 0
    out: list[str] = []
    for ch in s:
        w = 1 if ch == "\n" else _display_width(ch)
        if width + w > max_width:
            return "".join(out), True
        out.append(ch)
        width += w
    return "".join(out), False


def lint_ig_caption(
    caption: str,
    keywords: list[str] | None = None,
    fold_width: int = IG_FOLD_DISPLAY_WIDTH,
) -> dict[str, Any]:
    """Lint an Instagram caption: fold window, 5-hashtag cap, filler tags, dead links, one ask, SEO."""
    stripped = caption.strip()
    first_line = next((l.strip() for l in stripped.splitlines() if l.strip()), "")
    fold, truncated = ig_visible_fold(stripped, max_width=fold_width)
    tags = IG_HASHTAG_RE.findall(stripped)
    filler_tags = [t for t in tags if t.lower() in IG_FILLER_HASHTAGS]
    tag_in_fold = any(t in fold for t in tags)
    dead_links = URL_RE.findall(stripped)

    asks: list[str] = []
    for name, pat in IG_ASK_PATTERNS:
        if pat.search(stripped):
            if name == "link_in_bio" and re.search(
                r"(?:還在叫|別再|不要再|kill|stop\s+telling).{0,24}(?:主頁連結|link\s+in\s+bio)",
                stripped,
                re.I,
            ):
                continue
            asks.append(name)

    seo: dict[str, Any] | None = None
    if keywords:
        low = stripped.lower()
        found = [k for k in keywords if k.lower() in low]
        missing = [k for k in keywords if k.lower() not in low]
        seo = {"found": found, "missing": missing}

    return {
        "visibleFold": fold,
        "truncated": truncated,
        "hashtags": tags,
        "hashtagOverCap": len(tags) > IG_HASHTAG_CAP,
        "fillerHashtags": filler_tags,
        "hashtagInFold": tag_in_fold,
        "firstLineTagOrMention": first_line.startswith(("#", "@")),
        "deadLinks": dead_links,
        "asks": asks,
        "competingAsks": len(asks) >= 2,
        "seoKeywords": seo,
    }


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


def evaluate_candidate(
    c: CreativeCandidate,
    cfg: dict[str, Any],
    keywords: list[str] | None = None,
    recent_openers: list[str] | None = None,
    scenario: str | None = None,
) -> EvalResult:
    """Stage 1: Config-Driven Hard Gates + Empirical 5-Dimension Scorer (0-100)."""
    hard_failures: list[str] = []
    warnings: list[str] = []
    suggestions: list[str] = []
    ig_lint: dict[str, Any] | None = None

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

    inv_chars = find_invisible_chars(all_text) if lang_cfg.get("checkInvisibleChars", True) else {}
    if inv_chars:
        hard_failures.append(f"INVISIBLE_UNICODE_CHARS: {list(inv_chars.keys())[:5]}")
        suggestions.append("Strip invisible Unicode format characters (ZWSP/BOM/NBSP) before publishing.")
    structural_tells = find_structural_ai_tells(all_text) if lang_cfg.get("checkStructuralAiTells", True) else []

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

    if c.platform in ("ig_reel", "ig_carousel"):
        ig_lint = lint_ig_caption(root, keywords=keywords)
        if ig_lint["hashtagOverCap"]:
            hard_failures.append(
                f"IG_HASHTAG_OVER_5: {len(ig_lint['hashtags'])} hashtags (cap is {IG_HASHTAG_CAP})"
            )
            suggestions.append(f"Trim hashtags to <= {IG_HASHTAG_CAP} topical tags below the fold.")
        if ig_lint["firstLineTagOrMention"]:
            warnings.append("IG_FIRST_LINE_TAG_OR_MENTION: caption opens on # or @ instead of a hook")
        if ig_lint["fillerHashtags"]:
            warnings.append(f"IG_FILLER_HASHTAGS: generic tags {ig_lint['fillerHashtags'][:4]} add zero signal")
        if ig_lint["hashtagInFold"]:
            warnings.append("IG_HASHTAG_IN_FOLD: move hashtags below the feed fold")
        if ig_lint["deadLinks"]:
            warnings.append("IG_DEAD_LINK_IN_CAPTION: URLs in IG captions are unclickable; move to DM button")
        if ig_lint["competingAsks"]:
            warnings.append(f"IG_COMPETING_ASKS: {len(ig_lint['asks'])} competing CTAs ({', '.join(ig_lint['asks'])}); keep ONE ask")
            suggestions.append("Keep ONE primary CTA in IG captions (prefer single-word Comment-to-DM).")
        seo = ig_lint.get("seoKeywords")
        if seo and seo["missing"]:
            warnings.append(f"IG_SEO_KEYWORDS_MISSING: missing {', '.join(seo['missing'])}")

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
            suggestions.append("Strengthen Line 1 using a context-matched hook family (news-drop, contrarian truth, proof-first, pain question, or imperative stop).")
        if CONCRETE_ANCHOR_RE.search(root[:200]):
            bite += 6.0
        else:
            warnings.append("WEAK_CONCRETE_ANCHOR: opening lacks a specific number, artifact, or proof anchor")
            suggestions.append("Add a concrete number, metric, or specific artifact in the first 2 lines.")
    if self_centric_hit:
        bite -= 14.0
    if dilution_hits:
        bite -= 8.0

    hook_family = classify_hook_family(first_line)
    opener_stem = extract_opener_stem(first_line)
    cooldown_win = int(score_cfg.get("openerStemCooldownWindow", 3))
    max_consec_family = int(score_cfg.get("hookFamilyMaxConsecutive", 2))
    imp_max_in_win = int(score_cfg.get("imperativeStopMaxInWindow", 1))
    stem_repeated = False
    if recent_openers and cooldown_win > 0:
        recent_slice = recent_openers[-cooldown_win:]
        if opener_stem:
            window_stems = [extract_opener_stem(line) for line in recent_slice]
            repeat_count = sum(1 for st in window_stems if st == opener_stem)
            if repeat_count >= 1:
                stem_repeated = True
                bite -= 5.0
                warnings.append(
                    f"REPEATED_OPENER_STEM: opener '{opener_stem}' already used {repeat_count}x in last {len(window_stems)} posts; rotate hook family"
                )
                suggestions.append(
                    f"Opener stem '{opener_stem}' appeared in the last {len(window_stems)} posts; rotate to an unused context-matched hook family."
                )
        if hook_family != "other":
            window_families = [classify_hook_family(line) for line in recent_slice]
            fam_count = sum(1 for f in window_families if f == hook_family)
            consec_hit = (
                max_consec_family > 0
                and len(window_families) >= max_consec_family
                and all(f == hook_family for f in window_families[-max_consec_family:])
            )
            imp_overuse = hook_family == "imperative_stop" and imp_max_in_win >= 0 and fam_count >= imp_max_in_win
            if consec_hit or imp_overuse:
                bite -= 2.0 if stem_repeated else 4.0
                warnings.append(
                    f"REPEATED_HOOK_FAMILY: hook family '{hook_family}' already used {fam_count}x in last {len(window_families)} posts (avoid single-hook mode collapse)"
                )
                suggestions.append(
                    f"Hook family '{hook_family}' is overused in recent posts; switch to another family (news_shock, contrarian_truth, proof_number, or pain_question) matched to this post's scenario."
                )

    norm_scenario = (scenario or "").strip().lower() or None
    scenario_fit: bool | None = None
    if norm_scenario:
        scenario_map = score_cfg.get("scenarioHookFamilies") or DEFAULT_SCENARIO_HOOK_FAMILIES
        allowed_families = scenario_map.get(norm_scenario)
        if isinstance(allowed_families, list) and allowed_families:
            if hook_family in allowed_families:
                scenario_fit = True
                bite += 2.0
            else:
                scenario_fit = False
                bite -= 4.0
                warnings.append(
                    f"SCENARIO_HOOK_MISMATCH: scenario '{norm_scenario}' prefers {allowed_families}, got '{hook_family}'"
                )
                suggestions.append(
                    f"For scenario '{norm_scenario}', rewrite Line 1 using one of {allowed_families} instead of '{hook_family}'."
                )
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
    if inv_chars:
        hygiene -= 6.0
    if structural_tells:
        hygiene -= 2.5
        warnings.append(f"STRUCTURAL_AI_TELLS: {', '.join(structural_tells)}")
        suggestions.append("Rewrite robotic phrasing (e.g. 'not just X, it's Y', uniform bullets, em-dash spam).")
    if not lang_cfg.get("allowEmojiInCopyBlocks", False) and EMOJI_RE.search(all_text):
        hygiene -= 3.0
        warnings.append("EMOJI_IN_COPY: remove emojis per config.json")
    hygiene = max(0.0, min(15.0, hygiene))

    raw_total = bite + rfv + fmt_score + conv + hygiene
    if bite < WEAK_HOOK_BOTTLENECK_FLOOR:
        drag = round((WEAK_HOOK_BOTTLENECK_FLOOR - bite) * 1.25, 1)
        raw_total = max(0.0, raw_total - drag)
        warnings.append(
            f"WEAK_HOOK_BOTTLENECK: scroll_stop_bite={bite:.1f}/25 (<{WEAK_HOOK_BOTTLENECK_FLOOR:.0f}) dragged total by -{drag:.1f}"
        )
        suggestions.append("Hook is too flat (<13/25); rewrite Line 1 before polishing body copy.")

    total = round(raw_total, 1)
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
        ig_caption_lint=ig_lint,
        hook_family=hook_family,
        opener_stem=opener_stem,
        scenario=norm_scenario,
        scenario_fit=scenario_fit,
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

def enforce_hook_gate(result: EvalResult) -> None:
    for warning in result.warnings:
        if warning.startswith(("SCENARIO_HOOK_MISMATCH", "REPEATED_OPENER_STEM", "REPEATED_HOOK_FAMILY")):
            result.hard_failures.append(warning)
            result.passed_hard_gates = False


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
    keywords = [k.strip() for k in (getattr(args, "keywords", "") or "").split(",") if k.strip()] or None
    explicit_recent = [s.strip() for s in (getattr(args, "recent_openers", "") or "").split("|") if s.strip()]
    use_history = not getattr(args, "no_history", False)
    cooldown_win = int(cfg.get("scoring", {}).get("openerStemCooldownWindow", 3))
    scenario = getattr(args, "scenario", None)
    results = []
    for c in candidates:
        if args.profile:
            try:
                platform, _ = feedback.profile_store(cfg, args.profile)
                if platform != ("threads" if c.platform == "threads" else "instagram"):
                    raise feedback.FeedbackError("Wrong profile platform")
            except feedback.FeedbackError as exc:
                print(f"Feedback error: {exc}", file=sys.stderr)
                return 2
        recent = explicit_recent or (
            load_recent_openers_from_hook_lab(platform=c.platform, limit=cooldown_win, profile=args.profile) if use_history else None
        )
        result = evaluate_candidate(c, cfg, keywords=keywords, recent_openers=recent, scenario=scenario)
        if scenario:
            enforce_hook_gate(result)
        results.append(result)
    if args.json:
        print(json.dumps([asdict(r) for r in results], ensure_ascii=False, indent=2))
    else:
        for r in results:
            status = "PASS" if r.passed_hard_gates else "FAIL (HARD GATE)"
            stem_tag = f" · stem={r.opener_stem}" if r.opener_stem else ""
            scen_tag = (
                f" · scenario={r.scenario}({'OK' if r.scenario_fit else 'MISMATCH'})"
                if r.scenario and r.scenario_fit is not None
                else ""
            )
            print(f"\n=== {r.candidate_id} [{r.platform} · {r.account} · {r.hook_family}{stem_tag}{scen_tag}] => {status} · Score {r.total_score}/100 ===")
            print("  (Note: deterministic score checks copy hygiene/structure only -- verify topic breadth & visual craft separately)")
            print("  Subscores: " + " | ".join(f"{k}={v}" for k, v in r.subscores.items()))
            if r.ig_caption_lint:
                lint = r.ig_caption_lint
                tail = " ... more" if lint["truncated"] else " (full visible)"
                print(f"  IG Caption: tags={len(lint['hashtags'])}/{IG_HASHTAG_CAP} | asks={lint['asks'] or ['none']} | fold={tail.strip()}")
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
        b_drift = b_pairs >= 4 and det_acc < target_pct
        b_flag = f" -- DRIFT DETECTED (<{target_pct:.0f}%)" if b_drift else ""
        print(f"  Deterministic Pairwise Accuracy: {b_det_ok}/{b_pairs} ({det_acc}%){b_flag}")
        entry: dict[str, Any] = {"pairs": b_pairs, "detCorrect": b_det_ok, "detAccuracyPct": det_acc, "drift": b_drift}
        if args.llm_judge:
            llm_acc = round(100.0 * b_llm_ok / b_pairs, 1)
            print(f"  Blind LLM Judge Accuracy: {b_llm_ok}/{b_pairs} ({llm_acc}%, ties={b_llm_ties})")
            entry.update({"llmCorrect": b_llm_ok, "llmTies": b_llm_ties, "llmAccuracyPct": llm_acc})
        per_bucket_summary[b] = entry

    overall_det = round(100.0 * det_correct / max(1, det_total), 1)
    drifted_buckets = [b for b, info in per_bucket_summary.items() if info.get("drift")]
    print("\n=== OVERALL CALIBRATION ===")
    if overall_det < target_pct:
        status_label = f"DRIFT DETECTED (<{target_pct:.0f}%)"
    elif drifted_buckets:
        drift_str = ", ".join(f"{b}={per_bucket_summary[b]['detAccuracyPct']}%" for b in drifted_buckets)
        status_label = f"BUCKET DRIFT DETECTED ({drift_str} < {target_pct:.0f}%)"
    else:
        status_label = f"CALIBRATED (>={target_pct:.0f}%)"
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
            "driftedBuckets": drifted_buckets,
            "llmJudgeUsed": bool(args.llm_judge),
            "llmAccuracyPct": overall_llm,
            "buckets": per_bucket_summary,
        })
        data["updatedAt"] = dt.date.today().isoformat()
        save_gold(data, gold_path)
        print(f"  Saved calibration snapshot to {gold_path}")

    return 0 if overall_det >= target_pct and not drifted_buckets else 1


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

    if not 3 <= len(candidates) <= 6:
        print("ERROR: tournament requires 3 to 6 candidates.", file=sys.stderr)
        return 2

    explicit_recent = [s.strip() for s in (getattr(args, "recent_openers", "") or "").split("|") if s.strip()]
    use_history = not getattr(args, "no_history", False)
    cooldown_win = int(cfg.get("scoring", {}).get("openerStemCooldownWindow", 3))
    scenario = getattr(args, "scenario", None)
    profile = args.feedback[0] if args.feedback else None
    if args.feedback and (not scenario or not args.format or args.paid_ad or len({c.platform for c in candidates}) != 1):
        print("Feedback needs one organic platform, --scenario and --format.", file=sys.stderr)
        return 2
    if args.feedback:
        try:
            platform, _ = feedback.profile_store(cfg, profile)
            if (platform, candidates[0].platform) not in {("threads", "threads"), ("instagram", "ig_reel")}:
                raise feedback.FeedbackError("Wrong profile platform")
        except feedback.FeedbackError as exc:
            print(f"Feedback error: {exc}", file=sys.stderr)
            return 2
    scored = []
    for c in candidates:
        recent = explicit_recent or (
            load_recent_openers_from_hook_lab(platform=c.platform, limit=cooldown_win, profile=profile) if use_history else None
        )
        scored.append((c, evaluate_candidate(c, cfg, recent_openers=recent, scenario=scenario)))

    diversity_warnings: list[str] = []
    stems = set()
    families = set()
    for c, r in scored:
        if not r.passed_hard_gates:
            continue
        stem = r.opener_stem
        if stem in stems:
            diversity_warnings.append("TOURNAMENT_DUPLICATE_OPENER_STEM")
        stems.add(stem)
        if r.hook_family != "other":
            families.add(r.hook_family)
        if scenario:
            enforce_hook_gate(r)
    if len(families) < 3:
        diversity_warnings.append("TOURNAMENT_LOW_HOOK_DIVERSITY")
    if diversity_warnings:
        if args.json:
            print(json.dumps(dict(diversityWarnings=diversity_warnings, survivors=[])))
        else:
            print("Rewrite the pool first. " + ", ".join(diversity_warnings), file=sys.stderr)
        return 1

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

    test = None
    if args.feedback and survivors:
        profile, topic, persona, presentation = args.feedback
        try:
            test = feedback.rank_posts(survivors, cfg, args.feedback, scenario, args.format)
        except feedback.FeedbackError as exc:
            print(f"Feedback error: {exc}", file=sys.stderr)
            return 2

    if args.json:
        print(json.dumps({
            "feedback": test,
            "diversityWarnings": diversity_warnings,
            "survivors": [{**asdict(r), "llmPoints": llm_points.get(c.id)} for c, r in survivors],
            "disqualified": [asdict(r) for _, r in disqualified],
        }, ensure_ascii=False, indent=2))
        return 0 if survivors else 1

    print(f"\n=== CREATIVE TOURNAMENT ({len(candidates)} candidates -> {len(survivors)} passed hard gates) ===")
    if test:
        print(f"  Feedback {test['mode']} ({test['basis']}) -> {test['next']['hook']}")
        for row in test["evidence"]:
            print(f"    {row['choice']['hook']} n={row['n']} days={row['days']} score={row['score']}")
    for rank, (c, r) in enumerate(survivors, start=1):
        tag = " [PICK]" if rank <= args.top else ""
        llm_str = f" | LLM pts={llm_points[c.id]:.1f}" if args.llm_judge else ""
        stem_str = f" · stem={r.opener_stem}" if r.opener_stem else ""
        scen_str = (
            f" · scenario={r.scenario}({'OK' if r.scenario_fit else 'MISMATCH'})"
            if r.scenario and r.scenario_fit is not None
            else ""
        )
        print(f"  #{rank}{tag} {c.id} [{r.hook_family}{stem_str}{scen_str}] -- Score {r.total_score}/100{llm_str}")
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

    reach_val = args.reach if args.reach is not None else args.views
    sends_per_reach_pct = round(100.0 * args.shares / reach_val, 2) if reach_val > 0 else 0.0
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
            "reach": reach_val,
            "likes": args.likes,
            "externalReplies": args.external_replies,
            "saves": args.saves,
            "shares": args.shares,
            "sendsPerReachPct": sends_per_reach_pct,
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
    print(f"LOGGED {args.id} ({new_item['verdict']} · views={args.views} · sends/reach={sends_per_reach_pct:.2f}%) -> {gold_path}")
    print(f"  Offline Eval Score: {ev.total_score}/100 (hard_gates={'PASS' if ev.passed_hard_gates else 'FAIL'})")
    return 0


# ── Pre-TTS Reel Beat-Sheet & Replay-Loop Linter (`beats`) ──


def _extract_vo_beats(raw: str) -> list[str]:
    fenced = re.findall(r"```(?:vo|script|reel-script|voiceover)[A-Za-z0-9_-]*\n(.*?)\n```", raw, re.S | re.I)
    src = "\n".join(fenced) if fenced else raw
    beats: list[str] = []
    for line in src.splitlines():
        s = line.strip()
        if not s or s.startswith("#") or s.startswith("---") or s.startswith("```"):
            continue
        s = re.sub(r"^(?:>\s*|[-*•]\s*)", "", s)
        s = re.sub(r"^(?:\[?\d+:\d+(?:\.\d+)?(?:\s*[-–—]\s*\d+:\d+(?:\.\d+)?)?\]?\s*|S\d+\s*[:：|-]\s*)", "", s)
        s = re.sub(r"\[[^\]]{1,40}\]", "", s).strip()
        if s:
            beats.append(s)
    return beats


def _detect_script_lang(beats: list[str], lang: str = "auto") -> str:
    if lang in ("zh", "en"):
        return lang
    joined = "".join(beats)
    cjk = sum(1 for c in joined if "\u4e00" <= c <= "\u9fff")
    non_space = sum(1 for c in joined if not c.isspace())
    return "zh" if non_space > 0 and (cjk / non_space) >= 0.20 else "en"


def _spoken_units_zh(line: str) -> float:
    cjk = sum(1 for c in line if "\u4e00" <= c <= "\u9fff")
    latin_tokens = re.findall(r"[A-Za-z0-9$%.,'-]+", line)
    return float(cjk) + 2.2 * len(latin_tokens)


def _loop_tokens(line: str, lang: str) -> set[str]:
    tokens: set[str] = set()
    for w in BEAT_EN_WORD_RE.findall(re.sub(r"(?<=\d),(?=\d)", "", line)):
        low = w.lower().strip("'’")
        if not low or low in BEAT_EN_STOPWORDS:
            continue
        if any(ch.isdigit() for ch in low) or len(low) >= 3:
            tokens.add(low)
    if lang == "zh":
        for run in re.findall(r"[\u4e00-\u9fff]{2,}", line):
            for i in range(len(run) - 1):
                bg = run[i : i + 2]
                if bg not in BEAT_ZH_STOP_BIGRAMS:
                    tokens.add(bg)
    return tokens


def analyse_reel_beats(
    raw: str,
    *,
    lang: str = "auto",
    cps: float = 4.5,
    wpm: float = 165.0,
    target: float | None = None,
    hook_max: float = 3.0,
    beat_max: float = 4.0,
    abstract_run: int = 3,
    hard_cap: float = 65.0,
) -> dict[str, Any]:
    beats = _extract_vo_beats(raw)
    if not beats:
        return {"error": "empty script"}
    resolved_lang = _detect_script_lang(beats, lang=lang)
    wps = wpm / 60.0

    rows: list[dict[str, Any]] = []
    clock = 0.0
    for idx, text in enumerate(beats, start=1):
        if resolved_lang == "zh":
            units = _spoken_units_zh(text)
            dur = units / max(cps, 0.1)
        else:
            units = float(len(BEAT_EN_WORD_RE.findall(re.sub(r"(?<=\d),(?=\d)", "", text))))
            dur = units / max(wps, 0.1)
        concrete = len(CONCRETE_ANCHOR_RE.findall(text))
        rows.append({
            "n": idx,
            "start": round(clock, 2),
            "dur": round(dur, 2),
            "units": round(units, 1),
            "text": text,
            "concrete": concrete,
            "label": "",
            "flags": [],
        })
        clock += dur

    total = round(clock, 2)
    for r in rows:
        if r["n"] == 1 or r["start"] + r["dur"] <= hook_max:
            r["label"] = "HOOK"
    rows[-1]["label"] = "CTA" if rows[-1]["label"] != "HOOK" else "HOOK/CTA"

    issues: list[str] = []
    notes: list[str] = []
    if rows[0]["dur"] > hook_max:
        rows[0]["flags"].append(f"HOOK_OVER_{hook_max:.0f}S ({rows[0]['dur']:.1f}s)")
        issues.append(f"HOOK_OVER_MAX: Beat 1 takes {rows[0]['dur']:.1f}s (>{hook_max:.1f}s)")
    long_beats = [r["n"] for r in rows if r["dur"] > beat_max]
    for r in rows:
        if r["dur"] > beat_max:
            r["flags"].append(f"STATIC_BEAT ({r['dur']:.1f}s)")
    if long_beats:
        issues.append(f"STATIC_BEAT_OVER_MAX: beat(s) {long_beats} exceed {beat_max:.1f}s")

    run_len, run_start = 0, None
    abstract_spans: list[str] = []
    for r in rows:
        if r["concrete"] == 0:
            run_len += 1
            run_start = run_start if run_start is not None else r["n"]
            if run_len == abstract_run:
                abstract_spans.append(f"{run_start}-{r['n']}")
        else:
            run_len, run_start = 0, None
    if abstract_spans:
        issues.append(f"ABSTRACT_RUN: beats {', '.join(abstract_spans)} lack concrete anchors")

    loop_shared = sorted(_loop_tokens(rows[0]["text"], resolved_lang) & _loop_tokens(rows[-1]["text"], resolved_lang))
    notes.append(
        f"Replay loop hit: final line echoes {', '.join(loop_shared[:3])}"
        if loop_shared
        else "No replay loop: final line shares no keyword with Beat 1"
    )
    if total > hard_cap:
        issues.append(f"OVER_HARD_CAP: {total:.1f}s > {hard_cap:.0f}s")

    return {
        "lang": resolved_lang,
        "rate": f"{cps} cps" if resolved_lang == "zh" else f"{wpm:.0f} wpm",
        "target": target,
        "totalSeconds": total,
        "beatCount": len(rows),
        "loopTokens": loop_shared[:5],
        "passed": len(issues) == 0,
        "issues": issues,
        "notes": notes,
        "beats": rows,
    }


def cmd_beats(args: argparse.Namespace, cfg: dict[str, Any]) -> int:
    raw = sys.stdin.read() if args.file == "-" else Path(args.file).read_text(encoding="utf-8")
    max_cap = float(cfg.get("platforms", {}).get("ig_reel", {}).get("maxDurationSec", 65.0))
    res = analyse_reel_beats(
        raw,
        lang=args.lang,
        cps=args.cps,
        wpm=args.wpm,
        target=args.target,
        hook_max=args.hook_max,
        beat_max=args.beat_max,
        hard_cap=max_cap,
    )
    if "error" in res:
        print(f"ERROR: {res['error']}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        verdict = "PASS" if res["passed"] else "FIX"
        print(f"\n=== REEL BEAT SHEET [{res['lang']} · {res['rate']}] => {verdict} · ~{res['totalSeconds']:.1f}s ({res['beatCount']} beats) ===")
        for r in res["beats"]:
            m, s = divmod(r["start"], 60)
            print(f"  {int(m)}:{s:04.1f}  {r['dur']:4.1f}s  {r['label']:<8} {r['text']}")
            for fl in r["flags"]:
                print(f"                  ^ [FLAG] {fl}")
        for n in res["notes"]:
            print(f"  - {n}")
    return 0 if res["passed"] else 1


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
    sp_check.add_argument("--profile", help="Limit opener history to this profile key")
    sp_check.add_argument("--keywords", default="", help="IG only: comma-separated SEO keywords to verify")
    sp_check.add_argument("--scenario", choices=sorted(DEFAULT_SCENARIO_HOOK_FAMILIES.keys()), default=None, help="Story context for hook-family routing check (launch|myth|teardown|workflow|safety_trap|story)")
    sp_check.add_argument("--recent-openers", default="", help="Pipe-separated recent post openers for repetition cooldown")
    sp_check.add_argument("--no-history", action="store_true", help="Skip auto-reading recent openers from HOOK_LAB.md")
    sp_check.add_argument("--json", action="store_true")
    sp_check.set_defaults(func=cmd_check)

    sp_beats = sub.add_parser("beats", help="Pre-TTS timed beat-sheet & replay-loop linter for EN/zh-TW Reel scripts")
    sp_beats.add_argument("file", help="Reel script file or - for stdin")
    sp_beats.add_argument("--lang", choices=["auto", "zh", "en"], default="auto")
    sp_beats.add_argument("--cps", type=float, default=4.5)
    sp_beats.add_argument("--wpm", type=float, default=165.0)
    sp_beats.add_argument("--target", type=float, default=None)
    sp_beats.add_argument("--hook-max", type=float, default=3.0)
    sp_beats.add_argument("--beat-max", type=float, default=4.0)
    sp_beats.add_argument("--json", action="store_true")
    sp_beats.set_defaults(func=cmd_beats)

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
    sp_tourn.add_argument("--feedback", nargs=4, metavar=("PROFILE", "TOPIC", "PERSONA", "PRESENTATION"),
                          help="Use observed results to pick a hook within one scenario and format")
    sp_tourn.add_argument("--top", type=int, default=2)
    sp_tourn.add_argument("--llm-judge", action="store_true")
    sp_tourn.add_argument("--model", default=None)
    sp_tourn.add_argument("--fast", action="store_true")
    sp_tourn.add_argument("--scenario", choices=sorted(DEFAULT_SCENARIO_HOOK_FAMILIES.keys()), default=None, help="Story context for hook-family routing check (launch|myth|teardown|workflow|safety_trap|story)")
    sp_tourn.add_argument("--recent-openers", default="", help="Pipe-separated recent post openers for repetition cooldown")
    sp_tourn.add_argument("--no-history", action="store_true", help="Skip auto-reading recent openers from HOOK_LAB.md")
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
