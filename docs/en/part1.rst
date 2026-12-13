Part 1: parallel local guidance
===============================

``lg_lacam_parallel/`` holds two patches against `allegorywrite/lg_lacam
<https://github.com/allegorywrite/lg_lacam>`_ at commit ``ca70a63`` — the implementation of T. Arita and
K. Okumura, *Local Guidance for Configuration-Based Multi-Agent Pathfinding* (arXiv:2510.19072), which
extends `LaCAM <https://github.com/kei18/lacam3>`_.

.. list-table::
   :header-rows: 1
   :widths: 32 68

   * - File
     - Contents
   * - :src:`lg_lacam_parallel/lg-profiling.patch`
     - Timers only (``lacam/include/profiler.hpp`` and a few lines in ``local_guide.cpp``, ``lacam.cpp``,
       ``main.cpp``). The algorithm is unchanged: full solutions are identical before and after.
   * - :src:`lg_lacam_parallel/lg-parallel.patch`
     - The batched, multi-threaded construction (``lacam/src/local_guide_parallel.cpp``), new solver
       options, a unit test and the benchmark script. Apply after the first patch.
   * - :src:`lg_lacam_parallel/NOTES.md`
     - Reading notes on the guidance loop (what each search reads and writes), the first profiles and the
       design of the parallel version. In Chinese.
   * - :src:`lg_lacam_parallel/bench_lg_parallel.csv`
     - Our benchmark run: 195 solves (see below).
   * - :src:`lg_lacam_parallel/LICENCE-upstream.txt`
     - The upstream MIT notice (© 2025 AIST).

Build
-----

.. code-block:: bash

   git clone https://github.com/allegorywrite/lg_lacam
   cd lg_lacam
   git checkout ca70a63
   git submodule update --init third_party/argparse
   git apply ../cis5603/lg_lacam_parallel/lg-profiling.patch   # timers only
   git apply ../cis5603/lg_lacam_parallel/lg-parallel.patch    # batched parallel construction
   cmake -B build && make -C build -j4
   ctest --test-dir build

Adjust the path to the patches to where you cloned this repository. ``ctest`` runs the upstream tests and
``tests/test_local_guide_parallel.cpp``, added by the patch.

New solver options
------------------

.. list-table::
   :header-rows: 1
   :widths: 28 72

   * - Option
     - Meaning
   * - ``--lg_threads T``
     - Threads for guidance construction: a resident pool of ``T − 1`` workers plus the main thread.
       Default 1.
   * - ``--lg_batch B``
     - Agents per batch. Every search in a batch reads the same snapshot of the collision table. Default 1.
       With ``T = B = 1`` the original serial code runs unchanged.
   * - ``--lg_min_parallel M``
     - Batches with fewer than ``M`` searches run on the main thread (default 16). So ``B < 16`` never
       runs in parallel.

Example, with the upstream command line plus the new options:

.. code-block:: bash

   build/main -m assets/maze-128-128-10.map -i assets/maze-128-128-10-random-1.scen \
       -N 1000 -v 3 -t 60 --lg --lg_window 20 --lg_threads 8 --lg_batch 64

How the parallel version works
------------------------------

In each LaCAM iteration, ``LocalGuide::construct`` plans, for every agent in priority order, a windowed
space–time A* (window 20) against a collision table holding the other agents' guide paths. Each search
sees the paths written just before it (Gauss–Seidel). ``LocalGuide::construct_batched`` instead:

1. cuts the agents that need a search, in the same order, into batches of ``B``; agents already at their
   goal are handled immediately and never enter a batch;
2. **plans** a batch: all its searches read the same collision table, which is read-only until the join;
   an agent ignores its own old path, and sees its batch-mates with their *old* paths (Jacobi within the
   batch);
3. **commits** the batch on the main thread, in batch order: remove the old path from the table, install
   the new one.

Three sources of coupling in the original code had to go before step 2 could run on several threads:

* **Shared shuffles.** The original shuffles each vertex's neighbour list in place with one random
  generator shared by all agents. Each search now shuffles a private copy, with random numbers derived
  (splitmix64) from the seed, the call count, the refinement round and the agent index.
* **Shared buffers.** The closed list, node pool and heap are now per thread; the node pool grows on
  demand. The shared pool of the original had no bounds check (one search used up to 4,639 of the 10,000
  preallocated nodes on room-64-64-8); the serial path got one too.
* **Table writes between searches** happen only in the commit step.

The solution therefore depends on ``B`` but not on ``T`` or on scheduling. It is not bit-identical to the
original solver.

Checks
------

* With default options, the full solutions of 6 instances equal the original ones.
* For a fixed ``B`` (16 and 64), full solutions on 1, 2 and 4 threads are identical on all three maps.
* ThreadSanitizer reports no data race in 6 configurations (including ``--gg``, ``--lg_collision_sort``,
  ``--lg_k_step_update`` and two refinement rounds).
* ``ctest`` passes 6 of 6 tests.
* In all 195 benchmark runs, sum of costs and makespan are identical across thread counts for each map,
  scenario and batch size.

The benchmark
-------------

.. code-block:: bash

   python3 scripts/bench_lg_parallel.py --maps maze-128-128-10 room-64-64-8 random-64-64-10 \
       --scens 1 2 3 4 5 --threads 1 2 4 8 --batches 16 64 256

The script (added by the patch) runs the original solver once per map and scenario (``T = B = 1``), then
every ``T × B`` combination, and appends one row per solve to the CSV.

.. list-table::
   :header-rows: 1
   :widths: 28 72

   * - Script option
     - Default
   * - ``--bin``, ``--assets``
     - ``build/main``, ``assets``
   * - ``--maps``, ``--scens``
     - required; ``1``
   * - ``--agents``, ``--window``, ``--refine``
     - 1000, 20, 1
   * - ``--threads``, ``--batches``, ``--min_parallel``
     - ``1 2 4``; ``16 64 256``; 16
   * - ``--time_limit``, ``--seed``, ``--reps``
     - 60 s, 0, 1
   * - ``--out``
     - ``bench_lg_parallel.csv``

Columns of ``bench_lg_parallel.csv``: ``map, scen, agents, threads, batch, rep, solved, comp_time_ms,
makespan, sum_of_costs, soc_lb, lg_construct_ms, pibt_ms, other_ms, lg_astar_ms, astar_cpu_ms,
lg_table_update_ms, batches, batches_parallel``. ``astar_cpu_ms`` adds up the search time of all threads;
``lg_astar_ms`` is wall-clock time.

Our run used an Apple-silicon Mac (macOS 15, AppleClang 17.0.0, CMake 4.3, ``-O3``), one run per
configuration; 195 solves, all solved, 9.8 minutes of solver time in total. The chip model and core count
were not recorded. The numbers (time split, speedups, cost of batching) are on the `project page
<../../#part1>`_.
