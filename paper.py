"""المحفظة الوهمية. ماكو أي ربط بحساب حقيقي ولا بفلوس حقيقية."""
import datetime
import json

from prices import HERE

FILE = HERE / "data" / "paper.json"
START_CASH = 10000.0


def load():
    if FILE.exists():
        return json.loads(FILE.read_text(encoding="utf-8"))
    return {"cash": START_CASH, "positions": {}, "history": []}


def save(state):
    FILE.parent.mkdir(exist_ok=True)
    FILE.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")


def total(state, last):
    return state["cash"] + sum(p["shares"] * last[s] for s, p in state["positions"].items())


def trade(state, symbol, dollars, price):
    """dollars موجب = شراء، سالب = بيع. نحسب كلفة 0.1% مثل التجربة."""
    pos = state["positions"].setdefault(symbol, {"shares": 0.0, "paid": 0.0})
    shares = dollars / price
    if dollars < 0:
        shares = max(shares, -pos["shares"])
        dollars = shares * price
        pos["paid"] *= 1 + shares / pos["shares"] if pos["shares"] else 0
    else:
        dollars = min(dollars, state["cash"] / 1.001)
        shares = dollars / price
        pos["paid"] += dollars
    pos["shares"] += shares
    state["cash"] -= dollars + abs(dollars) * 0.001
    if pos["shares"] * price < 0.01:
        del state["positions"][symbol]
    state["history"].insert(0, {
        "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), "symbol": symbol,
        "side": "شراء" if dollars > 0 else "بيع", "dollars": round(abs(dollars), 2), "price": price})


def follow(state, picks, weight, last, stocks):
    """يوزع الفلوس الوهمية على الأسهم المختارة. البيع أول، بعدين الشراء."""
    value = total(state, last)
    names = set(picks) | (set(state["positions"]) & set(stocks))  # الذهب والعملات ما نلمسها
    moves = []
    for s in names:
        have = state["positions"].get(s, {"shares": 0})["shares"] * last[s]
        moves.append(((weight * value if s in picks else 0) - have, s))
    for dollars, s in sorted(moves):
        if abs(dollars) >= 5 or s not in picks:
            trade(state, s, dollars, last[s])
