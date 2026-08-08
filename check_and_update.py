"""启动时检查 A股数据是否最新,滞后则自动补全(日线+指数+元数据)。

被 start.bat 在启动 streamlit 前调用:
- 数据已最新:秒过,不阻塞
- 数据滞后:依次补 元数据 -> 日线 -> 指数,补完再退出

退出码恒为 0,即使补全不完整也不阻塞应用启动(用户可先用旧数据)。
"""
import sys
import os
from datetime import date, timedelta, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import ADJUST
from db import get_conn
from logger import get_logger
from trade_calendar import last_trade_date, is_trade_date, update_calendar
import update_daily
import update_index
import update_meta

log = get_logger(__name__)

# A股收盘时间(15:00),收盘前当日数据未定稿,不应判定为"应有"
CLOSE_HOUR = 15


def ensure_calendar():
    """交易日历为空或最新日期早于今天时更新。"""
    conn = get_conn()
    row = conn.execute("SELECT MAX(cal_date) FROM trade_calendar").fetchone()
    conn.close()
    today = date.today()
    if row[0] is None:
        print("[日历] 交易日历为空,正在更新...")
        update_calendar()
    elif row[0] < today:
        print(f"[日历] 交易日历止于 {row[0]},正在更新...")
        update_calendar()
    else:
        print(f"[日历] 已覆盖至 {row[0]}")


def expected_latest_trade_date():
    """计算应有的最新交易日。

    - 交易日且已收盘(>=15:00):今天
    - 交易日但盘中(<15:00):上一个交易日(今日数据未定稿,不补)
    - 非交易日:<= 今天的最近交易日
    """
    today = date.today()
    now = datetime.now()
    if is_trade_date(today):
        if now.hour >= CLOSE_HOUR:
            return today
        return last_trade_date(today - timedelta(days=1))
    return last_trade_date(today)


def db_latest_date():
    """daily_quote 当前复权的最新交易日。"""
    conn = get_conn()
    row = conn.execute(
        "SELECT MAX(trade_date) FROM daily_quote WHERE adjust=?", [ADJUST]).fetchone()
    conn.close()
    return row[0]


def run():
    print("=" * 40)
    print("  A股数据检查")
    print("=" * 40)

    ensure_calendar()

    expected = expected_latest_trade_date()
    db_max = db_latest_date()
    print(f"[检查] 预期最新交易日: {expected}")
    print(f"[检查] 数据库最新交易日: {db_max}")

    if db_max is not None and db_max >= expected:
        print("[结果] ✓ 数据已是最新,无需补全")
        return True

    miss = "无数据" if db_max is None else str(db_max)
    print(f"[结果] ✗ 数据滞后 ({miss} < {expected}),开始补全...")

    print("\n[1/3] 更新股票元数据(代码/名称)...")
    try:
        update_meta.update()
    except Exception as e:
        log.warning(f"元数据更新失败: {e}")

    print("\n[2/3] 更新A股日线(全市场增量)...")
    try:
        update_daily.update(skip_nontrade=False)
    except Exception as e:
        log.warning(f"日线更新失败: {e}")

    print("\n[3/3] 更新指数日线...")
    try:
        update_index.update()
    except Exception as e:
        log.warning(f"指数更新失败: {e}")

    new_max = db_latest_date()
    if new_max is not None and new_max >= expected:
        print(f"\n[完成] ✓ 补全成功,最新交易日: {new_max}")
        return True
    print(f"\n[完成] ⚠ 补全后仍为 {new_max}(预期 {expected}),可能部分接口失败,详见日志")
    return False


if __name__ == "__main__":
    run()
    sys.exit(0)
