"""更新股票元数据(代码、名称)。

用法:
    python update_meta.py
"""
import sys
import os
from datetime import date
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from db import get_conn, upsert_meta
from fetcher import fetch_all_codes, fetch_industries
from config import TUSHARE_TOKEN
from logger import get_logger

log = get_logger(__name__)


def update():
    df = fetch_all_codes()
    if df is None or df.empty:
        log.error("拉取股票列表失败")
        return
    df = df[["code", "name"]].copy()
    # 行业分类(tushare,可选)
    if TUSHARE_TOKEN:
        try:
            ind = fetch_industries()
            if ind is not None and not ind.empty:
                df = df.merge(ind[["code", "industry"]], on="code", how="left")
                log.info(f"行业分类合并: {ind['code'].nunique()} 只")
            else:
                df["industry"] = None
        except Exception as e:
            log.warning(f"拉取行业失败: {e}")
            df["industry"] = None
    else:
        df["industry"] = None
    df["updated"] = date.today().strftime("%Y-%m-%d")
    conn = get_conn()
    n = upsert_meta(conn, df)
    conn.close()
    log.info(f"股票元数据更新: {n} 只")


if __name__ == "__main__":
    update()
