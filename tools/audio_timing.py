#!/usr/bin/env python3
"""Local librosa timing reports for editors and text-only agents. Times start at frame zero."""
import argparse
from fractions import Fraction
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

VERSION = "1.0.1"
ENV = Path.home() / ".local/share/agentic-content-os/audio" / ("librosa-" + VERSION)
PYTHON = ENV / "bin/python"
SR, HOP = 22050, 128
FPS = (24, 25, 30, 60)
SOURCES = {"voice": ("out/voice.wav", "audio/out/voiceover.wav"),
           "music": ("out/music.wav",), "mix": ("out/mix.wav", "out/master_audio.wav")}


class TimingError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise TimingError(message)


def frame(t, fps):
    return math.floor(t * fps + .5)


def point(t, fps):
    return {"sec": round(t, 4), "frame": frame(t, fps)}


def decode(path):
    import numpy as np
    require(path.is_file(), "Expected a local audio or video file")
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-xerror", "-nostdin", "-protocol_whitelist", "file",
        "-i", str(path.resolve()), "-map", "0:a:0", "-t", "181", "-ac", "1", "-ar", str(SR),
        "-f", "f32le", "-"], stderr=subprocess.PIPE)
    y = np.frombuffer(raw, dtype="<f4")
    require(0 < len(y) <= SR*180 and np.isfinite(y).all(), "Expected a finite audio track up to 180 seconds")
    return y


def speech(y, fps):
    import librosa
    # Envelope gaps are candidate breath points, not recognized words.
    spans = librosa.effects.split(y, top_db=35, frame_length=512, hop_length=HOP)
    regions = []
    for a, b in spans:
        if regions and a - regions[-1][1] < .12*SR:
            regions[-1][1] = int(b)
        else:
            regions.append([int(a), int(b)])
    return dict(phrases=[point(a/SR, fps) for a, _ in regions],
                pauses=[dict(start=math.ceil(end*fps/SR), end=math.floor(start*fps/SR))
                        for (_, end), (start, _) in zip(regions, regions[1:])])


def rhythm(y, fps, music, expected):
    import librosa
    import numpy as np
    # Pad the attack at sample zero and recover timestamps on the original timeline.
    pad = 48 * HOP
    env = librosa.onset.onset_strength(y=np.pad(y, (pad, pad)), sr=SR, hop_length=HOP, n_fft=1024)
    peaks = librosa.onset.onset_detect(onset_envelope=env, sr=SR, hop_length=HOP)
    peaks = peaks[(peaks*HOP >= pad) & (peaks*HOP < len(y)+pad)]
    seconds = (peaks*HOP-pad)/SR
    result = dict(bpm=None, beats=[], accents=[], status="insufficient_pulse" if music else "mix_review_only")
    if not len(peaks):
        return result
    strength = env[peaks] / max(float(env[peaks].max()), 1e-9)
    result["accents"] = [dict(point(float(t), fps), strength=round(float(s), 2))
                         for t, s in zip(seconds, strength) if s >= .35]
    if not music or len(peaks) < 6:
        return result
    _, ticks = librosa.beat.beat_track(onset_envelope=env, sr=SR, hop_length=HOP, trim=False)
    grid = (ticks*HOP-pad)/SR
    grid = grid[(grid >= seconds[0]-.06) & (grid <= seconds[-1]+.06)]
    if len(grid) < 6:
        return result
    period = float(np.median(np.diff(grid)))
    tolerance = min(.055, .12*period)
    matches = []
    for t in grid:
        i = int(np.argmin(np.abs(seconds-t)))
        if abs(seconds[i]-t) <= tolerance:
            matches.append(i)
    support = len(matches)/len(grid)
    regular = float(np.mean(np.abs(np.diff(grid)-period) <= .10*period))
    # Dense random attacks can support almost any grid. Require the onset envelope
    # itself to repeat near the proposed period, independently of the fitted ticks.
    unpadded = env[pad//HOP:-(pad//HOP)]
    centered = unpadded - unpadded.mean()
    energy = max(float(np.dot(centered, centered)), 1e-9)
    lag = round(period*SR/HOP)
    repetition = max(float(np.dot(centered[:-i], centered[i:]))/energy
                     for i in range(max(1, lag-2), lag+3))
    result.update(onsetSupport=round(support, 3), regularity=round(regular, 3),
                  pulseCorrelation=round(repetition, 3))
    if len(matches) < 6 or support < .75 or regular < .8 or repetition < .2:
        result["status"] = "unstable_pulse"
        return result
    bpm = round(60/period, 2)
    if expected is not None and abs(bpm-expected) > expected*.06:
        result.update(status="tempo_conflict", estimatedBpm=bpm)
        return result
    # Never extrapolate through breaks or claim that the strongest attack is bar one.
    result.update(status="supported_pulse", bpm=bpm,
                  beats=[point(float(seconds[i]), fps) for i in matches])
    return result


def analyze(path, role, fps, expected=None):
    import numpy as np
    y = decode(path)
    peak = float(np.max(np.abs(y)))
    info = dict(role=role, fps=fps, duration=round(len(y)/SR, 5), status="silent",
                peakDb=round(20*math.log10(peak), 2) if peak else None)
    if peak < 1e-4:
        return info
    if role == "voice":
        info.update(status="voice_envelope", **speech(y, fps))
    else:
        info.update(rhythm(y, fps, role == "music", expected))
    return info


def check_cues(cues, tracks, fps):
    require(isinstance(cues, dict) and cues.keys() == {"fps", "events"} and cues["fps"] == fps,
            "Expected audio-cues.json with matching fps and events")
    events = cues["events"]
    require(isinstance(events, list) and events, "List actual edit cues")
    length = max(t["duration"] for t in tracks.values())
    checks = []
    for event in events:
        require(isinstance(event, dict) and event.keys() == {"frame", "sync"}, "Use frame and sync only")
        f, mode = event["frame"], event["sync"]
        require(type(f) is int and 0 <= f < length*fps, "Cue frame outside audio timeline")
        require(mode in ("beat", "accent", "phrase", "pause", "free"), "Unknown sync mode")
        item = dict(event)
        checks.append(item)
        if mode == "free":
            item["status"] = "intentional"
            continue
        track = tracks.get("music" if mode in ("beat", "accent") else "voice", {})
        if mode == "pause":
            candidates = [max(p["start"], min(f, p["end"])) for p in track.get("pauses", [])]
        else:
            candidates = [p["frame"] for p in track.get(mode+"s", [])]
        if not candidates:
            item.update(status="unverified", reason=track.get("status", "missing_stem"))
            continue
        target = min(candidates, key=lambda x: abs(x-f))
        delta = target-f
        item.update(targetFrame=target, moveFrames=delta, moveMs=round(1000*delta/fps, 1),
                    status="aligned" if abs(delta) <= (0 if mode == "pause" else 1) else "off_grid")
    return checks


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as f:
        json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")
    os.replace(f.name, path)


def probe_video(path, fps):
    raw = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=duration,avg_frame_rate", "-of", "json", str(path.resolve())],
        stderr=subprocess.PIPE)
    stream = json.loads(raw)["streams"][0]
    require(Fraction(stream["avg_frame_rate"]) == fps, "Video fps differs from the cue sheet")
    return float(stream["duration"])


