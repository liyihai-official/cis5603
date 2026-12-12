r"""
画出 collect.py 采集到的轨迹。

用法：
    py -3.12 sc2_pathing\plot.py                 # 画 data/ 里最新的一次
    py -3.12 sc2_pathing\plot.py data\choke_xxx  # 指定某次（不带后缀）
"""

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Rectangle

DATA = Path(__file__).resolve().parent / "data"
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


def load(stem: Path):
    meta = json.loads(Path(f"{stem}_meta.json").read_text(encoding="utf-8"))
    tracks = defaultdict(list)
    with open(f"{stem}_traj.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            tracks[r["tag"]].append((int(r["loop"]), float(r["x"]), float(r["y"]), float(r["radius"])))
    return meta, tracks


def main():
    if len(sys.argv) > 1:
        stem = Path(sys.argv[1])
    else:
        metas = sorted(DATA.glob("*_meta.json"), key=lambda p: p.stat().st_mtime)
        if not metas:
            sys.exit("data/ 里没有采集结果")
        stem = Path(str(metas[-1])[: -len("_meta.json")])
    meta, tracks = load(stem)
    cmd = meta["command_loop"]
    end = meta["end_loop"]
    cmap = plt.get_cmap("viridis")
    n = max(len(meta["unit_index"]), 1)

    fig, axes = plt.subplots(1, 2, figsize=(16, 7))
    snaps = [cmd, cmd + (end - cmd) // 4, cmd + (end - cmd) // 2, end]

    for ax_i, ax in enumerate(axes):
        for x, y, r in meta["pylons"]:
            ax.add_patch(Rectangle((x - r, y - r), 2 * r, 2 * r, color="#888", alpha=0.6))
        tx, ty = meta["target"]
        ax.plot(tx, ty, "rx", ms=14, mew=3)
        ax.set_aspect("equal")
        ax.grid(True, alpha=0.3)

    ax = axes[0]
    for tag, pts in tracks.items():
        idx = meta["unit_index"].get(tag, 0)
        pts = [p for p in pts if p[0] >= cmd]
        if not pts:
            continue
        xs, ys = [p[1] for p in pts], [p[2] for p in pts]
        c = cmap(idx / n)
        ax.plot(xs, ys, "-", color=c, lw=1)
        ax.plot(xs[0], ys[0], "o", color=c, ms=4)
        ax.plot(xs[-1], ys[-1], "s", color=c, ms=4)
    qp = meta.get("query_pathing_distance")
    ax.set_title(f"{meta['scenario']} [{meta.get('command_mode', '?')}]: 轨迹（圆=起点 方=终点）\n"
                 f"query_pathing 距离 = {qp:.2f}" if qp else f"{meta['scenario']}: 轨迹")

    ax = axes[1]
    for k, s in enumerate(snaps):
        alpha = 0.25 + 0.75 * k / (len(snaps) - 1)
        for tag, pts in tracks.items():
            p = min(pts, key=lambda p: abs(p[0] - s))
            ax.add_patch(Circle((p[1], p[2]), p[3], fill=False, alpha=alpha,
                                color=plt.get_cmap("plasma")(k / len(snaps))))
    ax.set_title("快照（按真实半径画圆）：loop " + ", ".join(str(s - cmd) for s in snaps))
    ax.autoscale_view()

    for ax in axes:
        ax.relim()
        ax.autoscale_view()
    fig.suptitle(meta["desc"])
    out = Path(f"{stem}_plot.png")
    fig.tight_layout()
    fig.savefig(out, dpi=110)
    print(f"[plot] {out}")


if __name__ == "__main__":
    main()
