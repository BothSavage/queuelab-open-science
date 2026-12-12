"""Automated tests for sim/queue_engine.py."""

from __future__ import annotations

import unittest

from sim.queue_engine import (
    POLICIES,
    SimConfig,
    compute_jains_fairness,
    run_simulation,
)


class TestQueueEngineConservationAndDeterminism(unittest.TestCase):
    """Verify conservation laws and strict seed determinism across all policies."""

    def test_conservation_law_all_policies_no_warmup(self) -> None:
        """With warmup=0 and drain=True, arrivals == served + balked exactly."""
        for policy in POLICIES:
            with self.subTest(policy=policy):
                cfg = SimConfig(
                    policy=policy,
                    num_servers=4,
                    arrival_rate=3.5,
                    service_rate=1.0,
                    service_dist="exponential",
                    balking_threshold=10,
                    jockeying=True,
                    horizon=300.0,
                    warmup=0.0,
                    drain=True,
                    seed=12345,
                )
                res = run_simulation(cfg)
                self.assertGreater(res.arrivals, 0)
                self.assertEqual(res.in_system_at_end, 0)
                self.assertEqual(res.arrivals, res.served + res.balked)

    def test_conservation_law_with_warmup_and_lognormal(self) -> None:
        """With warmup > 0 and drain=True, post-warmup arrivals == served + balked."""
        for policy in POLICIES:
            with self.subTest(policy=policy):
                cfg = SimConfig(
                    policy=policy,
                    num_servers=3,
                    arrival_rate=2.6,
                    service_rate=1.0,
                    service_dist="lognormal",
                    service_cv=2.0,
                    balking_threshold=12,
                    jockeying=True,
                    horizon=360.0,
                    warmup=60.0,
                    drain=True,
                    seed=777,
                )
                res = run_simulation(cfg)
                self.assertEqual(res.in_system_at_end, 0)
                self.assertEqual(res.arrivals, res.served + res.balked)

    def test_determinism_fixed_seed(self) -> None:
        """Identical configs and seeds must yield bit-for-bit identical results."""
        for policy in POLICIES:
            with self.subTest(policy=policy):
                cfg = SimConfig(
                    policy=policy,
                    num_servers=4,
                    arrival_rate=3.4,
                    service_rate=1.0,
                    service_dist="lognormal",
                    service_cv=1.8,
                    balking_threshold=15,
                    jockeying=True,
                    horizon=240.0,
                    warmup=30.0,
                    seed=2026,
                )
                r1 = run_simulation(cfg)
                r2 = run_simulation(cfg)
                self.assertEqual(r1.to_dict(), r2.to_dict())

    def test_different_seeds_differ(self) -> None:
        cfg_a = SimConfig(policy="single_fifo", seed=101, horizon=240.0)
        cfg_b = SimConfig(policy="single_fifo", seed=202, horizon=240.0)
        r_a = run_simulation(cfg_a)
        r_b = run_simulation(cfg_b)
        self.assertNotEqual(r_a.mean_wait, r_b.mean_wait)

    def test_common_random_numbers_same_arrivals(self) -> None:
        """All 4 policies with same seed must observe identical arrival counts."""
        arrivals_set = set()
        for policy in POLICIES:
            cfg = SimConfig(policy=policy, seed=999, horizon=300.0, warmup=30.0)
            arrivals_set.add(run_simulation(cfg).arrivals)
        self.assertEqual(len(arrivals_set), 1)


