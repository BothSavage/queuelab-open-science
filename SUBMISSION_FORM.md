# AIPOCH 开放科学黑客松（2026年12月）作品提交表草稿

## 1. 基本信息

- **项目名称**：QueueLab.science —— 真实世界排队悖论的可复现开放科学研究与交互仿真平台
- **参赛赛道**：开放创新 / 学术研究双栖（Reproducible Interactive Open-Science）
- **开源仓库**：`https://github.com/BothSavage/queuelab-open-science`
- **开源协议**：MIT License
- **研究清单**：[`package.science.json`](package.science.json)
- **一键复现脚本**：[`reproduce.sh`](reproduce.sh)
- **开放科学短片**：`05-aipoch-queuelab-research-film.mp4`（1080p 30fps 中文配音 + 字幕 + 真实交互界面演示，见 [`RESEARCH_FILM_SCRIPT.md`](RESEARCH_FILM_SCRIPT.md)）
- **技术栈**：纯 Python 3.13 标准库（零第三方依赖，完全离线可复现）+ 原生 HTML5 Canvas & SVG 交互可视化

### 报名表快速复制（12-14 23:59 截止）

- **一句话简介**：基于零依赖离散事件仿真与同源随机流（2,400 次蒙特卡洛实验 + 纯 Python Welch's t-test），量化揭示医院重尾分布与高峰期换队中的“排队悖论”，并提供浏览器直开的 2×2 交互式开放科学实验室。
- **团队/个人**：Both Savage（`bothsavage@gmail.com` · GitHub: `https://github.com/BothSavage`）

---

## 2. 研究背景与核心科学问题（Research Question）

在医院急诊、银行/咖啡馆柜台、交通安检等真实服务系统中，管理者与公众长期面临直觉与现实的冲突：
- 为什么我们总觉得“隔壁那条队动得更快”？
- **单队蛇形队列（Single-Queue Snake FIFO）**究竟在什么条件下优于**多窗口并行队列（Parallel Shortest / Random）**？
- 当引入真实人类行为——**不耐烦弃队（Balking）**、**临场换队（Jockeying）**、**重尾服务时间（Heavy-Tail Lognormal）**以及**急诊优先级分诊（Priority Triage）**时，平均等待时间、P95 尾部风险与排队公平性会发生怎样的“排队悖论”？

---

## 3. 方法论与技术创新（Methodology & Innovation）

1. **同源随机流（Common Random Numbers, CRN）确定性离散事件仿真引擎（`sim/queue_engine.py`）**：
   - 在相同随机种子下，为四种排队策略（`single_fifo`、`parallel_shortest`、`parallel_random`、`priority_triage`）生成完全一致的顾客到达时间、服务时长与急诊属性，极大降低蒙特卡洛方差并保证 100% 比特级可复现。
   - 严格检验守恒定律（`arrivals == served + balked`）与理论 M/M/1 解析解收敛性。
2. **零依赖纯 Python 统计假设检验模块（`sim/stats.py`）**：
   - 使用修正 Lentz 连分式实现正则化不完全 Beta 函数，精确计算双侧 **Welch's t-test p-value**、Welch-Satterthwaite 自由度、Cohen's d 效应量与 95% 置信区间。
   - 引入双维度公平指标：**Jain 公平性指数（Jain's Fairness Index）**与**被超车率（Overtake Rate，后到先服务的心理不公指标）**。
3. **2,400 次蒙特卡洛批处理实验（`sim/experiment.py`）**：
   - 覆盖三大真实场景（咖啡馆标准 M/M/c、医院急诊重尾 CV=2.2、高峰期交通安检 ρ=0.95），每场景 200 组种子 × 4 策略，一键导出结构化 `results/experiment_summary.json` 与 `results/experiment_report.md`。
4. **交互式浏览器实验室（`web/index.html`）**：
   - 无需任何安装与网络，打开即可实时调节到达率 λ、服务率 μ、窗口数 c、重尾变异系数 CV、弃队阈值与换队开关，同屏观看四条策略在相同客流下的动态演化、等待时间直方图（SVG）及 200-seed 统计检验表。

---

## 4. 核心实证发现（Verified Empirical Findings）

基于 200 组种子（`seed 1000..1199`，共 2,400 次独立仿真）的实证检验：

1. **悖论一：无换队多队列灾难（咖啡馆标准 M/M/c，ρ=0.85）**
   - `single_fifo` 平均等待 **0.918 min**、P95 等待 **3.222 min**、被超车率 **0.00%**；
   - `parallel_shortest` 平均等待增加 **+0.205 min**（+22.3%，$p = 2.74 \times 10^{-18}$），P95 增加 **+1.085 min**（+33.7%，$p = 4.78 \times 10^{-57}$），被超车率高达 **34.92%**；
   - `parallel_random` 平均等待飙升至 **3.068 min**（+234%，$p = 4.09 \times 10^{-225}$），弃队率暴增 **7.4 倍**（6.63% vs 0.89%）。
2. **悖论二：重尾与高负载下的“换队错觉”（The Jockeying Illusion）**
   - 在医院急诊（对数正态重尾 CV=2.2，开启换队）与高峰交通（ρ=0.95，开启换队）中，`parallel_shortest` 的**平均等待时间**已追平 `single_fifo`（医院：1.402 vs 1.401 min，$p = 0.9823$ ns；交通：0.977 vs 0.980 min，$p = 0.8065$ ns）；
   - **但均值掩盖了严重的公平与尾部崩溃**：医院场景下 `parallel_shortest` 的 Jain 公平性暴跌 **38.5%**（0.2143 vs 0.3487，$p = 7.05 \times 10^{-66}$），P95 尾部等待增加 **+0.628 min**（$p = 8.28 \times 10^{-5}$），且 **27.89%** 的患者遭遇后来者超车！
3. **悖论三：优先级守恒与尾部代价（Priority Conservation Law）**
   - `priority_triage` 在全部三个场景中均精确验证了 Kleinrock 守恒律——总平均等待与 `single_fifo` 无统计差异（$p > 0.58$），却将 20% 急诊患者的平均等待压缩 **78%–82%**（如医院场景从 1.401 min 降至 **0.255 min**），代价由普通患者的 P95 尾部等待（+12%～15%，$p < 10^{-4}$）承担。

---

## 5. 可复现性与开放科学验证（Reproducibility Checklist）

评委可在任意安装 Python 3.11+ 的离线环境中用 3 条命令完成 100% 独立复现：

```bash
# 1. 运行 20 项自动化单元测试（守恒律、确定性、M/M/1 解析基准、Welch 检验精度）
python3 -m unittest discover -s tests -v

# 2. 重新执行 2,400 次蒙特卡洛实验并生成 JSON + Markdown 报告（约 15 秒）
python3 -m sim.experiment --seeds 200 --output-dir results

# 3. 启动本地静态服务并在浏览器体验交互实验室
python3 -m http.server 8000
# 访问 http://localhost:8000/web/
```

---

## 6. 社会价值与延展应用

- **公共服务优化**：为医院门诊分诊、机场/地铁安检通道设计、银行/餐饮动线改造提供量化决策依据——证明“仅看平均等待时间”会系统性低估多队列带来的长尾焦虑与公平损失。
- **开放科学教学**：零依赖、浏览器直开的交互设计，可直接作为运筹学、概率统计与计算社会科学的开放教学实验模块。
