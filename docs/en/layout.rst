Repository layout
=================

.. code-block:: text

   cis5603/
   ├── lg_lacam_parallel/        Part 1: patches against upstream LG, notes, benchmark CSV
   ├── sc2_pathing/              Part 2 in Python
   │   ├── sim/                  reference simulator (navigation mesh, A*, funnel, pushing rules)
   │   ├── port_data/            242 scenarios as JSON + rule constants (input of every port)
   │   ├── data_perf/            timings measured in StarCraft II
   │   ├── bench_results/        Python simulator benchmarks
   │   ├── sim_report.md         simulator vs. game, per scenario and category
   │   └── *.py                  collection, analysis, benchmark and acceptance scripts
   ├── sim_cpp/                  Part 2 in C++
   │   ├── src/                  floating-point port (bit-identical to Python)
   │   ├── src/fx/               1/4096 fixed point + deterministic OpenMP
   │   ├── tools/                comparison and measurement tools
   │   ├── validation/           ensemble comparison of the two collision orders
   │   ├── bench_results/        C++ benchmarks, performance datasets, real-map runs
   │   ├── portable/             Linux build and verification kit, reference SHA-256 manifests
   │   ├── build.bat             Windows build (MSVC)
   │   └── CMakeLists.txt        Linux / macOS build
   ├── web/                      the project page (built into the site by GitHub Actions)
   ├── docs/                     this documentation (Sphinx; en/ and zh/)
   └── requirements.txt          Python packages and the versions we used

How the parts connect
---------------------

Part 1 stands alone: it is applied to a separate repository (upstream LG) and produces one CSV file.

Part 2 is a chain. In-game measurements (:doc:`measurement`) define the rules of the Python simulator
(:doc:`simulator`). The simulator replays every recorded scenario and is compared with the game. The
scenarios are then exported as language-independent JSON (:doc:`scenarios`); the C++ port reads only that
JSON and writes trajectories in the same CSV layout as the Python version, so the two can be compared
file by file:

.. code-block:: text

   StarCraft II ──(API, collect*.py)──► recordings ──► sim/ (Python) ──► sim_report.md
                                                     │
                               export_scenarios.py   ▼
                                               port_data/*.json ──► sim_cpp ──► trajectories (CSV)
                                                                               │
                            check_port.py · compare_exact.py · check_hashes.py ◄┘

The recordings and data exported from the game are not in the repository (see below), so in a fresh clone
the chain starts at ``port_data/``.

Not included
------------

Game data
   Map files and anything exported from the game: walkable grids, navigation meshes, unit data. Get the
   maps from Blizzard's official map packs and export them with ``export_map.py`` (:doc:`verification`).

Raw in-game recordings
   Unit trajectories, about 130 MB. Whether they may be redistributed under Blizzard's terms has not been
   checked. Without them, ``sim_compare.py``, ``check_port.py`` and ``sim_cpp/tools/compare_exact.py``
   cannot run, because the Python reference rebuilds each scenario from its recording. The hash check of
   the :doc:`quickstart` does not need them.

Outputs and build files
   Simulator outputs and build directories can be regenerated; they are ignored by ``.gitignore``.

Licence
-------

The code and result files written for this project are under the MIT License (:src:`LICENSE`). The
patches in ``lg_lacam_parallel/`` modify the upstream LG code, which has its own MIT licence
(:src:`lg_lacam_parallel/LICENCE-upstream.txt`, © 2025 AIST). StarCraft II is a trademark of Blizzard
Entertainment, Inc.; this project is not affiliated with or endorsed by Blizzard.
