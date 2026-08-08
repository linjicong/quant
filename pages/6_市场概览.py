"""市场概览:涨跌家数 + 涨跌幅分布 + 涨幅/跌幅/成交额/换手率榜单。"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import streamlit as st
import plotly.graph_objects as go
from web.ui import inject_style, card
from web.market import market_snapshot, market_breadth, pct_distribution, industry_breadth

st.set_page_config(page_title="市场概览", layout="wide")
inject_style()
st.title("🌐 市场概览")

df, latest, prev = market_snapshot()
if df.empty:
    st.warning("无日线数据,请先在「数据管理」更新")
    st.stop()

st.caption(f"最新交易日:{latest} | 前一交易日:{prev} | 覆盖 {len(df)} 只")

breadth = market_breadth(df)
with card("涨跌家数"):
    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("上涨", breadth["up"])
    c2.metric("下跌", breadth["down"])
    c3.metric("平盘", breadth["flat"])
    c4.metric("涨停", breadth["limit_up"])
    c5.metric("跌停", breadth["limit_down"])
    c6.metric("总家数", breadth["total"])

with card("涨跌幅分布"):
    dist = pct_distribution(df)
    # A股红涨绿跌:负区间绿,正区间红,平盘灰
    colors = ["#16a34a", "#22c55e", "#4ade80", "#86efac",
              "#fca5a5", "#f87171", "#dc2626", "#991b1b"]
    fig = go.Figure(go.Bar(
        x=dist["区间"], y=dist["家数"], text=dist["家数"], textposition="outside",
        marker_color=colors,
    ))
    fig.update_layout(height=340, margin=dict(l=20, r=20, t=10, b=20),
                      xaxis_title="", yaxis_title="家数", showlegend=False)
    st.plotly_chart(fig, width="stretch")

with card("行业涨跌排行"):
    ind_df = industry_breadth(df)
    if not ind_df.empty:
        st.caption(f"共 {len(ind_df)} 个行业(按平均涨跌幅降序)")
        col_a, col_b = st.columns([3, 2])
        with col_a:
            st.dataframe(ind_df.rename(columns={
                "industry": "行业", "total": "家数", "up": "上涨",
                "down": "下跌", "avg_pct": "平均涨跌%"
            }), hide_index=True, height=520)
        with col_b:
            top15 = ind_df.head(15)
            fig2 = go.Figure(go.Bar(
                x=top15["avg_pct"], y=top15["industry"], orientation="h",
                marker_color=["#dc2626" if v >= 0 else "#16a34a" for v in top15["avg_pct"]],
                text=top15["avg_pct"], textposition="outside",
            ))
            fig2.update_layout(height=520, margin=dict(l=20, r=20, t=10, b=20),
                               yaxis=dict(autorange="reversed"), xaxis_title="平均涨跌幅%",
                               showlegend=False)
            st.plotly_chart(fig2, width="stretch")
    else:
        st.info("无行业数据,请先在「数据管理」更新元数据")

st.divider()
col1, col2 = st.columns(2)
with col1:
    with card("🔥 涨幅榜 Top20"):
        top = df.sort_values("pct_chg", ascending=False).head(20).copy()
        top["成交额(亿)"] = (top["amount"] / 1e8).round(2)
        st.dataframe(top[["code", "name", "close", "pct_chg", "成交额(亿)"]],
                     hide_index=True, height=520)
with col2:
    with card("💧 跌幅榜 Top20"):
        top = df.sort_values("pct_chg").head(20).copy()
        top["成交额(亿)"] = (top["amount"] / 1e8).round(2)
        st.dataframe(top[["code", "name", "close", "pct_chg", "成交额(亿)"]],
                     hide_index=True, height=520)

col3, col4 = st.columns(2)
with col3:
    with card("💰 成交额榜 Top20"):
        top = df.sort_values("amount", ascending=False).head(20).copy()
        top["成交额(亿)"] = (top["amount"] / 1e8).round(2)
        st.dataframe(top[["code", "name", "close", "pct_chg", "成交额(亿)"]],
                     hide_index=True, height=520)
with col4:
    with card("📈 换手率榜 Top20(最活跃)"):
        top = df.sort_values("turnover", ascending=False).head(20).copy()
        top["换手率%"] = top["turnover"].round(2)
        st.dataframe(top[["code", "name", "close", "pct_chg", "换手率%"]],
                     hide_index=True, height=520)
