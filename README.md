# 淘宝 UserBehavior 用户行为分析（漏斗 + RFM + 留存）

> 数据：`C:\Users\zhao\Desktop\数据分析\UserBehavior.csv`（3.64 GB / 1 亿行 / 按 user_id 排序）
> 时间范围：2017-11-25 ~ 2017-12-03（9 天，时间戳按北京时间（UTC+8）解释）
> 规模：100,150,807 行 / 987,994 用户 / 4,162,024 商品

## 这个项目做了什么

把一份 1 亿行、单机 pandas 吃不下（全量读入约需 30 GB 内存）的用户行为日志，
做成一套**可复现、口径可解释、结论可落地**的分析：数据质量自检 → 会话级漏斗 → RFM 用户价值分层 → 可视化交付。
除描述性分析外，全部结论都跑在 **全量 1 亿行** 上。

## 目录结构

```
Taobao user/
├─ src/                     分析代码（唯一代码源）
│  ├─ config.py             路径 / 口径常量 / 绘图规范集中管理
│  ├─ db.py                 DuckDB 连接、raw / clean / events 视图、会话切分 SQL
│  ├─ stage1_overview.py    阶段 1 数据探查与质量校验（含采样偏差实证）
│  ├─ stage2_cleaning.py    阶段 2 清洗、异常标记、parquet 中间层
│  ├─ stage3_descriptive.py 阶段 3 描述性分析与可视化
│  ├─ stage4_funnel.py      阶段 4 漏斗分析（双口径 + 顺序约束 + 分维度）
│  ├─ stage5_rfm.py         阶段 5 RFM 五分位分层
│  ├─ stage8_sql.py         阶段 8 批量执行 sql/*.sql
│  ├─ stage9_report.py      阶段 9 生成单文件 HTML 报告
│  ├─ make_notebooks.py     生成 notebooks/ 骨架
│  └─ run_all.py            一键跑通全流程
├─ sql/                     10 条核心 SQL（DuckDB 可直接执行，可平移 Hive/Spark SQL）
├─ notebooks/               按阶段拆分的 notebook（编排 + 解读层）
├─ outputs/                 parquet 中间层 + 各阶段结果（大文件，不入版本库）
├─ reports/                 分析报告与全部图表
│  ├─ 淘宝用户行为分析报告.html   ← 主交付物
│  └─ figures/                   18 张图
└─ data/                    原始数据说明（3.6 GB CSV 保持原位，不移动）
```

## 快速开始

```bash
# 1) 安装依赖（项目内虚拟环境，不污染系统环境）
.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2) 一键跑通全流程（首次约 5–15 分钟，取决于磁盘与 CPU）
.venv\Scripts\python.exe src\run_all.py

# 3) 只跑某一步
.venv\Scripts\python.exe src\stage4_funnel.py
```

产物：
- 报告：`reports/淘宝用户行为分析报告.html`
- 图表：`reports/figures/fig01~fig18*.png`
- 结果表：`outputs/*.csv`、`outputs/sql_results/*.csv`
- 中间层：`outputs/parquet/`（events 按 date 分区）

## 关键口径（面试会问）

| 主题 | 本项目口径 | 为什么 |
|---|---|---|
| 时间戳 | 按北京时间（UTC+8）解释 | 淘宝站内日志，小时峰值应落在北京时间晚间 |
| 会话 session | 同用户相邻行为间隔 > 30 分钟切分 | 业界通用会话超时值；15 分钟会切碎、60 分钟会粘连 |
| 漏斗结构 | `pv → (cart \| fav) → buy` | 加购与收藏是**并列分支**，串成先后关系会低估下游转化 |
| 漏斗口径 | UV 口径 + Session 口径**双给** | UV 看用户整体经营效率，Session 看单次访问效率 |
| 漏斗顺序 | 要求 浏览 → 加购/收藏 → 购买 顺序正确 | "出现过"不等于"走过了这条链路" |
| RFM 的 F | 购买**天数** | 比购买次数抗单次多笔与刷单 |
| RFM 的 M | 购买的不同商品件数（**代理指标**） | 数据集无金额字段，无法衡量真实 GMV |
| RFM 打分 | 先 rank 再 qcut 五分位 | 均值 0/1 二分类丢区分度且受极端值影响 |
| 采样 | 结论用全量；探索用 user_id 哈希分层 10% | 文件按 user_id 排序，取前 N 行 = 严重采样偏差 |

## 核心结论（详见报告）

1. **最大流失在"浏览 → 加购/收藏"**：Session 口径该环节流失率最高。
2. **加购用户成交概率是纯浏览用户的数倍**：加购未购是最值得做挽单的人群。
3. **Top 类目间转化率相差数倍**：存在明显的"高流量低转化"类目，流量应重排。
4. **少数人贡献多数购买**：top 1% 用户贡献约三成购买；RFM 重要价值客户以极小人数占比贡献极高购买占比。

## 已知局限

9 天窗口（R 被压缩到 0–8 天、留存只能做短期）、无金额字段（M 为代理指标）、
无用户画像、无曝光数据、存在少量疑似爬虫流量。
完整的局限说明与改进方向见报告第六章与 `reports/data_quality_report.md`。

## 排期与后续（L2 / L3）

- **L2（拉差距）**：阶段 6 留存复购（cohort 矩阵）、阶段 7 统计检验 + KMeans 聚类
- **L3（做差异）**：交互看板（Streamlit/Plotly）、简历条目 + STAR 讲稿 + 追问预案
