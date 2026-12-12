r"""汇总 sc2_perf.py 的结果：SC2 每 loop 耗时、移动比静止多出多少、摊到每个单位多少。
py -3.12 sc2_pathing\summarize_perf.py"""
import glob
import json
from pathlib import Path

D = Path(__file__).resolve().parent / "data_perf"
rows = [json.loads(Path(f).read_text(encoding="utf-8")) for f in glob.glob(str(D / "perf_*.json"))]
print("| 单位数 | 场景 | 静止 ms/loop | 移动 ms/loop（前半段） | 移动多出 ms | 每个单位 µs | 结束时还在走 |")
print("|---|---|---|---|---|---|---|")
for d in sorted(rows, key=lambda d: (d["n"], d["scenario"])):
    extra = d["move_first_half"] - d["idle_median"]
    print(f"| {d['n']} | {d['scenario']} | {d['idle_median']:.2f} | {d['move_first_half']:.2f} | {extra:.2f} | "
          f"{extra / d['n'] * 1000:.1f} | {d['still_moving_at_end']} |")

air = [json.loads(Path(f).read_text(encoding="utf-8")) for f in glob.glob(str(D / "air_*.json"))]
if air:
    print("\n航母（sc2_perf_air.py）：后半段 = 下指令 320 loop 之后（attack 时小飞机已全部放出）")
    print("| 航母 | 场景 | 地图上的单位 | 静止 ms/loop | 后半段 ms/loop | 多出 ms | 每个单位 µs | 剩下的要塞 |")
    print("|---|---|---|---|---|---|---|---|")
    for d in sorted(air, key=lambda d: (d["n"], d["scenario"])):
        units = d["carriers"] + (d["interceptors"][-1] if d["interceptors"] else 0)
        extra = d["run_second_half"] - d["idle_median"]
        print(f"| {d['n']} | {d['scenario']} | {units} | {d['idle_median']:.2f} | {d['run_second_half']:.2f} | "
              f"{extra:.2f} | {extra / units * 1000:.1f} | {d.get('targets_alive', '-')} |")

bat = [json.loads(Path(f).read_text(encoding="utf-8")) for f in glob.glob(str(D / "battle_n*.json"))]
if bat:
    import statistics as st
    print("\n混编对打（sc2_perf_battle.py）：接近 = 在走且开火 < 2%；交战 = 下指令 400 loop 之后（每次请求都回满血）")
    print("| 每方 | 总单位 | 静止 ms/loop | 接近 ms/loop | 交战 ms/loop | 接近多出 µs/单位 | 交战多出 µs/单位 | 交战时开火比例 |")
    print("|---|---|---|---|---|---|---|---|")
    for d in sorted(bat, key=lambda d: d["n"]):
        r = d["rec"]
        tot = round(st.median(x["mine"] + x["theirs"] for x in r if x["phase"] == "idle"))   # 实际刷出的单位数
        idle = st.median(x["ms"] for x in r if x["phase"] == "idle")
        app = [x["ms"] for x in r if x["phase"] == "run" and x["firing"] < 0.02 * tot and x["speed"] > 1.0]
        fight = [x for x in r if x["phase"] == "run" and x["loop"] >= 160 + 400]   # 下指令 400 loop 之后：已经全面接触
        a = st.median(app) if app else float("nan")
        f = st.median(x["ms"] for x in fight) if fight else float("nan")
        fr = st.median(x["firing"] for x in fight) / tot if fight else float("nan")
        print(f"| {d['n']} | {tot} | {idle:.2f} | {a:.2f} | {f:.2f} | {(a - idle) / tot * 1000:.1f} | "
              f"{(f - idle) / tot * 1000:.1f} | {fr:.0%} |")
