Verification
============

Most claims in this project are of the form "these bytes did not change". This page lists what is checked,
against what, and what each check needs.

.. list-table::
   :header-rows: 1
   :widths: 40 36 24

   * - Claim
     - Tool
     - Needs
   * - The C++ float port equals Python bit for bit (242 scenarios)
     - ``sim_cpp/tools/compare_exact.py``
     - recordings
   * - … and on the benchmark points, up to 3,200 units
     - ``sim_cpp bench --dump`` + ``sim_cpp/tools/compare_bench.py``
     - the repository (flat points)
   * - A port is no less accurate than Python
     - ``sc2_pathing/check_port.py``
     - recordings
   * - Output equals the Windows reference, byte for byte
     - ``sim_cpp/tools/check_hashes.py``, ``portable/verify.sh``
     - the repository (+ map grids for 94 scenarios)
   * - Output does not depend on the thread count
     - ``sim_cpp bench --threads 1 2 4 8 16`` (state hashes), ``run`` + ``check_hashes.py``
     - the repository
   * - A speed-only change leaves the output unchanged
     - ``run --naive`` vs. ``run``; state hashes of ``bench``
     - the repository
   * - The new collision order is as accurate as the old one
     - ``run --jitter`` + ``tools/ensemble_compare.py``
     - recordings

Reference manifests
-------------------

``sim_cpp/portable/reference/`` holds SHA-256 manifests made with MSVC on Windows:

``scenarios_float.sha256``
   all 242 outputs of the floating-point version.
``scenarios_fx_global.sha256``, ``scenarios_fx_colored.sha256``
   the fixed-point version with the global and with the four-color collision order (any thread count).
``bench_dump_fx.sha256``
   final positions of the 16 standard benchmark points (``bench --dump``).
``scale_hashes.txt``
   state hashes of the scaling runs.

The 148 flat-map scenarios can be checked from a fresh clone (:doc:`quickstart`). The other 94 run on
ladder maps and need each map's walkable grid in ``sc2_pathing/port_data/maps/``.

Making the map grids
--------------------

The grids come from the game, so they are not distributed. With StarCraft II and the Ladder2019Season3 map
pack installed (see :doc:`measurement`):

.. code-block:: powershell

   .venv\Scripts\python.exe sc2_pathing\export_map.py --all
   py -3.12 -c "import sys; sys.path.insert(0, 'sc2_pathing'); import export_scenarios as e; [e.export_map(m) for m in ['AcropolisLE', 'DiscoBloodbathLE', 'EphemeronLE', 'ThunderbirdLE', 'TritonLE', 'WintersGateLE', 'WorldofSleepersLE']]"

The first command writes ``sc2_pathing/data_maps/``; the second converts each map to
``port_data/maps/<map>.txt``. After that, every scenario, ``bench`` with ``map_trip`` and ``bench --army``
can run.

The Linux kit
-------------

``sim_cpp/portable/`` checks cross-platform determinism and measures scaling on another machine. It needs
CMake and GCC and/or Intel oneAPI; nothing is installed system-wide.

.. list-table::
   :header-rows: 1
   :widths: 24 76

   * - File
     - Purpose
   * - ``build.sh``
     - Builds with ``icpx`` and ``g++`` (``sim_cpp/build-icpx``, ``build-gcc``) plus an aggressive
       floating-point variant of the first available compiler (``build-<compiler>-fast``).
   * - ``verify.sh <binary> <out> [threads]``
     - Runs the 242 scenarios in four fixed-point modes (global / colored × 1 / N threads) and the float
       version, the 16 benchmark points and the scaling state hashes, and compares them with ``reference/``.
       Writes ``verify_summary.txt`` and ``.json``.
   * - ``scale.sh``
     - Strong scaling (51,200 and 409,600 units), weak scaling (3,200 units per thread), the best sequential
       version, and the machine's own limits (a compute loop and a sequential memory read).
   * - ``hwinfo.sh``
     - Records CPU, NUMA layout, compilers and OpenMP settings.
   * - ``job_verify.pbs``, ``job_scale.pbs``
     - PBS job scripts for running the two steps on a cluster node.
   * - ``make_kit.ps1``
     - Packs the kit on Windows.

Results so far (GCC 15.2 on Ubuntu under WSL 2, same CPU as the Windows runs):

.. list-table::
   :header-rows: 1
   :widths: 34 18 18 10 10 10

   * - Linux build
     - fixed, global 1 / 16 thr.
     - fixed, colored 1 / 16 thr.
     - bench points
     - scaling hashes
     - float
   * - GCC 15, ``-O2 -ffp-contract=off``
     - 242 / 242
     - 242 / 242
     - 16 / 16
     - 16 / 16
     - 242 / 242
   * - GCC 15, ``-O3 -ffast-math -march=native``
     - 242 / 242
     - 242 / 242
     - 16 / 16
     - 16 / 16
     - **94 / 242**

Not tested yet: the Intel compiler, another CPU family, ARM.

Portability notes
-----------------

* ``unordered_map`` is only used for lookups, never iterated; ``std::sort`` only sorts distinct keys; mesh
  building uses ordered ``std::map`` / ``std::set``.
* The fixed-point version calls no ``pow``, ``exp``, ``atan2`` or other functions whose results vary between
  math libraries, and uses no ``long double``.
* ``bigint.hpp`` uses compiler intrinsics on MSVC and ``unsigned __int128`` on GCC / Clang; both are exact
  modular arithmetic.
* Command-line arguments are UTF-8 ``std::string`` on both systems (converted in ``wmain`` on Windows).
