"""يسوي نسخة التلفون بمجلد site. يستخدم نفس حسابات وصفحات البرنامج.
التشغيل: python phone/build.py            (--saved يستخدم الأسعار المحفوظة، للتجربة)"""
import json
import pathlib
import shutil
import struct
import sys
import time
import zlib

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
import app
import daily
import ideas
import prices
import strategy

SITE = HERE.parent / "site"
NAV = (("index.html", "الأسهم"), ("markets.html", "الأسواق"), ("daily.html", "اليومي"),
       ("portfolio.html", "المحفظة"), ("ask.html", "اسأل"), ("learn.html", "تعلّم"))
esc = app.esc


def swap(text, *pairs):
    """يبدل نص بنص. إذا ما لگاه يوقف، حتى ما ننشر صفحة خربانة."""
    for old, new in pairs:
        if old not in text:
            raise SystemExit("ما لگيت بالصفحة: " + old[:60])
        text = text.replace(old, new)
    return text


def page(path, content):
    links = "".join('<a href="%s"%s>%s</a>' % (u, ' class="on" aria-current="page"' if u == path else "", n) for u, n in NAV)
    return """<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><meta name="robots" content="noindex">
<meta name="theme-color" content="#143c86"><title>مساعد الأسهم</title><link rel="manifest" href="manifest.json">
<link rel="icon" href="icon-192.png"><link rel="apple-touch-icon" href="icon-192.png"><link rel="stylesheet" href="style.css"></head>
<body><main><header><h1>مساعد الأسهم</h1><nav>%s</nav></header><section id="msg" role="status" hidden></section>%s
<p class="note">للتعليم والتدريب بفلوس وهمية. ما مربوط بحساب حقيقي، وما يضمن ربح.</p></main>
<script>window.ASK = "ask.html"</script><script src="ui.js"></script><script src="engine.js"></script><script src="phone.js"></script></body></html>""" % (links, content)


def options(pairs):
    return "".join("<option value='%s'>%s</option>" % (esc(k), esc(v)) for k, v in pairs)


def daily_page(method):
    result = "" if not method else """<section><h2>هل الطريقة اليومية المشهورة تربح؟</h2>
<p>جربنا «اختراق أول نص ساعة» على 7 أسهم وصناديق بآخر 60 يوم تداول: %d صفقة، ربحت منها %.0f%%، ومعدل الصفقة بعد الكلفة <bdi>%+.3f%%</bdi>.</p>
<p class="note">60 يوم فترة قصيرة، فالنتيجة ممكن تكون حظ. لا تبني عليها قرار بفلوس حقيقية.</p></section>""" % (
        method["count"], 100 * method["wins"], 100 * method["after"])
    return app.data("daily-names", daily.NAMES) + """<section><h2>التداول اليومي الوهمي</h2>
<p class="alert"><b>هذا تدريب، مو مصدر رزق.</b> أغلب المتداولين اليوميين يخسرون. استخدمه حتى تعرف بالأرقام إذا انت من القلة اللي تربح.</p>
<p>حسابك اليومي الوهمي: <b id="money"></b>. بدأ بمبلغ $1,000.</p></section>
<section><div id="open"></div><form id="ticket" class="wide ticket"><h2 class="full">صفقة وهمية جديدة</h2>
<label class="full">شنو تشتري<select name="symbol">%s</select></label>
<label>وقف الخسارة %%<input name="stop" type="number" inputmode="decimal" min="0.3" max="5" step="0.1" value="1" required></label>
<label>الهدف %%<input name="target" type="number" inputmode="decimal" min="0.3" max="15" step="0.1" value="2" required></label>
<label class="full">ليش تدخل؟<input name="why" minlength="5" maxlength="300" required></label>
<button class="main">ادخل الصفقة</button>
<p class="note full">تخسر حوالي 1%% إذا وصل الوقف، والقفزات السريعة ممكن تزيدها. الحد 3 صفقات باليوم.
السوق الأمريكي يفتح 5:30 العصر بتوقيت بغداد بالشتا، و4:30 بالصيف.</p></form></section>
<section><h2>هل انت جاهز لفلوس حقيقية؟</h2><div id="ready"></div></section>%s
<section><h2>دفتر الصفقات</h2><div id="log"></div></section>
<section><h2>آخر الأسعار</h2><button type="button" id="again">حدّث الأسعار</button>
<p class="note">تتجدد كل ربع ساعة تقريباً وقت الدوام، وممكن تتأخر أكثر. الوقت بتوقيت بغداد.</p><div id="quotes"></div></section>""" % (
        options(daily.NAMES.items()), result)


