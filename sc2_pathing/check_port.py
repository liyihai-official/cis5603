r"""
移植验收：把另一个实现（C++ / Rust / 定点数版……）的输出和 Python 参照版、SC2 实测比。

  1. 每个场景有没有缺行（每个 loop 每个单位一行）
  2. 和 Python 参照版的位置差：最大 / 平均；差 ≤ --same 的算"逐位一致"（默认 1e-4，CSV 里坐标只保留 4 位小数）
  3. 和 SC2 实测的平均位置误差，按场景类别汇总；比 Python 版差超过 --tol（默认 0.02 格）就算变差
有缺行或变差时退出码为 1。

用法：
    py -3.12 sc2_pathing\check_port.py <输出目录>          # 输出目录下是 data_groups/、data_enemy/ 两个子目录
    py -3.12 sc2_pathing\check_port.py sc2_pathing\data_sim  # 自检：Python 版和自己比，应全部一致
输入场景见 export_scenarios.py（port_data/scenarios/）。
"""

import argparse
import csv
import json
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from sim_compare import family     # noqa: E402


def read_xy(path):
    out = {}
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out[(int(r["loop"]), r["tag"])] = (float(r["x"]), float(r["y"]))
    return out


def truth_err(pos, truth):
    errs = [((x - truth[k][0]) ** 2 + (y - truth[k][1]) ** 2) ** 0.5 for k, (x, y) in pos.items() if k in truth]
    return st.mean(errs) if errs else float("nan")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("--same", type=float, default=1e-4)
    ap.add_argument("--tol", type=float, default=0.02)
    ap.add_argument("-v", action="store_true", help="逐场景打印")
    ap.add_argument("--map", help="只验收这张地图的场景（如 Flat64：移植的平地阶段）")
    a = ap.parse_args()
    cand_root = Path(a.outdir)
    scen = sorted((ROOT / "port_data" / "scenarios").glob("*.json"))
    if a.map:
        scen = [p for p in scen if json.loads(p.read_text(encoding="utf-8"))["map"] == a.map]
    if not scen:
        sys.exit("没有 port_data/scenarios/，先跑 export_scenarios.py")
    cat_ref, cat_cand = defaultdict(list), defaultdict(list)
    same = missing = 0
    worst = (0.0, "")
    problems = []
    for p in scen:
        d = json.loads(p.read_text(encoding="utf-8"))
        ref_path = ROOT / d["reference"]
        cand_path = cand_root / Path(d["reference"]).relative_to("data_sim")
        if not cand_path.exists():
            missing += 1
            problems.append(f"缺文件：{cand_path}")
            continue
        ref, cand, truth = read_xy(ref_path), read_xy(cand_path), read_xy(ROOT / d["truth"])
        lost = [k for k in ref if k not in cand]
        if lost:
            missing += 1
            problems.append(f"{d['name']}：缺 {len(lost)} 行（例如 loop {lost[0][0]} 单位 {lost[0][1]}）")
        diffs = [max(abs(cand[k][0] - v[0]), abs(cand[k][1] - v[1])) for k, v in ref.items() if k in cand]
        dmax = max(diffs) if diffs else float("inf")
        if dmax <= a.same and not lost:
            same += 1
        if dmax > worst[0]:
            worst = (dmax, d["name"])
        er, ec = truth_err(ref, truth), truth_err(cand, truth)
        fam = family(d["name"])
        cat_ref[fam].append(er)
        cat_cand[fam].append(ec)
        if a.v:
            print(f"{d['name']:48s} 最大差 {dmax:.5f}  平均差 {st.mean(diffs) if diffs else float('nan'):.5f}  "
                  f"实测误差 {er:.3f} → {ec:.3f}")
    print(f"\n场景 {len(scen)} 个：和 Python 版一致（差 ≤ {a.same}）{same} 个，缺文件 / 缺行 {missing} 个；"
          f"最大差 {worst[0]:.5f}（{worst[1]}）\n")
    print("| 类别 | 场景数 | Python 版实测误差 | 新实现实测误差 | 变化 |")
    print("|---|---|---|---|---|")
    worse = []
    for fam in sorted(cat_ref, key=lambda k: st.mean(cat_ref[k])):
        r, c = st.mean(cat_ref[fam]), st.mean(cat_cand[fam])
        flag = " ✗" if c - r > a.tol else ""
        if flag:
            worse.append(fam)
        print(f"| {fam} | {len(cat_ref[fam])} | {r:.2f} | {c:.2f} | {c - r:+.2f}{flag} |")
    for s in problems[:20]:
        print("  " + s)
    ok = not missing and not worse
    print("\n结果：" + ("通过" if ok else f"不通过（变差的类别：{', '.join(worse) or '无'}；缺文件 / 缺行：{missing}）"))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
