"""الصفحة: تشتغل على جهازك فقط. شغّل start.bat وتنفتح لوحدها."""
import datetime
import html
import json
import socket
import sys
import threading
import traceback
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import daily
import ideas
import paper
import prices
import strategy

PORT = 8765
LOCK = threading.Lock()  # عملية وحدة بكل مرة
VIEWS = {"strong": "الأدلة قوية", "mixed": "الأدلة مختلطة", "weak": "الأدلة ضعيفة"}
esc = html.escape
NAV = (("/", "الأسهم"), ("/markets", "الأسواق"), ("/daily", "اليومي"), ("/portfolio", "المحفظة"),
       ("/assistant", "المساعد"),
       ("/ideas", "المقترحات"), ("/learn", "تعلّم"))
NOT_LINKED = ("<p class='alert'><b>المساعد بعده ما مربوط.</b> لازم تسجل دخولك مرة وحدة. "
              "الخطوات بملف README داخل مجلد البرنامج. باقي الصفحات تشتغل بدونه.</p>")
MEMO = {}  # نحفظ الحسابات الثقيلة إلى أن تتحدث الأسعار


def pct(x):
    return '<bdi class="%s">%+.1f%%</bdi>' % ("up" if x >= 0 else "down", 100 * x)


def usd(x):
    return "<bdi>$%s</bdi>" % format(x, ",.2f" if x >= 10 or x == 0 else ",.4f")


def button(action, text, extra="", kind=""):
    return '<form method="post" action="/%s">%s<button class="%s">%s</button></form>' % (
        action, extra, kind, text)


def why(r):
    """سبب الترتيب بكلام بسيط."""
    parts = ["صعد" if r["year"] > 0 else "نزل", "%.0f%% بسنة،" % abs(100 * r["year"]),
             "سعره", "فوق" if r["trend"] > 0 else "جوه", "متوسطه،",
             "وتذبذبه", "هادئ" if r["risk"] < .22 else "متوسط" if r["risk"] < .35 else "عالي"]
    return " ".join(parts)


def ai_section():
    try:
        import ai
        data = ai.saved()
    except ImportError:
        return "<p>مكتبة الذكاء الاصطناعي ما منصبة. شغّل start.bat.</p>"
    out = ["" if ai.connected() else NOT_LINKED, button("ai", "حلّل المرشحين بالذكاء الاصطناعي", kind="main"),
           "<p class='note'>كل تحليل بفلوس من حسابك، وتطلع الكلفة التقريبية بعده. ياخذ كم دقيقة.</p>"]
    report = data.get("report")
    if report:
        out.append("<p><b>السوق:</b> %s</p>" % esc(report["market"]))
        for s in report["stocks"]:
            out.append("<article><h3><bdi>%s</bdi> <span class='tag %s'>%s</span></h3><p>%s</p>" % (
                esc(s["symbol"]), s["view"], VIEWS[s["view"]], esc(s["summary"])))
            for title, key in (("إيجابيات", "reasons_for"), ("مخاطر", "reasons_against")):
                out.append("<b>%s</b><ul>%s</ul>" % (title, "".join("<li>%s</li>" % esc(x) for x in s[key])))
            out.append("<p><b>راقب:</b> %s</p></article>" % esc(s["watch_next"]))
        out.append("<p><b>شنو ما انعرف:</b> %s</p><p class='note'>تاريخ التحليل %s، الكلفة تقريباً %s. "
                   "الذكاء الاصطناعي ممكن يغلط، فتأكد من الأرقام المهمة.</p>" % (
                       esc(report["unknowns"]), esc(data["time"]), usd(data["cost"])))
    return "".join(out)


