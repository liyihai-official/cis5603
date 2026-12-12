r"""
混编大军对打（近似"星际酒馆"后期）：SC2 每个 game loop 的耗时，按阶段拆成 静止 / 接近 / 交战。

一局（Flat128）：
  - 双方各刷 N 个混编单位（地面 + 空军、三族），相距 50 格：玩家 1（本 bot）在左，玩家 2（内置电脑）在右
  - 静止 IDLE_LOOPS → 玩家 1 攻击移动到对面 → 记录 RUN_LOOPS
  - 每次请求后把所有单位的生命 / 护盾回满（调试指令，计时扣掉），让交战一直持续
  - 每次请求记录：墙钟 / STEP = 每 loop 毫秒、存活单位数、正在开火（武器冷却中）的单位数、玩家 1 单位平均速度
阶段划分（分析时）：开火单位 < 2% 且在移动 = 接近；开火单位 ≥ 30% = 交战

用法：
    .\.venv\Scripts\python.exe sc2_pathing\sc2_perf_battle.py --n 200
输出：data_perf/battle_n<N>.json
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
STEP = 8
IDLE_LOOPS = 160
RUN_LOOPS = 800
SPACING = 1.3
# 每 20 个单位的编成：地面 15 + 空军 5
MIX = [(U.ZERGLING, 4), (U.MARINE, 3), (U.ZEALOT, 2), (U.STALKER, 2), (U.HYDRALISK, 2), (U.ROACH, 2),
       (U.MUTALISK, 2), (U.VOIDRAY, 2), (U.VIKINGFIGHTER, 1)]
TYPES = {t for t, _ in MIX}


def layout(n: int):
    """返回 (间距, 两军中心到地图中心的距离)。≤ 800 时沿用第一批实验的布局（间距 1.3、±25）；
    更多时缩小间距让方阵宽约 36 格，两军边缘之间留约 24 格。"""
    if n <= 800:
        return SPACING, 25.0
    sp = min(SPACING, 36.0 / math.sqrt(n))
    return sp, math.ceil(math.sqrt(n)) * sp / 2 + 12.0


def army(center: Point2, n: int):
    sp, _ = layout(n)
    seq = [t for t, k in MIX for _ in range(k)]
    cols = max(1, int(math.ceil(math.sqrt(n))))
    rows = int(math.ceil(n / cols))
    x0 = center.x - (cols - 1) * sp / 2
    y0 = center.y - (rows - 1) * sp / 2
    return [(seq[i % len(seq)], Point2((x0 + (i % cols) * sp, y0 + (i // cols) * sp))) for i in range(n)]


class Battle(BotAI):
    def __init__(self, n):
        super().__init__()
        self.n = n
        self.phase = "spawn"
        self.rec = []

    async def on_start(self):
        self.client.game_step = 1
        c = self.game_info.map_center
        self.origin = Point2((round(c.x), round(c.y)))

    def mine(self):
        return self.units.filter(lambda u: u.type_id in TYPES)

    def theirs(self):
        return self.enemy_units.filter(lambda u: u.type_id in TYPES)

    async def heal(self):
        allu = self.mine() + self.theirs()
        if allu:
            await self.client.debug_set_unit_value(allu.tags, 2, 9999.0)
            prot = allu.filter(lambda u: u.shield_max > 0)
            if prot:
                await self.client.debug_set_unit_value(prot.tags, 3, 9999.0)

    async def on_step(self, iteration):
        now = time.perf_counter()
        loop = self.state.game_loop
        if self.phase == "spawn":
            await self.client.debug_show_map()     # disable_fog 对内置电脑对手不生效，看不到敌军
            # SC2 每步最多只接受约 2048 个调试刷单位（实测三局都停在 2050~2070 个），所以分几步刷，双方交替
            sep = layout(self.n)[1]
            a = [[t, 1, p, 1] for t, p in army(self.origin + Point2((-sep, 0)), self.n)]
            b = [[t, 1, p, 2] for t, p in army(self.origin + Point2((sep, 0)), self.n)]
            self.queue = [c for i in range(0, max(len(a), len(b)), 400) for c in a[i:i + 400] + b[i:i + 400]]
            self.phase = "spawning"
        if self.phase == "spawning":
            batch, self.queue = self.queue[:800], self.queue[800:]
            for i in range(0, len(batch), 200):
                await self.client.debug_create_unit(batch[i:i + 200])
            if not self.queue:
                self.phase = "settle"
                self.settle_start = loop
            return
        if self.phase == "settle":
            if loop % 32 == 0:
                print(f"[settle] loop={loop} mine={self.mine().amount} theirs={self.theirs().amount} "
                      f"enemy_all={self.enemy_units.amount}", flush=True)
            # 单位太密时个别可能刷不出来：到位 90% 或等了 96 loop 就开始
            ok = self.mine().amount >= self.n * 0.9 and self.theirs().amount >= self.n * 0.9
            if ok or (loop >= self.settle_start + 96 and self.mine().amount and self.theirs().amount):
                self.phase = "idle"
                self.client.game_step = STEP
                self.start = loop
                self.t_last = now
                self.prev = None
            return
        dt = (now - self.t_last) * 1000 / STEP
        mine, theirs = self.mine(), self.theirs()
        pos = {u.tag: u.position for u in mine}
        spd = 0.0
        if self.prev:
            ds = [pos[t].distance_to(self.prev[t]) for t in pos if t in self.prev]
            spd = sum(ds) / len(ds) / STEP * 16 if ds else 0.0
        self.prev = pos
        firing = sum(1 for u in mine + theirs if u.weapon_cooldown > 0)
        if loop > self.start + STEP:
            self.rec.append(dict(loop=loop - self.start, phase=self.phase, ms=round(dt, 3), mine=mine.amount,
                                 theirs=theirs.amount, firing=firing, speed=round(spd, 3)))
        if self.phase == "idle" and loop >= self.start + IDLE_LOOPS:
            c = raw_pb.ActionRawUnitCommand(ability_id=AbilityId.ATTACK_ATTACK.value, unit_tags=sorted(mine.tags))
            tgt = self.origin + Point2((layout(self.n)[1], 0))
            c.target_world_space_pos.x, c.target_world_space_pos.y = tgt.x, tgt.y
            await self.client._execute(action=sc_pb.RequestAction(actions=[sc_pb.Action(action_raw=raw_pb.ActionRaw(unit_command=c))]))
            self.phase = "run"
            self.cmd = loop
        elif self.phase == "run":
            await self.heal()
            if loop >= self.cmd + RUN_LOOPS:
                self.save()
                self.phase = "done"
                await self.client.leave()
                return
        self.t_last = time.perf_counter()        # 下指令、回血、本地统计都不算进 SC2 的时间

    def save(self):
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        p = OUT_DIR / f"battle_n{self.n}.json"
        p.write_text(json.dumps(dict(n=self.n, step=STEP, spacing=layout(self.n)[0], sep=layout(self.n)[1], rec=self.rec), indent=0), encoding="utf-8")
        last = self.rec[-1]
        print(f"[saved] {p} last: mine={last['mine']} theirs={last['theirs']} firing={last['firing']} ms={last['ms']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--map", default="Flat128")
    args = ap.parse_args()
    run_game(maps.get(args.map), [Bot(Race.Zerg, Battle(args.n)), Computer(Race.Terran, Difficulty.VeryEasy)],
             realtime=False, random_seed=11, disable_fog=True)


if __name__ == "__main__":
    sys.exit(main())
