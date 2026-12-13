"""Charts for the project page, computed from the result files in this repository.

Every number drawn here is read from a file that is in the repository (or, for two Python profiles,
copied from the report with its source named below), so the page is rebuilt from the same data as the
report. Run through build.py; each function returns an inline <svg> string.
"""
import csv
import heapq
import json
import math
import statistics as st
import sys
from pathlib import Path

from svg import Fig, Lin, Log, num

REPO = Path(__file__).resolve().parents[1]
PART1_CSV = REPO / "lg_lacam_parallel" / "bench_lg_parallel.csv"
SC2_PERF = REPO / "sc2_pathing" / "data_perf"
PERF_PAGE = REPO / "sim_cpp" / "bench_results" / "perf_page_20261125"
REALMAP = REPO / "sim_cpp" / "bench_results" / "realmap_final" / "realmap.json"
BUDGET_MS = 44.6   # ms per game loop at "Faster" speed (22.4 loops per real second)


def text_w(t, px=12.5):
    """Rough width of a label: CJK characters are about one em, Latin about half."""
    return sum(px if ord(ch) > 0x2E80 else px * 0.5 for ch in t)


def spread(items, gap):
    """Move end-of-line labels apart vertically: items are (y, payload, cls); returns them in y order."""
    items = sorted(items, key=lambda t: t[0])
    ys = [t[0] for t in items]
    for i in range(1, len(ys)):
        ys[i] = max(ys[i], ys[i - 1] + gap)
    shift = (sum(t[0] for t in items) - sum(ys)) / len(ys)   # keep the group centred on the data
    return [(y + shift, t[1], t[2]) for y, t in zip(ys, items)]


def _json(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))


# ------------------------------------------------------------------ 0. grid vs. navigation mesh
def toy_map():
    """A synthetic map (not game data): blocks, a few staircase walls that become 45-degree edges in the
    mesh, and narrow passages, so that both searches have something to do."""
    w, h = 48, 28
    W = [[True] * w for _ in range(h)]
    for x in range(w):
        W[0][x] = W[h - 1][x] = False
    for y in range(h):
        W[y][0] = W[y][w - 1] = False
    blocks = [(8, 4, 11, 17), (8, 20, 20, 23), (16, 8, 22, 12), (25, 15, 28, 27), (31, 1, 34, 10),
              (36, 14, 44, 17), (40, 17, 43, 23), (14, 13, 17, 17)]
    for x0, y0, x1, y1 in blocks:
        for y in range(y0, y1):
            for x in range(x0, x1):
                W[y][x] = False
    stairs = [(20, 3, 7, 1, 3), (29, 17, 6, -1, 3), (36, 4, 8, 1, 2)]   # x0, y0, steps, direction, thickness
    for x0, y0, n, dx, th in stairs:
        for k in range(n):
            for t in range(th):
                x = x0 + dx * k + t
                if 0 < y0 + k < h - 1 and 0 < x < w - 1:
                    W[y0 + k][x] = False
    return W, (3, 3), (45, 24)


def grid_astar(W, s, g):
    h, w = len(W), len(W[0])
    D = math.sqrt(2)

    def hfun(p):
        dx, dy = abs(p[0] - g[0]), abs(p[1] - g[1])
        return (dx + dy) + (D - 2) * min(dx, dy)

    best, came, heap = {s: 0.0}, {}, [(hfun(s), 0.0, s)]
    order = []                       # cells in the order A* expands them (for the animation)
    while heap:
        _, c, p = heapq.heappop(heap)
        if p == g:
            break
        if c > best[p]:
            continue
        order.append(p)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if dx == dy == 0:
                    continue
                q = (p[0] + dx, p[1] + dy)
                if not (0 <= q[0] < w and 0 <= q[1] < h) or not W[q[1]][q[0]]:
                    continue
                if dx and dy and not (W[p[1]][q[0]] and W[q[1]][p[0]]):
                    continue
                nc = c + (D if dx and dy else 1.0)
                if nc < best.get(q, math.inf):
                    best[q], came[q] = nc, p
                    heapq.heappush(heap, (nc + hfun(q), nc, q))
    path, p = [g], g
    while p != s:
        p = came[p]
        path.append(p)
    return path[::-1], len(best), order


