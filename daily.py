"""التداول اليومي الوهمي: أسعار كل 5 دقايق، وقف خسارة، حدود يومية، واختبار جاهزية."""
import datetime
import json
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from prices import HERE

NAMES = {"SPY": "صندوق السوق SPY", "QQQ": "صندوق التكنولوجيا QQQ", "AAPL": "أبل", "MSFT": "مايكروسوفت",
         "NVDA": "إنفيديا", "AMZN": "أمازون", "TSLA": "تسلا", "GC=F": "الذهب", "BTC-USD": "بتكوين"}
SHARES = ("SPY", "QQQ", "AAPL", "MSFT", "NVDA", "AMZN", "TSLA")  # نجرب الطريقة عليها
START = 1000.0     # حساب وهمي صغير، أقرب للواقع
RISK = 0.01        # أقصى خسارة مخططة بالصفقة: 1% من الحساب
COST = 0.0005      # كلفة مفترضة 0.05% عند الشراء ومثلها عند البيع
MAX_TRADES = 3     # أقصى عدد صفقات باليوم
DAY_LOSS = 0.02    # إذا خسرت 2% باليوم، يوقفك لباجر
FRESH = 20 * 60    # إذا آخر سعر أقدم من 20 دقيقة، نعتبر السوق مغلق
BARS = HERE / "data" / "bars.json"
FILE = HERE / "data" / "daily.json"


def fetch(symbol):
    """شموع 5 دقايق لآخر 60 يوم. كل شمعة: [وقت، افتتاح، أعلى، أدنى، إغلاق، تاريخ السوق]."""
    url = "https://query1.finance.yahoo.com/v8/finance/chart/%s?range=60d&interval=5m" % urllib.parse.quote(symbol)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        res = json.load(r)["chart"]["result"][0]
    shift, q = res["meta"].get("gmtoffset", 0), res["indicators"]["quote"][0]
    out = []
    for t, o, h, l, c in zip(res["timestamp"], q["open"], q["high"], q["low"], q["close"]):
        if o and h and l and c:
            day = datetime.datetime.fromtimestamp(t + shift, datetime.timezone.utc).date().isoformat()
            out.append([t, o, h, l, c, day])
    return out


def refresh():
    def one(symbol):
        try:
            return symbol, fetch(symbol)
        except Exception:
            return symbol, None
    old = load_bars()["bars"]
    with ThreadPoolExecutor(4) as pool:
        got = dict(pool.map(one, NAMES))
    doc = {"time": time.time(), "bars": {s: b or old.get(s) for s, b in got.items() if b or old.get(s)},
           "errors": [s for s, b in got.items() if not b]}
    if len(doc["errors"]) == len(NAMES):
        raise RuntimeError("ما كدرت أجلب الأسعار. تأكد من الإنترنت.")
    BARS.parent.mkdir(exist_ok=True)
    BARS.write_text(json.dumps(doc), encoding="utf-8")
    return doc


def load_bars():
    return json.loads(BARS.read_text(encoding="utf-8")) if BARS.exists() else {"time": 0, "bars": {}, "errors": []}


def load():
    return json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else {"open": None, "closed": []}


def save(state):
    FILE.parent.mkdir(exist_ok=True)
    FILE.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")


def today():
    return datetime.date.today().isoformat()


def equity(state):
    return START + sum(t["profit"] for t in state["closed"])


def exit_of(trade, bars):
    """شوكت وبأي سعر تنتهي الصفقة؟ إذا الشمعة لمست الوقف والهدف سوا، نحسبها خسارة."""
    after = [b for b in bars if b[0] >= trade["at"]]
    for t, o, h, l, c, day in after:
        if day != trade["day"]:
            break
        if l <= trade["stop"]:
            return t, min(o, trade["stop"]), "وقف الخسارة"
        if h >= trade["target"]:
            return t, max(o, trade["target"]), "وصل الهدف"
    same = [b for b in bars if b[5] == trade["day"]]
    if any(b[5] > trade["day"] for b in bars) or (same and time.time() - same[-1][0] > 3 * 3600):
        last = same[-1] if same else None
        return (last[0], last[4], "نهاية اليوم") if last else (trade["at"], trade["price"], "ماكو بيانات")
    return None


def close(state, at, price, reason):
    t = state["open"]
    gross = t["dollars"] * (price / t["price"] - 1)
    costs = t["dollars"] * COST * (1 + price / t["price"])
    state["closed"].append(dict(t, out=price, out_at=at, reason=reason, profit=round(gross - costs, 4)))
    state["open"] = None


