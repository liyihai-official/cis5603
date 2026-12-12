"""从采集结果（collect_groups.py / collect_enemy.py 的 meta+CSV）重建场景，跑模拟，输出同格式结果。"""

import csv
import json
from collections import defaultdict
from pathlib import Path

from .units import TYPES
from .world import HOLD, IDLE, Unit, World

# Flat64（"Simple Test Map 64x64"）的可玩区域
DEFAULT_BOUNDS = (12.0, 10.0, 76.0, 74.0)
_TERRAIN_CACHE = {}


def load(stem: Path):
    """返回 (meta, 真实轨迹 {tag: {loop: (x, y)}}, 每个 tag 的 (类型, 半径, 阵营))。"""
    meta = json.loads(Path(f"{stem}_meta.json").read_text(encoding="utf-8"))
    truth = defaultdict(dict)
    info = {}
    with open(f"{stem}_traj.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            t = r["tag"]
            truth[t][int(r["loop"])] = (float(r["x"]), float(r["y"]))
            if t not in info:
                info[t] = (r["type"], float(r["radius"]), int(r.get("owner") or 1))
    return meta, truth, info


def spawn_start(meta, truth):
    """没下指令的单位在指令 loop 之前就已经动了（例如寡妇雷躲开刚刷出来的敌军），返回从这个更早的 loop 开始模拟；
    否则返回 None（照常从指令 loop 开始）。"""
    c = meta["command_loop"]
    idle_tags = [t for t, g in meta["tag_group"].items()
                 if next((x["cmd"] for x in meta["groups"] if x["name"] == g), None) is None]
    l0 = max(min(truth[t]) for t in meta["tag_group"])
    for t in idle_tags:
        a, b = truth[t].get(l0), truth[t].get(c)
        if a and b and abs(a[0] - b[0]) + abs(a[1] - b[1]) > 0.01:
            return l0
    return None


def build(meta, info, truth=None, start=None):
    """start：从这个 loop 开始（位置取真实轨迹），指令等到 command_loop 再下（见 World.pending）。"""
    c = meta["command_loop"]
    units, by_group = [], defaultdict(list)
    for i, tag in enumerate(sorted(meta["tag_group"], key=lambda t: (meta["tag_group"][t], t))):
        tname, rad, owner = info[tag]
        x, y = truth[tag][start] if start is not None else meta["start_positions"][tag]
        u = Unit(i, tag, TYPES[tname], owner, x, y, radius=rad)
        units.append(u)
        by_group[meta["tag_group"][tag]].append(u)
    rects = [(x - r, y - r, x + r, y + r) for x, y, r in meta.get("pylons", [])]
    mk = meta.get("map_key", "Flat64")
    if mk and mk != "Flat64":   # 真实地图：用 CDT 导航网格
        from .terrain import Terrain
        terrain = _TERRAIN_CACHE.get(mk) or _TERRAIN_CACHE.setdefault(mk, Terrain.from_map(mk))
        w = World(units, rects, (0.0, 0.0, float(terrain.w), float(terrain.h)), terrain=terrain)
    else:
        w = World(units, rects, DEFAULT_BOUNDS)
    w.loop = c if start is None else start
    modes = {}
    if start is not None:
        return w, modes, lambda: issue(meta, w, by_group, modes)
    issue(meta, w, by_group, modes)
    return w, modes, None


def issue(meta, w, by_group, modes):
    done = set()
    for g in meta["groups"]:
        key = g.get("joint") or g["name"]
        if key in done:
            continue
        done.add(key)
        if g.get("joint"):   # 混编：同一个 joint 的群组一起下一条指令
            names = [x["name"] for x in meta["groups"] if x.get("joint") == g["joint"]]
            members = [u for n in dict.fromkeys(names) for u in by_group.get(n, [])]
        else:
            members = by_group.get(g["name"], [])
        if not members:
            continue
        if g["cmd"] == "move":
            modes[key] = "formation" if w.move(members, tuple(g["target"])) else "converge/single"
        elif g["cmd"] == "hold":
            w.hold(members)


def run(stem: Path, out_dir: Path):
    """跑一个场景的模拟，把结果写成和采集数据同格式的 CSV + meta，返回 (输出 stem, 逐 loop 误差统计)。"""
    meta, truth, info = load(stem)
    start = spawn_start(meta, truth)
    w, modes, later = build(meta, info, truth, start)
    end = meta["end_loop"]
    rows = []
    errs = []
    final_errs = []
    while w.loop < end:
        if later is not None and w.loop >= meta["command_loop"]:
            later()
            later = None
        w.step()
        for u in w.units:
            rows.append((w.loop, u.tag, meta["tag_group"][u.tag], u.type.name, round(u.x, 4), round(u.y, 4), 0.0,
                         u.r, int(u.state in (IDLE, HOLD)), u.owner))
            t = truth[u.tag].get(w.loop)
            if t is not None:
                e = ((u.x - t[0]) ** 2 + (u.y - t[1]) ** 2) ** 0.5
                errs.append(e)
                if w.loop == end:
                    final_errs.append(e)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / Path(stem).name
    with open(f"{out}_traj.csv", "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f)
        wr.writerow(["loop", "tag", "group", "type", "x", "y", "facing", "radius", "is_idle", "owner"])
        wr.writerows(rows)
    m2 = dict(meta)
    m2["simulated"] = True
    m2["sim_group_modes"] = modes  # movers_idle_loop 沿用真实数据的值，两边指标用同一时间窗
    Path(f"{out}_meta.json").write_text(json.dumps(m2, ensure_ascii=False, indent=2), encoding="utf-8")
    errs.sort()
    stats = dict(mean=sum(errs) / len(errs) if errs else None,
                 p90=errs[int(len(errs) * 0.9)] if errs else None,
                 final=sum(final_errs) / len(final_errs) if final_errs else None)
    return out, stats