def navmesh():
    """Grid A* next to the simulator's own triangle A* + funnel (sc2_pathing/sim/navmesh.py)."""
    sys.path.insert(0, str(REPO / "sc2_pathing"))
    from sim.navmesh import NavMesh, extract_loops, simplify_loop

    W, s, g = toy_map()
    h, w = len(W), len(W[0])
    gpath, expanded, gorder = grid_astar(W, s, g)
    mesh = NavMesh(W, [simplify_loop(lp) for lp in extract_loops(W)])
    start, goal = (s[0] + 0.5, s[1] + 0.5), (g[0] + 0.5, g[1] + 0.5)
    # record the triangles the simulator's own A* pops, without touching its code
    popped, real_pop = [], heapq.heappop

    def logging_pop(heap):
        item = real_pop(heap)
        popped.append(item)
        return item
    heapq.heappop = logging_pop
    try:
        pts, corr = mesh.path_corridor(start, goal, 0.375)
    finally:
        heapq.heappop = real_pop
    torder = []
    for _, gcost, t in popped:          # same order and staleness test as navmesh.py
        if t not in torder:
            torder.append(t)
    walk_cells = sum(map(sum, W))
    n_tri = len(mesh.tv)
    in_corr = set(corr["tris"]) if corr else set()

    GAP, TOP = 24, 30
    S = (768 - GAP) / 2 / w   # px per cell: the two panels fill the 768 px content width
    PW, PH = w * S, h * S     # one panel
    f = Fig(2 * PW + GAP, PH + TOP + 4, "fig-navmesh", "chart navmesh")
    for k in range(2):
        ox = k * (PW + GAP)
        X = lambda x, ox=ox: ox + x * S
        Y = lambda y: TOP + (h - y) * S      # y axis up, as on the game's minimap
        if k == 0:
            for x in range(w + 1):
                f.line(X(x), Y(0), X(x), Y(h), "cell")
            for y in range(h + 1):
                f.line(X(0), Y(y), X(w), Y(y), "cell")
        else:
            for t, v in enumerate(mesh.tv):
                poly = [(X(mesh.P[i][0]), Y(mesh.P[i][1])) for i in v]
                f.poly(poly, "tri corridor" if t in in_corr else "tri", closed=True)
        for y in range(h):
            for x in range(w):
                if not W[y][x]:
                    f.rect(X(x), Y(y + 1), S, S, "wall")
        f.add(f'<g class="search-layer" data-panel="{"grid" if k == 0 else "mesh"}"></g>')
        if k == 0:
            f.poly([(X(p[0] + 0.5), Y(p[1] + 0.5)) for p in gpath], "route grid-route")
        else:
            path = [start] + pts
            f.poly([(X(p[0]), Y(p[1])) for p in path], "route mesh-route")
        f.marker("o", X(start[0]), Y(start[1]), 3.4, "endpt")
        f.marker("*", X(goal[0]), Y(goal[1]), 3.4, "endpt")
        if k == 0:
            f.text(ox, 14, f"(a) 8-connected grid A* · {walk_cells} walkable cells",
                   f"(a) 8 连通网格 A* · {walk_cells} 个可走格子", cls="panel")
        else:
            f.text(ox, 14, f"(b) triangle A* + funnel · {n_tri} triangles",
                   f"(b) 三角形 A* + 漏斗 · {n_tri} 个三角形", cls="panel")
    X0 = lambda x: x * S
    X1 = lambda x: PW + GAP + x * S
    Y = lambda y: TOP + (h - y) * S
    anim = dict(
        cell=S,
        grid=[[X0(c[0]), Y(c[1] + 1)] for c in gorder],
        mesh=[[[round(X1(mesh.P[i][0]), 1), round(Y(mesh.P[i][1]), 1)] for i in mesh.tv[t]] for t in torder],
    )
    info = dict(cells=walk_cells, triangles=n_tri, corridor=len(in_corr), expanded=expanded,
                grid_pops=len(gorder), mesh_pops=len(torder))
    script = '<script type="application/json" id="search-data">' + json.dumps(anim, separators=(",", ":")) + "</script>"
    return f.svg() + script, info