def portfolio_page(m):
    last, names = m["doc"]["last"], {s: n for s, (n, _) in m["names"].items() if s in m["views"]}
    stocks = [r["symbol"] for r in m["rows"]]
    info = {"last": last, "names": names, "stocks": stocks, "picks": m["picks"], "weight": strategy.WEIGHT}
    return app.data("wallet-data", info) + """<section><h2>محفظتك الوهمية</h2><div id="sum"></div>
<p class="note">بدأت بمبلغ $10,000 وهمي. محفوظة بهذا التلفون بس، وإذا مسحت بيانات المتصفح تنمسح.</p></section>
<section><h2>شنو عندك</h2><div id="mine"></div></section>
<section><h2>اشتري وهمي</h2><form id="buy" class="wide ticket"><label class="full">شنو تشتري<select name="symbol">%s</select></label>
<label class="full">المبلغ بالدولار<input name="dollars" type="number" inputmode="decimal" min="5" step="any" required></label><button class="main">اشتري</button></form></section>
<section><h2>وزّع على المرشحين</h2><p>يبيع أسهمك الوهمية ويشتري المرشحين اليوم: <bdi>%s</bdi>. الذهب والعملات ما يلمسها.</p>
<button type="button" id="follow">وزّع الفلوس الوهمية</button></section>
<section><h2>آخر العمليات</h2><div id="moves"></div></section>""" % (
        options([(s, n) for s, n in names.items()] + [(s, s) for s in stocks + [prices.MARKET]]), esc("، ".join(m["picks"]) or "ماكو"))


def ask_page(m):
    everything = [(n, g) for n, g in m["names"].values()] + [(s, "أسهم") for s in m["changes"]]
    groups = ["عام"] + list(dict.fromkeys(g for _, g in everything))
    return app.data("ideas-data", {"general": ideas.GENERAL, "templates": ideas.TEMPLATES, "assets": everything}) + """
<section><h2>اسأل عن أي شي</h2><p>اختار سؤال من جوه أو اكتب سؤالك، وانسخه، والصقه بتطبيق Claude.</p>
<textarea id="question" rows="3" aria-label="سؤالك"></textarea><button type="button" class="main" id="copy">انسخ السؤال</button>
<a class="go" href="https://claude.ai/new" target="_blank" rel="noopener">افتح Claude</a>
<p class="note">Claude ما يشوف محفظتك هنا. وممكن يغلط، فتأكد من الأرقام المهمة.</p></section>
<section><h2>المقترحات</h2><input id="find" type="search" placeholder="دوّر: ذهب، AAPL، خسارة" aria-label="دوّر بالمقترحات">
<select id="group" aria-label="النوع"><option value="">الكل</option>%s</select> <button type="button" id="shuffle">اخلطها</button>
<p class="note" id="count"></p><ul id="ideas"></ul><button type="button" id="more">المزيد</button></section>""" % options((g, g) for g in groups)


def icon(size):
    """أيقونة: ثلاث أبراج ذهبية على أزرق."""
    blue, gold = b"\x14\x3c\x86", b"\xf0\xb6\x3f"
    towers = ((.24, .38, .56), (.43, .57, .42), (.62, .76, .27))  # يسار، يمين، القمة
    raw = b""
    for y in range(size):
        raw += b"\0" + b"".join(gold if any(a <= x / size < b and top <= y / size < .74 for a, b, top in towers) else blue
                                for x in range(size))
    part = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
    return (b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
            + part(b"IDAT", zlib.compress(raw, 9)) + part(b"IEND", b""))


