"""查询与导出工具。

用法:
    python query.py quote 600519                          # 最新行情
    python query.py history 600519 [30]                   # 历史日线(默认30日)
    python query.py return 600519 2026-01-01 2026-08-03   # 区间收益率
    python query.py ma 600519 [20]                        # 均线(默认MA20)
    python query.py export 600519 [out.csv]               # 导出CSV
    python query.py index 000300 [10]                     # 指数最近N日
"""
import sys
import os
import argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import ADJUST
from db import get_conn
from logger import get_logger

log = get_logger(__name__)


def cmd_quote(code, adjust=ADJUST):
    conn = get_conn()
    df = conn.execute("""
        SELECT code, trade_date, open, high, low, close, volume, amount, turnover, source
        FROM daily_quote WHERE code=? AND adjust=?
        ORDER BY trade_date DESC LIMIT 1
    """, [code, adjust]).fetchdf()
    conn.close()
    print(df.to_string(index=False) if not df.empty else f"无 {code} 数据")


def cmd_history(code, days=30, adjust=ADJUST):
    conn = get_conn()
    df = conn.execute("""
        SELECT trade_date, open, high, low, close, volume, amount, turnover
        FROM daily_quote WHERE code=? AND adjust=?
        ORDER BY trade_date DESC LIMIT ?
    """, [code, adjust, days]).fetchdf()
    conn.close()
    print(df.to_string(index=False) if not df.empty else f"无 {code} 数据")


def cmd_return(code, start, end, adjust=ADJUST):
    conn = get_conn()
    df = conn.execute("""
        SELECT trade_date, close FROM daily_quote
        WHERE code=? AND adjust=? AND trade_date BETWEEN ? AND ?
        ORDER BY trade_date
    """, [code, adjust, start, end]).fetchdf()
    conn.close()
    if len(df) < 2:
        print(f"{code} 区间数据不足({len(df)}行)")
        return
    p0, p1 = df["close"].iloc[0], df["close"].iloc[-1]
    ret = (p1 / p0 - 1) * 100
    print(f"{code} {start}~{end}: {p0:.2f} -> {p1:.2f}, 收益率 {ret:+.2f}%, {len(df)} 个交易日")


def cmd_ma(code, n=20, adjust=ADJUST):
    conn = get_conn()
    df = conn.execute("""
        SELECT trade_date, close FROM daily_quote
        WHERE code=? AND adjust=? ORDER BY trade_date DESC LIMIT ?
    """, [code, adjust, n * 3]).fetchdf()
    conn.close()
    if df.empty:
        print(f"无 {code} 数据")
        return
    df = df.sort_values("trade_date").reset_index(drop=True)
    df[f"ma{n}"] = df["close"].rolling(n).mean()
    print(df.tail(10).to_string(index=False))


def cmd_export(code, path=None, adjust=ADJUST):
    path = path or f"{code}_{adjust}.csv"
    conn = get_conn()
    df = conn.execute("""
        SELECT trade_date, open, high, low, close, volume, amount, turnover, source
        FROM daily_quote WHERE code=? AND adjust=? ORDER BY trade_date
    """, [code, adjust]).fetchdf()
    conn.close()
    df.to_csv(path, index=False)
    print(f"导出 {len(df)} 行 -> {path}")


def cmd_index(code, days=10):
    conn = get_conn()
    df = conn.execute("""
        SELECT trade_date, name, close, pct_chg FROM index_daily
        WHERE code=? ORDER BY trade_date DESC LIMIT ?
    """, [code, days]).fetchdf()
    conn.close()
    print(df.to_string(index=False) if not df.empty else f"无指数 {code} 数据")


def main():
    p = argparse.ArgumentParser(description="A股数据查询导出工具")
    sub = p.add_subparsers(dest="cmd", required=True)

    q = sub.add_parser("quote"); q.add_argument("code")
    h = sub.add_parser("history"); h.add_argument("code"); h.add_argument("days", type=int, nargs="?", default=30)
    r = sub.add_parser("return"); r.add_argument("code"); r.add_argument("start"); r.add_argument("end")
    m = sub.add_parser("ma"); m.add_argument("code"); m.add_argument("n", type=int, nargs="?", default=20)
    e = sub.add_parser("export"); e.add_argument("code"); e.add_argument("path", nargs="?")
    i = sub.add_parser("index"); i.add_argument("code"); i.add_argument("days", type=int, nargs="?", default=10)

    args = p.parse_args()
    {
        "quote": lambda: cmd_quote(args.code),
        "history": lambda: cmd_history(args.code, args.days),
        "return": lambda: cmd_return(args.code, args.start, args.end),
        "ma": lambda: cmd_ma(args.code, args.n),
        "export": lambda: cmd_export(args.code, args.path),
        "index": lambda: cmd_index(args.code, args.days),
    }[args.cmd]()


if __name__ == "__main__":
    main()
