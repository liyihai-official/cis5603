r"""
敌我推挤实验：两个 bot 对战（不是内置电脑），关闭战争迷雾。
  - 玩家 1（Recorder，虫族）：用调试指令刷出双方所有单位，记录所有单位每个 loop 的坐标，给自己的群组下指令
  - 玩家 2（Commander，人族）：只在同一个 loop 给自己的群组下指令
为了不打起来：移动指令下的单位不会攻击；守口单位用未钻地的寡妇雷（没钻地时没有攻击能力）。
每个敌军场景都有一个同构的友军对照（e* = 敌军，a* = 友军），唯一区别是守口/对手单位属于谁。

用法：
    .\.venv\Scripts\python.exe sc2_pathing\collect_enemy.py --list
    .\.venv\Scripts\python.exe sc2_pathing\collect_enemy.py --scenario eduel_ling_marine --seed 11
"""

import argparse
import csv
import json
import sys
import time
from pathlib import Path

from s2clientprotocol import raw_pb2 as raw_pb
from s2clientprotocol import sc2api_pb2 as sc_pb
from sc2 import maps
from sc2.bot_ai import BotAI
from sc2.data import Race
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.main import run_game
from sc2.player import Bot
from sc2.position import Point2

OUT_DIR = Path(__file__).resolve().parent / "data_enemy"
# 双 bot 对战里 disable_fog 不生效，玩家 1 看不到远处的敌军。两个 bot 在同一个 Python 进程里，
# 所以让玩家 2 记录自己的单位（总能看到、还知道 is_idle），保存时由玩家 1 合并。
SHARED = {"rows": [], "tag_group": {}, "start": {}}
CMD_LOOP = 20      # 双方在这个 loop 同时下指令（loop 0 刷单位）
RUN_LOOPS = 560    # 指令后固定记录这么多 loop（含让开、回位、放弃的过程）


def duel(a, b, va, vb, owner_b):
    vmax = max(va, vb)
    return [
        dict(name=f"{a.name.lower()}_E", unit=a, owner=1, grid=(1, 1, 0), spawn=(-8 * va / vmax, 0), target=(8, 0), cmd="move"),
        dict(name=f"{b.name.lower()}_W", unit=b, owner=owner_b, grid=(1, 1, 0), spawn=(8 * vb / vmax, 0.3), target=(-8, 0.3), cmd="move"),
    ]


def choke(owner, cmd):
    # 穿口方用高阶圣堂武士（半径 0.375，和小狗一样，但没有武器）：
    # 小狗被堵住放弃后会变成闲置并自动攻击旁边的敌方寡妇雷，寡妇雷会逃跑，数据被战斗污染
    return [
        dict(name="ht_E", unit=U.HIGHTEMPLAR, owner=1, grid=(4, 2, 0.8), spawn=(-10, 0), target=(10, 0), cmd="move"),
        dict(name=f"mine_{cmd or 'idle'}", unit=U.WIDOWMINE, owner=owner, grid=(1, 2, 1.0), spawn=(0, 0), target=None, cmd=cmd),
    ]


def choke4(owner):
    return [
        dict(name="ultra_E", unit=U.ULTRALISK, owner=1, grid=(1, 1, 0), spawn=(-10, 0), target=(10, 0), cmd="move"),
        dict(name="mine_hold", unit=U.WIDOWMINE, owner=owner, grid=(1, 4, 1.0), spawn=(0, 0), target=None, cmd="hold"),
    ]


def block(n, spawn, target, owner=2):
    """闲置敌军走开的触发与方向：寡妇雷正好堵在 2 格缺口正中（wall=2，两侧各剩 0.5，高阶圣堂直径 0.75 过不去），n 个高阶圣堂从 spawn 走向 target。"""
    return [
        dict(name="ht_E", unit=U.HIGHTEMPLAR, owner=1, grid=(1, n, 0.8), spawn=spawn, target=target, cmd="move"),
        dict(name="mine_idle", unit=U.WIDOWMINE, owner=owner, grid=(1, 1, 0), spawn=(0, 0), target=None, cmd=None),
    ]


