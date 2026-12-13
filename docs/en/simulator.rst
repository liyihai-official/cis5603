The Python reference simulator
==============================

``sc2_pathing/sim/`` rebuilds the measured movement rules as a deterministic simulator. It is the
reference that every port is compared with, and it is shared with the interactive sandbox, so a change to a
rule shows up in both.

Modules
-------

.. list-table::
   :header-rows: 1
   :widths: 22 78

   * - Module
     - Contents
   * - ``units.py``
     - Unit table: measured radius and speed, ``AlliedPushPriority`` read from the game data, and whether
       the unit is unarmed.
   * - ``pathing.py``
     - Flat maps: a visibility graph over axis-aligned rectangles inflated by the unit radius, and A* on it.
       Exact shortest paths when obstacles are rectangles (buildings).
   * - ``navmesh.py``
     - Real terrain: walkable grid → boundary loops → 1:1 stairs turned into 45° edges → conforming
       constrained Delaunay triangulation with exact integer predicates (coordinates × 2\ :sup:`16`) →
       jump-and-walk point location → triangle A* with edge-midpoint costs → a funnel shrunk by the unit
       radius. Also corridor re-planning (``repath``).
   * - ``terrain.py``
     - Wraps the mesh behind the same interface as ``pathing.py``, pushes units out of terrain edges, and
       rebuilds the mesh when buildings are placed.
   * - ``world.py``
     - Units, rule constants and the per-loop update.
   * - ``scenario.py``
     - Rebuilds a recorded experiment at the loop of its order, issues the same orders, and writes the
       same CSV layout as the recordings.

The API generated from the source is in :doc:`api` (docstrings in Chinese).

The rules in one loop
---------------------

All rules come from measurements (:doc:`measurement`). In ``World.step``:

1. **Move.** Units follow their waypoints at full speed (acceleration is negligible in the game) and
   re-plan every ``REPLAN_EVERY`` = 8 loops. On real terrain, a unit still inside the triangle corridor of
   its last A* re-runs only the funnel (``CORRIDOR_REUSE``).
2. **Collide**, in ``RELAX_ITERS`` + ``HARD_ITERS`` rounds over candidate pairs in a fixed ``(i, j)``
   order:

   * two moving units with different directions slide sideways, sharing the displacement in proportion
     to their squared speeds;
   * two moving units with the same direction separate along the line of centres, the rear one more;
   * a moving unit pushes an idle ally out of the way, at most the ally's own speed per loop; the mover
     takes the rest;
   * a holding unit yields only to a strictly higher ``AlliedPushPriority``;
   * enemies never yield; a unit blocked by an idle enemy for ``ENEMY_WAIT`` = 130 loops stops;
   * contact tolerances: 1/16 cell against units that cannot be pushed and against terrain walls.
3. **Arrive.** Units converging on one point stop when they touch an arrived unit of the same order within
   ``1.2 · r · √N + r`` of the goal.
4. **Give up** after ``GIVE_UP_LOOPS`` = 260 loops without progress.
5. **Return.** A pushed idle unit walks back when it was displaced more than 1.1 cells; smaller
   displacements are kept.
6. **Formation.** A group order keeps its formation if the target is outside the group's bounding box and
   the box, radii included, is at most ``FORMATION_MAX_SIDE`` = 6 cells; otherwise the group converges.
7. **Look ahead.** A unit steers around units that cannot be pushed within ``LOOKAHEAD`` = 2.5 cells on its
   route, and switches side after being blocked for ``DETOUR_FLIP`` loops.
8. **Lock on and flee.** A unit that has stood still for ``FLEE_DELAY`` = 10 loops locks onto the nearest
   enemy within 6 cells; a locked, unarmed, idle unit walks 5 cells straight away.

**Determinism.** Units are processed in id order, and the simulator uses only +, −, ×, ÷ and √, which
IEEE 754 rounds correctly. ``math.dist`` and ``x ** 2`` are avoided on purpose: the first is a compensated
algorithm specific to CPython, the second calls the C library's ``pow``, which on Windows is not always
equal to ``x * x``. Two independent processes therefore give bit-identical results, and so does the C++
port. All constants are exported to ``port_data/constants.json`` (:doc:`scenarios`).

