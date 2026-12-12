r"""
把对照场景导出成和语言无关的 JSON，给移植版（C++ / Rust 等）读。移植版读同样的输入、写同样格式的轨迹，再用 check_port.py 验收。

输出（port_data/）：
  constants.json            sim/world.py 里的全部规则常数 + 单位表
  maps/<地图>.txt           真实地图的可走网格：第一行 "宽 高"，之后每行一个 y（从 0 开始，自下而上），'1' = 可走
  scenarios/<采集文件名>.json  一个场景：
      map            "Flat64"（平地 + 矩形障碍）或真实地图名（对应 maps/<地图>.txt）
      bounds         [x0, y0, x1, y1]，单位不能出这个范围
      rects          矩形障碍 [x0, y0, x1, y1]（水晶塔等；真实地图上也要盖进可走网格）
      start_loop     模拟从这个 loop 开始（第一次 step 之后是 start_loop + 1）
      end_loop       模拟到这个 loop 为止
      units          [{id, tag, type, radius, speed, allied_pp, unarmed, owner, x, y}]，按 id 排序；speed 是格/游戏秒
      commands       [{loop, kind: "move" | "hold", ids: [...], target: [x, y] | null}]，按下达顺序；
                     loop = 在这个 loop 的 step 之前下达（start_loop 时就是一开始）
      reference      Python 版的输出 CSV（相对 sc2_pathing/）
      truth          SC2 实测轨迹 CSV（相对 sc2_pathing/）

移植版的输出：和 data_sim/ 一样的 CSV（至少要有 loop, tag, x, y 四列，每个 loop step 之后每个单位一行），
放在 <输出目录>/<data_groups 或 data_enemy>/<场景>_traj.csv。

用法：
    py -3.12 sc2_pathing\export_scenarios.py
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import sim.world as W                                 # noqa: E402
from sim.scenario import build, load, spawn_start     # noqa: E402
from sim.units import TYPES                           # noqa: E402

OUT = ROOT / "port_data"
SOURCES = ["data_groups", "data_enemy"]


def stems():
    for src in SOURCES:
        for meta in sorted((ROOT / src).glob("*_s11_*_meta.json")):
            yield src, Path(str(meta)[: -len("_meta.json")])


def export_constants():
    consts = {k: v for k, v in vars(W).items() if k.isupper() and isinstance(v, (int, float, str, bool, type(None)))}
    units = {n: dict(radius=t.radius, speed=t.speed, allied_pp=t.allied_pp, unarmed=t.unarmed) for n, t in TYPES.items()}
    (OUT / "constants.json").write_text(json.dumps(dict(world=consts, units=units), ensure_ascii=False, indent=1),
                                        encoding="utf-8")


def export_map(name):
    p = OUT / "maps" / f"{name}.txt"
    if p.exists():
        return
    from sim.terrain import Terrain
    t = Terrain.from_map(name)
    p.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"{t.w} {t.h}"] + ["".join("1" if c else "0" for c in row) for row in t.base]
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")


def export_one(src, stem):
    meta, truth, info = load(stem)
    start = spawn_start(meta, truth)
    cmds = []
    orig_move, orig_hold = W.World.move, W.World.hold

    def rec_move(self, units, target):
        cmds.append(dict(loop=self.loop, kind="move", ids=sorted(u.id for u in units), target=[target[0], target[1]]))
        return orig_move(self, units, target)

    def rec_hold(self, units):
        cmds.append(dict(loop=self.loop, kind="hold", ids=sorted(u.id for u in units), target=None))
        return orig_hold(self, units)

    W.World.move, W.World.hold = rec_move, rec_hold
    try:
        w, modes, later = build(meta, info, truth, start)
        units = [dict(id=u.id, tag=u.tag, type=u.type.name, radius=u.r, speed=u.type.speed, allied_pp=u.pp,
                      unarmed=u.type.unarmed, owner=u.owner, x=u.x, y=u.y) for u in w.units]
        start_loop = w.loop
        if later is not None:
            w.loop = meta["command_loop"]      # 推迟下达的指令记成 command_loop
            later()
    finally:
        W.World.move, W.World.hold = orig_move, orig_hold
    mk = meta.get("map_key", "Flat64") or "Flat64"
    if mk != "Flat64":
        export_map(mk)
    name = stem.name.split("_2026")[0]
    d = dict(name=name, map=mk, bounds=list(w.bounds), rects=[list(r) for r in w.rects], start_loop=start_loop,
             end_loop=meta["end_loop"], units=units, commands=cmds,
             reference=f"data_sim/{src}/{stem.name}_traj.csv", truth=f"{src}/{stem.name}_traj.csv")
    # 文件名用采集时的完整名字（带时间戳）：同一种子可能采过两次
    (OUT / "scenarios" / f"{stem.name}.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return d


def main():
    (OUT / "scenarios").mkdir(parents=True, exist_ok=True)
    export_constants()
    n, maps_used, ncmd = 0, set(), 0
    for src, stem in stems():
        d = export_one(src, stem)
        n += 1
        ncmd += len(d["commands"])
        if d["map"] != "Flat64":
            maps_used.add(d["map"])
    print(f"[export] {n} 个场景、{ncmd} 条指令、{len(maps_used)} 张真实地图 → {OUT}")


if __name__ == "__main__":
    main()
