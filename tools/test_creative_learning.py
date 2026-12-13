"""Synthetic replays against each workspace's own policy. No live state writes."""
import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from content_core import classify_hook_family
import creative_learning as creative
import feedback as fb


SHAPE = "probe.object.gap.demo"
TAGS = dict(formula="receipt", visual="screen", spoken="claim", overlay="number", payoff="early_demo")


def scores(bite=20, judge=50):
    return dict(scroll_stop_bite=bite, reader_first_value=20, format_fit=16,
                conversion_mechanic=10, voice_hygiene=13, judge=judge)


def entry(bite=20, points=1, family="proof_number"):
    pred = scores(bite)
    pred.pop("judge")
    pred["tw_voice_hygiene"] = pred.pop("voice_hygiene")
    return dict(account="official", platform="ig_reel", hook_family=family,
                passed_hard_gates=True, hard_failures=[], llmPoints=points,
                subscores=pred, total_score=sum(pred.values()))


class CreativeReplay(unittest.TestCase):
    def setUp(self):
        self.cfg = fb.config()
        self.state = fb.load_state()
        self.state["circuitBreaker"] = {"status": "NORMAL"}
        self.state["policyConfig"]["exploreRatio"] = 0.3
        persona = next(iter(self.state["arms"]["personas"]))
        for arm in [*self.state["arms"]["personas"].values(), *self.state["arms"]["channels"].values()]:
            arm.update(status="TESTING", cooldownUntil=None)
        topic = next(iter(self.cfg["feedback"]["topics"]))
        self.context = (topic, persona, "workflow", "voiced_reel", "demo")
        self.choice = dict(kind="post", topic=topic, persona=persona, scenario="workflow",
                           hook="proof_number", format="voiced_reel", presentation="demo", **TAGS)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        (root / "state").mkdir()
        for name, value in (("ROOT", root), ("load_state", lambda: self.state), ("config", lambda: self.cfg)):
            mock = patch.object(fb, name, value)
            mock.start()
            self.addCleanup(mock.stop)

    def plan(self, options=None, key="ig_main"):
        return fb.read_plan(self.cfg, self.state, key, options)

    def sample(self, day, success=0, choice=None, hours=48, **metrics):
        at = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=day)).replace(
            hour=0, minute=0, second=0, microsecond=0).isoformat()
        row = dict(choice or self.choice, at=at)
        result = dict(kind="post", at=at, hours=hours, views=200, negative=0, qualified=success, responses=success)
        return [row, dict(result, **metrics)]

    def pick(self, pool, designs, fixed="proof_number"):
        return fb.pick("ig_main", self.context, dict(survivors=pool), True, fixed, designs)

    def test_catalog_scoped_and_structured(self):
        self.assertEqual(len(creative.FORMULAS), 26)
        families = self.cfg["scoring"]["scenarioHookFamilies"]["workflow"]
        self.assertNotIn("imperative_stop", creative.guide(families))
        for family in creative.CATALOG:
            for item in creative.guide([family])[family]:
                self.assertTrue(all(item.values()))
                self.assertEqual(classify_hook_family(item["opener"]), family)
                creative.validate_tags(dict(hook=family, formula=item["formula"]), "threads")

    def test_rank_each_layer_separately_and_prevent_cross_treatment_pooling(self):
        for key, alt in (("formula", "time_delta"), ("visual", "split"), ("spoken", "question"),
                         ("overlay", "label"), ("payoff", "steps"), ("payoff", "live_edit")):
            variants = [self.choice, dict(self.choice, **{key: alt})]
            self.assertEqual(self.plan(variants)["test"]["vary"], key)
        with self.assertRaises(ValueError):
            self.plan([self.choice, dict(self.choice, visual="motion", spoken="question")])
        batch = []
        for i in range(6):
            batch += self.sample(i+4, i%2, dict(self.choice, visual=("screen", "motion")[i%2]))
        fb.write_batch("ig_main", batch)
        options = [self.choice, dict(self.choice, visual="motion")]
        self.assertEqual(self.plan(options)["test"]["control"]["visual"], "motion")
        self.assertEqual(self.plan([dict(r, spoken="question") for r in options])["test"]["mode"], "probe")
        self.assertEqual(self.plan(key="threads_main")["counts"]["post"], 0)

    def test_prevent_context_drift_between_tournament_and_pick(self):
        original = {k:v for k,v in self.choice.items() if k not in TAGS}
        payload = dict(survivors=[entry()], feedback={"next":original})
        self.assertEqual(fb.pick("ig_main", self.context, payload, False, None, [TAGS])["index"], 0)
        wrong = (*self.context[:-1], "steps")
        with self.assertRaisesRegex(ValueError, "context mismatch"):
            fb.pick("ig_main", wrong, payload, False, None, [TAGS])

    def test_one_approved_caption_can_test_visual_alone(self):
        batch = []
        for i in range(8):
            choice = dict(self.choice, visual=("screen", "split")[i%2])
            batch += self.sample(i+3, i%2, choice)
        fb.write_batch("ig_main", batch)
        args = ("ig_main", self.context, dict(survivors=[entry()]), False, "proof_number", [TAGS])
        result = fb.pick(*args, alternate={"visual": "split"})
        self.assertEqual(result["index"], 0)
        self.assertEqual(result["action"]["visual"], "split")
        self.assertNotIn("judge", result["action"]["prediction"])
        for bad in ({"formula":"loss"}, {"visual":"screen"}, {"visual":"split", "spoken":"story"}):
            with self.assertRaises(ValueError):
                fb.pick(*args, alternate=bad)

    def test_pick_uses_confirmed_formula_over_higher_copy_score(self):
        designs = [TAGS, dict(TAGS, formula="time_delta")]
        batch = []
        for i in range(6):
            batch += self.sample(i+3, i%2, dict(self.choice, **designs[i%2]))
        fb.write_batch("ig_main", batch)
        probe = self.pick([entry(), entry(12, 0)], designs)
        self.assertEqual(probe["designTest"]["mode"], "explore")
        self.assertEqual(probe["designTest"]["control"]["formula"], "time_delta")
        self.assertEqual(probe["action"]["formula"], "receipt")
        fb.write_batch("ig_main", self.sample(9, 1, dict(self.choice, formula="time_delta")))
        result = self.pick([entry(), entry(12, 0)], designs)
        self.assertEqual(result["action"]["formula"], "time_delta")
        self.assertEqual(result["action"]["prediction"]["judge"], 0)
        self.assertEqual(result["designTest"]["vary"], "formula")
        self.assertEqual(self.plan([self.choice, dict(self.choice, formula="loss")])["test"]["evidence"][0]["n"], 3)
        parent = [{k:v for k,v in self.choice.items() if k not in TAGS}]
        parent.append(dict(parent[0], hook="pain_question"))
        self.assertEqual(self.plan(parent)["test"]["evidence"][0]["n"], 7)

    def test_no_bypass_for_invalid_design_gate_breaker_or_profile(self):
        for design in (dict(TAGS, formula="duplicate"), dict(TAGS, formula="probe.object.raw.demo"),
                       dict(TAGS, text="free"), {"formula":"receipt"}, dict(TAGS, visual="private")):
            with self.assertRaises(ValueError):
                self.pick([entry()], [design])
        for candidate in (dict(entry(), passed_hard_gates=False), dict(entry(), platform="threads"),
                          dict(entry(), account="other"), entry(family="imperative_stop")):
            with self.assertRaises(ValueError):
                self.pick([candidate], [TAGS])
        with self.assertRaises(ValueError):
            self.pick([entry(points=0), entry(points=0)], [TAGS, TAGS])
        self.state["circuitBreaker"]["status"] = "TRIPPED"
        with self.assertRaises(ValueError):
            self.pick([entry()], [TAGS])

    def test_reel_missing_metrics_never_train_or_mask_early_warnings(self):
        batch = []
        for i in (9, 8, 7):
            batch += self.sample(i, starts=100, held3=80, completed=60, reach=100, shares=3)
        batch += self.sample(6, starts=100, held3=30, completed=20, reach=120, likes=0, shares=0, dms=0)
        batch += self.sample(5, starts=100, held3=80, completed=25)
        batch += self.sample(4, starts=100)
        batch += self.sample(3, hours=24, starts=100, held3=5)
        fb.write_batch("ig_main", batch)
        report = self.plan()
        self.assertEqual([x["test"] for x in report["reelDiagnostics"]], [None]*3 + ["visual","payoff"])
        self.assertIn("test_new_opener", [x["action"] for x in report["warnings"]])
        self.assertEqual(report["counts"]["post"], 6)
        self.assertNotIn("share", report["reelDiagnostics"][-1]["rates"])

    def test_invalid_batch_rolls_back_without_free_text(self):
        for bad in (dict(starts=7, held3=9), dict(held3=2), dict(starts=8, held3=1, completed=2),
                    dict(starts=True), dict(starts=-1)):
            with self.assertRaises(ValueError):
                fb.write_batch("ig_main", self.sample(3, **bad))
        for pred in (dict(scores(), judge=105), dict(scores(), name="private"), dict(scores(), judge=True)):
            with self.assertRaises(ValueError):
                fb.write_batch("ig_main", self.sample(3, choice=dict(self.choice, prediction=pred)))
        self.assertEqual(self.plan()["pending"], [])

    def test_audit_contrasts_within_account_and_abstains_on_ties(self):
        def group(scale):
            return [dict(views=i*scale, formula=f) for i, f in enumerate(
                ["loss","receipt","loss","time_delta","receipt",SHAPE], 1)]
        a, b = group(1), group(10000)
        self.assertFalse(creative.audit([a])["hypotheses"])
        report = creative.audit([a, b, a[:2], [a[0]]*6])
        self.assertEqual(report["hypotheses"], [SHAPE])
        self.assertEqual(report["skipped"], 2)
        self.assertEqual(report["top"], report["bottom"])
        a[-1]["formula"] = b[-1]["formula"] = "unknown"
        self.assertEqual(creative.audit([a, b])["hypotheses"], [])
        self.assertFalse(self.plan()["discoveries"])
        with self.assertRaises(ValueError):
            creative.audit([[dict(a[0], caption="private")]])

    def test_own_discovery_needs_repeated_real_actions_and_can_be_retracted(self):
        choice = dict(self.choice, formula=SHAPE)
        batch = []
        for day in (7, 6, 5):
            batch += self.sample(day, 1, choice)
        fb.write_batch("ig_main", batch)
        self.assertEqual(self.plan()["discoveries"][0]["formula"], SHAPE)
        self.assertEqual(fb.write_batch("ig_main", batch)["changed"], 0)
        fb.write_batch("ig_main", [dict(batch[-1], negative=1)], True)
        self.assertFalse(self.plan()["discoveries"])

    def test_live_calibration_changes_selection_reversibly_without_mutating_raw_scores(self):
        pool = [entry(22, 1), entry(16, 0)]
        pool[1]["subscores"]["reader_first_value"] += 5
        pool[1]["total_score"] += 5
        pool[1]["subscores"]["conversion_mechanic"] += 4
        pool[1]["total_score"] += 4
        self.assertEqual(self.pick(pool, [TAGS, TAGS])["index"], 0)
        batch = []
        for i in range(12):
            pred = scores(21 if i%2 else 15, 100 if i%2 else 0)
            batch += self.sample(20-i, 1-i%2, dict(self.choice, prediction=pred))
        fb.write_batch("ig_main", batch[:-2])
        self.assertEqual(self.plan()["calibration"]["voiced_reel"]["judge"]["weight"], 1)
        fb.write_batch("ig_main", batch[-2:])
        result = self.pick(pool, [TAGS, TAGS])
        self.assertEqual(result["calibration"]["judge"]["weight"], .5)
        self.assertEqual(result["index"], 1)
        self.assertEqual(result["action"]["prediction"]["scroll_stop_bite"], 16)
        self.assertFalse(self.plan(key="threads_main")["calibration"])
        fb.write_batch("ig_main", [dict(batch[-1], views=1)], True)
        self.assertEqual(self.pick(pool, [TAGS, TAGS])["index"], 0)