SCENARIOS = {}
# 闲置敌军"挡久了自己走开"：1 只 / 3 只推、斜着推、不堵口（开阔地只擦过）
SCENARIOS["eblock_1ht"] = dict(desc="走开：1 个高阶圣堂正面推堵住 2 格缺口的闲置敌方寡妇雷", wall=2,
                               groups=block(1, (-6, 0), (10, 0)))
SCENARIOS["eblock_3ht"] = dict(desc="走开：3 个高阶圣堂推堵住 2 格缺口的闲置敌方寡妇雷", wall=2,
                               groups=block(3, (-6, 0), (10, 0)))
SCENARIOS["eblock_diag"] = dict(desc="走开：1 个高阶圣堂从左下斜着推（目标在右上）", wall=2,
                                groups=block(1, (-6, -3), (10, 3)))
SCENARIOS["eblock_back"] = dict(desc="走开：1 个高阶圣堂正面推，目标在缺口后方偏下", wall=2,
                                groups=block(1, (-6, 0), (6, -6)))
SCENARIOS["eopen_1ht"] = dict(desc="走开：开阔地上 1 个高阶圣堂正对闲置敌方寡妇雷走过去（不堵口）",
                              groups=block(1, (-6, 0.1), (10, 0.1)))
# 逃离：一个从不下指令的高阶圣堂站在 D 格外，看闲置敌方寡妇雷会不会自己走开；以及从旁边 2 格擦过（不接触）
for d in (4, 6, 7, 8):
    SCENARIOS[f"eflee_d{d}"] = dict(desc=f"逃离：闲置高阶圣堂站在闲置敌方寡妇雷 {d} 格外（谁都不下指令）", groups=[
        dict(name="ht_idle", unit=U.HIGHTEMPLAR, owner=1, grid=(1, 1, 0), spawn=(-d, 0), target=None, cmd=None),
        dict(name="mine_idle", unit=U.WIDOWMINE, owner=2, grid=(1, 1, 0), spawn=(0, 0), target=None, cmd=None)])
SCENARIOS["eflee_pass"] = dict(desc="逃离：高阶圣堂从闲置敌方寡妇雷旁边 2 格处走过（不接触）", groups=[
    dict(name="ht_E", unit=U.HIGHTEMPLAR, owner=1, grid=(1, 1, 0), spawn=(-12, 2), target=(12, 2), cmd="move"),
    dict(name="mine_idle", unit=U.WIDOWMINE, owner=2, grid=(1, 1, 0), spawn=(0, 0), target=None, cmd=None)])
SCENARIOS["aflee_d4"] = dict(desc="逃离对照：闲置高阶圣堂站在闲置友方寡妇雷 4 格外", groups=[
    dict(name="ht_idle", unit=U.HIGHTEMPLAR, owner=1, grid=(1, 1, 0), spawn=(-4, 0), target=None, cmd=None),
    dict(name="mine_idle", unit=U.WIDOWMINE, owner=1, grid=(1, 1, 0), spawn=(0, 0), target=None, cmd=None)])
for who, ob in (("e", 2), ("a", 1)):
    side = "敌军" if ob == 2 else "友军"
    SCENARIOS[f"{who}duel_ling_marine"] = dict(desc=f"迎面 1v1：小狗 vs {side}陆战队员（快 vs 慢）", groups=duel(U.ZERGLING, U.MARINE, 4.13, 3.15, ob))
    SCENARIOS[f"{who}duel_ling_ling"] = dict(desc=f"迎面 1v1：小狗 vs {side}小狗（同速）", groups=duel(U.ZERGLING, U.ZERGLING, 4.13, 4.13, ob))
    SCENARIOS[f"{who}duel_reaper_marine"] = dict(desc=f"迎面 1v1：死神 vs {side}陆战队员（速度比 1.67）", groups=duel(U.REAPER, U.MARINE, 5.25, 3.15, ob))
    SCENARIOS[f"{who}idle_choke_mine"] = dict(desc=f"堵口：8 个高阶圣堂穿过 2 个闲置{side}寡妇雷守的 2 格缺口", wall=2, groups=choke(ob, None))
    SCENARIOS[f"{who}hold_choke_mine"] = dict(desc=f"堵口：8 个高阶圣堂穿过 2 个 Hold {side}寡妇雷守的 2 格缺口", wall=2, groups=choke(ob, "hold"))
    # 雷兽有武器：如果挤不过去而放弃，会转为攻击寡妇雷，所以这个场景只看"能否穿过"
    SCENARIOS[f"{who}hold4_ultra_mine"] = dict(desc=f"挤 Hold：雷兽穿过 4 个 Hold {side}寡妇雷堵死的 4 格缺口", wall=4, groups=choke4(ob))


