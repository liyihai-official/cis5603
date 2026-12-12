"""Build the performance page's `realmap` dataset from realmap_parsed.json (sim_cpp bench --army / --scale with --profile).
Single-thread phase shares are taken from each run's own profile, relative to the profile's total
(advance + pairs + collide + static + sgrid + grids + arrival + rules), so the five parts add up to 100%.
usage: py -3.12 make_realmap_dataset.py   (reads/writes next to this file)"""
import json
from pathlib import Path

here = Path(__file__).parent
rows = json.loads((here / "realmap_parsed.json").read_text(encoding="utf-8"))
CODE = Path(__file__).read_text(encoding="utf-8")
MAPS = {"AcropolisLE": "Acropolis", "DiscoBloodbathLE": "Disco Bloodbath", "EphemeronLE": "Ephemeron", "TritonLE": "Triton",
        "WintersGateLE": "Winter's Gate", "WorldofSleepersLE": "World of Sleepers", "ThunderbirdLE": "Thunderbird"}


def find(m, case, n, threads):
    return next((r for r in rows if r["map"] == m and r["case"] == case and r["n"] == n and r["threads"] == threads and r["order"] == "colored"), None)


picks = [("flat", "tile_cross", 3200, "flat"), ("flat", "tile_cross", 12800, "flat")]
picks += [("ThunderbirdLE", "map_army", n, "thunderbird") for n in (800, 1600, 3200, 6400, 12800)]
picks += [(m, "map_army", 3200, "other_maps") for m in ("AcropolisLE", "DiscoBloodbathLE", "EphemeronLE", "TritonLE", "WintersGateLE", "WorldofSleepersLE")]
out = []
for order, (m, case, n, group) in enumerate(picks, 1):
    r1, r16 = find(m, case, n, 1), find(m, case, n, 16)
    total = sum(r1.get(k, 0) for k in ("advance", "pairs", "collide", "static", "sgrid", "grids", "arrival", "rules"))
    plan, look = r1.get("a.plan", 0), r1.get("a.look", 0)
    coll, terr = r1.get("pairs", 0) + r1.get("collide", 0), r1.get("static", 0)
    other = total - plan - look - coll - terr
    label = (f"平地 {n}" if m == "flat" else f"{MAPS[m]} {n}")
    plans = r1.get("plan_n", 0)
    out.append({
        "key": f"{m}_{n}", "order": order, "group": group, "label": label, "map": MAPS.get(m, "flat"), "units": n,
        "ms": round(r1["ms"], 3), "plan_ms": round(plan, 3), "look_ms": round(look, 3), "coll_ms": round(coll, 3),
        "terrain_ms": round(terr, 3), "other_ms": round(other, 3),
        "plan_pct": round(plan / total * 100, 1), "look_pct": round(look / total * 100, 1), "coll_pct": round(coll / total * 100, 1),
        "terrain_pct": round(terr / total * 100, 1), "other_pct": round(other / total * 100, 1),
        "astar_per_loop": round(r1.get("astar_n", 0), 1), "reuse_per_loop": round(r1.get("reuse_n", 0), 1),
        "reuse_share_pct": round(r1.get("reuse_n", 0) / plans * 100, 1) if plans else None,
        "pops_per_astar": round(r1["pops"] / r1["astar_n"]) if r1.get("astar_n") else None,
        "first_ms": round(r1.get("first_ms", 0), 1), "first_ms_16": round(r16.get("first_ms", 0), 1) if r16 else None,
        "ms_16": round(r16["ms"], 3) if r16 else None, "speedup_16": round(r1["ms"] / r16["ms"], 2) if r16 else None,
        "first_speedup_16": round(r1["first_ms"] / r16["first_ms"], 2) if r16 and r16.get("first_ms") else None,
        "first_pct_budget": round(r1.get("first_ms", 0) / 44.6 * 100),
    })
meta = [{"label": "make_realmap_dataset.py", "value": CODE, "type": "code", "lang": "python"},
        {"label": "Input", "value": "sim_cpp/bench_results/realmap_final/*.txt (sim_cpp bench --fixed --colored --reps 3 --loops 32 --profile; "
                                     "--army for real maps, --scale tile_cross for flat), parsed into realmap_parsed.json"},
        {"label": "Conditions", "value": "Ryzen 9 8945H (8 cores / 16 threads), Windows 11, MSVC /O2 /openmp, power plan Silent; ms = median of 3 runs; "
                                          "phase shares from one run's --profile; first loop = the loop where every unit runs a full A* (move order issued)"}]
(here / "realmap.json").write_text(json.dumps({"rows": out, "meta": meta}, ensure_ascii=False, indent=1), encoding="utf-8")
for o in out:
    print(o["label"], o["ms"], o["plan_pct"], o["look_pct"], o["coll_pct"], o["terrain_pct"], o["other_pct"], o["first_ms"], o["first_ms_16"], o["reuse_share_pct"])
