r"""
模拟器 vs SC2 实测：对所有已采集场景（种子 11）跑模拟，逐 loop 比较位置，并比较关键指标。

  逐 loop 误差：每个单位每个 loop 的位置差（格），给出均值 / 90 分位 / 结束时
  关键指标：
    移动组  —— 平均最大横向偏移、穿过墙的数量
    静止组  —— 最大位移、结束时位移（被推开 / 回位）
    阵型    —— 保形系数 s

用法：
    py -3.12 sc2_pathing\sim_compare.py                 # 全部
    py -3.12 sc2_pathing\sim_compare.py duel hold4       # 只跑名字含这些关键字的
    py -3.12 sc2_pathing\sim_compare.py --plot duel_speed  # 另外画真实/模拟轨迹叠加图
输出：sim_report.md、data_sim/
"""

import statistics as st
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from analyze_formation import one as formation_s
from analyze_push import analyze
from sim.scenario import load, run

ROOT = Path(__file__).resolve().parent
SOURCES = [ROOT / "data_groups", ROOT / "data_enemy"]
OUT = ROOT / "data_sim"
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


def family(name: str) -> str:
    if name.startswith("trip_"):          # 真实地图上的移动：按单位类型分组（mixed = 混编）
        return "trip:" + name.split("_")[2]
    if name.startswith("choke_"):         # 真实地图窄口交互：按类型分组
        return "choke:" + name.split("_")[2]
    if name.startswith("count_"):         # 数量梯度：按数量分组
        return "count:" + name.split("_")[3]
    for k in ("form_", "squeeze_", "duelx_", "eduel", "aduel", "duel_", "cross", "overtake", "idle_push", "hold_push",
              "hold_choke", "idle_choke", "hold4", "idle4", "ehold", "ahold", "eidle", "aidle", "eblock", "eopen", "eflee", "aflee"):
        if name.startswith(k):
            return k.rstrip("_")
    return "other"


def metrics(stem: Path):
    m, _, res = analyze(stem)
    out = {}
    for g in m["groups"]:
        rows = res.get(g["name"], [])
        if not rows:
            continue
        if g["cmd"] == "move":
            out[g["name"]] = dict(kind="move", lat=st.mean(r["lat_max"] for r in rows),
                                  passed=(sum(1 for r in rows if r["passed"])
                                          if m.get("wall_x") is not None or m.get("choke") else None),
                                  n=len(rows))
        else:
            out[g["name"]] = dict(kind="static", max=max(r["max"] for r in rows), final=st.mean(r["final"] for r in rows))
    if m["scenario"].startswith("form_"):
        out["_s"] = formation_s(stem)["s"]
    return out


def fmt_pair(a, b, nd=2):
    return f"{a:.{nd}f} / {b:.{nd}f}"


def plot_overlay(real: Path, sim: Path, out_png: Path):
    _, truth, _ = load(real)
    _, simt, _ = load(sim)
    fig, ax = plt.subplots(figsize=(9, 7))
    for t, pts in truth.items():
        ks = sorted(pts)
        ax.plot([pts[k][0] for k in ks], [pts[k][1] for k in ks], "-", color="#1f77b4", lw=1, alpha=0.8)
    for t, pts in simt.items():
        ks = sorted(pts)
        ax.plot([pts[k][0] for k in ks], [pts[k][1] for k in ks], "--", color="#d62728", lw=1, alpha=0.8)
    ax.plot([], [], "-", color="#1f77b4", label="SC2 实测")
    ax.plot([], [], "--", color="#d62728", label="模拟器")
    ax.set_aspect("equal")
    ax.grid(True, alpha=0.3)
    ax.legend()
    ax.set_title(real.name.split("_2026")[0])
    fig.tight_layout()
    fig.savefig(out_png, dpi=100)
    plt.close(fig)


def main():
    args = sys.argv[1:]
    do_plot = "--plot" in args
    keys = [a for a in args if a != "--plot"]
    stems = []
    for src in SOURCES:
        for meta in sorted(src.glob("*_s11_*_meta.json")):
            stem = Path(str(meta)[: -len("_meta.json")])
            if not keys or any(k in stem.name for k in keys):
                stems.append((src.name, stem))
    lines = ["# 模拟器 vs SC2 实测（种子 11）", "",
             "每格是 **实测 / 模拟**。误差 = 同一单位同一 loop 的位置差（格）。", "",
             "| 场景 | 均值误差 | 90%误差 | 结束误差 | 关键指标（实测 / 模拟） |", "|---|---|---|---|---|"]
    fam_err = {}
    for src_name, stem in stems:
        sim_stem, err = run(stem, OUT / src_name)
        mr, ms = metrics(stem), metrics(sim_stem)
        parts = []
        for k, a in mr.items():
            if k == "_s":
                parts.append(f"保形s {fmt_pair(a, ms['_s'])}")
                continue
            b = ms.get(k)
            if not b:
                continue
            if a["kind"] == "move":
                p = f"{k} 横偏 {fmt_pair(a['lat'], b['lat'])}"
                if a["passed"] is not None:
                    p += f"，通过 {a['passed']}/{b['passed']}（共{a['n']}）"
            else:
                p = f"{k} 最大位移 {fmt_pair(a['max'], b['max'])}，结束 {fmt_pair(a['final'], b['final'])}"
            parts.append(p)
        name = stem.name.split("_2026")[0]
        lines.append(f"| {name} | {err['mean']:.2f} | {err['p90']:.2f} | {err['final']:.2f} | {'；'.join(parts)} |")
        fam_err.setdefault(family(name), []).append(err["mean"])
        print(f"{name:40s} mean={err['mean']:.2f} p90={err['p90']:.2f} final={err['final']:.2f}  {'；'.join(parts)}")
        if do_plot:
            plot_overlay(stem, sim_stem, Path(f"{sim_stem}_overlay.png"))
    lines += ["", "## 按场景类别的平均位置误差", "", "| 类别 | 场景数 | 平均误差（格） |", "|---|---|---|"]
    for k, v in sorted(fam_err.items(), key=lambda kv: st.mean(kv[1])):
        lines.append(f"| {k} | {len(v)} | {st.mean(v):.2f} |")
    if not keys:
        (ROOT / "sim_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"\n[report] {ROOT / 'sim_report.md'}")
    print("\n按类别平均误差：" + "  ".join(f"{k}={st.mean(v):.2f}" for k, v in sorted(fam_err.items())))


if __name__ == "__main__":
    main()
