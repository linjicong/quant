"""多因子选股回测:IC加权打分选股,扣成本/滑点,对比沪深300。"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from web.ui import inject_style, card
from web.backtest import backtest, load_benchmark, benchmark_stats, DEFAULT_COST_BPS
from web.analysis import load_features
from db import get_conn

st.set_page_config(page_title="多因子回测", layout="wide")
inject_style()
st.title("💰 多因子选股回测")
st.caption("IC加权打分选股,定期调仓,扣除佣金/印花税/滑点,对比沪深300基准。")


@st.cache_data(ttl=3600, show_spinner=False)
def get_codes(pool):
    conn = get_conn()
    if pool.startswith("采样"):
        codes = [r[0] for r in conn.execute(
            "SELECT code FROM stock_meta ORDER BY code LIMIT 500").fetchall()]
    elif pool == "全市场":
        conn.close()
        return None
    else:
        pfxs = {"沪市": ("60", "68"), "深市": ("00", "30")}[pool]
        like = " OR ".join([f"code LIKE '{p}%'" for p in pfxs])
        codes = [r[0] for r in conn.execute(f"SELECT code FROM stock_meta WHERE {like}").fetchall()]
    conn.close()
    return tuple(codes)


conn = get_conn()
cnt = conn.execute("SELECT COUNT(*) FROM indicator_features").fetchone()[0]
conn.close()
if cnt == 0:
    st.warning("indicator_features 表为空,请先跑 update_features.py")
    st.stop()

with st.sidebar:
    st.subheader("回测参数")
    period = st.selectbox("持有期限(日)", [5, 10, 20], index=1)
    top_n = st.slider("选股数量", 10, 200, 50, 10)
    hold_days = st.selectbox("调仓间隔(日)", [5, 10, 20], index=1)
    cost_bps = st.number_input("单边成本(基点)", value=DEFAULT_COST_BPS, step=5,
                               help="佣金0.025%+印花税0.05%(卖)+滑点,默认15bp=0.15%")
    quantile = st.selectbox("选股方向", ["高(多头)", "低(空头)"])
    pool = st.selectbox("股票池", ["采样500只", "沪市", "深市", "全市场"])
    run = st.button("开始回测", type="primary")

if run:
    codes = get_codes(pool)
    n = "全市场" if codes is None else f"{len(codes)}只"
    with st.spinner(f"加载 {n} 特征 + 回测..."):
        features = load_features(periods=[period], pool_codes=list(codes) if codes else None)
        q = "高" if quantile.startswith("高") else "低"
        nav_df, stats = backtest(features, period=period, top_n=top_n,
                                 hold_days=hold_days, cost_bps=cost_bps, quantile=q)
        bench = pd.DataFrame()
        bstats = {}
        if not nav_df.empty:
            bench = load_benchmark(nav_df["trade_date"].min(), nav_df["trade_date"].max(), "000300")
            bstats = benchmark_stats(bench, hold_days)
    st.session_state.update(nav_df=nav_df, stats=stats, bench=bench, bstats=bstats)

nav_df = st.session_state.get("nav_df")
if nav_df is None or nav_df.empty:
    st.info(f"👈 已预计算 {cnt:,} 条特征。设置参数点「开始回测」")
    st.stop()

with card("📈 净值曲线(策略 vs 沪深300)"):
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=nav_df["trade_date"], y=nav_df["nav"], name="多因子策略",
                             mode="lines", line=dict(color="#2563eb", width=2)))
    bench = st.session_state.get("bench")
    if bench is not None and not bench.empty:
        fig.add_trace(go.Scatter(x=bench["trade_date"], y=bench["nav"], name="沪深300",
                                 mode="lines", line=dict(color="#94a3b8", width=1)))
    fig.update_layout(height=450, margin=dict(l=20, r=20, t=10, b=20), yaxis_title="净值(起始=1)")
    st.plotly_chart(fig, width="stretch")

stats = st.session_state.get("stats", {})
bstats = st.session_state.get("bstats", {})
with card("📊 统计对比"):
    rows = []
    for k in ["总收益", "年化收益", "最大回撤", "年化波动", "夏普", "调仓胜率", "调仓次数", "平均换手", "成本损耗"]:
        rows.append({"指标": k, "多因子策略": stats.get(k, "-"), "沪深300": bstats.get(k, "-")})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    try:
        strat_ret = float(stats["年化收益"].rstrip("%")) / 100
        bench_ret = float(bstats["年化收益"].rstrip("%")) / 100
        st.caption(f"年化超额收益: **{ (strat_ret - bench_ret) * 100:+.2f}%**")
    except (ValueError, KeyError):
        pass

with card("📋 调仓明细(近10次)"):
    st.dataframe(nav_df.tail(10), hide_index=True, width="stretch")
