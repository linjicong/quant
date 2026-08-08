"""配置:数据源、路径、复权、并发、重试、指数代码。"""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

BASE_DIR = Path(__file__).parent
DB_PATH = BASE_DIR / "data" / "stock.duckdb"
LOG_DIR = BASE_DIR / "logs"
CACHE_DIR = BASE_DIR / "data"

# 复权类型:qfq 前复权 / hfq 后复权 / none 不复权
ADJUST = os.getenv("ADJUST", "qfq").strip().lower()

# 主数据源:akshare 或 tushare
PRIMARY_SOURCE = os.getenv("PRIMARY_SOURCE", "akshare").strip().lower()

# Tushare token(可选,留空则单源 akshare)
TUSHARE_TOKEN = os.getenv("TUSHARE_TOKEN", "").strip()

# 默认股票池:留空=全 A 股;填列表则只更新指定股票
STOCK_POOL = []

# 并发线程数(akshare 限频,建议 2-4)
MAX_WORKERS = int(os.getenv("MAX_WORKERS", "3"))

# 重试参数
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))
RETRY_BACKOFF = float(os.getenv("RETRY_BACKOFF", "1.5"))  # 指数退避基数(秒)

# 默认首次拉取起始日
DEFAULT_START = "20100101"

# 指数代码:键为带市场前缀(腾讯格式),值为名称;纯代码 = 去掉前2位
INDEX_CODES = {
    "sh000001": "上证指数",
    "sh000300": "沪深300",
    "sz399001": "深证成指",
    "sz399006": "创业板指",
}
