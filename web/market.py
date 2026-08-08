"""全市场行情聚合:基于 daily_quote 最新两日算涨跌幅/成交额/活跃度。"""
import pandas as pd
from db import get_conn
from config import ADJUST


def latest_two_dates(adjust=ADJUST):
    """返回 (最新交易日, 前一交易日)。无数据返回 (None, None)。"""
    conn = get_conn()
    latest = conn.execute(
        "SELECT MAX(trade_date) FROM daily_quote WHERE adjust=?", [adjust]).fetchone()[0]
    prev = None
    if latest:
        prev = conn.execute(
            "SELECT MAX(trade_date) FROM daily_quote WHERE adjust=? AND trade_date < ?",
            [adjust, latest]).fetchone()[0]
    conn.close()
    return latest, prev


def market_snapshot(adjust=ADJUST):
    """全市场最新行情快照。
    返回 (df, latest_date, prev_date):
      df 列: code, name, close, pct_chg, volume, amount, turnover
      pct_chg 由最新两日收盘价计算;无前日数据的新股不出现。
    """
    latest, prev = latest_two_dates(adjust)
    if not latest or not prev:
        return pd.DataFrame(), latest, prev
    conn = get_conn()
    df = conn.execute("""
        WITH latest AS (
            SELECT code, close AS c1, volume, amount, turnover
            FROM daily_quote WHERE adjust=? AND trade_date=?
        ), prev AS (
            SELECT code, close AS c0
            FROM daily_quote WHERE adjust=? AND trade_date=?
        )
        SELECT m.code, m.name, m.industry, l.c1 AS close,
               ROUND((l.c1 / p.c0 - 1) * 100, 2) AS pct_chg,
               l.volume, l.amount, l.turnover
        FROM latest l
        JOIN prev p ON l.code = p.code
        JOIN stock_meta m ON l.code = m.code
    """, [adjust, latest, adjust, prev]).fetchdf()
    conn.close()
    return df, latest, prev


def market_breadth(df):
    """涨跌家数统计。df 需含 pct_chg 列。"""
    if df is None or df.empty:
        return {"up": 0, "down": 0, "flat": 0, "limit_up": 0, "limit_down": 0, "total": 0}
    return {
        "up": int((df["pct_chg"] > 0).sum()),
        "down": int((df["pct_chg"] < 0).sum()),
        "flat": int((df["pct_chg"] == 0).sum()),
        "limit_up": int((df["pct_chg"] >= 9.8).sum()),
        "limit_down": int((df["pct_chg"] <= -9.8).sum()),
        "total": len(df),
    }


def pct_distribution(df):
    """涨跌幅分布(区间家数)。返回 DataFrame: 区间, 家数。"""
    if df is None or df.empty:
        return pd.DataFrame(columns=["区间", "家数"])
    bins = [-100, -10, -5, -2, 0, 2, 5, 10, 100]
    labels = ["≤-10%", "-10~-5%", "-5~-2%", "-2~0%", "0~2%", "2~5%", "5~10%", "≥10%"]
    tmp = df.copy()
    tmp["区间"] = pd.cut(tmp["pct_chg"], bins=bins, labels=labels)
    dist = tmp["区间"].value_counts().reindex(labels, fill_value=0).reset_index()
    dist.columns = ["区间", "家数"]
    return dist


def industry_breadth(df):
    """按行业聚合涨跌。返回 DataFrame: industry, total, up, down, avg_pct(按 avg_pct 降序)。"""
    if df is None or df.empty or "industry" not in df.columns:
        return pd.DataFrame()
    tmp = df.dropna(subset=["industry"])
    if tmp.empty:
        return pd.DataFrame()
    res = tmp.groupby("industry").agg(
        total=("code", "count"),
        up=("pct_chg", lambda x: int((x > 0).sum())),
        down=("pct_chg", lambda x: int((x < 0).sum())),
        avg_pct=("pct_chg", "mean"),
    ).reset_index()
    res["avg_pct"] = res["avg_pct"].round(2)
    return res.sort_values("avg_pct", ascending=False)
