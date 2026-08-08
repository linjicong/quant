"""K线形态识别:基于最近1-3根K线OHLC,返回识别到的形态列表(含信号与解释)。"""


def _body(r):
    return abs(r["close"] - r["open"])


def _upper(r):
    return r["high"] - max(r["open"], r["close"])


def _lower(r):
    return min(r["open"], r["close"]) - r["low"]


def _range(r):
    return r["high"] - r["low"]


def _is_up(r):
    return r["close"] > r["open"]


def detect_patterns(df):
    """识别最近1-3根K线的形态。返回 list of {name, signal, desc}。"""
    patterns = []
    if len(df) < 3:
        return patterns
    c = df.iloc[-1]   # 当前
    p = df.iloc[-2]   # 前一
    pp = df.iloc[-3]  # 前二
    body = _body(c)
    rng = _range(c)
    upper = _upper(c)
    lower = _lower(c)
    body_pct = body / c["open"] * 100 if c["open"] else 0
    pp_body_pct = _body(pp) / pp["open"] * 100 if pp["open"] else 0

    # ===== 单根形态 =====
    if rng > 0 and body / rng < 0.1:
        patterns.append({"name": "十字星 Doji", "signal": "⚠️ 反转预警",
                         "desc": "开盘≈收盘,多空均衡,趋势末端出现常预示反转"})
    elif rng > 0 and lower > 2 * body and upper < body * 0.5 and body / rng < 0.4:
        if _is_up(c):
            patterns.append({"name": "锤子线 Hammer", "signal": "🟢 看涨",
                             "desc": "下影长实体小,下跌中出现为见底信号"})
        else:
            patterns.append({"name": "上吊线 Hanging Man", "signal": "🔴 看跌",
                             "desc": "形态同锤子,上涨高位出现为见顶信号"})
    elif rng > 0 and upper > 2 * body and lower < body * 0.5 and body / rng < 0.4:
        patterns.append({"name": "射击之星 Shooting Star", "signal": "🔴 看跌",
                         "desc": "上影长实体小,高位出现为见顶信号"})

    if body_pct >= 5:
        if _is_up(c):
            patterns.append({"name": "大阳线", "signal": "🟢 看涨",
                             "desc": f"实体涨幅 {body_pct:.1f}%,多方强势"})
        else:
            patterns.append({"name": "大阴线", "signal": "🔴 看跌",
                             "desc": f"实体跌幅 {body_pct:.1f}%,空方强势"})

    if rng > 0 and lower > 2 * body and lower / rng > 0.55:
        patterns.append({"name": "长下影线", "signal": "🟢 看涨",
                         "desc": "下影占全幅55%以上,低位支撑强"})
    if rng > 0 and upper > 2 * body and upper / rng > 0.55:
        patterns.append({"name": "长上影线", "signal": "🔴 看跌",
                         "desc": "上影占全幅55%以上,高位抛压重"})

    # ===== 双根形态 =====
    if not _is_up(p) and _is_up(c) and c["close"] > p["open"] and c["open"] < p["close"]:
        patterns.append({"name": "看涨吞没 Bullish Engulfing", "signal": "🟢 看涨",
                         "desc": "阳线实体完全包住前阴线,底部反转"})
    if _is_up(p) and not _is_up(c) and c["close"] < p["open"] and c["open"] > p["close"]:
        patterns.append({"name": "看跌吞没 Bearish Engulfing", "signal": "🔴 看跌",
                         "desc": "阴线实体完全包住前阳线,顶部反转"})
    if c["high"] <= p["high"] and c["low"] >= p["low"] and _body(c) < _body(p):
        patterns.append({"name": "孕线 Harami", "signal": "⚠️ 反转预警",
                         "desc": "当前K线在前K线范围内,趋势可能反转"})
    if _is_up(p) and not _is_up(c) and c["open"] > p["high"] and p["open"] < c["close"] < (p["open"] + p["close"]) / 2:
        patterns.append({"name": "乌云盖顶 Dark Cloud", "signal": "🔴 看跌",
                         "desc": "阳线后高开低走收阴,跌过前阳中点,顶部反转"})
    if not _is_up(p) and _is_up(c) and c["open"] < p["low"] and (p["open"] + p["close"]) / 2 < c["close"] < p["open"]:
        patterns.append({"name": "刺透 Piercing", "signal": "🟢 看涨",
                         "desc": "阴线后低开高走收阳,涨过前阴中点,底部反转"})

    # ===== 三根形态 =====
    if (not _is_up(pp) and pp_body_pct > 2 and
            _body(p) / pp["open"] * 100 < 2 and
            _is_up(c) and c["close"] > (pp["open"] + pp["close"]) / 2):
        patterns.append({"name": "早晨之星 Morning Star", "signal": "🟢 看涨",
                         "desc": "大阴+小实体+大阳回升,底部反转"})
    if (_is_up(pp) and pp_body_pct > 2 and
            _body(p) / pp["open"] * 100 < 2 and
            not _is_up(c) and c["close"] < (pp["open"] + pp["close"]) / 2):
        patterns.append({"name": "黄昏之星 Evening Star", "signal": "🔴 看跌",
                         "desc": "大阳+小实体+大阴回落,顶部反转"})
    if _is_up(pp) and _is_up(p) and _is_up(c) and c["close"] > p["close"] > pp["close"]:
        patterns.append({"name": "红三兵 Three Soldiers", "signal": "🟢 看涨",
                         "desc": "三连阳递增,多头强势"})
    if not _is_up(pp) and not _is_up(p) and not _is_up(c) and c["close"] < p["close"] < pp["close"]:
        patterns.append({"name": "三只乌鸦 Three Crows", "signal": "🔴 看跌",
                         "desc": "三连阴递减,空头强势"})

    return patterns
