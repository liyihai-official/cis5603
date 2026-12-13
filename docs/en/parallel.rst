Deterministic parallelism
=========================

The goal: more threads, and for the same input the same bytes regardless of the thread count — the
requirement of lockstep. Parallelism exists only in the fixed-point version.

.. code-block:: powershell

   sim_cpp\build\sim_cpp.exe run sc2_pathing\port_data\scenarios --out out_par --fixed --colored --threads 16 --par-min 0
   sim_cpp\build\sim_cpp.exe bench --fixed --colored --scale --threads 1 2 4 8 16 --reps 5 --label scale-colored
   sim_cpp\build\sim_cpp.exe bench --fixed --colored --scale --sizes 51200 --threads 1 8 16 --profile

At start-up the program sets ``OMP_WAIT_POLICY`` unless you set it yourself: ``PASSIVE`` for the global
order (a long serial collision phase in every round; spinning workers would steal the main thread's
physical core), ``ACTIVE`` with ``--colored`` (almost everything is parallel and there are hundreds of
synchronization points per loop). With MSVC's OpenMP on 16 threads, opening a parallel region costs about
22 µs when threads sleep and 2.7 µs when they spin (``tools/omp_overhead.cpp``).

Which phases stay bit-identical
-------------------------------

.. list-table::
   :header-rows: 1
   :widths: 16 30 38 16

   * - Phase
     - Dependency
     - Parallel method
     - Same as serial?
   * - Move
     - Look-ahead sees idle units, and in the serial order also units of lower id that arrived in this loop
     - Speculate (look only at units idle at the start of the loop), record each look-ahead step, then
       check in id order; a unit whose result could change is restored and recomputed serially
     - yes (no recomputation happened in any experiment)
   * - Candidate pairs
     - reads positions only
     - each unit finds its own; compacted by id
     - yes
   * - **Collision resolution**
     - every push affects the following pairs (Gauss–Seidel), 7 rounds
     - global ``(i, j)`` order: serial; or the four-color block order
     - global: yes; colored: independent of the thread count, but different from global
   * - Push-out (terrain, rectangles, bounds)
     - only the unit itself
     - per unit; per-thread wall cache
     - yes
   * - Arrival chain
     - an arrival can make the next unit arrive
     - candidates filtered in parallel; units with a standing neighbour from the start marked in parallel;
       the chain itself serial
     - yes
   * - Give up, return, lock on
     - mostly the unit itself; a fleeing unarmed unit moves others
     - one parallel loop when there are no unarmed units, serial otherwise
     - yes

Why the global order cannot be parallelized exactly
---------------------------------------------------

