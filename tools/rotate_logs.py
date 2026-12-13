#!/usr/bin/env python3
"""Move eligible Markdown table rows to monthly, workspace-local archives."""
import argparse
from collections import Counter, defaultdict
import datetime as dt
import fcntl
import os
from pathlib import Path
import re
import tempfile

from brand_policy import TIMEZONE
from policy_engine import check_zero_pii

ROOT = Path(__file__).resolve().parents[1]
FILES = {
    "intel/HISTORY.md": "topics",
    "HOOK_LAB.md": "hook-log",
    "METRICS.md": "metrics",
    "HYPOTHESES.md": "hypotheses",
}
UNRESOLVED = re.compile(
    r"\b(?:pending|scheduled|queued|draft|watch|tbd|running|active|hold|backlog|proposed|ready)\b"
    r"|待查|待發|待補|待確認|排程中|未結案|進行中|草稿|預排|觀察中|swap / re-evaluate", re.I)


def date_of(value):
    value = value.strip("*` ")
    if re.fullmatch(r"20\d\d-\d\d-\d\d", value):
        try:
            return dt.date.fromisoformat(value)
        except ValueError:
            pass


def cells(line):
    line = line.strip()
    if line.startswith("|") and line.endswith("|"):
        return [c.strip() for c in re.split(r"(?<!\\)\|", line[1:-1])]
    return []


def matches(kind, section, header):
    if kind == "hypotheses":
        return header[:2] == ["ID", "Hypothesis"] and header[4:5] == ["Status"]
    if not header or header[0] != "Date":
        return False
    if kind == "topics":
        return header[1:] == ["Topic", "Angle"]
    if kind == "metrics":
        return "scorecard" in section.lower() and len(header) >= 3
    return (re.match(r"^## (?:\d+\. )?Active Hook (?:Performance )?Log\b", section)
            and len(header) >= 8 and header[4] in {"Hook Summary", "Exact first line"})


def table_rows(lines, kind):
    section, fence, width = "", "", 0
    for i, line in enumerate(lines):
        if fence:
            if line.strip().startswith(fence):
                fence = ""
            continue
        if line.lstrip().startswith(("```", "~~~")):
            fence, width = line.lstrip()[:3], 0
            continue
        if line.startswith("#"):
            section = line
        fields = cells(line)
        if matches(kind, section, fields):
            separators = cells(lines[i+1]) if i+1 < len(lines) else []
            if len(separators) == len(fields) and all(re.fullmatch(":?-{3,}:?", s) for s in separators):
                width, header = len(fields), "".join(lines[i:i+2])
                continue
        if not fields:
            width = 0
        elif width and len(fields) == width and not fields[0].startswith("---"):
            yield i, fields, header


def protected_hooks(rows, today):
    # The copy checker reads recent first lines. Organic mix also reads the
    # last ten distinct confirmed slots even if many newer rows lack tags.
    groups, tagged = defaultdict(list), defaultdict(dict)
    for i, row, _ in rows:
        day = date_of(row[0])
        if not day or day > today or re.search(r"scheduled|cancelled|canceled|排程中|已取消|待發|swap / re-evaluate", row[-1], re.I):
            continue
        profile = re.sub(r"`", "", row[1].lower())
        key = re.split(r"\b(threads|ig|instagram|linkedin|x)\b", profile, maxsplit=1)
        group = tuple(key[:2])
        groups[group].append(i)
        for name in re.findall(r"\[([\w-]+)\]", profile):
            groups[name].append(i)
        if "[published:" in row[-1] and row[2] and not re.search(r"draft|queued|failed|草稿|預排", row[-1], re.I):
            tagged[group][row[2].replace("`", "").split(" ")[0]] = (day, i)
    keep = {i for group in groups.values() for i in group[-10:]}
    for slots in tagged.values():
        keep.update(i for _, i in sorted(slots.values())[-10:])
    return keep


