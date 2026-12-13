"""Simulator replays for the project page.

While the page is built, scenes are run through the Python simulator (sc2_pathing/sim/):

* reference scenarios, straight from their JSON in port_data/, exactly as a port runs them. Each run is
  written as the same CSV the C++ simulator writes and its SHA-256 is compared with the reference manifest
  in sim_cpp/portable/reference/, so what the page shows is the verified reference output;
* a benchmark scene built by sc2_pathing/bench.py (a large crowd; there is no game recording of it).

The loops at the end in which nothing moves any more are cut. The trajectories are stored compactly in
assets/replays.json: positions in 1/32 cell, every `stride`-th loop, as differences from the previous
stored loop, one array per unit.
"""
import hashlib
import json
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SIM = REPO / "sc2_pathing"
SCEN = SIM / "port_data" / "scenarios"
MANIFEST = REPO / "sim_cpp" / "portable" / "reference" / "scenarios_float.sha256"
Q = 32            # positions stored in 1/32 cell (well below a pixel at the drawn scale)
STILL = 1e-3      # a unit that moves less than this in a loop counts as standing still (cells)
TAIL = 16         # loops kept after the last movement

# key, source, labels (en, zh), what it shows (en, zh)
#   source = ("json", scenario stem) or ("bench", case, units)
SCENES = [
    ("crowd", ("bench", "flat_cross", 200),
     ("200 zerglings, head-on", "200 只小狗迎面对穿"),
     ("Two blocks of 100 zerglings walk into each other. Units moving in different directions slide sideways, "
      "units moving the same way separate along the line between them, and the blocks pass through each other. "
      "This is the benchmark scene flat_cross of bench.py; there is no game recording of it.",
      "两个各 100 只小狗的方阵迎面相撞。方向不同的单位侧滑避让，同向的单位沿连心线分开，两个方阵互相穿过。"
      "这是 bench.py 里的基准场景 flat_cross，没有对应的游戏录像。")),
    ("ultra", ("json", "hold4_ultralisk_s11_20261123_115110"),
     ("Ultralisk vs. holding zealots", "雷兽对坚守的狂热者"),
     ("Four zealots hold a 4-cell gap in a wall of pylons. The ultralisk's AlliedPushPriority is strictly higher "
      "than theirs, so it pushes the holders aside and walks through.",
      "4 个狂热者坚守水晶塔墙上的 4 格缺口。雷兽的 AlliedPushPriority 严格高于它们，所以能把坚守的单位推开、穿过去。")),
    ("lings", ("json", "hold4_lings24_s11_20261123_115253"),
     ("24 zerglings vs. the same gap", "24 只小狗对同一个缺口"),
     ("The same gap, held by the same zealots, but 24 zerglings: their push priority is not higher, so they "
      "cannot push the holders aside, and none gets through.",
      "同一个缺口、同样坚守的狂热者，换成 24 只小狗：它们的推挤优先级不更高，推不开坚守的单位，一只也过不去。")),
    ("keep", ("json", "form_zergling_6x4_sp1_s11_20261123_131735"),
     ("Formation kept", "保持阵型"),
     ("A 6 × 4 block, 1 cell apart: its bounding box, radii included, is 5.75 cells, at most 6.0, so the group "
      "keeps its formation and every unit walks to the target plus its own offset.",
      "6 × 4 的方阵，间距 1 格：包围盒（含半径）5.75 格，不超过 6.0，所以保持阵型，每个单位走向目标点加上自己的偏移。")),
    ("converge", ("json", "form_zergling_6x4_sp1.4_s11_20261123_131811"),
     ("Group converges", "汇聚到一点"),
     ("The same block 1.4 cells apart: the bounding box is 7.75 cells, more than 6.0, so the group converges on "
      "the target instead.",
      "同样的方阵，间距 1.4 格：包围盒 7.75 格，超过 6.0，于是整组改为汇聚到目标点。")),
]


def _sim():
    if str(SIM) not in sys.path:
        sys.path.insert(0, str(SIM))


def _manifest():
    out = {}
    for line in MANIFEST.read_text(encoding="utf-8").splitlines():
        if line.strip():
            h, rel = line.split(maxsplit=1)
            out[Path(rel).name] = h
    return out


