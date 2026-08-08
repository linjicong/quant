"""个股详情:基本面卡片 + 技术指标(K线+布林带+MACD+KDJ+RSI)。"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import streamlit as st
import pandas as pd
from plotly.subplots import make_subplots
import plotly.graph_objects as go
from db import get_conn, upsert_stock_info
from fetcher import fetch_stock_info
from config import ADJUST
from web.indicators import (add_ma, add_ema, add_macd, add_boll, add_kdj, add_rsi,
                            add_bias, add_wr, add_cci, add_atr, add_dmi, add_obv, add_vwap, add_vr)

st.set_page_config(page_title="个股详情", layout="wide")
from web.ui import inject_style, card
inject_style()
st.title("🔎 个股详情")

code = st.text_input("股票代码", value="600519", key="detail_code")
if not code.strip():
    st.stop()

# 基本面(腾讯接口实时拉取)
with st.spinner("拉取基本面..."):
    info = fetch_stock_info(code.strip())
if info is None:
    st.error("拉取失败,请检查代码或网络")
    st.stop()

conn = get_conn()
upsert_stock_info(conn, info)  # 缓存
conn.close()

# 基本面卡片
st.subheader(f"{info['name']} {info['code']}")
m1, m2, m3, m4, m5, m6 = st.columns(6)
m1.metric("现价", f"{info['price']:.2f}", f"{info['pct_chg']:+.2f}%")
m2.metric("PE(TTM)", f"{info['pe_ttm']:.1f}" if info["pe_ttm"] else "-")
m3.metric("PB", f"{info['pb']:.2f}" if info["pb"] else "-")
m4.metric("股息率", f"{info['dividend_yield']:.2f}%" if info["dividend_yield"] else "-")
m5.metric("ROE", f"{info['roe']:.2f}%" if info["roe"] else "-")
m6.metric("总市值", f"{info['total_mkv']:.0f}亿" if info["total_mkv"] else "-")

m7, m8, m9, m10, m11, m12 = st.columns(6)
m7.metric("今开", f"{info['open']:.2f}")
m8.metric("最高", f"{info['high']:.2f}")
m9.metric("最低", f"{info['low']:.2f}")
m10.metric("换手率", f"{info['turnover']:.2f}%" if info["turnover"] else "-")
m11.metric("52周高", f"{info['high_52w']:.2f}" if info["high_52w"] else "-")
m12.metric("52周低", f"{info['low_52w']:.2f}" if info["low_52w"] else "-")

m13, m14 = st.columns(2)
m13.metric("委比", f"{info['bid_ratio']:+.2f}%" if info["bid_ratio"] is not None else "-")
m14.metric("委差(手)", f"{info['bid_diff']:+.0f}" if info["bid_diff"] is not None else "-")

st.divider()

# 技术指标图
st.subheader("技术指标")
period = st.selectbox("周期", ["近120日", "近250日", "近500日"], index=0)
days = {"近120日": 120, "近250日": 250, "近500日": 500}[period]
conn = get_conn()
df = conn.execute("""
    SELECT trade_date, open, high, low, close, volume
    FROM daily_quote WHERE code = ? AND adjust = ?
    ORDER BY trade_date DESC LIMIT ?
