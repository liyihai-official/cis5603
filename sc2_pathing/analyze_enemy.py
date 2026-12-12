r"""
敌我推挤对照分析：每个 e*（敌军）场景和对应的 a*（友军）场景并排比较。
  - duel：两者的最大横向偏移、快（东行）单位分担比例
  - choke：穿过墙的单位数、守口单位最大位移 / 结束位移

用法：py -3.12 sc2_pathing\analyze_enemy.py
"""

import json
import re
import statistics as st
from collections import defaultdict
from pathlib import Path

from analyze_push import analyze, plot

DATA = Path(__file__).resolve().parent / "data_enemy"


def main():
    runs = defaultdict(list)  # scenario -> [(seed, m, res)]
    for meta in sorted(DATA.glob("*_meta.json")):
        stem = Path(str(meta)[: -len("_meta.json")])
        m, tracks, res = analyze(stem)
        plot(stem, m, tracks)
        runs[m["scenario"]].append((m["random_seed"], m, res))

    bases = sorted({re.sub(r"^[ea]", "", s) for s in runs})
    for base in bases:
        print(f"\n== {base}")
        for who in ("a", "e"):
            scn = who + base
            if scn not in runs:
                continue
            label = "友军" if who == "a" else "敌军"
            for seed, m, res in sorted(runs[scn], key=lambda t: t[0]):
                g0, g1 = m["groups"]
                r0, r1 = res[g0["name"]], res[g1["name"]]
                if base.startswith("duel"):
                    l0, l1 = r0[0]["lat_max"], r1[0]["lat_max"]
                    print(f"  {label} s{seed}: {g0['name']}={l0:.3f}  {g1['name']}(P{g1['owner']})={l1:.3f}"
                          f"  东行分担={l0 / (l0 + l1):.3f}  总={l0 + l1:.3f}")
                else:
                    passed = sum(1 for r in r0 if r["passed"])
                    print(f"  {label} s{seed}: 通过 {passed}/{len(r0)}  "
                          f"{g1['name']}(P{g1['owner']}) 最大位移={max(r['max'] for r in r1):.2f}"
                          f"  结束位移均值={st.mean(r['final'] for r in r1):.2f}"
                          f"  被推动={sum(1 for r in r1 if r['max'] > 0.1)}/{len(r1)}")


if __name__ == "__main__":
    main()
