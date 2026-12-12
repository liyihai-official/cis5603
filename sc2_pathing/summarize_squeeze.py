r"""
汇总 collect_groups.py --squeeze UNIT 的结果：哪些单位能挤开 4 个 Hold 狂热者堵死的 4 格缺口。
按半径排序，列出速度、属性、通过的种子数、狂热者被推开的最大位移。

用法：py -3.12 sc2_pathing\summarize_squeeze.py
"""

import csv
import json
import statistics as st
from collections import defaultdict
from pathlib import Path

from analyze_push import DATA, analyze


def main():
    agg = defaultdict(lambda: dict(passed=[], push=[], pushed_n=[], pass_loop=[], speed=[], radius=None, attrs=None))
    for meta in sorted(DATA.glob("squeeze_*_meta.json")):
        stem = Path(str(meta)[: -len("_meta.json")])
        m, _, res = analyze(stem)
        mover, holder = m["groups"][0], m["groups"][1]
        a = agg[mover["unit"]]
        mv, hd = res[mover["name"]][0], res[holder["name"]]
        a["passed"].append(bool(mv["passed"]))
        a["speed"].append(mv["speed"])
        if mv["pass_loop"] is not None:
            a["pass_loop"].append(mv["pass_loop"])
        a["push"].append(max(r["max"] for r in hd))
        a["pushed_n"].append(sum(1 for r in hd if r["max"] > 0.1))
        a["attrs"] = mover.get("attributes")
        with open(f"{stem}_traj.csv", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["group"] == mover["name"]:
                    a["radius"] = float(r["radius"])
                    break

    print(f"{'单位':12s} {'半径':>5s} {'速度':>5s} {'通过':>5s} {'被推动':>6s} {'最大推开':>8s} {'穿过时刻':>10s}  属性")
    for u, a in sorted(agg.items(), key=lambda kv: (kv[1]["radius"] or 0, st.mean(kv[1]["speed"]))):
        n = len(a["passed"])
        pl = f"{st.mean(a['pass_loop']):.0f}" if a["pass_loop"] else "—"
        print(f"{u:12s} {a['radius']:5.3f} {st.mean(a['speed']):5.2f} {sum(a['passed'])}/{n:<3d} "
              f"{'/'.join(map(str, a['pushed_n'])):>6s} {max(a['push']):8.2f} {pl:>10s}  {','.join(a['attrs'] or [])}")


if __name__ == "__main__":
    main()
