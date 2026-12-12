r"""
分析 collect_groups.py 的结果并画图。

移动组（move）每个单位：
  - 横向偏移：离"自己的理想直线"（起点 → 起点 + 群组位移）的垂直距离，取最大值和平均值。被推得越多越大
  - 绕路比：实际路程 / 理想直线长度
  - 实测速度：下指令后第 4~13 个 loop 的平均每 loop 位移 × 16 = 格/游戏秒
静止组（idle / hold）每个单位：
  - 最大位移、移动组停下时的位移、观察期结束时的位移
  - 回位比例 = 1 - 结束位移 / 最大位移（≈0 不回位，≈1 回到原位）

用法：py -3.12 sc2_pathing\analyze_push.py            # 分析 data_groups/ 下全部
"""

import csv
import json
import math
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

DATA = Path(__file__).resolve().parent / "data_groups"
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
COLORS = ["#1f77b4", "#d62728", "#2ca02c", "#9467bd"]


def perp(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L = math.hypot(dx, dy) or 1e-9
    return abs((px - ax) * dy - (py - ay) * dx) / L


def analyze(stem: Path):
    m = json.loads(Path(f"{stem}_meta.json").read_text(encoding="utf-8"))
    tracks = defaultdict(list)
    with open(f"{stem}_traj.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            tracks[r["tag"]].append((int(r["loop"]), float(r["x"]), float(r["y"]), int(r["is_idle"])))
    cmd, idle_loop, end = m["command_loop"], m.get("movers_idle_loop") or m["end_loop"], m["end_loop"]
    groups = {g["name"]: g for g in m["groups"]}
    res = defaultdict(list)

    for tag, pts in tracks.items():
        gname = m["tag_group"].get(tag)
        if not gname:
            continue
        g = groups[gname]
        x0, y0 = m["start_positions"][tag]
        after = [p for p in pts if p[0] >= cmd]
        if g["cmd"] == "move":
            dx, dy = g["target"][0] - g["center"][0], g["target"][1] - g["center"][1]
            bx, by = x0 + dx, y0 + dy
            moving = [p for p in after if p[0] <= idle_loop]
            lat = [perp(p[1], p[2], x0, y0, bx, by) for p in moving]
            path = sum(math.hypot(b[1] - a[1], b[2] - a[2]) for a, b in zip(moving, moving[1:]))
            early = [p for p in after if cmd + 3 <= p[0] <= cmd + 13]
            spd = (sum(math.hypot(b[1] - a[1], b[2] - a[2]) for a, b in zip(early, early[1:]))
                   / max(len(early) - 1, 1) * 16)
            arrive = next((p[0] - cmd for p in after if p[3] == 1 and p[0] > cmd + 2), None)
            wx = m.get("wall_x")
            ch = m.get("choke")
            passed = pass_loop = None
            if wx is not None:  # 墙厚 2 格（x ∈ [wall_x-1, wall_x+1]），过了 wall_x+1.2 才算穿过
                passed = after[-1][1] > wx + 1.2
                pass_loop = next((p[0] - cmd for p in after if p[1] > wx + 1.2), None)
            elif ch:            # 真实地图窄口：沿自己前进方向越过窄口中心 1.5 格才算穿过
                (cx, cy), (nx, ny) = ch["c"], ch["n"]
                sgn = 1.0 if (g["target"][0] - g["center"][0]) * nx + (g["target"][1] - g["center"][1]) * ny > 0 else -1.0
                past = lambda p: ((p[1] - cx) * nx + (p[2] - cy) * ny) * sgn > 1.5
                passed = past(after[-1])
                pass_loop = next((p[0] - cmd for p in after if past(p)), None)
            res[gname].append(dict(lat_max=max(lat), lat_mean=st.mean(lat),
                                   detour=path / math.hypot(dx, dy), speed=spd, arrive=arrive,
                                   passed=passed, pass_loop=pass_loop))
        else:
            disp = [(p[0], math.hypot(p[1] - x0, p[2] - y0)) for p in after]
            mx = max(d for _, d in disp)
            at_idle = min(disp, key=lambda d: abs(d[0] - idle_loop))[1]
            final = disp[-1][1]
            res[gname].append(dict(max=mx, at_idle=at_idle, final=final,
                                   ret=(1 - final / mx) if mx > 0.05 else None))
    return m, tracks, res


def plot(stem: Path, m, tracks):
    fig, ax = plt.subplots(figsize=(9, 9))
    from matplotlib.patches import Rectangle
    for x, y, r in m.get("pylons", []):
        ax.add_patch(Rectangle((x - r, y - r), 2 * r, 2 * r, color="#888", alpha=0.6))
    names = [g["name"] for g in m["groups"]]
    cmd = m["command_loop"]
    for tag, pts in tracks.items():
        gname = m["tag_group"].get(tag)
        if not gname:
            continue
        c = COLORS[names.index(gname)]
        pts = [p for p in pts if p[0] >= cmd]
        ax.plot([p[1] for p in pts], [p[2] for p in pts], "-", color=c, lw=1, alpha=0.85)
        ax.plot(pts[0][1], pts[0][2], "o", color=c, ms=4)
        ax.plot(pts[-1][1], pts[-1][2], "s", color=c, ms=4)
    for i, g in enumerate(m["groups"]):
        if g["target"]:
            ax.plot(*g["target"], "x", color=COLORS[i], ms=12, mew=3)
        ax.plot([], [], "-", color=COLORS[i], label=f"{g['name']}（{g['cmd'] or '无指令'}）")
    ax.set_aspect("equal")
    ax.grid(True, alpha=0.3)
    ax.legend(loc="upper left")
    ax.set_title(f"{m['scenario']}：{m['desc']}\n圆=起点 方=终点 叉=群组目标", fontsize=10)
    fig.tight_layout()
    fig.savefig(f"{stem}_plot.png", dpi=100)
    plt.close(fig)


def fmt(v, nd=2):
    return "—" if v is None else f"{v:.{nd}f}"


def main():
    stems = [Path(str(p)[: -len("_meta.json")]) for p in sorted(DATA.glob("*_meta.json"))]
    if len(sys.argv) > 1:
        stems = [s for s in stems if any(k in s.name for k in sys.argv[1:])]
    for stem in stems:
        m, tracks, res = analyze(stem)
        plot(stem, m, tracks)
        print(f"\n== {stem.name}  ({m['desc']})")
        for g in m["groups"]:
            rows = res[g["name"]]
            if g["cmd"] == "move":
                arr = [r["arrive"] for r in rows if r["arrive"] is not None]
                print(f"  {g['name']:12s} move  n={len(rows)}  实测速度={st.mean(r['speed'] for r in rows):.2f} 格/游戏秒"
                      f"  横向偏移 最大均值={st.mean(r['lat_max'] for r in rows):.2f}"
                      f" (单体最大 {max(r['lat_max'] for r in rows):.2f})"
                      f"  平均偏移={st.mean(r['lat_mean'] for r in rows):.2f}"
                      f"  绕路比={st.mean(r['detour'] for r in rows):.3f}"
                      f"  到达={fmt(st.mean(arr) if arr else None, 0)} loop")
                if m.get("wall_x") is not None:
                    pl = sorted(r["pass_loop"] for r in rows if r["pass_loop"] is not None)
                    print(f"  {'':12s}       穿过墙 {sum(1 for r in rows if r['passed'])}/{len(rows)}"
                          f"  穿过时刻(指令后 loop)={pl}"
                          f"  记录截止={m['end_loop'] - m['command_loop']} loop"
                          f"  移动组是否全部停下={'是' if m.get('movers_idle_loop') else '否（超时）'}")
            else:
                rets = [r["ret"] for r in rows if r["ret"] is not None]
                print(f"  {g['name']:12s} {g['cmd'] or 'idle':5s} n={len(rows)}"
                      f"  最大位移 均值={st.mean(r['max'] for r in rows):.2f} (最大 {max(r['max'] for r in rows):.2f})"
                      f"  移动组停下时={st.mean(r['at_idle'] for r in rows):.2f}"
                      f"  观察期结束={st.mean(r['final'] for r in rows):.2f}"
                      f"  回位比例={fmt(st.mean(rets) if rets else None)}"
                      f"  被推动的单位={sum(1 for r in rows if r['max'] > 0.1)}/{len(rows)}")


if __name__ == "__main__":
    main()
