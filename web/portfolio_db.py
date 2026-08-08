"""虚拟账户:持仓计算(平均成本法)与最新价获取。"""
import pandas as pd
from db import get_conn
from config import ADJUST


def latest_prices(codes, adjust=ADJUST):
    """从 daily_quote 取每只股票的最新收盘价。"""
    if not codes:
        return {}
    conn = get_conn()
    prices = {}
    for code in codes:
        row = conn.execute(
            "SELECT close FROM daily_quote WHERE code=? AND adjust=? "
            "ORDER BY trade_date DESC LIMIT 1",
            [code, adjust]).fetchone()
        if not row and adjust != "none":  # qfq 缺则回退不复权
            row = conn.execute(
                "SELECT close FROM daily_quote WHERE code=? AND adjust='none' "
                "ORDER BY trade_date DESC LIMIT 1",
                [code]).fetchone()
        if row:
            prices[code] = row[0]
    conn.close()
    return prices


def _stop_status(latest, stop_loss):
    """止损状态:安全(>10%)/ 警戒(5-10%)/ 危险(<5%或破止损)。"""
    if not latest or not stop_loss:
        return ""
    if latest <= stop_loss:
        return "🔴 已破止损"
    dist = (latest - stop_loss) / latest * 100
    if dist < 5:
        return "🔴 危险"
    if dist < 10:
        return "🟡 警戒"
    return "🟢 安全"


def calc_holdings(trades_df, latest_prices_map=None):
    """根据交易记录计算当前持仓(平均成本法)。
    trades_df: get_trades() 返回(按日期倒序)。
    latest_prices_map: {code: price};为 None 时不填现价/盈亏。
    返回 DataFrame: code, name, qty, avg_cost, cost_total, latest, float_pnl, pnl_pct。
    """
    if trades_df is None or trades_df.empty:
        return pd.DataFrame()
    latest_prices_map = latest_prices_map or {}
    rows = []
    for code, g in trades_df.sort_values("trade_date").groupby("code"):
        name = g["name"].iloc[0]
        qty = 0
        cost = 0.0
        for _, t in g.iterrows():
            if t["direction"] == "buy":
                cost += t["qty"] * t["price"] + t["fee"]
                qty += t["qty"]
            else:  # sell:按当前均价结转成本
                if qty > 0:
                    avg = cost / qty
                    sell_qty = min(int(t["qty"]), qty)
                    cost -= avg * sell_qty
                    qty -= sell_qty
        if qty > 0:
            avg_cost = cost / qty
            latest = latest_prices_map.get(code)
            float_pnl = (latest - avg_cost) * qty if latest else None
            pnl_pct = (latest / avg_cost - 1) * 100 if latest else None
            buys = g[g["direction"] == "buy"]
            sl = buys["stop_loss"].dropna() if "stop_loss" in buys.columns else None
            stop_loss = sl.iloc[-1] if sl is not None and not sl.empty else None
            stop_distance = round((latest - stop_loss) / latest * 100, 2) if latest and stop_loss else None
            rows.append({
                "code": code, "name": name, "qty": qty,
                "avg_cost": round(avg_cost, 3),
                "cost_total": round(cost, 2),
                "latest": latest,
                "float_pnl": round(float_pnl, 2) if float_pnl is not None else None,
                "pnl_pct": round(pnl_pct, 2) if pnl_pct is not None else None,
                "stop_loss": stop_loss,
                "stop_distance": stop_distance,
                "stop_status": _stop_status(latest, stop_loss),
            })
    return pd.DataFrame(rows)


def calc_nav_history(trades_df, start_cash=100000.0, adjust=ADJUST):
    """计算每日账户净值曲线(从首笔交易到最新有行情日)。
    交易日在非交易日时,顺延到下一个交易日应用。
    返回 DataFrame: trade_date, nav, cash, market_value。"""
    if trades_df is None or trades_df.empty:
        return pd.DataFrame()
    trades = trades_df.sort_values("trade_date").reset_index(drop=True).copy()
    trades["trade_date"] = pd.to_datetime(trades["trade_date"])
    first_date = trades["trade_date"].min()
    conn = get_conn()
    last_quote = conn.execute(
        "SELECT MAX(trade_date) FROM daily_quote WHERE adjust=?", [adjust]).fetchone()[0]
    dates_df = conn.execute("""
        SELECT cal_date FROM trade_calendar
        WHERE cal_date >= ? AND cal_date <= ?
        ORDER BY cal_date
    """, [first_date, last_quote]).fetchdf()
    codes = trades["code"].unique().tolist()
    placeholders = ",".join(["?"] * len(codes))
    quotes = conn.execute(f"""
        SELECT code, trade_date, close FROM daily_quote
        WHERE adjust=? AND code IN ({placeholders}) AND trade_date >= ?
        ORDER BY trade_date
    """, [adjust] + codes + [first_date]).fetchdf()
    conn.close()
    dates = pd.to_datetime(dates_df["cal_date"]).tolist()
    quotes["trade_date"] = pd.to_datetime(quotes["trade_date"])
    price_map = {(r["code"], r["trade_date"]): r["close"] for _, r in quotes.iterrows()}

    cash = start_cash
    holdings = {}
    rows = []
    trade_idx = 0
    n = len(trades)
    for d in dates:
        # 应用 trade_date <= d 的交易(非交易日顺延)
        while trade_idx < n and trades.iloc[trade_idx]["trade_date"] <= d:
            t = trades.iloc[trade_idx]
            code, qty = t["code"], int(t["qty"])
            if t["direction"] == "buy":
                cash -= qty * t["price"] + t["fee"]
                holdings[code] = holdings.get(code, 0) + qty
            else:
                sell_qty = min(qty, holdings.get(code, 0))
                cash += sell_qty * t["price"] - t["fee"]
                holdings[code] = holdings.get(code, 0) - sell_qty
            trade_idx += 1
        mv = 0.0
        for code, qty in holdings.items():
            if qty > 0:
                p = price_map.get((code, d))
                if p is not None:
                    mv += qty * p
        rows.append({"trade_date": d, "nav": cash + mv, "cash": cash, "market_value": mv})
    return pd.DataFrame(rows)
