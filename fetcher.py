"""双源日线拉取:akshare 主、tushare 备。含重试、指数、元数据。"""
import sys
import os
import time
from functools import wraps
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import akshare as ak
import requests
import pandas as pd
from config import TUSHARE_TOKEN, ADJUST, MAX_RETRIES, RETRY_BACKOFF
from logger import get_logger

log = get_logger(__name__)
_ts_pro = None


def retry(func):
    """指数退避重试装饰器。全部失败返回 None。"""
    @wraps(func)
    def wrapper(*args, **kwargs):
        last_err = None
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                return func(*args, **kwargs)
            except Exception as e:
                last_err = e
                wait = RETRY_BACKOFF ** attempt
                log.warning(f"{func.__name__} 第{attempt}/{MAX_RETRIES}次失败: {e}; {wait:.1f}s 后重试")
                time.sleep(wait)
        log.error(f"{func.__name__} {MAX_RETRIES}次均失败: {last_err}")
        return None
    return wrapper


def _tushare_pro():
    global _ts_pro
    if _ts_pro is None and TUSHARE_TOKEN:
        import tushare as ts
        ts.set_token(TUSHARE_TOKEN)  # 供 pro_bar 复权接口使用
        _ts_pro = ts.pro_api()
    return _ts_pro


def _ts_suffix(code):
    if code.startswith(("0", "3")):
        return ".SZ"
    if code.startswith(("4", "8")) or code.startswith("92"):
        return ".BJ"
    return ".SH"


def _ak_symbol(code):
    """code -> 新浪接口的市场前缀(sh/sz/bj)。新浪源已支持北交所(bj)。"""
    if code.startswith(("4", "8")) or code.startswith("92"):
        return "bj" + code
    if code.startswith(("6", "9")):
        return "sh" + code
    return "sz" + code


def _normalize_stock(df, code, adjust, source):
    df = df.rename(columns={"vol": "volume", "turnover_rate": "turnover"})
    if "turnover" not in df.columns:
        df["turnover"] = None
    df["trade_date"] = pd.to_datetime(df["trade_date"]).dt.strftime("%Y-%m-%d")
    df["code"] = code
    df["adjust"] = adjust
    df["source"] = source
    return df[["code", "trade_date", "open", "high", "low", "close",
               "volume", "amount", "turnover", "adjust", "source"]]


@retry
def _fetch_akshare_sina(code, start, end, adjust):
    """新浪源日线(主源,稳定快)。单位换算:volume 股->手(÷100),turnover 小数->%(×100)。"""
    adj_arg = "" if adjust == "none" else adjust
    df = ak.stock_zh_a_daily(symbol=_ak_symbol(code),
                             start_date=start, end_date=end, adjust=adj_arg)
    if df is None or df.empty:
        return None
    df = df.rename(columns={"date": "trade_date"})
    df["volume"] = pd.to_numeric(df["volume"], errors="coerce") / 100.0  # 股 -> 手
    if "turnover" in df.columns:
        df["turnover"] = pd.to_numeric(df["turnover"], errors="coerce") * 100.0  # 小数 -> %
    else:
        df["turnover"] = None
    df["trade_date"] = pd.to_datetime(df["trade_date"]).dt.strftime("%Y-%m-%d")
    df["code"] = code
    df["adjust"] = adjust
    df["source"] = "akshare"
    return df[["code", "trade_date", "open", "high", "low", "close",
               "volume", "amount", "turnover", "adjust", "source"]]


@retry
def _fetch_akshare_eastmoney(code, start, end, adjust):
    """东财源日线(回退,接口偶发不可用)。"""
    df = ak.stock_zh_a_hist(symbol=code, period="daily",
                            start_date=start, end_date=end, adjust=adjust)
    if df is None or df.empty:
        return None
    df = df.rename(columns={
        "日期": "trade_date", "开盘": "open", "收盘": "close",
        "最高": "high", "最低": "low", "成交量": "volume",
        "成交额": "amount", "换手率": "turnover",
    })
    return _normalize_stock(df, code, adjust, "akshare")


@retry
def _fetch_tushare_raw(code, start, end, adjust):
    pro = _tushare_pro()
    if pro is None:
        return None
    import tushare as ts
    ts_code = code + _ts_suffix(code)
    actual_adjust = adjust
    if adjust == "none":
        df = pro.daily(ts_code=ts_code, start_date=start, end_date=end)
    else:
        adj = "qfq" if adjust == "qfq" else "hfq"
        try:
            df = ts.pro_bar(ts_code=ts_code, adj=adj, start_date=start, end_date=end)
        except Exception as e:
            # 复权需调 adj_factor 接口(限频 1次/小时且偶发其他错误),失败时降级不复权
            log.warning(f"tushare复权失败,降级不复权: {code} ({e})")
            actual_adjust = "none"
            df = pro.daily(ts_code=ts_code, start_date=start, end_date=end)
    if df is None or df.empty:
        return None
    if "amount" in df.columns:
        df["amount"] = df["amount"].astype(float) * 1000  # 千元 -> 元
    return _normalize_stock(df, code, actual_adjust, "tushare")


def fetch_akshare(code, start, end, adjust=ADJUST):
    """akshare 多源:新浪(主,覆盖沪/深/创业/科创/北交)-> 东财(回退)。"""
    df = _fetch_akshare_sina(code, start, end, adjust)
    if df is not None and not df.empty:
        return df
    df = _fetch_akshare_eastmoney(code, start, end, adjust)
    return df if df is not None else pd.DataFrame()


def fetch_tushare(code, start, end, adjust=ADJUST):
    df = _fetch_tushare_raw(code, start, end, adjust)
    return df if df is not None else pd.DataFrame()


