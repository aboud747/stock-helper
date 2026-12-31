// حسابات التدريب الوهمي بالتلفون. ماكو أي فلوس حقيقية ولا ربط بحساب.
// الأمر يتنفذ بأول سعر يوصل *بعد* ما تضغط، حتى ما تستفيد من سعر قديم.
const Engine = (() => {
  const START = 1000, RISK = .01, COST = .0005, MAX_TRADES = 3, DAY_LOSS = .02, HOUR = 3600;
  const fresh = () => ({ open: null, closed: [] });
  const equity = s => START + s.closed.reduce((n, t) => n + t.profit, 0);

  function blocked(s, today) {
    if (s.open) return "عندك صفقة مفتوحة. خلصها أول.";
    const mine = s.closed.filter(t => t.date === today), lost = -mine.reduce((n, t) => n + t.profit, 0);
    if (mine.length >= MAX_TRADES) return "سويت " + MAX_TRADES + " صفقات اليوم، وهذا الحد. ارجع باجر.";
    if (lost >= DAY_LOSS * (equity(s) + lost)) return "خسرت 2% اليوم. البرنامج وقفك حتى ما تلاحق الخسارة. ارجع باجر.";
    if (equity(s) < 50) return "الحساب الوهمي خلص تقريباً. هذا درس مهم، وببلاش.";
    return "";
  }

  function order(s, symbol, stopPct, targetPct, why, bars, now, today) {
    const no = blocked(s, today);
    if (no) throw Error(no);
    if (!bars || !bars.length) throw Error("ما وصل سعر هذا الشي. جرب بعد شوي.");
    if (!(stopPct >= .3 && stopPct <= 5 && targetPct >= .3 && targetPct <= 15)) throw Error("الوقف لازم بين 0.3% و5%، والهدف بين 0.3% و15%.");
    if (why.trim().length < 5) throw Error("اكتب ليش تدخل هالصفقة. إذا ما عندك سبب، لا تدخل.");
    if (now - bars.at(-1)[0] > 2 * HOUR) throw Error("السوق مغلق هسه أو السعر قديم. جرب وقت الدوام.");
    s.open = { symbol, stopPct, targetPct, why: why.trim().slice(0, 300), placed: now, date: today };
  }

  function finish(s, at, price, reason) {
    const t = s.open, gross = t.dollars * (price / t.price - 1), costs = t.dollars * COST * (1 + price / t.price);
    s.closed.push({ ...t, out: price, outAt: at, reason, profit: +(gross - costs).toFixed(4) });
    s.open = null;
  }

  // bars: [وقت، افتتاح، أعلى، أدنى، إغلاق، يوم]. snap: وقت جلب الأسعار. يرجع رسالة إذا صار شي.
  function settle(s, bars, snap) {
    const t = s.open;
    if (!t || !bars || !bars.length) return "";
    if (!t.price) {
      const first = bars.find(b => b[0] >= t.placed);
      if (!first && snap - t.placed < 2 * HOUR) return "";
      if (!first || first[0] - t.placed > 2 * HOUR || bars[0][0] > t.placed) {
        s.open = null;
        return "انلغت الصفقة، لأن السوق كان مغلق.";
      }
      const money = equity(s);
      Object.assign(t, { price: first[1], at: first[0], day: first[5], stop: first[1] * (1 - t.stopPct / 100),
        target: first[1] * (1 + t.targetPct / 100), dollars: +Math.min(money * RISK / (t.stopPct / 100), money / (1 + COST)).toFixed(2) });
    }
    const done = (at, price, reason) => { finish(s, at, price, reason); return "انتهت الصفقة: " + reason + "."; };
    if (bars[0][0] > t.at) return done(t.at, t.price, "ماكو بيانات كافية");
    for (const [at, o, h, l, , day] of bars) {
      if (at < t.at) continue;
      if (day !== t.day) break;
      if (t.closeAsk && at >= t.closeAsk) return done(at, o, "سديتها بنفسك");
      if (l <= t.stop) return done(at, Math.min(o, t.stop), "وقف الخسارة");   // إذا لمس الاثنين نحسبها خسارة
      if (h >= t.target) return done(at, Math.max(o, t.target), "وصل الهدف");
    }
    const last = bars.filter(b => b[5] === t.day).at(-1);
    if (bars.at(-1)[5] > t.day || snap - last[0] > 3 * HOUR) return done(last[0], last[4], "نهاية اليوم");
    return "";
  }

  function score(s) {
    let value = START, peak = START, worst = 0;
    for (const t of s.closed) { value += t.profit; peak = Math.max(peak, value); worst = Math.min(worst, value / peak - 1); }
    const n = s.closed.length, days = n ? Math.round((Date.parse(s.closed.at(-1).date) - Date.parse(s.closed[0].date)) / 864e5) : 0;
    return [["100 صفقة على الأقل", n >= 100, "" + n], ["تدريب 90 يوم على الأقل", days >= 90, days + " يوم"],
      ["ربح بعد الكلفة", value > START, "$" + (value - START).toFixed(2)],
      ["أسوأ نزول أقل من 10%", n > 0 && worst > -.1, (100 * worst).toFixed(1) + "%"]];
  }

  // ---- المحفظة الوهمية ----
  const wallet = () => ({ cash: 10000, positions: {}, history: [] });
  const total = (w, last) => w.cash + Object.entries(w.positions).reduce((n, [s, p]) => n + p.shares * (last[s] ?? p.paid / p.shares), 0);

  function trade(w, symbol, dollars, price, time) {
    const p = w.positions[symbol] ??= { shares: 0, paid: 0 };
    let shares;
    if (dollars < 0) {
      shares = Math.max(dollars / price, -p.shares); dollars = shares * price;
      p.paid *= p.shares ? 1 + shares / p.shares : 0;
    } else {
      dollars = Math.min(dollars, w.cash / 1.001); shares = dollars / price; p.paid += dollars;
    }
    p.shares += shares;
    w.cash -= dollars + Math.abs(dollars) * .001;
    if (p.shares * price < .01) delete w.positions[symbol];
    w.history.unshift({ time, symbol, side: dollars > 0 ? "شراء" : "بيع", dollars: Math.abs(dollars), price });
  }

  function follow(w, picks, weight, last, stocks, time) {
    const value = total(w, last), names = new Set([...picks, ...Object.keys(w.positions).filter(s => stocks.includes(s))]);
    if ([...names].some(s => !last[s])) throw Error("شي عندك ما وصل سعره. جرب بعد شوي.");
    [...names].map(s => [(picks.includes(s) ? weight * value : 0) - (w.positions[s]?.shares ?? 0) * last[s], s])
      .sort((a, b) => a[0] - b[0])                       // البيع أول، بعدين الشراء
      .forEach(([d, s]) => { if (Math.abs(d) >= 5 || !picks.includes(s)) trade(w, s, d, last[s], time); });
  }
  return { fresh, equity, blocked, order, settle, score, wallet, total, trade, follow };
})();
if (typeof module !== "undefined") module.exports = Engine;
