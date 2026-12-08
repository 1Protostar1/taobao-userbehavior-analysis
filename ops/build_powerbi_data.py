# -*- coding: utf-8 -*-
"""
P1 运营监控体系 —— Power BI 数据准备脚本
==========================================

复用 outputs/parquet/events 中间层（清洗后的全量事件，按天分区），
算出「运营监控」口径的 6 张表，导出到 ops/powerbi/data/ 供 Power BI 导入。

口径说明：
- DAU  = 当日有任意行为的去重 user_id
- DPU  = 当日有 buy 行为的去重 user_id（北极星指标）
- 整体转化率 = DPU / DAU（活跃用户里有多少发生了购买）
- 次日留存率 = 当日活跃用户中，次日仍活跃的占比
- 复购率   = 窗口内购买 >= 2 次的用户 / 购买用户（窗口内复购，非自然月）
- 告警     = 日环比 |dau_wow| 或 |conv_wow| 超过 15% 阈值（9 天窗口样本太少，
             不用 3σ 硬套，改用环比阈值 + 分时同比，这是本数据下的口径决策）

输出文件（utf-8-sig，Power BI / Excel 自动识别中文）：
  01_KPI核心指标.csv   长表（指标/数值/说明）      -> KPI 卡片
  02_日度监控.csv      日期 x 各指标 + 环比 + 告警   -> 折线趋势 + 条件格式标红
  03_分时监控.csv      日期x小时 + 昨日同时段同比     -> 分时折线对比
  04_漏斗.csv          环节 x UV + 转化率            -> 漏斗图
  05_品类下钻.csv      TOP20 品类 x 浏览/购买/转化   -> 分解树 / 条形图
  06_周末对比.csv      周末 vs 工作日 日均指标        -> 归因「周末效应」
"""
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
EVENTS = str((ROOT / "outputs" / "parquet" / "events" / "**" / "*.parquet")).replace("\\", "/")
OUT = ROOT / "ops" / "powerbi" / "data"
OUT.mkdir(parents=True, exist_ok=True)

con = duckdb.connect()
con.execute(
    f"CREATE OR REPLACE VIEW events AS "
    f"SELECT * FROM read_parquet('{EVENTS}', hive_partitioning=true)"
)


def write(df, name: str) -> None:
    df.to_csv(OUT / name, index=False, encoding="utf-8-sig")
    print(f"[OK] {name:22s} {len(df):>5} 行")


# ------------------------------------------------------------------ 1. KPI 核心指标
kpi_sql = """
WITH buy AS (
    SELECT
        COUNT(DISTINCT user_id) AS buy_users,
        COUNT(DISTINCT CASE WHEN buy_cnt >= 2 THEN user_id END) AS repurchase_users
    FROM (
        SELECT user_id, COUNT(*) AS buy_cnt
        FROM events WHERE behavior_type = 'buy' GROUP BY user_id
    )
),
base AS (
    SELECT
        COUNT(DISTINCT user_id) AS active_users,
        COUNT(*) AS total_events,
        COUNT(DISTINCT item_id) AS items
    FROM events
)
SELECT * FROM base, buy
"""
r = con.execute(kpi_sql).fetchone()
active_users, total_events, items, buy_users, repurchase_users = r
kpi = [
    ["北极星·日购买用户数(DPU)", buy_users, "窗口内发生过购买的去重用户"],
    ["活跃用户数(DAU)", active_users, "窗口内有过任意行为的去重用户"],
    ["购买用户数", buy_users, "窗口内有 buy 行为的去重用户"],
    ["购买次数", int(con.execute("SELECT COUNT(*) FROM events WHERE behavior_type='buy'").fetchone()[0]), "窗口内 buy 行为总次数"],
    ["整体转化率", round(buy_users / active_users, 4), "购买用户数 / 活跃用户数"],
    ["复购率", round(repurchase_users / buy_users, 4), "购买>=2次用户 / 购买用户"],
    ["人均行为数", round(total_events / active_users, 2), "总行为数 / 活跃用户数"],
    ["覆盖商品数", items, "窗口内被浏览/行为涉及的商品数"],
]
import pandas as pd
write(pd.DataFrame(kpi, columns=["指标", "数值", "说明"]), "01_KPI核心指标.csv")

# ------------------------------------------------------------------ 2. 日度监控
daily = con.execute("""
WITH d AS (
    SELECT
        date,
        COUNT(DISTINCT user_id) AS dau,
        COUNT(DISTINCT CASE WHEN behavior_type='buy' THEN user_id END) AS dpu,
        COUNT(*) AS events,
        SUM(CASE WHEN behavior_type='buy' THEN 1 ELSE 0 END) AS buy_events,
        COUNT(DISTINCT item_id) AS items,
        MAX(is_weekend) AS is_weekend
    FROM events GROUP BY date
),
ret AS (
    SELECT a.date, NULLIF(COUNT(DISTINCT b.user_id), 0) AS retained
    FROM (SELECT DISTINCT date, user_id FROM events) a
    LEFT JOIN (SELECT DISTINCT date, user_id FROM events) b
        ON a.user_id = b.user_id AND b.date = a.date + INTERVAL 1 DAY
    GROUP BY a.date
)
SELECT
    d.date, d.dau, d.dpu, d.events, d.buy_events, d.items, d.is_weekend,
    ROUND(d.dpu::DOUBLE / d.dau, 4) AS conv_rate,
    ROUND(r.retained::DOUBLE / d.dau, 4) AS next_retention,
    ROUND(d.events::DOUBLE / d.dau, 2) AS events_per_user,
    ROUND((d.dau - LAG(d.dau) OVER (ORDER BY d.date))::DOUBLE
          / NULLIF(LAG(d.dau) OVER (ORDER BY d.date), 0), 4) AS dau_wow,
    ROUND((d.dpu::DOUBLE / d.dau - LAG(d.dpu::DOUBLE / d.dau) OVER (ORDER BY d.date))
          / NULLIF(LAG(d.dpu::DOUBLE / d.dau) OVER (ORDER BY d.date), 0), 4) AS conv_wow
FROM d JOIN ret r ON d.date = r.date
ORDER BY d.date
""").df()

