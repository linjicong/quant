"""技术指标状态判断:基于当前数值判断多空/超买超卖/金叉死叉/趋势强弱。"""
import pandas as pd


def judge_status(df, info=None):
    """df: 已计算各指标的 DataFrame(需含 ma5/ma20/dif/dea/k/d/rsi14/bias6/wr14/
    cci14/+di14/-di14/adx14/vwap20/vr5/boll_upper/boll_lower/boll_mid)。
    info: fetch_stock_info 返回(含委比),可选。
    返回 list of {指标, 值, 状态, 信号}。"""
    if len(df) < 30:
        return []
    last = df.iloc[-1]
    prev = df.iloc[-2]
    rows = []

    def add(name, value, state, signal):
        rows.append({"指标": name, "值": value, "状态": state, "信号": signal})

    # MA20 趋势
    if pd.notna(last.get("ma20")):
        if last["close"] > last["ma20"]:
            add("MA20", f"{last['ma20']:.2f}", "价格在MA20上方", "🟢 多头")
        else:
            add("MA20", f"{last['ma20']:.2f}", "价格在MA20下方", "🔴 空头")

    # MA5/MA20 金叉死叉
    if pd.notna(last.get("ma5")) and pd.notna(last.get("ma20")) and pd.notna(prev.get("ma5")) and pd.notna(prev.get("ma20")):
        if last["ma5"] > last["ma20"] and prev["ma5"] <= prev["ma20"]:
            add("MA5/MA20", "", "MA5上穿MA20", "🟢 金叉")
        elif last["ma5"] < last["ma20"] and prev["ma5"] >= prev["ma20"]:
            add("MA5/MA20", "", "MA5下穿MA20", "🔴 死叉")
        elif last["ma5"] > last["ma20"]:
            add("MA5/MA20", "", "MA5>MA20", "🟢 多头排列")
        else:
            add("MA5/MA20", "", "MA5<MA20", "🔴 空头排列")

    # MACD: 金叉死叉 + 0轴
    if pd.notna(last.get("dif")) and pd.notna(last.get("dea")) and pd.notna(prev.get("dif")) and pd.notna(prev.get("dea")):
        if last["dif"] > last["dea"] and prev["dif"] <= prev["dea"]:
            add("MACD", f"DIF={last['dif']:.2f}", "DIF上穿DEA", "🟢 金叉")
        elif last["dif"] < last["dea"] and prev["dif"] >= prev["dea"]:
            add("MACD", f"DIF={last['dif']:.2f}", "DIF下穿DEA", "🔴 死叉")
        elif last["dif"] > last["dea"]:
            add("MACD", f"DIF={last['dif']:.2f}", "DIF>DEA", "🟢 多头")
        else:
            add("MACD", f"DIF={last['dif']:.2f}", "DIF<DEA", "🔴 空头")
        add("MACD", f"DIF={last['dif']:.2f}", "DIF在0轴上方" if last["dif"] > 0 else "DIF在0轴下方",
            "🟢 强势" if last["dif"] > 0 else "🔴 弱势")

    # BOLL: 触轨
    if pd.notna(last.get("boll_upper")) and pd.notna(last.get("boll_lower")):
        if last["close"] >= last["boll_upper"]:
            add("BOLL", f"上轨{last['boll_upper']:.2f}", "触及/突破上轨", "🔴 超买")
        elif last["close"] <= last["boll_lower"]:
            add("BOLL", f"下轨{last['boll_lower']:.2f}", "触及/跌破下轨", "🟢 超卖")
        elif pd.notna(last.get("boll_mid")):
            add("BOLL", "", "中轨上方" if last["close"] > last["boll_mid"] else "中轨下方",
                "🟢 偏多" if last["close"] > last["boll_mid"] else "🔴 偏空")

    # KDJ: 金叉死叉 + 超买超卖
    if pd.notna(last.get("k")) and pd.notna(last.get("d")) and pd.notna(prev.get("k")) and pd.notna(prev.get("d")):
        k, d = last["k"], last["d"]
        if k > d and prev["k"] <= prev["d"]:
            add("KDJ", f"K={k:.1f}", "K上穿D", "🟢 金叉")
        elif k < d and prev["k"] >= prev["d"]:
            add("KDJ", f"K={k:.1f}", "K下穿D", "🔴 死叉")
        elif k > 80:
            add("KDJ", f"K={k:.1f}", "K>80", "🔴 超买")
        elif k < 20:
            add("KDJ", f"K={k:.1f}", "K<20", "🟢 超卖")
        else:
            add("KDJ", f"K={k:.1f}", "K>D偏多" if k > d else "K<D偏空", "🟢 偏多" if k > d else "🔴 偏空")

    # RSI
    if pd.notna(last.get("rsi14")):
        r = last["rsi14"]
        if r > 70:
            add("RSI14", f"{r:.1f}", ">70", "🔴 超买")
        elif r < 30:
            add("RSI14", f"{r:.1f}", "<30", "🟢 超卖")
        else:
            add("RSI14", f"{r:.1f}", "50-70偏多" if r > 50 else "30-50偏空",
                "🟢 偏多" if r > 50 else "🔴 偏空")

    # BIAS
    if pd.notna(last.get("bias6")):
        b = last["bias6"]
        if b > 6:
            add("BIAS6", f"{b:.2f}%", ">6%", "🔴 超买")
        elif b < -6:
            add("BIAS6", f"{b:.2f}%", "<-6%", "🟢 超卖")
        else:
            add("BIAS6", f"{b:.2f}%", "正乖离" if b > 0 else "负乖离",
                "🟢 偏多" if b > 0 else "🔴 偏空")

    # WR(反向)
    if pd.notna(last.get("wr14")):
        w = last["wr14"]
        if w < 20:
            add("WR14", f"{w:.1f}", "<20", "🔴 超买")
        elif w > 80:
            add("WR14", f"{w:.1f}", ">80", "🟢 超卖")
        else:
            add("WR14", f"{w:.1f}", "20-80", "⚪ 中性")

    # CCI
    if pd.notna(last.get("cci14")):
        c = last["cci14"]
        if c > 100:
            add("CCI14", f"{c:.1f}", ">100", "🔴 超买")
        elif c < -100:
            add("CCI14", f"{c:.1f}", "<-100", "🟢 超卖")
        else:
            add("CCI14", f"{c:.1f}", "-100~100", "⚪ 中性")

    # DMI: 多空 + 趋势强度
    if pd.notna(last.get("+di14")) and pd.notna(last.get("-di14")):
        pdi, mdi = last["+di14"], last["-di14"]
        add("DMI", f"+DI={pdi:.1f}", "+DI>-DI" if pdi > mdi else "+DI<-DI",
            "🟢 多头" if pdi > mdi else "🔴 空头")
    if pd.notna(last.get("adx14")):
        adx = last["adx14"]
        add("DMI", f"ADX={adx:.1f}", "ADX>25" if adx > 25 else "ADX<25",
            "🟢 趋势强" if adx > 25 else "⚪ 趋势弱")

    # VWAP
    if pd.notna(last.get("vwap20")):
        add("VWAP20", f"{last['vwap20']:.2f}",
            "价格在VWAP上方" if last["close"] > last["vwap20"] else "价格在VWAP下方",
            "🟢 多头" if last["close"] > last["vwap20"] else "🔴 空头")

    # 量比
    if pd.notna(last.get("vr5")):
        v = last["vr5"]
        if v > 2:
            add("量比5", f"{v:.2f}", ">2", "🔴 显著放量")
        elif v > 1:
            add("量比5", f"{v:.2f}", "1-2", "🟢 放量")
        elif v < 0.5:
            add("量比5", f"{v:.2f}", "<0.5", "⚪ 显著缩量")
        else:
            add("量比5", f"{v:.2f}", "0.5-1", "⚪ 缩量")

    # 委比(实时)
    if info and info.get("bid_ratio") is not None:
        br = info["bid_ratio"]
        if br > 10:
            add("委比", f"{br:+.2f}%", ">10%", "🟢 买盘强势")
        elif br < -10:
            add("委比", f"{br:+.2f}%", "<-10%", "🔴 卖盘强势")
        else:
            add("委比", f"{br:+.2f}%", "均衡", "⚪ 中性")

    return rows


def signal_summary(rows):
    """汇总多空信号,返回总体判断。"""
    if not rows:
        return "⚪ 数据不足"
    bull = sum(1 for r in rows if r["信号"].startswith("🟢"))
    bear = sum(1 for r in rows if r["信号"].startswith("🔴"))
    neutral = sum(1 for r in rows if r["信号"].startswith("⚪") or r["信号"].startswith("⚠️"))
    if bull > bear * 1.5:
        return f"🟢 偏多({bull}多/{bear}空/{neutral}中)"
    if bear > bull * 1.5:
        return f"🔴 偏空({bull}多/{bear}空/{neutral}中)"
    return f"⚪ 中性({bull}多/{bear}空/{neutral}中)"