def main():
    saved = "--saved" in sys.argv
    doc = prices.load() if saved else prices.refresh()
    bars = daily.load_bars() if saved else daily.refresh()
    if len(doc["errors"]) > 10 or len(bars["errors"]) > 3:
        raise SystemExit("أسعار هواية ما وصلت، نخلي النسخة القديمة: %s" % (doc["errors"] + bars["errors"])[:12])
    m = app.computed()
    app.button = lambda action, text, extra="", kind="": '<button type="button" class="reload">%s</button>' % text
    ai_start, ai_end = "<section><h2>تحليل الذكاء الاصطناعي</h2>", "<section><h2>ترتيب كل الأسهم</h2>"
    app.ai_section = lambda: ""
    home = swap(app.stocks_page(), (ai_start + "</section>\n", ""))
    assert ai_end in home
    install = """<section id="install"><button type="button" class="main">نزّله على الشاشة</button>
<p hidden>بالأندرويد: من قائمة Chrome (النقاط الثلاث) اضغط «إضافة إلى الشاشة الرئيسية». بالآيفون: من Safari اضغط زر المشاركة، بعدها «إضافة إلى الشاشة الرئيسية».</p></section>"""
    learn = swap((prices.HERE / "learn.html").read_text(encoding="utf-8"),
                 ('href="/markets"', 'href="markets.html"'), ('href="/portfolio"', 'href="portfolio.html"'),
                 ("<li><b>المساعد:</b> اسأله أي شي:", "<li><b>اسأل:</b> انسخ سؤال جاهز والصقه بتطبيق Claude:"),
                 ("أسعار كل 5 دقايق", "أسعار تتجدد كل ربع ساعة تقريباً"))
    pages = {"index.html": install + home, "daily.html": daily_page(daily.test_method(bars["bars"])),
             "markets.html": swap(app.markets_page(), ("href='/assistant?q=", "href='ask.html?q=")),
             "portfolio.html": portfolio_page(m), "ask.html": ask_page(m), "learn.html": learn}
    SITE.mkdir(exist_ok=True)
    for path, content in pages.items():
        (SITE / path).write_text(page(path, content), encoding="utf-8")
    css = (prices.HERE / "style.css").read_text(encoding="utf-8") + (HERE / "phone.css").read_text(encoding="utf-8")
    (SITE / "style.css").write_text(css, encoding="utf-8")
    shutil.copy(prices.HERE / "ui.js", SITE)
    for name in ("engine.js", "phone.js", "sw.js"):
        shutil.copy(HERE / name, SITE)
    # آخر 5 أيام بس، حتى الصفحة تفتح بسرعة
    since = time.time() - 5 * 86400
    short = {s: [b[:1] + [float("%.7g" % x) for x in b[1:5]] + b[5:] for b in rows if b[0] > since] for s, rows in bars["bars"].items()}
    (SITE / "bars.json").write_text(json.dumps({"time": bars["time"], "bars": {s: b for s, b in short.items() if b}},
                                               separators=(",", ":")), encoding="utf-8")
    for size in (192, 512):
        (SITE / ("icon-%d.png" % size)).write_bytes(icon(size))
    (SITE / "manifest.json").write_text(json.dumps({
        "name": "مساعد الأسهم", "short_name": "مساعد الأسهم", "lang": "ar", "dir": "rtl", "start_url": "./", "scope": "./",
        "display": "standalone", "background_color": "#143c86", "theme_color": "#143c86",
        "icons": [{"src": "icon-%d.png" % s, "sizes": "%dx%d" % (s, s), "type": "image/png", "purpose": "any maskable"} for s in (192, 512)]},
        ensure_ascii=False), encoding="utf-8")
    print("OK", doc["updated"], "errors:", doc["errors"], bars["errors"])


if __name__ == "__main__":
    main()
