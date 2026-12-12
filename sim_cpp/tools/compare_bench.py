r"""
大规模逐位比对：sim_cpp.exe bench --dump <目录> 写出每个基准点跑完后的位置；这里在 Python 里用 bench.py 的同一个场景
跑同样的步数，逐个比较坐标是否完全相等。基准场景最多 3200 个单位，比 242 个对照场景大得多，用来检验优化在大规模下仍然逐位不变。

用法：
    py -3.12 sim_cpp\tools\compare_bench.py <dump 目录> [--only 文件名片段]
"""
import argparse
import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY_ROOT = HERE.parent.parent / "sc2_pathing"
sys.path.insert(0, str(PY_ROOT))

import bench   # noqa: E402   sc2_pathing/bench.py


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dump_dir")
    ap.add_argument("--only")
    a = ap.parse_args()
    ok = bad = 0
    for f in sorted(Path(a.dump_dir).glob("*.csv")):
        if a.only and a.only not in f.name:
            continue
        case, n = f.stem.rsplit("_", 1)
        with open(f, encoding="utf-8") as fh:
            loops = int(fh.readline().split(",")[1])
            cpp = {int(r["id"]): (float(r["x"]), float(r["y"])) for r in csv.DictReader(fh)}
        w = bench.make(case, int(n))
        for _ in range(loops):
            w.step()
        diff = [u.id for u in w.units if cpp.get(u.id) != (u.x, u.y)]
        same = not diff and len(cpp) == len(w.units)
        ok += same
        bad += not same
        print(f"{f.stem:20s} units {len(w.units):5d} loops {loops:3d}  " +
              ("逐位一致" if same else f"不一致：{len(diff)} 个单位，例如 id {diff[:3]}"), flush=True)
    print(f"\n逐位一致 {ok} 个，不一致 {bad} 个")
    sys.exit(0 if bad == 0 else 1)


if __name__ == "__main__":
    main()
