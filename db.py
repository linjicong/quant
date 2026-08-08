"""DuckDB 表结构与读写。"""
import duckdb
from datetime import date
from config import DB_PATH

CREATE_SQL = """
CREATE TABLE IF NOT EXISTS daily_quote (
    code       VARCHAR,
    trade_date DATE,
    open       DOUBLE,
    high       DOUBLE,
    low        DOUBLE,
    close      DOUBLE,
    volume     DOUBLE,    -- 成交量(手)
    amount     DOUBLE,    -- 成交额(元)
    turnover   DOUBLE,    -- 换手率%
    adjust     VARCHAR,   -- qfq / hfq / none
    source     VARCHAR,   -- akshare / tushare
    PRIMARY KEY (code, trade_date, adjust)
);

CREATE TABLE IF NOT EXISTS index_daily (
    code       VARCHAR,   -- 指数代码如 000300
    name       VARCHAR,   -- 指数名称
    trade_date DATE,
    open       DOUBLE,
    high       DOUBLE,
    low        DOUBLE,
    close      DOUBLE,
    volume     DOUBLE,
    amount     DOUBLE,
    pct_chg    DOUBLE,    -- 涨跌幅%
    PRIMARY KEY (code, trade_date)
);

CREATE TABLE IF NOT EXISTS stock_meta (
    code       VARCHAR PRIMARY KEY,
    name       VARCHAR,
    updated    DATE
);

CREATE TABLE IF NOT EXISTS trade_calendar (
    cal_date    DATE PRIMARY KEY,
    exchange    VARCHAR
);

CREATE SEQUENCE IF NOT EXISTS trades_id_seq START 1;

CREATE TABLE IF NOT EXISTS trades (
    id          INTEGER PRIMARY KEY DEFAULT nextval('trades_id_seq'),
    trade_date  DATE,
    code        VARCHAR,
    name        VARCHAR,
    direction   VARCHAR,   -- buy / sell
    price       DOUBLE,
    qty         INTEGER,
    fee         DOUBLE,
    stop_loss   DOUBLE,
    note        VARCHAR
);

CREATE TABLE IF NOT EXISTS indicator_features (
    code        VARCHAR,
    trade_date  DATE,
    rsi14       DOUBLE,
    k           DOUBLE,
    macd_hist   DOUBLE,
    bias6       DOUBLE,
    wr14        DOUBLE,
    cci14       DOUBLE,
    adx14       DOUBLE,
    atr14       DOUBLE,
    ret1        DOUBLE,
    ret5        DOUBLE,
    ret10       DOUBLE,
    ret20       DOUBLE,
    turnover    DOUBLE,
    vol_z20     DOUBLE,
    amount_ratio5 DOUBLE,
    turnover_ratio5 DOUBLE,
    vol_ratio5  DOUBLE,
    PRIMARY KEY (code, trade_date)
);
"""


def get_conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = duckdb.connect(str(DB_PATH))
    conn.execute(CREATE_SQL)
    # 兼容旧表:补充 trades.stop_loss 列
    conn.execute("ALTER TABLE trades ADD COLUMN IF NOT EXISTS stop_loss DOUBLE")
    # 兼容旧表:补充 stock_meta 完整基本面列
    for col in ["pe_ttm", "pb", "roe", "dividend_yield", "total_mkv", "circ_mkv",
                "high_52w", "low_52w", "total_shares", "circ_shares"]:
        conn.execute(f"ALTER TABLE stock_meta ADD COLUMN IF NOT EXISTS {col} DOUBLE")
    conn.execute("ALTER TABLE stock_meta ADD COLUMN IF NOT EXISTS industry VARCHAR")
    for col in ["turnover", "vol_z20", "amount_ratio5", "turnover_ratio5", "vol_ratio5"]:
        conn.execute(f"ALTER TABLE indicator_features ADD COLUMN IF NOT EXISTS {col} DOUBLE")
    return conn


def upsert_df(conn, df):
    """股票日线批量写入,主键冲突更新。"""
    if df is None or df.empty:
        return 0
    conn.register("_tmp", df)
    conn.execute("""
        INSERT INTO daily_quote
        (code, trade_date, open, high, low, close, volume, amount, turnover, adjust, source)
        SELECT code, CAST(trade_date AS DATE),
               open, high, low, close, volume, amount, turnover, adjust, source
        FROM _tmp
        ON CONFLICT (code, trade_date, adjust) DO UPDATE SET
            open=excluded.open, high=excluded.high, low=excluded.low,
            close=excluded.close, volume=excluded.volume, amount=excluded.amount,
            turnover=excluded.turnover, source=excluded.source
    """)
    return len(df)


def upsert_index_df(conn, df):
    """指数日线批量写入。"""
    if df is None or df.empty:
        return 0
    conn.register("_tmp", df)
    conn.execute("""
        INSERT INTO index_daily
        (code, name, trade_date, open, high, low, close, volume, amount, pct_chg)
        SELECT code, name, CAST(trade_date AS DATE),
               open, high, low, close, volume, amount, pct_chg
        FROM _tmp
        ON CONFLICT (code, trade_date) DO UPDATE SET
            name=excluded.name, open=excluded.open, high=excluded.high, low=excluded.low,
            close=excluded.close, volume=excluded.volume, amount=excluded.amount,
            pct_chg=excluded.pct_chg
    """)
    return len(df)


