"""Сценарии-тесты системы (§64): каждое ожидание каждого шага сбывается,
а данные пилота и шаблона learner/ проходят проверку."""
import glob
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from dplearn import simulate  # noqa: E402

DPL = [sys.executable, "-X", "utf8", os.path.join(ROOT, "tools", "dpl")]


class Scenarios(unittest.TestCase):
    def test_every_scenario(self):
        paths = sorted(glob.glob(os.path.join(ROOT, "tests", "scenarios", "*.toml")))
        self.assertTrue(paths, "нет ни одного сценария — пустая проверка не проверка")
        for p in paths:
            with self.subTest(scenario=os.path.basename(p)):
                _, _, results = simulate.run(p)
                fails = [f"шаг {r['n']}: {f}" for r in results for f in r["fails"]]
                self.assertEqual(fails, [])
                checked = sum(len(r["step"].get("expect", {})) for r in results)
                self.assertGreater(checked, 0, "сценарий без ожиданий ничего не проверяет")


class Cli(unittest.TestCase):
    def dpl(self, *args, stdin=None):
        return subprocess.run(DPL + list(args), input=stdin, capture_output=True, text=True,
                              env=dict(os.environ, DPL_TODAY="2026-10-05"))

    def test_validate_pilot_and_learner(self):
        for data in ("examples/pilot", "learner"):
            r = self.dpl("--data", os.path.join(ROOT, data), "validate")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_log_dry_run_and_rejects_bad_event(self):
        pilot = os.path.join(ROOT, "examples", "pilot")
        ok = ('{"type": "attempt", "competency": "prob.ratio", "item": "ratio.share#1", '
              '"mode": "practice", "gate": "application", "support": "S3", "performance": 100, "grader": "auto"}')
        r = self.dpl("--data", pilot, "log", "--dry-run", stdin=ok)
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.dpl("--data", pilot, "log", "--dry-run", stdin=ok.replace('"auto"', '"vibes"'))
        self.assertEqual(r.returncode, 2)
        r = self.dpl("--data", pilot, "log", "--dry-run", stdin=ok.replace("prob.ratio", "prob.nope"))
        self.assertEqual(r.returncode, 2)

    def test_item_grade_reveals_key_only_after_answer(self):
        pilot = os.path.join(ROOT, "examples", "pilot")
        r = self.dpl("--data", pilot, "item", "gen", "bayes.screening", "--seed", "1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("ключ", r.stdout)
        r = self.dpl("--data", pilot, "item", "grade", "bayes.screening#1", "0,95")
        self.assertIn("✗ неверно", r.stdout)
        self.assertIn("ключ", r.stdout)

    def test_next_on_pilot(self):
        r = self.dpl("--data", os.path.join(ROOT, "examples", "pilot"), "next", "--brief")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Диагностика prob.bayes.s", r.stdout)


if __name__ == "__main__":
    unittest.main()
