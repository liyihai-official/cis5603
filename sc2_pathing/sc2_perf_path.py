r"""
真实地图上地面大群寻路的开销：SC2 每个 game loop 的耗时。

一局：在起点刷 N 只小狗 → 逐 loop 计时 BASE_LOOPS（基线）→ 下移动指令 → 再逐 loop 计时 FINE_LOOPS（看下指令那一刻的寻路尖峰）
     → 改成每次请求跑 STEP 个 loop，直到下指令后 RUN_LOOPS（看移动途中的开销、有没有周期性的重算）。
  --cmd group      ：一条群体指令（框选后右键）
  --cmd individual ：每只单独一条指令（同一个请求里发 N 条）
  --map ThunderbirdLE ：真实地图，路线 (89,123) → (117,58)，约 70 格、要绕地形
  --map Flat128       ：平地，同样的位移 (28,−65)，直线
每次请求记录：墙钟 / 跑的 loop 数 = 每 loop 毫秒，还在走的单位数，平均速度。

用法：
    .\.venv\Scripts\python.exe sc2_pathing\sc2_perf_path.py --map ThunderbirdLE --n 200 --cmd group
输出：data_perf/path_<map>_<cmd>_n<N>.json
"""

import argparse
import json
import math
import sys
import time
from pathlib import Path

from s2clientprotocol import raw_pb2 as raw_pb
from s2clientprotocol import sc2api_pb2 as sc_pb
from sc2 import maps
from sc2.bot_ai import BotAI
from sc2.data import Difficulty, Race
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.main import run_game
from sc2.player import Bot, Computer
from sc2.position import Point2

OUT_DIR = Path(__file__).resolve().parent / "data_perf"
BASE_LOOPS = 48
FINE_LOOPS = 96
RUN_LOOPS = 900
STEP = 8
SPACING = 0.8
ROUTES = {
    "ThunderbirdLE": ((89.0, 123.0), (117.0, 58.0)),
    "Flat128": ((62.0, 106.5), (90.0, 41.5)),     # 同样的位移 (28, −65)，平地直线
}


def block(center: Point2, n: int):
    cols = max(1, int(math.ceil(math.sqrt(n))))
    rows = int(math.ceil(n / cols))
    x0 = center.x - (cols - 1) * SPACING / 2
    y0 = center.y - (rows - 1) * SPACING / 2
    return [Point2((x0 + (i % cols) * SPACING, y0 + (i // cols) * SPACING)) for i in range(n)]


class PathPerf(BotAI):
    def __init__(self, map_key, n, cmd):
        super().__init__()
        self.map_key, self.n, self.cmd_kind = map_key, n, cmd
        self.phase = "spawn"
        self.rec = []
        self.prev = None

    async def on_start(self):
        self.client.game_step = 1
        s, t = ROUTES[self.map_key]
        self.start, self.target = Point2(s), Point2(t)

    def lings(self):
        return self.units(U.ZERGLING)

    async def on_step(self, iteration):
        now = time.perf_counter()
        loop = self.state.game_loop
        if self.phase == "spawn":
            cmds = [[U.ZERGLING, 1, p, 1] for p in block(self.start, self.n)]
            for i in range(0, len(cmds), 200):
                await self.client.debug_create_unit(cmds[i:i + 200])
            self.phase = "settle"
            self.settle_start = loop
            return
        if self.phase == "settle":
            if self.lings().amount >= self.n * 0.9 or loop >= self.settle_start + 96:
                self.phase = "base"
                self.base_start = loop
                self.t_last, self.l_last = time.perf_counter(), loop
            return
        steps = loop - self.l_last
        dt = (now - self.t_last) * 1000 / max(1, steps)
        lings = self.lings()
        pos = {u.tag: u.position for u in lings}
        spd = 0.0
        if self.prev and steps:
            ds = [pos[t].distance_to(self.prev[t]) for t in pos if t in self.prev]
            spd = sum(ds) / len(ds) / steps * 16 if ds else 0.0
        self.prev = pos
        moving = sum(1 for u in lings if not u.is_idle)
        if self.phase in ("fine", "run"):
            rel = loop - self.cmd_loop
        else:
            rel = loop - self.base_start - BASE_LOOPS
        self.rec.append(dict(loop=rel, steps=steps, ms=round(dt, 4), phase=self.phase, moving=moving, speed=round(spd, 3)))
        if self.phase == "base" and loop >= self.base_start + BASE_LOOPS:
            await self.command()
            self.cmd_loop = loop
            self.phase = "fine"
        elif self.phase == "fine" and loop >= self.cmd_loop + FINE_LOOPS:
            self.client.game_step = STEP
            self.phase = "run"
        elif self.phase == "run" and (loop >= self.cmd_loop + RUN_LOOPS or moving == 0):
            self.save(lings)
            self.phase = "done"
            await self.client.leave()
            return
        self.t_last, self.l_last = time.perf_counter(), loop     # 下指令和本地统计不算进 SC2 的时间

    async def command(self):
        tags = sorted(self.lings().tags)
        groups = [tags] if self.cmd_kind == "group" else [[t] for t in tags]
        actions = []
        for g in groups:
            c = raw_pb.ActionRawUnitCommand(ability_id=AbilityId.MOVE_MOVE.value, unit_tags=g)
            c.target_world_space_pos.x, c.target_world_space_pos.y = self.target.x, self.target.y
            actions.append(sc_pb.Action(action_raw=raw_pb.ActionRaw(unit_command=c)))
        await self.client._execute(action=sc_pb.RequestAction(actions=actions))

    def save(self, lings):
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        arrived = sum(1 for u in lings if u.distance_to(self.target) < 6)
        p = OUT_DIR / f"path_{self.map_key}_{self.cmd_kind}_n{self.n}.json"
        p.write_text(json.dumps(dict(map=self.map_key, n=self.n, cmd=self.cmd_kind, units=lings.amount, arrived=arrived,
                                     step=STEP, rec=self.rec), indent=0), encoding="utf-8")
        print(f"[saved] {p} units={lings.amount} arrived={arrived} last_loop={self.rec[-1]['loop']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--map", default="ThunderbirdLE", choices=list(ROUTES))
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--cmd", default="group", choices=["group", "individual"])
    args = ap.parse_args()
    run_game(maps.get(args.map), [Bot(Race.Zerg, PathPerf(args.map, args.n, args.cmd)), Computer(Race.Terran, Difficulty.VeryEasy)],
             realtime=False, random_seed=11)


if __name__ == "__main__":
    sys.exit(main())
