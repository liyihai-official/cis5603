# Where the Time Goes When Many Agents Search

Code and small result files for a course project (CIS 5603: Artificial Intelligence, Temple University).

Project page and documentation (English and Chinese): https://cis5603.liyihai.com

The project asks one question in two systems: when many agents search at the same time, where does the time go, and does parallelism help?

1. **Parallel local guidance in LaCAM** (`lg_lacam_parallel/`). Local guidance runs a short windowed space-time A\* for every agent at every step of the LaCAM multi-agent pathfinding solver. We profiled it and added a batched, multi-threaded version whose results do not depend on the thread count.
2. **Ground-unit movement in StarCraft II** (`sc2_pathing/`, `sim_cpp/`). The game is closed source, so we measured it as a black box through its API, rebuilt its pathfinding and unit-pushing rules as a deterministic simulator in Python, and ported the simulator to C++ with 1/4096 fixed-point arithmetic and deterministic OpenMP parallelism.

## Layout

| Path | Contents |
|---|---|
| `lg_lacam_parallel/` | Part 1: our two patches against the upstream LG code, profiling notes, benchmark CSV, upstream licence notice |
| `sc2_pathing/*.py` | Part 2 experiments in the game (collection through the API) and their analysis |
| `sc2_pathing/sim/` | Python reference simulator (navigation mesh, triangle A\*, funnel, pushing rules) |
| `sc2_pathing/port_data/` | 242 reference scenarios as language-independent JSON, plus the rule constants |
| `sc2_pathing/data_perf/`, `sc2_pathing/bench_results/`, `sc2_pathing/sim_report.md` | In-game timing measurements, Python benchmarks, simulator accuracy table |
| `sim_cpp/` | C++ port: `src/` (floating point and `src/fx/` fixed point), `tools/` (bit-exact comparison), `validation/`, `bench_results/`, `portable/` (Linux build and verification kit) |
| `web/` | The project page: a template, its figures drawn from the result files above, and code excerpts cut from the sources at build time |
| `docs/` | Documentation (Sphinx), `docs/en/` and `docs/zh/` |

Comments and the READMEs inside `sc2_pathing/`, `sim_cpp/` and `lg_lacam_parallel/NOTES.md` are in Chinese; the commands in them work as written, with `<repo>` standing for this folder.

## Part 1: parallel local guidance

Based on [allegorywrite/lg_lacam](https://github.com/allegorywrite/lg_lacam) at commit `ca70a63` (MIT licence, © 2025 AIST; the notice is in `lg_lacam_parallel/LICENCE-upstream.txt`). Paper: T. Arita and K. Okumura, "Local Guidance for Configuration-Based Multi-Agent Pathfinding", arXiv:2510.19072. LG extends [LaCAM](https://github.com/kei18/lacam3).

```sh
git clone https://github.com/allegorywrite/lg_lacam
cd lg_lacam
git checkout ca70a63
git submodule update --init third_party/argparse
git apply ../lg_lacam_parallel/lg-profiling.patch    # timers only, no change to the algorithm
git apply ../lg_lacam_parallel/lg-parallel.patch     # batched parallel construction; apply after the first
cmake -B build && make -C build -j4
```

- New solver options: `--lg_threads T` and `--lg_batch B`. With both left at 1 the original serial code runs unchanged.
- The patch adds `tests/test_local_guide_parallel.cpp` (run with `ctest --test-dir build`) and the benchmark script `scripts/bench_lg_parallel.py`; its options are in its header.
- `bench_lg_parallel.csv` holds our run: 3 Moving AI maps × 5 scenarios × 1/2/4/8 threads × batch 16/64/256, 1000 agents, one run per configuration.

## Part 2: StarCraft II and the simulator

Requirements:

- Python 3.12 and `pip install -r requirements.txt`.
- For the in-game experiments only: Windows, a local StarCraft II install (we used build Base98745) and Blizzard's official map packs (Melee and Ladder2019Season3).
- For the C++ port: Visual Studio 2022 (MSVC) on Windows; on Linux, GCC through `sim_cpp/portable/`.

Build the C++ simulator, run the 148 flat-map scenarios and compare every output file byte for byte with the reference hashes in `sim_cpp/portable/reference/`:

```powershell
cmd /c sim_cpp\build.bat
sim_cpp\build\sim_cpp.exe run sc2_pathing\port_data\scenarios --map Flat64 --out out_cpp\float
py -3.12 sim_cpp\tools\check_hashes.py out_cpp\float sim_cpp\portable\reference\scenarios_float.sha256
sim_cpp\build\sim_cpp.exe run sc2_pathing\port_data\scenarios --map Flat64 --out out_cpp\fx --fixed --colored --threads 16 --par-min 0
py -3.12 sim_cpp\tools\check_hashes.py out_cpp\fx sim_cpp\portable\reference\scenarios_fx_colored.sha256
```

- `--fixed` selects the 1/4096 fixed-point version; `--colored --threads N` selects the deterministic parallel version, whose output is the same for any thread count.
- On Linux, `sim_cpp/portable/verify.sh` runs the full set of checks.
- `sim_cpp.exe bench` runs the performance benchmarks.
- See `sim_cpp/README.md` for all options.

The other 94 scenarios run on seven ladder maps and need each map's walkable grid in `sc2_pathing/port_data/maps/`. These grids come from the game, so they are not included. To make them from your own install:

```powershell
.venv\Scripts\python.exe sc2_pathing\export_map.py --all
py -3.12 -c "import sys; sys.path.insert(0, 'sc2_pathing'); import export_scenarios as e; [e.export_map(m) for m in ['AcropolisLE', 'DiscoBloodbathLE', 'EphemeronLE', 'ThunderbirdLE', 'TritonLE', 'WintersGateLE', 'WorldofSleepersLE']]"
```

The in-game experiments (collection scripts, scenarios and options) are described in `sc2_pathing/README.md`.

## Website

`.github/workflows/pages.yml` builds the project page and both documentation languages on every push to `main` and deploys them to GitHub Pages. To build the same site locally (Python 3.10 or later):

```sh
pip install -r docs/requirements.txt
python web/build.py --out _site
sphinx-build -b html docs/en _site/docs/en
sphinx-build -b html docs/zh _site/docs/zh
python -m http.server 8000 --directory _site
```

## Not included, and why

- **Game data**: map files, data exported from the game (walkable grids, navigation meshes, unit data). Get the maps from Blizzard's official map packs and export them with `export_map.py`.
- **Raw in-game recordings** (unit trajectories, about 130 MB). Whether they may be redistributed under Blizzard's terms has not been checked. Without them, `sim_compare.py`, `check_port.py` and `sim_cpp/tools/compare_exact.py` cannot run, because the Python reference rebuilds each scenario from the recording. The hash check above does not need them.
- **Simulator outputs and build files**, which can be regenerated.

## License

The code and result files written for this project are released under the MIT License (`LICENSE`). The patches in `lg_lacam_parallel/` modify the upstream LG code, which has its own MIT licence (`lg_lacam_parallel/LICENCE-upstream.txt`, © 2025 AIST).

StarCraft II is a trademark of Blizzard Entertainment, Inc. This project is not affiliated with or endorsed by Blizzard.
