// رسالة الانتظار + منع الضغط مرتين
addEventListener("submit", () => {
  const wait = document.getElementById("wait");
  if (!wait) return;   // نسخة التلفون ما بيها
  wait.style.display = "block";
  setTimeout(() => document.querySelectorAll("button").forEach(b => b.disabled = true));
});
addEventListener("pageshow", e => { if (e.persisted) location.reload(); });
document.querySelectorAll(".card").forEach(c => c.onclick = () =>
  c.setAttribute("aria-expanded", c.getAttribute("aria-expanded") !== "true"));

const dataOf = id => { const el = document.getElementById(id); return el && JSON.parse(el.textContent); };
const askLink = q => (window.ASK || "/assistant") + "?q=" + encodeURIComponent(q);

// ---------- المقترحات ----------
const ideas = dataOf("ideas-data");
if (ideas) {
  const all = ideas.general.map(q => [q, "عام"]);
  for (const [name, group] of ideas.assets) for (const t of ideas.templates) all.push([t.replace("{}", name), group]);
  const list = document.getElementById("ideas"), find = document.getElementById("find"),
        group = document.getElementById("group"), more = document.getElementById("more"),
        count = document.getElementById("count");
  let shown = 30, order = all;
  const draw = () => {
    const words = find.value.trim().toLowerCase().split(/\s+/);
    const hit = order.filter(([q, g]) => (!group.value || g === group.value) && words.every(w => q.toLowerCase().includes(w)));
    count.textContent = hit.length ? (hit.length === all.length ? "" : hit.length + " مقترح") : "ماكو مقترح بهالكلمات. جرب كلمة أقصر أو اسم سهم مثل AAPL.";
    list.replaceChildren(...hit.slice(0, shown).map(([q]) => {
      const li = document.createElement("li"), a = document.createElement("a");
      a.textContent = q; a.href = askLink(q); li.append(a); return li;
    }));
    more.hidden = hit.length <= shown;
  };
  find.oninput = group.onchange = () => { shown = 30; draw(); };
  more.onclick = () => { shown += 30; draw(); };
  document.getElementById("shuffle").onclick = () => {
    order = all.map(x => [Math.random(), x]).sort((a, b) => a[0] - b[0]).map(x => x[1]); shown = 30; draw();
  };
  draw();
}

