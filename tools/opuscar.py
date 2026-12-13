#!/usr/bin/env python3
"""Local adapter for Lemo-Opuscar. Installation is explicit. No social API calls."""
import argparse
import datetime as dt
import fcntl
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import audio_timing

REV = "439b98af08b04400f8fd8a8dd19cd773c0c96532"
REMOTE = "https://github.com/lemomo-ai/lemo-opuscar.git"
LIB = Path.home() / ".local/share/agentic-content-os/lemo-opuscar" / REV[:12]
# Our motion families group similar staging even when the library files them in different categories.
GROUPS = {
    "paper": "paper-popup paper-lantern papercut-red shadow-puppet vintage-collage",
    "print": "risograph engraving woodcut pop-art silkscreen-poster halftone-dossier printed-long-take",
    "mechanism": "teardown assembly-line-diagram precise-mechanism hardcore-info circuit-board",
    "draw": "whiteboard sketchnote chalkboard ipad-sketch one-line marker-paper pen-plotter stick-explainer",
    "miniature": "brick-toy crayon-world lowpoly-island memphis-diorama isometric-picture-book tilt-shift",
    "editorial": "swiss-motion bauhaus-shapes art-deco dark-keynote spy-titles text-flash-cuts",
    "performance": "silhouette-rhythm rubber-hose midcentury-toon cel-anime-80s scifi-toon comic-history manga-panels",
    "interface": "spreadsheet living-screencast desktop-flythrough ascii-crt hologram-hud",
    "signals": "flow-field firefly-pointillism neon-tubes oscilloscope-math",
    "cinema": "newsreel silent-film city-symphony double-exposure backrooms scratch-film kino-montage",
    "product": "glass-product white-model data-physical",
    "diagram": "blueprint iso-infographic instruction-manual pictogram-motion transit-map flat-space-explainer",
    "simulation": "pip-simulation dataviz map-explainer satellite-briefing lidar-survey",
    "paint": "impasto urban-sketch watercolor ink-wash colored-pencil crayon-book ukiyoe gilded-illumination stained-glass",
    "evidence": "archive-lighttable visual-investigation briefing-board dark-documentary microscope security-xray thermal-camera",
    "arcade": "pixel-rpg microgame game-show hd-2d one-bit-dither",
    "broadcast": "telestrator news-package caption-news countdown",
}
FAMILY = {slug: group for group, names in GROUPS.items() for slug in names.split()}

# Default shortlists use code-drawn subjects. Footage, location data, image generation and
# specialist assets require a deliberate shortlist from the designer after checking availability.
ROUTES = {
    "workflow": "assembly-line-diagram transit-map paper-popup pictogram-motion microgame brick-toy swiss-motion marker-paper",
    "teardown": "teardown data-physical blueprint halftone-dossier pen-plotter memphis-diorama spreadsheet dataviz",
    "story": "paper-popup urban-sketch pixel-rpg midcentury-toon printed-long-take isometric-picture-book silhouette-rhythm",
    "safety_trap": "instruction-manual microgame precise-mechanism pop-art sketchnote swiss-motion paper-popup",
    "myth": "risograph bauhaus-shapes data-physical chalkboard pictogram-motion paper-lantern microgame",
    "launch": "glass-product swiss-motion memphis-diorama risograph silhouette-rhythm paper-popup blueprint",
}
PROOF = {
    "demo": "mechanism product miniature interface",
    "steps": "diagram paper draw arcade",
    "before_after": "paper performance editorial miniature",
    "comparison": "product interface simulation",
    "receipt": "interface product print",
    "counterexample": "print arcade draw",
    "scene": "paint miniature performance",
}


class MotionError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise MotionError(message)


def check_revision():
    require((LIB / ".git").is_dir(), "Run python3 tools/opuscar.py install from the shared source")
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=LIB, text=True).strip()
    require(head == REV, "Unexpected Opuscar version")
    subprocess.run(["git", "diff", "--quiet", "HEAD", "--", "core", "styles", "plugin", "package.json"], cwd=LIB, check=True)


