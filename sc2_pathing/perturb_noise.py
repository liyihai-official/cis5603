r"""
噪声基线：把 Python 参照版每个单位的起始坐标随机挪 −1 / 0 / +1 个 1/4096 格点，看各类别的实测误差会动多少。
另一个实现（比如 sim_cpp 的定点数版）舍入方式不同，在拥挤 / 混沌场景里轨迹会分叉，相当于这个量级的扰动；
它的类别误差变化落在这里给出的范围内，就不算系统性变差。

用法（在 sc2_pathing 目录或任意目录）：
    py -3.12 sc2_pathing\perturb_noise.py count:n48,count:n24,eidle,hold_choke --seeds 5
类别名和 check_port.py / sim_compare.family() 的相同。结果（第四阶段用的 8 个类别）记录在 REPORT_CONTEXT.md 第 10.2 节。
"""
import argparse
import json
import random
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from check_port import read_xy, truth_err   # noqa: E402
from sim.scenario import build, load, spawn_start   # noqa: E402
from sim_compare import family   # noqa: E402

EPS = 1.0 / 4096


def run(stem, seed):
    """seed = None：原样跑；否则每个单位的起点在 x、y 上各随机挪 −1/0/+1 个格点。"""
    meta, truth, info = load(stem)
    start = spawn_start(meta, truth)
    w, modes, later = build(meta, info, truth, start)
    if seed is not None:
        rng = random.Random(seed)
        for u in w.units:
            u.x += rng.choice((-1, 0, 1)) * EPS
            u.y += rng.choice((-1, 0, 1)) * EPS
            u.px, u.py = u.x, u.y
            if u.home is not None:
                u.home = (u.x, u.y)
    out = {}
    while w.loop < meta["end_loop"]:
        if later is not None and w.loop >= meta["command_loop"]:
            later()
            later = None
        w.step()
        for u in w.units:
            out[(w.loop, u.tag)] = (u.x, u.y)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("families", help="逗号分隔的类别名，如 count:n48,eidle")
    ap.add_argument("--seeds", type=int, default=5)
    a = ap.parse_args()
    fams = set(a.families.split(","))
    cat = defaultdict(lambda: defaultdict(list))   # 类别 -> 种子 -> [各场景误差]
    for p in sorted((ROOT / "port_data" / "scenarios").glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        fam = family(d["name"])
        if fam not in fams:
            continue
        truth = read_xy(ROOT / d["truth"])
        stem = ROOT / Path(d["truth"]).with_name(Path(d["truth"]).name[: -len("_traj.csv")])
        errs = []
        for seed in [None] + list(range(1, a.seeds + 1)):
            e = truth_err(run(stem, seed), truth)
            cat[fam][seed].append(e)
            errs.append(e)
        print(f"{d['name']:52s} 原始 {errs[0]:.3f}  扰动后 {' '.join(f'{e:.3f}' for e in errs[1:])}", flush=True)
    print("\n| 类别 | 原始 | 扰动后类别平均（各种子） | 扰动 − 原始：最小 ~ 最大 | 标准差 |")
    print("|---|---|---|---|---|")
    for fam, by in sorted(cat.items()):
        base = st.mean(by[None])
        ms = [st.mean(by[s]) for s in range(1, a.seeds + 1)]
        print(f"| {fam} | {base:.3f} | {' '.join(f'{m:.3f}' for m in ms)} | {min(ms) - base:+.3f} ~ {max(ms) - base:+.3f} | "
              f"{st.pstdev(ms):.3f} |")


if __name__ == "__main__":
    main()
