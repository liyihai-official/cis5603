r"""
导出真实地图的寻路数据和 query_pathing 真值，用于 CDT 寻路的对照。

每张图输出 data_maps/<地图>.npz 和 <地图>.json：
  - pathing / placement / height：开局时的寻路网格、建造网格、地形高度（[y][x]）
  - 中立单位：矿、气、可破坏岩石等（类型、位置、半径、占地半径）
  - 起始位置、可玩区域
  - queries：固定随机种子抽取的点对，及游戏 query_pathing 给出的路径长度（0 = 不可达）

用法：
    .\.venv\Scripts\python.exe sc2_pathing\export_map.py AcropolisLE [更多地图名...]
    .\.venv\Scripts\python.exe sc2_pathing\export_map.py --all
"""

import json
import random
import sys
from pathlib import Path

import numpy as np
from sc2 import maps
from sc2.bot_ai import BotAI
from sc2.data import Difficulty, Race
from sc2.main import run_game
from sc2.player import Bot, Computer
from sc2.position import Point2

OUT = Path(__file__).resolve().parent / "data_maps"
LADDER = ["AcropolisLE", "DiscoBloodbathLE", "EphemeronLE", "ThunderbirdLE", "TritonLE", "WintersGateLE",
          "WorldofSleepersLE"]
N_PAIRS = 400


class Exporter(BotAI):
    def __init__(self, name):
        super().__init__()
        self.name = name

    async def on_step(self, iteration):
        if iteration > 0:
            return
        gi = self.game_info
        pathing = gi.pathing_grid.data_numpy.astype(np.uint8)
        placement = gi.placement_grid.data_numpy.astype(np.uint8)
        height = gi.terrain_height.data_numpy.astype(np.uint8)
        pa = gi.playable_area
        neutral = []
        for u in self.all_units:
            if u.owner_id in (1, 2):
                continue
            # 不用 u.type_id：地图里有 burnysc2 枚举不认识的新单位类型（如 2009），直接用原始 id 和游戏数据里的名字
            tid = u._proto.unit_type
            try:
                tname = self.game_data.units[tid]._proto.name
            except Exception:  # noqa: BLE001
                tname = f"ID_{tid}"
            try:
                fp = u.footprint_radius
            except Exception:  # noqa: BLE001
                fp = None
            neutral.append(dict(type=tname, type_id=tid, x=u.position.x, y=u.position.y, radius=u.radius,
                                footprint=fp))
        # 抽点：可走格子的中心（排除离中立单位太近的）
        rng = random.Random(12345)
        cells = [(x, y) for y in range(pa.y, pa.y + pa.height) for x in range(pa.x, pa.x + pa.width)
                 if pathing[y, x]]
        blockers = [(n["x"], n["y"], max(n["footprint"] or 0.0, n["radius"]) + 1.0) for n in neutral]

        def ok(p):
            return all((p[0] - bx) ** 2 + (p[1] - by) ** 2 > br * br for bx, by, br in blockers)

        pts = []
        while len(pts) < 2 * N_PAIRS:
            c = rng.choice(cells)
            p = (c[0] + 0.5, c[1] + 0.5)
            if ok(p):
                pts.append(p)
        pairs = [(pts[2 * i], pts[2 * i + 1]) for i in range(N_PAIRS)]
        dists = []
        for k in range(0, len(pairs), 100):
            chunk = pairs[k:k + 100]
            dists += await self.client.query_pathings([[Point2(a), Point2(b)] for a, b in chunk])
        OUT.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(OUT / f"{self.name}.npz", pathing=pathing, placement=placement, height=height)
        meta = dict(map=self.name, map_name=gi.map_name, map_size=[gi.map_size.width, gi.map_size.height],
                    playable_area=[pa.x, pa.y, pa.width, pa.height],
                    start_locations=[[p.x, p.y] for p in gi.start_locations] + [list(self.start_location)],
                    neutral=neutral,
                    queries=[dict(a=a, b=b, d=d) for (a, b), d in zip(pairs, dists)])
        (OUT / f"{self.name}.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        unreachable = sum(1 for d in dists if not d)
        print(f"[saved] {self.name}: grid {pathing.shape}, neutral {len(neutral)}, "
              f"pairs {len(pairs)} (unreachable {unreachable})")
        await self.client.leave()


def main():
    names = LADDER if sys.argv[1:] == ["--all"] else sys.argv[1:]
    for n in names:
        # disable_fog：否则迷雾里的矿/气不会出现在单位列表里，寻路网格也只标出自己视野内的矿
        run_game(maps.get(n), [Bot(Race.Terran, Exporter(n)), Computer(Race.Zerg, Difficulty.VeryEasy)],
                 realtime=False, random_seed=1, disable_fog=True)


if __name__ == "__main__":
    main()
