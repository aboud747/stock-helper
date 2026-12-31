// node phone/test.js
const E = require("./engine.js"), a = require("assert"), N = 1e6;
const bar = (t, o, h, l, c, d = "2026-01-05") => [N + t, o, h, l, c, d], D = "2026-01-05";
const near = (x, y, e = .05) => a(Math.abs(x - y) < e, x + " != " + y);
const start = (stop = 1) => { const s = E.fresh(); E.order(s, "SPY", stop, 2, "سبب واضح", [bar(-60, 90, 90, 90, 90)], N, D); return s; };
let s = start(), old = bar(-60, 90, 95, 80, 90);
a.equal(E.settle(s, [old], N + 60), ""); a(!s.open.price);                       // ما يتنفذ بسعر قديم
E.settle(s, [old, bar(300, 100, 101, 99.5, 100)], N + 400); a.equal(s.open.price, 100); near(s.open.dollars, 999.5);
E.settle(s, [old, bar(300, 100, 103, 98, 100)], N + 400); a.equal(s.closed[0].reason, "وقف الخسارة"); near(s.closed[0].profit, -10.99);
a.equal(E.blocked(s, D), ""); s.closed.push(s.closed[0]); a(E.blocked(s, D).includes("2%")); a.equal(E.blocked(s, "2026-01-06"), "");
s = start(); E.settle(s, [old, bar(300, 100, 101, 99.5, 100), bar(600, 97, 98, 96, 97)], N + 700); a.equal(s.closed[0].out, 97);  // قفزة
s = start(); E.settle(s, [old, bar(300, 100, 100.5, 99.5, 100), bar(600, 101, 103, 101, 102)], N + 700); a.equal(s.closed[0].reason, "وصل الهدف");
s = start(); E.settle(s, [old, bar(300, 100, 101, 99.5, 100.5), bar(9e4, 1, 1, 1, 1, "2026-01-06")], N + 9e4); a.equal(s.closed[0].out, 100.5);
s = start(); a(E.settle(s, [old, bar(9e4, 1, 1, 1, 1, "2026-01-06")], N + 9e4).includes("انلغت")); a.equal(s.closed.length, 0);
s = start(); E.settle(s, [old, bar(300, 100, 101, 99.5, 100)], N + 400); s.open.closeAsk = N + 400;
a.equal(E.settle(s, [old, bar(300, 100, 101, 99.5, 100)], N + 450), ""); E.settle(s, [old, bar(300, 100, 101, 99.5, 100), bar(600, 100.7, 101, 90, 100)], N + 700); a.equal(s.closed[0].out, 100.7);
s = start(5); E.settle(s, [old, bar(300, 100, 101, 99.5, 100)], N + 400); near(s.open.dollars, 200);
a.throws(() => E.order(E.fresh(), "SPY", 1, 2, "سبب واضح", [bar(-9000, 1, 1, 1, 1)], N, D));
a(!E.score(s).every(x => x[1]));
const w = E.wallet(), last = { A: 10, B: 20, G: 5 };
E.trade(w, "G", 100, 5, ""); E.follow(w, ["A"], .18, last, ["A", "B"], ""); a(w.positions.G); near(w.positions.A.shares * 10, .18 * 9999.9, .1);
E.follow(w, ["B"], .18, last, ["A", "B"], ""); a(!w.positions.A && w.positions.B); E.trade(w, "B", -1e12, 20, ""); E.trade(w, "G", -1e12, 5, "");
near(w.cash, 10000 - .2 - 3 * 1.8 - 1.8, .1); a.deepEqual(w.positions, {});
console.log("OK");
