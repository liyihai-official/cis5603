r"""
堵路实验的分析：每只单位从堵路到开始改道（移动方向朝缺口 B 偏 > 10°、并持续 3 loop）隔了几个 loop，当时离墙多远。
对照组（不堵路）用同样的判定，看拥挤本身会不会被误判成改道。

py -3.12 sc2_pathing\analyze_block.py
"""
import glob
import json
import math
import statistics as st
from collections import Counter
from pathlib import Path

D = Path(__file__).resolve().parent / "data_block"
TURN = 10.0       # 度
HOLD = 3


def heading(p, l):
    if l in p and (l - 1) in p:
        dx, dy = p[l][0] - p[l - 1][0], p[l][1] - p[l - 1][1]
        if dx * dx + dy * dy > 1e-8:
            return math.degrees(math.atan2(dy, dx))
    return None


def react(p, start, end):
    """start 之后第一个"方向 > TURN 度、连续 HOLD loop"的 loop。"""
    run = 0
    for l in range(start + 1, end):
        h = heading(p, l)
        run = run + 1 if (h is not None and h > TURN) else 0
        if run >= HOLD:
            return l - HOLD + 1
    return None


def main():
    print("| 单位 | 堵路 | 改道的单位 | 延迟 最小 / 中位 / 最大（loop） | 延迟分布 | 改道时离墙 中位（格） | 穿过缺口 A 的 |")
    print("|---|---|---|---|---|---|---|")
    for f in sorted(glob.glob(str(D / "block_*.json")), key=lambda s: (json.loads(Path(s).read_text())["n"], s)):
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        tr = {}
        for l, us in d["frames"]:
            for t, x, y, _ in us:
                tr.setdefault(t, {})[l] = (x, y)
        b = d["block_loop"] if d["block"] else 16
        end = max(l for l, _ in d["frames"])
        delays, dist = [], []
        thru_a = 0
        for t, p in tr.items():
            r = react(p, b, end)
            if r is not None:
                delays.append(r - b)
                dist.append(-p[r][0])
            # 穿过 x = 0 时 y 在缺口 A 里
            cross = next((l for l in sorted(p) if p[l][0] > 0.5), None)
            if cross is not None and abs(p[cross][1]) < 3:
                thru_a += 1
        n = len(tr)
        if delays:
            hist = Counter(delays)
            hs = " ".join(f"{k}:{hist[k]}" for k in sorted(hist)[:12])
            print(f"| {d['n']} | {'是' if d['block'] else '否（对照）'} | {len(delays)}/{n} | {min(delays)} / {st.median(delays):g} / {max(delays)} | "
                  f"{hs} | {st.median(dist):.1f} | {thru_a} |")
        else:
            print(f"| {d['n']} | {'是' if d['block'] else '否（对照）'} | 0/{n} | - | - | - | {thru_a} |")


if __name__ == "__main__":
    main()