def upsert_meta(conn, df):
    """股票元数据写入(含行业,COALESCE 保留旧值避免空覆盖)。"""
    if df is None or df.empty:
        return 0
    conn.register("_tmp", df)
    conn.execute("""
        INSERT INTO stock_meta (code, name, industry, updated)
        SELECT code, name, industry, CAST(updated AS DATE) FROM _tmp
        ON CONFLICT (code) DO UPDATE SET
            name=excluded.name,
            industry=COALESCE(excluded.industry, stock_meta.industry),
            updated=excluded.updated
    """)
    return len(df)


def upsert_stock_info(conn, info):
    """单只股票完整基本面写入(腾讯接口数据)。info: dict。"""
    today = date.today()
    conn.execute("""
        INSERT INTO stock_meta (code, name, pe_ttm, pb, roe, dividend_yield,
                                total_mkv, circ_mkv, high_52w, low_52w,
                                total_shares, circ_shares, updated)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?, ?)
        ON CONFLICT (code) DO UPDATE SET
            name=excluded.name, pe_ttm=excluded.pe_ttm, pb=excluded.pb, roe=excluded.roe,
            dividend_yield=excluded.dividend_yield, total_mkv=excluded.total_mkv,
            circ_mkv=excluded.circ_mkv, high_52w=excluded.high_52w, low_52w=excluded.low_52w,
            total_shares=excluded.total_shares, circ_shares=excluded.circ_shares, updated=excluded.updated
    """, [info["code"], info["name"], info.get("pe_ttm"), info.get("pb"), info.get("roe"),
          info.get("dividend_yield"), info.get("total_mkv"), info.get("circ_mkv"),
          info.get("high_52w"), info.get("low_52w"), info.get("total_shares"),
          info.get("circ_shares"), today])


def upsert_calendar(conn, dates, exchange="SSE"):
    """交易日历写入(只存交易日)。dates: list of 'YYYY-MM-DD'。"""
    if not dates:
        return 0
    rows = [[d, exchange] for d in dates]
    conn.executemany("""
        INSERT INTO trade_calendar (cal_date, exchange) VALUES (?, ?)
        ON CONFLICT (cal_date) DO NOTHING
    """, rows)
    return len(rows)


def max_trade_date(conn, code, adjust):
    row = conn.execute(
        "SELECT MAX(trade_date) FROM daily_quote WHERE code=? AND adjust=?",
        [code, adjust]).fetchone()
    return row[0]


def max_index_date(conn, code):
    row = conn.execute(
        "SELECT MAX(trade_date) FROM index_daily WHERE code=?", [code]).fetchone()
    return row[0]


def add_trade(conn, trade_date, code, name, direction, price, qty, fee=0, stop_loss=None, note=""):
    """新增一笔虚拟交易。direction: 'buy' / 'sell'。"""
    conn.execute("""
        INSERT INTO trades (trade_date, code, name, direction, price, qty, fee, stop_loss, note)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, [trade_date, code, name, direction, price, qty, fee, stop_loss, note])


def get_trades(conn):
    """全部交易记录,按日期倒序。"""
    return conn.execute(
        "SELECT id, trade_date, code, name, direction, price, qty, fee, stop_loss, note "
        "FROM trades ORDER BY trade_date DESC, id DESC"
    ).fetchdf()


def upsert_features(conn, df):
    """批量写入指标特征,主键(code,trade_date)冲突更新。"""
    if df is None or df.empty:
        return 0
    conn.register("_tmp", df)
    conn.execute("""
        INSERT INTO indicator_features
        (code, trade_date, rsi14, k, macd_hist, bias6, wr14, cci14, adx14, atr14,
         ret1, ret5, ret10, ret20,
         turnover, vol_z20, amount_ratio5, turnover_ratio5, vol_ratio5)
        SELECT code, CAST(trade_date AS DATE),
               rsi14, k, macd_hist, bias6, wr14, cci14, adx14, atr14,
               ret1, ret5, ret10, ret20,
               turnover, vol_z20, amount_ratio5, turnover_ratio5, vol_ratio5
        FROM _tmp
        ON CONFLICT (code, trade_date) DO UPDATE SET
            rsi14=excluded.rsi14, k=excluded.k, macd_hist=excluded.macd_hist,
            bias6=excluded.bias6, wr14=excluded.wr14, cci14=excluded.cci14,
            adx14=excluded.adx14, atr14=excluded.atr14,
            ret1=excluded.ret1, ret5=excluded.ret5, ret10=excluded.ret10, ret20=excluded.ret20,
            turnover=excluded.turnover, vol_z20=excluded.vol_z20,
            amount_ratio5=excluded.amount_ratio5, turnover_ratio5=excluded.turnover_ratio5,
            vol_ratio5=excluded.vol_ratio5
    """)
    return len(df)
