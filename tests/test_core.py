"""Модульные тесты ядра: каждое правило — образец, который оно ловит, и
чистый образец, который пропускает (N-08 DP-Verify)."""
import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

from dplearn import items, rules  # noqa: E402
from dplearn.derive import derive  # noqa: E402
from dplearn.plan import candidates, plan  # noqa: E402
from dplearn.store import (DataError, Definitions, _cross_check, check_events,  # noqa: E402
                           check_record, SCHEMAS, parse_input, prepare_new)

D0 = dt.date(2026, 10, 5)


def day(n):
    return (D0 + dt.timedelta(days=n)).isoformat()


def defs(**comps):
    d = Definitions()
    for cid, extra in comps.items():
        spec = {"id": cid, "title": cid, "layer": "knowledge", "ktype": "concept",
                "importance": 3, "required_level": 1}
        spec.update(extra)
        d.competencies[cid] = spec
        d.sources[cid] = "test"
    return d


def att(comp, item, gate, n, perf=100, grader="auto", support="S3", mode="assessment", **kw):
    ev = {"type": "attempt", "competency": comp, "item": item, "gate": gate, "mode": mode,
          "support": support, "performance": perf, "grader": grader, "date": day(n)}
    ev.update(kw)
    return ev


def run(d, evs, today):
    evs = prepare_new(evs, [], D0)
    probs = check_events(evs, d)
    assert not probs, probs
    return derive(d, evs, D0 + dt.timedelta(days=today))


class Quality(unittest.TestCase):
    def test_self_grade_and_full_guidance_do_not_count(self):
        d = defs(a={})
        st = run(d, [att("a", "i1", "knowledge", 0, grader="self"),
                     att("a", "i2", "knowledge", 0, support="S0")], 0)
        self.assertEqual(st.comps["a"].status, "unknown")
        self.assertIn("не засчитана", st.comps["a"].reason.replace("ни одна не засчитана", "не засчитана"))

    def test_independent_auto_counts_and_verifies(self):
        d = defs(a={})
        st = run(d, [att("a", "i1", "knowledge", 0)], 0)
        self.assertTrue(st.comps["a"].gates["knowledge"].verified)
        self.assertEqual(st.comps["a"].status, "mastered")

    def test_same_context_ai_counts_but_not_verified(self):
        d = defs(a={})
        st = run(d, [att("a", "i1", "knowledge", 0, grader="ai_same")], 0)
        g = st.comps["a"].gates["knowledge"]
        self.assertTrue(g.satisfied)
        self.assertFalse(g.verified)
        self.assertEqual(st.comps["a"].verified_level, 0)

    def test_grader_missing_seeded_errors_is_downgraded(self):
        d = defs(a={})
        probe = {"type": "grader_probe", "grader": "ai_fresh", "grader_model": "m1",
                 "seeded": "x", "caught": False, "date": day(0)}
        st = run(d, [probe, att("a", "i1", "knowledge", 0, grader="ai_fresh", grader_model="m1")], 0)
        a = st.comps["a"].attempts[0]
        self.assertEqual(a.grader_eff, "ai_same")
        self.assertFalse(st.comps["a"].gates["knowledge"].verified)
        caught = dict(probe, caught=True, grader_model="m2")
        st = run(d, [caught, att("a", "i1", "knowledge", 0, grader="ai_fresh", grader_model="m2")], 0)
        self.assertTrue(st.comps["a"].gates["knowledge"].verified)

    def test_seen_item_is_contaminated(self):
        d = defs(a={})
        evs = [{"type": "exposure", "item": "i1", "kind": "seen", "date": day(0)},
               att("a", "i1", "knowledge", 0)]
        st = run(d, evs, 0)
        self.assertEqual(st.comps["a"].attempts[0].fresh, "seen")
        self.assertEqual(st.comps["a"].attempts[0].q, 30)
        self.assertEqual(st.comps["a"].status, "unknown")

    def test_template_freshness_for_transfer(self):
        d = defs(a={"required_level": 5})
        st = run(d, [att("a", "t#1", "transfer", 0, mode="transfer"),
                     att("a", "t#2", "transfer", 1, mode="transfer")], 1)
        a1, a2 = st.comps["a"].attempts
        self.assertEqual(a1.fresh, "new")
        self.assertEqual(a2.fresh, "used")  # тот же шаблон — не новый контекст


