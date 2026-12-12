# QueueLab.science — 真实世界排队悖论的可复现开放科学研究与交互实验室

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.13 Stdlib Only](https://img.shields.io/badge/Python-3.13%20Stdlib%20Only-green.svg)](#快速开始与一键复现)
[![AIPOCH 2026 Open-Science](https://img.shields.io/badge/AIPOCH%202026-Open--Science%20Hackathon-purple.svg)](package.science.json)

**QueueLab.science** 是一个面向 **AIPOCH 开放科学黑客松（2026年12月）** 打造的**零第三方依赖、完全离线可复现**的开放科学研究与交互式仿真项目。本项目围绕医院急诊、咖啡馆/银行柜台、高峰期交通安检等真实场景，系统检验**单队蛇形队列（Single-Queue Snake FIFO）**、**多窗口并行队列（Parallel Shortest / Random）**与**优先级分诊（Priority Triage）**在人类弃队（Balking）、换队（Jockeying）和重尾服务时间（Heavy-Tail Lognormal）下的排队悖论。

---

## 核心科学发现（200 Seeds × 4 Policies × 3 Scenarios = 2,400 Runs）

所有结果均使用**同源随机流（Common Random Numbers, `seed 1000..1199`）**生成，并经纯 Python 实现的双侧 **Welch's t-test** 精确检验（详见 [`results/experiment_report.md`](results/experiment_report.md) 与 [`results/experiment_summary.json`](results/experiment_summary.json)）：

| 场景 | 关键策略对比（vs. `single_fifo` 基准） | Δ 平均等待 | Δ P95 尾部等待 | Δ Jain 公平性 | 被超车率 | 核心悖论结论 |
|---|---|---:|---:|---:|---:|---|
| **☕ 咖啡馆 M/M/c** (`ρ=0.85`, 无换队) | `parallel_shortest` | `+0.205m` (`p=2.74e-18***`) | `+1.085m` (`p=4.78e-57***`) | `-0.0564` (`***`) | `34.92%` vs `0.00%` | 无换队时，单队在均值、P95、公平与超车率上全面占优 |
| **☕ 咖啡馆 M/M/c** (`ρ=0.85`, 无换队) | `parallel_random` | `+2.150m` (`p=4.09e-225***`) | `+7.044m` (`p=6.15e-167***`) | — | `59.78%` vs `0.00%` | 盲选多队导致等待飙升 **+234%**，弃队率暴增 **7.4×** |
| **🏥 医院急诊重尾** (`CV=2.2`, 允许换队) | `parallel_shortest` | `+0.001m` (`p=0.9823 ns`) | `+0.628m` (`p=8.28e-5***`) | `-0.1345` (`p=7.05e-66***`) | `27.89%` vs `0.00%` | **换队错觉悖论**：均值追平单队，但公平性暴跌 **38.5%**、长尾显著恶化 |
| **🏥 医院急诊重尾** (`CV=2.2`, 允许换队) | `priority_triage` | `-0.020m` (`p=0.6914 ns`) | `+0.639m` (`p=3.37e-5***`) | `-0.0554` (`p=5.71e-15***`) | `30.07%` vs `0.00%` | **优先级守恒律**：总均值不变，急诊等待降至 `0.255m`（-82%），代价由普通患者承担 |
| **🚇 高峰交通安检** (`ρ=0.95`, 允许换队) | `parallel_shortest` | `-0.003m` (`p=0.8065 ns`) | `+0.621m` (`p=8.65e-71***`) | `-0.1145` (`p=1.17e-88***`) | `33.36%` vs `0.00%` | 高负载弃队下均值无差，但 1/3 乘客被后来者超车 |

---

## 快速开始与一键复现

本项目仅使用 **Python 3 标准库**（在 Python 3.13.11 下验证通过），**无需 `pip install` 任何第三方包**，完全支持离线运行。

### 1. 运行自动化测试（验证守恒律、确定性、M/M/1 解析解与 Welch's t-test 精度）

```bash
python3 -m unittest discover -s tests -v
```

### 2. 复现 2,400 次蒙特卡洛批处理实验（约 15 秒）

```bash
python3 -m sim.experiment --seeds 200 --output-dir results
```

该命令将重新生成：
- `results/experiment_summary.json`（机器可读的完整实验汇总、95% 置信区间与 Welch 检验结果）
- `results/experiment_report.md`（结构化 Markdown 研究报告）

### 3. 启动交互式浏览器实验室（HTML5 Canvas + SVG）

```bash
python3 -m http.server 8000
```

在浏览器打开 `http://localhost:8000/web/`，即可：
- 实时调节到达率 $\lambda$、服务率 $\mu$、窗口数 $c$、重尾分布变异系数 $CV$、弃队阈值、换队开关与随机种子；
- 在 2×2 同步画布中观察**完全相同的顾客流**同时经过四种排队策略的动态过程；
- 实时查看动态等待时间分布直方图（SVG）、Jain 公平性 vs. P95 等待对比条形图，以及加载自 `results/experiment_summary.json` 的 200-seed 统计检验表。

---

## 项目结构

```text
05-aipoch-open-science/
├── sim/
│   ├── __init__.py
│   ├── queue_engine.py          # 确定性离散事件仿真引擎（4 种策略 + 重尾/弃队/换队/超车率）
│   ├── stats.py                 # 纯 Python Welch's t-test、Student-t 精确 p 值与 Cohen's d
│   └── experiment.py            # 200 种子蒙特卡洛批处理实验与 JSON/Markdown 报告导出
├── tests/
│   ├── __init__.py
│   ├── test_queue_engine.py     # 守恒律、种子确定性、M/M/1 理论基准、队列物理特性测试
│   └── test_stats_and_experiment.py # Welch 检验表值精度与端到端实验导出测试
├── web/
│   └── index.html               # 零依赖 HTML5 Canvas + SVG 交互式排队悖论可视化实验室
├── results/
│   ├── experiment_summary.json  # 2,400 次实证运行结构化结果
│   └── experiment_report.md     # 完整 Markdown 实证报告
├── package.science.json         # Open-Science 结构化研究清单（.science manifest）
├── SUBMISSION_FORM.md           # AIPOCH 开放科学黑客松作品提交表草稿
├── RESEARCH_FILM_SCRIPT.md      # 90–120s 开放科学微电影分镜脚本
├── LICENSE                      # MIT License
└── README.md
```

---

## 开源许可

本项目采用 [MIT License](LICENSE) 开源，欢迎自由复现、教学使用与二次研究。