# ------------------------------------------------------------------ 1. Part 1: speedup and cost
MAPS = [("maze-128-128-10", "maze"), ("room-64-64-8", "room"), ("random-64-64-10", "random")]
BATCHES = [16, 64, 256]
THREADS = [1, 2, 4, 8]
B_STYLE = {16: ("c-blue", "o", ""), 64: ("c-orange", "s", "dash"), 256: ("c-green", "^", "dot")}
M_STYLE = {"maze": ("c-blue", "o", ""), "room": ("c-verm", "s", "dash"), "random": ("c-green", "^", "dot")}


def _part1():
    D = {}
    with open(PART1_CSV, newline="") as fh:
        for r in csv.DictReader(fh):
            assert r["solved"] == "1" and r["agents"] == "1000"
            D[(r["map"], int(r["scen"]), int(r["threads"]), int(r["batch"]))] = r
    return D


def part1_numbers():
    """Values quoted in the page text, computed from the CSV (medians over 5 scenarios)."""
    D = _part1()
    out = {}
    for m, short in MAPS:
        S = sorted({k[1] for k in D if k[0] == m})
        base = [D[(m, s, 1, 1)] for s in S]
        out[short] = dict(
            total_s=st.median(float(r["comp_time_ms"]) for r in base) / 1000,
            guide_pct=st.median(100 * float(r["lg_construct_ms"]) / float(r["comp_time_ms"]) for r in base),
            astar_pct=st.median(100 * float(r["lg_astar_ms"]) / float(r["lg_construct_ms"]) for r in base),
            table_pct=st.median(100 * float(r["lg_table_update_ms"]) / float(r["lg_construct_ms"]) for r in base),
            pibt_pct=st.median(100 * float(r["pibt_ms"]) / float(r["comp_time_ms"]) for r in base),
            speedup8={b: st.median(float(D[(m, s, 1, b)]["comp_time_ms"]) / float(D[(m, s, 8, b)]["comp_time_ms"])
                                   for s in S) for b in BATCHES},
            cost={b: st.median(100 * (float(D[(m, s, 1, b)]["sum_of_costs"]) / float(D[(m, s, 1, 1)]["sum_of_costs"]) - 1)
                               for s in S) for b in BATCHES},
        )
    out["runs"] = len(D)
    return out