class TestQueueingPropertiesAndPhysics(unittest.TestCase):
    """Verify queueing-theoretic invariants and behavioral mechanics."""

    def test_single_fifo_never_overtakes(self) -> None:
        cfg = SimConfig(
            policy="single_fifo",
            num_servers=4,
            arrival_rate=3.6,
            service_rate=1.0,
            service_dist="lognormal",
            service_cv=2.2,
            horizon=480.0,
            warmup=60.0,
            seed=42,
        )
        res = run_simulation(cfg)
        self.assertEqual(res.overtake_rate, 0.0)

    def test_parallel_random_has_positive_overtaking(self) -> None:
        cfg = SimConfig(
            policy="parallel_random",
            num_servers=4,
            arrival_rate=3.4,
            service_rate=1.0,
            horizon=480.0,
            warmup=60.0,
            seed=42,
        )
        res = run_simulation(cfg)
        self.assertGreater(res.overtake_rate, 0.10)

    def test_priority_triage_prioritizes_urgent_customers(self) -> None:
        cfg = SimConfig(
            policy="priority_triage",
            num_servers=4,
            arrival_rate=3.5,
            service_rate=1.0,
            priority_fraction=0.20,
            horizon=480.0,
            warmup=60.0,
            seed=42,
        )
        res = run_simulation(cfg)
        self.assertIsNotNone(res.priority_mean_wait)
        self.assertIsNotNone(res.standard_mean_wait)
        assert res.priority_mean_wait is not None and res.standard_mean_wait is not None
        self.assertLess(res.priority_mean_wait, res.standard_mean_wait)

    def test_higher_arrival_rate_increases_wait(self) -> None:
        low_load = run_simulation(
            SimConfig(policy="single_fifo", num_servers=4, arrival_rate=2.0, horizon=600.0, seed=55)
        )
        high_load = run_simulation(
            SimConfig(policy="single_fifo", num_servers=4, arrival_rate=3.6, horizon=600.0, seed=55)
        )
        self.assertGreater(high_load.mean_wait, low_load.mean_wait)

    def test_balking_threshold_zero_eliminates_wait(self) -> None:
        """If balking_threshold=0, no customer ever waits; wait time must be 0."""
        for policy in POLICIES:
            with self.subTest(policy=policy):
                res = run_simulation(
                    SimConfig(
                        policy=policy,
                        num_servers=3,
                        arrival_rate=3.0,
                        balking_threshold=0,
                        horizon=240.0,
                        warmup=0.0,
                        seed=88,
                    )
                )
                self.assertEqual(res.mean_wait, 0.0)
                self.assertEqual(res.max_wait, 0.0)
                self.assertGreater(res.balked, 0)

    def test_jockeying_occurs_in_parallel_random(self) -> None:
        res = run_simulation(
            SimConfig(
                policy="parallel_random",
                num_servers=4,
                arrival_rate=3.6,
                jockeying=True,
                horizon=480.0,
                warmup=60.0,
                seed=42,
            )
        )
        self.assertGreater(res.jockeyed, 0)

    def test_mm1_analytical_benchmark(self) -> None:
        """Verify M/M/1 mean wait matches theoretical W_q = rho / (mu * (1 - rho))."""
        # lambda=0.75, mu=1.0 -> rho=0.75 -> theoretical W_q = 0.75 / 0.25 = 3.0 min
        waits = [
            run_simulation(
                SimConfig(
                    policy="single_fifo",
                    num_servers=1,
                    arrival_rate=0.75,
                    service_rate=1.0,
                    service_dist="exponential",
                    horizon=2000.0,
                    warmup=200.0,
                    seed=3000 + i,
                )
            ).mean_wait
            for i in range(25)
        ]
        empirical_mean = sum(waits) / len(waits)
        self.assertAlmostEqual(empirical_mean, 3.0, delta=0.45)

    def test_jains_fairness_bounds(self) -> None:
        self.assertAlmostEqual(compute_jains_fairness([5.0, 5.0, 5.0, 5.0]), 1.0, places=9)
        self.assertAlmostEqual(compute_jains_fairness([0.0, 0.0, 0.0]), 1.0, places=9)
        self.assertAlmostEqual(compute_jains_fairness([10.0, 0.0, 0.0, 0.0]), 0.25, places=9)

    def test_invalid_config_raises(self) -> None:
        with self.assertRaises(ValueError):
            SimConfig(policy="invalid_policy")
        with self.assertRaises(ValueError):
            SimConfig(num_servers=0)
        with self.assertRaises(ValueError):
            SimConfig(arrival_rate=-1.0)
        with self.assertRaises(ValueError):
            SimConfig(warmup=500.0, horizon=480.0)


if __name__ == "__main__":
    unittest.main()
