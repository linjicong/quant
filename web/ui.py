"""UI 美化:全局样式注入 + 卡片辅助。"""
import streamlit as st

STYLE = """
<style>
/* Metric 卡片化 */
[data-testid="stMetric"] {
    background: #ffffff;
    border: 1px solid #e6e9ef;
    border-radius: 12px;
    padding: 14px 18px;
    box-shadow: 0 2px 8px rgba(15, 23, 42, 0.06);
    transition: box-shadow .2s ease;
}
[data-testid="stMetric"]:hover { box-shadow: 0 4px 14px rgba(15, 23, 42, 0.10); }
[data-testid="stMetricValue"] { font-size: 1.5rem; font-weight: 700; color: #0f172a; }
[data-testid="stMetricLabel"] {
    font-size: .76rem; color: #64748b; font-weight: 600;
    text-transform: uppercase; letter-spacing: .4px;
}
[data-testid="stMetricDelta"] { font-size: .85rem; }

/* 标题 */
h1 {
    border-bottom: 3px solid #2563eb;
    padding-bottom: 10px; color: #0f172a; font-weight: 700;
}
h2, h3 { color: #1e293b; font-weight: 600; }

/* 侧边栏 */
[data-testid="stSidebar"] { background: #f8fafc; }
[data-testid="stSidebar"] * { color: #1e293b; }

/* 按钮 */
.stButton > button, .stFormSubmitButton > button {
    border-radius: 8px; font-weight: 600;
}

/* 表格 */
.stDataFrame, .stTable {
    border-radius: 10px; overflow: hidden;
    border: 1px solid #e6e9ef;
}

/* Tab */
.stTabs [data-baseweb="tab"] { border-radius: 8px 8px 0 0; padding: 8px 16px; }

/* 主区域留白 */
.block-container { padding-top: 2.2rem; padding-bottom: 3rem; }

/* 分隔线 */
hr { border: none; border-top: 1px solid #e6e9ef; margin: 1.5rem 0; }

/* container 卡片 */
[data-testid="stVerticalBlockBorderWrapper"] {
    border-radius: 12px;
    box-shadow: 0 1px 4px rgba(15, 23, 42, 0.05);
}
</style>
"""


def inject_style():
    """在每个页面 set_page_config 之后调用,注入全局样式。"""
    st.markdown(STYLE, unsafe_allow_html=True)


def card(title=None):
    """带边框的卡片容器,可选标题。用法:
        with card("基本面"):
            st.metric(...)
    """
    c = st.container(border=True)
    if title:
        c.subheader(title)
    return c
