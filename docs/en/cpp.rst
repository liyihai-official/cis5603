The C++ simulator
=================

``sim_cpp/`` is a port of the Python simulator with no third-party dependencies (its JSON parser is
hand-written in ``src/json.hpp``). It has two numeric versions in one binary: the floating-point port in
``src/``, bit-identical to Python, and the fixed-point version in ``src/fx/`` (``--fixed``), which is also
the only one with threads.

Build
-----

.. code-block:: powershell
   :caption: Windows: Visual Studio 2022 (MSVC 14.41)

   cmd /c sim_cpp\build.bat          # → sim_cpp\build\sim_cpp.exe

``build.bat`` compiles with ``/O2 /std:c++17 /fp:precise /MD /openmp``. Two flags are required for
agreement with Python: ``/fp:precise`` without ``/arch:AVX2`` (no reassociation, no fused multiply–add),
and ``/MD`` (the system C runtime, ``ucrtbase.dll``, which provides the same ``sqrt`` as CPython).

.. code-block:: bash
   :caption: Linux or macOS: CMake ≥ 3.16, GCC / Clang / Intel oneAPI with OpenMP

   cmake -S sim_cpp -B sim_cpp/build-linux -DCMAKE_BUILD_TYPE=Release
   cmake --build sim_cpp/build-linux -j      # → sim_cpp/build-linux/sim_cpp

The CMake build uses ``-O2`` with ``-ffp-contract=off -fno-fast-math`` (``-fp-model=precise`` for the
Intel compiler) and keeps ``assert`` on. ``-DSIM_FP_FAST=ON`` builds the deliberately aggressive variant
(``-O3 -ffast-math -march=native``) used to show that the fixed-point output does not change.

Commands
--------

``sim_cpp run``
~~~~~~~~~~~~~~~

.. code-block:: text

   sim_cpp run <scenario.json | dir> --out <dir> [--map NAME] [--only SUBSTR] [--naive]
               [--fixed [--threads N] [--colored] [--par-min N] [--jitter SEED]
                        [--margin X] [--no-local] [--local-frac N] [--reanchor N]]

Runs reference scenarios and writes ``<out>/<data_groups|data_enemy>/<scenario>_traj.csv``. Ladder-map
grids are read from ``port_data/maps/`` next to the scenario directory; each map's mesh is built once.

.. list-table::
   :header-rows: 1
   :widths: 24 76

   * - Option
     - Meaning
   * - ``--map NAME``
     - Only scenarios on this map (``Flat64``, ``ThunderbirdLE`` …).
   * - ``--only SUBSTR``
     - Only scenarios whose name contains ``SUBSTR``.
   * - ``--naive``
     - Turn off every optimization that only affects speed (all-pairs checks). The output must not change.
   * - ``--fixed``
     - Use the 1/4096 fixed-point version (:doc:`fixed-point`). Required by every option below.
   * - ``--threads N``
     - OpenMP threads. Without ``--colored``, collision resolution stays serial in the global order and the
       output is identical to one thread.
   * - ``--colored``
     - Four-color block order for collision resolution: parallel, independent of ``N``, but a different
       model from the global order (:doc:`parallel`). Not with ``--naive``.
   * - ``--par-min N``
     - Below ``N`` units (default 1024) a loop runs serially; ``0`` forces the parallel path (for tests).
   * - ``--jitter SEED``
     - Move every start position by −1, 0 or +1 step of 1/4096 in x and y: the noise band for ensembles.
   * - ``--margin X``, ``--no-local``, ``--local-frac N``, ``--reanchor N``
     - Candidate-pair margin (1–2, default 1.5) and the local-update parameters. Speed only.

``sim_cpp bench``
~~~~~~~~~~~~~~~~~

.. code-block:: text

   sim_cpp bench [--quick | --scale | --army [--map NAME]] [--only CASE...] [--size N... | --sizes N...]
                 [--reps N] [--loops N] [--label L] [--compare F.json] [--dump DIR]
                 [--naive] [--fixed] [--colored] [--threads N...] [--par-min N] [--profile]

Times the simulator: each point is warmed up, then a fixed number of loops is timed; ``--reps`` (default 3)
repetitions give the median. Results are written to ``sim_cpp/bench_results/bench_<time>_<label>.json``.

