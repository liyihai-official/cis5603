r"""
堵路实验：单位走到一半时把路堵死，看每只单位多久改道 —— 用来判断 SC2 多久重算一次路径。

布局（Flat128，原点 = 地图中心取整）：
  - x = 0 处一道水晶塔墙（y = −31 ~ +31），留两个 4 格宽的缺口：A 在 y = 0（正对路线），B 在 y = +16
  - N 只小狗从 (−20, 0) 出发，群体移动到 (+20, 0)，正常会直穿缺口 A
  - 下指令后 BLOCK_AT 个 loop，用调试指令在缺口 A 刷 2 座水晶塔把它堵死（--no-block 是对照：不堵）
  - 逐 loop 记录每只的位置，直到下指令后 RECORD 个 loop

用法：
    .\.venv\Scripts\python.exe sc2_pathing\sc2_block_test.py --n 50
    .\.venv\Scripts\python.exe sc2_pathing\sc2_block_test.py --n 50 --no-block
    py -3.12 sc2_pathing\analyze_block.py
输出：data_block/block_n<N>[_ctrl]_s<种子>.json
"""

import argparse
import json
import math
import sys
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

OUT = Path(__file__).resolve().parent / "data_block"
BLOCK_AT = 16
RECORD = 260
GAP_A = (-1, 1)          # 缺口 A：y = −2 ~ 2，堵它用的水晶塔中心
GAP_B = (15, 17)         # 缺口 B：y = 14 ~ 18
SPACING = 0.8


class Block(BotAI):
    def __init__(self, n, block, seed):
        super().__init__()
        self.n, self.block, self.seed = n, block, seed
        self.phase = "spawn"
        self.frames = []

    async def on_start(self):
        self.client.game_step = 1
        c = self.game_info.map_center
        self.o = Point2((round(c.x), round(c.y)))

    def lings(self):
        return self.units(U.ZERGLING)

    async def on_step(self, it):
        loop = self.state.game_loop
        o = self.o
        if self.phase == "spawn":
            wall = [y for y in range(-31, 32, 2) if y not in GAP_A + GAP_B]
            cmds = [[U.PYLON, 1, o + Point2((0, y)), 1] for y in wall]
            cols = max(1, int(math.ceil(math.sqrt(self.n))))
            for i in range(self.n):
                cmds.append([U.ZERGLING, 1, o + Point2((-20 - (i % cols) * SPACING, (i // cols - (self.n / cols - 1) / 2) * SPACING)), 1])
            await self.client.debug_create_unit(cmds)
            self.phase = "wait"
            self.t0 = loop
            return
        if self.phase == "wait":
            if self.lings().amount >= self.n and self.structures(U.PYLON).amount >= 28 and loop >= self.t0 + 24:
                c = raw_pb.ActionRawUnitCommand(ability_id=AbilityId.MOVE_MOVE.value, unit_tags=sorted(self.lings().tags))
                tgt = o + Point2((20, 0))
                c.target_world_space_pos.x, c.target_world_space_pos.y = tgt.x, tgt.y
                await self.client._execute(action=sc_pb.RequestAction(actions=[sc_pb.Action(action_raw=raw_pb.ActionRaw(unit_command=c))]))
                self.cmd = loop
                self.phase = "rec"
                self.block_loop = None
            return
        if self.phase == "rec":
            self.frames.append([loop - self.cmd, [[u.tag, round(u._proto.pos.x - o.x, 5), round(u._proto.pos.y - o.y, 5),
                                                    int(u.is_idle)] for u in self.lings()]])
            if self.block and self.block_loop is None and loop >= self.cmd + BLOCK_AT:
                await self.client.debug_create_unit([[U.PYLON, 1, o + Point2((0, y)), 1] for y in GAP_A])
                self.block_loop = loop - self.cmd
            if loop >= self.cmd + RECORD:
                self.save()
                self.phase = "done"
                await self.client.leave()

    def save(self):
        OUT.mkdir(exist_ok=True)
        p = OUT / f"block_n{self.n}{'' if self.block else '_ctrl'}_s{self.seed}.json"
        pylons = [[pp.position.x - self.o.x, pp.position.y - self.o.y] for pp in self.structures(U.PYLON)]
        p.write_text(json.dumps(dict(n=self.n, block=self.block, block_loop=self.block_loop, seed=self.seed,
                                     gap_a=[-2, 2], gap_b=[14, 18], pylons=pylons, frames=self.frames)), encoding="utf-8")
        print(f"[saved] {p} frames={len(self.frames)} pylons={len(pylons)} block_loop={self.block_loop}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=50)
    ap.add_argument("--no-block", action="store_true")
    ap.add_argument("--seed", type=int, default=11)
    a = ap.parse_args()
    run_game(maps.get("Flat128"), [Bot(Race.Zerg, Block(a.n, not a.no_block, a.seed)), Computer(Race.Terran, Difficulty.VeryEasy)],
             realtime=False, random_seed=a.seed)


if __name__ == "__main__":
    sys.exit(main())
