"""يجلب أسعار الأسهم اليومية (مجاناً من Yahoo) ويحفظها بمجلد data."""
import datetime
import json
import pathlib
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).parent
CACHE = HERE / "data" / "prices.json"
MARKET = "SPY"  # صندوق يمثل السوق الأمريكي كله، نقارن وياه


def watchlist():
    lines = (HERE / "watchlist.txt").read_text(encoding="utf-8-sig").splitlines()
    out = []
    for line in lines:
        symbol = line.split("#")[0].strip().upper()
        if symbol and symbol != MARKET and symbol not in out:
            out.append(symbol)
    return out


def markets():
    """الذهب والعملات وغيرها: {رمز: (اسم, نوع)}"""
    out = {}
    for line in (HERE / "markets.txt").read_text(encoding="utf-8-sig").splitlines():
        parts = [p.strip() for p in line.split("|")]
        if len(parts) == 3 and not line.startswith("#"):
            out[parts[0].upper()] = (parts[1], parts[2])
    return out


def download(symbol):
    """يرجع {تاريخ: سعر الإغلاق المعدّل} لآخر 10 سنين."""
    url = "https://query1.finance.yahoo.com/v8/finance/chart/%s?range=10y&interval=1d" % (
        urllib.parse.quote(symbol.replace(".", "-")))
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        res = json.load(r)["chart"]["result"][0]
    offset = res["meta"].get("gmtoffset", 0)
    # adjclose يحسب التوزيعات وتقسيم الأسهم، فالمقارنة تصير عادلة
    adjusted = res["indicators"]["adjclose"][0]["adjclose"]
    prices = {}
    for stamp, price in zip(res["timestamp"], adjusted):
        if price and price > 0:
            day = datetime.datetime.fromtimestamp(stamp + offset, datetime.timezone.utc).date()
            prices[day.isoformat()] = round(price, 8)
    last = res["meta"].get("regularMarketPrice")
    return prices, last


def refresh():
    series, last, errors = {}, {}, []
    names = markets()

    def one(symbol):
        try:
            return symbol, download(symbol), None
        except Exception as e:  # سهم واحد فاشل ما يوقف الباقي
            return symbol, None, str(e)

    with ThreadPoolExecutor(4) as pool:  # 4 طلبات سوا بس، حتى ما نضغط على الموقع
        for symbol, got, error in pool.map(one, [MARKET] + watchlist() + list(names)):
            if got and got[0]:
                series[symbol] = got[0]
                last[symbol] = got[1] or list(got[0].values())[-1]
            else:
                errors.append("%s: %s" % (symbol, error or "ماكو بيانات"))
    if MARKET not in series:
        raise RuntimeError("ما كدرت أجلب أسعار السوق. تأكد من الإنترنت. " + "; ".join(errors[:2]))
    doc = {"updated": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
           "series": {s: v for s, v in series.items() if s not in names},
           "markets": {s: v for s, v in series.items() if s in names}, "last": last, "errors": errors}
    CACHE.parent.mkdir(exist_ok=True)
    CACHE.write_text(json.dumps(doc), encoding="utf-8")
    return doc


def load():
    if CACHE.exists():
        doc = json.loads(CACHE.read_text(encoding="utf-8"))
        if "markets" in doc:
            return doc
    return refresh()