def computed():
    """كل الحسابات، مرة وحدة لكل تحديث أسعار."""
    doc = prices.load()
    if MEMO.get("key") != doc["updated"]:
        days, table = strategy.aligned(doc["series"])
        rows = strategy.rank(table, len(days) - 1)
        names = prices.markets()
        views = {s: strategy.market_view(p, doc["last"][s]) for s, p in doc["markets"].items() if s in names}
        MEMO.update(key=doc["updated"], doc=doc, rows=rows, picks=strategy.pick(rows),
                    changes={r["symbol"]: strategy.changes(doc["series"][r["symbol"]], doc["last"][r["symbol"]])
                             for r in rows},
                    test=strategy.backtest(days, table), names=names,
                    views={s: v for s, v in views.items() if v})
    return MEMO


def data(name, value):
    """يمرر أرقام للصفحة حتى ui.js يرسمها."""
    return '<script type="application/json" id="%s">%s</script>' % (
        name, json.dumps(value, ensure_ascii=False).replace("<", "\\u003c"))


def name_of(symbol):
    known = MEMO["names"].get(symbol)
    return esc(known[0]) if known else "<bdi>%s</bdi>" % esc(symbol)


def layout(path, content, message=""):
    links = "".join('<a href="%s"%s>%s</a>' % (u, ' class="on"' if u == path else "", n) for u, n in NAV)
    return ("""<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>مساعد الأسهم</title><style>""" +
            (prices.HERE / "style.css").read_text(encoding="utf-8") +
            "</style></head><body><main><header><h1>مساعد الأسهم</h1><nav>" + links + "</nav></header>" +
            ("<section class='msg'>%s</section>" % esc(message) if message else "") + content +
            """<p class="note">للتعليم والتدريب بفلوس وهمية. ما مربوط بحساب حقيقي، وما يضمن ربح.</p></main>
<div id="wait">جاري العمل، انتظر ولا تسد الصفحة...</div>
<script>""" + (prices.HERE / "ui.js").read_text(encoding="utf-8") + "</script></body></html>")


def updated(path):
    doc = MEMO["doc"]
    missing = "<p class='down'>ما وصلت أسعار: %s</p>" % esc("، ".join(doc["errors"])) if doc["errors"] else ""
    return "<p class='note'>آخر تحديث للأسعار: %s</p>%s%s" % (
        esc(doc["updated"]), button("refresh", "حدّث الأسعار", back(path)), missing)


def back(path):
    return "<input type='hidden' name='back' value='%s'>" % path


