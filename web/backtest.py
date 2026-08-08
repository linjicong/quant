"""多因子选股回测:IC加权打分选股,定期调仓,扣除成本/滑点,对比基准。
简化模型:每个调仓日选 top_n 只,持有 period 日,用未来 period 日收益近似持仓收益。"""
import pandas as pd
import numpy as np
from db import get_conn
from web.analysis import INDICATORS

# 单边成本(佣金+印花税+滑点),基点
DEFAULT_COST_BPS = 15  # 0.15%:佣金0.025%+印花税0.05%(卖)+滑点0.075%


def _ic_weights(sub, cols, rc):
    """计算各因子 IC 权重。"""
    return {c: float(sub[c].corr(sub[rc])) for c in cols if c in sub.columns}


def _score(sub, cols, weights):
    """标准化 + IC 加权打分,加 score 列。"""
    z_cols = []
    for c in cols:
        if c not in sub.columns:
            continue
        z = c + "_z"
        std = sub[c].std()
        sub[z] = (sub[c] - sub[c].mean()) / (std + 1e-9) if std > 0 else 0.0
        z_cols.append((z, c))
    sub["score"] = sum(sub[z] * weights.get(c, 0) for z, c in z_cols)
    return sub


def backtest(features, period=10, top_n=50, hold_days=None,
             init_cash=1_000_000, cost_bps=DEFAULT_COST_BPS, quantile="高"):
    """多因子 IC 加权选股回测。
    period: 未来收益期限(持有天数)
    top_n: 选股数量(高分选top_n,低分选bottom_n)
    hold_days: 调仓间隔(默认=period)
    quantile: "高"选高分(top_n),"低"选低分(bottom_n)
    返回 (nav_df, stats_dict)。"""
    if hold_days is None:
        hold_days = period
    rc = f"ret{period}"
    cols = [c for c, _ in INDICATORS]
    if features.empty or rc not in features.columns:
        return pd.DataFrame(), {}
    sub = features[["code", "trade_date"] + cols + [rc]].dropna().copy()
    if len(sub) < 500:
        return pd.DataFrame(), {}
    weights = _ic_weights(sub, cols, rc)
    sub = _score(sub, cols, weights)

    dates = sorted(sub["trade_date"].unique())
    rebalance_dates = dates[::hold_days]
    cost = cost_bps / 10000
    nav_list = []
    prev_stocks = set()
    nav = 1.0
    for rd in rebalance_dates:
        day = sub[sub["trade_date"] == rd]
        if len(day) < top_n:
            continue
        if quantile == "高":
            day = day.nlargest(top_n, "score")
        else:
            day = day.nsmallest(top_n, "score")
        ret = float(day[rc].mean())
        new_stocks = set(day["code"])
        turnover = len(new_stocks - prev_stocks) / top_n if prev_stocks else 1.0
        cost_deduct = turnover * cost * 2  # 买卖双边
        nav = nav * (1 + ret - cost_deduct)
        nav_list.append({"trade_date": rd, "nav": nav, "ret": ret,
                         "turnover": turnover, "cost": cost_deduct})
        prev_stocks = new_stocks

    nav_df = pd.DataFrame(nav_list)
    stats = _stats(nav_df, hold_days)
    return nav_df, stats


def _stats(nav_df, hold_days):
    if nav_df is None or nav_df.empty:
        return {}
    n = len(nav_df)
    total_ret = float(nav_df["nav"].iloc[-1] - 1)
    periods_per_year = 250 / hold_days
    ann_ret = (1 + total_ret) ** (periods_per_year / n) - 1 if n > 0 and total_ret > -1 else 0
    max_dd = float(((nav_df["nav"].cummax() - nav_df["nav"]) / nav_df["nav"].cummax()).max())
    std = float(nav_df["ret"].std()) * (periods_per_year ** 0.5)
    sharpe = ann_ret / std if std > 0 else 0
    win_rate = float((nav_df["ret"] > 0).mean())
    return {
        "总收益": f"{total_ret * 100:.2f}%",
        "年化收益": f"{ann_ret * 100:.2f}%",
        "最大回撤": f"-{max_dd * 100:.2f}%",
        "年化波动": f"{std * 100:.2f}%",
        "夏普": round(sharpe, 2),
        "调仓胜率": f"{win_rate * 100:.1f}%",
        "调仓次数": n,
        "平均换手": f"{nav_df['turnover'].mean() * 100:.1f}%",
        "成本损耗": f"{nav_df['cost'].sum() * 100:.2f}%",
    }


def load_benchmark(start, end, code="000300"):
    """加载基准指数日线(默认沪深300)。返回 DataFrame: trade_date, close。"""
    conn = get_conn()
    df = conn.execute(
        "SELECT trade_date, close FROM index_daily WHERE code=? "
        "AND trade_date BETWEEN ? AND ? ORDER BY trade_date",
        [code, start, end]).fetchdf()
    conn.close()
    if df.empty:
        return df
    df["nav"] = df["close"] / df["close"].iloc[0]
    return df


def benchmark_stats(bench_df, hold_days):
    """基准统计(同期)。"""
    if bench_df is None or bench_df.empty:
        return {}
    total_ret = float(bench_df["nav"].iloc[-1] - 1)
    n_days = len(bench_df)
    ann_ret = (1 + total_ret) ** (250 / max(n_days, 1)) - 1 if total_ret > -1 else 0
    daily_ret = bench_df["close"].pct_change().dropna()
    std = float(daily_ret.std()) * (250 ** 0.5)
    max_dd = float(((bench_df["nav"].cummax() - bench_df["nav"]) / bench_df["nav"].cummax()).max())
    sharpe = ann_ret / std if std > 0 else 0
    return {
        "总收益": f"{total_ret * 100:.2f}%",
        "年化收益": f"{ann_ret * 100:.2f}%",
        "最大回撤": f"-{max_dd * 100:.2f}%",
        "年化波动": f"{std * 100:.2f}%",
        "夏普": round(sharpe, 2),
    }
