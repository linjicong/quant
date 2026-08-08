"""虚拟账户:持仓盈亏 + 交易记录 + 录入。"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import streamlit as st
import pandas as pd
from datetime import date
from db import get_conn, add_trade, get_trades
from web.portfolio_db import calc_holdings, latest_prices, calc_nav_history

st.set_page_config(page_title="虚拟账户", layout="wide")
from web.ui import inject_style, card
inject_style()
st.title("💰 虚拟账户")

INIT_CASH = 100000.0

conn = get_conn()
trades = get_trades(conn)
conn.close()

st.subheader("当前持仓")
if trades.empty:
    st.info("暂无交易记录,请在下方「新增交易」录入(或点「初始化示例」)")
else:
    codes = trades["code"].unique().tolist()
    prices = latest_prices(codes)
    h = calc_holdings(trades, prices)
    if not h.empty:
        buy_cost = trades[trades["direction"] == "buy"].apply(
            lambda r: r["qty"] * r["price"] + r["fee"], axis=1).sum()
        sell_cash = trades[trades["direction"] == "sell"].apply(
            lambda r: r["qty"] * r["price"] - r["fee"], axis=1).sum()
        cash = INIT_CASH - buy_cost + sell_cash
        total_mv = (h["latest"].fillna(0) * h["qty"]).sum()
        net = cash + total_mv
        total_pnl = net - INIT_CASH
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("账户净值", f"{net:,.0f}")
        m2.metric("现金", f"{cash:,.0f}")
        m3.metric("持仓市值", f"{total_mv:,.0f}")
        m4.metric("总盈亏", f"{total_pnl:+,.0f}", f"{total_pnl / INIT_CASH * 100:+.2f}%")
        st.dataframe(h, width="stretch", hide_index=True)
    else:
        st.info("无持仓(已全部卖出)")

# 收益曲线
nav_df = calc_nav_history(trades)
if not nav_df.empty:
    st.divider()
    st.subheader("📈 收益曲线")
    from web.charts import line_chart
    st.plotly_chart(line_chart(nav_df, "trade_date", "nav", "账户净值"), width="stretch")
    start_nav = nav_df["nav"].iloc[0]
    last_nav = nav_df["nav"].iloc[-1]
    max_dd = ((nav_df["nav"].cummax() - nav_df["nav"]) / nav_df["nav"].cummax() * 100).max()
    cm1, cm2, cm3, cm4 = st.columns(4)
    cm1.metric("起始净值", f"{start_nav:,.0f}")
    cm2.metric("最新净值", f"{last_nav:,.0f}", f"{(last_nav / start_nav - 1) * 100:+.2f}%")
    cm3.metric("最大回撤", f"-{max_dd:.2f}%")
    cm4.metric("累计盈亏", f"{last_nav - start_nav:+,.0f}")

st.divider()
st.subheader("交易记录")
if not trades.empty:
    st.dataframe(trades, width="stretch", hide_index=True)

st.divider()
st.subheader("新增交易")
with st.form("add_trade"):
    c1, c2, c3 = st.columns(3)
    with c1:
        t_date = st.date_input("日期", value=date.today())
        t_code = st.text_input("代码")
    with c2:
        t_name = st.text_input("名称")
        t_dir = st.selectbox("方向", ["buy", "sell"])
    with c3:
        t_price = st.number_input("价格", min_value=0.0, format="%.3f")
        t_qty = st.number_input("数量", min_value=0, step=100)
    t_fee = st.number_input("手续费", min_value=0.0, format="%.2f", value=5.0)
    t_stop = st.number_input("止损位", min_value=0.0, format="%.3f", value=0.0,
                             help="0 表示不设止损")
    t_note = st.text_input("备注")
    if st.form_submit_button("提交"):
        if t_code.strip() and t_qty > 0:
            conn = get_conn()
            add_trade(conn, t_date, t_code.strip(), t_name.strip(), t_dir,
                      t_price, int(t_qty), t_fee,
                      t_stop if t_stop > 0 else None, t_note)
            conn.close()
            st.success("已添加")
            st.rerun()
        else:
            st.error("请填代码与数量")

st.divider()
st.subheader("初始化示例数据")
st.caption("录入 2026-08-02 虚拟买入:长江电力 600900(29.09×300)、招商银行 600036(39.62×200)")
if st.button("初始化示例交易"):
    conn = get_conn()
    add_trade(conn, "2026-08-02", "600900", "长江电力", "buy", 29.09, 300, 5, "虚拟建仓,7/31收盘价")
    add_trade(conn, "2026-08-02", "600036", "招商银行", "buy", 39.62, 200, 5, "虚拟建仓,7/31收盘价")
    conn.close()
    st.success("已录入 2 笔")
    st.rerun()