def part1():
    D = _part1()
    PW, PH, GAP = 140, 176, 34
    L, T = 44, 52
    f = Fig(L + 3 * (PW + GAP) + 186 + 16, T + PH + 46, "fig-part1")
    ys = Lin(0, 8, T + PH, T)
    # legend for (a)-(c)
    lx = L
    for b in BATCHES:
        c, mk, ls = B_STYLE[b]
        f.line(lx, 12, lx + 22, 12, f"ln {c} {ls}")
        f.marker(mk, lx + 11, 12, 3, c)
        f.text(lx + 28, 12, f"batch B = {b}", f"批大小 B = {b}", cls="legend", base="middle")
        lx += 118
    f.line(lx, 12, lx + 22, 12, "ln ideal")
    f.text(lx + 28, 12, "ideal", "理想线性", cls="legend", base="middle")
    for k, (m, short) in enumerate(MAPS):
        ox = L + k * (PW + GAP)
        xs = Lin(1, 8, ox + 8, ox + PW - 8)
        S = sorted({kk[1] for kk in D if kk[0] == m})
        # shared y axis: tick labels only on the first panel
        f.yaxis(ys, [0, 2, 4, 6, 8], ox, ox + PW, fmt=(lambda v: f"{v:g}×" if v else "0") if k == 0 else (lambda v: ""),
                label=("speedup over 1 thread, same B", "相对同批大小 1 线程的加速比") if k == 0 else None)
        f.xaxis(xs, THREADS, T + PH, label=("threads", "线程数"), x_end=(ox, ox + PW))
        f.text(ox + 8, T + 4, short, cls="panel")
        f.line(xs(1), ys(1), xs(8), ys(8), "ln ideal")
        ends = []
        for b in BATCHES:
            c, mk, ls = B_STYLE[b]
            pts = []
            for t in THREADS:
                v = [float(D[(m, s, 1, b)]["comp_time_ms"]) / float(D[(m, s, t, b)]["comp_time_ms"]) for s in S]
                x, y = xs(t), ys(st.median(v))
                f.line(x, ys(min(v)), x, ys(max(v)), f"whisker {c}")
                pts.append((x, y))
            f.poly(pts, f"ln {c} {ls}")
            for x, y in pts:
                f.marker(mk, x, y, 2.8, c)
            ends.append((pts[-1][1], st.median(float(D[(m, s, 1, b)]["comp_time_ms"]) /
                                               float(D[(m, s, 8, b)]["comp_time_ms"]) for s in S), c))
        for y, v, c in spread(ends, 13):
            f.text(xs(8) + 7, y, f"{v:.2f}", cls=f"val {c}", base="middle")
    # (d) cost
    ox = L + 3 * (PW + GAP) + 16
    CW = 170
    yc = Lin(-5, 35, T + PH, T)
    xc = Lin(0, 2, ox + 18, ox + CW - 18)
    f.yaxis(yc, [-5, 0, 10, 20, 30], ox, ox + CW, fmt=lambda v: f"{v:+g}%" if v else "0",
            label=("sum of costs vs. original", "解的总代价相对原版"))
    f.xaxis(xc, [0, 1, 2], T + PH, labels=[str(b) for b in BATCHES], label=("batch size B", "批大小 B"),
            x_end=(ox, ox + CW))
    f.line(ox, yc(0), ox + CW, yc(0), "axis")
    for i, (m, short) in enumerate(MAPS):
        c, mk, ls = M_STYLE[short]
        S = sorted({kk[1] for kk in D if kk[0] == m})
        pts = []
        for j, b in enumerate(BATCHES):
            v = [100 * (float(D[(m, s, 1, b)]["sum_of_costs"]) / float(D[(m, s, 1, 1)]["sum_of_costs"]) - 1) for s in S]
            x = xc(j) + (i - 1) * 5
            f.line(x, yc(min(v)), x, yc(max(v)), f"whisker {c}")
            pts.append((x, yc(st.median(v))))
        f.poly(pts, f"ln {c} {ls}")
        for x, y in pts:
            f.marker(mk, x, y, 2.8, c)
        lx = ox + sum(14 + 4 + text_w(m2) + 12 for _, m2 in MAPS[:i])
        f.line(lx, 12, lx + 14, 12, f"ln {c} {ls}")
        f.marker(mk, lx + 7, 12, 2.6, c)
        f.text(lx + 18, 12, short, cls="legend", base="middle")
    return f.svg()


