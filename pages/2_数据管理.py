"""数据管理:触发更新 + 日志 + 统计 + 导出CSV。"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import streamlit as st
import pandas as pd
from db import get_conn
from config import LOG_DIR, ADJUST
from update_daily import update as update_stocks
from update_index import update as update_indices
from update_meta import update as update_meta_fn
from trade_calendar import update_calendar

st.set_page_config(page_title="数据管理", layout="wide")
from web.ui import inject_style, card
inject_style()
st.title("⚙️ 数据管理")

st.subheader("一键更新")
c1, c2, c3, c4 = st.columns(4)
with c1:
    if st.button("交易日历"):
        with st.spinner("更新中..."):
            n = update_calendar()
        st.success(f"完成:{n} 个交易日")
with c2:
    if st.button("股票元数据"):
        with st.spinner("更新中..."):
            update_meta_fn()
        st.success("完成")
with c3:
    if st.button("指数日线"):
        with st.spinner("更新中..."):
            update_indices()
        st.success("完成")
with c4:
    if st.button("全市场日线", help="并发3线程,首次全量约40-90分钟,日常增量数分钟,建议盘后跑"):
        with st.spinner("更新中(可能数分钟)..."):
            update_stocks()
        st.success("完成")

st.divider()
st.subheader("指定股票更新")
codes_input = st.text_input("代码(逗号分隔)", placeholder="600519,000001")
if st.button("更新指定") and codes_input.strip():
    codes = [c.strip() for c in codes_input.split(",") if c.strip()]
    with st.spinner(f"更新 {len(codes)} 只..."):
        update_stocks(codes=codes, skip_nontrade=False)
    st.success("完成")

st.divider()
st.subheader("数据统计")
conn = get_conn()
stats = []
for tbl, label in [("daily_quote", "股票日线"), ("index_daily", "指数日线"),
                   ("stock_meta", "股票元数据"), ("trade_calendar", "交易日历"),
                   ("trades", "虚拟交易")]:
    try:
        n = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
        stats.append({"表": label, "行数": n})
    except Exception:
        stats.append({"表": label, "行数": 0})
st.dataframe(pd.DataFrame(stats), width="stretch", hide_index=True)
for tbl, label in [("daily_quote", "股票最新"), ("index_daily", "指数最新")]:
    r = conn.execute(f"SELECT MAX(trade_date) FROM {tbl}").fetchone()
    st.write(f"{label}交易日:**{r[0]}**")
conn.close()

st.divider()
st.subheader("导出CSV")
exp_code = st.text_input("导出代码", placeholder="600519", key="exp")
if st.button("导出") and exp_code.strip():
    conn = get_conn()
    df = conn.execute("""
        SELECT trade_date, open, high, low, close, volume, amount, turnover, source
        FROM daily_quote WHERE code = ? AND adjust = ? ORDER BY trade_date
    """, [exp_code.strip(), ADJUST]).fetchdf()
    conn.close()
    if not df.empty:
        st.dataframe(df.tail(50), width="stretch", hide_index=True)
        st.download_button(
            "下载CSV", df.to_csv(index=False).encode("utf-8-sig"),
            file_name=f"{exp_code.strip()}_{ADJUST}.csv")
    else:
        st.warning("无数据")

st.divider()
st.subheader("更新日志(最近50行)")
log_file = LOG_DIR / "quant.log"
if log_file.exists():
    lines = log_file.read_text(encoding="utf-8").splitlines()[-50:]
    st.code("\n".join(lines) if lines else "(空)")
else:
    st.info("暂无日志")
