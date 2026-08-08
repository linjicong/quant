"""行情看板:自选股 + K线 + 指数走势。"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import streamlit as st
import pandas as pd
from db import get_conn
from config import INDEX_CODES, ADJUST
from web.watchlist import load as wl_load, add as wl_add, remove as wl_remove
from web.charts import candlestick_with_ma, line_chart

st.set_page_config(page_title="行情看板", layout="wide")
from web.ui import inject_style, card
inject_style()
st.title("📊 行情看板")

st.subheader("自选股")
wl = wl_load()
c1, c2 = st.columns([2, 2])
with c1:
    new_code = st.text_input("添加代码(6位)", placeholder="如 600519", key="add")
    if st.button("添加") and new_code.strip():
        wl = wl_add(new_code.strip())
        st.success(f"已添加 {new_code.strip()}")
with c2:
    if wl:
        rm = st.selectbox("选择移除", wl, key="rm")
        if st.button("移除"):
            wl = wl_remove(rm)
            st.rerun()

if wl:
    conn = get_conn()
    rows = []
    for code in wl:
        r = conn.execute("""
            SELECT q.code, m.name, q.trade_date, q.close, q.volume, q.turnover
            FROM daily_quote q LEFT JOIN stock_meta m ON q.code = m.code
            WHERE q.code = ? AND q.adjust = ?
            ORDER BY q.trade_date DESC LIMIT 1
        """, [code, ADJUST]).fetchone()
        if r:
            rows.append(r)
    conn.close()
    if rows:
        df = pd.DataFrame(rows, columns=["code", "name", "trade_date", "close", "volume", "turnover"])
        st.dataframe(df, width="stretch", hide_index=True)
    else:
        st.info("自选股无数据,请先在「数据管理」页更新")
else:
    st.info("尚未添加自选股")

st.divider()
st.subheader("K线图")
sel = st.selectbox("选择股票", wl or ["600519"], key="kline")
period = st.selectbox("周期", ["近60日", "近120日", "近250日"], index=0)
days = {"近60日": 60, "近120日": 120, "近250日": 250}[period]
conn = get_conn()
df = conn.execute("""
    SELECT trade_date, open, high, low, close, volume
    FROM daily_quote WHERE code = ? AND adjust = ?
    ORDER BY trade_date DESC LIMIT ?
""", [sel, ADJUST, days]).fetchdf()
conn.close()
if not df.empty:
    df = df.sort_values("trade_date").reset_index(drop=True)
    st.plotly_chart(candlestick_with_ma(df), width="stretch")
else:
    st.warning(f"{sel} 无数据")

st.divider()
st.subheader("指数走势")
idx_name = st.selectbox("选择指数", list(INDEX_CODES.values()))
idx_code = [k[2:] for k, v in INDEX_CODES.items() if v == idx_name][0]
conn = get_conn()
idf = conn.execute("""
    SELECT trade_date, close FROM index_daily
    WHERE code = ? ORDER BY trade_date DESC LIMIT 250
""", [idx_code]).fetchdf()
conn.close()
if not idf.empty:
    idf = idf.sort_values("trade_date").reset_index(drop=True)
    st.plotly_chart(line_chart(idf, "trade_date", "close", idx_name), width="stretch")
else:
    st.warning("指数无数据,请先在「数据管理」页更新")
