# A 股本地数据库

基于 akshare(主)+ tushare(备)双源,落地 DuckDB。支持股票日线、指数日线、股票元数据、交易日历,带并发、重试、日志、查询导出。

## 安装

```bash
cd D:/project-java/quant
python -m pip install -r requirements.txt
```

## 配置

复制 `.env.example` 为 `.env`:
- `TUSHARE_TOKEN`:可选,留空则单源 akshare
- `ADJUST`:复权类型,默认 `qfq`
- `MAX_WORKERS`:并发线程数,默认 3
- `MAX_RETRIES` / `RETRY_BACKOFF`:重试参数

## 目录结构

```
quant/
├── config.py          # 配置
├── logger.py          # 日志(控制台 + 文件)
├── db.py              # 表结构与读写
├── calendar.py        # 交易日历
├── fetcher.py         # 双源拉取(股票/指数/元数据)+ 重试
├── update_daily.py    # 股票日线增量更新(并发)
├── update_index.py    # 指数日线更新
├── update_meta.py     # 股票元数据更新
├── query.py           # 查询导出工具
├── data/              # DuckDB + 代码缓存
└── logs/quant.log     # 运行日志
```

## 首次使用(按顺序)

```bash
python trade_calendar.py    # 1. 交易日历
python update_meta.py      # 2. 股票元数据(代码+名称)
python update_index.py     # 3. 指数日线(上证/沪深300/深成指/创业板)
python update_daily.py     # 4. 全市场股票日线(首次较慢,并发3线程)
```

## 日常更新

```bash
python update_daily.py                # 全市场增量(非交易日自动跳过)
python update_daily.py 000001 600519  # 指定股票
python update_daily.py --no-skip      # 非交易日强制跑
python update_index.py                # 指数增量
```

## 查询导出

```bash
python query.py quote 600519                            # 最新行情
python query.py history 600519 30                       # 最近30日
python query.py return 600519 2026-01-01 2026-08-03     # 区间收益率
python query.py ma 600519 20                            # MA20
python query.py export 600519                           # 导出CSV(供 Obsidian 引用)
python query.py index 000300 10                         # 沪深300最近10日
```

## 数据表

| 表 | 主键 | 说明 |
|---|---|---|
| daily_quote | (code, trade_date, adjust) | 股票日线 |
| index_daily | (code, trade_date) | 指数日线 |
| stock_meta | code | 股票代码+名称 |
| trade_calendar | cal_date | 交易日历(仅交易日) |

## 增量与健壮性

- **增量**:按 `max(trade_date)` 次日起拉,首次从 2010-01-01
- **重试**:指数退避,默认 3 次
- **日志**:控制台 + `logs/quant.log`
- **并发**:fetch 并发拉取,DB 主线程串行写(duckdb 单连接非线程安全)
- **代码缓存**:`data/all_codes.txt` 当天有效
- **交易日判断**:非交易日自动跳过(日历未初始化时不阻塞)

## 注意事项

- akshare 接口偶变,建议固定版本(`pip install akshare==1.18.64`)
- tushare 复权 `pro_bar` 需 2000+ 积分,免费额度仅支持不复权
- 单位:成交量=手,成交额=元(tushare 原千元,已转换)