.. list-table::
   :header-rows: 1
   :widths: 24 76

   * - Option
     - Meaning
   * - (default)
     - The cases and sizes of ``sc2_pathing/bench.py``: ``flat_move``, ``flat_cross``, ``flat_idle``,
       ``flat_mixed`` (100–3,200 units) and ``map_trip`` (Thunderbird, 48–800; needs map data).
   * - ``--quick``
     - Small sizes.
   * - ``--scale``
     - Large synthetic worlds made of 64 × 32-cell tiles with 400 zerglings each, 3,200–51,200 units:
       ``tile_cross`` (two groups crossing head-on in every tile), ``tile_mixed`` (300 idle + 100 walking
       through); ``tile_sparse`` and ``tile_hetero`` (seven speeds) with ``--only``.
   * - ``--army [--map NAME]``
     - 16 armies at farthest-point-sampled spawns on a ladder map cross the whole map (``map_army``; with
       two factions ``map_war``), 800–12,800 units. Needs map data.
   * - ``--threads N...``
     - Run every point at each thread count; prints the speedup over the first and compares the final
       state hashes (exit code 1 if they differ).
   * - ``--profile``
     - Time per phase (moving, candidate pairs, collision, push-out, arrival, …), sub-phases, and pathfinding
       counters (full A* vs. corridor re-plans, nodes popped, the order loop timed separately).
   * - ``--compare F.json``
     - Print speedups against an earlier result file.
   * - ``--dump DIR``
     - Write final positions for :src:`sim_cpp/tools/compare_bench.py`.
   * - ``--only``, ``--size`` / ``--sizes``, ``--loops``, ``--label``
     - Choose cases, add / replace sizes, change the timed loops, name the output.

``sim_cpp selftest``
~~~~~~~~~~~~~~~~~~~~

Prints the first values of ``random.Random(1).getrandbits(32)`` and ``shuffle(range(10))`` from the C++
reimplementation of CPython's MT19937, to compare with Python. The insertion order of the Delaunay
triangulation, and so the mesh itself, depends on it.

Source files
------------

.. list-table::
   :header-rows: 1
   :widths: 30 52 18

   * - File
     - Contents
     - Python
   * - ``src/world.*``
     - Units, rule constants, the per-loop update
     - ``sim/world.py``
   * - ``src/pathing.*``
     - Flat maps: visibility graph over inflated rectangles, A*
     - ``sim/pathing.py``
   * - ``src/navmesh.*``
     - Grid → loops → 45° edges → conforming Delaunay → jump and walk, triangle A*, funnel, corridor
       re-planning
     - ``sim/navmesh.py``
   * - ``src/terrain.*``
     - Walkable grid, rebuilding after buildings, unit–terrain collision
     - ``sim/terrain.py``
   * - ``src/scenario.*``
     - Read scenario JSON, issue orders by loop, write CSV
     - ``sim/scenario.py``
   * - ``src/bigint.hpp``
     - 256-bit signed integers for the exact ``orient`` / ``incircle`` predicates (intermediates reach
       about 2\ :sup:`128`)
     - Python ints
   * - ``src/pyrandom.hpp``
     - CPython's MT19937, ``getrandbits``, ``_randbelow``, ``shuffle``
     - ``random``
   * - ``src/pyfloat.hpp``
     - CPython's ``heapq`` sift functions, so ties pop in the same order
     - ``heapq``
   * - ``src/grid.hpp``
     - Spatial grid (counting sort into a flat array, ids kept in order)
     - ``World._build_grid``
   * - ``src/bench.*``, ``src/main.cpp``
     - Benchmarks and the command line
     - ``bench.py``
   * - ``src/json.hpp``, ``src/platform.hpp``
     - Minimal JSON parser; file and environment helpers for Windows and Linux
     - —
   * - ``src/fx/``
     - The fixed-point version (:doc:`fixed-point`) and its parallelism (:doc:`parallel`)
     - —
   * - ``tools/``
     - ``check_hashes.py``, ``compare_exact.py``, ``compare_bench.py``, ``ensemble_compare.py``,
       ``omp_overhead.cpp``
     - —

What it took to be bit-identical with Python
--------------------------------------------

* ``x ** 2`` in Python calls ``pow``; on Windows, ``ucrtbase``'s ``pow(x, 2.0)`` differs from ``x * x`` for
  1,028 of 2 million random inputs. ``math.dist`` is a compensated sum. The Python reference was changed to
  use only multiplication and ``sqrt`` (no category error changed).
* The mesh is built with exact integer predicates; the incircle test needs about 128 bits, so C++ uses
  256-bit integers.
* The random insertion order comes from ``random.Random(1).shuffle``, reproduced exactly.
* ``heapq`` pops equal keys in an order that depends on its internal layout; ``std::priority_queue`` would
  differ, so CPython's sift functions are copied.
* Python's ``min(a, b)`` returns ``a`` on ties and ``min(..., key=...)`` the first minimum; ``pymin`` /
  ``pymax`` copy that.
* Operation order follows Python: ``a * b * c`` is ``(a * b) * c``; ``a += b * c`` evaluates the right side
  first.
* Units are processed in id order and collision pairs in ``(i, j)`` order.
* A C++ ``vector`` may reallocate while elements are appended; references into it are copied first.
* The project folder has Chinese characters in its path, so files are opened through wide-character paths
  on Windows.

The result: all 242 scenarios and 16 benchmark points (up to 3,200 units) are bit-identical to Python.
The single-thread port was 22–92× faster than the optimized Python version across the benchmark points.
