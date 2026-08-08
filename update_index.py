"""更新指数日线(上证/沪深300/深成指/创业板)。

用法:
    python update_index.py                # 更新默认4个指数
    python update_index.py 000300 000001  # 指定指数(纯代码)
"""
import sys
import os
from datetime import date, timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import INDEX_CODES, DEFAULT_START
from db import get_conn, upsert_index_df, max_index_date
from fetcher import fetch_index
from logger import get_logger

log = get_logger(__name__)


def _today():
    return date.today().strftime("%Y%m%d")


def _fmt(d):
    return d.strftime("%Y%m%d") if d else None


def update(codes=None):
    """codes: 纯代码列表如 ['000300'];为 None 则更新全部默认指数。"""
    conn = get_conn()
    for full_code, name in INDEX_CODES.items():
        pure = full_code[2:]  # sh000300 -> 000300
        if codes and pure not in codes:
            continue
        last = max_index_date(conn, pure)
        start = _fmt(last + timedelta(days=1)) if last else DEFAULT_START
        end = _today()
        if last and start > end:
            log.info(f"{name}({pure}) 已是最新,跳过")
            continue
        df = fetch_index(full_code, start, end)
        if df is None or df.empty:
            log.warning(f"{name}({pure}) 拉取失败")
            continue
        df["name"] = name
        n = upsert_index_df(conn, df)
        log.info(f"{name}({pure}) +{n} {start}~{end}")
    conn.close()


if __name__ == "__main__":
    update(codes=sys.argv[1:] or None)
