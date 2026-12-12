r"""
构建真实地图的导航网格，并和游戏的 query_pathing 路径长度对照。

用法：
    py -3.12 sc2_pathing\navmesh_check.py ThunderbirdLE [--plot] [--radius 0.375]
    py -3.12 sc2_pathing\navmesh_check.py --all
输出：data_maps/<地图>_navmesh.pkl（缓存）、<地图>_mesh.png（--plot）
"""

import json
import math
import pickle
import statistics as st
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sim.navmesh import NavMesh, extract_loops, path_length, simplify_loop, walkable_grid  # noqa: E402

D = Path(__file__).resolve().parent / "data_maps"
LADDER = ["AcropolisLE", "DiscoBloodbathLE", "EphemeronLE", "ThunderbirdLE", "TritonLE", "WintersGateLE",
          "WorldofSleepersLE"]


def load_mesh(name, rebuild=False):
    cache = D / f"{name}_navmesh.pkl"
    meta = json.loads((D / f"{name}.json").read_text(encoding="utf-8"))
    if cache.exists() and not rebuild:
        return pickle.loads(cache.read_bytes()), meta, None
    g = np.load(D / f"{name}.npz")
    W = walkable_grid(g["pathing"].tolist(), meta["neutral"])
    t0 = time.perf_counter()
    raw = extract_loops(W)
    loops = [simplify_loop(lp) for lp in raw]
    t1 = time.perf_counter()
    mesh = NavMesh(W, loops)
    t2 = time.perf_counter()
    info = dict(raw_vertices=sum(len(l) for l in raw), loops=len(loops), vertices=sum(len(l) for l in loops),
                t_loops=t1 - t0, t_cdt=t2 - t1)
    cache.write_bytes(pickle.dumps(mesh))
    return mesh, meta, info


def check(name, rad, plot=False, rebuild=False):
    mesh, meta, info = load_mesh(name, rebuild)
    if info:
        print(f"[{name}] 边界顶点 {info['raw_vertices']} → 简化后 {info['vertices']}（{info['loops']} 个环），"
              f"提取 {info['t_loops']:.1f}s，三角剖分 {info['t_cdt']:.1f}s")
    print(f"[{name}] 三角形 {len(mesh.tv)}，网格顶点 {mesh.n_vertices}，未恢复约束 {mesh.unrecovered}")
    rel, agree, both_unreach, n = [], 0, 0, 0
    worst = []
    t0 = time.perf_counter()
    for q in meta["queries"]:
        a, b, d = tuple(q["a"]), tuple(q["b"]), q["d"]
        pts = mesh.path(a, b, rad)
        mine = None if pts is None else path_length(a, pts)
        n += 1
        if not d:
            both_unreach += mine is None
            continue
        if mine is None:
            worst.append((math.inf, a, b, d, None))
            continue
        e = (mine - d) / d
        rel.append(e)
        worst.append((abs(e), a, b, d, mine))
    dt = time.perf_counter() - t0
    rel_abs = sorted(abs(e) for e in rel)
    unreachable_truth = sum(1 for q in meta["queries"] if not q["d"])
    print(f"[{name}] r={rad}: {len(rel)} 对可比  相对误差 中位 {st.median(rel_abs) * 100:.2f}%  "
          f"90% {rel_abs[int(len(rel_abs) * 0.9)] * 100:.2f}%  最大 {rel_abs[-1] * 100:.1f}%  "
          f"平均偏差 {st.mean(rel) * 100:+.2f}%  |  游戏不可达 {unreachable_truth}（我们也不可达 {both_unreach}）  "
          f"我们不可达但游戏可达 {sum(1 for w in worst if w[0] == math.inf)}  |  每次寻路 {dt / n * 1000:.1f} ms")
    if plot:
        plot_mesh(name, mesh, meta, sorted(worst, key=lambda w: -w[0])[:3], rad)
    return rel


def plot_mesh(name, mesh, meta, worst, rad):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    fig, ax = plt.subplots(figsize=(12, 12))
    W = np.array(mesh.W, dtype=float)
    ax.imshow(W, origin="lower", cmap="gray", vmin=-0.6, vmax=1.4, extent=(0, mesh.w, 0, mesh.h))
    P = mesh.P
    inner, wall = [], []
    for t, v in enumerate(mesh.tv):
        for i in range(3):
            seg = (P[v[(i + 1) % 3]], P[v[(i + 2) % 3]])
            (wall if mesh.tn[t][i] == -1 else inner).append(seg)
    ax.add_collection(LineCollection(inner, colors="#4a90d9", linewidths=0.3))
    ax.add_collection(LineCollection(wall, colors="#ff8c1a", linewidths=0.9))
    for k, (_, a, b, d, mine) in enumerate(worst):
        pts = mesh.path(a, b, rad)
        if pts:
            xs, ys = zip(*([a] + pts))
            ax.plot(xs, ys, "-", lw=1.6, color=["#e6194b", "#3cb44b", "#ffe119"][k],
                    label=f"误差最大的点对 {k + 1}：游戏 {d:.1f} / 我们 {mine if mine is None else round(mine, 1)}")
    ax.set_xlim(0, mesh.w)
    ax.set_ylim(0, mesh.h)
    ax.set_aspect("equal")
    ax.legend(loc="upper left", fontsize=9)
    ax.set_title(f"{name}：{len(mesh.tv)} 个三角形（蓝 = 内部边，橙 = 约束边/地形边界）")
    fig.tight_layout()
    out = D / f"{name}_mesh.png"
    fig.savefig(out, dpi=110)
    plt.close(fig)
    print(f"[plot] {out}")


def main():
    args = sys.argv[1:]
    plot = "--plot" in args
    rebuild = "--rebuild" in args
    rad = 0.0
    if "--radius" in args:
        rad = float(args[args.index("--radius") + 1])
    names = LADDER if "--all" in args else [a for a in args if not a.startswith("--") and not a[0].isdigit()]
    for n in names:
        check(n, rad, plot, rebuild)


if __name__ == "__main__":
    main()
