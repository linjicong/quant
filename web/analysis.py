"""技术指标与未来涨跌关系分析。
特征=技术指标值,标签=未来N日收益率。分析相关性、分位统计、胜率、显著档位、多因子。"""
import numpy as np
import pandas as pd
from db import get_conn
from config import ADJUST
from web.indicators import (add_rsi, add_bias, add_wr, add_cci, add_dmi, add_atr,
                            add_macd, add_kdj)

# 分析的指标(列名 -> 展示名),均为 web/indicators 计算的列
INDICATORS = [
    ("rsi14", "RSI14"),
    ("k", "KDJ-K"),
    ("macd_hist", "MACD柱"),
    ("bias6", "BIAS6"),
    ("wr14", "WR14"),
    ("cci14", "CCI14"),
    ("adx14", "ADX14"),
    ("atr14", "ATR14"),
    ("turnover", "换手率"),
    ("vol_z20", "量Z20"),
    ("amount_ratio5", "额比5"),
    ("turnover_ratio5", "换手比5"),
    ("vol_ratio5", "量比5"),
]


def _compute_indicators(df):
    """在 df 上计算所有分析指标(原地加列)。"""
    add_rsi(df, 14)
    add_kdj(df)
    add_macd(df)
    add_bias(df, 6)
    add_wr(df, 14)
    add_cci(df, 14)
    add_dmi(df, 14)
    add_atr(df, 14)
    # 量能因子(turnover/amount/volume 已在 df 中)
    df["vol_z20"] = (df["volume"] - df["volume"].rolling(20).mean()) / (df["volume"].rolling(20).std() + 1e-9)
    df["amount_ratio5"] = df["amount"] / df["amount"].rolling(5).mean()
    df["turnover_ratio5"] = df["turnover"] / (df["turnover"].rolling(5).mean() + 1e-9)
    df["vol_ratio5"] = df["volume"] / df["volume"].rolling(5).mean().shift(1).replace(0, np.nan)


def compute_features(codes, periods=(1, 5, 10, 20), lookback=500, adjust=ADJUST):
    """计算各股票的指标值 + 未来N日收益,返回宽表:
    code, trade_date, rsi14, k, macd_hist, ..., ret1, ret5, ret10, ret20。"""
    conn = get_conn()
    frames = []
    for code in codes:
        df = conn.execute("""
            SELECT code, trade_date, open, high, low, close, volume, amount, turnover
            FROM daily_quote WHERE adjust=? AND code=?
            ORDER BY trade_date DESC LIMIT ?
        """, [adjust, code, lookback]).fetchdf()
        if len(df) < 60:
            continue
        df = df.sort_values("trade_date").reset_index(drop=True)
        _compute_indicators(df)
        for p in periods:
            df[f"ret{p}"] = df["close"].shift(-p) / df["close"] - 1
        keep = ["code", "trade_date"] + [c for c, _ in INDICATORS] + [f"ret{p}" for p in periods]
        frames.append(df[keep])
    conn.close()
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def load_features(periods=(1, 5, 10, 20), pool_codes=None):
    """从 indicator_features 表读取特征(需先跑 update_features.py 生成)。
    pool_codes: 可选代码列表筛选;None=全表。"""
    conn = get_conn()
    cols = ["code", "trade_date"] + [c for c, _ in INDICATORS] + [f"ret{p}" for p in periods]
    sql = f"SELECT {','.join(cols)} FROM indicator_features"
    if pool_codes:
        conn.register("_codes", pd.DataFrame({"code": list(pool_codes)}))
        sql += " WHERE code IN (SELECT code FROM _codes)"
    df = conn.execute(sql).fetchdf()
    conn.close()
    return df


def relation_corr(features, periods):
    """指标 × 期限 相关系数矩阵。返回 DataFrame(行=指标,列=期限)。"""
    if features.empty:
        return pd.DataFrame()
    rows = []
    for col, name in INDICATORS:
        if col not in features.columns:
            continue
        row = {"指标": name}
        for p in periods:
            rc = f"ret{p}"
            if rc not in features.columns:
                continue
            sub = features[[col, rc]].dropna()
            row[f"{p}日"] = round(sub[col].corr(sub[rc]), 4) if len(sub) > 30 else None
        rows.append(row)
    return pd.DataFrame(rows).set_index("指标") if rows else pd.DataFrame()