# ------------------------------------------------------------------ 2. StarCraft II time per loop
def sc2_timing():
    rows = []
    for n in (100, 200, 400, 800, 1200, 1600, 2000):
        r = _json(SC2_PERF / f"battle_n{n}.json")["rec"]
        tot = round(st.median(x["mine"] + x["theirs"] for x in r if x["phase"] == "idle"))
        sel = {   # same phase definitions as sc2_pathing/summarize_perf.py and the report
            "idle": [x["ms"] for x in r if x["phase"] == "idle"],
            "approach": [x["ms"] for x in r if x["phase"] == "run" and x["firing"] < 0.02 * tot and x["speed"] > 1.0],
            "engaged": [x["ms"] for x in r if x["phase"] == "run" and x["loop"] >= 160 + 400],
        }
        rows.append((tot, {k: (st.median(v), *st.quantiles(v, n=4)[::2]) for k, v in sel.items()}))
    L, T, W, H = 46, 40, 594, 250
    f = Fig(L + W + 128, T + H + 50, "fig-sc2")
    xs = Lin(0, 2200, L, L + W)
    ys = Lin(0, 50, T + H, T)
    f.yaxis(ys, [0, 10, 20, 30, 40, 50], L, L + W, fmt=lambda v: f"{v:g}",
            label=("time per game loop (ms)", "每个游戏 loop 的耗时（毫秒）"))
    f.xaxis(xs, [0, 500, 1000, 1500, 2000], T + H, fmt=lambda v: f"{v:,.0f}",
            label=("units on the map", "地图上的单位数"), x_end=(L, L + W))
    f.line(L, ys(BUDGET_MS), L + W, ys(BUDGET_MS), "budget")
    f.text(L + 4, ys(BUDGET_MS) - 6, "44.6 ms budget per loop at “Faster” speed",
           "“Faster” 速度下每 loop 的 44.6 ms 预算", cls="note")
    styles = {"engaged": ("c-verm", "o", "", ("moving + fighting", "移动 + 交战")),
              "approach": ("c-blue", "s", "dash", ("moving (approach)", "移动（接近）")),
              "idle": ("c-green", "^", "dot", ("idle", "闲置"))}
    for key, (c, mk, ls, lab) in styles.items():
        pts, seen = [], []
        for tot, d in rows:
            x = tot + 15 * seen.count(tot)   # requests of 1200/1600/2000 per side were all capped at 2,082 units
            seen.append(tot)
            m, q1, q3 = d[key]
            f.line(xs(x), ys(q1), xs(x), ys(q3), f"whisker {c}")
            pts.append((xs(x), ys(m)))
        f.poly(pts, f"ln {c} {ls}")
        for x, y in pts:
            f.marker(mk, x, y, 2.8, c)
        f.text(pts[-1][0] + 12, pts[-1][1], *lab, cls=f"val {c}", base="middle")
    return f.svg()


# ------------------------------------------------------------------ 3. where the time goes
CAT = [("plan", ("route planning (A* / funnel)", "规划路线（A* / 漏斗）"), "c-orange"),
       ("look", ("look-ahead steering", "看路（绕开静止单位）"), "c-sky"),
       ("coll", ("unit collision", "单位碰撞"), "c-blue"),
       ("terrain", ("pushing out of walls", "推离墙壁"), "c-green"),
       ("other", ("other", "其他"), "c-grey")]