def eligible(kind, row, today):
    if kind == "hypotheses":
        status = row[4]
        mark = re.search(r"\[closed:(\d{4}-\d{2}-\d{2})\]$", status)
        if mark and not UNRESOLVED.search(status) and re.search(r"\b(WON|KILLED|ITERATE|INCONCLUSIVE)\b", status):
            closed = date_of(mark[1])
            if closed and closed <= today:
                return closed
        return
    day = date_of(row[0])
    if not day or (today - day).days <= (21 if kind == "topics" else 14):
        return
    if kind == "hook-log":
        status = row[-1]
        if UNRESOLVED.search(status) or not status.endswith("[48h:recorded]"):
            return
    if kind == "metrics" and re.search(r"\b(?:pending|tbd)\b|待查|待補|未結案|待確認", " ".join(row[1:]), re.I):
        return
    return day


def checked(root, relative):
    path = root / relative
    if path.resolve() != path:
        raise ValueError(f"Refusing symlink in {relative}")
    return path


def replace(path, expected, content):
    path.parent.mkdir(exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(content)
            out.flush()
            os.fsync(out.fileno())
        if (path.read_bytes() if path.exists() else None) != expected:
            raise ValueError(f"Concurrent edit in {path.name}, rerun after review")
        if expected is not None:
            os.chmod(name, path.stat().st_mode & 0o777)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def rotate(root, today, apply=False, report=None):
    root = root.resolve()
    changes, counts = [], {}
    archives = defaultdict(list)
    for filename, kind in FILES.items():
        path = checked(root, filename)
        if not path.exists():
            continue
        old = path.read_bytes()
        lines = old.decode().splitlines(keepends=True)
        rows = list(table_rows(lines, kind))
        keep = protected_hooks(rows, today) if kind == "hook-log" else set()
        if report:
            if not rows and any(re.match(r"^\| [*`]*20\d\d-|^\| [*`]*H-\d", line) for line in lines):
                report(f"{filename}: check table format, no recognized rows")
            if kind == "topics":
                long_rows = sum(len(r[1]) + len(r[2]) > 80 for _, r, _ in rows)
                if long_rows:
                    report(f"{filename}: {long_rows} topics over 80 characters")
            if kind in {"hook-log", "metrics"}:
                open_rows = sum(1 for i, r, _ in rows if (d := date_of(r[0])) and
                                (today - d).days > 14 and not eligible(kind, r, today))
                if open_rows:
                    report(f"{filename}: review {open_rows} older rows without confirmed closure")
        counts[kind] = 0
        for i, row, header in rows:
            day = eligible(kind, row, today)
            if not day or i in keep:
                continue
            archive = checked(root, f"archive/{day:%Y-%m}-{kind}.md")
            archives[archive].append((header, lines[i]))
            lines[i] = ""
            counts[kind] += 1
        if counts[kind]:
            new = "".join(lines)
            check_zero_pii(new, filename)
            changes.append((path, old, new.encode()))

    writes = []
    for path, entries in archives.items():
        old = path.read_bytes() if path.exists() else None
        content = (old or b"").decode()
        # Resume safely after the archive was saved but the active file was not.
        seen = Counter(content.splitlines())
        previous = None
        for header, line in entries:
            row = line.rstrip("\r\n")
            # Links in root-level scorecards and specs move one directory deeper.
            if not path.stem.endswith("-topics"):
                row = row.replace("](./", "](../")
            if seen[row]:
                seen[row] -= 1
                continue
            if previous != header:
                content += ("\n\n" if content else f"# {path.stem}\n\n") + header
                previous = header
            content += row + "\n"
        check_zero_pii(content, path.name)
        if content.encode() != old:
            writes.append((path, old, content.encode()))
    if apply:
        for change in writes + changes:
            replace(*change)
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="write changes (default preview)")
    args = parser.parse_args()
    with open(__file__, "rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        result = rotate(ROOT, dt.datetime.now(TIMEZONE).date(), args.apply, print)
    print("Archived" if args.apply else "Would archive", result)