def grid_points(center: Point2, grid):
    cols, rows, sp = grid
    x0 = center.x - (cols - 1) * sp / 2
    y0 = center.y - (rows - 1) * sp / 2
    return [Point2((x0 + i * sp, y0 + j * sp)) for j in range(rows) for i in range(cols)]


def prepare(bot: BotAI, cfg: dict):
    c = bot.game_info.map_center
    origin = Point2((round(c.x), round(c.y)))
    for g in cfg["groups"]:
        g["_center"] = origin + Point2(g["spawn"])
        g["_points"] = grid_points(g["_center"], g["grid"])
        g["_target"] = origin + Point2(g["target"]) if g["target"] else None
    gap = cfg.get("wall")
    walls = ([Point2((origin.x, origin.y + s * (gap / 2 + 1 + 2 * j))) for s in (-1, 1) for j in range(6)]
             if gap else [])
    return origin, walls


def own_tracked(bot: BotAI, cfg: dict):
    types = {g["unit"] for g in cfg["groups"]}
    return [u for u in bot.units if u.type_id in types]


def record_own(bot: BotAI, cfg: dict, rows: list, tag_group: dict, owner: int):
    loop = bot.state.game_loop
    for u in own_tracked(bot, cfg):
        rows.append((loop, u.tag, tag_group.get(u.tag, ""), u.type_id.name, round(u.position.x, 4),
                     round(u.position.y, 4), round(u.facing, 4), u.radius, int(u.is_idle), owner))


async def command_own_groups(bot: BotAI, cfg: dict, owner: int) -> dict:
    """给本方（owner）的群组下指令；按"类型相同且离出生中心最近"给自己的单位分组。返回 {tag: 组名}。"""
    mine = [g for g in cfg["groups"] if g["owner"] == owner]
    tags = {g["name"]: [] for g in mine}
    tag_group = {}
    for u in bot.units:
        cand = [g for g in mine if g["unit"] == u.type_id]
        if cand:
            name = min(cand, key=lambda g: u.distance_to(g["_center"]))["name"]
            tags[name].append(u.tag)
            tag_group[u.tag] = name
    actions = []
    for g in mine:
        if not tags[g["name"]] or g["cmd"] is None:
            continue
        ability = AbilityId.MOVE_MOVE if g["cmd"] == "move" else AbilityId.HOLDPOSITION_HOLD
        c = raw_pb.ActionRawUnitCommand(ability_id=ability.value, unit_tags=sorted(tags[g["name"]]))
        if g["cmd"] == "move":
            c.target_world_space_pos.x, c.target_world_space_pos.y = g["_target"].x, g["_target"].y
        actions.append(sc_pb.Action(action_raw=raw_pb.ActionRaw(unit_command=c)))
    if actions:
        await bot.client._execute(action=sc_pb.RequestAction(actions=actions))
    return tag_group


class Commander(BotAI):
    """玩家 2：在 CMD_LOOP 给自己的群组下指令，并每个 loop 记录自己的单位到 SHARED。"""

    def __init__(self, cfg):
        super().__init__()
        self.cfg, self.done = cfg, False

    async def on_start(self):
        self.client.game_step = 1
        prepare(self, self.cfg)

    async def on_step(self, iteration):
        if self.state.game_loop >= 1:
            record_own(self, self.cfg, SHARED["rows"], SHARED["tag_group"], owner=2)
        if not self.done and self.state.game_loop >= CMD_LOOP:
            tg = await command_own_groups(self, self.cfg, owner=2)
            SHARED["tag_group"].update(tg)
            SHARED["start"].update({str(u.tag): [u.position.x, u.position.y] for u in own_tracked(self, self.cfg)})
            self.done = True


