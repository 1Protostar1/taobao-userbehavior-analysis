# 淘宝 UserBehavior 用户行为分析

[![Python](https://img.shields.io/badge/Python-3.12-blue)](https://www.python.org/)
[![DuckDB](https://img.shields.io/badge/DuckDB-1.x-yellow)](https://duckdb.org/)
[![Power BI](https://img.shields.io/badge/Power%20BI-Dashboard-f2c811)](ops/powerbi/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

> 1 亿行淘宝用户行为日志的全量分析：DuckDB 直接对 CSV 跑 SQL，完成漏斗、留存、RFM / KMeans 分析，再用 Power BI 做运营监控看板。
>
> 分析过程重点处理三件事：统一口径、检查数据质量、把结果做成可日常运行的监控。

## 项目内容

- 数据量：3.4GB CSV / 100,150,807 行，不采样；pandas 全量读入约需 30GB 内存，核心计算走 DuckDB。
- 分析：UV / Session 双口径漏斗，30 分钟会话切分，并做 15/30/60 分钟敏感性对照；RFM 与 KMeans 交叉验证。
- 交付：8 项指标口径、日度 / 分时指标宽表、Power BI 三页看板、指标口径字典。
- 数据质量：处理了 `user_id` 字符串排序导致的采样偏差，以及 0.055% 的窗口外时间戳。

## 结论速览

| 指标 | 数值 | 口径 |
|---|---|---|
| 浏览 → 成交转化率 | 39.9% | UV 口径（9 天，含顺序约束） |
| 浏览 → 成交转化率 | 1.36% | Session 口径（30 分钟会话内闭环） |
| 复购率 | 55.1% | 购买天数 ≥ 2 天 |
| 次日留存率 | 65.4% | 首日活跃 cohort，剔除 11-25 存量混合 cohort |
| 核心用户购买贡献 | 6.9% 用户 / 29.8% 购买 | KMeans(K=6) 与 RFM 交叉验证一致（Cramér's V=0.29） |

## 主要发现

- 漏斗最陡的一段是「加购/收藏 → 购买」——Session 口径下意向会话只有 7.0% 当次成交；丢人最多的一段是「浏览 → 加购/收藏」——80.6% 的浏览会话没有产生任何意向行为。
- 加购用户最终购买概率 71.9%、收藏 71.1%、纯浏览 53.7%（口径：用户是否买过任何东西，非单品归因）。
- 留存曲线会“翘尾”，逐个 cohort 排查后确认是周末日历效应，不是粘性变好。
- 周末 DAU 更高，但转化率反而比工作日低 1.58pp——周末增量流量以低意向用户为主。

## 项目截图

<p align="center">
  <img src="reports/figures/fig10_funnel_overview.png" width="48%" alt="漏斗总览">
  <img src="reports/figures/fig19_cohort_retention_heatmap.png" width="48%" alt="Cohort 留存热力图">
</p>
<p align="center">
  <img src="reports/figures/fig17_rfm_share_contribution.png" width="68%" alt="RFM 分层贡献">
</p>

## Power BI 运营监控看板

`ops/` 下是完整的 Power BI 交付物：

| 文件 | 说明 |
|---|---|
| [`ops/powerbi/data/看板.pbix`](ops/powerbi/data/看板.pbix) | 3 页看板：大盘监控 / 漏斗与分时 / 异动与归因 |
| [`ops/powerbi/README-P1运营监控看板操作指南.md`](ops/powerbi/README-P1运营监控看板操作指南.md) | 从 6 张 CSV 到 3 页看板的完整操作步骤（含 DAX） |
| [`ops/build_powerbi_data.py`](ops/build_powerbi_data.py) | 从 DuckDB 结果生成 6 张看板数据表 |
| `ops/powerbi/data/01~06_*.csv` | KPI、日度、分时、漏斗、品类下钻、周末对比 |

看板内容：

- KPI：日购买用户 / 活跃用户 / 转化率 / 次日留存 / 复购 / 人均行为等 8 项指标，统一口径。
- 告警：日环比超过 ±15% 自动标红；9 天样本不硬套 3σ，改用「日环比 + 分时同比」，这是这份数据下的口径选择。
- 归因：用分解树把 12-02 周六 DAU 环比 +31% 的异动落到「周末效应」，再用周末 / 工作日转化率对比给出解释。
- 交互：日期切片器 + 分时对比，支持按天查看今天与昨天同时段的数据。

## 数据处理中的两个问题

1. 文件按 `user_id` 的**字符串字典序**排序，不是数值序。实测前 300 万行的用户顺序是
   `1 → 100 → 1000 → 1000001 → …`，所以 `read_csv(nrows=…)` 取到的是 ID 字典序最靠前的那批用户，
   系统性非随机。和分层随机抽样对照，行为结构差异 0.5%–6%，“看起来没偏”只是运气。
   完整论证见 `reports/data_quality_report.md`。
2. 有 55,576 行（0.055%）窗口外脏时间戳，最早到 1902 年、最晚到 2037 年；另有 2017-11-24
   全天 40,231 行采集爬坡数据。已在中间层按 `config.WINDOW_SQL` 统一剔除，原始文件不动。

## 目录

```
taobao-userbehavior-analysis/
├─ src/          分析代码（阶段 1~11，run_all.py 一键跑通）
├─ sql/          10 条核心 SQL，DuckDB 可直接执行
├─ notebooks/    按阶段拆分的 notebook
├─ reports/      HTML 报告、Plotly 看板、图表、各阶段结论
├─ ops/          Power BI 看板（.pbix + 6 张数据表 + 操作指南）
├─ data/         原始 CSV 说明（数据本体不入库）
└─ outputs/      parquet 中间层 + 各阶段结果（体积大，不入库）
```

主要产物：

- 报告：[`reports/淘宝用户行为分析报告.html`](reports/淘宝用户行为分析报告.html)（单文件，下载后本地打开）
- 交互看板：[`reports/用户行为看板.html`](reports/用户行为看板.html)（Plotly，单文件）
- 图表：[`reports/figures/`](reports/figures/)
- 结果表：`outputs/*.csv`（运行后生成）

## 数据获取

原始数据 **不在仓库**（3.4GB）：

1. 阿里云天池「淘宝用户购物行为数据集」：<https://tianchi.aliyun.com/dataset/649>
2. 下载 `UserBehavior.csv` 后放到 `data/UserBehavior.csv`；
   或修改 `src/config.py` 里的 `RAW_CSV` 指向你的路径。
3. 字段说明见 [`data/README.md`](data/README.md)。

## 怎么跑

```bash
# 1. 建虚拟环境（可选）
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS / Linux

# 2. 装依赖
pip install -r requirements.txt

# 3. 一键跑通全流程（首次约 5~15 分钟）
python src/run_all.py

# 只跑某一步
python src/stage4_funnel.py
```

> 代码里没有硬编码本机绝对路径；数据路径统一从 `src/config.py` 读取。

## 关键口径

| 主题 | 本项目口径 | 为什么 |
|---|---|---|
| 时间戳 | 按北京时间（UTC+8）解释 | 淘宝站内日志，小时峰值应落在北京时间晚间 |
| 会话 session | 同用户相邻行为间隔 > 30 分钟切分 | 15 分钟会切碎、60 分钟会粘连；做了三档敏感性对照 |
| 漏斗结构 | `pv → (cart \| fav) → buy` | 加购与收藏是并列分支，串成先后关系会低估下游转化 |
| 漏斗口径 | UV 口径 + Session 口径双给 | UV 看整体经营效率，Session 看单次访问效率 |
| 漏斗顺序 | 要求 浏览 → 加购/收藏 → 购买 顺序正确 | “出现过”不等于“走过了这条链路” |
| RFM 的 F | 购买天数 | 比购买次数抗单次多笔与刷单 |
| RFM 的 M | 购买的不同商品件数（代理指标） | 数据无金额字段，无法衡量真实 GMV |
| RFM 打分 | 先 rank 再 qcut 五分位 | 均值 0/1 二分类丢区分度且受极端值影响 |
| 采样 | 结论用全量；探索用 `user_id` 哈希分层 10% | 文件按 user_id 排序，取前 N 行 = 系统性偏差 |

## 已知局限

9 天窗口（R 被压缩到 0–8 天、留存只能看短期）、无金额字段（M 为代理指标）、无用户画像、
无曝光数据、少量疑似爬虫流量。改进方向见报告第六章与 `reports/data_quality_report.md`。

## License

MIT © 2026 赵东浩。见 [LICENSE](LICENSE)。