def stocks_page():
    m = computed()
    test, last = m["test"], m["doc"]["last"]
    ranking = "".join(
        "<tr class='%s'><td>%d</td><td><b><bdi>%s</bdi></b></td><td>%s</td><td>%d</td><td>%s</td></tr>" % (
            "pick" if r["symbol"] in m["picks"] else "", n, esc(r["symbol"]),
            usd(last[r["symbol"]]), r["score"], why(r)) for n, r in enumerate(m["rows"], 1))
    results = "".join("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
        name, pct(test[k]["annual"]), pct(test[k]["worst"]), usd(test[k]["final"]))
        for name, k in (("قواعد البرنامج", "ours"), ("السوق كله (صندوق SPY)", "market"),
                        ("كل أسهم القائمة بالتساوي", "all")))
    verdict = ("القواعد ربحت أكثر من السوق بالماضي، بس هذا ما يعني تستمر."
               if test["ours"]["annual"] > test["market"]["annual"] else
               "بصراحة: القواعد ما تفوقت على السوق. لو اشتريت صندوق السوق كله وما سويت شي، كان ربحك أكثر.")
    towers = [{"name": m["names"][s][0], "group": m["names"][s][1], "change": v["change"]}
              for s, v in m["views"].items()]
    towers += [{"name": s, "group": "أسهم", "change": c} for s, c in m["changes"].items()]
    cards = "".join("<button type='button' class='card' aria-expanded='false'><span><b><bdi>%s</bdi></b>%s"
                    "</span><span class='back'>%d نقطة من 100.<br>%s.</span></button>" % (
                        esc(r["symbol"]), usd(last[r["symbol"]]), r["score"], why(r))
                    for r in m["rows"] if r["symbol"] in m["picks"])
    return data("city-data", towers) + """<div class="city"><p>كل برج سهم أو عملة أو معدن. كل ما زاد طوله، كانت حركته أكبر.
الذهبي صاعد والأزرق نازل. دوّر المدينة بالسحب، واضغط برج حتى تسأل عنه (باللمس: مرتين).</p>
<div class="tabs" role="group" aria-label="المدة"><button type="button" data-mode="day" aria-pressed="false">يوم</button>
<button type="button" data-mode="month" aria-pressed="false">شهر</button>
<button type="button" data-mode="year" aria-pressed="true">سنة</button></div>
<canvas id="city" role="img" aria-label="رسم ثلاثي الأبعاد لتغير الأسعار. نفس الأرقام موجودة بالجداول."></canvas>
<div id="tip"></div></div>""" + """<section><h2>المرشحون اليوم</h2>
<p>اضغط البطاقة حتى تشوف السبب. هذا ترتيب حسب قواعد ثابتة، مو نصيحة مالية إلك شخصياً.</p><div class="cards">%s</div>%s</section>
<section><h2>هل القواعد تنفع؟</h2><p><b>%s</b></p>
<table><tr><th></th><th>الربح بالسنة</th><th>أسوأ نزول</th><th>كل $1,000 صارت</th></tr>%s</table>
<p class="note">تجربة على الماضي من %s إلى %s. الأرقام أحلى من الواقع، لأن القائمة شركات نعرف اليوم إنها كبرت ونجحت.
الماضي ما يضمن المستقبل.</p></section>
<section><h2>تحليل الذكاء الاصطناعي</h2>%s</section>
<section><h2>ترتيب كل الأسهم</h2><table><tr><th></th><th>السهم</th><th>السعر</th><th>النقاط</th><th>السبب</th></tr>
%s</table></section>""" % (cards or "ماكو سهم مناسب اليوم.", updated("/"), verdict, results,
                          test["from"], test["to"], ai_section(), ranking)


def markets_page():
    m = computed()
    out, groups, odd = [], {}, []
    for s, v in m["views"].items():
        groups.setdefault(m["names"][s][1], []).append((s, v))
    total = len(m["views"])
    lines = "".join("<li><b>%s:</b> غلب الشراء والانتظار بـ %d من %d.</li>" % (
        name, sum(v["rule"][k] > v["hold"] for v in m["views"].values()), total)
        for k, (name, _) in strategy.HORIZONS.items())
    for group, items in groups.items():
        rows = []
        for s, v in items:
            cells = "".join("<td>%s<br><small class='%s'>%s</small></td>" % (
                pct(v["change"][k]), "up" if v["up"][k] else "down", "فوق المتوسط" if v["up"][k] else "جوه المتوسط")
                for k in strategy.HORIZONS)
            question = urllib.parse.quote("حلل لي %s: اليومي والشهري والسنوي" % m["names"][s][0])
            rows.append("<tr><td class='name'><a href='/assistant?q=%s'>%s</a></td><td>%s</td>%s<td class='extra'>%s</td></tr>" % (
                question, name_of(s), usd(m["doc"]["last"][s]), cells, pct(v["drop"])))
            if group != "عملات رقمية" and abs(v["change"]["day"]) > 0.05:
                odd.append(m["names"][s][0])
        out.append("<section><h2>%s</h2><table class='assets'><tr><th class='name'></th><th>السعر</th><th>يوم</th><th>شهر</th><th>سنة</th>"
                   "<th class='extra'>النزول من القمة</th></tr>%s</table></section>" % (esc(group), "".join(rows)))
    return ("<section><h2>الأسواق</h2><p>الرقم هو تغير السعر. الكلمة جوه الرقم تبين الاتجاه: السعر مقارنة بمتوسط "
            "10 أيام لليومي، 50 للشهري، 200 للسنوي. اضغط اسم أي شي حتى تسأل عنه.</p>%s%s</section>%s<section><h2>هل متابعة الاتجاه تربح؟</h2>"
            "<p>جربناها على الماضي: نشتري لما السعر يصير فوق متوسطه ونبيع لما ينزل جوه، بكلفة 0.1%% لكل عملية.</p><ul>%s</ul>"
            "<p class='note'>الكلفة الحقيقية غالباً أعلى، خصوصاً باليومي. البرنامج يستخدم سعر واحد باليوم، "
            "فما يصلح للتداول داخل اليوم بالدقايق.</p></section>") % (
                "<p class='down'>حركة يومية غير عادية: %s. ممكن خبر كبير أو خطأ من مصدر السعر، فتأكد من موقع ثاني.</p>"
                % esc("، ".join(odd)) if odd else "", updated("/markets"), "".join(out), lines)