class Gates(unittest.TestCase):
    def test_critical_needs_two_successes_on_distinct_days(self):
        d = defs(a={"critical": True})
        st = run(d, [att("a", "i1", "knowledge", 0), att("a", "i2", "knowledge", 0)], 0)
        self.assertFalse(st.comps["a"].gates["knowledge"].satisfied)
        st = run(d, [att("a", "i1", "knowledge", 0), att("a", "i2", "knowledge", 1)], 1)
        self.assertTrue(st.comps["a"].gates["knowledge"].satisfied)

    def test_same_item_twice_is_one_success(self):
        d = defs(a={"critical": True})
        st = run(d, [att("a", "i1", "knowledge", 0), att("a", "i1", "knowledge", 1)], 1)
        self.assertFalse(st.comps["a"].gates["knowledge"].satisfied)

    def test_latest_failure_closes_gate_and_marks_unstable(self):
        d = defs(a={})
        st = run(d, [att("a", "i1", "knowledge", 0), att("a", "i2", "knowledge", 1, perf=0)], 1)
        c = st.comps["a"]
        self.assertFalse(c.gates["knowledge"].satisfied)
        self.assertEqual(c.status, "unstable")

    def test_two_successes_after_failure_clear_instability(self):
        d = defs(a={})
        st = run(d, [att("a", "i1", "knowledge", 0), att("a", "i2", "knowledge", 1, perf=0),
                     att("a", "i3", "knowledge", 2), att("a", "i4", "knowledge", 3)], 3)
        self.assertFalse(st.comps["a"].gates["knowledge"].unstable)

    def test_levels_are_cumulative(self):
        d = defs(a={"required_level": 3})
        st = run(d, [att("a", "i1", "application", 0)], 0)
        self.assertEqual(st.comps["a"].level, 0)  # без узнавания и воспроизведения L3 не засчитан

    def test_knowledge_never_raises_skill_node(self):
        d = defs(k={"required_level": 2}, s={"layer": "skill", "ktype": "skill", "requires": ["k"], "required_level": 3})
        st = run(d, [att("k", "i1", "knowledge", 0), att("k", "i2", "recall", 0)], 0)
        self.assertEqual(st.comps["s"].status, "unknown")


class Memory(unittest.TestCase):
    def mastered_events(self):
        return [att("a", "i1", "knowledge", 0), att("a", "i2", "recall", 0),
                att("a", "i3", "recall", 7, mode="review")]

    def test_retention_requires_delay(self):
        d = defs(a={"required_level": 2})
        st = run(d, [att("a", "i1", "knowledge", 0), att("a", "i2", "recall", 0),
                     att("a", "i3", "recall", 3, mode="review")], 3)
        self.assertEqual(st.comps["a"].status, "strong")
        st = run(d, self.mastered_events(), 7)
        self.assertEqual(st.comps["a"].status, "mastered")

    def test_failed_probe_after_mastery_is_regressing(self):
        d = defs(a={"required_level": 2})
        evs = self.mastered_events() + [att("a", "i4", "recall", 40, perf=0, mode="review")]
        st = run(d, evs, 40)
        self.assertEqual(st.comps["a"].status, "regressing")

    def test_first_failure_on_new_gate_is_not_forgetting(self):
        d = defs(a={"required_level": 5})
        st = run(d, [att("a", "i1", "application", 0), att("a", "t#1", "transfer", 5, perf=0)], 5)
        self.assertFalse(st.comps["a"].attempts[1].probe)
        self.assertEqual(st.comps["a"].interval, rules.INTERVAL_START)

    def test_interval_grows_and_shrinks(self):
        d = defs(a={"required_level": 2})
        st = run(d, self.mastered_events(), 7)
        grown = st.comps["a"].interval
        self.assertGreater(grown, rules.INTERVAL_START)
        st = run(d, self.mastered_events() + [att("a", "i4", "recall", 40, perf=0, mode="review")], 40)
        self.assertLess(st.comps["a"].interval, grown)

    def test_stale_estimate_becomes_unknown(self):
        d = defs(a={})
        st = run(d, [att("a", "i1", "knowledge", 0)], rules.STALE_MIN_DAYS + 1)
        self.assertEqual(st.comps["a"].status, "unknown")
        self.assertIn("устарела", st.comps["a"].reason)


class Errors(unittest.TestCase):
    def base(self):
        return [att("a", "i1", "knowledge", 0, perf=0),
                {"type": "error", "id": "E-0001", "competency": "a", "class": "misconception",
                 "what": "x", "root": "a", "intervention": "y", "date": day(0)}]

    def test_closes_only_on_fresh_success(self):
        d = defs(a={})
        st = run(d, self.base() + [att("a", "i1", "knowledge", 1, closes=["E-0001"])], 1)
        self.assertEqual(st.errors["E-0001"]["status"], "diagnosed")  # та же задача — не закрывает
        st = run(d, self.base() + [att("a", "i2", "knowledge", 1, closes=["E-0001"])], 1)
        self.assertEqual(st.errors["E-0001"]["status"], "closed")

    def test_recurrence_is_systematic(self):
        d = defs(a={})
        evs = self.base() + [att("a", "i2", "knowledge", 1, closes=["E-0001"]),
                             {"type": "error", "id": "E-0002", "competency": "a",
                              "class": "misconception", "what": "x", "date": day(10)}]
        st = run(d, evs, 10)
        self.assertTrue(st.errors["E-0002"]["recurring"])
        self.assertTrue(st.errors["E-0002"]["systematic"])

    def test_root_in_prerequisite_blocks(self):
        d = defs(p={}, a={"requires": ["p"]})
        evs = [att("a", "i1", "knowledge", 0, perf=0), att("p", "j1", "knowledge", 0, perf=0),
               {"type": "error", "id": "E-0001", "competency": "a", "class": "knowledge_gap",
                "what": "x", "root": "p", "intervention": "y", "date": day(0)}]
        st = run(d, evs, 0)
        self.assertEqual(st.comps["a"].status, "blocked")
        keys = [x.key for x in candidates(d, st)]
        self.assertIn("foundation:p", keys)

    def test_intervene_before_retest(self):
        d = defs(a={})
        st = run(d, self.base(), 0)
        self.assertEqual(candidates(d, st)[0].key, "intervene:a")
        st = run(d, self.base() + [att("a", "i2", "knowledge", 1, mode="practice")], 1)
        self.assertEqual(candidates(d, st)[0].key, "retest:a")