def relation_quantile(features, col, period):
    """指定指标+期限的分位统计(5档)。返回 DataFrame。"""
    rc = f"ret{period}"
    if features.empty or col not in features.columns or rc not in features.columns:
        return pd.DataFrame()
    g = features[[col, rc]].dropna()
    if len(g) < 50:
        return pd.DataFrame()
    g = g.copy()
    try:
        g["档位"] = pd.qcut(g[col], 5, labels=["极低", "偏低", "中", "偏高", "极高"], duplicates="drop")
    except ValueError:
        return pd.DataFrame()
    rows = []
    for q, sub in g.groupby("档位", observed=True):
        rows.append({
            "档位": q,
            "样本数": len(sub),
            "平均收益%": round(sub[rc].mean() * 100, 3),
            "中位收益%": round(sub[rc].median() * 100, 3),
            "胜率%": round((sub[rc] > 0).mean() * 100, 1),
        })
    return pd.DataFrame(rows)


def significant_levels(features, periods, min_count=100, min_dev=10):
    """找出胜率偏离 50% ≥ min_dev 且样本足的档位(策略线索)。"""
    if features.empty:
        return pd.DataFrame()
    rows = []
    for col, name in INDICATORS:
        if col not in features.columns:
            continue
        for p in periods:
            rc = f"ret{p}"
            if rc not in features.columns:
                continue
            g = features[[col, rc]].dropna()
            if len(g) < min_count * 5:
                continue
            g = g.copy()
            try:
                g["档位"] = pd.qcut(g[col], 5, labels=["极低", "偏低", "中", "偏高", "极高"], duplicates="drop")
            except ValueError:
                continue
            for q, sub in g.groupby("档位", observed=True):
                if len(sub) < min_count:
                    continue
                wr = (sub[rc] > 0).mean() * 100
                if abs(wr - 50) >= min_dev:
                    rows.append({
                        "指标": name, "期限": f"{p}日", "档位": q,
                        "样本数": len(sub),
                        "平均收益%": round(sub[rc].mean() * 100, 3),
                        "胜率%": round(wr, 1),
                    })
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).sort_values("胜率%", ascending=False).reset_index(drop=True)


def factor_corr_matrix(features):
    """因子间相关性矩阵(检测共线性)。"""
    cols = [c for c, _ in INDICATORS]
    if features.empty:
        return pd.DataFrame()
    return features[cols].corr().round(3)


def multifactor_regression(features, period):
    """多因子 OLS 回归:8因子 -> 未来N日收益(标准化后回归,比较系数)。
    返回 dict: coefficients{因子:系数}, r2, n。"""
    rc = f"ret{period}"
    cols = [c for c, _ in INDICATORS]
    if features.empty or rc not in features.columns:
        return None
    sub = features[cols + [rc]].dropna()
    if len(sub) < 100:
        return None
    X = sub[cols].values.astype(float)
    y = sub[rc].values.astype(float)
    Xs = (X - X.mean(axis=0)) / (X.std(axis=0) + 1e-9)
    ys = (y - y.mean()) / (y.std() + 1e-9)
    X1 = np.column_stack([np.ones(len(Xs)), Xs])
    beta = np.linalg.lstsq(X1, ys, rcond=None)[0]
    y_pred = X1 @ beta
    ss_res = float(((ys - y_pred) ** 2).sum())
    ss_tot = float(((ys - ys.mean()) ** 2).sum())
    r2 = 1 - ss_res / (ss_tot + 1e-9)
    coefs = {INDICATORS[i][1]: round(float(beta[i + 1]), 4) for i in range(len(cols))}
    return {"coefficients": coefs, "r2": round(r2, 4), "n": len(sub)}


def factor_score_quantile(features, period, weights=None):
    """多因子打分(各因子标准化后等权或加权求和),分5档统计未来收益/胜率。
    返回 (quantile_df, sub[["score", rc]])。"""
    rc = f"ret{period}"
    cols = [c for c, _ in INDICATORS]
    if features.empty or rc not in features.columns:
        return pd.DataFrame(), pd.DataFrame()
    sub = features[["code", "trade_date"] + cols + [rc]].dropna().copy()
    if len(sub) < 100:
        return pd.DataFrame(), pd.DataFrame()
    z_cols = []
    for c in cols:
        z = c + "_z"
        sub[z] = (sub[c] - sub[c].mean()) / (sub[c].std() + 1e-9)
        z_cols.append(z)
    if weights is None:
        sub["score"] = sub[z_cols].sum(axis=1)
    else:
        sub["score"] = sum(sub[z] * weights.get(c, 0) for z, c in zip(z_cols, cols))
    try:
        sub["档位"] = pd.qcut(sub["score"], 5, labels=["极低", "偏低", "中", "偏高", "极高"], duplicates="drop")
    except ValueError:
        return pd.DataFrame(), pd.DataFrame()
    rows = []
    for q, g in sub.groupby("档位", observed=True):
        rows.append({
            "档位": q, "样本数": len(g),
            "平均收益%": round(g[rc].mean() * 100, 3),
            "中位收益%": round(g[rc].median() * 100, 3),
            "胜率%": round((g[rc] > 0).mean() * 100, 1),
        })
    return pd.DataFrame(rows), sub[["score", rc]]


