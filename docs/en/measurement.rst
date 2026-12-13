Measuring StarCraft II
======================

StarCraft II is closed source, so everything we know about its unit movement comes from controlled
experiments through its API. The scripts in ``sc2_pathing/`` spawn units with debug commands, issue
orders, and record every unit's position at every game loop.

.. important::

   These scripts need Windows, a local StarCraft II install and Blizzard's official map packs. Their
   outputs (raw recordings, exported map data) are **not** in the repository; see :doc:`layout`.

Setup
-----

* StarCraft II in ``C:\Program Files (x86)\StarCraft II``; the API finds it through
  ``Documents\StarCraft II\ExecuteInfo.txt``. We used build Base98745 (game data 5.0.17).
* Maps: Blizzard's Melee pack in ``StarCraft II\Maps\Melee\`` (Flat32–128, Empty128, Simple64–128) and
  the Ladder2019Season3 pack in ``StarCraft II\Maps\Ladder2019Season3\``.
* A virtual environment with ``burnysc2==7.3.0`` (``requirements.txt``). The commands below use
  ``.venv\Scripts\python.exe`` for scripts that talk to the game and ``py -3.12`` for analysis.

Two details matter for every experiment:

* **Group orders.** burnysc2's ``unit.move()`` splits a group order into one command per unit. The
  scripts build one raw ``ActionRawUnitCommand`` carrying all unit tags instead, which is what a box
  selection and a right click send.
* **Seeds.** Each game has its own random seed. With ``--seed`` fixed, two runs give line-for-line
  identical trajectories; without it, the same input gives different results. Most scenarios were run
  with seeds 11, 12 and 13.

Collection scripts
------------------

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Script
     - What it records
   * - ``collect.py``
     - First experiments: one group on Flat64, ``--mode group`` (one command) or ``individual``;
       ``--list`` shows the scenarios.
   * - ``collect_groups.py``
     - Several groups with move / hold / no order; walls with 2- or 4-cell gaps. Special modes:
       ``--duel A B --offset 0.3`` (head-on pairs), ``--squeeze UNIT [--holder ...]`` (squeezing past
       holding units), ``--formation COLS ROWS SPACING`` (formation threshold), ``--trip MAP X0 Y0 X1 Y1``
       (long trips on ladder maps), ``--mixed``, ``--choke``. Always pass ``--seed``.
   * - ``collect_enemy.py``
     - Allies vs. enemies with two bots in one process (the built-in AI interferes); unarmed units
       (unburrowed widow mines, high templars) so that nobody fights.
   * - ``run_trips.py``
     - Picks three long routes per ladder map and collects them; ``--types --mixed --chokes`` and
       ``--counts`` (1–48 zerglings × seeds 11/12/13) for the larger matrices.
   * - ``export_map.py --all``
     - Exports the walkable grid, neutral units and the game's own path queries (``query_pathing``) of the
       7 ladder maps.
   * - ``sc2_perf.py``, ``sc2_perf_air.py``, ``sc2_perf_battle.py``, ``sc2_perf_path.py``
     - Time per game loop in the game itself (non-real-time mode, 8 or 16 loops per request): moving
       zerglings, carrier fleets, mixed armies fighting, large groups pathing on a ladder map.
   * - ``sc2_block_test.py --n 200``
     - Blocks a route with a building and records when each unit turns (``--no-block`` is the control).
   * - ``sc2_raw_coords.py``
     - Unrounded raw coordinates, to test whether positions are fixed point.

Examples:

.. code-block:: powershell

   .\.venv\Scripts\python.exe sc2_pathing\collect_groups.py --duel ZERGLING MARINE --offset 0.3 --seed 11
   .\.venv\Scripts\python.exe sc2_pathing\collect_groups.py --trip ThunderbirdLE 29.5 53.5 90.5 99.5 --seed 11
   .\.venv\Scripts\python.exe sc2_pathing\sc2_perf_battle.py --n 400

Analysis scripts
----------------

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Script
     - Purpose
   * - ``analyze_push.py``, ``summarize_push.py``
     - One pushing experiment with its trajectory plot; summary across seeds and a determinism check.
   * - ``fit_avoidance.py``
     - Fits how two moving units share an avoidance (speed-squared rule, exponent 2.27).
   * - ``analyze_formation.py``, ``formation_error.py``
     - Formation-keeping coefficient and the 6.0-cell bounding-box threshold.
   * - ``summarize_squeeze.py``
     - Which unit types squeeze past holding units, by radius.
   * - ``analyze_enemy.py``
     - Enemy (``e*``) and ally (``a*``) scenarios side by side; the lock-on-and-flee rule.
   * - ``count_noise.py``
     - The game's seed-to-seed noise per crowd size, split into centroid and formation parts.
   * - ``analyze_block.py``, ``analyze_path_perf.py``
     - Re-routing after a map change; periodic bursts of pathfinding work.
   * - ``coord_precision.py --raw``
     - Whether coordinates, displacements and facings are multiples of 1/2\ :sup:`k`.
   * - ``navmesh_check.py --all``
     - Builds our navigation mesh for each ladder map and compares path lengths with ``query_pathing``.
   * - ``astar_cost_experiment.py``
     - Compares three edge-cost models for triangle A*.
   * - ``find_chokes.py``
     - Finds ramps and narrow passages for the chokepoint experiments.
   * - ``summarize_perf.py``
     - Summarizes ``data_perf/``, the in-game timings that are in the repository.

Recording format
----------------

Each experiment writes, in ``data/``, ``data_groups/`` or ``data_enemy/`` (not in the repository):

``<name>_traj.csv``
   ``loop, tag, type, x, y, facing, radius, is_idle`` — one row per unit per loop from spawning on
   (``collect_groups.py`` adds ``group``, ``collect_enemy.py`` adds ``owner``).
``<name>_meta.json``
   The loop of the order, targets, start positions, building positions, ``query_pathing`` distances and
   map information.

What was found
--------------

The rules that came out of these experiments — speed-squared avoidance, push priorities, the 1/16-cell
contact overlap, the formation threshold, the lock-on rule, fixed-point positions — and the places where
they correct the second-hand video summary we started from are described on the `project page
<../../#step2>`_ and in the module docstring of ``sim/world.py`` (:doc:`api`).
