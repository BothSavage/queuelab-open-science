# QueueLab.science — Monte Carlo Queueing Paradox Experiment Report

- **Generated (UTC)**: `2026-12-14T01:20:04Z`
- **Seeds per policy/scenario**: `200` (Common Random Numbers, seeds `1000..1199`)
- **Total simulation runs**: `2400`
- **Engine**: Pure Python 3 standard library (`sim/queue_engine.py`, `sim/stats.py`)

## Executive Summary

Across three real-world queueing regimes (standard M/M/c café, heavy-tailed hospital ER, and high-load transit with impatient balking), we evaluate four policies under identical seeded arrival and service streams:

1. `single_fifo` — Single snake-line queue feeding all servers.
2. `parallel_shortest` — Parallel queues where arrivals join the shortest line (JSQ).
3. `parallel_random` — Parallel queues with random lane choice.
4. `priority_triage` — Single queue with 20% urgent non-preemptive priority.

## Scenario: Cafe / Bank Counter (Standard M/M/c, No Jockeying)
**咖啡馆 / 银行柜台（标准 M/M/c，无换队）** — 4 servers, offered load rho=0.85, exponential service times (CV=1.0), balking threshold=16, no jockeying between parallel lines.

| Policy | Mean Wait (min) | P95 Wait (min) | Throughput (/hr) | Balk Rate | Jain's Fairness | Overtake Rate |
|---|---:|---:|---:|---:|---:|---:|
| `single_fifo` | 0.918 ± 0.225 | 3.222 | 202.9 | 0.89% | 0.4001 | 0.00% |
| `parallel_shortest` | 1.122 ± 0.222 | 4.306 | 202.6 | 1.04% | 0.3437 | 34.92% |
| `parallel_random` | 3.068 ± 0.321 | 10.265 | 191.2 | 6.63% | 0.4414 | 59.78% |
| `priority_triage` | 0.915 ± 0.222 | 3.692 | 202.9 | 0.89% | 0.3379 | 26.76% |

> **Priority Triage Breakdown**: Urgent mean wait = **0.204 min** vs. Standard mean wait = **1.094 min**.

### Welch's t-Test vs. `single_fifo` Baseline

| Comparison | Δ Mean Wait (min) | p-value (Wait) | Δ P95 Wait (min) | p-value (P95) | Δ Jain's Fairness | p-value (Fairness) |
|---|---:|---:|---:|---:|---:|---:|
| `parallel_shortest_vs_single_fifo` | +0.205 (***) | 2.74e-18 | +1.085 (***) | 4.78e-57 | -0.0564 (***) | 5.28e-27 |
| `parallel_random_vs_single_fifo` | +2.150 (***) | 4.09e-225 | +7.044 (***) | 6.15e-167 | +0.0413 (***) | 2.77e-18 |
| `priority_triage_vs_single_fifo` | -0.003 (ns) | 0.9082 | +0.470 (***) | 1.11e-12 | -0.0622 (***) | 1.36e-30 |

## Scenario: Hospital ER / Heavy-Tail Service (Lognormal CV=2.2, With Jockeying)
**医院急诊 / 重尾服务分布（对数正态 CV=2.2，允许换队）** — 4 servers, offered load rho=0.85, heavy-tailed lognormal service times (CV=2.2), balking threshold=20, jockeying enabled, 20% urgent triage.

| Policy | Mean Wait (min) | P95 Wait (min) | Throughput (/hr) | Balk Rate | Jain's Fairness | Overtake Rate |
|---|---:|---:|---:|---:|---:|---:|
| `single_fifo` | 1.401 ± 0.495 | 5.317 | 199.1 | 2.57% | 0.3487 | 0.00% |
| `parallel_shortest` | 1.402 ± 0.519 | 5.945 | 198.7 | 2.72% | 0.2143 | 27.89% |
| `parallel_random` | 1.649 ± 0.470 | 6.368 | 198.7 | 2.75% | 0.2706 | 42.04% |
| `priority_triage` | 1.381 ± 0.500 | 5.957 | 199.1 | 2.56% | 0.2934 | 30.07% |

> **Priority Triage Breakdown**: Urgent mean wait = **0.255 min** vs. Standard mean wait = **1.665 min**.

### Welch's t-Test vs. `single_fifo` Baseline

| Comparison | Δ Mean Wait (min) | p-value (Wait) | Δ P95 Wait (min) | p-value (P95) | Δ Jain's Fairness | p-value (Fairness) |
|---|---:|---:|---:|---:|---:|---:|
| `parallel_shortest_vs_single_fifo` | +0.001 (ns) | 0.9823 | +0.628 (***) | 8.28e-05 | -0.1345 (***) | 7.05e-66 |
| `parallel_random_vs_single_fifo` | +0.249 (***) | 4.13e-07 | +1.051 (***) | 1.01e-11 | -0.0782 (***) | 2.23e-30 |
| `priority_triage_vs_single_fifo` | -0.020 (ns) | 0.6914 | +0.639 (***) | 3.37e-05 | -0.0554 (***) | 5.71e-15 |

## Scenario: Rush-Hour Transit / High Load & Impatient Balking (rho=0.95)
**高峰期交通安检 / 高负载与不耐烦弃队（rho=0.95）** — 4 servers, offered load rho=0.95, exponential service times, strict balking threshold=10, jockeying enabled.

| Policy | Mean Wait (min) | P95 Wait (min) | Throughput (/hr) | Balk Rate | Jain's Fairness | Overtake Rate |
|---|---:|---:|---:|---:|---:|---:|
| `single_fifo` | 0.980 ± 0.135 | 2.801 | 216.0 | 5.54% | 0.5106 | 0.00% |
| `parallel_shortest` | 0.977 ± 0.137 | 3.423 | 216.1 | 5.52% | 0.3961 | 33.36% |
| `parallel_random` | 1.155 ± 0.120 | 3.670 | 214.3 | 6.28% | 0.4574 | 45.28% |
| `priority_triage` | 0.973 ± 0.134 | 3.210 | 216.2 | 5.47% | 0.4345 | 31.68% |

> **Priority Triage Breakdown**: Urgent mean wait = **0.228 min** vs. Standard mean wait = **1.160 min**.

### Welch's t-Test vs. `single_fifo` Baseline

| Comparison | Δ Mean Wait (min) | p-value (Wait) | Δ P95 Wait (min) | p-value (P95) | Δ Jain's Fairness | p-value (Fairness) |
|---|---:|---:|---:|---:|---:|---:|
| `parallel_shortest_vs_single_fifo` | -0.003 (ns) | 0.8065 | +0.621 (***) | 8.65e-71 | -0.1145 (***) | 1.17e-88 |
| `parallel_random_vs_single_fifo` | +0.175 (***) | 2.75e-35 | +0.869 (***) | 3.09e-117 | -0.0532 (***) | 2.05e-33 |
| `priority_triage_vs_single_fifo` | -0.007 (ns) | 0.5869 | +0.409 (***) | 1.45e-44 | -0.0761 (***) | 1.61e-50 |

## Significance Legend
- `***`: p < 0.001, `**`: p < 0.01, `*`: p < 0.05, `ns`: not statistically significant (two-sided Welch's t-test).