def shares():
    rows = {r["key"]: r for r in _json(REALMAP)["rows"]}
    others = [r for r in rows.values() if r["group"] == "other_maps"]
    mean6 = {k: st.mean(r[f"{k}_pct"] for r in others) for k, _, _ in CAT}
    mean6_reuse = (min(r["reuse_share_pct"] for r in others), max(r["reuse_share_pct"] for r in others))

    # (a) Python simulator on Thunderbird, single profiling runs (report, Fig. 4b; notes of the project).
    py_rows = [(("Python · 48 units, A* every 8 loops", "Python · 48 个单位，每 8 loop 重做 A*"),
                {"plan": 33, "terrain": 30, "coll": 27}, None),
               (("Python · 200 units, corridor reuse", "Python · 200 个单位，走廊式重算"),
                {"coll": 59, "terrain": 13, "plan": 8}, None)]
    cpp_rows = [(("flat map · 3,200", "平地 · 3,200"), "flat_3200"),
                (("Thunderbird · 800", "Thunderbird · 800"), "ThunderbirdLE_800"),
                (("Thunderbird · 3,200", "Thunderbird · 3,200"), "ThunderbirdLE_3200"),
                (("Thunderbird · 6,400", "Thunderbird · 6,400"), "ThunderbirdLE_6400"),
                (("Thunderbird · 12,800", "Thunderbird · 12,800"), "ThunderbirdLE_12800")]
    L, W, RH, BH = 252, 368, 26, 15
    T = 44
    n_rows = len(py_rows) + len(cpp_rows) + 1
    H = T + 26 + n_rows * RH + 30 + 40
    f = Fig(L + W + 148, H, "fig-shares")
    # legend
    lx, ly = 0, 12
    for k, lab, c in CAT:
        f.rect(lx, ly - 6, 11, 11, f"sw {c}")
        f.text(lx + 16, ly, *lab, cls="legend", base="middle")
        lx += 16 + max(text_w(lab[0]), text_w(lab[1])) + 22
    xs = Lin(0, 100, L, L + W)

    def bar(y, d, label, note=None):
        f.text(0, y + BH / 2, *label, cls="rowlab", base="middle")
        d = dict(d)
        d.setdefault("look", 0)
        d["other"] = d.get("other", 100 - sum(v for k, v in d.items() if k != "other"))
        left = 0
        for k, _, c in CAT:
            v = d.get(k, 0)
            if v <= 0:
                continue
            f.rect(xs(left), y, xs(left + v) - xs(left), BH, f"seg {c}")
            if v >= 9:
                f.text(xs(left + v / 2), y + BH / 2 + 0.5, f"{v:.0f}", cls="seglab", anchor="middle", base="middle")
            left += v
        if note:
            f.text(L + W + 10, y + BH / 2, *note, cls="note", base="middle")

    y = T
    f.text(0, y, "(a) Python simulator, Thunderbird — single profiling runs",
           "(a) Python 模拟器，Thunderbird——单次性能剖析", cls="panel")
    y += 14
    for lab, d, _ in py_rows:
        bar(y, d, lab)
        y += RH
    y += 22
    f.text(0, y, "(b) C++ simulator, steady marching, 1 thread — median of 3 runs",
           "(b) C++ 模拟器，稳定行进，单线程——3 次中位数", cls="panel")
    f.text(L + W + 10, y, "full searches avoided", "免去的完整搜索", cls="note")
    y += 14
    for lab, key in cpp_rows:
        r = rows[key]
        note = None if r["group"] == "flat" else (f"{r['reuse_share_pct']:.1f}%",) * 2
        bar(y, {k: r[f"{k}_pct"] for k, _, _ in CAT}, lab, note)
        y += RH
    bar(y, mean6, ("6 other ladder maps · 3,200", "另外 6 张天梯图 · 3,200"),
        (f"{mean6_reuse[0]:.1f}–{mean6_reuse[1]:.1f}%",) * 2)
    y += RH + 4
    f.xaxis(xs, [0, 25, 50, 75, 100], y, fmt=lambda v: f"{v:g}%",
            label=("share of the time per loop", "占每 loop 时间的比例"), x_end=(L, L + W))
    return f.svg()


# ------------------------------------------------------------------ 4. version ladder
LADDER_LABELS = {
    "py_base": ("Python, spatial grid", "Python，空间网格"),
    "py_opt": ("+ 4 algorithmic optimizations", "+ 四项算法优化"),
    "cpp_float": ("C++ floating point, 1 thread", "C++ 浮点，1 线程"),
    "cpp_fixed": ("C++ fixed point, 1 thread", "C++ 定点，1 线程"),
    "cpp_t16_global": ("16 threads, global collision order", "16 线程，全局碰撞顺序"),
    "cpp_t16_colored": ("16 threads, four-color order", "16 线程，四色分块顺序"),
}


