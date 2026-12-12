r"""
SC2 坐标是不是定点数：看坐标是不是 1/2^k 的整数倍。

  py -3.12 sc2_pathing\coord_precision.py            # 扫已有的轨迹 CSV（坐标取整到 4 位小数，只能检查到 1/512）
  py -3.12 sc2_pathing\coord_precision.py --raw      # 扫 data_raw/ 下未取整的原始坐标（sc2_raw_coords.py 采的）

对每个 k，统计 |v·2^k − 最近整数| 的分布：如果坐标是 1/2^k 的倍数，偏差应全在取整误差以内；否则在 [0, 0.5] 均匀分布（均值约 0.25）。
"""
import csv
import glob
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def frac_err(v, k):
    s = v * (1 << k)
    return abs(s - round(s))


def report(vals, label, ks, tol_of):
    print(f"\n{label}：{len(vals)} 个值")
    print("| 步长 | 允许偏差（取整误差） | 偏差在允许内的比例 | 平均偏差（随机时约 0.25） |")
    print("|---|---|---|---|")
    for k in ks:
        tol = tol_of(k)
        errs = [frac_err(v, k) for v in vals]
        ok = sum(1 for e in errs if e <= tol) / len(errs)
        print(f"| 1/{1 << k} | {tol:.4f} | {ok:.1%} | {sum(errs) / len(errs):.4f} |")


def scan_rounded():
    xs, ys, moves = [], [], []
    files = []
    for src in ("data_groups", "data_enemy"):
        files += glob.glob(str(ROOT / src / "*_traj.csv"))
    for f in files:
        prev = {}
        with open(f, encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                x, y = float(r["x"]), float(r["y"])
                xs.append(x)
                ys.append(y)
                p = prev.get(r["tag"])
                if p and (p[0] != x or p[1] != y):
                    moves.append(x - p[0])
                    moves.append(y - p[1])
                prev[r["tag"]] = (x, y)
    vals = xs + ys
    # 4 位小数取整：v 的误差 ≤ 0.00005，乘 2^k 后 ≤ 0.00005·2^k
    report(vals, f"已有轨迹的坐标（{len(files)} 个文件，取整到 4 位小数）", range(2, 10), lambda k: 0.00005 * (1 << k) + 1e-9)


def scan_raw():
    files = sorted(glob.glob(str(ROOT / "data_raw" / "*.json")))
    pos, disp, facing = [], [], []
    for f in files:
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        prev = {}
        for loop, units in d["frames"]:
            for tag, x, y, fc in units:
                pos += [x, y]
                facing.append(fc)
                p = prev.get(tag)
                if p and (p[0] != x or p[1] != y):
                    disp += [x - p[0], y - p[1]]
                prev[tag] = (x, y)
    # float32 在 0~256 范围内的精度约 2^-16，所以 k ≤ 14 时允许偏差取 1e-6
    report(pos, f"原始坐标（{len(files)} 个文件，float32）", range(4, 17), lambda k: 2.0 ** (k - 17))
    if disp:
        report([v for v in disp if v != 0.0], "原始每 loop 位移（x、y 分量）", range(4, 17), lambda k: 2.0 ** (k - 17))
    # 朝向：看是不是 2π/2^k 的倍数
    if facing:
        f2 = [v / (2 * math.pi) for v in facing]
        report(f2, "原始朝向 / 2π", range(4, 17), lambda k: 2.0 ** (k - 20))
    # 最小非零位移
    nz = sorted({abs(v) for v in disp if v != 0.0})
    if nz:
        print("\n最小的几个非零位移分量：", [f"{v:.8f} (= {v * 4096:.4f}/4096)" for v in nz[:8]])


if __name__ == "__main__":
    scan_raw() if "--raw" in sys.argv else scan_rounded()
