"""技术指标:MA / EMA / MACD / 布林带 / KDJ / RSI / BIAS / WR / CCI / OBV / VWAP / ATR / DMI。直接在 DataFrame 上加列。"""
import numpy as np
import pandas as pd


def add_ma(df, n=20):
    df[f"ma{n}"] = df["close"].rolling(n).mean()
    return df


def add_macd(df, fast=12, slow=26, signal=9):
    ema_fast = df["close"].ewm(span=fast, adjust=False).mean()
    ema_slow = df["close"].ewm(span=slow, adjust=False).mean()
    df["dif"] = ema_fast - ema_slow
    df["dea"] = df["dif"].ewm(span=signal, adjust=False).mean()
    df["macd_hist"] = (df["dif"] - df["dea"]) * 2
    return df


def add_boll(df, n=20, k=2):
    mid = df["close"].rolling(n).mean()
    std = df["close"].rolling(n).std()
    df["boll_mid"] = mid
    df["boll_upper"] = mid + k * std
    df["boll_lower"] = mid - k * std
    return df


def add_kdj(df, n=9, m1=3, m2=3):
    low_n = df["low"].rolling(n).min()
    high_n = df["high"].rolling(n).max()
    rsv = (df["close"] - low_n) / (high_n - low_n).replace(0, pd.NA) * 100
    df["k"] = rsv.ewm(alpha=1 / m1, adjust=False).mean()
    df["d"] = df["k"].ewm(alpha=1 / m2, adjust=False).mean()
    df["j"] = 3 * df["k"] - 2 * df["d"]
    return df


def add_rsi(df, n=14):
    delta = df["close"].diff()
    gain = delta.clip(lower=0).rolling(n).mean()
    loss = -delta.clip(upper=0).rolling(n).mean()
    rs = gain / loss.replace(0, pd.NA)
    df[f"rsi{n}"] = (100 - 100 / (1 + rs)).fillna(50)
    return df


def add_ema(df, n=12):
    """指数移动平均。"""
    df[f"ema{n}"] = df["close"].ewm(span=n, adjust=False).mean()
    return df


def add_bias(df, n=6):
    """乖离率 BIAS = (close - MA) / MA * 100。"""
    ma = df["close"].rolling(n).mean()
    df[f"bias{n}"] = (df["close"] - ma) / ma.replace(0, np.nan) * 100
    return df


def add_wr(df, n=14):
    """威廉指标 WR = (HH - C) / (HH - LL) * 100。"""
    hh = df["high"].rolling(n).max()
    ll = df["low"].rolling(n).min()
    df[f"wr{n}"] = (hh - df["close"]) / (hh - ll).replace(0, np.nan) * 100
    return df


def add_cci(df, n=14):
    """顺势指标 CCI = (TP - MA) / (0.015 * MD),TP=(H+L+C)/3。"""
    tp = (df["high"] + df["low"] + df["close"]) / 3
    ma = tp.rolling(n).mean()
    md = tp.rolling(n).apply(lambda x: (x - x.mean()).abs().mean(), raw=False)
    df[f"cci{n}"] = (tp - ma) / (0.015 * md.replace(0, np.nan))
    return df


def add_obv(df):
    """能量潮 OBV = 累积成交量(涨加跌减平不动)。"""
    direction = df["close"].diff().fillna(0).apply(lambda x: 1 if x > 0 else (-1 if x < 0 else 0))
    df["obv"] = (direction * df["volume"]).cumsum()
    return df


def add_vwap(df, n=20):
    """成交量加权均价 VWAP = Σ(TP*vol) / Σ(vol),TP=(H+L+C)/3。"""
    tp = (df["high"] + df["low"] + df["close"]) / 3
    vol = df["volume"].replace(0, np.nan)
    df[f"vwap{n}"] = (tp * vol).rolling(n).sum() / vol.rolling(n).sum()
    return df


def add_atr(df, n=14):
    """平均真实波幅 ATR = TR 的 N 日平均,TR=max(H-L,|H-PC|,|L-PC|)。"""
    pc = df["close"].shift(1)
    tr = pd.concat([(df["high"] - df["low"]),
                    (df["high"] - pc).abs(),
                    (df["low"] - pc).abs()], axis=1).max(axis=1)
    df[f"atr{n}"] = tr.rolling(n).mean()
    return df


def add_dmi(df, n=14):
    """趋向指标 DMI: +DI / -DI / ADX。"""
    up = df["high"].diff()
    down = -df["low"].diff()
    plus_dm = up.where((up > down) & (up > 0), 0).astype(float)
    minus_dm = down.where((down > up) & (down > 0), 0).astype(float)
    pc = df["close"].shift(1)
    tr = pd.concat([(df["high"] - df["low"]),
                    (df["high"] - pc).abs(),
                    (df["low"] - pc).abs()], axis=1).max(axis=1).astype(float)
    atr = tr.ewm(alpha=1 / n, adjust=False).mean().replace(0, np.nan)
    plus_di = 100 * plus_dm.ewm(alpha=1 / n, adjust=False).mean() / atr
    minus_di = 100 * minus_dm.ewm(alpha=1 / n, adjust=False).mean() / atr
    dx = (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan) * 100
    df[f"+di{n}"] = plus_di
    df[f"-di{n}"] = minus_di
    df[f"adx{n}"] = dx.ewm(alpha=1 / n, adjust=False, ignore_na=True).mean()
    return df


def add_vr(df, n=5):
    """量比(日线版)= 当日成交量 / 过去 N 日平均成交量。
    注意:非盘中量比(盘中为分时同时段对比),此为收盘相对量比。"""
    df[f"vr{n}"] = df["volume"] / df["volume"].rolling(n).mean().shift(1).replace(0, np.nan)
    return df
