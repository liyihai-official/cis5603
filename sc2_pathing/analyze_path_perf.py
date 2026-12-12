r"""
分析 sc2_perf_path.py 的结果：下指令那一刻的寻路尖峰、移动途中的周期性尖峰（周期、幅度）、移动途中每 loop 耗时。
py -3.12 sc2_pathing\analyze_path_perf.py
"""
import glob
import json
import statistics as st
from pathlib import Path

D = Path(__file__).resolve().parent / "data_perf"


def spikes(fine, lo=2, thr=3.0):
    """下指令后逐 loop 的耗时里的尖峰：比中位数高 thr ms 以上的 loop。
    返回 (相邻尖峰间隔的中位数, 尖峰占 loop 的比例, 尖峰平均多出 ms, 尖峰 loop 列表)。
    尖峰并不严格等距（间隔多为 6，偶尔 5 / 7），所以不用折叠法。"""
    xs = [(x["loop"], x["ms"]) for x in fine if x["loop"] >= lo]
    med = st.median(m for _, m in xs)
    sp = [(l, m - med) for l, m in xs if m > med + thr]
    gaps = [b[0] - a[0] for a, b in zip(sp, sp[1:])]
    return (st.median(gaps) if gaps else float("nan"), len(sp) / len(xs),
            st.mean(e for _, e in sp) if sp else 0.0, [l for l, _ in sp], med)


def main():
    rows = []
    for f in sorted(glob.glob(str(D / "path_*.json"))):
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        r = d["rec"]
        base = st.median(x["ms"] for x in r if x["phase"] == "base" and x["loop"] > -BASE_SKIP)
        fine = [x for x in r if x["phase"] == "fine"]
        spike1 = next(x["ms"] for x in fine if x["loop"] == 1) - base
        gap, rate, amp, where, med = spikes(fine)
        run = [x["ms"] for x in r if x["phase"] == "run" and x["moving"] >= 0.9 * d["units"]]
        rows.append((d["map"], d["cmd"], d["units"], base, spike1, gap, rate, amp, med,
                     st.median(run) if run else float("nan"), d["arrived"], where))
    print("| 地图 | 指令 | 单位 | 基线 ms | 下指令第 1 loop 多出 ms | 尖峰间隔（loop） | 尖峰占比 | 尖峰多出 ms | 尖峰多出 / 单位 µs | 移动途中 ms/loop（每次跑 8 loop） | 到达 |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for m, c, n, base, s1, gap, rate, amp, med, run, arr, where in sorted(rows):
        print(f"| {m} | {c} | {n} | {base:.2f} | {s1:+.2f} | {gap:g} | {rate:.0%} | {amp:.2f} | {amp / n * 1000:.1f} | "
              f"{run:.2f} | {arr} |")
    if "-v" in __import__("sys").argv:
        for m, c, n, *_, where in sorted(rows):
            print(m, c, n, "尖峰 loop:", where)


BASE_SKIP = 44     # 基线前几个 loop 有刷单位后的余波，只取最后 44 个
if __name__ == "__main__":
    main()
