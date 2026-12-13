"""Exercise real selection and project reservation in a disposable brand root."""
import io
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import feedback as fb
import opuscar as op
import test_creative_learning as fixtures


class MotionReplay(unittest.TestCase):
    setUp = fixtures.CreativeReplay.setUp
    sample = fixtures.CreativeReplay.sample
    plan = fixtures.CreativeReplay.plan

    def choose(self, styles=None, avoid=None):
        return fb.pick("ig_main", self.context, {"survivors": [fixtures.entry()]}, False,
                       "proof_number", [fixtures.TAGS], styles=styles, avoid=avoid)

    def reserve(self, result, slug):
        args = SimpleNamespace(profile="ig_main", project=slug, command="start")
        guide = fb.ROOT / "styles" / result["action"]["motion"] / "STYLE.md"
        guide.parent.mkdir(parents=True, exist_ok=True)
        guide.touch()
        with patch.object(op, "LIB", fb.ROOT), patch.object(op, "check_revision"), \
                patch("sys.stdin", io.StringIO(json.dumps(result))):
            return op.production(args)

    def test_each_scenario_rotates_across_distinct_motion_families(self):
        self.assertEqual(len(op.FAMILY), 99)
        for scenario in op.ROUTES:
            history = []
            for _ in range(16):
                name = op.shortlist(dict(scenario=scenario, presentation="demo"), history)[0]
                self.assertNotIn(name, history[:4])
                self.assertNotIn(op.FAMILY[name], [op.FAMILY[s] for s in history[:2]])
                history.insert(0, name)

    def test_draft_reservation_prevents_stale_reuse_without_training(self):
        picked = self.choose(["swiss-motion"])
        self.reserve(picked, "first")
        with self.assertRaises(op.MotionError):
            self.reserve(picked, "stale")
        with self.assertRaises(op.MotionError):
            self.choose(["bauhaus-shapes"])
        self.assertFalse((fb.ROOT / "video/stale").exists())
        for i in range(5):
            self.reserve(self.choose(), f"next-{i}")
        self.assertEqual(len(self.plan()["recentMotion"]), 4)
        self.assertEqual(self.plan()["counts"]["post"], 0)
        self.assertNotIn("recentMotion", self.plan(key="threads_main"))
        self.assertEqual(op.recent(fb.ROOT, "other", []), [])

    def test_confirmed_history_and_local_evidence_change_next_motion(self):
        batch = []
        for i in range(8):
            row = dict(self.choice, motion=("paper-popup", "microgame")[i%2])
            batch += self.sample(20-i, i%2, row)
        for i, name in enumerate(("risograph", "teardown", "swiss-motion", "watercolor")):
            batch += self.sample(10-i, 0, dict(self.choice, motion=name))
        fb.write_batch("ig_main", batch)
        result = self.choose(["paper-popup", "microgame"])
        self.assertEqual(result["opuscar"]["test"]["control"]["motion"], "microgame")
        self.assertEqual(result["action"]["motion"], "microgame")
        self.assertEqual(self.plan()["recentMotion"][0], "watercolor")
        self.assertEqual(fb.write_batch("ig_main", batch)["changed"], 0)
        with self.assertRaises(op.MotionError):
            self.choose(["risograph", "impasto"])

    def test_context_proof_queue_scope_and_unsafe_inputs(self):
        self.assertNotEqual(op.shortlist(self.choice, [])[0],
                            op.shortlist(dict(self.choice, presentation="steps"), [])[0])
        self.assertEqual(self.choose(["swiss-motion", "paper-popup"], ["art-deco"])["action"]["motion"], "paper-popup")
        for name in ("../escape", "arbitrary", "https://invalid"):
            with self.assertRaises(ValueError):
                self.choose([name])
            with self.assertRaises(ValueError):
                fb.write_batch("ig_main", self.sample(4, choice=dict(self.choice, motion=name)))
        with self.assertRaises(ValueError):
            op.project(fb.ROOT, "../escape")
        with self.assertRaises(ValueError):
            fb.write_batch("threads_main", self.sample(4, choice=dict(self.choice, format="plain_text", motion="microgame")))
        picked = self.choose()
        self.state["circuitBreaker"]["status"] = "TRIPPED"
        with self.assertRaises(ValueError):
            self.reserve(picked, "paused")
        self.assertFalse((fb.ROOT / "video").exists())

    def test_inverted_recolour_is_still_the_same_composition(self):
        vertical = [255 if i%36 < 15 else 0 for i in range(36*64)]
        horizontal = [255 if i//36 < 32 else 0 for i in range(36*64)]
        source = [op.edges(vertical)]*5
        recoloured = [op.edges([200-int(v*.6) for v in vertical])]*5
        self.assertEqual(op.similarity(source, recoloured), 5)
        self.assertEqual(op.similarity(source, [op.edges(horizontal)]*5), 0)

    def test_render_invokes_library_with_external_project_and_vertical_frame(self):
        result = self.reserve(self.choose(), "test")
        args = SimpleNamespace(profile="ig_main", project="test", command="video", fps=30, bpm=None)
        with patch.object(op, "LIB", fb.ROOT), patch.object(op, "check_revision"), \
                patch.object(op.subprocess, "run") as run:
            with self.assertRaises(op.MotionError):
                op.production(args)
            for name in ("TREATMENT.md", "index.html"):
                (fb.ROOT / "video/test" / name).write_text("fixture")
            with patch.object(op.audio_timing, "run_gate", side_effect=op.audio_timing.TimingError("off_grid")):
                with self.assertRaises(op.audio_timing.TimingError):
                    op.production(args)
                run.assert_not_called()
            with patch.object(op.audio_timing, "run_gate", return_value="verified") as gate:
                op.production(args)
                gate.assert_called_once()
            self.assertEqual(run.call_args.args[0][:3], ["node", "core/render/video.mjs", result["project"]])
            self.assertIn("1080x1920", run.call_args.args[0])
            args.command, args.cover = "finish", .5
            (fb.ROOT / "video/test/out/mix.wav").touch()
            run.reset_mock()
            with patch.object(op.audio_timing, "run_gate", return_value="changed"):
                with self.assertRaisesRegex(op.MotionError, "Rerender"):
                    op.production(args)
                run.assert_not_called()
            args.command = "stills"
            args.times = [.5, 1.2]
            op.production(args)
            self.assertIn("0.5", run.call_args.args[0])

    def test_prune_clears_intermediates_keeps_latest_four_reels_and_skips_drafts(self):
        video_root = fb.ROOT / "video"
        action = dict(self.choice, motion="microgame")
        for i in range(5):
            folder = video_root / f"done-{i}"
            (folder / "out").mkdir(parents=True)
            (folder / "voice").mkdir()
            (folder / "stills2").mkdir()
            (folder / "opuscar.json").write_text(json.dumps(dict(
                profile="ig_main", created=f"2020-01-0{5-i}T00:00:00+00:00", revision=op.REV, action=action)))
            (folder / "index.html").write_text("<html/>")
            (folder / "out/reel.mp4").write_bytes(b"r" * 100)
            (folder / "out/video.mp4").write_bytes(b"v" * 200)
            (folder / "out/mix.wav").write_bytes(b"w" * 300)
            (folder / "out/frame0.png").write_bytes(b"f" * 50)
            (folder / "voice/seg.wav").write_bytes(b"s" * 80)
            (folder / "stills2/s0.png").write_bytes(b"p" * 40)
            row = self.sample(10-i, choice=action)[0]
            fb.write_batch("ig_main", [row], project=folder.name)
        draft = video_root / "in-progress"
        (draft / "out").mkdir(parents=True)
        (draft / "opuscar.json").write_text(json.dumps(dict(
            profile="ig_main", created="2026-12-19T00:00:00+00:00", revision=op.REV, action={})))
        (draft / "out/video.mp4").write_bytes(b"keep-draft")
        (draft / "out/reel.mp4").write_bytes(b"unpublished")
        legacy = video_root / "legacy/out"
        legacy.mkdir(parents=True)
        (legacy / "reel.mp4").write_bytes(b"legacy")
        other = video_root / "other-profile"
        (other / "out").mkdir(parents=True)
        (other / "opuscar.json").write_text(json.dumps(dict(
            profile="ig_other", created="2026-12-01T00:00:00+00:00", revision=op.REV, action={})))
        (other / "out/reel.mp4").write_bytes(b"other")
        (other / "out/video.mp4").write_bytes(b"other-int")
        with self.assertRaises(op.MotionError):
            op.prune(fb.ROOT, "ig_main", keep=3)
        report = op.prune(fb.ROOT, "ig_main", keep=4)
        self.assertEqual(report["keptReels"], ["done-4", "done-3", "done-2", "done-1"])
        self.assertGreater(report["freedBytes"], 0)
        self.assertEqual(report["protected"], 2)
        self.assertEqual(op.prune(fb.ROOT, "ig_main")["removedEntries"], 0)
        self.assertEqual((legacy / "reel.mp4").read_bytes(), b"legacy")
        self.assertTrue((draft / "out/reel.mp4").exists())
        for i in range(1, 5):
            self.assertTrue((video_root / f"done-{i}/out/reel.mp4").is_file())
            self.assertFalse((video_root / f"done-{i}/out/video.mp4").exists())
            self.assertFalse((video_root / f"done-{i}/voice").exists())
            self.assertFalse((video_root / f"done-{i}/stills2").exists())
        self.assertFalse((video_root / "done-0/out/reel.mp4").exists())
        self.assertTrue((video_root / "done-0/opuscar.json").is_file())
        self.assertTrue((video_root / "done-0/index.html").is_file())
        self.assertTrue((draft / "out/video.mp4").is_file())
        self.assertTrue((other / "out/video.mp4").is_file())

    def test_binding_requires_exact_delivery_and_rejects_remade_output(self):
        action = dict(self.choice, motion="microgame")
        row = self.sample(5, choice=action)[0]
        row["slot"] = 2
        for project in ("original", "copy"):
            folder = fb.ROOT / "video" / project
            (folder / "out").mkdir(parents=True)
            (folder / "opuscar.json").write_text(json.dumps(dict(
                profile="ig_main", created="2020-01-01T00:00:00+00:00", action=action)))
            (folder / "out/reel.mp4").write_bytes(b"checked")
            (folder / "out/mix.wav").write_bytes(b"original")
        with self.assertRaises(op.MotionError):
            fb.write_batch("ig_main", [dict(row, motion="paper-popup")], project="original")
        self.assertEqual(self.plan()["counts"]["post"], 0)
        fb.write_batch("ig_main", [row])
        self.assertEqual(op.prune(fb.ROOT, "ig_main")["protected"], 2)
        self.assertEqual(fb.write_batch("ig_main", [row], project="original")["changed"], 0)
        fb.write_batch("ig_main", [row], project="original")
        with self.assertRaises(op.MotionError):
            fb.write_batch("ig_main", [row], project="copy")
        with self.assertRaises(op.MotionError):
            fb.write_batch("ig_main", [dict(row, slot=3)], project="original")
        _, path = fb.profile_store(self.cfg, "ig_main")
        _, totals = fb.load_events(path, fb.timestamp(row["at"]), fb.timestamp(row["at"]))
        self.assertEqual(totals["post"], 1)
        movie = fb.ROOT / "video/original/out/reel.mp4"
        movie.write_bytes(b"updated")
        self.assertEqual(op.prune(fb.ROOT, "ig_main")["removedEntries"], 0)
        self.assertTrue(movie.with_name("mix.wav").exists())

    def test_confirmed_cleanup_preserves_scripts_shared_media_and_latest_edits(self):
        action = dict(self.choice, motion="microgame")
        row = self.sample(6, choice=action)[0]
        folder = fb.ROOT / "video" / "verified"
        (folder / "out").mkdir(parents=True)
        (folder / "voice").mkdir()
        (folder / "opuscar.json").write_text(json.dumps(dict(
            profile="ig_main", created="2020-01-01T00:00:00+00:00", action=action)))
        (folder / "out/reel.mp4").write_bytes(b"checked")
        (folder / "voice/script.py").touch()
        (folder / "voice/gen.wav").write_bytes(b"generated")
        shared = fb.ROOT / "shared"
        shared.mkdir()
        (shared / "keep.wav").touch()
        (folder / "voice/shared").symlink_to(shared)
        (folder / "out/mix.wav").symlink_to(shared / "keep.wav")
        fb.write_batch("ig_main", [row], project="verified")
        fb.write_batch("ig_main", [dict(kind="post", at=row["at"], moveTo=self.sample(5)[0]["at"])], True)
        self.assertEqual(op.prune(fb.ROOT, "ig_main")["freedBytes"], 9)
        self.assertTrue((folder / "voice/script.py").exists())
        self.assertTrue((shared / "keep.wav").exists())
        self.assertTrue((folder / "out/mix.wav").is_symlink())
        self.assertEqual(op.prune(fb.ROOT, "ig_main")["keptReels"], ["verified"])

    def presenter_fixture(self):
        from hashlib import sha256
        root = fb.ROOT
        assets = root / "assets/ig-host"
        (assets / "v1").mkdir(parents=True)
        (assets / "v1/host.js").write_bytes(b"host")
        (assets / "brand.js").write_bytes(b"brand")
        (assets / "STYLE.md").write_text("fixture")
        handle = next(p["handle"] for p in self.cfg["allowlistedProfiles"] if p["key"] == "ig_main")
        brand = self.cfg["brand"]
        style = dict(title="Demo", category="Guide", slug="brand-host", profile="ig_main",
                     format="voiced_reel", handle=handle, brand=brand.get("name") if isinstance(brand, dict) else brand,
                     brandJsSha256=sha256(b"brand").hexdigest())
        (assets / "style.json").write_text(json.dumps(style))
        identity = dict(profile="ig_main", status="ready", revision="v1", voice="Demo", voiceId="speaker",
                        hostJsSha256=sha256(b"host").hexdigest())
        (assets / "identity.json").write_text(json.dumps(identity))
        (root / "HOOK_LAB.md").write_text("")
        return assets, handle

    def select_host(self):
        return fb.pick("ig_main", self.context, {"survivors": [fixtures.entry()]}, False,
                       "proof_number", [fixtures.TAGS], styles=["swiss-motion"],
                       speaker="brand-host", date="2027-01-06")

    def test_presenter_is_local_and_independent_from_motion(self):
        self.assertEqual(op.presenter.catalog(fb.ROOT, self.cfg), {})
        assets, _ = self.presenter_fixture()
        selection = self.select_host()
        self.assertEqual(self.choose(["swiss-motion"])["action"], selection["action"])
        self.reserve(selection, "presenter-demo")
        folder = fb.ROOT.resolve() / "video/presenter-demo"
        actor = json.loads((folder / "opuscar.json").read_text())["presenter"]
        self.assertEqual(actor, selection["presenter"])
        (folder / "voice").mkdir()
        cues = folder / "voice/cues.json"
        cues.write_text('{"voiceId":"wrong"}')
        with self.assertRaises(op.presenter.PresenterError):
            op.presenter.verify(folder, actor)
        cues.write_text('{"voiceId":"speaker"}')
        op.presenter.verify(folder, actor)
        (folder / "brand.js").write_text("edited")
        with self.assertRaises(op.presenter.PresenterError):
            op.presenter.verify(folder, actor)
        with self.assertRaises(op.presenter.PresenterError):
            op.presenter.catalog(fb.ROOT, dict(self.cfg, brand="unrelated"))

    def test_presenter_rechecks_slot_and_assets(self):
        assets, handle = self.presenter_fixture()
        selection = self.select_host()
        log = fb.ROOT / "HOOK_LAB.md"
        log.write_text(f"| 2027-01-05 | `{handle}` IG Reel | example | [host:v1] | title | - | - | scheduled |")
        with self.assertRaises(op.presenter.PresenterError):
            self.reserve(selection, "blocked")
        self.assertFalse((fb.ROOT / "video/blocked").exists())
        log.write_text("")
        (assets / "v1/host.js").write_text("edited")
        with self.assertRaises(op.presenter.PresenterError):
            self.select_host()
