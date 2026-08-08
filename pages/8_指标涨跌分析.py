"""指标涨跌关系分析:单因子 + 多因子。数据来自 indicator_features 表。"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from web.ui import inject_style, card
from web.analysis import (load_features, relation_corr, relation_quantile, significant_levels,
                          factor_corr_matrix, multifactor_regression, factor_score_quantile,
                          ic_weighted_score, select_representative, pca_transform,
                          random_forest_importance, INDICATORS)
from db import get_conn

st.set_page_config(page_title="指标涨跌分析", layout="wide")
inject_style()
st.title("📊 技术指标与涨跌关系分析")
st.caption("单因子 + 多因子分析。数据预计算存于 indicator_features 表,秒级加载。")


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
        pfxs = {"沪市": ("60", "68"), "深市": ("00", "30"), "北交所": ("92",)}[pool]
        like = " OR ".join([f"code LIKE '{p}%'" for p in pfxs])
        codes = [r[0] for r in conn.execute(f"SELECT code FROM stock_meta WHERE {like}").fetchall()]
    conn.close()
    return tuple(codes)


@st.cache_data(ttl=3600, show_spinner=False)
def run_analysis(codes, periods):
    return load_features(periods=list(periods), pool_codes=list(codes) if codes else None)


with st.sidebar:
    st.subheader("分析参数")
    pool = st.selectbox("股票池", ["采样500只", "沪市", "深市", "北交所", "全市场"])
    periods = st.multiselect("未来期限(日)", [1, 5, 10, 20], default=[5, 10, 20])
    run = st.button("开始分析", type="primary")
    st.caption("数据来自 indicator_features 表(跑 update_features.py 生成)")

conn = get_conn()
cnt = conn.execute("SELECT COUNT(*) FROM indicator_features").fetchone()[0]
conn.close()
if cnt == 0:
    st.warning("indicator_features 表为空,请先运行:`python update_features.py`")
    st.stop()

if run:
    if not periods:
        st.error("至少选一个期限")
        st.stop()
    codes = get_codes(pool)
    n = "全市场" if codes is None else f"{len(codes)} 只"
    with st.spinner(f"加载 {n} 特征数据..."):
        features = run_analysis(codes, tuple(periods))
    st.session_state["features"] = features
    st.session_state["periods"] = periods

features = st.session_state.get("features")
periods = st.session_state.get("periods", [5, 10, 20])
if features is None or features.empty:
    st.info(f"👈 已预计算 {cnt:,} 条特征。设置参数后点「开始分析」(从DB读取,秒级)")
    st.stop()

st.success(f"已加载 {len(features):,} 条样本 | 股票 {features['code'].nunique()} 只")

tab1, tab2 = st.tabs(["单因子分析", "多因子分析"])

with tab1:
    with card("① 相关性矩阵(指标 × 期限)"):
        corr = relation_corr(features, periods)
        if not corr.empty:
            st.dataframe(corr, width="stretch")
            st.caption("正数=指标值越大未来收益越高;负数=相反。|系数|≥0.05 有弱预测力,≥0.1 较强。")
        else:
            st.warning("样本不足")

    with card("② 分位统计(选指标+期限)"):
        c1, c2 = st.columns(2)
        with c1:
            ind_name = st.selectbox("指标", [n for _, n in INDICATORS], key="q_ind")
        with c2:
            per = st.selectbox("期限", periods, key="q_per")
        col = [c for c, n in INDICATORS if n == ind_name][0]
        q = relation_quantile(features, col, per)
        if not q.empty:
            ca, cb = st.columns([3, 2])
            with ca:
                st.dataframe(q, hide_index=True, width="stretch")
            with cb:
                fig = go.Figure(go.Bar(
                    x=q["档位"], y=q["平均收益%"], text=q["平均收益%"], textposition="outside",
                    marker_color=["#16a34a" if v > 0 else "#dc2626" for v in q["平均收益%"]],
                ))
                fig.update_layout(height=320, margin=dict(l=20, r=20, t=10, b=20), yaxis_title="平均收益%")
                st.plotly_chart(fig, width="stretch")
        else:
            st.warning("样本不足")

    with card("③ 显著档位(胜率偏离50%≥10%)"):
        sig = significant_levels(features, periods)
        if not sig.empty:
            st.dataframe(sig, hide_index=True, width="stretch")
            st.caption("胜率显著高=看涨信号;显著低=看跌信号。")
        else:
            st.info("无显著档位")

with tab2:
    with card("① 因子相关性矩阵(共线性检测)"):
        st.dataframe(factor_corr_matrix(features), width="stretch")
        st.caption("|r|>0.7 强共线性,回归系数可能不稳;接近0则因子独立。")

    with card("② 多因子 OLS 回归(标准化系数)"):
        per_reg = st.selectbox("期限", periods, key="reg_per")
        res = multifactor_regression(features, per_reg)
        if res:
            coefs = pd.DataFrame([{"因子": k, "标准化系数": v} for k, v in res["coefficients"].items()])
            coefs = coefs.sort_values("标准化系数", ascending=False).reset_index(drop=True)
            ca, cb = st.columns([3, 2])
            with ca:
                st.dataframe(coefs, hide_index=True, width="stretch")
            with cb:
                fig = go.Figure(go.Bar(
                    x=coefs["标准化系数"], y=coefs["因子"], orientation="h",
                    marker_color=["#dc2626" if v > 0 else "#16a34a" for v in coefs["标准化系数"]],
                    text=coefs["标准化系数"], textposition="outside",
                ))
                fig.update_layout(height=320, margin=dict(l=20, r=20, t=10, b=20),
                                  yaxis=dict(autorange="reversed"), xaxis_title="标准化系数")
                st.plotly_chart(fig, width="stretch")
            m1, m2 = st.columns(2)
            m1.metric("R²(组合解释力)", f"{res['r2']:.4f}")
            m2.metric("样本数", f"{res['n']:,}")
            st.caption("标准化系数:绝对值越大独立贡献越大(正=正向预测,负=反向)。R²越接近1组合解释力越强(一般<0.05偏弱)。")

    with card("③ 多因子打分分位(等权 vs IC加权)"):
        per_sc = st.selectbox("期限", periods, key="sc_per")
        ca, cb = st.columns(2)
        with ca:
            st.subheader("等权打分")
            q1, sub1 = factor_score_quantile(features, per_sc)
            if not q1.empty:
                st.dataframe(q1, hide_index=True, width="stretch")
                ic1 = round(float(sub1["score"].corr(sub1[f"ret{per_sc}"])), 4)
                st.caption(f"组合 IC: {ic1}")
            else:
                st.warning("样本不足")
        with cb:
            st.subheader("IC 加权打分")
            q2, ic2, weights = ic_weighted_score(features, per_sc)
            if not q2.empty:
                st.dataframe(q2, hide_index=True, width="stretch")
                st.caption(f"组合 IC: {ic2}")
            else:
                st.warning("样本不足")
        st.caption("组合 IC 应高于单因子 IC;高分位胜率/收益显著高于低分位则组合有效。IC加权用各因子单IC作权重(符号+幅度)。")

    with card("④ 去共线(按IC选代表)"):
        per_dr = st.selectbox("期限", periods, key="dr_per")
        reps, removed, ic = select_representative(features, per_dr)
        c1, c2 = st.columns(2)
        with c1:
            st.caption(f"代表因子({len(reps)})")
            st.write([n for c, n in INDICATORS if c in reps])
        with c2:
            st.caption(f"剔除({len(removed)},共线性>0.7)")
            st.write([n for c, n in INDICATORS if c in removed])
        ic_df = pd.DataFrame([{"因子": n, "|IC|": round(ic.get(c, 0), 4)}
                              for c, n in INDICATORS]).sort_values("|IC|", ascending=False)
        st.dataframe(ic_df, hide_index=True, width="stretch")
        st.caption("共线因子组保留|IC|最大的,剔除冗余。去共线后回归系数更稳,组合更简洁。")

    with card("⑤ PCA 降维"):
        n_comp = st.slider("主成分数", 2, min(8, len(INDICATORS)), 5, key="pca_n")
        transformed, var, comps = pca_transform(features, n_comp)
        if var is not None:
            c1, c2 = st.columns([1, 3])
            with c1:
                st.metric("累计方差解释", f"{sum(var) * 100:.1f}%")
                st.caption("各PC:" + ", ".join(f"{v * 100:.1f}%" for v in var))
            with c2:
                cols = [c for c, _ in INDICATORS]
                loadings = pd.DataFrame(comps, columns=cols,
                                        index=[f"PC{i + 1}" for i in range(len(var))]).round(3)
                st.dataframe(loadings, width="stretch")
            st.caption("载荷绝对值大的因子是该主成分的主要驱动;前几PC累计>70%可代表大部分信息。")

    with card("⑥ 随机森林(非线性)"):
        per_rf = st.selectbox("期限", periods, key="rf_per")
        with st.spinner("训练随机森林(采样20万,约30-60秒)..."):
            res = random_forest_importance(features, per_rf)
        if res:
            imp = pd.DataFrame([{"因子": k, "重要性": v} for k, v in res["importance"].items()]
                               ).sort_values("重要性", ascending=False).reset_index(drop=True)
            ca, cb = st.columns([3, 2])
            with ca:
                st.dataframe(imp, hide_index=True, width="stretch")
            with cb:
                fig = go.Figure(go.Bar(
                    x=imp["重要性"], y=imp["因子"], orientation="h",
                    marker_color="#7c3aed",
                    text=imp["重要性"], textposition="outside",
                ))
                fig.update_layout(height=320, margin=dict(l=20, r=20, t=10, b=20),
                                  yaxis=dict(autorange="reversed"), xaxis_title="重要性")
                st.plotly_chart(fig, width="stretch")
            m1, m2 = st.columns(2)
            m1.metric("样本外 R²", f"{res['r2']:.4f}")
            m2.metric("训练样本", f"{res['n']:,}")
            st.caption("R² > OLS回归R² 则非线性有增量价值;特征重要性反映非线性贡献(可能揭示交互效应)。")
