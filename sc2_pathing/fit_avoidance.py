r"""
拟合 1v1 迎面时的"避让分配比例"和速度的关系。

数据：collect_groups.py --duel A B --offset d 的结果（文件名 duelx_*）
对每局：
  share_fast = 快单位横向偏移 / (两者横向偏移之和)
  r          = 快单位实测速度 / 慢单位实测速度
模型：share_fast = r^k / (1 + r^k)   （k=1 ⇔ 按速度比分配，k=2 ⇔ 按速度平方分配）
最小二乘拟合 k，并分错开距离各拟合一次，看 k 是否与几何无关。

另外检查：
  - 同类对照（A==B）：东行一方的分担比例，应≈0.5，偏离即方向偏差
  - 左右互换：同一对单位换边后，快单位的分担比例是否不变
  - 总避让量（两者偏移之和）与"需要让开的距离" = 半径和 - 错开距离 的关系

用法：py -3.12 sc2_pathing\fit_avoidance.py
"""

import csv
import re
import statistics as st
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from analyze_push import DATA, analyze

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
PAT = re.compile(r"duelx_([a-z]+)_([a-z]+)_o([\d.]+)_s(\d+)_")


def radii(stem: Path):
    out = {}
    with open(f"{stem}_traj.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["group"]:
                out[r["group"]] = float(r["radius"])
    return out


def model(r, k):
    return r ** k / (1 + r ** k)


def fit_k(pts):
    best = min((sum((s - model(r, k / 100)) ** 2 for r, s in pts), k / 100) for k in range(0, 801))
    return best[1], (best[0] / len(pts)) ** 0.5


def main():
    runs = []
    for meta in sorted(DATA.glob("duelx_*_meta.json")):
        stem = Path(str(meta)[: -len("_meta.json")])
        mt = PAT.search(stem.name + "_")
        if not mt:
            continue
        a, b, off = mt.group(1), mt.group(2), float(mt.group(3))
        m, _, res = analyze(stem)
        gE, gW = m["groups"][0]["name"], m["groups"][1]["name"]
        E, W = res[gE][0], res[gW][0]
        rad = radii(stem)
        runs.append(dict(a=a, b=b, off=off, latE=E["lat_max"], latW=W["lat_max"], vE=E["speed"], vW=W["speed"],
                         radE=rad.get(gE), radW=rad.get(gW)))

    print("== 实测速度与半径")
    sp, rd = defaultdict(list), {}
    for x in runs:
        sp[x["a"]].append(x["vE"]); sp[x["b"]].append(x["vW"])
        rd[x["a"]], rd[x["b"]] = x["radE"], x["radW"]
    for u in sorted(sp, key=lambda u: -st.mean(sp[u])):
        print(f"  {u:9s} 速度 {st.mean(sp[u]):.3f} 格/游戏秒   半径 {rd[u]}")

    print("\n== 同类对照（东行一方的分担比例，理想 0.5）")
    for x in runs:
        if x["a"] == x["b"]:
            tot = x["latE"] + x["latW"]
            print(f"  {x['a']:9s} o={x['off']}: 东 {x['latE']:.3f}  西 {x['latW']:.3f}  东行分担 {x['latE'] / tot:.3f}  总 {tot:.3f}")

    pts = []
    for x in runs:
        if x["a"] == x["b"]:
            continue
        fastE = x["vE"] > x["vW"]
        lf, ls = (x["latE"], x["latW"]) if fastE else (x["latW"], x["latE"])
        vf, vs = (x["vE"], x["vW"]) if fastE else (x["vW"], x["vE"])
        x.update(r=vf / vs, share=lf / (lf + ls), total=lf + ls, fast_side="E" if fastE else "W")
        pts.append(x)

    print("\n== 左右互换（同一对单位、同一错开距离，快单位分担比例）")
    by_pair = defaultdict(dict)
    for x in pts:
        by_pair[(frozenset((x["a"], x["b"])), x["off"])][x["fast_side"]] = x["share"]
    for (pair, off), d in sorted(by_pair.items(), key=lambda t: (sorted(t[0][0]), t[0][1])):
        if len(d) == 2:
            print(f"  {'/'.join(sorted(pair)):18s} o={off}: 快单位在东 {d['E']:.3f}  在西 {d['W']:.3f}  差 {d['E'] - d['W']:+.3f}")

    print("\n== 逐局数据")
    for x in sorted(pts, key=lambda x: (x["off"], x["r"])):
        print(f"  o={x['off']:<4} {x['a']:>9s}(东) vs {x['b']:<9s}(西)  r={x['r']:.3f}  快单位分担={x['share']:.3f}"
              f"  总避让={x['total']:.3f}  需让开={rd[x['a']] + rd[x['b']] - x['off']:.3f}")

    print("\n== 拟合 share = r^k / (1 + r^k)")
    allp = [(x["r"], x["share"]) for x in pts]
    k, rmse = fit_k(allp)
    print(f"  全部 {len(allp)} 局：k = {k:.2f}，RMSE = {rmse:.4f}")
    for kk in (1, 2, 3):
        e = (sum((s - model(r, kk)) ** 2 for r, s in allp) / len(allp)) ** 0.5
        print(f"    对比 k={kk}：RMSE = {e:.4f}")
    offs = sorted({x["off"] for x in pts})
    for off in offs:
        sub = [(x["r"], x["share"]) for x in pts if x["off"] == off]
        if len(sub) >= 3:
            ko, eo = fit_k(sub)
            print(f"  错开 {off}：k = {ko:.2f}，RMSE = {eo:.4f}（{len(sub)} 局）")

    fig, ax = plt.subplots(figsize=(8, 6))
    cols = ["#1f77b4", "#d62728", "#2ca02c", "#9467bd"]
    for i, off in enumerate(offs):
        sub = [x for x in pts if x["off"] == off]
        ax.scatter([x["r"] for x in sub], [x["share"] for x in sub], color=cols[i % 4], label=f"错开 {off}", zorder=3)
    rs = [1 + i / 100 for i in range(0, 76)]
    ax.plot(rs, [model(r, k) for r in rs], "k-", lw=2, label=f"拟合 k={k:.2f}")
    for kk, ls in ((1, ":"), (2, "--")):
        ax.plot(rs, [model(r, kk) for r in rs], "k" + ls, lw=1, label=f"k={kk}")
    ax.axhline(0.5, color="#999", lw=0.8)
    ax.set_xlabel("速度比 r = 快 / 慢（实测）")
    ax.set_ylabel("快单位的避让分担比例")
    ax.set_title("1v1 迎面避让分配 vs 速度比")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    out = DATA / "fit_avoidance.png"
    fig.savefig(out, dpi=110)
    print(f"\n[plot] {out}")


if __name__ == "__main__":
    main()
