"""Reproducible Monte Carlo experiment runner for QueueLab.science.

Runs multi-seed batch experiments across 4 queueing policies and 3 real-world
scenarios, computes descriptive statistics, 95% confidence intervals, Jain's
fairness index, overtake rates, and Welch's t-test p-values against the
single-queue snake-line baseline (`single_fifo`), and exports:
  - results/experiment_summary.json
  - results/experiment_report.md

Usage:
  python3 -m sim.experiment
  python3 -m sim.experiment --seeds 200 --output-dir results
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from .queue_engine import POLICIES, SimConfig, SimResult, run_simulation
from .stats import confidence_interval_95, mean, sample_std, welch_t_test


@dataclass(frozen=True)
class ScenarioSpec:
    scenario_id: str
    title: str
    title_zh: str
    description: str
    num_servers: int
    arrival_rate: float
    service_rate: float
    service_dist: str
    service_cv: float
    balking_threshold: Optional[int]
    jockeying: bool
    priority_fraction: float = 0.20
    horizon: float = 480.0
    warmup: float = 60.0


DEFAULT_SCENARIOS: List[ScenarioSpec] = [
    ScenarioSpec(
        scenario_id="cafe_mmc_standard",
        title="Cafe / Bank Counter (Standard M/M/c, No Jockeying)",
        title_zh="咖啡馆 / 银行柜台（标准 M/M/c，无换队）",
        description=(
            "4 servers, offered load rho=0.85, exponential service times (CV=1.0), "
            "balking threshold=16, no jockeying between parallel lines."
        ),
        num_servers=4,
        arrival_rate=3.4,
        service_rate=1.0,
        service_dist="exponential",
        service_cv=1.0,
        balking_threshold=16,
        jockeying=False,
    ),
    ScenarioSpec(
        scenario_id="hospital_heavy_tail",
        title="Hospital ER / Heavy-Tail Service (Lognormal CV=2.2, With Jockeying)",
        title_zh="医院急诊 / 重尾服务分布（对数正态 CV=2.2，允许换队）",
        description=(
            "4 servers, offered load rho=0.85, heavy-tailed lognormal service times "
            "(CV=2.2), balking threshold=20, jockeying enabled, 20% urgent triage."
        ),
        num_servers=4,
        arrival_rate=3.4,
        service_rate=1.0,
        service_dist="lognormal",
        service_cv=2.2,
        balking_threshold=20,
        jockeying=True,
        priority_fraction=0.20,
    ),
    ScenarioSpec(
        scenario_id="transit_rush_balking",
        title="Rush-Hour Transit / High Load & Impatient Balking (rho=0.95)",
        title_zh="高峰期交通安检 / 高负载与不耐烦弃队（rho=0.95）",
        description=(
            "4 servers, offered load rho=0.95, exponential service times, strict "
            "balking threshold=10, jockeying enabled."
        ),
        num_servers=4,
        arrival_rate=3.8,
        service_rate=1.0,
        service_dist="exponential",
        service_cv=1.0,
        balking_threshold=10,
        jockeying=True,
    ),
]


def _aggregate_metric(values: List[float]) -> Dict[str, float]:
    ci_lo, ci_hi = confidence_interval_95(values)
    return {
        "mean": round(mean(values), 6),
        "std": round(sample_std(values), 6),
        "ci95_low": round(ci_lo, 6),
        "ci95_high": round(ci_hi, 6),
    }


def _significance_stars(p: float) -> str:
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


def _fmt_p(p: float) -> str:
    if p < 1e-4:
        return f"{p:.2e}"
    return f"{p:.4f}"


def run_scenario_experiment(
    scenario: ScenarioSpec,
    num_seeds: int = 200,
    seed_start: int = 1000,
) -> Dict[str, Any]:
    """Run all 4 policies across `num_seeds` Common Random Numbers seeds."""
    results_by_policy: Dict[str, List[SimResult]] = {p: [] for p in POLICIES}

    for offset in range(num_seeds):
        seed = seed_start + offset
        for policy in POLICIES:
            cfg = SimConfig(
                policy=policy,
                num_servers=scenario.num_servers,
                arrival_rate=scenario.arrival_rate,
                service_rate=scenario.service_rate,
                service_dist=scenario.service_dist,
                service_cv=scenario.service_cv,
                balking_threshold=scenario.balking_threshold,
                jockeying=scenario.jockeying,
                priority_fraction=scenario.priority_fraction,
                horizon=scenario.horizon,
                warmup=scenario.warmup,
                drain=True,
                seed=seed,
            )
            results_by_policy[policy].append(run_simulation(cfg))

    policy_summaries: Dict[str, Any] = {}
    for policy in POLICIES:
        runs = results_by_policy[policy]
        summary: Dict[str, Any] = {
            "mean_wait": _aggregate_metric([r.mean_wait for r in runs]),
            "median_wait": _aggregate_metric([r.median_wait for r in runs]),
            "p95_wait": _aggregate_metric([r.p95_wait for r in runs]),
            "p99_wait": _aggregate_metric([r.p99_wait for r in runs]),
            "throughput_per_hour": _aggregate_metric([r.throughput_per_hour for r in runs]),
            "utilization": _aggregate_metric([r.utilization for r in runs]),
            "balk_rate": _aggregate_metric([r.balk_rate for r in runs]),
            "jains_fairness_index": _aggregate_metric([r.jains_fairness_index for r in runs]),
            "overtake_rate": _aggregate_metric([r.overtake_rate for r in runs]),
            "mean_jockeyed": round(mean([float(r.jockeyed) for r in runs]), 4),
        }
        if policy == "priority_triage":
            summary["priority_mean_wait"] = _aggregate_metric(
                [r.priority_mean_wait or 0.0 for r in runs]
            )
            summary["standard_mean_wait"] = _aggregate_metric(
                [r.standard_mean_wait or 0.0 for r in runs]
            )
        policy_summaries[policy] = summary

    # Pairwise Welch's t-tests comparing each policy against single_fifo baseline
    baseline_runs = results_by_policy["single_fifo"]
    hypothesis_tests: Dict[str, Dict[str, Any]] = {}
    metrics_to_test = [
        "mean_wait",
        "p95_wait",
        "throughput_per_hour",
        "jains_fairness_index",
        "overtake_rate",
    ]
    for policy in POLICIES:
        if policy == "single_fifo":
            continue
        comp_runs = results_by_policy[policy]
        tests_for_policy: Dict[str, Any] = {}
        for metric_name in metrics_to_test:
            sample_policy = [float(getattr(r, metric_name)) for r in comp_runs]
            sample_base = [float(getattr(r, metric_name)) for r in baseline_runs]
            wt = welch_t_test(sample_policy, sample_base)
            d = wt.to_dict()
            d["significance"] = _significance_stars(wt.p_value)
            tests_for_policy[metric_name] = d
        hypothesis_tests[f"{policy}_vs_single_fifo"] = tests_for_policy

    return {
        "scenario": asdict(scenario),
        "offered_load_rho": round(
            scenario.arrival_rate / (scenario.num_servers * scenario.service_rate), 4
        ),
        "num_seeds": num_seeds,
        "seed_range": [seed_start, seed_start + num_seeds - 1],
        "policies": policy_summaries,
        "welch_tests_vs_single_fifo": hypothesis_tests,
    }


def render_markdown_report(experiment_data: Dict[str, Any]) -> str:
    """Render a publication-ready Markdown report from experiment summary JSON."""
    meta = experiment_data["metadata"]
    lines: List[str] = [
        "# QueueLab.science — Monte Carlo Queueing Paradox Experiment Report",
        "",
        f"- **Generated (UTC)**: `{meta['generated_at_utc']}`",
        f"- **Seeds per policy/scenario**: `{meta['num_seeds']}` (Common Random Numbers, seeds `{meta['seed_start']}..{meta['seed_start'] + meta['num_seeds'] - 1}`)",
        f"- **Total simulation runs**: `{meta['total_runs']}`",
        f"- **Engine**: Pure Python 3 standard library (`sim/queue_engine.py`, `sim/stats.py`)",
        "",
        "## Executive Summary",
        "",
        "Across three real-world queueing regimes (standard M/M/c café, heavy-tailed hospital ER, and high-load transit with impatient balking), we evaluate four policies under identical seeded arrival and service streams:",
        "",
        "1. `single_fifo` — Single snake-line queue feeding all servers.",
        "2. `parallel_shortest` — Parallel queues where arrivals join the shortest line (JSQ).",
        "3. `parallel_random` — Parallel queues with random lane choice.",
        "4. `priority_triage` — Single queue with 20% urgent non-preemptive priority.",
        "",
    ]

    for sc_data in experiment_data["scenarios"]:
        sc = sc_data["scenario"]
        lines.extend(
            [
                f"## Scenario: {sc['title']}",
                f"**{sc['title_zh']}** — {sc['description']}",
                "",
                "| Policy | Mean Wait (min) | P95 Wait (min) | Throughput (/hr) | Balk Rate | Jain's Fairness | Overtake Rate |",
                "|---|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for policy in POLICIES:
            p = sc_data["policies"][policy]
            lines.append(
                f"| `{policy}` "
                f"| {p['mean_wait']['mean']:.3f} ± {p['mean_wait']['std']:.3f} "
                f"| {p['p95_wait']['mean']:.3f} "
                f"| {p['throughput_per_hour']['mean']:.1f} "
                f"| {p['balk_rate']['mean'] * 100:.2f}% "
                f"| {p['jains_fairness_index']['mean']:.4f} "
                f"| {p['overtake_rate']['mean'] * 100:.2f}% |"
            )

        pt = sc_data["policies"]["priority_triage"]
        lines.extend(
            [
                "",
                f"> **Priority Triage Breakdown**: Urgent mean wait = **{pt['priority_mean_wait']['mean']:.3f} min** vs. Standard mean wait = **{pt['standard_mean_wait']['mean']:.3f} min**.",
                "",
                "### Welch's t-Test vs. `single_fifo` Baseline",
                "",
                "| Comparison | Δ Mean Wait (min) | p-value (Wait) | Δ P95 Wait (min) | p-value (P95) | Δ Jain's Fairness | p-value (Fairness) |",
                "|---|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for comp_key, tests in sc_data["welch_tests_vs_single_fifo"].items():
            mw = tests["mean_wait"]
            p95 = tests["p95_wait"]
            jf = tests["jains_fairness_index"]
            lines.append(
                f"| `{comp_key}` "
                f"| {mw['mean_diff']:+.3f} ({mw['significance']}) "
                f"| {_fmt_p(mw['p_value'])} "
                f"| {p95['mean_diff']:+.3f} ({p95['significance']}) "
                f"| {_fmt_p(p95['p_value'])} "
                f"| {jf['mean_diff']:+.4f} ({jf['significance']}) "
                f"| {_fmt_p(jf['p_value'])} |"
            )
        lines.append("")

    lines.extend(
        [
            "## Significance Legend",
            "- `***`: p < 0.001, `**`: p < 0.01, `*`: p < 0.05, `ns`: not statistically significant (two-sided Welch's t-test).",
            "",
        ]
    )
    return "\n".join(lines)


def run_full_experiment(
    num_seeds: int = 200,
    seed_start: int = 1000,
    output_dir: Optional[Path] = None,
    scenarios: Optional[List[ScenarioSpec]] = None,
) -> Dict[str, Any]:
    """Run all scenarios and optionally export JSON + Markdown report."""
    active_scenarios = scenarios if scenarios is not None else DEFAULT_SCENARIOS
    scenario_results = [
        run_scenario_experiment(sc, num_seeds=num_seeds, seed_start=seed_start)
        for sc in active_scenarios
    ]

    experiment_data: Dict[str, Any] = {
        "metadata": {
            "project": "QueueLab.science",
            "version": "1.0.0",
            "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "num_seeds": num_seeds,
            "seed_start": seed_start,
            "policies": list(POLICIES),
            "num_scenarios": len(active_scenarios),
            "total_runs": num_seeds * len(POLICIES) * len(active_scenarios),
        },
        "scenarios": scenario_results,
    }

    if output_dir is not None:
        output_dir.mkdir(parents=True, exist_ok=True)
        json_path = output_dir / "experiment_summary.json"
        md_path = output_dir / "experiment_report.md"
        json_path.write_text(
            json.dumps(experiment_data, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        md_path.write_text(render_markdown_report(experiment_data), encoding="utf-8")

    return experiment_data


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run QueueLab.science reproducible Monte Carlo queueing experiments."
    )
    parser.add_argument(
        "--seeds",
        type=int,
        default=200,
        help="Number of Monte Carlo seeds per policy and scenario (default: 200).",
    )
    parser.add_argument(
        "--seed-start",
        type=int,
        default=1000,
        help="Starting integer seed (default: 1000).",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default="results",
        help="Directory to write experiment_summary.json and experiment_report.md.",
    )
    args = parser.parse_args()

    out_dir = Path(args.output_dir)
    data = run_full_experiment(
        num_seeds=args.seeds,
        seed_start=args.seed_start,
        output_dir=out_dir,
    )
    print(
        f"Completed {data['metadata']['total_runs']} runs "
        f"({args.seeds} seeds x {len(POLICIES)} policies x {len(data['scenarios'])} scenarios)."
    )
    print(f"Exported: {out_dir / 'experiment_summary.json'}")
    print(f"Exported: {out_dir / 'experiment_report.md'}")


if __name__ == "__main__":
    main()