def clock(stamp):
    """الوقت بتوقيت بغداد."""
    return (datetime.datetime.fromtimestamp(stamp, datetime.timezone.utc)
            + datetime.timedelta(hours=3)).strftime("%m-%d %H:%M")


def daily_page():
    doc, state = daily.load_bars(), daily.load()
    if not doc["bars"]:
        return ("<section><h2>التداول اليومي الوهمي</h2><p>أول مرة لازم نجلب أسعار آخر 60 يوم.</p>%s</section>"
                % button("daily-refresh", "اجلب الأسعار", kind="main"))
    s, stop, trade = daily.score(state), daily.blocked(state), state["open"]
    method = daily.test_method(doc["bars"])
    status = "".join("<tr><td><b>%s</b></td><td>%s</td><td><bdi>%s</bdi></td></tr>" % (
        esc(daily.NAMES[k]), usd(b[-1][4]), clock(b[-1][0])) for k, b in doc["bars"].items())
    if trade:
        now = doc["bars"].get(trade["symbol"], [[0, 0, 0, 0, trade["price"]]])[-1][4]
        ticket = """<h2>صفقتك المفتوحة: %s</h2><table><tr><th>دخلت</th><th>هسه</th><th>الوقف</th><th>الهدف</th><th>المبلغ</th></tr>
<tr><td>%s</td><td>%s<br>%s</td><td>%s</td><td>%s</td><td>%s</td></tr></table><p><b>سببك:</b> %s</p>
<p class="note">حدّث الأسعار حتى يفحص البرنامج إذا وصلت الوقف أو الهدف. تنسد لوحدها بنهاية اليوم.</p>%s %s""" % (
            esc(daily.NAMES[trade["symbol"]]), usd(trade["price"]), usd(now), pct(now / trade["price"] - 1),
            usd(trade["stop"]), usd(trade["target"]), usd(trade["dollars"]), esc(trade["why"]),
            button("daily-refresh", "حدّث الأسعار", kind="main"), button("daily-close", "سد الصفقة هسه"))
    elif stop:
        ticket = "<h2>صفقة جديدة</h2><p class='alert'>%s</p>" % esc(stop)
    else:
        choices = "".join("<option value='%s'>%s</option>" % (esc(k), esc(v)) for k, v in daily.NAMES.items())
        ticket = """<h2>صفقة وهمية جديدة</h2><form class="wide ticket" method="post" action="/daily-buy">
<label>شنو تشتري<select name="symbol">%s</select></label>
<label>وقف الخسارة %%<input name="stop" type="number" min="0.3" max="5" step="0.1" value="1" required></label>
<label>الهدف %%<input name="target" type="number" min="0.3" max="15" step="0.1" value="2" required></label>
<label class="full">ليش تدخل؟<input name="why" minlength="5" maxlength="300" required></label>
<button class="main">ادخل الصفقة</button></form>
<p class="note">البرنامج يحسب المبلغ بحيث تخسر حوالي 1%% إذا وصل الوقف، والقفزات السريعة ممكن تزيدها. الحد %d صفقات باليوم.
السوق الأمريكي يفتح 5:30 العصر بتوقيت بغداد بالشتا، و4:30 بالصيف.</p>""" % (choices, daily.MAX_TRADES)
    checks = "".join("<tr><td>%s</td><td><bdi>%s</bdi></td><td class='%s'>%s</td></tr>" % (
        name, value, "up" if ok else "down", "تحقق" if ok else "بعده") for name, ok, value in s["tests"])
    passed = all(ok for _, ok, _ in s["tests"])
    log = "".join("<tr><td><bdi>%s</bdi></td><td>%s</td><td>%s</td><td><bdi class='%s'>%+.2f$</bdi></td></tr>" % (
        clock(t["at"]), esc(daily.NAMES.get(t["symbol"], t["symbol"])), t["reason"],
        "up" if t["profit"] >= 0 else "down", t["profit"]) for t in reversed(state["closed"][-20:]))
    evidence = "" if not method else """<section><h2>هل الطريقة اليومية المشهورة تربح؟</h2>
<p>جربنا «اختراق أول نص ساعة» على 7 أسهم وصناديق بآخر 60 يوم تداول:</p>
<table><tr><th>عدد الصفقات</th><th>الرابحة</th><th>معدل الصفقة قبل الكلفة</th><th>بعد الكلفة</th></tr>
<tr><td>%d</td><td>%.0f%%</td><td><bdi>%+.3f%%</bdi></td><td><bdi class="%s">%+.3f%%</bdi></td></tr></table>
<p class="note">60 يوم فترة قصيرة، فالنتيجة ممكن تكون حظ سواء طلعت ربح أو خسارة. لا تبني عليها قرار بفلوس حقيقية.</p></section>""" % (
        method["count"], 100 * method["wins"], 100 * method["before"],
        "up" if method["after"] >= 0 else "down", 100 * method["after"])
    return """<section><h2>التداول اليومي الوهمي</h2><p class="alert"><b>هذا تدريب، مو مصدر رزق.</b>
أغلب المتداولين اليوميين يخسرون. استخدمه حتى تعرف بالأرقام إذا انت من القلة اللي تربح، بدون ما تخسر فلوسك.</p>
<p>حسابك اليومي الوهمي: <b>%s</b>. بدأ بمبلغ $1,000.</p></section><section>%s</section>
<section><h2>هل انت جاهز لفلوس حقيقية؟</h2><p><b>%s</b></p><table>%s</table></section>%s
<section><h2>دفتر الصفقات</h2>%s</section>
<section><h2>آخر الأسعار</h2>%s<p class="note">الأسعار ممكن تتأخر، والوقت بتوقيت بغداد.</p><table>%s</table></section>""" % (
        usd(daily.equity(state)), ticket,
        "حققت كل الشروط بالوهمي. هذا زين، بس بعده ما يضمن تربح بالحقيقي." if passed else "بعدك مو جاهز. لازم تتحقق الشروط الأربعة سوا.",
        checks, evidence,
        "<p>ربحت %d من %d.</p><table><tr><th>الدخول</th><th></th><th>النهاية</th><th>النتيجة</th></tr>%s</table>" % (
            s["wins"], s["count"], log) if log else "<p>بعدك ما خلصت أي صفقة.</p>",
        "" if trade else button("daily-refresh", "حدّث الأسعار"), status)