daily["是否告警"] = (daily["dau_wow"].abs() > 0.15) | (daily["conv_wow"].abs() > 0.15)
daily = daily.rename(columns={
    "date": "日期", "dau": "DAU", "dpu": "DPU", "events": "行为数",
    "buy_events": "购买次数", "items": "商品数", "is_weekend": "是否周末",
    "conv_rate": "整体转化率", "next_retention": "次日留存率",
    "events_per_user": "人均行为数", "dau_wow": "DAU环比", "conv_wow": "转化率环比",
    "是否告警": "是否告警",
})
daily["是否周末"] = daily["是否周末"].map({1: "周末", 0: "工作日"})
daily["是否告警"] = daily["是否告警"].map({True: "告警", False: "正常"})
write(daily, "02_日度监控.csv")

# ------------------------------------------------------------------ 3. 分时监控（小时 vs 昨日同时段）
hourly = con.execute("""
WITH h AS (
    SELECT
        date, hour,
        COUNT(*) AS events,
        COUNT(DISTINCT user_id) AS users,
        SUM(CASE WHEN behavior_type='buy' THEN 1 ELSE 0 END) AS buy_events
    FROM events GROUP BY date, hour
)
SELECT
    date, hour, events, users, buy_events,
    LAG(events) OVER (PARTITION BY hour ORDER BY date) AS prev_events,
    LAG(users)  OVER (PARTITION BY hour ORDER BY date) AS prev_users
FROM h ORDER BY date, hour
""").df()
hourly["同比_行为数"] = (hourly["events"] - hourly["prev_events"]) / hourly["prev_events"].replace(0, pd.NA)
hourly = hourly.rename(columns={
    "date": "日期", "hour": "小时", "events": "行为数", "users": "用户数",
    "buy_events": "购买数", "prev_events": "昨日同时段行为数",
    "prev_users": "昨日同时段用户数", "同比_行为数": "同比行为数",
})
write(hourly, "03_分时监控.csv")

# ------------------------------------------------------------------ 4. 漏斗（UV 口径）
funnel = con.execute("""
SELECT
    COUNT(DISTINCT CASE WHEN behavior_type='pv' THEN user_id END) AS pv_uv,
    COUNT(DISTINCT CASE WHEN behavior_type IN ('cart','fav') THEN user_id END) AS cart_fav_uv,
    COUNT(DISTINCT CASE WHEN behavior_type='buy' THEN user_id END) AS buy_uv
FROM events
""").df()
pv, cf, buy = funnel.iloc[0]
funnel_long = pd.DataFrame([
    ["浏览", int(pv)],
    ["加购/收藏", int(cf)],
    ["购买", int(buy)],
], columns=["环节", "UV"])
funnel_long["整体转化率(相对浏览)"] = funnel_long["UV"] / pv
funnel_long["环节转化率(相对上一步)"] = [
    1.0, cf / pv, buy / cf,
]
write(funnel_long, "04_漏斗.csv")

# ------------------------------------------------------------------ 5. 品类下钻（TOP20）
cat = con.execute("""
SELECT
    category_id,
    COUNT(DISTINCT CASE WHEN behavior_type='pv' THEN user_id END) AS pv_uv,
    COUNT(DISTINCT CASE WHEN behavior_type='buy' THEN user_id END) AS buy_uv
FROM events GROUP BY category_id
ORDER BY pv_uv DESC LIMIT 20
""").df()
cat["转化率"] = cat["buy_uv"] / cat["pv_uv"]
cat = cat.rename(columns={
    "category_id": "品类ID", "pv_uv": "浏览用户", "buy_uv": "购买用户", "转化率": "转化率",
})
write(cat, "05_品类下钻.csv")

# ------------------------------------------------------------------ 6. 周末对比（归因「周末效应」）
weekend = con.execute("""
WITH d AS (
    SELECT date, MAX(is_weekend) AS is_weekend,
           COUNT(DISTINCT user_id) AS dau,
           COUNT(DISTINCT CASE WHEN behavior_type='buy' THEN user_id END) AS dpu
    FROM events GROUP BY date
)
SELECT
    CASE WHEN is_weekend = 1 THEN '周末' ELSE '工作日' END AS 是否周末,
    COUNT(DISTINCT date) AS 天数,
    ROUND(AVG(dau), 0) AS 日均DAU,
    ROUND(AVG(dpu), 0) AS 日均DPU,
    ROUND(AVG(dpu::DOUBLE / dau), 4) AS 日均转化率
FROM d GROUP BY is_weekend ORDER BY is_weekend
""").df()
write(weekend, "06_周末对比.csv")

print("\n完成，输出目录：", OUT)
