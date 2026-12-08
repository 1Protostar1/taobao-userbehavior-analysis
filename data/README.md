# data/

**本项目不在仓库里存放原始数据。** 原始 `UserBehavior.csv` 约 3.4GB（100,150,807 行），已加入 `.gitignore`。

## 下载

阿里云天池「淘宝用户购物行为数据集」：

- 数据集主页：<https://tianchi.aliyun.com/dataset/649>
- 文件名：`UserBehavior.csv`
- 直接下载（天池 OSS，若可用）：<https://alicloud-dev.oss-cn-hangzhou.aliyuncs.com/UserBehavior.csv.zip>

下载后放到本目录：

```
data/UserBehavior.csv
```

或者修改 `src/config.py` 里的 `RAW_CSV` 指向你的实际路径（代码里没有硬编码绝对路径）。

## 字段说明（文件无表头）

| 列序 | 字段 | 类型 | 说明 |
|---|---|---|---|
| 1 | user_id | int | 用户 ID |
| 2 | item_id | int | 商品 ID |
| 3 | category_id | int | 商品类目 ID |
| 4 | behavior_type | string | 行为类型：`pv` 浏览 / `cart` 加购 / `fav` 收藏 / `buy` 购买 |
| 5 | timestamp | int | Unix 时间戳（秒），按北京时间（UTC+8）解释 |

读取方式（所有脚本统一走 `src/db.py`）：

```python
read_csv('UserBehavior.csv', header=false,
         names=['user_id','item_id','category_id','behavior_type','timestamp'])
```

## 中间层产物（可随时重建，不入版本库）

清洗与聚合结果落在 `outputs/parquet/`：

| 路径 | 内容 |
|---|---|
| `events/date=*/` | 清洗后全量事件，按 `date` 分区 |
| `daily_behavior/date=*/` | 日 × 行为类型聚合 |
| `category_daily/date=*/` | 日 × 类目聚合（含 UV 口径） |
| `sessions.parquet` | 会话级聚合表 |
| `user_features.parquet` | 用户级特征宽表 |
| `rfm_user.parquet` | 用户级 RFM 打分与分层 |
| `suspect_users.parquet` | 疑似爬虫用户清单 |