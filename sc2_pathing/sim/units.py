"""单位数据表。速度为实测值（格/游戏秒，= 每 loop 位移 × 16），半径为实测值；
allied_pp 是从游戏数据读出的 AlliedPushPriority（对战平衡 mod，5.0.17）。"""

from dataclasses import dataclass


@dataclass(frozen=True)
class UnitType:
    name: str
    radius: float
    speed: float          # 格/游戏秒
    allied_pp: int = 0    # 友军推挤优先级
    unarmed: bool = False  # 没有武器（未钻地的寡妇雷）：闲置时会躲开附近的敌军。高阶圣堂也没武器，但实测没见它躲


_T = [
    ("ZERGLING", 0.375, 2.953), ("MARINE", 0.375, 2.25), ("REAPER", 0.375, 3.75), ("GHOST", 0.375, 2.8125),
    ("BANELING", 0.375, 2.5), ("HIGHTEMPLAR", 0.375, 2.0156), ("ZEALOT", 0.5, 2.25), ("ADEPT", 0.5, 2.5),
    ("SENTRY", 0.5, 2.5), ("ROACH", 0.5, 2.25), ("WIDOWMINE", 0.5, 2.8125), ("MARAUDER", 0.5625, 2.25),
    ("DISRUPTOR", 0.625, 2.25), ("HELLIONTANK", 0.625, 2.25), ("HYDRALISK", 0.625, 2.25),
    ("INFESTOR", 0.625, 2.25), ("STALKER", 0.625, 2.953), ("HELLION", 0.625, 4.25), ("IMMORTAL", 0.75, 2.25),
    ("RAVAGER", 0.75, 2.75), ("CYCLONE", 0.75, 3.375), ("QUEEN", 0.875, 0.9375), ("LURKERMP", 0.9375, 2.953),
    ("ARCHON", 1.0, 2.8125),
]
TYPES = {n: UnitType(n, r, s, unarmed=n == "WIDOWMINE") for n, r, s in _T}
TYPES["SIEGETANK"] = UnitType("SIEGETANK", 0.875, 2.25, allied_pp=1)
TYPES["THOR"] = UnitType("THOR", 1.0, 1.875, allied_pp=1)
TYPES["ULTRALISK"] = UnitType("ULTRALISK", 1.0, 2.953, allied_pp=1)
