Result files
============

The repository keeps the small result files behind every number on the project page. The page's figures
are drawn from them when the site is built (``web/figures.py``).

Part 1
------

:src:`lg_lacam_parallel/bench_lg_parallel.csv`
   195 solves: 3 maps × 5 scenarios × (original solver + 4 thread counts × 3 batch sizes), 1,000 agents,
   window 20, one run each. Columns in :doc:`part1`. Used for Figure 1 and the time-split table.

Part 2: measured in the game
----------------------------

:tree:`sc2_pathing/data_perf`
   Time per game loop in StarCraft II, one JSON file per experiment and size: ``perf_move_n*`` and
   ``perf_cross_n*`` (zerglings on Flat64), ``air_move_n*`` / ``air_attack_n*`` (carriers),
   ``battle_n*`` (mixed armies on Flat128; Figure 2), ``path_<map>_<group|individual>_n*`` (large groups
   pathing on Thunderbird and Flat128). Each file holds ``rec``, one record per timed request:
   ``loop``, ``phase`` (``idle`` / ``run``), ``ms`` per loop, unit counts and activity measures.
   ``summarize_perf.py`` prints the summaries.

:src:`sc2_pathing/sim_report.md`
   The Python simulator against the game: per-scenario and per-category position errors, and the noise
   floor of the crowd experiments.

Part 2: simulator benchmarks
----------------------------

:tree:`sc2_pathing/bench_results`
   Python benchmarks in order: baseline, wall cache, corridor reuse, shared pairs, sleeping units.

:tree:`sim_cpp/bench_results`
   C++ benchmarks. Each ``bench_<time>_<label>.json`` has ``label``, ``reps``, ``fixed``, ``colored`` and a
   list ``results`` with, per point, ``case``, ``n``, ``threads``, ``ms_per_loop``, ``us_per_unit``,
   ``loops``, ``ms_min``, ``ms_max`` and the final state ``hash``.

:tree:`sim_cpp/bench_results/perf_page_20261125`
   One measurement session with all versions interleaved (two rounds, each point the median of 3 runs),
   aggregated by ``make_datasets.py``: ``ladder.json`` (the version ladder; Figure 4), ``scaling.json`` and
   ``ceiling.json`` (strong scaling and the machine limit; Figure 5), ``stages.json``, ``history.json``.
   The raw data is ``perf_all.json``.

:tree:`sim_cpp/bench_results/realmap_final`
   Real-map runs: 16 armies on Thunderbird (800–12,800 units) and 3,200 units on six other ladder maps,
   with per-phase profiles (``*.txt``) and the aggregated ``realmap.json`` (Figure 3b).

:src:`sim_cpp/validation/ensemble_global_vs_colored.md`
   The ensemble comparison of the two collision orders (:doc:`parallel`).

Conditions
----------

* Part 1: an Apple-silicon Mac, macOS 15, AppleClang 17.0.0, ``-O3``; one run per configuration.
* Part 2: AMD Ryzen 9 8945H (8 cores, 16 threads), 63.3 GB, Windows 11 Pro; MSVC 14.41 ``/O2 /openmp``;
  Python 3.12.4; vendor "Silent" power plan without a fixed clock. Separate sessions drift by 10–20% on
  this laptop, so comparisons between versions are interleaved A/B runs in one time window, and numbers
  from different sessions should not be compared directly.
* StarCraft II build Base98745, non-real-time mode; times include API overhead.
