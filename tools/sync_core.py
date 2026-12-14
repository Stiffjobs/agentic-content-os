#!/usr/bin/env python3
"""Release a local main commit to enrolled workspaces. No network or publishing calls."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import site
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / ".git" / "content-os"
REGISTRY = PRIVATE / "targets.json"
JOURNAL = PRIVATE / "pending.json"
# Explicit lists only. Never copy brand config, strategy, assets or state between workspaces.
SHARED = (
    "tools/blog.py", "tools/blog_search.py", "tools/test_blog.py", "workflows/07-blog.md",
    "tools/content_core.py", "tools/test_breaker.py", "tools/creative_learning.py", "tools/feedback.py", "SKILL.md",
    "tools/test_creative_learning.py", "workflows/creative-tests.md",
    "tools/audio_timing.py", "tools/test_audio_timing.py", "workflows/audio.md",
    "tools/maintenance.py", "tools/test_maintenance.py",
    "tools/rotate_logs.py", "tools/test_rotate_logs.py", "workflows/feedback.md",
    "tools/presenter.py", "tools/opuscar.py", "tools/test_opuscar.py", "workflows/animation.md",
    "workflows/01-daily-signal-patrol.md", "workflows/02-daily-intel-and-produce.md",
    "workflows/03-weekly-browser-creative-sweep.md", "workflows/04-nightly-analytics-coach.md",
    "workflows/05-cycle-review-and-calibrate.md", "workflows/06-overnight-breaking-radar.md",
)
TEMPLATE = ("SYNC.md", "tools/brand_policy.py", "tools/eval_creative.py", "tools/policy_engine.py",
            "tools/lint_copy.py", "tools/overnight_radar.py", "tools/render_carousel.py",
            "tools/test_kit.py", "tools/test_feedback.py", "BOOTSTRAP.md", "experiments/TEMPLATE.md",
            "intel/POST_FORMATS.md")
FIXTURES = ("config.json", "GRAVEYARD.md", "HOOK_LAB.md", "PATROL_LAB.md", "state/arms.json",
            "state/patrol_log.jsonl", "state/creative_eval_gold.json", "experiments/*.md",
            "drafts/examples/*.md", "snapshots/2026-11-28-convex-prod.json", "tools/*.py")


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def digest(data):
    return sha256(data).hexdigest() if data is not None else None


def current(path):
    return path.read_bytes() if path.exists() else None


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(name, path.stat().st_mode & 0o777 if path.exists() else 0o644)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def save(path, obj):
    atomic(path, (json.dumps(obj, sort_keys=True, indent=2) + "\n").encode())


def checked_path(root, name):
    path = root / name
    if root.resolve() != root or path.resolve() != path or not path.is_relative_to(root):
        raise ValueError(f"Unsafe target path {name}")
    return path


def build_changes(source, targets):
    changes, updated = [], {}
    for directory, target in targets.items():
        root = Path(directory)
        if root == ROOT or not (root / "config.json").is_file():
            raise ValueError(f"Missing or invalid workspace {root.name}")
        files = SHARED + (TEMPLATE if target["template"] else ())
        hashes = {}
        for name in files:
            path = checked_path(root, name)
            old, new = current(path), source[name]
            hashes[name] = digest(new)
            if old == new:
                continue
            if digest(old) != target["hashes"].get(name):
                raise ValueError(f"Local change in {root.name}/{name}. Resolve it before syncing.")
            changes.append((path, old, new))
        updated[directory] = dict(template=target["template"], hashes=hashes)
    return changes, updated


def test_tree(base, overlay):
    # Each subprocess sees a separate disposable project, without real feedback DBs.
    with tempfile.TemporaryDirectory(prefix="content-replay-") as tmp:
        stage = Path(tmp)
        for pattern in FIXTURES:
            for src in base.glob(pattern):
                dest = stage / src.relative_to(base)
                if src.is_symlink() or not src.resolve().is_relative_to(base.resolve()):
                    raise ValueError("Unsafe fixture path")
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dest)
        for name, data in overlay.items():
            atomic(stage / name, data)
        env = {k: os.environ[k] for k in ("PATH", "LANG", "LC_ALL", "TMPDIR") if k in os.environ}
        from audio_timing import PYTHON
        env["CONTENT_OS_AUDIO_TEST_PYTHON"] = str(PYTHON)
        env["HOME"] = tmp
        env["PYTHONUSERBASE"] = site.getuserbase()
        result = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tools", "-v"],
                                cwd=stage, env=env, capture_output=True, text=True, timeout=180)
        log = result.stdout + result.stderr
        count = re.search(r"Ran (\d+) tests?", log)
        if result.returncode or not count or not int(count[1]):
            cases = re.findall(r"^(?:FAIL|ERROR): (\w+)", log, re.M)
            raise ValueError(f"{base.name} replay failed {', '.join(cases[:5])}")
        print(f"{base.name} passed {count[1]} tests", flush=True)


def verify(rev, source, targets):
    for name in SHARED:
        if name.endswith(".md") and (not source[name].strip() or b"<<<<<<<" in source[name]):
            raise ValueError(f"Invalid shared instructions in {name}")
    with tempfile.TemporaryDirectory(prefix="content-kit-") as tmp:
        kit = Path(tmp)
        archive = git("archive", "--format=tar", rev, "tools", "config.json", "state/arms.json",
                      "state/creative_eval_gold.json", "drafts/examples", "experiments", "GRAVEYARD.md", "HOOK_LAB.md")
        subprocess.run(["tar", "-xf", "-", "-C", tmp], input=archive, check=True)
        work = [(kit, {})]
        for directory, target in targets.items():
            files = SHARED + (TEMPLATE if target["template"] else ())
            work.append((Path(directory), {n: source[n] for n in files}))
        with ThreadPoolExecutor(max_workers=3) as pool:
            results = [pool.submit(test_tree, base, overlay) for base, overlay in work]
            for result in results:
                result.result()


def recover():
    if not JOURNAL.exists():
        return
    journal = json.loads(JOURNAL.read_text())
    if digest(current(REGISTRY)) != journal["before"]:
        # The registry is the final commit marker.
        if digest(current(REGISTRY)) != journal["after"]:
            raise ValueError("Registry changed during release. Inspect pending.json.")
    else:
        conflicts = []
        for name, old, new_hash in reversed(journal["files"]):
            path = Path(name)
            if path.resolve() != path:
                conflicts.append(path.name)
                continue
            data = current(path)
            if data == (old.encode() if old is not None else None):
                continue
            if digest(data) != new_hash:
                conflicts.append(path.name)
                continue
            if old is None:
                path.unlink()
            else:
                atomic(path, old.encode())
        if conflicts:
            raise ValueError("Preserved external edits during rollback in " + ", ".join(conflicts))
    JOURNAL.unlink()


def install(changes, registry):
    serialized = (json.dumps(registry, sort_keys=True, indent=2) + "\n").encode()
    save(JOURNAL, dict(before=digest(current(REGISTRY)), after=digest(serialized),
                       files=[[str(path), old.decode() if old is not None else None, digest(new)]
                              for path, old, new in changes]))
    try:
        for path, old, new in changes:
            if path.resolve() != path or current(path) != old:
                raise ValueError(f"Concurrent change in {path.name}")
            atomic(path, new)
        if any(current(path) != new for path, _, new in changes):
            raise ValueError("Post-install verification failed")
        atomic(REGISTRY, serialized)
    except BaseException:
        recover()
        raise
    JOURNAL.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["register", "sync", "status", "check", "installed"])
    parser.add_argument("roots", nargs="*", type=Path)
    parser.add_argument("--template", action="store_true")
    args = parser.parse_args()
    if not (ROOT / ".git").is_dir():
        parser.error("Run in the independent core repository")
    PRIVATE.mkdir(mode=0o700, exist_ok=True)
    with (PRIVATE / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        recover()
        reg = json.loads(REGISTRY.read_text()) if REGISTRY.exists() else {"targets": {}}
        targets = reg["targets"]
        if args.action == "installed":
            if not targets or args.roots or args.template:
                parser.error("Expected an enrolled installation")
            for directory, entry in targets.items():
                for name, expected in entry["hashes"].items():
                    if digest(current(checked_path(Path(directory), name))) != expected:
                        raise ValueError(f"Local change in {Path(directory).name}/{name}")
            print(f"Verified installed {reg['revision'][:12]} in {len(targets)} workspaces")
            return 0
        if args.action == "register":
            if not args.roots:
                parser.error("Supply at least one prepared workspace")
            for path in args.roots:
                key = str(path.resolve())
                if key in targets:
                    parser.error("Workspace already registered")
                targets[key] = dict(template=args.template, hashes={})
        elif args.roots or args.template:
            parser.error("Only register accepts workspace arguments")
        if git("branch", "--show-current").strip() != b"main":
            raise ValueError("Releases require the local main branch")
        rev = git("rev-parse", "HEAD").decode().strip()
        source = {name: git("show", f"{rev}:{name}") for name in SHARED + TEMPLATE}
        changes, updated = build_changes(source, targets)
        print(f"main {rev[:12]}, installed {str(reg.get('revision', 'none'))[:12]}, "
              f"{len(targets)} workspaces, {len(changes)} file changes")
        if args.action == "status":
            return int(bool(changes) or reg.get("revision") != rev)
        if args.action == "sync" and not changes and reg.get("revision") == rev:
            return 0
        verify(rev, source, targets)
        if args.action == "check":
            return 0
        if git("rev-parse", "HEAD").decode().strip() != rev:
            raise ValueError("Commit changed during verification")
        install(changes, {"revision": rev, "targets": updated})
        print(f"Verified {rev[:12]} in all workspaces")
        return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(f"Sync stopped. Check the release before retrying. {exc}")
