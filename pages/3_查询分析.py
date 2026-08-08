"""查询分析:单股收益率/技术指标 + 多股对比。"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import streamlit as st
import pandas as pd
from db import get_conn
from config import ADJUST
from web.charts import line_chart, normalized_compare

st.set_page_config(page_title="查询分析", layout="wide")
from web.ui import inject_style, card
inject_style()
st.title("🔍 查询分析")

tab1, tab2 = st.tabs(["单股分析", "多股对比"])

with tab1:
    code = st.text_input("股票代码", value="600519", key="a")
    c1, c2 = st.columns(2)
    with c1:
        start = st.date_input("开始", value=pd.Timestamp("2024-01-01"), key="s1")
    with c2:
        end = st.date_input("结束", value=pd.Timestamp.today(), key="e1")
    if st.button("分析"):
        conn = get_conn()
        df = conn.execute("""
            SELECT trade_date, open, high, low, close, volume
            FROM daily_quote WHERE code = ? AND adjust = ?
            AND trade_date BETWEEN ? AND ? ORDER BY trade_date
        """, [code.strip(), ADJUST, start, end]).fetchdf()
        conn.close()
        if len(df) < 2:
            st.warning("数据不足")
        else:
            p0, p1 = df["close"].iloc[0], df["close"].iloc[-1]
            ret = (p1 / p0 - 1) * 100
            df["MA5"] = df["close"].rolling(5).mean()
            df["MA20"] = df["close"].rolling(20).mean()
            delta = df["close"].diff()
            gain = delta.clip(lower=0).rolling(14).mean()
            loss = -delta.clip(upper=0).rolling(14).mean()
            rs = gain / loss.replace(0, pd.NA)
            df["RSI14"] = (100 - 100 / (1 + rs)).fillna(50).round(2)
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("起价", f"{p0:.2f}")
            m2.metric("终价", f"{p1:.2f}")
            m3.metric("收益率", f"{ret:.2f}%")
            m4.metric("交易日", len(df))
            st.plotly_chart(line_chart(df, "trade_date", "close", code), width="stretch")
            st.dataframe(df[["trade_date", "close", "MA5", "MA20", "RSI14"]].tail(20),
                         width="stretch", hide_index=True)

with tab2:
    codes = st.text_input("代码(逗号分隔)", value="600519,000001,300750", key="cmp")
    c1, c2 = st.columns(2)
    with c1:
        start = st.date_input("开始", value=pd.Timestamp("2025-01-01"), key="s2")
    with c2:
        end = st.date_input("结束", value=pd.Timestamp.today(), key="e2")
    if st.button("对比"):
        cl = [c.strip() for c in codes.split(",") if c.strip()]
        conn = get_conn()
        df_dict, returns = {}, {}
        for c in cl:
            df = conn.execute("""
                SELECT trade_date, close FROM daily_quote
                WHERE code = ? AND adjust = ? AND trade_date BETWEEN ? AND ?
                ORDER BY trade_date
            """, [c, ADJUST, start, end]).fetchdf()
            if len(df) >= 2:
                df_dict[c] = df
                returns[c] = (df["close"].iloc[-1] / df["close"].iloc[0] - 1) * 100
        conn.close()
        if df_dict:
            st.plotly_chart(normalized_compare(df_dict), width="stretch")
            rd = pd.DataFrame([{"代码": k, "收益率%": round(v, 2)} for k, v in returns.items()]
                              ).sort_values("收益率%", ascending=False)
            st.dataframe(rd, width="stretch", hide_index=True)
        else:
            st.warning("无数据")
