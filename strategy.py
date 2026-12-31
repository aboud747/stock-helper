"""القواعد: شلون نرتّب الأسهم، وشلون نجرّب القواعد على الماضي."""
import datetime
import statistics

from prices import MARKET

TOP = 5            # كم سهم نختار
WEIGHT = 0.18      # حصة كل سهم (5 × 18% = 90%، والباقي 10% كاش)
COST = 0.001       # نفترض كلفة 0.1% على كل بيع أو شراء
YEAR = 252         # عدد أيام التداول بالسنة


def aligned(series):
    """يرتب كل الأسهم على نفس أيام السوق. اليوم الناقص ياخذ آخر سعر معروف."""
    days = sorted(series[MARKET])
    table = {}
    for symbol, prices in series.items():
        row, last = [], None
        for d in days:
            last = prices.get(d, last)
            row.append(last)
        table[symbol] = row
    return days, table


def measure(row, i):
    """أرقام السهم باليوم i. تستخدم الماضي فقط، ما تشوف المستقبل."""
    if i < YEAR or row[i - YEAR] is None:
        return None
    window = row[i - YEAR:i + 1]
    average200 = sum(window[-200:]) / 200
    daily = [b / a - 1 for a, b in zip(window[-127:], window[-126:])]
    return {
        "year": window[-22] / window[0] - 1,       # صعود السنة، بدون آخر شهر
        "half": window[-1] / window[-127] - 1,     # صعود آخر 6 أشهر
        "trend": window[-1] / average200 - 1,      # فوق أو جوه متوسط 200 يوم
        "risk": statistics.pstdev(daily) * YEAR ** 0.5,  # قوة التذبذب بالسنة
        "drop": window[-1] / max(window) - 1,      # النزول من أعلى سعر بالسنة
    }


def rank(table, i):
    rows = []
    for symbol, row in table.items():
        m = None if symbol == MARKET else measure(row, i)
        if m:
            rows.append(dict(m, symbol=symbol))
    if not rows:
        return rows

    def points(key, reverse=False):
        order = sorted(rows, key=lambda r: r[key], reverse=reverse)
        return {r["symbol"]: n / max(1, len(rows) - 1) for n, r in enumerate(order)}

    year, half, calm = points("year"), points("half"), points("risk", reverse=True)
    for r in rows:
        s = r["symbol"]
        r["score"] = round(100 * (0.5 * year[s] + 0.2 * half[s] + 0.3 * calm[s]))
        r["passes"] = r["trend"] > 0
    rows.sort(key=lambda r: (r["passes"], r["score"]), reverse=True)
    return rows


def pick(rows):
    return [r["symbol"] for r in rows if r["passes"]][:TOP]


def stats(values):
    years = (len(values) - 1) / YEAR
    peak, worst = values[0], 0
    for v in values:
        peak = max(peak, v)
        worst = min(worst, v / peak - 1)
    return {"annual": (values[-1] / values[0]) ** (1 / years) - 1,
            "worst": worst, "final": 1000 * values[-1] / values[0]}


def simulate(table, start, end, choose):
    """يعيد التوزيع كل 21 يوم. القرار بإغلاق اليوم، والتنفيذ بإغلاق اليوم التالي."""
    cash, shares, values, pending = 1.0, {}, [], None
    for i in range(start, end):
        total = cash + sum(q * table[s][i] for s, q in shares.items())
        if pending is not None:
            now = {s: q * table[s][i] for s, q in shares.items()}
            goal = {s: w * total for s, w in pending.items()}
            traded = sum(abs(goal.get(s, 0) - now.get(s, 0)) for s in set(goal) | set(now))
            total -= traded * COST
            goal = {s: w * total for s, w in pending.items()}
            shares = {s: v / table[s][i] for s, v in goal.items()}
            cash = total - sum(goal.values())
            pending = None
        values.append(total)
        if (i - start) % 21 == 0:
            pending = choose(i)
    return values


def backtest(days, table):
    start, end = YEAR, len(days)
    if end - start < YEAR:
        raise RuntimeError("البيانات قليلة، ما تكفي للتجربة.")

    def ours(i):
        return {s: WEIGHT for s in pick(rank(table, i))}

    def everything(i):
        names = [s for s in table if s != MARKET and table[s][i] is not None]
        return {s: 0.999 / len(names) for s in names}

    return {"from": days[start], "to": days[-1],
            "ours": stats(simulate(table, start, end, ours)),
            "all": stats(simulate(table, start, end, everything)),
            "market": stats(table[MARKET][start:end])}


# ---- الأسواق: ذهب، عملات، نفط ----
# المدة: (الاسم، كم يوم نحسب المتوسط، نقارن السعر وياه)
HORIZONS = {"day": ("يومي", 10), "month": ("شهري", 50), "year": ("سنوي", 200)}


def follow_trend(row, n, start):
    """نشتري لما السعر فوق متوسطه ونطلع كاش لما ينزل جوه. القرار اليوم والتنفيذ باجر."""
    value, held, planned = 1.0, False, False
    values = [value]
    for i in range(start, len(row)):
        if held:
            value *= row[i] / row[i - 1]
        if planned != held:
            value *= 1 - COST
            held = planned
        planned = row[i] > sum(row[i - n + 1:i + 1]) / n
        values.append(value)
    return values[-1]


def changes(prices, now):
    """تغير السعر بآخر يوم وشهر وسنة."""
    days = sorted(prices)
    end = datetime.date.fromisoformat(days[-1])

    def before(n):
        limit = (end - datetime.timedelta(days=n)).isoformat()
        return next((prices[d] for d in reversed(days) if d <= limit), prices[days[0]])

    return {k: now / before(n) - 1 for k, n in (("day", 1), ("month", 30), ("year", 365))}


def market_view(prices, now):
    """أرقام أصل واحد (مثل الذهب): التغير، الاتجاه، ونتيجة متابعة الاتجاه بالماضي."""
    days = sorted(prices)
    row = [prices[d] for d in days]
    if len(row) < 500:
        return None
    end = datetime.date.fromisoformat(days[-1])

    start = 200
    years = (end - datetime.date.fromisoformat(days[start - 1])).days / 365.25
    return {"change": changes(prices, now),
            "up": {k: now > sum(row[-n:]) / n for k, (_, n) in HORIZONS.items()},
            "rule": {k: follow_trend(row, n, start) ** (1 / years) - 1 for k, (_, n) in HORIZONS.items()},
            "hold": (row[-1] / row[start - 1]) ** (1 / years) - 1,
            "drop": now / max(row[-260:]) - 1}
