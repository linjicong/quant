"""自选股管理(JSON 持久化)。"""
import json
from config import CACHE_DIR

WL_PATH = CACHE_DIR / "watchlist.json"


def load():
    if WL_PATH.exists():
        return json.loads(WL_PATH.read_text(encoding="utf-8"))
    return []


def save(codes):
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    WL_PATH.write_text(json.dumps(codes, ensure_ascii=False), encoding="utf-8")


def add(code):
    codes = load()
    if code and code not in codes:
        codes.append(code)
        save(codes)
    return codes


def remove(code):
    codes = [c for c in load() if c != code]
    save(codes)
    return codes