def ladder():
    rows = [r for r in _json(PERF_PAGE / "ladder.json")["rows"] if r["workload"] == "flat_cross_3200"]
    rows.sort(key=lambda r: r["order"])
    L, W, RH, BH, T = 226, 452, 30, 16, 30
    f = Fig(L + W + 90, T + len(rows) * RH + 50, "fig-ladder")
    xs = Log(0.5, 500, L, L + W)
    f.text(L + W + 14, T - 12, "× previous", "比上一行", cls="note")
    for i, r in enumerate(rows):
        y = T + i * RH
        c = "c-sky" if r["lang"] == "Python" else "c-blue"
        f.text(0, y + BH / 2, *LADDER_LABELS[r["version"]], cls="rowlab", base="middle")
        f.rect(L, y, xs(r["ms"]) - L, BH, f"seg {c}")
        f.text(xs(r["ms"]) + 6, y + BH / 2, f"{r['ms']:.2f} ms" if r["ms"] < 10 else f"{r['ms']:.1f} ms",
               cls="val", base="middle")
        if r["step"]:
            f.text(L + W + 14, y + BH / 2, f"{r['step']:.2f}×", cls="val step" + (" slower" if r["step"] < 1 else ""),
                   base="middle")
    y0 = T + len(rows) * RH
    f.line(xs(BUDGET_MS), T - 8, xs(BUDGET_MS), y0 - 6, "budget")
    f.text(xs(BUDGET_MS) + 4, T - 12, "44.6 ms budget", "44.6 ms 预算", cls="note")
    f.xaxis(xs, [0.5, 1, 5, 10, 50, 100, 500], y0, fmt=lambda v: f"{v:g}",
            label=("ms per loop, log scale", "每 loop 毫秒数（对数坐标）"), x_end=(L, L + W))
    return f.svg()


# ------------------------------------------------------------------ 5. strong scaling vs. machine ceiling
def scaling():
    S = _json(PERF_PAGE / "scaling.json")["rows"]
    C = _json(PERF_PAGE / "ceiling.json")["rows"]
    L, T, W, H = 46, 40, 556, 250
    f = Fig(L + W + 166, T + H + 50, "fig-scaling")
    th = [1, 2, 4, 8, 16]
    xs = Log(1, 16, L + 10, L + W - 10)
    ys = Lin(0, 8, T + H, T)
    f.yaxis(ys, [0, 2, 4, 6, 8], L, L + W, fmt=lambda v: f"{v:g}×" if v else "0",
            label=("speedup over 1 thread (four-color order, 51,200 units)", "相对 1 线程的加速比（四色顺序，51,200 个单位）"))
    f.xaxis(xs, th, T + H, label=("threads", "线程数"), x_end=(L, L + W))
    f.poly([(xs(1), ys(1)), (xs(8), ys(8))], "ln ideal")
    f.text(xs(8) + 6, ys(8) + 4, "ideal", "理想线性", cls="note", base="middle")
    f.poly([(xs(r["threads"]), ys(r["speedup"])) for r in C], "ln ceiling")
    last = C[-1]
    f.text(xs(16) + 8, ys(last["speedup"]), f"machine limit {last['speedup']:.2f}×",
           f"本机上限 {last['speedup']:.2f}×", cls="note strong", base="middle")
    styles = [("tile_cross", "c-verm", "o", ""), ("tile_hetero", "c-orange", "s", "dash"),
              ("tile_mixed", "c-blue", "^", "dot"), ("tile_sparse", "c-green", "d", "dash")]
    ends = []
    for case, c, mk, ls in styles:
        rs = [r for r in S if r["case"] == case]
        pts = [(xs(r["threads"]), ys(r["speedup"])) for r in rs]
        f.poly(pts, f"ln {c} {ls}")
        for x, y in pts:
            f.marker(mk, x, y, 2.8, c)
        ends.append((rs[-1]["speedup"], case, c))
    for y, (v, case), c in spread([(ys(v), (v, case), c) for v, case, c in ends], 13):
        f.text(xs(16) + 8, y, f"{case} {v:.2f}×", cls=f"val {c}", base="middle")
    return f.svg()


ALL = {"part1": part1, "sc2": sc2_timing, "shares": shares, "ladder": ladder, "scaling": scaling}

if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    out.mkdir(parents=True, exist_ok=True)
    svg, info = navmesh()
    (out / "navmesh.svg").write_text(svg, encoding="utf-8")
    print("navmesh", info)
    for k, fn in ALL.items():
        (out / f"{k}.svg").write_text(fn(), encoding="utf-8")
        print("wrote", k)
    print(json.dumps(part1_numbers(), indent=1))