// ---------- مدينة السوق ثلاثية الأبعاد ----------
const city = dataOf("city-data");
if (city) {
  const canvas = document.getElementById("city"), g = canvas.getContext("2d"), tip = document.getElementById("tip");
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  // كل نوع بحي: [العمود، الصف، عدد الأعمدة]
  const plots = { "أسهم": [-6.6, -3.75, 6], "معادن وطاقة": [3.6, -4.5, 4], "عملات": [3.6, -.75, 4], "عملات رقمية": [3.6, 3, 4] };
  const seen = {}, floors = {};
  const towers = city.map(t => {
    const [px, pz, cols] = plots[t.group] || plots["أسهم"], n = seen[t.group] = (seen[t.group] ?? -1) + 1;
    const x = px + (n % cols) * 1.5, z = pz + Math.floor(n / cols) * 1.5;
    const f = floors[t.group] ??= { x0: px - .8, z0: pz - .8, x1: px + cols * 1.5 - .7, z1: z };
    f.z1 = Math.max(f.z1, z + .8);
    return { ...t, x, z, h: calm ? 1 : 0 };
  });
  let last = 0;
  let mode = "year", angle = -.55, target = null, W = 0, H = 0, mouse = null, hot = null, visible = true, busy = false;
  const born = performance.now();
  const height = v => .25 + Math.min(4.6, Math.sqrt(Math.abs(v)) * (mode === "day" ? 14 : mode === "month" ? 8 : 5));

  const project = (x, y, z) => {
    const c = Math.cos(angle), s = Math.sin(angle), tilt = .56;
    const X = x * c - z * s, Z = x * s + z * c;
    const Y = y * Math.cos(tilt) - Z * Math.sin(tilt), D = Z * Math.cos(tilt) + y * Math.sin(tilt);
    const k = Math.min(W / 21, H / 13.5) * 22 / (22 - D);
    return [W / 2 + X * k, H * .53 - Y * k, D];
  };
  const face = (pts, fill) => {
    let area = 0;
    pts.forEach((p, i) => { const q = pts[(i + 1) % pts.length]; area += p[0] * q[1] - q[0] * p[1]; });
    if (area <= 0) return null;           // وجه من الخلف، ما نرسمه
    const path = new Path2D();
    pts.forEach((p, i) => i ? path.lineTo(p[0], p[1]) : path.moveTo(p[0], p[1]));
    path.closePath(); g.fillStyle = fill; g.fill(path); g.strokeStyle = fill; g.lineWidth = .6; g.stroke(path);
    return path;
  };
  const box = (x0, x1, y0, y1, z0, z1, [top, side, dark]) => {
    const p = (x, y, z) => project(x, y, z);
    return [
      face([p(x0, y0, z1), p(x0, y1, z1), p(x1, y1, z1), p(x1, y0, z1)], side),
      face([p(x1, y0, z0), p(x1, y1, z0), p(x0, y1, z0), p(x0, y0, z0)], side),
      face([p(x1, y0, z1), p(x1, y1, z1), p(x1, y1, z0), p(x1, y0, z0)], dark),
      face([p(x0, y0, z0), p(x0, y1, z0), p(x0, y1, z1), p(x0, y0, z1)], dark),
      face([p(x0, y1, z1), p(x0, y1, z0), p(x1, y1, z0), p(x1, y1, z1)], top)
    ].filter(Boolean);
  };
  const UP = ["#ffe09a", "#f0b63f", "#c98d1d"], DOWN = ["#c3d3f5", "#8fa9df", "#6a87c6"], HOT = ["#fff", "#ffe9bd", "#ffcf6b"];

  function frame(t) {
    let moving = false;
    const step = Math.min(6, last ? (t - last) / 16.7 : 1); last = t;   // نفس السرعة على كل الأجهزة
    if (target !== null) { angle += (target - angle) * (1 - .82 ** step); if (Math.abs(target - angle) > .002) moving = true; else target = null; }
    else if (!calm && !touched && t - born < 14000) { angle += .0022 * step; moving = true; }  // تدور شوي بالبداية وتوقف
    towers.forEach((b, i) => {
      if (t - born < i * 14 && !calm) { moving = true; return; }
      const goal = height(b.change[mode]);
      b.h = calm ? goal : b.h + (goal - b.h) * (1 - .87 ** step);
      if (Math.abs(goal - b.h) > .01) moving = true;
    });
    g.clearRect(0, 0, W, H);
    for (const f of Object.values(floors)) box(f.x0, f.x1, -.35, 0, f.z0, f.z1, ["#0f3274", "#0c2a63", "#092150"]);
    const order = [...towers].sort((a, b) => project(a.x, 0, a.z)[2] - project(b.x, 0, b.z)[2]);
    let next = null;
    for (const b of order) {
      const paint = b === hot ? HOT : b.change[mode] >= 0 ? UP : DOWN;
      const paths = box(b.x - .5, b.x + .5, 0, b.h, b.z - .5, b.z + .5, paint);
      if (mouse && paths.some(p => g.isPointInPath(p, mouse[0] * dpr, mouse[1] * dpr))) next = b;
    }
    g.textAlign = "center"; g.direction = "rtl"; g.font = (W < 500 ? "600 13px" : "600 16px") + " 'Segoe UI',Tahoma";
    const signs = [];
    for (const [name, f] of Object.entries(floors)) {
      // اللوحة برا المدينة، على الطرف الخارجي للحي
      const [x, y] = project(name === "أسهم" ? f.x0 - 1.3 : f.x1 + 1.5, 0, (f.z0 + f.z1) / 2);
      signs.push({ name, x, y, w: g.measureText(name).width + 18 });
    }
    // لوحات الأسماء: ما تطلع من الشاشة وما تركب وحدة فوق وحدة
    signs.sort((a, b) => b.y - a.y).forEach((s, i) => {
      s.x = Math.max(s.w / 2 + 2, Math.min(W - s.w / 2 - 2, s.x)); s.y = Math.min(H - 16, s.y);
      for (const o of signs.slice(0, i)) if (Math.abs(o.x - s.x) < (o.w + s.w) / 2 && Math.abs(o.y - s.y) < 30) s.y = o.y - 30;
      g.fillStyle = "#0c2a63"; g.fillRect(s.x - s.w / 2, s.y - 13, s.w, 26);
      g.fillStyle = "#fff"; g.textBaseline = "middle"; g.fillText(s.name, s.x, s.y);
    });
    if (next !== hot) { hot = next; moving = true; canvas.style.cursor = hot ? "pointer" : ""; }
    tip.style.display = hot ? "block" : "none";
    if (hot) {
      const [x, y] = project(hot.x, hot.h, hot.z), v = hot.change[mode] * 100;
      tip.style.left = Math.max(95, Math.min(W - 95, x)) + "px"; tip.style.top = Math.max(55, y) + "px";
      tip.innerHTML = "<b></b> <bdi></bdi>";
      tip.firstChild.textContent = hot.name; tip.lastChild.textContent = (v >= 0 ? "+" : "") + v.toFixed(1) + "%";
      tip.lastChild.className = v >= 0 ? "up" : "down";
    }
    busy = moving && visible;
    if (!busy) last = 0;
    if (busy) requestAnimationFrame(frame);
  }
  const wake = () => { if (!busy) { busy = true; requestAnimationFrame(frame); } };
  let dpr = 1, drag = null, touched = false, dragged = false;
  const at = e => { const r = canvas.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  let before = null;
  canvas.onpointerdown = e => { before = hot; mouse = at(e); wake(); drag = [e.clientX, angle]; dragged = false; touched = true; canvas.setPointerCapture(e.pointerId); };
  canvas.onpointermove = e => {
    mouse = at(e);
    if (drag) { const d = e.clientX - drag[0]; if (Math.abs(d) > 5) dragged = true; target = calm ? null : drag[1] - d * .008; if (calm) angle = drag[1] - d * .008; }
    wake();
  };
  canvas.onpointerup = e => {
    // بالماوس ضغطة وحدة. باللمس: الأولى تبين الاسم، والثانية تفتح السؤال
    if (drag && !dragged && hot && hot === before) location.href = askLink("حلل لي " + hot.name + ": اليومي والشهري والسنوي");
    drag = null; mouse = at(e); wake();
  };
  canvas.onpointerleave = canvas.onpointercancel = e => { drag = null; if (e.pointerType === "mouse") mouse = null; wake(); };
  document.querySelectorAll(".tabs button").forEach(b => b.onclick = () => {
    mode = b.dataset.mode;
    document.querySelectorAll(".tabs button").forEach(x => x.setAttribute("aria-pressed", x === b));
    wake();
  });
  new ResizeObserver(() => {
    dpr = Math.min(2, devicePixelRatio || 1); W = canvas.clientWidth; H = canvas.clientHeight;
    canvas.width = W * dpr; canvas.height = H * dpr; g.setTransform(dpr, 0, 0, dpr, 0, 0); wake();
  }).observe(canvas);
  new IntersectionObserver(([e]) => { visible = e.isIntersecting; if (visible) wake(); }).observe(canvas);
}