def daily_act(action, form):
    state = daily.load()
    if action == "daily-buy":
        symbol = form.get("symbol", "")
        if daily.blocked(state):
            raise RuntimeError(daily.blocked(state))
        if symbol not in daily.NAMES:
            raise RuntimeError("اختار من القائمة.")
        try:
            stop, target = float(form.get("stop", "")), float(form.get("target", ""))
        except ValueError:
            raise RuntimeError("اكتب الوقف والهدف أرقام.")
        try:
            bars = daily.fetch(symbol)  # نجيب السعر هسه، مو المحفوظ
        except Exception:
            raise RuntimeError("ما وصل السعر. جرب بعد شوي.")
        daily.enter(state, symbol, stop, target, form.get("why", ""), bars)
        daily.save(state)
        return "انفتحت الصفقة (وهمية)."
    doc = daily.refresh()
    before = len(state["closed"])
    daily.settle(state, doc["bars"])
    if action == "daily-close" and state["open"]:
        trade = state["open"]
        if trade["symbol"] in doc["errors"]:
            raise RuntimeError("ما وصل سعر جديد لهاي الصفقة. جرب بعد شوي.")
        last = doc["bars"][trade["symbol"]][-1]
        daily.close(state, last[0], last[4], "سديتها بنفسك")
    daily.save(state)
    if len(state["closed"]) > before:
        t = state["closed"][-1]
        return "انتهت الصفقة: %s، والنتيجة %+.2f دولار." % (t["reason"], t["profit"])
    return "تحدثت الأسعار." + (" ما وصل: %s." % "، ".join(doc["errors"]) if doc["errors"] else "")