def ic_weighted_score(features, period):
    """按单因子 IC 加权(符号+幅度)打分。返回 (quantile_df, combined_ic, weights)。"""
    rc = f"ret{period}"
    cols = [c for c, _ in INDICATORS]
    weights = {}
    for c in cols:
        s = features[[c, rc]].dropna()
        if len(s) > 30:
            weights[c] = float(s[c].corr(s[rc]))
    q_df, sub = factor_score_quantile(features, period, weights=weights)
    combined_ic = round(float(sub["score"].corr(sub[rc])), 4) if not sub.empty else None
    return q_df, combined_ic, weights


def select_representative(features, period, threshold=0.7):
    """按 IC 选代表:共线性 |r|>threshold 的因子组,每组保留 |IC| 最大的。
    返回 (代表因子列名列表, 剔除列表, 各因子IC dict)。"""
    rc = f"ret{period}"
    cols = [c for c, _ in INDICATORS]
    if features.empty or rc not in features.columns:
        return cols, [], {}
    sub = features[cols + [rc]].dropna()
    if len(sub) < 100:
        return cols, [], {}
    corr = sub[cols].corr().abs()
    ic = {c: abs(float(sub[c].corr(sub[rc]))) for c in cols}
    removed = set()
    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            c1, c2 = cols[i], cols[j]
            if c1 in removed or c2 in removed:
                continue
            if corr.loc[c1, c2] > threshold:
                loser = c2 if ic[c1] >= ic[c2] else c1
                removed.add(loser)
    reps = [c for c in cols if c not in removed]
    return reps, sorted(removed), ic


def pca_transform(features, n_components=5):
    """PCA 降维(标准化后 SVD)。返回 (transformed_array, explained_var_ratio, components)。"""
    cols = [c for c, _ in INDICATORS]
    if features.empty:
        return None, None, None
    sub = features[cols].dropna()
    if len(sub) < 100:
        return None, None, None
    X = sub.values.astype(float)
    Xs = (X - X.mean(axis=0)) / (X.std(axis=0) + 1e-9)
    U, S, Vt = np.linalg.svd(Xs, full_matrices=False)
    k = min(n_components, len(S))
    components = Vt[:k]
    transformed = U[:, :k] * S[:k]
    var_explained = (S[:k] ** 2) / float((S ** 2).sum())
    return transformed, var_explained, components


def random_forest_importance(features, period, n_estimators=50, max_depth=8, sample=200000):
    """随机森林回归:因子 -> 未来收益。返回特征重要性 + 样本外 R²(采样加速)。"""
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.model_selection import train_test_split
    rc = f"ret{period}"
    cols = [c for c, _ in INDICATORS]
    if features.empty or rc not in features.columns:
        return None
    sub = features[cols + [rc]].dropna()
    if len(sub) < 1000:
        return None
    if len(sub) > sample:
        sub = sub.sample(n=sample, random_state=42)
    X = sub[cols].values
    y = sub[rc].values
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.3, random_state=42)
    rf = RandomForestRegressor(n_estimators=n_estimators, max_depth=max_depth,
                               n_jobs=-1, random_state=42)
    rf.fit(X_train, y_train)
    y_pred = rf.predict(X_test)
    ss_res = float(((y_test - y_pred) ** 2).sum())
    ss_tot = float(((y_test - y_test.mean()) ** 2).sum())
    r2 = 1 - ss_res / (ss_tot + 1e-9)
    importance = {INDICATORS[i][1]: round(float(rf.feature_importances_[i]), 4) for i in range(len(cols))}
    return {"importance": importance, "r2": round(float(r2), 4), "n": len(sub)}