def fetch(code, start, end, adjust=ADJUST):
    """主源拉取,失败回退备源。返回 (df, source);无数据返回 (空df, None)。
    新浪源覆盖全市场(含北交所);东财偶发不可用;tushare 复权限频时降级不复权。"""
    df = fetch_akshare(code, start, end, adjust)
    if not df.empty:
        return df, "akshare"
    if TUSHARE_TOKEN:
        df = fetch_tushare(code, start, end, adjust)
        if not df.empty:
            return df, "tushare"
    return pd.DataFrame(), None


@retry
def fetch_index(full_code, start, end):
    """指数日线(新浪源)。full_code: 带前缀如 sh000300;start/end: YYYYMMDD。
    新浪接口返回全部历史,本地按日期过滤并计算 pct_chg。返回 df(code=纯代码)或 None。"""
    pure = full_code[2:]
    df = ak.stock_zh_index_daily(symbol=full_code)
    if df is None or df.empty:
        return None
    df = df.rename(columns={"date": "trade_date"})
    df["trade_date"] = pd.to_datetime(df["trade_date"]).dt.strftime("%Y-%m-%d")
    s = pd.to_datetime(start, format="%Y%m%d").strftime("%Y-%m-%d")
    e = pd.to_datetime(end, format="%Y%m%d").strftime("%Y-%m-%d")
    df = df[(df["trade_date"] >= s) & (df["trade_date"] <= e)].copy()
    if df.empty:
        return None
    df = df.sort_values("trade_date").reset_index(drop=True)
    df["pct_chg"] = df["close"].pct_change() * 100
    df["amount"] = None
    df["code"] = pure
    return df[["code", "trade_date", "open", "high", "low", "close",
               "volume", "amount", "pct_chg"]]


@retry
def fetch_all_codes():
    """全部 A 股代码与名称。返回 DataFrame(code, name)或 None。"""
    df = ak.stock_info_a_code_name()
    return df if df is not None and not df.empty else None


def fetch_industries():
    """全市场行业分类(申万一级,akshare 走申万官网,稳定非东财)。
    遍历31个申万一级行业取成分股,返回 DataFrame(code, industry)或 None。"""
    first = None
    for attempt in range(3):
        try:
            first = ak.sw_index_first_info()
            if first is not None and not first.empty:
                break
        except Exception as e:
            log.warning(f"申万一级行业列表第{attempt+1}/3次失败: {e}")
    if first is None or first.empty:
        log.error("申万一级行业列表3次均失败")
        return None
    code_col = [c for c in first.columns if "代码" in c][0]
    name_col = [c for c in first.columns if "名称" in c][0]
    mapping = []
    for _, row in first.iterrows():
        ind_code = str(row[code_col]).split(".")[0]  # 801010.SI -> 801010
        ind_name = row[name_col]
        try:
            cons = ak.index_component_sw(symbol=ind_code)
            if cons is None or cons.empty:
                continue
            stock_code_col = [c for c in cons.columns if "代码" in c][0]
            for code in cons[stock_code_col]:
                mapping.append({"code": str(code), "industry": ind_name})
        except Exception as e:
            log.warning(f"申万行业 {ind_name} 成分股失败: {e}")
            continue
    if not mapping:
        return None
    log.info(f"申万行业分类: {len(mapping)} 只, {len(first)} 个一级行业")
    return pd.DataFrame(mapping)


TENCENT_URL = "https://qt.gtimg.cn/q="


def _tencent_fields(code):
    """拉腾讯接口,返回 ~ 分隔字段列表。"""
    if code.startswith("6"):
        prefix = "sh"
    elif code.startswith(("4", "8")):
        prefix = "bj"
    else:
        prefix = "sz"
    r = requests.get(TENCENT_URL + prefix + code, timeout=10)
    r.encoding = "gbk"
    line = r.text.split(";")[0]
    return line.split("~")


@retry
def fetch_stock_info(code):
    """拉单只完整基本信息(腾讯接口,稳定不限频)。返回 dict 或 None。"""
    f = _tencent_fields(code)
    if len(f) < 70:
        return None

    def num(i):
        try:
            return float(f[i])
        except (ValueError, IndexError):
            return None

    def nums(indices):
        return sum(v for v in (num(i) for i in indices) if v is not None)

    # 买卖五档(腾讯 f[9..28]):买1-5量 f[10,12,14,16,18],卖1-5量 f[20,22,24,26,28]
    bid_vol = nums([10, 12, 14, 16, 18])
    ask_vol = nums([20, 22, 24, 26, 28])
    total_vol = bid_vol + ask_vol

    return {
        "code": code,
        "name": f[1],
        "price": num(3),
        "pre_close": num(4),
        "open": num(5),
        "volume": num(6),          # 成交量(手)
        "pct_chg": num(32),        # 涨跌幅%
        "high": num(33),
        "low": num(34),
        "amount_wan": num(37),     # 成交额(万)
        "turnover": num(38),       # 换手率%
        "pe_ttm": num(39),
        "total_mkv": num(44),      # 总市值(亿)
        "circ_mkv": num(45),       # 流通市值(亿)
        "pb": num(46),
        "roe": num(65),            # ROE%
        "high_52w": num(67),
        "low_52w": num(68),
        "dividend_yield": num(69), # 股息率%
        "total_shares": num(72),
        "circ_shares": num(73),
        "bid_ratio": round((bid_vol - ask_vol) / total_vol * 100, 2) if total_vol else None,  # 委比%
        "bid_diff": bid_vol - ask_vol,  # 委差(手)
    }