def portfolio_page():
    m = computed()
    state, last = paper.load(), m["doc"]["last"]
    held = "".join("<tr><td><b>%s</b></td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
        name_of(s), usd(p["shares"] * last[s]) if s in last else "ماكو سعر",
        pct(p["shares"] * last[s] / p["paid"] - 1) if s in last and p["paid"] else "",
        button("sell", "بيع", "<input type='hidden' name='symbol' value='%s'>" % esc(s)) if s in last else "")
        for s, p in state["positions"].items())
    value = usd(paper.total(state, last)) if all(s in last for s in state["positions"]) else "ناقصها سعر"
    options = "<optgroup label='الأسواق'>%s</optgroup><optgroup label='الأسهم'>%s</optgroup>" % (
        "".join("<option value='%s'>%s</option>" % (esc(s), esc(m["names"][s][0])) for s in m["views"]),
        "".join("<option>%s</option>" % esc(r["symbol"]) for r in m["rows"]))
    history = "".join("<li>%s: %s %s بمبلغ %s</li>" % (
        esc(h["time"]), h["side"], name_of(h["symbol"]), usd(h["dollars"])) for h in state["history"][:15])
    return "<section><h2>محفظتك الوهمية: %s</h2><p>الكاش: %s. بدأت بمبلغ $10,000 وهمي.</p>%s</section>" % (
        value, usd(state["cash"]), updated("/portfolio")) + (
        "<section><h2>شراء وهمي</h2>%s<p>أو خلي البرنامج يوزع على الأسهم المرشحة:</p>%s</section>" % (
            button("buy", "شراء وهمي", "<select name='symbol' aria-label='شنو تشتري'>%s</select> <input name='dollars' "
                   "type='number' min='5' step='1' value='500' aria-label='المبلغ بالدولار'> " % options, "main"),
            button("follow", "وزّع على المرشحين"))) + (
        "<section><h2>اللي عندك</h2>%s</section><section><h2>آخر العمليات</h2>%s</section>" % (
            "<table><tr><th></th><th>القيمة</th><th>الربح</th><th></th></tr>%s</table>" % held if held else
            "<p>بعدك ما مشتري شي.</p>", "<ul>%s</ul>" % history if history else "<p>ماكو عمليات.</p>"))


def ideas_page():
    m = computed()
    assets = [[m["names"][s][0], m["names"][s][1]] for s in m["views"]] + [[r["symbol"], "أسهم"] for r in m["rows"]]
    total = len(ideas.GENERAL) + len(assets) * len(ideas.TEMPLATES)
    groups = "".join("<option>%s</option>" % esc(g) for g in ["عام"] + list(dict.fromkeys(g for _, g in assets)))
    return data("ideas-data", {"assets": assets, "templates": ideas.TEMPLATES, "general": ideas.GENERAL}) + (
        """<section><h2>%s مقترح تسأل عنه</h2><p>اختار سؤال، ينفتح جاهز عند المساعد، وانت تقرر ترسله لو لا.</p>
<input id="find" type="search" placeholder="ابحث: ذهب، خطر، AAPL" aria-label="ابحث بالمقترحات">
<select id="group" aria-label="النوع"><option value="">كل الأنواع</option>%s</select>
<button type="button" id="shuffle">فاجئني</button><p id="count" class="note" aria-live="polite"></p>
<ul id="ideas"></ul><button type="button" id="more">اعرض أكثر</button></section>""" % (format(total, ","), groups))