class Recorder(BotAI):
    def __init__(self, name, cfg, seed):
        super().__init__()
        self.name, self.cfg, self.seed = name, cfg, seed
        self.rows, self.tag_group, self.meta = [], {}, {}
        self.phase = "spawn"

    async def on_start(self):
        self.client.game_step = 1
        self.origin, self.walls = prepare(self, self.cfg)
        self.types = {g["unit"] for g in self.cfg["groups"]}

    async def on_step(self, iteration):
        if self.phase == "done":
            return
        loop = self.state.game_loop
        if self.phase == "spawn":
            cmds = [[g["unit"], 1, p, g["owner"]] for g in self.cfg["groups"] for p in g["_points"]]
            cmds += [[U.PYLON, 1, p, 1] for p in self.walls]
            await self.client.debug_create_unit(cmds)
            self.phase = "wait"
            return
        record_own(self, self.cfg, self.rows, self.tag_group, owner=1)
        if self.phase == "wait" and loop >= CMD_LOOP:
            self.tag_group.update(await command_own_groups(self, self.cfg, owner=1))
            self.meta.update(command_loop=loop,
                             start_positions={str(u.tag): [u.position.x, u.position.y] for u in own_tracked(self, self.cfg)})
            self.phase = "run"
            return
        if self.phase == "run" and loop >= self.meta["command_loop"] + RUN_LOOPS:
            self.meta.update(end_loop=loop, movers_idle_loop=None)
            self.save()
            self.phase = "done"
            await self.client.leave()

    def save(self):
        end = self.meta["end_loop"]
        # 合并玩家 2 自己记录的单位；只保留到同一个结束 loop
        self.rows += [r for r in SHARED["rows"] if r[0] <= end]
        self.rows.sort(key=lambda r: (r[0], r[9], r[1]))
        self.tag_group.update(SHARED["tag_group"])
        self.meta["tag_group"] = {str(t): n for t, n in self.tag_group.items()}
        self.meta["start_positions"].update(SHARED["start"])
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        stem = f"{self.name}_s{self.seed}_{time.strftime('%Y%m%d_%H%M%S')}"
        with open(OUT_DIR / f"{stem}_traj.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["loop", "tag", "group", "type", "x", "y", "facing", "radius", "is_idle", "owner"])
            w.writerows(self.rows)
        self.meta.update(
            scenario=self.name, random_seed=self.seed, desc=self.cfg["desc"], map=self.game_info.map_name,
            origin=[self.origin.x, self.origin.y],
            groups=[dict(name=g["name"], unit=g["unit"].name, owner=g["owner"], grid=list(g["grid"]), cmd=g["cmd"],
                         center=[g["_center"].x, g["_center"].y],
                         target=[g["_target"].x, g["_target"].y] if g["_target"] else None)
                    for g in self.cfg["groups"]],
            pylons=[[p.position.x, p.position.y, p.footprint_radius] for p in self.structures(U.PYLON)],
            wall_x=self.origin.x if self.walls else None,
            loops_per_game_second=16,
        )
        with open(OUT_DIR / f"{stem}_meta.json", "w", encoding="utf-8") as f:
            json.dump(self.meta, f, ensure_ascii=False, indent=2)
        print(f"[saved] {OUT_DIR / stem}_*  rows={len(self.rows)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", default="eduel_ling_marine", choices=SCENARIOS)
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--map", default="Flat64")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()
    if args.list:
        for k, v in SCENARIOS.items():
            print(f"{k:22s} {v['desc']}")
        return
    cfg = SCENARIOS[args.scenario]
    import copy
    run_game(
        maps.get(args.map),
        [Bot(Race.Zerg, Recorder(args.scenario, copy.deepcopy(cfg), args.seed)),
         Bot(Race.Terran, Commander(copy.deepcopy(cfg)))],
        realtime=False, random_seed=args.seed, disable_fog=True,
    )


if __name__ == "__main__":
    sys.exit(main())
