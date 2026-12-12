r"""
跨种子汇总推挤实验，并检查确定性。

1. 确定性：同一场景、同一种子跑多次，轨迹 CSV 是否逐行一致；不同种子是否不同
2. 每个移动场景、每个种子：两组的平均"最大横向偏移"，以及谁偏得更多
   - duel_*：1v1 迎面；cross_*：8v8 交叉
   - *_speed 是 快(小狗) vs 慢(陆战队员)，*_same 是同速对照

用法：py -3.12 sc2_pathing\summarize_push.py
"""

import hashlib
import statistics as st
from collections import defaultdict
from pathlib import Path

from analyze_push import DATA, analyze


def traj_hash(stem: Path) -> str:
    # 去掉 tag 列（每局 tag 不同），只比较 loop/组/坐标
    h = hashlib.sha1()
    with open(f"{stem}_traj.csv", encoding="utf-8") as f:
        next(f)
        rows = sorted(",".join(c for i, c in enumerate(line.strip().split(",")) if i != 1) for line in f)
    for r in rows:
        h.update(r.encode())
    return h.hexdigest()[:12]


def main():
    stems = [Path(str(p)[: -len("_meta.json")]) for p in sorted(DATA.glob("*_s*_meta.json"))]
    by = defaultdict(list)  # (scenario, seed) -> [stem]
    for s in stems:
        parts = s.name.split("_")
        si = next((i for i, p in enumerate(parts) if p.startswith("s") and p[1:].isdigit()), None)
        if si is None:  # 早期没有指定种子的结果
            continue
        by[("_".join(parts[:si]), int(parts[si][1:]))].append(s)

    print("== 确定性检查（轨迹哈希，去掉 tag 列）")
    for (scn, seed), ss in sorted(by.items()):
        if scn == "cross_speed" and seed in (1, 2):
            print(f"  {scn} seed={seed}: " + "  ".join(traj_hash(s) for s in ss))

    print("\n== 谁被推得更多（每组的平均最大横向偏移，单位：格）")
    for scn in ["duel_speed", "duel_same", "cross_speed", "cross_same"]:
        seeds = sorted(seed for (s, seed) in by if s == scn and seed >= 10)
        if not seeds:
            continue
        diffs, names = [], None
        print(f"  {scn}")
        for seed in seeds:
            m, _, res = analyze(by[(scn, seed)][0])
            names = [g["name"] for g in m["groups"]]
            v = [st.mean(r["lat_max"] for r in res[n]) for n in names]
            diffs.append(v[0] - v[1])
            print(f"    seed {seed}: {names[0]}={v[0]:.2f}  {names[1]}={v[1]:.2f}  差({names[0]}-{names[1]})={v[0] - v[1]:+.2f}")
        pos = sum(d > 0 for d in diffs)
        print(f"    → {names[0]} 偏得更多的种子 {pos}/{len(diffs)}，差值均值 {st.mean(diffs):+.2f}"
              f"，标准差 {st.pstdev(diffs):.2f}")


if __name__ == "__main__":
    main()