def assistant_page(question=""):
    try:
        import ai
        messages = ai.chat()["messages"][-20:]
        linked = ai.connected()
    except ImportError:
        return "<section>مكتبة الذكاء الاصطناعي ما منصبة. شغّل start.bat.</section>"
    talk = "".join("<div class='%s'>%s</div>" % ("q" if x["role"] == "user" else "a", esc(x["text"])) for x in messages)
    spent = sum(x.get("cost", 0) for x in messages)
    ready = "".join("<a href='/assistant?q=%s'>%s</a>" % (urllib.parse.quote(q), q) for q in (
        "شلون أبدي من الصفر؟", "حلل لي الذهب", "راجع محفظتي الوهمية", "شنو الفرق بين اليومي والسنوي؟"))
    return """<section><h2>المساعد</h2><p>اسأله عن البرنامج، أو تحليل، أو صفقة وهمية. هو ذكاء اصطناعي وممكن يغلط.</p>
%s%s<p class="chips">%s</p><form class="wide" method="post" action="/ask"><textarea name="question" rows="3" maxlength="2000" required
aria-label="سؤالك">%s</textarea><button class="main">اسأل</button></form>
<p class="note">كل سؤال بفلوس من حسابك. كلفة المحادثة الظاهرة تقريباً %s. يوصله ترتيب الأسعار ومحفظتك الوهمية
حتى يجاوبك عليها.</p></section>""" % ("" if linked else NOT_LINKED, talk, ready, esc(question), usd(spent))


def facts():
    """الأرقام اللي نرسلها للمساعد ويا السؤال."""
    m, state = computed(), paper.load()
    last, day = m["doc"]["last"], daily.load()
    short = lambda d: {k: round(100 * x, 1) for k, x in d.items()}
    return {"daily_practice": {"account": round(daily.equity(day), 2), "open": day["open"], "last_trades": day["closed"][-10:]},
            "prices_updated": m["doc"]["updated"],
            "stock_ranking": [[r["symbol"], r["score"], last[r["symbol"]]] for r in m["rows"]],
            "stock_candidates": m["picks"],
            "backtest_annual_pct": {k: round(100 * m["test"][k]["annual"], 1) for k in ("ours", "market", "all")},
            "markets": {s: {"name": m["names"][s][0], "price_usd": last[s], "change_pct": short(v["change"]),
                            "above_average": v["up"], "past_trend_rule_annual_pct": short(v["rule"]),
                            "past_hold_annual_pct": round(100 * v["hold"], 1)} for s, v in m["views"].items()},
            "simulated_portfolio": {"cash": round(state["cash"], 2), "positions": {
                s: {"value_now": round(p["shares"] * last[s], 2) if s in last else None, "paid": round(p["paid"], 2)}
                for s, p in state["positions"].items()}, "recent_trades": state["history"][:10]}}


def page(path, query):
    message, question = (query.get(k, [""])[0] for k in ("m", "q"))
    content = {"/": stocks_page, "/markets": markets_page, "/daily": daily_page, "/portfolio": portfolio_page,
               "/assistant": lambda: assistant_page(question),
               "/ideas": ideas_page,
               "/learn": lambda: (prices.HERE / "learn.html").read_text(encoding="utf-8")}[path]()
    return layout(path, content, message)