def settle(state, bars):
    """يشوف إذا الصفقة المفتوحة وصلت الوقف أو الهدف أو انتهى اليوم."""
    trade = state["open"]
    if trade and trade["symbol"] in bars:
        result = exit_of(trade, bars[trade["symbol"]])
        if result:
            close(state, *result)
    return state


def blocked(state):
    """سبب منع صفقة جديدة، أو نص فارغ."""
    if state["open"]:
        return "عندك صفقة مفتوحة. خلصها أول."
    mine = [t for t in state["closed"] if t["date"] == today()]
    if len(mine) >= MAX_TRADES:
        return "سويت %d صفقات اليوم، وهذا الحد. ارجع باجر." % MAX_TRADES
    lost = -sum(t["profit"] for t in mine)
    if lost >= DAY_LOSS * (equity(state) + lost):
        return "خسرت 2% اليوم. البرنامج وقفك حتى ما تلاحق الخسارة. ارجع باجر."
    if equity(state) < 50:
        return "الحساب الوهمي خلص تقريباً. هذا درس مهم، وببلاش."
    return ""


def enter(state, symbol, stop_pct, target_pct, why, bars):
    if blocked(state):
        raise RuntimeError(blocked(state))
    if symbol not in NAMES:
        raise RuntimeError("اختار من القائمة.")
    if not 0.3 <= stop_pct <= 5 or not 0.3 <= target_pct <= 15:
        raise RuntimeError("الوقف لازم بين 0.3% و5%، والهدف بين 0.3% و15%.")
    if len(why.strip()) < 5:
        raise RuntimeError("اكتب ليش تدخل هالصفقة. إذا ما عندك سبب، لا تدخل.")
    last = bars[-1]
    if time.time() - last[0] > FRESH:
        raise RuntimeError("سوق %s مغلق هسه أو السعر قديم. جرب وقت الدوام." % NAMES[symbol])
    account = equity(state)
    # نحدد الحجم بحيث إذا وصل الوقف تخسر 1% بس. وبدون رافعة: ما نشتري بأكثر من الحساب
    dollars = min(account * RISK / (stop_pct / 100), account / (1 + COST))
    state["open"] = {"symbol": symbol, "price": last[4], "stop": last[4] * (1 - stop_pct / 100),
                     "target": last[4] * (1 + target_pct / 100), "dollars": round(dollars, 2),
                     "at": int(time.time()), "day": last[5], "date": today(), "why": why.strip()[:300]}


def score(state):
    """اختبار الجاهزية: كل الشروط لازم تتحقق سوا."""
    done = state["closed"]
    value = peak = START
    worst = 0
    for t in done:
        value += t["profit"]
        peak = max(peak, value)
        worst = min(worst, value / peak - 1)
    days = (datetime.date.fromisoformat(done[-1]["date"]) - datetime.date.fromisoformat(done[0]["date"])).days if done else 0
    return {"count": len(done), "wins": sum(t["profit"] > 0 for t in done), "profit": value - START, "worst": worst,
            "days": days, "tests": [("100 صفقة على الأقل", len(done) >= 100, "%d" % len(done)),
                                    ("تدريب 90 يوم على الأقل", days >= 90, "%d يوم" % days),
                                    ("ربح بعد الكلفة", value > START, "$%.2f" % (value - START)),
                                    ("أسوأ نزول أقل من 10%", len(done) > 0 and worst > -.10, "%.1f%%" % (100 * worst))]}


def breakout(bars):
    """طريقة مشهورة: نشتري إذا السعر تجاوز أعلى سعر بأول نص ساعة، والوقف أدنى سعر بيها.
    نطلع بنهاية اليوم. يرجع ربح كل صفقة قبل الكلفة."""
    days = {}
    for b in bars:
        days.setdefault(b[5], []).append(b)
    out = []
    for day in list(days)[:-1]:  # اليوم الأخير ممكن ناقص
        d = days[day]
        if len(d) < 30:
            continue
        top, low, entry = max(b[2] for b in d[:6]), min(b[3] for b in d[:6]), None
        for _, o, h, l, c, _ in d[6:]:
            if entry is None and h > top:
                entry = max(o, top)
            if entry is not None and l <= low:
                out.append(min(o, low) / entry - 1 if o < entry else low / entry - 1)
                break
        else:
            if entry is not None:
                out.append(d[-1][4] / entry - 1)
    return out


def test_method(bars):
    rows = [r for s in SHARES if s in bars for r in breakout(bars[s])]
    if not rows:
        return None
    net = [r - 2 * COST for r in rows]
    return {"count": len(rows), "wins": sum(r > 0 for r in net) / len(net),
            "before": sum(rows) / len(rows), "after": sum(net) / len(net)}
