r"""
采原始坐标（不取整）：看 SC2 的坐标、每 loop 位移、朝向是不是定点数。

Flat64 上刷 16 只小狗 + 4 只蟑螂 + 1 只雷兽（一群，汇聚移动），再刷 8 只小狗从对面迎面走来，逐 loop 记录 240 loop。
坐标直接取 protobuf 里的 float32（burnysc2 的 Unit.position 不做额外处理）。

用法：
    .\.venv\Scripts\python.exe sc2_pathing\sc2_raw_coords.py
    py -3.12 sc2_pathing\coord_precision.py --raw
输出：data_raw/raw_coords_s<种子>.json
"""

import json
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

OUT = Path(__file__).resolve().parent / "data_raw"
TYPES = {U.ZERGLING, U.ROACH, U.ULTRALISK}
RECORD = 240


class Raw(BotAI):
    def __init__(self, seed):
        super().__init__()
        self.seed, self.phase, self.frames = seed, "spawn", []

    async def on_start(self):
        self.client.game_step = 1
        c = self.game_info.map_center
        self.o = Point2((round(c.x), round(c.y)))

    async def on_step(self, it):
        loop = self.state.game_loop
        if self.phase == "spawn":
            o = self.o
            cmds = [[U.ZERGLING, 1, o + Point2((-12 + (i % 4) * 0.9, -2 + (i // 4) * 0.9)), 1] for i in range(16)]
            cmds += [[U.ROACH, 1, o + Point2((-15, -2 + i * 1.2)), 1] for i in range(4)]
            cmds += [[U.ULTRALISK, 1, o + Point2((-18, 0)), 1]]
            cmds += [[U.ZERGLING, 1, o + Point2((10 + (i % 2) * 0.9, -1.5 + (i // 2) * 0.9)), 1] for i in range(8)]
            await self.client.debug_create_unit(cmds)
            self.phase = "wait"
            return
        if self.phase == "wait":
            if self.units.filter(lambda u: u.type_id in TYPES).amount >= 29 and loop >= 16:
                us = self.units.filter(lambda u: u.type_id in TYPES)
                west = [u.tag for u in us if u.position.x < self.o.x]
                east = [u.tag for u in us if u.position.x > self.o.x]
                acts = []
                for tags, tgt in ((west, self.o + Point2((12, 0))), (east, self.o + Point2((-14, 0)))):
                    c = raw_pb.ActionRawUnitCommand(ability_id=AbilityId.MOVE_MOVE.value, unit_tags=sorted(tags))
                    c.target_world_space_pos.x, c.target_world_space_pos.y = tgt.x, tgt.y
                    acts.append(sc_pb.Action(action_raw=raw_pb.ActionRaw(unit_command=c)))
                await self.client._execute(action=sc_pb.RequestAction(actions=acts))
                self.cmd = loop
                self.phase = "rec"
            return
        if self.phase == "rec":
            # 直接读 protobuf，避免任何中间转换
            fr = [[u.tag, u._proto.pos.x, u._proto.pos.y, u._proto.facing]
                  for u in self.units if u.type_id in TYPES]
            self.frames.append([loop, fr])
            if loop >= self.cmd + RECORD:
                OUT.mkdir(exist_ok=True)
                p = OUT / f"raw_coords_s{self.seed}.json"
                p.write_text(json.dumps(dict(seed=self.seed, cmd_loop=self.cmd, frames=self.frames)), encoding="utf-8")
                print(f"[saved] {p} frames={len(self.frames)}")
                self.phase = "done"
                await self.client.leave()


def main():
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else 11
    run_game(maps.get("Flat64"), [Bot(Race.Zerg, Raw(seed)), Computer(Race.Terran, Difficulty.VeryEasy)],
             realtime=False, random_seed=seed)


if __name__ == "__main__":
    sys.exit(main())
