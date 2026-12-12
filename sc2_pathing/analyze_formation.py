r"""
阵型阈值分析（collect_groups.py --formation 的结果，文件名 form_*）。

对每局计算"保形系数" s：把终点相对终点中心的偏移，对起点相对出生中心的偏移做最小二乘缩放拟合
    s = Σ(终点偏移 · 起点偏移) / Σ|起点偏移|²
  s ≈ 1：整体平移、阵型保持；s ≈ 0：向一点汇聚（只剩挤在一起的残余）
同时给出：阵型偏差 RMS、起始阵型的平均半径 / 最远单位距离 / 包围盒尺寸。

用法：py -3.12 sc2_pathing\analyze_formation.py
"""

import csv
import json
import math
import re
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

DATA = Path(__file__).resolve().parent / "data_groups"
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
PAT = re.compile(r"form_([a-z]+)_(\d+)x(\d+)_sp([\d.]+)_s(\d+)_")


def one(stem: Path):
    m = json.loads(Path(f"{stem}_meta.json").read_text(encoding="utf-8"))
    last = {}
    with open(f"{stem}_traj.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            last[r["tag"]] = (float(r["x"]), float(r["y"]))
    g = m["groups"][0]
    cx, cy = g["center"]
    tx, ty = g["target"]
    tags = [t for t in m["tag_group"]]
    st = [m["start_positions"][t] for t in tags]
    en = [last[t] for t in tags]
    sx = sum(p[0] for p in st) / len(st)
    sy = sum(p[1] for p in st) / len(st)
    ex = sum(p[0] for p in en) / len(en)
    ey = sum(p[1] for p in en) / len(en)
    so = [(p[0] - sx, p[1] - sy) for p in st]
    eo = [(p[0] - ex, p[1] - ey) for p in en]
    s = sum(a[0] * b[0] + a[1] * b[1] for a, b in zip(eo, so)) / sum(a[0] ** 2 + a[1] ** 2 for a in so)
    rms = math.sqrt(sum((e[0] - a[0] - (tx - cx)) ** 2 + (e[1] - a[1] - (ty - cy)) ** 2
                        for a, e in zip(st, en)) / len(st))
    rad = [math.hypot(*o) for o in so]
    w = max(p[0] for p in st) - min(p[0] for p in st)
    h = max(p[1] for p in st) - min(p[1] for p in st)
    return dict(s=s, rms=rms, mean_r=sum(rad) / len(rad), max_r=max(rad), w=w, h=h, n=len(st),
                center_err=math.hypot(ex - tx, ey - ty))


def main():
    rows = []
    for meta in sorted(DATA.glob("form_*_meta.json")):
        stem = Path(str(meta)[: -len("_meta.json")])
        mt = PAT.search(stem.name + "_")
        if not mt:
            continue
        unit, c, r, sp = mt.group(1), int(mt.group(2)), int(mt.group(3)), float(mt.group(4))
        d = one(stem)
        d.update(unit=unit, layout=f"{unit} {c}x{r}", sp=sp)
        rows.append(d)

    print(f"{'阵型':16s} {'间距':>5s} {'n':>3s} {'保形s':>6s} {'偏差RMS':>8s} {'平均半径':>8s} {'最远':>6s} {'包围盒':>11s}")
    for d in sorted(rows, key=lambda d: (d["layout"], d["sp"])):
        print(f"{d['layout']:16s} {d['sp']:5.2f} {d['n']:3d} {d['s']:6.2f} {d['rms']:8.2f} {d['mean_r']:8.2f}"
              f" {d['max_r']:6.2f} {d['w']:5.1f}x{d['h']:<5.1f}")

    fig, axes = plt.subplots(1, 3, figsize=(17, 5))
    by = defaultdict(list)
    for d in rows:
        by[d["layout"]].append(d)
    for lay, ds in sorted(by.items()):
        ds.sort(key=lambda d: d["sp"])
        for ax, key, lab in ((axes[0], "sp", "网格间距"), (axes[1], "max_r", "最远单位离中心的距离"),
                             (axes[2], "mean_r", "单位离中心的平均距离")):
            ax.plot([d[key] for d in ds], [d["s"] for d in ds], "o-", label=lay)
            ax.set_xlabel(lab)
    for ax in axes:
        ax.set_ylabel("保形系数 s（1=保持阵型，0=汇聚）")
        ax.axhline(0.5, color="#999", lw=0.8)
        ax.grid(True, alpha=0.3)
        ax.legend()
    fig.suptitle("群体移动：阵型保持 vs 汇聚")
    fig.tight_layout()
    out = DATA / "formation_threshold.png"
    fig.savefig(out, dpi=100)
    print(f"\n[plot] {out}")


if __name__ == "__main__":
    main()