""", [code.strip(), ADJUST, days]).fetchdf()
conn.close()
if len(df) < 30:
    st.warning("历史数据不足(需至少30日),请先在「数据管理」更新该股票")
    st.stop()

df = df.sort_values("trade_date").reset_index(drop=True)
for n in (5, 10, 20, 60):
    add_ma(df, n)
add_ema(df, 20)
add_boll(df)
add_macd(df)
add_kdj(df)
add_rsi(df)

fig = make_subplots(
    rows=4, cols=1, shared_xaxes=True, vertical_spacing=0.04,
    row_heights=[0.46, 0.18, 0.18, 0.18],
    subplot_titles=("K线 + 均线 + 布林带", "MACD", "KDJ", "RSI"),
)

# row1: K线 + 均线 + 布林带
fig.add_trace(go.Candlestick(
    x=df["trade_date"], open=df["open"], high=df["high"], low=df["low"],
    close=df["close"], name="K线",
    increasing_line_color="red", decreasing_line_color="green"), row=1, col=1)
for n, color in [(5, "#1f77b4"), (10, "#ff7f0e"), (20, "#2ca02c"), (60, "#888")]:
    fig.add_trace(go.Scatter(x=df["trade_date"], y=df[f"ma{n}"], name=f"MA{n}",
                             mode="lines", line=dict(width=1, color=color)), row=1, col=1)
fig.add_trace(go.Scatter(x=df["trade_date"], y=df["ema20"], name="EMA20",
                         mode="lines", line=dict(width=1, dash="dash", color="#e377c2")), row=1, col=1)
fig.add_trace(go.Scatter(x=df["trade_date"], y=df["boll_upper"], name="BOLL上",
                         mode="lines", line=dict(width=1, dash="dot", color="#aaa")), row=1, col=1)
fig.add_trace(go.Scatter(x=df["trade_date"], y=df["boll_lower"], name="BOLL下",
                         mode="lines", line=dict(width=1, dash="dot", color="#aaa")), row=1, col=1)

# row2: MACD
colors = ["red" if v >= 0 else "green" for v in df["macd_hist"]]
fig.add_trace(go.Bar(x=df["trade_date"], y=df["macd_hist"], name="MACD柱",
                     marker_color=colors, showlegend=False), row=2, col=1)
fig.add_trace(go.Scatter(x=df["trade_date"], y=df["dif"], name="DIF", mode="lines",
                         line=dict(color="#1f77b4", width=1)), row=2, col=1)
fig.add_trace(go.Scatter(x=df["trade_date"], y=df["dea"], name="DEA", mode="lines",
                         line=dict(color="#ff7f0e", width=1)), row=2, col=1)

# row3: KDJ
for n, color in [("k", "#1f77b4"), ("d", "#ff7f0e"), ("j", "#9467bd")]:
    fig.add_trace(go.Scatter(x=df["trade_date"], y=df[n], name=n.upper(), mode="lines",
                             line=dict(color=color, width=1)), row=3, col=1)

# row4: RSI
fig.add_trace(go.Scatter(x=df["trade_date"], y=df["rsi14"], name="RSI14", mode="lines",
                         line=dict(color="#17becf", width=1)), row=4, col=1)
fig.add_hline(y=70, line_dash="dot", line_color="red", row=4, col=1)
fig.add_hline(y=30, line_dash="dot", line_color="green", row=4, col=1)

fig.update_layout(height=1000, xaxis_rangeslider_visible=False,
                  margin=dict(l=20, r=20, t=40, b=20))
st.plotly_chart(fig, width="stretch")

# 辅助指标(最新值)
add_bias(df, 6)
add_wr(df, 14)
add_cci(df, 14)
add_atr(df, 14)
add_dmi(df, 14)
add_obv(df)
add_vwap(df, 20)
add_vr(df, 5)
st.subheader("辅助指标(最新值)")
last = df.iloc[-1]


def _fmt(v, suffix=""):
    return f"{v:.2f}{suffix}" if pd.notna(v) else "-"


aux = pd.DataFrame([
    {"指标": "BIAS6 乖离率%", "值": _fmt(last.get("bias6"))},
    {"指标": "WR14 威廉%", "值": _fmt(last.get("wr14"))},
    {"指标": "CCI14", "值": _fmt(last.get("cci14"))},
    {"指标": "ATR14 波幅", "值": _fmt(last.get("atr14"))},
    {"指标": "+DI14", "值": _fmt(last.get("+di14"))},
    {"指标": "-DI14", "值": _fmt(last.get("-di14"))},
    {"指标": "ADX14 趋势强度", "值": _fmt(last.get("adx14"))},
    {"指标": "量比5(日线版)", "值": _fmt(last.get("vr5"))},
    {"指标": "VWAP20", "值": _fmt(last.get("vwap20"))},
    {"指标": "OBV", "值": f"{last['obv']:.0f}" if pd.notna(last.get("obv")) else "-"},
])
st.dataframe(aux, hide_index=True, width="stretch")

# K线形态识别
from web.patterns import detect_patterns
st.subheader("🕯️ K线形态识别(最近3根)")
patterns = detect_patterns(df)
if patterns:
    for pat in patterns:
        st.markdown(f"**{pat['name']}** `{pat['signal']}` — {pat['desc']}")
else:
    st.info("近期无明显K线形态")

# 指标状态判断
from web.status import judge_status, signal_summary
st.subheader("🎯 指标状态判断")
status_rows = judge_status(df, info)
if status_rows:
    st.caption(f"总体:{signal_summary(status_rows)}")
    st.dataframe(pd.DataFrame(status_rows)[["指标", "值", "状态", "信号"]],
                 hide_index=True, width="stretch")
else:
    st.info("数据不足,无法判断")

# 技术指标解释
from web.indicators_doc import INDICATOR_DOCS
with st.expander("📚 技术指标说明", expanded=False):
    st.dataframe(pd.DataFrame(INDICATOR_DOCS), hide_index=True, width="stretch")
