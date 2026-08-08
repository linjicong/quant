"""图表工具:K线+均线、折线、归一化对比。"""
import plotly.graph_objects as go


def candlestick_with_ma(df, mas=(5, 10, 20, 60)):
    """df: 含 trade_date, open, high, low, close。返回 K线 + 均线 Figure。"""
    fig = go.Figure()
    fig.add_trace(go.Candlestick(
        x=df["trade_date"], open=df["open"], high=df["high"],
        low=df["low"], close=df["close"], name="K线",
        increasing_line_color="red", decreasing_line_color="green",
    ))
    for n in mas:
        if len(df) >= n:
            ma = df["close"].rolling(n).mean()
            fig.add_trace(go.Scatter(x=df["trade_date"], y=ma, name=f"MA{n}", mode="lines"))
    fig.update_layout(
        xaxis_rangeslider_visible=False, height=520,
        margin=dict(l=20, r=20, t=30, b=20),
    )
    return fig


def line_chart(df, x, y, name=""):
    fig = go.Figure(go.Scatter(x=df[x], y=df[y], name=name, mode="lines"))
    fig.update_layout(height=420, margin=dict(l=20, r=20, t=30, b=20))
    return fig


def normalized_compare(df_dict, col="close"):
    """df_dict: {label: df}。归一化到首日=100,对比折线。"""
    fig = go.Figure()
    for label, df in df_dict.items():
        if df is None or df.empty:
            continue
        base = df[col].iloc[0]
        if base == 0:
            continue
        norm = df[col] / base * 100
        fig.add_trace(go.Scatter(x=df["trade_date"], y=norm, name=label, mode="lines"))
    fig.update_layout(
        height=460, margin=dict(l=20, r=20, t=30, b=20),
        yaxis_title="归一化(首日=100)",
    )
    return fig
