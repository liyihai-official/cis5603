// Two animations, both drawn from data the build produced with the project's own code:
//   1. the search on the title figure: grid A* and the simulator's triangle A* expand nodes at the same rate;
//   2. replays of the Python reference simulator (assets/replays.json), drawn on a canvas.
// Both loop while on screen, pause when scrolled away or paused by the user, and never start by
// themselves under prefers-reduced-motion.
(function () {
  "use strict";
  var reduce = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  var SVGNS = "http://www.w3.org/2000/svg";

  function css(name) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim(); }

  // ------------------------------------------------------------------ 1. search on the title figure
  (function search() {
    var svg = document.getElementById("fig-navmesh");
    var dataEl = document.getElementById("search-data");
    var btn = document.querySelector("[data-search-play]");
    if (!svg || !dataEl || !btn) return;
    var data = JSON.parse(dataEl.textContent);
    var layers = {
      grid: svg.querySelector('.search-layer[data-panel="grid"]'),
      mesh: svg.querySelector('.search-layer[data-panel="mesh"]')
    };
    // Each panel loops on its own: expand one node per step, show the finished search, start over.
    // The triangle search has far fewer nodes, so it steps more slowly to stay readable; the counters
    // under the figure give the node counts.
    var playing = false, userPaused = false, visible = false;

    function setCount(panel, v) {
      document.querySelectorAll('[data-count="' + panel + '"]').forEach(function (el) { el.textContent = v; });
    }
    function addCell(i) {
      var c = data.grid[i], r = document.createElementNS(SVGNS, "rect");
      r.setAttribute("x", c[0]); r.setAttribute("y", c[1]);
      r.setAttribute("width", data.cell); r.setAttribute("height", data.cell);
      r.setAttribute("class", "visited");
      layers.grid.appendChild(r);
    }
    function addTri(i) {
      var p = document.createElementNS(SVGNS, "polygon");
      p.setAttribute("points", data.mesh[i].map(function (q) { return q.join(","); }).join(" "));
      p.setAttribute("class", "visited");
      layers.mesh.appendChild(p);
    }

    function runner(panel, nodes, add, stepMs, holdMs) {
      var k = 0, timer = null;
      function reset() {
        k = 0;
        layers[panel].textContent = "";
        svg.classList.add("searching-" + panel);
        svg.classList.remove(panel + "-done");
        setCount(panel, 0);
      }
      function step() {
        timer = null;
        if (!playing) return;
        if (k >= nodes.length) reset();       // the hold at the end is over: start again
        else {
          add(k);
          k += 1;
          setCount(panel, k);
          if (k === nodes.length) svg.classList.add(panel + "-done");
        }
        timer = setTimeout(step, k >= nodes.length ? holdMs : stepMs);
      }
      return {
        start: function () { if (!svg.classList.contains("searching-" + panel)) reset(); step(); },
        stop: function () { clearTimeout(timer); timer = null; }
      };
    }
    var runners = [runner("grid", data.grid, addCell, 45, 1800), runner("mesh", data.mesh, addTri, 110, 1800)];

    function label() {
      btn.innerHTML = playing
        ? '❚❚ <span lang="en">Pause</span><span lang="zh">暂停</span>'
        : '▶ <span lang="en">Play the search</span><span lang="zh">播放搜索过程</span>';
    }
    function setPlaying(p) {
      if (p === playing) return;
      playing = p;
      runners.forEach(function (r) { r.stop(); if (p) r.start(); });
      label();
    }
    btn.addEventListener("click", function () {
      userPaused = playing;
      setPlaying(!playing);
    });
    // loop while the figure is on screen; pause when it leaves; never start by itself under reduced motion
    if (!reduce && "IntersectionObserver" in window) {
      new IntersectionObserver(function (es) {
        es.forEach(function (e) {
          visible = e.isIntersecting;
          setPlaying(visible && !userPaused);
        });
      }, { threshold: 0.4 }).observe(svg);
    }
  })();

  // ------------------------------------------------------------------ 2. simulator replays
  (function replay() {
    var fig = document.getElementById("replay");
    if (!fig) return;
    var canvas = fig.querySelector("canvas");
    var ctx = canvas.getContext("2d");
    var playBtn = fig.querySelector(".rp-play");
    var seek = fig.querySelector(".rp-seek");
    var label = fig.querySelector(".rp-loop");
    var speedBtn = fig.querySelector(".rp-speed");
    var tabs = fig.querySelectorAll("[data-scene][role=tab]");
    var LOOPS_PER_SEC = 22.4;              // "Faster" game speed
    var SPEEDS = [1, 2, 4];
    var scenes = null, scene = null, t = 0, playing = false, speedIx = 1, last = 0, endAt = 0;   // starts at 2×
    var userPaused = false, visible = false, HOLD_MS = 1500;
    var view = null, colors = null;

    function readColors() {
      colors = {
        g0: css("--c-blue"), g1: css("--c-verm"), hold: css("--ink-3"), idle: css("--ink-3"),
        ink: css("--ink"), ink3: css("--ink-3"), rule: css("--rule"), paper: css("--paper"), paper2: css("--paper-2")
      };
    }

    function decode(s) {
      // tracks: per unit, (x, y) in 1/q cell, each loop as a difference from the previous one
      s.pos = s.tracks.map(function (tr) {
        var out = new Float32Array(tr.length), x = 0, y = 0;
        for (var i = 0; i < tr.length; i += 2) {
          x += tr[i]; y += tr[i + 1];
          out[i] = x / s.q; out[i + 1] = y / s.q;
        }
        return out;
      });
      return s;
    }

    function layout() {
      var w = fig.querySelector(".replay-stage").clientWidth;
      var b = scene.box, pad = 2;
      var x0 = b[0] - pad, x1 = b[2] + pad, y0 = b[1] - pad, y1 = b[3] + pad;
      var ww = x1 - x0, hh = y1 - y0;
      var aspect = Math.min(0.62, Math.max(0.36, hh / ww));   // keep the stage a calm landscape shape
      if (hh / ww < aspect) { var dh = ww * aspect - hh; y0 -= dh / 2; y1 += dh / 2; hh = y1 - y0; }
      else if (hh / ww > aspect) { var dw = hh / aspect - ww; x0 -= dw / 2; x1 += dw / 2; ww = x1 - x0; }
      var h = Math.round(w * hh / ww), dpr = window.devicePixelRatio || 1;
      canvas.style.height = h + "px";
      canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
      view = { x0: x0, y1: y1, s: w / ww, dpr: dpr, w: w, h: h };
    }

    function X(x) { return (x - view.x0) * view.s; }
    function Y(y) { return (view.y1 - y) * view.s; }   // y up, as on the game's minimap

    function at(u, f) {
      // f is a game loop; positions are stored every `stride` loops and interpolated in between
      var p = scene.pos[u], g = f / scene.stride, i = Math.floor(g), a = g - i, n = p.length / 2 - 1;
      if (i >= n) { i = n; a = 0; }
      var x = p[2 * i], y = p[2 * i + 1];
      if (a > 0) { x += (p[2 * i + 2] - x) * a; y += (p[2 * i + 3] - y) * a; }
      return [x, y];
    }

    function draw() {
      if (!scene || !view) return;
      var c = ctx, s = view.s;
      c.setTransform(view.dpr, 0, 0, view.dpr, 0, 0);
      c.fillStyle = colors.paper2; c.fillRect(0, 0, view.w, view.h);
      // a light grid every 2 cells
      c.strokeStyle = colors.rule; c.lineWidth = 0.5; c.beginPath();
      for (var gx = Math.ceil(view.x0 / 2) * 2; X(gx) < view.w; gx += 2) { c.moveTo(X(gx), 0); c.lineTo(X(gx), view.h); }
      for (var gy = Math.floor(view.y1 / 2) * 2; Y(gy) < view.h; gy -= 2) { c.moveTo(0, Y(gy)); c.lineTo(view.w, Y(gy)); }
      c.stroke();
      // pylons
      c.fillStyle = colors.ink3; c.globalAlpha = 0.55;
      scene.rects.forEach(function (r) { c.fillRect(X(r[0]), Y(r[3]), (r[2] - r[0]) * s, (r[3] - r[1]) * s); });
      c.globalAlpha = 1;
      // order targets
      c.strokeStyle = colors.ink; c.lineWidth = 1.2;
      scene.targets.forEach(function (p) {
        var x = X(p[0]), y = Y(p[1]), k = 5;
        c.beginPath(); c.moveTo(x - k, y); c.lineTo(x + k, y); c.moveTo(x, y - k); c.lineTo(x, y + k); c.stroke();
      });
      // trails over the last 40 loops
      var from = Math.max(0, Math.floor(t) - 40);
      c.lineWidth = 1; c.globalAlpha = 0.35;
      scene.units.forEach(function (u, k) {
        if (u.role === "hold") return;
        c.strokeStyle = colors[u.role] || colors.idle;
        c.beginPath();
        for (var f = from; f <= t; f += scene.stride) { var q = at(k, f); f === from ? c.moveTo(X(q[0]), Y(q[1])) : c.lineTo(X(q[0]), Y(q[1])); }
        var e = at(k, t); c.lineTo(X(e[0]), Y(e[1]));
        c.stroke();
      });
      c.globalAlpha = 1;
      // units at their true radius
      scene.units.forEach(function (u, k) {
        var q = at(k, t);
        c.beginPath(); c.arc(X(q[0]), Y(q[1]), Math.max(2, u.r * s - 0.5), 0, 2 * Math.PI);
        if (u.role === "hold") {
          c.fillStyle = colors.paper; c.fill();
          c.lineWidth = 2; c.strokeStyle = colors.hold; c.stroke();
        } else {
          c.fillStyle = colors[u.role] || colors.idle; c.globalAlpha = 0.88; c.fill(); c.globalAlpha = 1;
          c.lineWidth = 1; c.strokeStyle = colors.paper; c.stroke();
        }
      });
      seek.value = Math.round(t);
      label.textContent = "loop " + Math.round(t) + " / " + scene.loops;
    }

    function setPlaying(p) {
      var wasPlaying = playing;
      playing = p;
      playBtn.textContent = p ? "❚❚" : "▶";
      playBtn.setAttribute("aria-label", p ? "pause" : "play");
      if (p && !wasPlaying) { last = 0; requestAnimationFrame(tick); }
    }

    function tick(now) {
      if (!playing) return;
      if (last && !endAt) t += (now - last) / 1000 * LOOPS_PER_SEC * SPEEDS[speedIx];
      last = now;
      if (t >= scene.loops) {                 // hold the last loop for a moment, then start the scene again
        t = scene.loops;
        if (!endAt) endAt = now;
        else if (now - endAt > HOLD_MS) { t = 0; endAt = 0; }
      }
      draw();
      requestAnimationFrame(tick);
    }

    function choose(key, autoplay) {
      scene = scenes.filter(function (s) { return s.key === key; })[0];
      tabs.forEach(function (b) { b.setAttribute("aria-selected", String(b.getAttribute("data-scene") === key)); });
      fig.querySelectorAll(".replay-rule").forEach(function (p) { p.hidden = p.getAttribute("data-scene") !== key; });
      seek.max = scene.loops;
      t = 0;
      endAt = 0;
      layout();
      draw();
      setPlaying(!!autoplay && !reduce && !userPaused);
    }

    playBtn.addEventListener("click", function () {
      if (!scene) return;
      if (!playing && t >= scene.loops) { t = 0; endAt = 0; }
      userPaused = playing;
      setPlaying(!playing);
    });
    seek.addEventListener("input", function () { t = +seek.value; endAt = 0; userPaused = true; setPlaying(false); draw(); });
    speedBtn.addEventListener("click", function () {
      speedIx = (speedIx + 1) % SPEEDS.length;
      speedBtn.textContent = SPEEDS[speedIx] + "×";
    });
    tabs.forEach(function (b) { b.addEventListener("click", function () { if (scenes) { userPaused = false; choose(b.getAttribute("data-scene"), true); } }); });
    window.addEventListener("resize", function () { if (scene) { layout(); draw(); } });
    if (window.matchMedia) matchMedia("(prefers-color-scheme: dark)").addEventListener("change", function () { readColors(); draw(); });

    readColors();
    fetch(fig.getAttribute("data-src")).then(function (r) { return r.json(); }).then(function (d) {
      scenes = d.scenes.map(decode);
      choose(scenes[0].key, false);
      // start playing the first time the figure comes into view; pause when it leaves
      if ("IntersectionObserver" in window) {
        new IntersectionObserver(function (es) {
          es.forEach(function (e) {
            visible = e.isIntersecting;
            if (visible && !userPaused && !reduce) { if (!playing) setPlaying(true); }
            else if (!visible && playing) setPlaying(false);
          });
        }, { threshold: 0.5 }).observe(canvas);
      }
    });
  })();
})();
