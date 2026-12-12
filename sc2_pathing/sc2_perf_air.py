r"""
航母大群：SC2 每个 game loop 的耗时（空军不走地面寻路：没有导航网格、A*、漏斗，开销在空军分散、小飞机飞行和索敌）。

一局：刷 N 艘航母（玩家 1）→ 调试指令免费 + 快速建造，让航母把小飞机造满（每艘 8 架）
     → 静止 IDLE_LOOPS（小飞机在舱里，不算地图上的单位）
     → move：群体移动 30 格；attack：攻击一片敌方行星要塞，小飞机全部放出
每次请求让 SC2 连跑 STEP 个 loop，记墙钟时间 / STEP = 每 loop 毫秒。attack 里每次请求都把要塞回满血，让战斗一直持续。

用法：
    .\.venv\Scripts\python.exe sc2_pathing\sc2_perf_air.py --n 50 --scenario attack
输出：data_perf/air_<scenario>_n<N>.json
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
STEP = 8
BUILD_LOOPS = 400      # 造小飞机的时间（快速建造下远远够）
IDLE_LOOPS = 160
RUN_LOOPS = 640
SPACING = 2.6          # 航母半径 1.25
N_TARGETS = 24


def block(center: Point2, n: int, sp: float):
    cols = max(1, int(math.ceil(math.sqrt(n))))
    rows = int(math.ceil(n / cols))
    x0 = center.x - (cols - 1) * sp / 2
    y0 = center.y - (rows - 1) * sp / 2
    return [Point2((x0 + (i % cols) * sp, y0 + (i // cols) * sp)) for i in range(n)]


class AirPerf(BotAI):
    def __init__(self, n, scenario):
        super().__init__()
        self.n, self.scenario = n, scenario
        self.phase = "spawn"
        self.samples = {"idle": [], "run": []}
        self.counts = []
        self.speed = []           # 每次请求时航母的平均速度（格/loop）
        self.prev = None

    async def on_start(self):
        self.client.game_step = 1
        c = self.game_info.map_center
        self.origin = Point2((round(c.x), round(c.y)))

    def carriers(self):
        return self.units(U.CARRIER)

    async def on_step(self, iteration):
        now = time.perf_counter()
        loop = self.state.game_loop
        if self.phase == "spawn":
            await self.client.debug_free()
            await self.client.debug_fast_build()
            await self.client.debug_all_resources()
            pts = block(self.origin + Point2((-20, 0)), self.n, SPACING)
            cmds = [[U.CARRIER, 1, p, 1] for p in pts]
            if self.scenario == "attack":
                # 敌方行星要塞（只打地面，航母安全；护甲 3，小飞机每下只剩 2 点伤害）
                tp = block(self.origin + Point2((12, 0)), N_TARGETS, 6.0)
                cmds += [[U.PLANETARYFORTRESS, 1, p, 2] for p in tp]
            for i in range(0, len(cmds), 100):
                await self.client.debug_create_unit(cmds[i:i + 100])
            self.phase = "build"
            self.build_start = loop
            return
        if self.phase == "build":
            if self.carriers().amount >= self.n * 0.9 and loop >= self.build_start + BUILD_LOOPS:
                self.phase = "idle"
                self.client.game_step = STEP
                self.idle_start = loop
                self.t_last = now
            return
        dt = (now - self.t_last) * 1000 / STEP
        self.t_last = now
        if self.phase == "idle":
            if loop > self.idle_start + STEP:
                self.samples["idle"].append(dt)
            if loop >= self.idle_start + IDLE_LOOPS:
                await self.command()
                self.cmd_loop = loop
                self.phase = "run"
                self.t_last = time.perf_counter()
            return
        if self.phase == "run":
            self.samples["run"].append(dt)
            self.counts.append(self.units(U.INTERCEPTOR).amount)
            pos = {u.tag: u.position for u in self.carriers()}
            if self.prev:
                ds = [pos[t].distance_to(self.prev[t]) for t in pos if t in self.prev]
                self.speed.append(round(sum(ds) / len(ds) / STEP, 4) if ds else 0.0)
            self.prev = pos
            if self.scenario == "attack":
                pf = self.enemy_structures(U.PLANETARYFORTRESS)
                if pf:
                    await self.client.debug_set_unit_value(pf.tags, 2, 1500.0)
            if loop >= self.cmd_loop + RUN_LOOPS:
                self.save()
                self.phase = "done"
                await self.client.leave()
            self.t_last = time.perf_counter()     # 回血等调试请求不算进 SC2 的时间

    async def command(self):
        tags = sorted(self.carriers().tags)
        if self.scenario == "move":
            ab, tgt = AbilityId.MOVE_MOVE, self.origin + Point2((10, 0))
        else:
            ab, tgt = AbilityId.ATTACK_ATTACK, self.origin + Point2((12, 0))
        c = raw_pb.ActionRawUnitCommand(ability_id=ab.value, unit_tags=tags)
        c.target_world_space_pos.x, c.target_world_space_pos.y = tgt.x, tgt.y
        await self.client._execute(action=sc_pb.RequestAction(actions=[sc_pb.Action(action_raw=raw_pb.ActionRaw(unit_command=c))]))

    def save(self):
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        idle, run = self.samples["idle"], self.samples["run"]
        half = run[len(run) // 2:]
        res = dict(n=self.n, scenario=self.scenario, step=STEP, carrier_speed=self.speed, idle_ms=idle, run_ms=run, interceptors=self.counts,
                   idle_median=st.median(idle), run_median=st.median(run), run_second_half=st.median(half),
                   interceptors_max=max(self.counts), carriers=self.carriers().amount,
                   targets_alive=self.enemy_structures(U.PLANETARYFORTRESS).amount)
        p = OUT_DIR / f"air_{self.scenario}_n{self.n}.json"
        p.write_text(json.dumps(res, indent=1), encoding="utf-8")
        print(f"[saved] {p} idle={res['idle_median']:.2f} run={res['run_median']:.2f} 2nd half={res['run_second_half']:.2f} "
              f"ms/loop interceptors={res['interceptors_max']} targets={res['targets_alive']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=25)
    ap.add_argument("--scenario", choices=["move", "attack"], default="attack")
    ap.add_argument("--map", default="Flat128")
    args = ap.parse_args()
    run_game(maps.get(args.map), [Bot(Race.Protoss, AirPerf(args.n, args.scenario)), Computer(Race.Terran, Difficulty.VeryEasy)],
             realtime=False, random_seed=11, disable_fog=True)


if __name__ == "__main__":
    sys.exit(main())
