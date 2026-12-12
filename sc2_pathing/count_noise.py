r"""
数量梯度 × SC2 自身噪声（run_trips.py --counts 采集的 count_* 场景）。

对每张图、每种数量：
  SC2 噪声  —— 同一场景只换随机种子，两局真实轨迹的差（单位按起点配对；对齐到"指令后第几个 loop"；
              每对种子算一次，取平均）。这是"连 SC2 自己都复现不了自己"的部分
  模拟误差  —— 模拟器从每个种子那局的起点跑，和那局真实轨迹比（与 sim_compare 相同的逐 loop 位置差），
              对种子取平均
  另外给出结束时的位置差（final），两种都算

用法：
    py -3.12 sc2_pathing\count_noise.py
"""

import itertools
import math
import re
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from sim.scenario import build, load  # noqa: E402

NAME = re.compile(r"count_(?P<map>[A-Za-z]+)_(?P<unit>[a-z]+)_n(?P<n>\d+)_(?P<route>[\d_]+?)_s(?P<seed>\d+)_\d{8}_\d{6}$")


def runs():
    """{(map, n): {seed: stem}}；同一种子有多份时取最新的。"""
    out = defaultdict(dict)
    for meta in sorted((ROOT / "data_groups").glob("count_*_meta.json")):
        stem = Path(str(meta)[: -len("_meta.json")])
        m = NAME.match(stem.name)
        if m:
            out[(m["map"], int(m["n"]))][int(m["seed"])] = stem
    return out


def relative(meta, truth):
    """{起点(取 2 位小数): {指令后 loop: (x, y)}}"""
    c = meta["command_loop"]
    out = {}
    for tag, pts in truth.items():
        sp = tuple(round(v, 2) for v in meta["start_positions"][tag])
        out[sp] = {L - c: p for L, p in pts.items() if L >= c}
    return out


def pair_units(a, b):
    """按起点配对：先精确匹配，剩下的贪心找最近起点（SC2 摆放偶尔有细微差别）。"""
    pairs = [(k, k) for k in a if k in b]
    ra = [k for k in a if k not in b]
    rb = [k for k in b if k not in a]
    for k in ra:
        if not rb:
            break
        j = min(rb, key=lambda q: math.dist(k, q))
        if math.dist(k, j) < 0.5:
            pairs.append((k, j))
            rb.remove(j)
    return pairs


def traj_diff(a, b):
    """两组轨迹比较（只用两边都有的 loop），返回 (逐 loop 平均位置差, 结束时平均位置差, 重心差, 队形差)。
    重心差：两边整组重心的逐 loop 距离（走的路线 / 快慢不同）；
    队形差：每个单位相对本组重心的位置之差（队形内部怎么挤、怎么排不同）。"""
    pairs = pair_units(a, b)
    common = None
    for ka, kb in pairs:
        s = set(a[ka]) & set(b[kb])
        common = s if common is None else common & s
    common = sorted(common or [])
    if not common:
        return None, None, None, None
    per, cen, shape = [], [], []
    for L in common:
        pa = [a[ka][L] for ka, _ in pairs]
        pb = [b[kb][L] for _, kb in pairs]
        ca = (st.fmean(p[0] for p in pa), st.fmean(p[1] for p in pa))
        cb = (st.fmean(p[0] for p in pb), st.fmean(p[1] for p in pb))
        cen.append(math.dist(ca, cb))
        for p, q in zip(pa, pb):
            per.append(math.dist(p, q))
            shape.append(math.dist((p[0] - ca[0], p[1] - ca[1]), (q[0] - cb[0], q[1] - cb[1])))
    L = common[-1]
    fin = st.mean(math.dist(a[ka][L], b[kb][L]) for ka, kb in pairs)
    return st.mean(per), fin, st.mean(cen), st.mean(shape)


def simulate(stem):
    meta, truth, info = load(stem)
    w, modes, _ = build(meta, info)
    sim = defaultdict(dict)
    while w.loop < meta["end_loop"]:
        w.step()
        for u in w.units:
            sim[u.tag][w.loop] = (u.x, u.y)
    mode = next(iter(modes.values()), "")
    return relative(meta, truth), relative(meta, sim), mode


def main():
    R = runs()
    rows = []
    for (mp, n), seeds in sorted(R.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        rel, sims, mode = {}, [], ""
        for s, stem in sorted(seeds.items()):
            real, sim, mode = simulate(stem)
            rel[s] = real
            sims.append(traj_diff(real, sim))
        noise = [traj_diff(rel[a], rel[b]) for a, b in itertools.combinations(sorted(rel), 2)]
        nz = [st.mean(x[i] for x in noise) for i in range(4)] if noise else [None] * 4
        sm = [st.mean(x[i] for x in sims) for i in range(4)]
        rows.append((n, mp, len(seeds), mode, nz, sm))
        f = lambda v: "  -  " if v is None else f"{v:5.2f}"
        print(f"n={n:2d} {mp:14s} 种子{len(seeds)} {mode:16s} "
              f"SC2噪声 {f(nz[0])} (终 {f(nz[1])} 重心 {f(nz[2])} 队形 {f(nz[3])})   "
              f"模拟 {f(sm[0])} (终 {f(sm[1])} 重心 {f(sm[2])} 队形 {f(sm[3])})", flush=True)

    print("\n## 按数量汇总（3 张图平均；每格 SC2 换种子 / 模拟器 vs SC2）\n")
    print("| 小狗数 | 群体模式 | 逐 loop 位置差 | 比值 | 其中：重心差 | 其中：队形差 | 结束时位置差 |")
    print("|---|---|---|---|---|---|---|")
    for n in sorted({r[0] for r in rows}):
        g = [r for r in rows if r[0] == n and r[4][0] is not None]
        if not g:
            continue
        nz = [st.mean(r[4][i] for r in g) for i in range(4)]
        sm = [st.mean(r[5][i] for r in g) for i in range(4)]
        modes = "/".join(sorted({r[3] for r in g}))
        ratio = f"{sm[0] / nz[0]:.1f}×" if nz[0] > 1e-6 else "—"
        print(f"| {n} | {modes} | {nz[0]:.2f} / {sm[0]:.2f} | {ratio} | {nz[2]:.2f} / {sm[2]:.2f} | "
              f"{nz[3]:.2f} / {sm[3]:.2f} | {nz[1]:.2f} / {sm[1]:.2f} |")


if __name__ == "__main__":
    main()
