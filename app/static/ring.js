/* Live vortex ring for the Anchorline dashboard (Canvas2D, no libraries). */
(function () {
  "use strict";
  var qs = new URLSearchParams(location.search);
  var frame = document.getElementById("frame"), canvas = document.getElementById("ring"), pauseBtn = document.getElementById("pause");
  if (!frame || !canvas) return;
  var T = 12.06, N = 196, S = 41, TAU = Math.PI * 2;
  var reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  var ctx = null;
  if (!qs.has("nocanvas")) { try { ctx = canvas.getContext("2d"); } catch (e) { ctx = null; } }
  var U = .8, shift = 0, fw = 0, fh = 0, dpr = 1, px = 0, py = 0, tx = 0, ty = 0;
  var clock = 0, running = !reduced, onScreen = true, last = 0;
  var off = document.createElement("canvas"), octx = ctx ? off.getContext("2d") : null;

  function measure() {
    fw = frame.clientWidth; fh = frame.clientHeight;
    var phone = innerWidth < 768;
    U = phone ? Math.min(fw / 600, fh / 754) : Math.min(fw / 1052, fh / 754);
    shift = phone ? Math.max(0, (fh - 754 * U) / 2) : 0;
    frame.style.setProperty("--u", U + "px"); frame.style.setProperty("--shift", shift + "px");
    if (ctx) {
      dpr = Math.min(2, window.devicePixelRatio || 1);
      canvas.width = Math.round(fw * dpr); canvas.height = Math.round(fh * dpr);
      off.width = Math.max(1, Math.round(fw * .32)); off.height = Math.max(1, Math.round(fh * .32));
      draw(clock);
    }
  }
  function smooth(a, b, x) { x = Math.min(1, Math.max(0, (x - a) / (b - a))); return x * x * (3 - 2 * x); }

  var pts = new Float32Array(S * 2), L = new Float32Array(S * 2), R = new Float32Array(S * 2), order = new Array(N), ang = new Float32Array(N);
  function draw(t) {
    var w = fw, h = fh, u = U; ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, w, h);
    var phase = ((t % T) + T) % T, ph = TAU * phase / T;
    var cx = w / 2 + 34 * u + px * 14 * u, cy = -212 * u + shift + py * 10 * u, vs = 1.03 * (1 + py * .035);
    var ri = 435 * u, ro = 652 * u, spin = (TAU * 23 / (N * T)) * phase, k = .42 * (1 + .12 * Math.sin(ph));
    var minX = -cx, maxX = w - cx, minY = -cy / vs, maxY = (h - cy) / vs;
    ctx.save(); ctx.translate(cx, cy); ctx.scale(1, vs);
    var am = ctx.createRadialGradient(0, 0, ri * .94, 0, 0, ro + 32 * u);
    am.addColorStop(0, "rgba(110,165,150,0)"); am.addColorStop(.18, "rgba(110,165,150,.07)"); am.addColorStop(.8, "rgba(120,165,185,.06)"); am.addColorStop(1, "rgba(120,165,185,0)");
    ctx.fillStyle = am; ctx.beginPath(); ctx.arc(0, 0, ro + 32 * u, 0, TAU); ctx.fill();
    var body = ctx.createRadialGradient(0, 0, ri, 0, 0, ro);
    [[0, "#416e64"], [.12, "#477f70"], [.4, "#679b88"], [.7, "#8ab5a8"], [.9, "#a7c0c8"], [1, "#c5d4df"]].forEach(function (s) { body.addColorStop(s[0], s[1]); });
    var lead = ctx.createRadialGradient(0, 0, ri, 0, 0, ro);
    [[0, "#b9e4cf"], [.08, "#d1eddb"], [.28, "#e3f4e8"], [.55, "#d9eee5"], [.8, "#dcecf0"], [.94, "#eaf4f9"], [1, "#f8fcfd"]].forEach(function (s) { lead.addColorStop(s[0], s[1]); });
    var glow = octx && ("filter" in ctx);
    if (glow) { octx.setTransform(1, 0, 0, 1, 0, 0); octx.clearRect(0, 0, off.width, off.height); octx.setTransform(.32, 0, 0, .32 * vs, cx * .32, cy * .32); octx.lineWidth = 5.3 * u; octx.strokeStyle = "rgba(209,237,219,.7)"; octx.lineCap = "round"; }
    for (var i = 0; i < N; i++) { var b = TAU * i / N + spin; ang[i] = (((b + Math.PI / 2) % TAU) + TAU) % TAU; order[i] = i; }
    order.sort(function (a, b) { return ang[a] - ang[b]; });
    for (var o = 0; o < N; o++) {
      var i2 = order[o], base = TAU * i2 / N + spin, s3 = Math.sin(3 * base + ph), x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9;
      for (var s = 0; s < S; s++) {
        var q = s / 40, r = ri + (ro - ri) * q;
        var th = base + k * Math.pow(1 - q, 4.2) + .05 * k * q * q + .02 * Math.sin(Math.PI * q) * s3;
        var X = Math.cos(th) * r, Y = Math.sin(th) * r; pts[2 * s] = X; pts[2 * s + 1] = Y;
        if (X < x0) x0 = X; if (X > x1) x1 = X; if (Y < y0) y0 = Y; if (Y > y1) y1 = Y;
      }
      if (x1 < minX - 8 * u || x0 > maxX + 8 * u || y1 < minY - 8 * u || y0 > maxY + 8 * u) continue;
      for (var s4 = 0; s4 < S; s4++) {
        var a = Math.max(0, s4 - 1), c = Math.min(S - 1, s4 + 1), tx_ = pts[2 * c] - pts[2 * a], ty_ = pts[2 * c + 1] - pts[2 * a + 1], len = Math.hypot(tx_, ty_) || 1;
        var nx = -ty_ / len, ny = tx_ / len, qq = s4 / 40, hw = (.15 + 3.3 * smooth(0, .28, qq) * (1 - .25 * qq)) * u;
        L[2 * s4] = pts[2 * s4] + nx * hw; L[2 * s4 + 1] = pts[2 * s4 + 1] + ny * hw; R[2 * s4] = pts[2 * s4] - nx * hw; R[2 * s4 + 1] = pts[2 * s4 + 1] - ny * hw;
      }
      ctx.beginPath(); ctx.moveTo(L[0], L[1]);
      for (var m = 1; m < S; m++) ctx.lineTo(L[2 * m], L[2 * m + 1]);
      for (var m2 = S - 1; m2 >= 0; m2--) ctx.lineTo(R[2 * m2], R[2 * m2 + 1]);
      ctx.closePath(); ctx.fillStyle = body; ctx.fill();
      ctx.beginPath(); ctx.moveTo(R[0], R[1]); for (var m3 = 1; m3 < S; m3++) ctx.lineTo(R[2 * m3], R[2 * m3 + 1]);
      ctx.lineWidth = 1.05 * u; ctx.strokeStyle = "#305d584d"; ctx.stroke();
      ctx.beginPath(); ctx.moveTo(L[0], L[1]); for (var m4 = 1; m4 < S; m4++) ctx.lineTo(L[2 * m4], L[2 * m4 + 1]);
      ctx.lineWidth = 1.45 * u; ctx.strokeStyle = lead; ctx.stroke();
      if (glow) { octx.beginPath(); octx.moveTo(L[0], L[1]); for (var m5 = 1; m5 < S; m5++) octx.lineTo(L[2 * m5], L[2 * m5 + 1]); octx.stroke(); }
    }
    ctx.lineWidth = 1.6 * u; ctx.strokeStyle = "#8daeb77a"; ctx.beginPath(); ctx.arc(0, 0, ro, 0, TAU); ctx.stroke();
    ctx.lineWidth = 1 * u; ctx.strokeStyle = "#d1e9dc66"; ctx.beginPath(); ctx.arc(0, 0, ri, 0, TAU); ctx.stroke();
    ctx.restore();
    if (glow) { ctx.save(); ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.globalAlpha = .12; ctx.filter = "blur(" + (8 * u * dpr).toFixed(2) + "px)"; ctx.drawImage(off, 0, 0, off.width, off.height, 0, 0, canvas.width, canvas.height); ctx.restore(); }
  }
  function tick(ts) {
    requestAnimationFrame(tick);
    if (!last) last = ts; var dt = Math.min(.06, (ts - last) / 1000); last = ts;
    if (!onScreen || document.hidden || !ctx) return;
    if (running) clock += dt;
    if (!reduced) { var a = 1 - Math.exp(-3.0776 * dt); px += (tx - px) * a; py += (ty - py) * a; }
    draw(clock);
  }
  function setRunning(v) {
    running = v; pauseBtn.setAttribute("aria-label", v ? "Pause animation" : "Play animation");
    pauseBtn.querySelector("use").setAttribute("href", v ? "#i-pause" : "#i-play");
  }
  pauseBtn.addEventListener("click", function () { setRunning(!running); });
  if (!ctx) { frame.classList.add("nocanvas"); pauseBtn.disabled = true; pauseBtn.setAttribute("aria-label", "Still ring"); pauseBtn.title = "Still ring"; running = false; }
  if (reduced) setRunning(false);
  document.addEventListener("visibilitychange", function () { last = 0; });
  if ("IntersectionObserver" in window) new IntersectionObserver(function (e) { onScreen = e[0].isIntersecting; last = 0; }).observe(frame);
  addEventListener("pointermove", function (e) {
    if (reduced || !ctx) return; var r = frame.getBoundingClientRect();
    tx = Math.max(-1, Math.min(1, (e.clientX - r.left) / r.width * 2 - 1)); ty = Math.max(-1, Math.min(1, (e.clientY - r.top) / r.height * 2 - 1));
  }, { passive: true });
  document.documentElement.addEventListener("pointerleave", function () { tx = 0; ty = 0; });
  if ("ResizeObserver" in window) new ResizeObserver(measure).observe(frame); else addEventListener("resize", measure);
  measure();
  requestAnimationFrame(tick);
})();