def run_json(stem):
    """A reference scenario from its JSON. Returns (scene description, frames, sha256 of the reference CSV)."""
    _sim()
    from sim.units import TYPES
    from sim.world import Unit, World

    d = json.loads((SCEN / f"{stem}.json").read_text(encoding="utf-8"))
    units = [Unit(u["id"], u["tag"], TYPES[u["type"]], u["owner"], u["x"], u["y"], radius=u["radius"])
             for u in d["units"]]
    w = World(units, [tuple(r) for r in d["rects"]], tuple(d["bounds"]))
    w.loop = d["start_loop"]
    cmds, ci = d["commands"], 0
    csv = ["loop,tag,x,y\n"]
    frames = [[(u.x, u.y) for u in w.units]]
    while w.loop < d["end_loop"]:
        # as sim/scenario.py and sim_cpp: issue every order due at this loop before stepping
        while ci < len(cmds) and cmds[ci]["loop"] <= w.loop:
            c = cmds[ci]
            ci += 1
            members = [w.units[i] for i in c["ids"]]
            if c["kind"] == "move":
                w.move(members, tuple(c["target"]))
            else:
                w.hold(members)
        w.step()
        csv.extend("%d,%s,%.17g,%.17g\n" % (w.loop, u.tag, u.x, u.y) for u in w.units)
        frames.append([(u.x, u.y) for u in w.units])
    role = {}
    for gi, c in enumerate(cmds):
        for i in c["ids"]:
            role[i] = "hold" if c["kind"] == "hold" else f"g{gi}"
    desc = dict(name=d["name"], rects=d["rects"],
                targets=[c["target"] for c in cmds if c["kind"] == "move"],
                units=[dict(r=u["radius"], role=role.get(u["id"], "idle")) for u in d["units"]])
    return desc, frames, hashlib.sha256("".join(csv).encode("utf-8")).hexdigest()


def run_bench(case, n, max_loops=900):
    """A benchmark scene of sc2_pathing/bench.py, run until every unit has stopped."""
    _sim()
    import bench

    w = bench.make(case, n)
    groups = {}
    for gi, (key, us) in enumerate(_bench_groups(case, w)):
        for u in us:
            groups[u.id] = f"g{gi}"
    frames = [[(u.x, u.y) for u in w.units]]
    while len(frames) <= max_loops:
        w.step()
        frames.append([(u.x, u.y) for u in w.units])
        if not any(u.moving for u in w.units):
            break
    targets = [list(t) for t in _bench_targets(case)]
    desc = dict(name=f"bench.py {case}, {n} units", rects=[], targets=targets,
                units=[dict(r=u.r, role=groups.get(u.id, "idle")) for u in w.units])
    return desc, frames, None


def _bench_groups(case, w):
    if case == "flat_cross":       # bench.make: the first half walks right, the second half left
        h = len(w.units) // 2
        return [("a", w.units[:h]), ("b", w.units[h:])]
    return [("all", w.units)]


def _bench_targets(case):
    return {"flat_cross": [(88, 64), (40, 64)]}.get(case, [])


def _last_moving(frames):
    last = 0
    for f in range(1, len(frames)):
        if any(math.hypot(a[0] - b[0], a[1] - b[1]) > STILL for a, b in zip(frames[f], frames[f - 1])):
            last = f
    return last


def build(out_dir):
    """Write out_dir/replays.json; return per-scene info for the page template."""
    man = _manifest()
    scenes, info = [], []
    for key, src, label, rule in SCENES:
        if src[0] == "json":
            desc, frames, h = run_json(src[1])
            verified = man.get(f"{src[1]}_traj.csv") == h
            if not verified:
                print(f"warning: replay of {src[1]} does not match the reference hash")
        else:
            desc, frames, h = run_bench(src[1], src[2])
            verified = None                 # no reference output to compare with
        frames = frames[:min(len(frames), _last_moving(frames) + TAIL + 1)]
        n_units = len(desc["units"])
        stride = 1 if n_units < 100 else 2
        kept = frames[::stride]
        tracks = []
        for k in range(n_units):
            prev, seq = None, []
            for fr in kept:
                q = (round(fr[k][0] * Q), round(fr[k][1] * Q))
                seq.extend(q if prev is None else (q[0] - prev[0], q[1] - prev[1]))
                prev = q
            tracks.append(seq)
        xs = [p[0] for fr in frames for p in fr] + [r[v] for r in desc["rects"] for v in (0, 2)]
        ys = [p[1] for fr in frames for p in fr] + [r[v] for r in desc["rects"] for v in (1, 3)]
        xs += [t[0] for t in desc["targets"]]
        ys += [t[1] for t in desc["targets"]]
        scenes.append(dict(key=key, name=desc["name"], q=Q, stride=stride, loops=(len(kept) - 1) * stride,
                           box=[min(xs), min(ys), max(xs), max(ys)], rects=desc["rects"], targets=desc["targets"],
                           units=desc["units"], tracks=tracks))
        info.append(dict(key=key, src=src, label=label, rule=rule, verified=verified, n=n_units,
                         loops=(len(kept) - 1) * stride))
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "replays.json").write_text(json.dumps(dict(scenes=scenes), separators=(",", ":")), encoding="utf-8")
    return info


if __name__ == "__main__":
    for s in build(Path(sys.argv[1] if len(sys.argv) > 1 else ".")):
        print(s["key"], s["verified"], s["n"], s["loops"])
