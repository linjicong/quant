"""全市场计算技术指标 + 未来N日收益,写入 indicator_features 表。

用法:
    python update_features.py            # 默认 lookback=1000(约4年)
    python update_features.py 500        # lookback=500(约2年)
"""
import sys
import os
import time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from db import get_conn, upsert_features
from web.analysis import compute_features
from logger import get_logger

log = get_logger(__name__)


def update(lookback=1000, batch_size=200):
    conn = get_conn()
    codes = [r[0] for r in conn.execute(
        "SELECT code FROM stock_meta ORDER BY code").fetchall()]
    conn.close()
    total = len(codes)
    log.info(f"全市场指标特征计算: {total} 只 | lookback={lookback} | 批={batch_size}")

    conn = get_conn()
    ok = 0
    t0 = time.time()
    for i in range(0, total, batch_size):
        batch = codes[i:i + batch_size]
        features = compute_features(batch, periods=(1, 5, 10, 20), lookback=lookback)
        if not features.empty:
            features["trade_date"] = features["trade_date"].dt.strftime("%Y-%m-%d")
            upsert_features(conn, features)
        ok += len(batch)
        if ok <= batch_size * 2 or ok % 1000 == 0 or ok == total:
            log.info(f"[{ok}/{total}] 累计 {time.time() - t0:.0f}s")
    conn.close()
    log.info(f"完成: {total} 只, 耗时 {time.time() - t0:.0f}s")


if __name__ == "__main__":
    lookback = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    update(lookback=lookback)
