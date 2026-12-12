r"""
两个模型变体的准确度比较（集合，而不是单次运行）。

每个变体跑一组输出目录：原样一次 + 若干次 --jitter（每个单位起点挪 ±1/4096）。对每个目录算每个类别的实测误差
（和 check_port.py 相同：每个场景所有 loop、所有单位的平均位置误差，再按类别平均），于是每个类别得到一组样本。
比较两组样本的均值，给出差值和 Welch t。拥挤场景对 1/4096 的扰动就会分叉，单次运行的差别里混着这种噪声；
集合均值才是"模型本身"的准确度。

用法：
    py -3.12 sim_cpp\tools\ensemble_compare.py --a <目录...> --b <目录...> [--names 全局 分块] [--out 表.md]
目录布局和 sim_cpp run --out 的相同（data_groups/、data_enemy/）。
"""
import argparse
import json
import math
import statistics as st
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY_ROOT = HERE.parent.parent / "sc2_pathing"
sys.path.insert(0, str(PY_ROOT))

from check_port import read_xy, truth_err   # noqa: E402
from sim_compare import family   # noqa: E402


def scenarios():
    out = []
    for p in sorted((PY_ROOT / "port_data" / "scenarios").glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        out.append((d["name"], family(d["name"]), d["truth"], str(Path(d["reference"]).relative_to("data_sim"))))
    return out


def scenario_errors(args):
    """一个场景在所有目录里的实测误差（真值只读一次）。"""
    name, truth_rel, rel, dirs = args
    truth = read_xy(PY_ROOT / truth_rel)
    return name, [truth_err(read_xy(Path(d) / rel), truth) for d in dirs]


def welch_t(a, b):
    if len(a) < 2 or len(b) < 2:
        return float("nan")
    va, vb = st.variance(a), st.variance(b)
    se = math.sqrt(va / len(a) + vb / len(b))
    return (st.mean(b) - st.mean(a)) / se if se > 0 else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", nargs="+", required=True)
    ap.add_argument("--b", nargs="+", required=True)
    ap.add_argument("--names", nargs=2, default=["A", "B"])
    ap.add_argument("--out")
    ap.add_argument("--min-effect", type=float, default=0.01, help="算作有实际意义的最小差（格）")
    a = ap.parse_args()
    dirs = a.a + a.b
    sc = scenarios()
    with ProcessPoolExecutor() as ex:
        res = dict(ex.map(scenario_errors, [(n, t, r, dirs) for n, _, t, r in sc]))
    na = len(a.a)
    # 类别 -> 每次运行的类别平均误差
    cat_a, cat_b = defaultdict(lambda: [[] for _ in a.a]), defaultdict(lambda: [[] for _ in a.b])
    for name, fam, _, _ in sc:
        errs = res[name]
        for k in range(na):
            cat_a[fam][k].append(errs[k])
        for k in range(len(a.b)):
            cat_b[fam][k].append(errs[na + k])
    rows = []
    for fam in cat_a:
        sa = [st.mean(v) for v in cat_a[fam]]
        sb = [st.mean(v) for v in cat_b[fam]]
        rows.append((st.mean(sa), fam, len(cat_a[fam][0]), sa, sb))
    rows.sort()
    A, B = a.names
    lines = [f"| 类别 | 场景数 | {A} 均值 ± sd | {B} 均值 ± sd | {B} − {A} | Welch t |", "|---|---|---|---|---|---|"]
    worse = []
    for _, fam, n, sa, sb in rows:
        t = welch_t(sa, sb)
        d = st.mean(sb) - st.mean(sa)
        # 既要统计上显著（|t| > 3），也要有实际意义（|差| ≥ MIN_EFFECT 格）：确定性很强的类别 sd ≈ 0，
        # 0.001 格的差也会给出很大的 t
        real = abs(d) >= a.min_effect and abs(t) > 3
        flag = (" ↑" if d > 0 else " ↓") if real else ""
        if real and d > 0:
            worse.append(fam)
        sda = st.stdev(sa) if len(sa) > 1 else 0.0
        sdb = st.stdev(sb) if len(sb) > 1 else 0.0
        lines.append(f"| {fam} | {n} | {st.mean(sa):.3f} ± {sda:.3f} | {st.mean(sb):.3f} ± {sdb:.3f} | {d:+.3f} | {t:+.1f}{flag} |")
    # 全部场景的平均（每次运行先对 242 个场景平均）
    alla = [st.mean(res[name][k] for name, *_ in sc) for k in range(na)]
    allb = [st.mean(res[name][na + k] for name, *_ in sc) for k in range(len(a.b))]
    lines.append(f"| **全部 {len(sc)} 个场景** | | {st.mean(alla):.3f} ± {st.stdev(alla):.3f} | {st.mean(allb):.3f} ± "
                 f"{st.stdev(allb):.3f} | {st.mean(allb) - st.mean(alla):+.3f} | {welch_t(alla, allb):+.1f} |")
    text = "\n".join(lines)
    text += (f"\n\n每个变体 {na} / {len(a.b)} 次运行；↑ / ↓ = {B} 显著更差 / 更好（|t| > 3 且 |差| ≥ {a.min_effect} 格）。"
             f"显著更差的类别：{', '.join(worse) or '无'}\n")
    print(text)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
