"""One Python benchmark point, printed as a JSON line.
cfg=base: all four algorithmic optimizations off (and the pre-cache push_out) = the Python baseline (spatial grid only)
cfg=opt : everything on (the optimized Python that was ported to C++)
usage: py -3.12 perf_py.py base flat_cross 3200 3"""
import json, math, sys
sys.path.insert(0, r"<repo>\sc2_pathing")
import bench
import sim.world as W
from sim.terrain import Terrain

NEW = Terrain.push_out


def OLD(self, u, slop=0.0):        # push_out before the wall cache (verbatim from ab_wallcache.py)
    r = u.r - slop
    for ax, ay, bx, by in self.walls_near(u.x, u.y, u.r + 1.0):
        dx, dy = bx - ax, by - ay
        L2 = dx * dx + dy * dy
        if L2 <= 0.0:
            continue
        t = ((u.x - ax) * dx + (u.y - ay) * dy) / L2
        t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
        cx, cy = ax + dx * t, ay + dy * t
        ox, oy = u.x - cx, u.y - cy
        d = math.sqrt(ox * ox + oy * oy)
        if d >= r:
            continue
        side = dx * (u.y - ay) - dy * (u.x - ax)
        L = math.sqrt(L2)
        nx, ny = -dy / L, dx / L
        if (side < 0.0 and 0.0 < t < 1.0) or d <= 1e-9:
            u.x, u.y = cx + nx * r, cy + ny * r
        else:
            u.x += ox / d * (r - d)
            u.y += oy / d * (r - d)


cfg, case, n, reps = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
on = cfg == "opt"
for f in ("CORRIDOR_REUSE", "SHARE_PAIRS", "SLEEP", "PAIRS_ACROSS_LOOPS", "STATIC_MEMO", "INLINE_SKIP"):
    setattr(W, f, on)
Terrain.push_out = NEW if on else OLD
r = bench.run(case, n, reps)
print(json.dumps(dict(cfg=cfg, case=case, n=n, ms=r["ms_per_loop"], ms_min=r["ms_min"], ms_max=r["ms_max"])))
