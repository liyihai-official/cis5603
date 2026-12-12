r"""
逐位比对：在 Python 里跑同样的场景（完整精度），和 sim_cpp 的输出（%.17g，能逐位读回）比较每个坐标是否完全相等。
check_port.py 只能比到 1e-4（data_sim/ 的坐标保留 4 位小数），这个工具比的是浮点数本身。

用法（在任意目录）：
    py -3.12 sim_cpp\tools\compare_exact.py <sim_cpp 输出目录> [--map 地图名] [--only 名字片段]   # 默认比全部 242 个
"""
import argparse
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY_ROOT = HERE.parent.parent / "sc2_pathing"
sys.path.insert(0, str(PY_ROOT))

from sim.scenario import build, load, spawn_start   # noqa: E402


def python_positions(stem):
    """和 sim/scenario.py 的 run() 一样跑，但记录完整精度的坐标 {(loop, tag): (x, y)}。"""
    meta, truth, info = load(stem)
    start = spawn_start(meta, truth)
    w, modes, later = build(meta, info, truth, start)
    out = {}
    while w.loop < meta["end_loop"]:
        if later is not None and w.loop >= meta["command_loop"]:
            later()
            later = None
        w.step()
        for u in w.units:
            out[(w.loop, u.tag)] = (u.x, u.y)
    return out


def cpp_positions(path):
    out = {}
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out[(int(r["loop"]), r["tag"])] = (float(r["x"]), float(r["y"]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("--map", help="只比这张地图的场景（默认全部）")
    ap.add_argument("--only")
    a = ap.parse_args()
    exact = differ = missing = 0
    worst = (0.0, "")
    first_bad = []
    for p in sorted((PY_ROOT / "port_data" / "scenarios").glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        if a.map and d["map"] != a.map:
            continue
        if a.only and a.only not in d["name"]:
            continue
        cpp_file = Path(a.outdir) / Path(d["reference"]).relative_to("data_sim")
        if not cpp_file.exists():
            missing += 1
            continue
        stem = PY_ROOT / Path(d["truth"]).with_name(Path(d["truth"]).name[: -len("_traj.csv")])
        py_pos, cc_pos = python_positions(stem), cpp_positions(cpp_file)
        bad, dmax, first = 0, 0.0, None
        for k, (x, y) in py_pos.items():
            c = cc_pos.get(k)
            if c is None:
                bad += 1
                first = first or (k, "missing")
                continue
            if c != (x, y):
                bad += 1
                dmax = max(dmax, abs(c[0] - x), abs(c[1] - y))
                first = first or (k, (x, y), c)
        if bad == 0 and len(cc_pos) == len(py_pos):
            exact += 1
        else:
            differ += 1
            if len(first_bad) < 10:
                first_bad.append((d["name"], bad, dmax, first))
            if dmax > worst[0]:
                worst = (dmax, d["name"])
    print(f"逐位一致 {exact} 个，不一致 {differ} 个，缺文件 {missing} 个；最大差 {worst[0]:.3e}（{worst[1]}）")
    for name, bad, dmax, first in first_bad:
        print(f"  {name}: {bad} 个坐标不同，最大差 {dmax:.3e}，第一个：{first}")
    sys.exit(0 if differ == 0 and missing == 0 else 1)


if __name__ == "__main__":
    main()
