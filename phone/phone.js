// صفحات التدريب بالتلفون. كل شي ينحفظ بذاكرة هذا المتصفح فقط.
const $ = (tag, text, cls) => { const e = document.createElement(tag); if (text != null) e.textContent = text; if (cls) e.className = cls; return e; };
const keep = {
  get: (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
  set: (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch { alert("التلفون ما حفظ. اطلع من التصفح الخفي وجرب."); } }
};
const usd = x => { const e = $("bdi", (x < 0 ? "-$" : "$") + Math.abs(x).toLocaleString("en-US", { minimumFractionDigits: Math.abs(x) < 10 && x ? 4 : 2, maximumFractionDigits: Math.abs(x) < 10 && x ? 4 : 2 })); return e; };
const gain = (x, unit) => $("bdi", (x >= 0 ? "+" : "") + x.toFixed(unit === "%" ? 1 : 2) + unit, x >= 0 ? "up" : "down");
const row = (...cells) => { const tr = $("tr"); cells.forEach(c => { const td = $("td"); td.append(c); tr.append(td); }); return tr; };
const table = (heads, rows) => { const t = $("table"); if (heads) { const tr = $("tr"); heads.forEach(h => tr.append($("th", h))); t.append(tr); } t.append(...rows); return t; };
const press = (text, act, cls) => { const b = $("button", text, cls); b.type = "button"; b.onclick = act; return b; };
const say = text => { const m = document.getElementById("msg"); m.textContent = text; m.hidden = !text; if (text) m.scrollIntoView({ block: "center" }); };
const guard = act => { try { act(); } catch (e) { say(e.message); } };
const today = () => new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Baghdad" });
const clock = t => new Date(t * 1000).toLocaleString("en-GB", { timeZone: "Asia/Baghdad", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
const read = id => { const e = document.getElementById(id); return e && JSON.parse(e.textContent); };

if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js");
document.querySelectorAll(".reload").forEach(b => b.onclick = () => location.reload());

// زر التنزيل على الشاشة
const put = document.getElementById("install");
if (put) {
  if (matchMedia("(display-mode: standalone)").matches || navigator.standalone) put.hidden = true;
  let ask = null;
  addEventListener("beforeinstallprompt", e => { e.preventDefault(); ask = e; });
  put.querySelector("button").onclick = async () => {
    if (ask) { ask.prompt(); if ((await ask.userChoice).outcome === "accepted") put.hidden = true; ask = null; }
    else put.querySelector("p").hidden = false;
  };
}

// ---------- اليومي ----------
const names = read("daily-names");
if (names) {
  let doc = null, s = keep.get("daily", Engine.fresh());
  const view = document.getElementById("daily"), form = document.getElementById("ticket"), now = () => Date.now() / 1000;
  const draw = () => {
    const t = s.open, stop = Engine.blocked(s, today()), box = document.getElementById("open");
    document.getElementById("money").replaceChildren(usd(Engine.equity(s)));
    form.hidden = !!stop; box.replaceChildren();
    if (t && !t.price) box.append($("h2", "طلبك ينتظر: " + names[t.symbol]), $("p", "يتنفذ بأول سعر يوصل بعد ما ضغطت. الأسعار تتجدد كل ربع ساعة تقريباً، وممكن تتأخر أكثر."),
      press("شوف إذا تنفذ", load, "main"), press("ألغِ الطلب", () => { s.open = null; keep.set("daily", s); draw(); }));
    else if (t) {
      const price = doc?.bars[t.symbol]?.at(-1)[4] ?? t.price;
      box.append($("h2", "صفقتك المفتوحة: " + names[t.symbol]), table(null, [row("دخلت", usd(t.price)), row("آخر سعر", usd(price)), row("التغير", gain(100 * (price / t.price - 1), "%")),
        row("وقف الخسارة", usd(t.stop)), row("الهدف", usd(t.target)), row("المبلغ", usd(t.dollars))]), $("p", "سببك: " + t.why), press("حدّث الأسعار", load, "main"));
      box.append(t.closeAsk ? $("p", "راح تنسد بأول سعر يوصل بعد طلبك.", "note") : press("سد الصفقة", () => { t.closeAsk = now(); keep.set("daily", s); draw(); }));
    } else if (stop) box.append($("h2", "صفقة جديدة"), $("p", stop, "alert"));
    const tests = Engine.score(s);
    document.getElementById("ready").replaceChildren($("p", tests.every(x => x[1]) ? "حققت كل الشروط بالوهمي. هذا زين، بس بعده ما يضمن تربح بالحقيقي." : "بعدك مو جاهز. لازم تتحقق الشروط الأربعة سوا."),
      table(null, tests.map(([n, ok, v]) => row(n, $("bdi", v), $("span", ok ? "تحقق" : "بعده", ok ? "up" : "down")))));
    document.getElementById("log").replaceChildren(s.closed.length ? table(["الدخول", "", "النهاية", "النتيجة"], s.closed.slice(-20).reverse().map(x =>
      row($("bdi", clock(x.at)), names[x.symbol] ?? x.symbol, x.reason, gain(x.profit, "$")))) : $("p", "بعدك ما خلصت أي صفقة."));
    if (doc) document.getElementById("quotes").replaceChildren(table(null, Object.entries(doc.bars).map(([k, b]) => row(names[k], usd(b.at(-1)[4]), $("bdi", clock(b.at(-1)[0]))))));
  };
  async function load() {
    try {
      doc = await (await fetch("bars.json", { cache: "no-store" })).json();
      const note = s.open ? Engine.settle(s, doc.bars[s.open.symbol], doc.time) : "";
      keep.set("daily", s); draw(); say(note);
    } catch { draw(); say("ما وصلت الأسعار. تأكد من الإنترنت وجرب مرة ثانية."); }
  }
  form.onsubmit = e => {
    e.preventDefault(); e.stopPropagation();
    guard(() => {
      const f = new FormData(form), k = f.get("symbol");
      Engine.order(s, k, +f.get("stop"), +f.get("target"), f.get("why"), doc?.bars[k], now(), today());
      keep.set("daily", s); form.reset(); draw(); say("انحفظ الطلب (وهمي).");
    });
  };
  document.getElementById("again").onclick = load;
  load();
}

// ---------- المحفظة ----------
const shop = read("wallet-data");
if (shop) {
  let w = keep.get("wallet", Engine.wallet());
  const stamp = () => clock(Date.now() / 1000), label = k => shop.names[k] ?? k, form = document.getElementById("buy");
  const save = text => { keep.set("wallet", w); draw(); say(text); };
  const draw = () => {
    const all = Engine.total(w, shop.last);
    document.getElementById("sum").replaceChildren(table(null, [row("المجموع", usd(all)), row("الكاش", usd(w.cash)), row("النتيجة", gain(100 * (all / 10000 - 1), "%"))]));
    const mine = Object.entries(w.positions);
    document.getElementById("mine").replaceChildren(mine.length ? table(["", "القيمة", "النتيجة", ""], mine.map(([k, p]) => {
      const value = p.shares * (shop.last[k] ?? p.paid / p.shares);
      return row(label(k), usd(value), gain(100 * (value / p.paid - 1), "%"), press("بيع", () => guard(() => {
        if (!shop.last[k]) throw Error("ما وصل سعر هذا الشي. جرب بعد شوي.");
        Engine.trade(w, k, -1e12, shop.last[k], stamp()); save("انباع (وهمي).");
      })));
    })) : $("p", "محفظتك كلها كاش."));
    document.getElementById("moves").replaceChildren(w.history.length ? table(["الوقت", "", "", "المبلغ"], w.history.slice(0, 20).map(h => row($("bdi", h.time), h.side, label(h.symbol), usd(h.dollars)))) : $("p", "بعدك ما سويت أي عملية."));
  };
  form.onsubmit = e => {
    e.preventDefault(); e.stopPropagation();
    guard(() => {
      const f = new FormData(form), d = +f.get("dollars"), k = f.get("symbol");
      if (!(d >= 5 && d <= w.cash / 1.001)) throw Error("المبلغ لازم يكون $5 أو أكثر، وما يزيد عن الكاش الموجود.");
      Engine.trade(w, k, d, shop.last[k], stamp()); form.reset(); save("تم الشراء (وهمي).");
    });
  };
  document.getElementById("follow").onclick = () => guard(() => { Engine.follow(w, shop.picks, shop.weight, shop.last, shop.stocks, stamp()); save("تم التوزيع (وهمي)."); });
  draw();
}

// ---------- اسأل ----------
const box = document.getElementById("question");
if (box) {
  const fill = () => { box.value = new URLSearchParams(location.search).get("q") ?? ""; };
  fill();
  document.getElementById("copy").onclick = async () => {
    if (!box.value.trim()) return say("اكتب سؤالك أول.");
    try { await navigator.clipboard.writeText(box.value); say("انسخ السؤال. افتح Claude والصقه."); }
    catch { box.select(); say("حدد السؤال وانسخه بنفسك."); }
  };
}
