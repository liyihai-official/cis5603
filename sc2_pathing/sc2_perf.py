r"""
SC2 自己每个 game loop 的耗时随单位数怎么变（寻路 / 推挤的开销有多大）。

一局：刷 N 只小狗 → 静止 IDLE_LOOPS 个 loop（测基线：观测、AI 对手等固定开销 + 闲置单位）
     → 下指令 → 移动 MOVE_LOOPS 个 loop（测移动、寻路、推挤）。
每次请求让 SC2 跑 STEP 个 loop（观测只取一次，把 API 开销摊薄），记墙钟时间 / STEP = 每 loop 毫秒。
"移动 − 静止" 就是单位在走时多出来的开销。

场景：
  move  ：N 只一个方阵，一条群体指令汇聚到 25 格外
  cross ：两队各 N/2，迎面对穿

用法：
    .\.venv\Scripts\python.exe sc2_pathing\sc2_perf.py --n 200 --scenario move
输出：data_perf/perf_<scenario>_n<N>.json
"""

import argparse
import json
import math
import statistics as st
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
STEP = 16
IDLE_LOOPS = 160
MOVE_LOOPS = 320
SPACING = 0.8


def block(center: Point2, n: int):
    cols = max(1, int(math.ceil(math.sqrt(n))))
    rows = int(math.ceil(n / cols))
    x0 = center.x - (cols - 1) * SPACING / 2
    y0 = center.y - (rows - 1) * SPACING / 2
    return [Point2((x0 + (i % cols) * SPACING, y0 + (i // cols) * SPACING)) for i in range(n)]


class Perf(BotAI):
    def __init__(self, n, scenario):
        super().__init__()
        self.n, self.scenario = n, scenario
        self.phase = "spawn"
        self.t_last = None
        self.samples = {"idle": [], "move": []}
        self.groups = []
        self.cmd_loop = None

    async def on_start(self):
        self.client.game_step = 1
        c = self.game_info.map_center
        self.origin = Point2((round(c.x), round(c.y)))
        if self.scenario == "move":
            self.groups = [(block(self.origin + Point2((-12, 0)), self.n), self.origin + Point2((13, 0)))]
        else:
            h = self.n // 2
            self.groups = [(block(self.origin + Point2((-14, 0)), h), self.origin + Point2((14, 0))),
                           (block(self.origin + Point2((14, 0)), self.n - h), self.origin + Point2((-14, 0)))]

    def lings(self):
        return self.units(U.ZERGLING)

    async def on_step(self, iteration):
        now = time.perf_counter()
        loop = self.state.game_loop
        if self.phase == "spawn":
            cmds = [[U.ZERGLING, 1, p, 1] for pts, _ in self.groups for p in pts]
            for i in range(0, len(cmds), 200):
                await self.client.debug_create_unit(cmds[i:i + 200])
            self.phase = "settle"
            return
        if self.phase == "settle":
            if self.lings().amount >= self.n:
                self.phase = "idle"
                self.client.game_step = STEP
                self.idle_start = loop
                self.t_last = now
            return
        dt = (now - self.t_last) * 1000 / STEP
        self.t_last = now
        if self.phase == "idle":
            if loop > self.idle_start + STEP:       # 第一次请求还是 game_step=1 时发出的，丢掉
                self.samples["idle"].append(dt)
            if loop >= self.idle_start + IDLE_LOOPS:
                await self.command()
                self.cmd_loop = loop
                self.phase = "move"
                self.t_last = time.perf_counter()
            return
        if self.phase == "move":
            self.samples["move"].append(dt)
            if loop >= self.cmd_loop + MOVE_LOOPS:
                self.moving_end = sum(1 for u in self.lings() if not u.is_idle)
                self.save()
                self.phase = "done"
                await self.client.leave()

    async def command(self):
        lings = list(self.lings())
        actions = []
        for pts, target in self.groups:
            tags = sorted(min(lings, key=lambda u: u.distance_to(p)).tag for p in pts)
            c = raw_pb.ActionRawUnitCommand(ability_id=AbilityId.MOVE_MOVE.value, unit_tags=sorted(set(tags)))
            c.target_world_space_pos.x, c.target_world_space_pos.y = target.x, target.y
            actions.append(sc_pb.Action(action_raw=raw_pb.ActionRaw(unit_command=c)))
        await self.client._execute(action=sc_pb.RequestAction(actions=actions))

    def save(self):
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        idle, move = self.samples["idle"], self.samples["move"]
        res = dict(n=self.n, scenario=self.scenario, step=STEP, idle_ms=idle, move_ms=move,
                   idle_median=st.median(idle), move_median=st.median(move),
                   move_first_half=st.median(move[: len(move) // 2]), still_moving_at_end=self.moving_end,
                   units=self.lings().amount)
        p = OUT_DIR / f"perf_{self.scenario}_n{self.n}.json"
        p.write_text(json.dumps(res, indent=1), encoding="utf-8")
        print(f"[saved] {p} idle={res['idle_median']:.2f} move={res['move_median']:.2f} ms/loop")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--scenario", choices=["move", "cross"], default="move")
    ap.add_argument("--map", default="Flat64")
    args = ap.parse_args()
    run_game(maps.get(args.map), [Bot(Race.Zerg, Perf(args.n, args.scenario)), Computer(Race.Terran, Difficulty.VeryEasy)],
             realtime=False, random_seed=11)


if __name__ == "__main__":
    sys.exit(main())