def act(action, form):
    """ينفذ الزر ويرجع رسالة للمستخدم."""
    if action == "refresh":
        prices.refresh()
        return "تحدثت الأسعار."
    if action.startswith("daily-"):
        return daily_act(action, form)
    if action == "ask":
        question = form.get("question", "").strip()[:2000]
        if not question:
            raise RuntimeError("اكتب سؤالك أول.")
        import ai
        ai.ask(question, facts())
        return ""
    m = computed()
    picks, last = m["picks"], m["doc"]["last"]
    if action == "ai":
        if not picks:
            raise RuntimeError("ماكو مرشحين اليوم حتى نحللهم.")
        import ai
        ai.analyse([r for r in m["rows"] if r["symbol"] in picks])
        return "خلص التحليل."
    state = paper.load()
    if action == "follow":
        if any(s not in last for s in state["positions"]):
            raise RuntimeError("شي عندك ما وصل سعره. حدّث الأسعار أول.")
        paper.follow(state, picks, strategy.WEIGHT, last, [r["symbol"] for r in m["rows"]])
    else:
        symbol = form.get("symbol", "")
        if symbol not in last:
            raise RuntimeError("ما عندي سعر لهذا السهم.")
        if action == "sell":
            if symbol not in state["positions"]:
                raise RuntimeError("ما عندك هذا السهم.")
            paper.trade(state, symbol, -1e12, last[symbol])
        else:
            try:
                dollars = float(form.get("dollars", ""))
            except ValueError:
                dollars = 0
            if not 5 <= dollars <= state["cash"] / 1.001:
                raise RuntimeError("المبلغ لازم يكون $5 أو أكثر، وما يزيد عن الكاش الموجود.")
            paper.trade(state, symbol, dollars, last[symbol])
    paper.save(state)
    return "تم (بفلوس وهمية)."


class Handler(BaseHTTPRequestHandler):
    hosts = ("127.0.0.1:%d" % PORT, "localhost:%d" % PORT)

    def reply(self, path, query, status=200):
        try:
            body = page(path, query)
        except Exception as e:
            traceback.print_exc()
            status, body = 500, "<meta charset='utf-8'><p dir='rtl'>صار خطأ: %s</p>" % esc(str(e))
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get("Host") not in self.hosts:
            return self.send_error(403)
        url = urllib.parse.urlsplit(self.path)
        if url.path not in dict(NAV):
            return self.send_error(404)
        self.reply(url.path, urllib.parse.parse_qs(url.query))

    def do_POST(self):
        # نقبل الأزرار من صفحتنا فقط، مو من موقع ثاني مفتوح بالمتصفح
        if self.headers.get("Host") not in self.hosts or \
                self.headers.get("Origin") not in ["http://" + h for h in self.hosts]:
            return self.send_error(403)
        action = self.path.strip("/")
        if action not in ("refresh", "ai", "follow", "buy", "sell", "ask", "daily-buy", "daily-close", "daily-refresh"):
            return self.send_error(404)
        size = min(int(self.headers.get("Content-Length") or 0), 40000)
        form = dict(urllib.parse.parse_qsl(self.rfile.read(size).decode("utf-8")))
        target = {"ai": "/", "refresh": form.get("back"), "ask": "/assistant", "daily-buy": "/daily",
                  "daily-close": "/daily", "daily-refresh": "/daily"}.get(action, "/portfolio")
        target = target if target in dict(NAV) else "/"
        failed = {}
        if not LOCK.acquire(blocking=False):
            message = "أكو عملية شغالة. انتظر تخلص."
        else:
            try:
                message = act(action, form)
            except RuntimeError as e:
                message = str(e)
                failed = {"q": form.get("question", "")} if action == "ask" else {}
            except Exception as e:
                traceback.print_exc()
                message = "صار خطأ غير متوقع: %s" % e
            finally:
                LOCK.release()
        self.send_response(303)
        self.send_header("Location", target + "?" + urllib.parse.urlencode(dict(failed, m=message)))
        self.send_header("Content-Length", "0")
        self.end_headers()


if __name__ == "__main__":
    with socket.socket() as probe:  # إذا البرنامج شغال أصلاً، نفتح الصفحة بس
        if probe.connect_ex(("127.0.0.1", PORT)) == 0:
            webbrowser.open("http://127.0.0.1:%d" % PORT)
            sys.exit("البرنامج شغال أصلاً، انفتحت الصفحة.")
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print("http://127.0.0.1:%d" % PORT)
    if "--no-browser" not in sys.argv:
        webbrowser.open("http://127.0.0.1:%d" % PORT)
    server.serve_forever()