Interactive sandbox
-------------------

.. code-block:: powershell

   py -3.12 -m pip install pygame==2.6.1
   py -3.12 sc2_pathing\sandbox.py
   py -3.12 sc2_pathing\sandbox.py --map ThunderbirdLE      # needs exported map data

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Input
     - Action
   * - left drag / click / double-click
     - select units (box / one / all of a type; Shift adds)
   * - right click, ``H``, ``S``
     - move (keeps formation or converges automatically), hold, stop
   * - ``Tab``
     - switch the controlled player (blue / red), to test pushing between enemies
   * - ``1``–``9``, ``Q``, ``W``, ``E``
     - choose a unit type; place a unit (Shift: 3 × 3); place a pylon (right click removes); delete
   * - ``Space``, ``.``, ``+`` / ``-``
     - pause, single step, speed (base: Faster, 22.4 loops per second)
   * - ``P``, ``R``, ``G``, ``M``
     - show paths, state rings, grid, navigation mesh
   * - ``F5``–``F8``, ``F9``
     - presets (open field, 2- and 4-cell gaps, a holding block); cycle flat and ladder maps

Comparing with the game
-----------------------

.. code-block:: powershell

   py -3.12 sc2_pathing\sim_compare.py                    # all recorded scenarios (seed 11) → sim_report.md
   py -3.12 sc2_pathing\sim_compare.py --plot hold_push   # only names containing the keyword, with overlays
   py -3.12 sc2_pathing\sim_determinism.py                # two processes, bit-for-bit
   py -3.12 sc2_pathing\perturb_noise.py count:n48,eidle --seeds 5

These need the recordings, which are not in the repository; their result is :src:`sc2_pathing/sim_report.md`.
The metric is the mean per-loop position error in cells between simulator and game, per scenario and per
category. The *noise floor* is the same metric between two game runs that differ only in the seed;
``perturb_noise.py`` measures how much a category moves when every start position is shifted by one
1/4096 step, which is the yardstick for "no worse" when another implementation rounds differently.

Benchmarks and the four optimizations
-------------------------------------

.. code-block:: powershell

   py -3.12 sc2_pathing\bench.py                         # flat 100–3,200 units, Thunderbird 48–800
   py -3.12 sc2_pathing\bench.py --quick --only flat_move flat_cross flat_idle flat_mixed
   py -3.12 sc2_pathing\bench.py --compare sc2_pathing\bench_results\bench_20261124_122835_python-baseline.json

Cases: ``flat_move`` (one block converging), ``flat_cross`` (two halves crossing head-on), ``flat_idle``
(collision only), ``flat_mixed`` (¾ idle, ¼ walking past), ``map_trip`` (Thunderbird, needs map data).
Options: ``--quick``, ``--only``, ``--reps`` (default 3, median), ``--label``, ``--compare``.

On top of a spatial grid that keeps the original pair order, four optimizations were added, each switched
by a constant and checked to leave the output byte-identical on all 242 scenarios unless noted:

.. list-table::
   :header-rows: 1
   :widths: 34 66

   * - Optimization
     - Effect (interleaved A/B)
   * - Terrain wall cache
     - 1.16–1.22× on real maps
   * - Corridor reuse (``CORRIDOR_REUSE``)
     - 1.45–1.73× on Thunderbird; 238 of 242 scenarios bit-identical, the 4 others are 24-unit trips whose
       category error went from 1.67 to 1.64 cells — this one changes behaviour
   * - Candidate pairs shared across rounds (``SHARE_PAIRS``)
     - 1.17–1.76×
   * - Sleeping idle units, reuse across loops, memoized push-out
     - 1.33–2.28× (most for idle crowds)

Results of the successive runs are in :tree:`sc2_pathing/bench_results`.
