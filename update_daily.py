"""增量更新 A 股日线(并发 + 日志 + 代码缓存 + 交易日判断)。

用法:
    python update_daily.py                # 全 A 股增量更新
    python update_daily.py 000001 600519  # 只更新指定股票
    python update_daily.py --no-skip      # 非交易日也跑
"""
import sys
import os
from datetime import date, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import akshare as ak
from config import (ADJUST, STOCK_POOL, TUSHARE_TOKEN, MAX_WORKERS,
                    DEFAULT_START, CACHE_DIR)
from db import get_conn, upsert_df, max_trade_date
from fetcher import fetch
from logger import get_logger
from trade_calendar import is_trade_date

log = get_logger(__name__)


def _today():
    return date.today().strftime("%Y%m%d")


def _fmt(d):
    return d.strftime("%Y%m%d") if d else None


def get_all_codes():
    """全 A 股代码(当天文件缓存,减少接口调用)。"""
    cache = CACHE_DIR / "all_codes.txt"
    today = date.today().isoformat()
    if cache.exists():
        mtime = date.fromtimestamp(cache.stat().st_mtime).isoformat()
        if mtime == today:
            codes = cache.read_text(encoding="utf-8").strip().splitlines()
            if codes:
                return codes
    df = ak.stock_info_a_code_name()
    codes = df["code"].tolist()
    cache.write_text("\n".join(codes), encoding="utf-8")
    log.info(f"全 A 股代码刷新: {len(codes)} 只")
    return codes


def update(codes=None, adjust=ADJUST, workers=MAX_WORKERS, skip_nontrade=True):
    if skip_nontrade and not is_trade_date(date.today()):
        log.info(f"今日 {date.today()} 非交易日,跳过(用 --no-skip 强制)")
        return

    codes = codes or STOCK_POOL or get_all_codes()
    conn = get_conn()
    ts_status = "on" if TUSHARE_TOKEN else "off"
    log.info(f"待更新: {len(codes)} 只 | 复权: {adjust} | 并发: {workers} | tushare: {ts_status}")

    # 1. 串行算每只的 start/end(查 DB,快)
    tasks = []
    for code in codes:
        last = max_trade_date(conn, code, adjust)
        start = _fmt(last + timedelta(days=1)) if last else DEFAULT_START
        end = _today()
        if last and start > end:
            continue
        tasks.append((code, start, end))

    # 2. 并发拉取(fetch),主线程串行写(DB 安全)
    ok = fail = 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(fetch, c, s, e, adjust): c for c, s, e in tasks}
        for i, fut in enumerate(as_completed(futs), 1):
            code = futs[fut]
            try:
                df, src = fut.result()
            except Exception as e:
                fail += 1
                log.warning(f"{code} 拉取异常: {e}")
                continue
            if df is None or df.empty:
                fail += 1
                continue
            n = upsert_df(conn, df)
            ok += 1
            if i <= 20 or i % 200 == 0:
                log.info(f"[{i}/{len(tasks)}] {code} +{n} ({src})")
    conn.close()
    skip = len(codes) - len(tasks)
    log.info(f"完成: 成功 {ok} | 跳过 {skip} | 失败 {fail}")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    no_skip = "--no-skip" in sys.argv
    update(codes=args or None, skip_nontrade=not no_skip)
