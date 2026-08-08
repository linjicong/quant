"""交易日历:从 akshare 拉取,判断交易日。"""
import sys
import os
from datetime import date
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pandas as pd
import akshare as ak
from db import get_conn, upsert_calendar
from logger import get_logger

log = get_logger(__name__)


def update_calendar():
    """拉取全部历史交易日历(来源:新浪,akshare 封装)。"""
    df = ak.tool_trade_date_hist_sina()
    dates = pd.to_datetime(df["trade_date"]).dt.strftime("%Y-%m-%d").tolist()
    conn = get_conn()
    n = upsert_calendar(conn, dates)
    conn.close()
    log.info(f"交易日历更新: {n} 个交易日")
    return n


def _has_calendar(conn):
    return conn.execute("SELECT COUNT(*) FROM trade_calendar").fetchone()[0] > 0


def is_trade_date(d):
    """d: date 或 'YYYY-MM-DD'。日历为空时返回 True(保守不阻塞)。"""
    ds = d.strftime("%Y-%m-%d") if isinstance(d, date) else str(d)
    conn = get_conn()
    if not _has_calendar(conn):
        log.warning("交易日历为空,建议先运行: python trade_calendar.py")
        conn.close()
        return True
    row = conn.execute(
        "SELECT 1 FROM trade_calendar WHERE cal_date=?", [ds]).fetchone()
    conn.close()
    return row is not None


def last_trade_date(d=None):
    """返回 <= d 的最近交易日;d 默认今天。"""
    d = d or date.today()
    ds = d.strftime("%Y-%m-%d") if isinstance(d, date) else str(d)
    conn = get_conn()
    row = conn.execute(
        "SELECT MAX(cal_date) FROM trade_calendar WHERE cal_date<=?", [ds]).fetchone()
    conn.close()
    return row[0]


def trade_dates_between(start, end):
    """返回 [start, end] 之间的交易日列表(含端点)。"""
    conn = get_conn()
    rows = conn.execute("""
        SELECT cal_date FROM trade_calendar
        WHERE cal_date BETWEEN ? AND ? ORDER BY cal_date
    """, [start, end]).fetchall()
    conn.close()
    return [r[0] for r in rows]


if __name__ == "__main__":
    update_calendar()
