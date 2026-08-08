"""A股本地数据终端 - 主页。"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import streamlit as st
import pandas as pd
from db import get_conn
from config import ADJUST
from web.ui import inject_style, card

st.set_page_config(page_title="A股数据终端", layout="wide", page_icon="📈")
inject_style()

st.title("📈 A股本地数据终端")
st.caption(f"复权: {ADJUST} | 数据源: akshare(主) + tushare(备)")

with card("数据库概览"):
    conn = get_conn()
    stats = {}
    for tbl, label in [("daily_quote", "股票日线"), ("index_daily", "指数日线"),
                       ("stock_meta", "股票元数据"), ("trade_calendar", "交易日历"),
                       ("trades", "虚拟交易")]:
        try:
            stats[label] = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
        except Exception:
            stats[label] = 0
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("股票日线", f"{stats['股票日线']:,}")
    c2.metric("指数日线", f"{stats['指数日线']:,}")
    c3.metric("股票元数据", f"{stats['股票元数据']:,}")
    c4.metric("交易日历", f"{stats['交易日历']:,}")
    c5.metric("虚拟交易", stats["虚拟交易"])
    r1 = conn.execute("SELECT MAX(trade_date) FROM daily_quote").fetchone()
    r2 = conn.execute("SELECT MAX(trade_date) FROM index_daily").fetchone()
    st.caption(f"股票最新交易日:{r1[0]} | 指数最新:{r2[0]}")
    conn.close()

with card("市场速览(今日)"):
    from web.market import market_snapshot, market_breadth
    snap_df, snap_latest, _ = market_snapshot()
    if not snap_df.empty:
        b = market_breadth(snap_df)
        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("上涨", b["up"])
        m2.metric("下跌", b["down"])
        m3.metric("涨停", b["limit_up"])
        m4.metric("跌停", b["limit_down"])
        top_name = snap_df.loc[snap_df["pct_chg"].idxmax(), "name"]
        top_pct = snap_df["pct_chg"].max()
        m5.metric("涨幅第一", top_name, f"{top_pct:+.2f}%")
        st.caption(f"最新交易日:{snap_latest} | 覆盖 {b['total']} 只")
    else:
        st.info("暂无日线数据")

with card("快速查价"):
    code = st.text_input("输入代码", placeholder="如 600519")
    if code:
        conn = get_conn()
        code_q = code.strip()
        row = conn.execute("""
            SELECT q.code, m.name, q.trade_date, q.open, q.high, q.low, q.close, q.volume
            FROM daily_quote q LEFT JOIN stock_meta m ON q.code = m.code
            WHERE q.code = ? AND q.adjust = ?
            ORDER BY q.trade_date DESC LIMIT 1
        """, [code_q, ADJUST]).fetchone()
        if not row and ADJUST != "none":
            row = conn.execute("""
                SELECT q.code, m.name, q.trade_date, q.open, q.high, q.low, q.close, q.volume
                FROM daily_quote q LEFT JOIN stock_meta m ON q.code = m.code
                WHERE q.code = ? AND q.adjust = 'none'
                ORDER BY q.trade_date DESC LIMIT 1
            """, [code_q]).fetchone()
        conn.close()
        if row:
            st.dataframe(pd.DataFrame([row], columns=[
                "code", "name", "trade_date", "open", "high", "low", "close", "volume"]),
                width="stretch", hide_index=True)
        else:
            st.warning("无数据,请先在「数据管理」页更新")

st.caption("👈 左侧导航:行情看板 / 数据管理 / 查询分析 / 虚拟账户 / 个股详情")