def install():
    if not LIB.exists():
        LIB.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "--filter=blob:none", "--no-checkout", "--depth=1", REMOTE, LIB], check=True)
        subprocess.run(["git", "fetch", "--depth=1", "origin", REV], cwd=LIB, check=True)
        subprocess.run(["git", "sparse-checkout", "set", "--no-cone", "/*", "!/styles/*/demo/",
                        "!/styleboard/", "!/docs/", "!/styles/*/poster.jpg"], cwd=LIB, check=True)
        subprocess.run(["git", "checkout", "--detach", REV], cwd=LIB, check=True)
    check_revision()
    subprocess.run(["sh", "plugin/skills/lemo-opuscar/scripts/setup.sh", "deps"], cwd=LIB, check=True,
                   env=dict(os.environ, LEMO_OPUSCAR_HOME=str(LIB), PLAYWRIGHT_SKIP_BROWSER_GC="1"))


def library():
    check_revision()
    catalog = {}
    for slug in FAMILY:
        folder = LIB / "styles" / slug
        meta = json.loads((folder / "style.json").read_text())
        require(meta["slug"] == slug and (folder / "STYLE.md").is_file(), "Missing style guide")
        catalog[slug] = dict(category=meta["category_en"], family=FAMILY[slug], title=meta["en"])
    return catalog


def recent(root, profile, events):
    # Draft reservations affect diversity only, never outcome counts. Combine them with real deliveries.
    items = [(r["at"], r["motion"]) for r in events if r.get("motion") in FAMILY]
    for path in (root.resolve() / "video").glob("*/opuscar.json"):
        if path.resolve() != path:
            continue
        meta = json.loads(path.read_text())
        if meta.get("profile") == profile and meta.get("action", {}).get("motion") in FAMILY:
            items.append((meta["created"], meta["action"]["motion"]))
    return list(dict.fromkeys(slug for _, slug in sorted(items, reverse=True)))[:4]


def shortlist(action, history, styles=None, avoid=None):
    names = styles if styles is not None else ROUTES[action["scenario"]].split()
    require(names and all(s in FAMILY for s in names), "Unknown Opuscar style")
    require(all(s in FAMILY for s in avoid or []), "Use known style slugs for adjacent Reels")
    blocked = {FAMILY[s] for s in history[:2] + (avoid or [])}
    free = [s for s in dict.fromkeys(names) if s not in history[:4] and FAMILY[s] not in blocked]
    require(free, "Recent style or motion family repeated. Change direction or defer the Reel")
    favored = PROOF.get(action["presentation"], "").split()
    # Rotate equally suitable cold starts by the actual brief, consistently across retries.
    brief = "|".join(action.get(key, "") for key in ("topic", "persona", "scenario", "presentation"))
    def priority(name):
        return (FAMILY[name] not in favored, sha256(f"{brief}|{name}".encode()).digest())
    return sorted(free, key=priority)


def describe(slug):
    return dict(style=slug, family=FAMILY[slug], guide=str(LIB / "styles" / slug / "STYLE.md"))


def edges(frame, width=36):
    # Compare boundaries, independent of contrast, hue and light/dark inversion.
    return [abs(value - frame[i-1]) + abs(value - frame[i-width])
            for i, value in enumerate(frame) if i >= width and i % width]


def sample_edges(movie):
    duration = float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(movie)],
        text=True).strip())
    require(math.isfinite(duration) and duration > 0, "Cannot measure Reel duration")
    frames = []
    for part in (0, .15, .35, .55, .80):
        frame = subprocess.check_output(["ffmpeg", "-v", "error", "-ss", str(part * duration),
            "-i", str(movie), "-frames:v", "1", "-vf", "scale=36:64:flags=area,format=gray",
            "-f", "rawvideo", "-"])
        require(len(frame) == 36*64, "Could not sample Reel for composition review")
        frames.append(edges(frame))
    return frames


def similarity(left, right):
    def norm(v):
        return math.sqrt(sum(a*a for a in v))
    same = 0
    for a, b in zip(left, right):
        denominator = norm(a) * norm(b)
        if denominator and sum(x*y for x, y in zip(a, b)) / denominator >= .94:
            same += 1
    return same


