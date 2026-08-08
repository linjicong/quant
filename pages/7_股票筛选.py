"""股票筛选:全市场列表浏览 + 条件筛选(涨跌幅/价格/成交额/换手率)。"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import streamlit as st
from web.ui import inject_style, card
from web.market import market_snapshot

st.set_page_config(page_title="股票筛选", layout="wide")
inject_style()
st.title("🔎 股票筛选")

df, latest, prev = market_snapshot()
if df.empty:
    st.warning("无日线数据,请先在「数据管理」更新")
    st.stop()

st.caption(f"最新交易日 {latest} | 共 {len(df)} 只")

with card("条件筛选"):
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        pct_min, pct_max = st.slider("涨跌幅 %", -20.0, 20.0, (-20.0, 20.0), 0.5)
    with c2:
        price_min, price_max = st.slider("价格(元)", 0.0, 500.0, (0.0, 500.0), 1.0)
    with c3:
        amt_min = st.number_input("成交额下限(亿)", min_value=0.0, value=0.0, step=1.0)
    with c4:
        turn_min = st.number_input("换手率下限 %", min_value=0.0, value=0.0, step=0.5)
    c5, c6 = st.columns(2)
    with c5:
        industries = sorted(df["industry"].dropna().unique().tolist()) if "industry" in df.columns else []
        ind_sel = st.selectbox("行业", ["全部"] + industries)
    with c6:
        keyword = st.text_input("搜索(代码/名称)")

mask = ((df["pct_chg"] >= pct_min) & (df["pct_chg"] <= pct_max) &
        (df["close"] >= price_min) & (df["close"] <= price_max) &
        (df["amount"] >= amt_min * 1e8) & (df["turnover"] >= turn_min))
if ind_sel != "全部":
    mask &= df["industry"] == ind_sel
if keyword.strip():
    kw = keyword.strip()
    mask &= (df["code"].str.contains(kw, case=False, na=False) |
             df["name"].str.contains(kw, case=False, na=False))

result = df[mask].copy()
result["成交额(亿)"] = (result["amount"] / 1e8).round(2)
result["换手率%"] = result["turnover"].round(2)
result["成交量(手)"] = result["volume"].round(0)

show = result[["code", "name", "close", "pct_chg", "成交量(手)", "成交额(亿)", "换手率%"]].rename(
    columns={"code": "代码", "name": "名称", "close": "现价", "pct_chg": "涨跌幅%"}
).sort_values("涨跌幅%", ascending=False)

st.subheader(f"筛选结果:{len(result)} 只")
st.dataframe(show, height=620, hide_index=True)