class Planning(unittest.TestCase):
    def test_fatigue_keeps_only_short_closing_actions(self):
        d = defs(a={"importance": 5})
        st = run(d, [att("a", "i1", "knowledge", 0, perf=0)], 0)
        chosen, _, notes = plan(d, st, 60, fatigue=5)
        self.assertTrue(all(a.kind in rules.LOW_LOAD_ACTIONS for a in chosen))
        self.assertTrue(notes)

    def test_baseline_goes_top_down(self):
        d = defs(p={"importance": 5}, a={"requires": ["p"], "importance": 5})
        st = run(d, [], 0)
        keys = [x.key for x in candidates(d, st)]
        self.assertIn("baseline:a", keys)
        self.assertNotIn("baseline:p", keys)

    def test_budget_is_respected(self):
        d = defs(a={"importance": 5}, b={"importance": 5})
        st = run(d, [], 0)
        chosen, _, _ = plan(d, st, 15)
        self.assertLessEqual(sum(a.minutes for a in chosen), 15)

    def test_determinism(self):
        d = defs(p={}, a={"requires": ["p"], "required_level": 2})
        evs = [att("a", "i1", "knowledge", 0), att("p", "j1", "knowledge", 1, perf=0)]
        s1 = run(d, evs, 3)
        s2 = run(d, list(evs), 3)
        self.assertEqual([(c.id, c.status, c.reason, c.due) for c in s1.comps.values()],
                         [(c.id, c.status, c.reason, c.due) for c in s2.comps.values()])
        self.assertEqual([a.key for a in candidates(d, s1)], [a.key for a in candidates(d, s2)])


class Schema(unittest.TestCase):
    def test_unknown_key_is_error(self):
        probs = check_record({"id": "x", "title": "t", "layer": "skill", "ktype": "skill",
                              "importance": 3, "required_level": 2, "importanse": 4},
                             SCHEMAS["competency"], "c")
        self.assertTrue(any("importanse" in p for p in probs))

    def test_override_cannot_raise_status(self):
        d = defs(a={})
        evs = prepare_new([{"type": "override", "competency": "a", "status": "mastered",
                            "reason": "я понял", "date": day(0)}], [], D0)
        self.assertTrue(check_events(evs, d))

    def test_cycle_detected(self):
        d = defs(a={"requires": ["b"]}, b={"requires": ["a"]})
        self.assertTrue(any("цикл" in p for p in _cross_check(d)))

    def test_parse_fenced_block(self):
        evs = parse_input('Итог:\n```json\n[{"type": "note", "text": "x"}]\n```\n')
        self.assertEqual(evs[0]["type"], "note")


class Items(unittest.TestCase):
    TPL = {"id": "t", "competency": "a", "gate": "application", "format": "numeric",
           "text": "{x} + {y} = ?", "answer": "x + y", "tolerance": 0.0,
           "params": {"x": [1, 2, 3], "y": [10, 20]}}

    def test_variant_is_deterministic(self):
        self.assertEqual(items.render(self.TPL, 4), items.render(self.TPL, 4))

    def test_grading(self):
        d = defs(a={})
        d.templates["t"] = self.TPL
        _, _, key = items.lookup(d, "t#2")
        self.assertTrue(items.grade(d, "t#2", str(key))[0])
        self.assertFalse(items.grade(d, "t#2", str(key + 1))[0])

    def test_percent_and_comma(self):
        self.assertAlmostEqual(items.parse_number("8,7%"), 0.087)

    def test_safe_eval_rejects_code(self):
        for bad in ("__import__('os')", "x.__class__", "[1][0]", "open('f')"):
            with self.assertRaises(DataError):
                items.safe_eval(bad, {"x": 1})

    def test_fresh_seed_skips_used(self):
        self.assertEqual(items.fresh_seed("t", {"t#1": "used", "t#2": "seen"}), 3)


if __name__ == "__main__":
    unittest.main()