def review(folder, profile):
    frames = sample_edges(folder / "out/reel.mp4")
    candidates = []
    for path in folder.parent.glob("*/opuscar.json"):
        movie = path.parent / "out/reel.mp4"
        if path.parent == folder or movie.resolve() != movie or path.resolve() != path or not movie.is_file():
            continue
        meta = json.loads(path.read_text())
        if meta.get("profile") == profile:
            candidates.append((meta["created"], movie))
    matches = [similarity(frames, sample_edges(movie)) for _, movie in sorted(candidates, reverse=True)[:4]]
    return dict(compared=len(matches), maxMatchingFrames=max(matches, default=0),
                reviewLayout=any(n >= 4 for n in matches))


def _remove_path(target, root):
    if not target.exists() or target.is_symlink():
        return 0, 0
    resolved = target.resolve()
    if not resolved.is_relative_to(root):
        return 0, 0
    if target.is_file():
        size = target.stat().st_size
        target.unlink()
        return 1, size
    if target.is_dir():
        size = sum(f.stat().st_size for f in target.rglob("*") if f.is_file() and not f.is_symlink())
        shutil.rmtree(target)
        return 1, size
    return 0, 0


def prune(root, profile, keep=4):
    require(isinstance(keep, int) and keep >= 4, "Keep at least 4 completed Reels for composition review")
    video_root = root.resolve() / "video"
    done = []
    if video_root.is_dir():
        for path in video_root.glob("*/opuscar.json"):
            folder = path.parent
            reel = folder / "out/reel.mp4"
            if path.is_symlink() or folder.is_symlink() or reel.is_symlink():
                continue
            if path.resolve() != path or not reel.is_file():
                continue
            meta = json.loads(path.read_text())
            if meta.get("profile") == profile:
                done.append((meta["created"], folder))
    done.sort(reverse=True)
    pruned, removed, freed = [], 0, 0
    for idx, (_, folder) in enumerate(done):
        base = folder.resolve()
        targets = [folder / p for p in ("out/video.mp4", "out/mix.wav", "out/render-timing.json",
                                        "out/bundle", "voice", "audio")]
        targets += [p for p in folder.iterdir() if p.is_dir() and not p.is_symlink() and p.name.startswith("stills")]
        if idx >= keep:
            targets += [folder / p for p in ("out/reel.mp4", "out/frame0.png", "out/seg0.png")]
        hit = 0
        for target in targets:
            count, size = _remove_path(target, base)
            hit += count
            removed += count
            freed += size
        out_dir = folder / "out"
        if out_dir.is_dir() and not out_dir.is_symlink() and not any(out_dir.iterdir()):
            out_dir.rmdir()
        if hit:
            pruned.append(folder.name)
    return dict(profile=profile, keep=keep, keptReels=[f.name for _, f in done[:keep]],
                prunedProjects=pruned, removedEntries=removed, freedBytes=freed)


def project(root, name):
    require(re.fullmatch(r"[a-z][a-z0-9-]{0,63}", name), "Use a short lowercase project slug")
    folder = root.resolve() / "video" / name
    require(folder.resolve() == folder, "Unsafe project path")
    return folder


