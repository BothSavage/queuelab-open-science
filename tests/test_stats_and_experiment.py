"""Automated tests for sim/stats.py and sim/experiment.py."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from sim.experiment import DEFAULT_SCENARIOS, run_full_experiment
from sim.stats import (
    confidence_interval_95,
    mean,
    sample_std,
    student_t_two_sided_p,
    welch_t_test,
)


class TestStatisticalFunctions(unittest.TestCase):
    """Verify pure-Python Welch's t-test and Student-t p-value accuracy."""

    def test_student_t_critical_values(self) -> None:
        """Check Student-t two-sided p-values against standard statistical tables."""
        # df=10, t=2.228139 -> p = 0.05
        self.assertAlmostEqual(student_t_two_sided_p(2.228139, 10.0), 0.05, places=4)
        # df=30, t=2.042272 -> p = 0.05
        self.assertAlmostEqual(student_t_two_sided_p(2.042272, 30.0), 0.05, places=4)
        # df=100, t=2.625891 -> p = 0.01
        self.assertAlmostEqual(student_t_two_sided_p(2.625891, 100.0), 0.01, places=4)
        # t=0 -> p = 1.0
        self.assertEqual(student_t_two_sided_p(0.0, 20.0), 1.0)

    def test_welch_t_test_identical_samples(self) -> None:
        sample = [1.0, 2.0, 3.0, 4.0, 5.0]
        res = welch_t_test(sample, sample)
        self.assertAlmostEqual(res.t_stat, 0.0, places=9)
        self.assertAlmostEqual(res.p_value, 1.0, places=9)
        self.assertAlmostEqual(res.mean_diff, 0.0, places=9)
        self.assertAlmostEqual(res.cohens_d, 0.0, places=9)

    def test_welch_t_test_separated_samples(self) -> None:
        a = [10.1, 10.2, 9.9, 10.0, 10.3, 9.8, 10.1, 10.0]
        b = [5.1, 4.9, 5.0, 5.2, 4.8, 5.0, 5.1, 4.9]
        res = welch_t_test(a, b)
        self.assertGreater(res.t_stat, 50.0)
        self.assertLess(res.p_value, 1e-10)
        self.assertAlmostEqual(res.mean_diff, mean(a) - mean(b), places=9)
        self.assertGreater(res.cohens_d, 10.0)

    def test_welch_t_test_too_small_sample_raises(self) -> None:
        with self.assertRaises(ValueError):
            welch_t_test([1.0], [2.0, 3.0])

    def test_confidence_interval_contains_mean(self) -> None:
        xs = [2.0, 4.0, 4.0, 4.0, 5.0, 5.0, 7.0, 9.0]
        lo, hi = confidence_interval_95(xs)
        m = mean(xs)
        self.assertLess(lo, m)
        self.assertGreater(hi, m)
        self.assertGreater(sample_std(xs), 0.0)


class TestExperimentExport(unittest.TestCase):
    """End-to-end test of Monte Carlo batch runner and JSON/Markdown export."""

    def test_experiment_runner_exports_valid_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            data = run_full_experiment(
                num_seeds=5,
                seed_start=500,
                output_dir=out_dir,
                scenarios=[DEFAULT_SCENARIOS[0]],
            )

            json_path = out_dir / "experiment_summary.json"
            md_path = out_dir / "experiment_report.md"
            self.assertTrue(json_path.exists())
            self.assertTrue(md_path.exists())

            loaded = json.loads(json_path.read_text(encoding="utf-8"))
            self.assertEqual(loaded["metadata"]["num_seeds"], 5)
            self.assertEqual(loaded["metadata"]["total_runs"], 20)
            self.assertEqual(len(loaded["scenarios"]), 1)

            sc = loaded["scenarios"][0]
            for policy in ("single_fifo", "parallel_shortest", "parallel_random", "priority_triage"):
                self.assertIn(policy, sc["policies"])
                self.assertIn("mean_wait", sc["policies"][policy])
                self.assertIn("p95_wait", sc["policies"][policy])
                self.assertIn("jains_fairness_index", sc["policies"][policy])
                self.assertIn("overtake_rate", sc["policies"][policy])

            self.assertIn("parallel_shortest_vs_single_fifo", sc["welch_tests_vs_single_fifo"])
            self.assertEqual(data["metadata"]["total_runs"], 20)

            md_text = md_path.read_text(encoding="utf-8")
            self.assertIn("QueueLab.science", md_text)
            self.assertIn("Welch's t-Test", md_text)
            self.assertIn("single_fifo", md_text)


if __name__ == "__main__":
    unittest.main()
