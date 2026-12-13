Quick start
===========

The fastest check needs only a C++ compiler and Python 3: build the C++ simulator, run the 148
flat-map reference scenarios, and compare every output file byte for byte with SHA-256 hashes that were
made on Windows with MSVC. No game install and no in-game recordings are needed.

Requirements
------------

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - What
     - Needed for
   * - Python 3.12, ``pip install -r requirements.txt``
     - the Python simulator, analysis and plotting (numpy, matplotlib)
   * - Visual Studio 2022 (MSVC) on Windows, or CMake ≥ 3.16 and GCC/Clang with OpenMP on Linux
     - the C++ simulator (no third-party libraries)
   * - Windows, a local StarCraft II install and Blizzard's Melee and Ladder2019Season3 map packs
     - only the in-game experiments (:doc:`measurement`); we used build Base98745
   * - A Unix-like system with CMake and a C++17 compiler, plus the upstream LG repository
     - only Part 1 (:doc:`part1`)

Check the C++ simulator
-----------------------

Clone the repository and work from its root.

.. code-block:: powershell
   :caption: Windows, MSVC

   git clone https://github.com/liyihai-official/cis5603
   cd cis5603
   cmd /c sim_cpp\build.bat
   sim_cpp\build\sim_cpp.exe run sc2_pathing\port_data\scenarios --map Flat64 --out out_cpp\float
   py -3.12 sim_cpp\tools\check_hashes.py out_cpp\float sim_cpp\portable\reference\scenarios_float.sha256
   sim_cpp\build\sim_cpp.exe run sc2_pathing\port_data\scenarios --map Flat64 --out out_cpp\fx --fixed --colored --threads 16 --par-min 0
   py -3.12 sim_cpp\tools\check_hashes.py out_cpp\fx sim_cpp\portable\reference\scenarios_fx_colored.sha256

.. code-block:: bash
   :caption: Linux, CMake

   git clone https://github.com/liyihai-official/cis5603 && cd cis5603
   cmake -S sim_cpp -B sim_cpp/build-linux -DCMAKE_BUILD_TYPE=Release
   cmake --build sim_cpp/build-linux -j
   sim_cpp/build-linux/sim_cpp run sc2_pathing/port_data/scenarios --map Flat64 --out out_cpp/fx --fixed --colored --threads 16 --par-min 0
   python3 sim_cpp/tools/check_hashes.py out_cpp/fx sim_cpp/portable/reference/scenarios_fx_colored.sha256

``check_hashes.py`` reports how many files are identical and exits with code 1 if any present file
differs. Files listed in the manifest but missing from the output directory are skipped, which is why
``--map Flat64`` is enough: the other 94 scenarios run on ladder maps whose walkable grids come from the
game and are not in the repository (:doc:`verification` explains how to make them).

What the two runs show:

* The **floating-point** port (``run`` without ``--fixed``) reproduces the Python reference bit for bit,
  but only with strict floating-point rules: ``build.bat`` uses ``/fp:precise`` and links the same C
  runtime as CPython. With GCC 15 and the CMake defaults (``-O2 -ffp-contract=off``) the float hashes
  matched as well; with ``-O3 -ffast-math -march=native`` 148 of 242 changed (:doc:`fixed-point`).
* The **fixed-point** version with the **four-color** collision order (``--fixed --colored``) gives the
  same bytes on every compiler, flag set and operating system we tried, and for any ``--threads``.
  ``--par-min 0`` forces the parallel code path even for these small scenarios.

Try another thread count
------------------------

Repeat the fixed-point run with ``--threads 1`` or ``--threads 3`` into a new directory and check it
against the same manifest. The hashes still match: the result does not depend on the number of threads
(:doc:`parallel`).

Run the benchmarks
------------------

These need no game data either.

.. code-block:: powershell

   # flat-map benchmark points, fixed point, 5 repetitions per point (median)
   sim_cpp\build\sim_cpp.exe bench --fixed --only flat_move flat_cross flat_idle flat_mixed --reps 5
   # strong scaling on large synthetic worlds (3,200 to 51,200 units)
   sim_cpp\build\sim_cpp.exe bench --fixed --colored --scale --threads 1 2 4 8 16 --reps 3

Results are printed and written as JSON to ``sim_cpp/bench_results/``. ``bench`` also prints a state
hash per point and exits with code 1 if the hashes differ between thread counts. All options are listed in
:doc:`cpp`.

Run the Python simulator
------------------------

.. code-block:: powershell

   py -3.12 -m pip install -r requirements.txt
   py -3.12 sc2_pathing\bench.py --quick --only flat_move flat_cross flat_idle flat_mixed
   py -3.12 -m pip install pygame==2.6.1
   py -3.12 sc2_pathing\sandbox.py

``sandbox.py`` is an interactive window that runs the same simulator code: box-select units with the left
button, right-click to move, ``H`` to hold, ``M`` to show the navigation mesh. Its keys are listed in
:doc:`simulator`. The ladder maps in the sandbox need exported map data; the flat map works as is.

Next steps
----------

* :doc:`layout` — what is in each folder.
* :doc:`part1` — apply the patches to LG and rerun the Part 1 benchmark.
* :doc:`verification` — everything that is checked byte for byte, and how.