def production(args):
    import feedback as fb
    cfg, state = fb.config(), fb.load_state()
    platform, _ = fb.profile_store(cfg, args.profile)
    require(platform == "instagram", "Only for an authorized Instagram profile")
    folder = project(fb.ROOT, args.project)
    meta = folder / "opuscar.json"
    if args.command == "start":
        action = json.load(sys.stdin)["action"]
    else:
        saved = json.loads(meta.read_text())
        require(saved["profile"] == args.profile and saved["revision"] == REV, "Check the reservation")
        action = saved["action"]
    choice = dict(action)
    fb.creative.validate_prediction(choice.pop("prediction"))
    fb.check_choice(choice, cfg, state, platform, planning=True)
    require(choice["format"] == "voiced_reel" and "motion" in choice and "formula" in choice and
            fb.creative.REEL.keys() <= choice.keys(), "Expected a selected voiced Reel design")
    slug = choice["motion"]
    check_revision()
    require((LIB / "styles" / slug / "STYLE.md").is_file(), "Missing style guide")
    if args.command == "start":
        folder.parent.mkdir(exist_ok=True)
        with (fb.ROOT / "state" / ".opuscar.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            shortlist(choice, fb.read_plan(cfg, state, args.profile)["recentMotion"], [slug])
            folder.mkdir()
            data = dict(profile=args.profile, created=dt.datetime.now(dt.timezone.utc).isoformat(),
                        revision=REV, action=action)
            meta.write_text(json.dumps(data, indent=2) + "\n")
        return dict(**describe(slug), project=str(folder), library=str(LIB))
    require((folder / "index.html").is_file() and (folder / "TREATMENT.md").is_file(),
            "Write the original treatment and scene code first")
    if args.command == "finish":
        require(math.isfinite(args.cover) and args.cover >= 0, "Expected a valid cover time")
        out = folder / "out"
        require((out / "mix.wav").is_file(), "Supply the checked brand voice mix at out/mix.wav")
        signature = audio_timing.run_gate(folder, args.fps, out/"video.mp4", args.bpm)
        receipt = out / "render-timing.json"
        require(receipt.is_file() and json.loads(receipt.read_text())["signature"] == signature,
                "Audio stems, cues or render settings changed. Rerender the video first")
        subprocess.run(["sh", "core/render/mux.sh", str(out / "video.mp4"), str(out / "mix.wav"),
                        str(out / "reel.mp4"), str(args.fps), "0"], cwd=LIB, check=True)
        sync = audio_timing.run_report(["verify", str(out/"reel.mp4"), str(out/"mix.wav"), "--fps", str(args.fps)])
        for frame, second in (("frame0", 0), ("seg0", args.cover)):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(second), "-i", str(out / "reel.mp4"),
                            "-frames:v", "1", "-abort_on", "empty_output", str(out / (frame + ".png"))], check=True)
        return dict(project=str(folder), output="out/reel.mp4", audioSync=sync, inspectionRequired=True,
                    composition=review(folder, args.profile))
    if args.command == "stills":
        require(all(math.isfinite(t) and t >= 0 for t in args.times), "Expected valid still times")
        command = ["still.mjs", str(folder), "0", *map(str, args.times)]
    else:
        signature = audio_timing.run_gate(folder, args.fps, bpm=args.bpm)
        command = ["video.mjs", str(folder), "--fps", str(args.fps), "--workers", "2"]
    subprocess.run(["node", "core/render/" + command[0], *command[1:], "--size", "1080x1920"],
                   cwd=LIB, check=True, env=dict(os.environ, LEMO_FETCH="0"))
    if args.command == "video":
        audio_timing.write_json(folder / "out/render-timing.json", dict(signature=signature))
    return dict(project=str(folder), style=slug, output="stills" if args.command == "stills" else "out/video.mp4")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    for name in ("install", "status", "catalog"):
        commands.add_parser(name)
    prune_cmd = commands.add_parser("prune")
    prune_cmd.add_argument("profile")
    prune_cmd.add_argument("--keep", type=int, default=4)
    for name in ("start", "stills", "video", "finish"):
        sub = commands.add_parser(name)
        sub.add_argument("profile")
        sub.add_argument("project")
        if name == "stills":
            sub.add_argument("times", nargs="+", type=float)
        if name == "finish":
            sub.add_argument("--cover", type=float, required=True)
        if name in ("video", "finish"):
            sub.add_argument("--fps", type=int, choices=audio_timing.FPS, default=24)
            sub.add_argument("--bpm", type=float, help="Known score tempo for verification")
    args = cli.parse_args()
    if args.command == "install":
        install()
    if args.command in ("install", "catalog", "status"):
        styles = library()
        if args.command == "catalog":
            return styles
        require((LIB / ".venv/bin/python").is_file() and (LIB / "node_modules/playwright-core").is_dir(),
                "Missing render dependencies. Run install")
        return dict(revision=REV, library=str(LIB), styles=len(styles),
                    categories=len({s["category"] for s in styles.values()}))
    if args.command == "prune":
        import feedback as fb
        platform, _ = fb.profile_store(fb.config(), args.profile)
        require(platform == "instagram", "Only for an authorized Instagram profile")
        return prune(fb.ROOT, args.profile, args.keep)
    return production(args)


if __name__ == "__main__":
    try:
        print(json.dumps(main(), indent=2, ensure_ascii=False))
    except (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc) if isinstance(exc, (MotionError, audio_timing.TimingError)) else "Check local policy, project inputs and Opuscar installation")