Layer the pairs by dependency (a wavefront): a pair's layer is one more than the largest layer of earlier
pairs that share a unit with it. Chains of neighbours (``i, i+1``), (``i+1, i+2``), … make the number of
layers grow with the number of units, so there is no parallelism to extract. Keeping the global order and
parallelizing only the other phases gave at most 1.4–1.8×, and no gain beyond 8 threads (Amdahl's law).

The four-color block order
--------------------------

``--colored`` (``FxWorld::assign_blocks`` and ``FxWorld::collide_pass``):

* At the start of each of the 7 rounds, units are binned by their **current** position into square blocks
  of side ``B``, colored by ``(bx mod 2, by mod 2)``. Colors run 0 → 3; blocks of one color run in parallel;
  inside a block, pairs run in ``(i, j)`` order.
* ``B = 2·(2·maxr + 2·BLOCK_MARGIN − PAIR_MARGIN) + 1/4096``, more than twice the largest distance at which
  a candidate pair can interact. Blocks of one color therefore share no unit: there is no data race, and
  the order does not depend on the thread count. For zerglings (radius 0.375) ``B`` is about 7.5 cells.
* Pairs that are not in contact return immediately from ``resolve``, so extra candidates do not change the
  result. Blocks depend only on positions and the largest radius — not on the candidate-pair margin or on
  when the pair table was rebuilt. (A first version binned by the positions at the last rebuild, and its
  result changed with the margin.)
* Blocks are persistent: each round only the units that changed block are moved, by binary insertion,
  which equals a fresh stable sort; about 2.7% of units after the move phase and 0.08% in later rounds.

.. literalinclude:: ../../sim_cpp/src/fx/fxworld.cpp
   :language: cpp
   :start-at: void FxWorld::collide_pass(bool hard) {
   :end-before: // ---------- 每 loop 更新
   :caption: sim_cpp/src/fx/fxworld.cpp — the two collision orders (comments in Chinese)

Accuracy of the new order
-------------------------

The colored order differs from the global order in 88 of 242 scenarios (in the others, all units fall into
one block). Crowded scenarios diverge under a 1/4096 perturbation, so single runs cannot be compared.
Each order was run 11 times — the original start plus 10 ``--jitter`` runs — and category means were
compared with Welch's *t* (``tools/ensemble_compare.py``; full table in
:src:`sim_cpp/validation/ensemble_global_vs_colored.md`):

* all 242 scenarios: global 0.501 ± 0.005, colored 0.501 ± 0.006 cells, *t* = −0.1;
* no category significantly worse (criterion: \|t\| > 3 and a difference of at least 0.01 cells);
  ``count:n16`` significantly better by 0.018.

The reference recordings have at most 48 units, so at thousands of units there is no ground truth; that the
new order does not change large-scale behaviour rests on "unchanged at small scale, same rules".

Validation of determinism
-------------------------

.. list-table::
   :header-rows: 1
   :widths: 60 40

   * - Check
     - Result
   * - Global order, 1 / 4 / 16 threads, 242 scenarios
     - byte-identical, and identical to the fixed-point version before parallelization
   * - Colored order, 1 / 3 / 4 / 16 threads, 242 scenarios
     - byte-identical
   * - Colored order, 50 scaling points (2 cases × 5 sizes × 5 thread counts, 5 repetitions)
     - same state hash for every thread count and repetition
   * - Colored order with candidate margins 1.0 / 1.5 / 2.0
     - identical

Every later speed change (local pair updates, cutting serial parts, the hot-data array) was re-checked the
same way: two orders, several thread counts, 242 scenarios, 16 benchmark points and up to 200 scaling
points. The check caught one bug during development: a short-circuited ``||`` skipped a counter decrement
and changed 220 of 242 colored outputs.

Performance work after the order change
---------------------------------------

All of these only affect speed (state hashes unchanged):

* **Local candidate-pair updates** (``FxWorld::local_pairs``): re-anchor only the units that moved more
  than 0.25 cells from their anchor, and recompute pairs in the 3 × 3 anchor cells around their old and new
  anchors. Up to 1.4× on moving scenarios; weak-scaling efficiency almost unchanged (the wrong guess
  described on the project page).
* **Cutting serial parts**: two-level parallel stable counting sorts (``fxpar::BucketSort``), persistent
  blocks, parallel arrival-chain filtering, a parallel pre-check before the serial id-order check of the
  move phase. The part that does not speed up with threads fell from about 6 ms (42%) to 2.4 ms (20%) at
  51,200 units on 16 threads.
* **Hot-data array** ``FxHot``: the fields used by collision, push-out, pair checks and blocking in exactly
  one 64-byte cache line per unit (Q12 values stored as ``int32`` and widened for arithmetic, with overflow
  checks). One thread became 1.2–1.4× faster at large scale; many threads hardly changed.

Scaling on the test machine
---------------------------

Ryzen 9 8945H (8 cores / 16 threads), Windows 11, MSVC ``/O2 /openmp``, vendor "Silent" power plan, no fixed
clock. On this laptop a pure integer compute loop is 6.06× faster on 16 threads than on one, and sequential
memory bandwidth goes from 36.1 GB/s (1 thread) to 41.7 GB/s (16) (``tools/omp_overhead.cpp scale``). At
51,200 units, 16 threads are 3.98–4.72× faster than the colored order on one thread (66–78% of that
limit) and 3.02–3.32× faster than the best sequential version (global order, one thread). Weak-scaling
efficiency at 16 threads (3,200 units per thread) is 17–19%; at 8 threads and 25,600 units it splits as
29% = 0.60 (growth of the per-unit serial cost) × 0.49 (parallel efficiency).

Measured results are in :tree:`sim_cpp/bench_results`, including the datasets of the project page in
``perf_page_20261125/``.
