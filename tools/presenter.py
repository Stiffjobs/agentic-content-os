"""Optional brand-local presenter layer. Never transfer artwork with a core release."""
import datetime as dt
from hashlib import sha256
import json
from pathlib import Path
import re


class PresenterError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise PresenterError(message)


def read(folder, name):
    file = folder / name
    require(file.is_file() and file.resolve() == file, f"Missing or unsafe presenter file: {name}")
    return file.read_bytes()


def profile_info(cfg, profile):
    entry = next((p for p in cfg["allowlistedProfiles"] if p["key"] == profile), None)
    require(entry and entry["platform"] == "instagram", "Presenter requires an allowlisted Instagram profile")
    return entry


def catalog(root, cfg):
    folder = root.resolve() / "assets/ig-host"
    if not (folder / "style.json").is_file():
        return {}
    style = json.loads(read(folder, "style.json"))
    actor = json.loads(read(folder, "identity.json"))
    slug, profile, revision = style["slug"], style["profile"], actor["revision"]
    brand = cfg["brand"]
    require(re.fullmatch(r"[a-z][a-z0-9-]{0,63}", slug) and re.fullmatch(r"v[1-9]\d*", revision),
            "Invalid presenter slug or revision")
    require(style["brand"] == (brand["name"] if isinstance(brand, dict) else brand)
            and style["handle"] == profile_info(cfg, profile)["handle"]
            and profile == actor["profile"] and style["format"] == "voiced_reel",
            "Presenter belongs to another brand, account or format")
    require(actor["status"] in ("ready", "approved") and actor["voiceId"] and actor["voice"],
            "Presenter or voice not ready")
    read(folder, "STYLE.md")
    for name, expected in ((revision + "/host.js", actor["hostJsSha256"]), ("brand.js", style["brandJsSha256"])):
        require(sha256(read(folder, name)).hexdigest() == expected, f"Check presenter asset: {name}")
    return {slug: dict(title=style["title"], category=style["category"], family="presenter",
                       profile=profile, handle=style["handle"], brand=style["brand"],
                       guide=str(folder / "STYLE.md"), revision=revision,
                       voice=actor["voice"], voiceId=actor["voiceId"],
                       hostJsSha256=actor["hostJsSha256"], brandJsSha256=style["brandJsSha256"])}


def slot(log, handle, day):
    """Use confirmed and scheduled posts for separation, never for outcome counts."""
    posts = {}
    for line in log.splitlines():
        row = [s.strip().replace("`", "") for s in line.strip("|").split("|")]
        if len(row) < 8 or not re.fullmatch(re.escape(handle) + r" IG Reel(?: \[\w+\])?", row[1]):
            continue
        if re.search(r"cancel(?:l)?ed|failed|draft|已取消|草稿|已撤", row[-1], re.I):
            continue
        if not re.search(r"\[published:|\bscheduled\b|已發布|已排程|\[host:", row[-1] + " " + row[3], re.I):
            continue
        if not row[2] or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", row[0]):
            continue
        posts[row[2].split()[0]] = (row[0], bool(re.search(r"\[host:v\d+\]", row[3])))
    ordered = sorted(posts.values())
    if any(date == day for date, _ in ordered):
        return "occupied"
    before = [flag for date, flag in ordered if date < day][-3:]
    after = [flag for date, flag in ordered if date > day][:3]
    return "keep_spacing" if any(before + after) else "candidate"


def plan(root, cfg, state, profile, slug, day):
    item = catalog(root, cfg).get(slug)
    require(item and item["profile"] == profile, "Unknown local presenter for this account")
    require(day and dt.date.fromisoformat(day).isoformat() == day, "Supply --date YYYY-MM-DD")
    status = slot((root / "HOOK_LAB.md").read_text(), item["handle"], day)
    if state["circuitBreaker"]["status"] == "TRIPPED":
        status = "breaker"
    return dict(style=slug, date=day, slot=status, **item)


def choose(root, cfg, state, profile, slug, day):
    result = plan(root, cfg, state, profile, slug, day)
    require(result["slot"] == "candidate", "Presenter unavailable: " + result["slot"])
    return result


def attach(root, folder, selection):
    """Only called on a fresh reservation, after rechecking the exact pick under lock."""
    assets = root.resolve() / "assets/ig-host"
    for name, src in (("host.js", selection["revision"] + "/host.js"), ("brand.js", "brand.js")):
        data = read(assets, src)
        require(sha256(data).hexdigest() == selection[name[:-3] + "JsSha256"], "Presenter changed")
        with (folder / name).open("xb") as f:
            f.write(data)


def verify(folder, selection, voice=True):
    for name in ("host", "brand"):
        require(sha256(read(folder, name + ".js")).hexdigest() == selection[name + "JsSha256"],
                "Project presenter or brand artwork differs from selection")
    if voice:
        require(json.loads(read(folder, "voice/cues.json"))["voiceId"] == selection["voiceId"],
                "Project presenter voice mismatch")