def alignment(stem, mix, fps):
    """Check the placement of a known stem in the mix. Periodic ties favor zero lag."""
    import numpy as np
    from scipy.signal import correlate
    norm = float(np.linalg.norm(stem)) * float(np.linalg.norm(mix))
    if not norm:
        return dict(status="unverified")
    corr = np.abs(correlate(mix, stem, mode="full", method="fft")) / norm
    center = len(stem)-1
    near = slice(max(0, center-math.floor(SR/fps)), center+math.floor(SR/fps)+1)
    strongest = int(np.argmax(corr))
    local = int(np.argmax(corr[near])) + near.start
    chosen = local if corr[local] >= .97*corr[strongest] else strongest
    lag = (chosen-center)/SR
    strength = float(corr[chosen])
    status = "unverified" if strength < .015 else "shifted" if abs(lag) > 1/fps else "aligned"
    return dict(status=status, lagMs=round(1000*lag, 1), correlation=round(strength, 4))


def verify_export(movie, mix, fps):
    duration = probe_video(movie, fps)
    raw = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
        "stream=codec_type,start_time", "-of", "json", str(movie.resolve())], stderr=subprocess.PIPE)
    streams = json.loads(raw)["streams"]
    start = {}
    for stream in streams:
        start.setdefault(stream["codec_type"], float(stream.get("start_time", 0)))
    require("audio" in start and "video" in start, "Export needs both audio and video streams")
    sound = decode(movie)
    master = decode(mix)
    match = alignment(master, sound, fps)
    lag = match.get("lagMs", 0) + 1000*(start["audio"] - start["video"])
    aligned = (match.get("correlation", 0) >= .5 and abs(lag) <= 1000/fps
               and abs(len(master)/SR-duration) <= 1/fps+.001
               and abs(len(sound)/SR-duration) <= max(.05, 1/fps))
    return dict(passed=aligned, exportLagMs=round(lag, 1), videoSeconds=duration,
                audioSeconds=round(len(sound)/SR, 4), waveform=match)


