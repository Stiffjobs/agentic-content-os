"""Deterministic cue and waveform tests. All data is synthetic and temporary."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import audio_timing as audio


class CueTests(unittest.TestCase):
    def setUp(self):
        self.tracks = {
            "music": dict(duration=4, beats=[audio.point(.5, 30), audio.point(1, 30)],
                          accents=[audio.point(1.2, 30)]),
            "voice": dict(duration=4, status="voice_envelope", phrases=[audio.point(1.5, 30)], pauses=[dict(start=31, end=43)]),
        }

    def cue(self, mode, f):
        return audio.check_cues(dict(fps=30, events=[dict(sync=mode, frame=f)]), self.tracks, 30)[0]

    def test_signed_frame_corrections_and_inclusive_tolerance(self):
        self.assertEqual(self.cue("beat", 12)["moveFrames"], 3)
        self.assertEqual(self.cue("beat", 33)["moveMs"], -100)
        self.assertEqual(self.cue("beat", 29)["status"], "aligned")
        self.assertEqual(self.cue("accent", 32)["targetFrame"], 36)
        self.assertEqual(self.cue("pause", 36)["moveFrames"], 0)
        self.assertEqual(self.cue("pause", 44)["moveFrames"], -1)
        self.assertEqual(self.cue("phrase", 49)["moveFrames"], -4)
        self.assertEqual(self.cue("free", 2)["status"], "intentional")

    def test_untrusted_cues_and_missing_stems(self):
        for value in (True, -1, 200, 1.3):
            with self.assertRaises(audio.TimingError):
                self.cue("beat", value)
        with self.assertRaises(audio.TimingError):
            self.cue("unknown", 3)
        with self.assertRaises(audio.TimingError):
            audio.check_cues({"fps":24,"events":[dict(sync="beat", frame=2)]}, self.tracks, 30)
        self.tracks["mix"] = self.tracks.pop("music")
        self.assertEqual(self.cue("beat", 15)["status"], "unverified")

    def test_timing_receipt_invalidates_after_cue_or_audio_changes(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(audio, "analyze", return_value=self.tracks["voice"]):
            root = Path(tmp).resolve()
            (root/"out").mkdir()
            stem, cues = root/"out/voice.wav", root/"audio-cues.json"
            stem.write_bytes(b"fixture")
            def check(mode, f):
                audio.write_json(cues, dict(fps=30, events=[dict(sync=mode, frame=f)]))
                return audio.timeline(root, 30, None, True)
            first = check("phrase", 45)
            self.assertTrue(first["passed"])
            self.assertNotEqual(first["signature"], check("phrase", 44)["signature"])
            stem.write_bytes(b"new")
            self.assertNotEqual(first["signature"], check("phrase", 45)["signature"])
            self.assertFalse(check("free", 45)["passed"])
            self.assertFalse(check("beat", 45)["passed"])
            with self.assertRaises(audio.TimingError):
                audio.timeline(root, 30, 120, True)
            self.assertFalse(check("phrase", 39)["passed"])
            with patch.object(audio,"probe_video",return_value=2):
                report = audio.timeline(root, 30, None, True, root/"out/video.mp4")
                self.assertIn("missing_or_silent_mix", report["issues"])

    def test_export_accounts_for_container_offset_and_weak_matches(self):
        streams = [{"codec_type":"video","start_time":"0"}, {"codec_type":"audio","start_time":"0.25"}]
        with patch.object(audio, "probe_video", return_value=4), patch.object(audio, "decode", return_value=range(4*audio.SR)), \
                patch.object(audio.subprocess, "check_output", side_effect=lambda *a, **k: json.dumps(dict(streams=streams))), \
                patch.object(audio, "alignment", return_value=dict(status="aligned", lagMs=0, correlation=.98)) as match:
            def verify():
                return audio.verify_export(Path("movie.mp4"), Path("mix.wav"), 24)
            self.assertEqual(verify()["exportLagMs"], 250)
            self.assertFalse(verify()["passed"])
            streams[1]["start_time"] = "0"
            self.assertTrue(verify()["passed"])
            match.return_value["correlation"] = .02
            self.assertFalse(verify()["passed"])

    def test_waveforms_in_isolated_librosa_environment(self):
        python = Path(os.environ.get("CONTENT_OS_AUDIO_TEST_PYTHON", audio.PYTHON))
        if not python.is_file():
            self.skipTest("Optional audio environment not installed")
        subprocess.run([str(python), "-B", str(Path(__file__).resolve()), "waveforms"], check=True, timeout=90)


def waveforms():
    import librosa
    import numpy as np
    import soundfile as sf
    assert librosa.__version__ == audio.VERSION
    sr = audio.SR
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        out = root/"out"
        out.mkdir()
        for bpm in (78, 90, 96, 114, 120, 144):
            times = np.arange(.25, 12, 60/bpm)
            y = librosa.clicks(times=times, sr=sr, length=12*sr, click_duration=.035)
            sf.write(out/"music.wav",y,sr)
            music = audio.analyze(out/"music.wav", "music", 30, bpm)
            assert music["status"] == "supported_pulse" and abs(music["bpm"]-bpm) < 1
            assert len(music["beats"]) >= len(times)-1
            assert max(min(abs(times-p["sec"])) for p in music["beats"]) < 1/60
        assert audio.rhythm(y, 30, True, 72)["status"] == "tempo_conflict"
        assert not audio.rhythm(y, 30, False, None)["beats"]
        assert not audio.rhythm(y[:sr], 30, True, None)["beats"]
        random_times = np.sort(np.random.default_rng(1).uniform(0, 12, 150))
        irregular = librosa.clicks(times=random_times, sr=sr, length=12*sr)
        assert not audio.rhythm(irregular, 30, True, None)["beats"]
        sf.write(out/"voice.wav",np.zeros(sr),sr)
        assert audio.analyze(out/"voice.wav","voice",30)["status"] == "silent"
        voice = np.random.default_rng(1).normal(0,.06,len(y))
        voice[2*sr:3*sr] = 0
        sf.write(out/"voice.wav",voice,sr)
        info = audio.analyze(out/"voice.wav","voice",30)
        assert "bpm" not in info and info["pauses"][0]["start"] < 75 < info["pauses"][0]["end"]
        mixed = voice + y*.15
        assert audio.alignment(y, mixed, 30)["status"] == "aligned"
        moved = np.roll(mixed, sr//5)
        assert audio.alignment(voice, moved, 30)["lagMs"] == 200
        assert audio.alignment(y, moved, 30)["status"] == "shifted"
        sf.write(out/"mix.wav",mixed,sr)
        audio.write_json(root/"audio-cues.json", dict(fps=30, events=[dict(frame=75,sync="pause"),dict(frame=20,sync="beat")]))
        with patch.object(audio,"probe_video",return_value=12):
            report = audio.timeline(root,30,None,True,out/"video.mp4")
            assert report["passed"], report["issues"]
            sf.write(out/"mix.wav",moved,sr)
            report = audio.timeline(root,30,None,True,out/"video.mp4")
            assert "voice_shifted" in report["issues"] and "music_shifted" in report["issues"]


if __name__ == "__main__":
    if sys.argv[1:] == ["waveforms"]:
        waveforms()
    else:
        unittest.main()