def timeline(folder, fps, expected, check, video=None):
    require(folder.is_dir(), "Expected a project directory")
    tracks, paths_used = {}, {}
    signature = sha256(str((VERSION, fps, expected)).encode())
    for role, paths in SOURCES.items():
        source = next((folder/p for p in paths if (folder/p).is_file()), None)
        if source:
            require(source.resolve().is_relative_to(folder), "Keep audio stems inside the project")
            paths_used[role] = source
            tracks[role] = analyze(source, role, fps, expected if role == "music" else None)
            if role != "mix":
                signature.update(role.encode())
                signature.update(sha256(source.read_bytes()).digest())
    require(tracks, "Export out/voice.wav or audio/out/voiceover.wav and any aligned out/music.wav first")
    require(expected is None or "music" in tracks, "A known BPM requires an aligned music stem")
    report = dict(librosa=VERSION, fps=fps, tracks=tracks)
    if check:
        source = folder / "audio-cues.json"
        require(source.is_file(), "Create audio-cues.json from actual edit frames before rendering")
        cues = json.loads(source.read_text())
        signature.update(json.dumps(cues, sort_keys=True).encode())
        checks = check_cues(cues, tracks, fps)
        issues = []
        if not any(c["sync"] != "free" for c in checks):
            issues.append("no_checked_cues")
        if any(c["status"] in ("unverified", "off_grid") for c in checks):
            issues.append("review_cues")
        if "voice" not in tracks or tracks["voice"]["status"] == "silent":
            issues.append("missing_or_silent_voice")
        if "music" in tracks and tracks["music"]["status"] == "tempo_conflict":
            issues.append("tempo_conflict")
        if video:
            duration = probe_video(video, fps)
            report["videoDuration"] = duration
            if any(c["frame"] >= duration*fps for c in checks):
                issues.append("cue_outside_video")
            if "mix" not in tracks or tracks["mix"]["status"] == "silent":
                issues.append("missing_or_silent_mix")
            elif abs(tracks["mix"]["duration"]-duration) > 1/fps+.001:
                issues.append("mix_duration_mismatch")
            if "mix" in tracks:
                master = decode(paths_used["mix"])
                report["alignment"] = {}
                for role in ("voice", "music"):
                    if role in tracks:
                        match = alignment(decode(paths_used[role]), master, fps)
                        report["alignment"][role] = match
                        if match["status"] != "aligned":
                            issues.append(role + "_" + match["status"])
        report.update(signature=signature.hexdigest(), checks=checks, issues=issues, passed=not issues)
    require((folder/"out").resolve() == folder/"out", "Output must be local to this project")
    write_json(folder/"out/audio-map.json", report)
    return report


def run_report(command):
    result = subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()), *command],
                            capture_output=True, text=True)
    if result.returncode:
        raise TimingError(result.stdout.strip() or result.stderr.strip() or "Audio timing check failed")
    return json.loads(result.stdout)


def run_gate(folder, fps, video=None, bpm=None):
    command = ["check", str(folder), "--fps", str(fps)]
    if bpm is not None:
        command.extend(["--bpm", str(bpm)])
    if video:
        command.extend(["--video", str(video)])
    return run_report(command)["signature"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("install")
    sub.add_parser("status")
    verify = sub.add_parser("verify", help="Measure actual exported audio against the checked master")
    verify.add_argument("movie", type=Path)
    verify.add_argument("mix", type=Path)
    verify.add_argument("--fps", type=int, choices=FPS, required=True)
    for name in ("analyze", "map", "check"):
        p = sub.add_parser(name)
        p.add_argument("source", type=Path)
        p.add_argument("--fps", type=int, choices=FPS, required=True)
        p.add_argument("--bpm", type=float, help="Known tempo for comparison only")
        if name == "analyze":
            p.add_argument("--role", choices=SOURCES, required=True)
        if name == "check":
            p.add_argument("--video", type=Path)
    args = parser.parse_args()
    if args.command == "install":
        if not PYTHON.is_file():
            subprocess.run(["uv", "venv", "--python", "3.12", str(ENV)], check=True)
        subprocess.run(["uv", "pip", "install", "--python", str(PYTHON), "librosa=="+VERSION], check=True)
    if Path(sys.prefix).resolve() != ENV.resolve():
        require(PYTHON.is_file(), "Run python3 tools/audio_timing.py install once on this machine")
        os.execv(str(PYTHON), [str(PYTHON), "-B", __file__, *(["status"] if args.command == "install" else sys.argv[1:])])
    import librosa
    require(librosa.__version__ == VERSION, "Reinstall the pinned librosa environment")
    if args.command in ("status", "install"):
        print(json.dumps(dict(librosa=VERSION, sampleRate=SR, hop=HOP)))
        return 0
    if args.command == "verify":
        result = verify_export(args.movie, args.mix, args.fps)
        print(json.dumps(result, allow_nan=False))
        return 0 if result["passed"] else 2
    require(args.bpm is None or 20 <= args.bpm <= 360, "Expected a known tempo in BPM")
    if args.command == "analyze":
        require(args.bpm is None or args.role == "music", "Compare BPM only on music")
        result = analyze(args.source, args.role, args.fps, args.bpm)
    else:
        result = timeline(args.source.resolve(), args.fps, args.bpm, args.command == "check", getattr(args, "video", None))
        if args.command == "check":
            result = {k:v for k, v in result.items() if k != "tracks"}
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    return 2 if result.get("passed") is False else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except TimingError as exc:
        sys.exit(str(exc))
    except (ImportError, KeyError, IndexError, OSError, TypeError, ValueError, subprocess.SubprocessError):
        sys.exit("Check local media, cue JSON, ffmpeg/ffprobe and the audio environment")
