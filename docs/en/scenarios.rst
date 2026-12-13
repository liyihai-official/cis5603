Scenarios and porting
=====================

``sc2_pathing/port_data/`` is the contract between the Python reference and any other implementation.
``export_scenarios.py`` writes it from the recordings; a port reads the same input, writes trajectories in
the same layout, and is accepted by the tools below. The C++ simulator reads nothing else.

Files
-----

``constants.json``
   Every rule constant of ``sim/world.py`` (``world``) and the unit table (``units``: radius, speed in
   cells per game second, ``allied_pp``, ``unarmed``).

``scenarios/<name>.json``
   One scenario. The 242 files cover 39 categories; 148 run on the flat map ``Flat64`` and 94 on seven
   ladder maps.

``maps/<map>.txt`` (not in the repository)
   The walkable grid of a ladder map: first line ``width height``, then one line per ``y`` from 0 upward,
   ``1`` = walkable. Made from a local game install (:doc:`verification`).

Scenario fields
---------------

.. list-table::
   :header-rows: 1
   :widths: 18 82

   * - Field
     - Meaning
   * - ``name``
     - Scenario name; the prefix is its category (``duel``, ``squeeze``, ``form``, ``trip``, ``count`` …).
   * - ``map``
     - ``"Flat64"`` (flat, rectangles only) or a ladder map name, which needs ``maps/<map>.txt``.
   * - ``bounds``
     - ``[x0, y0, x1, y1]``; units never leave it.
   * - ``rects``
     - Rectangular obstacles ``[x0, y0, x1, y1]`` (pylons and other buildings; on ladder maps they are
       also stamped into the walkable grid).
   * - ``start_loop``, ``end_loop``
     - Simulate from ``start_loop`` (the first ``step`` produces ``start_loop + 1``) to ``end_loop``.
   * - ``units``
     - ``[{id, tag, type, radius, speed, allied_pp, unarmed, owner, x, y}]``, sorted by ``id``; ``speed``
       in cells per game second (16 loops).
   * - ``commands``
     - ``[{loop, kind: "move" | "hold", ids, target: [x, y] | null}]`` in the order they were issued; a
       command is applied before the ``step`` of its ``loop``.
   * - ``reference``
     - The Python output CSV of this scenario (relative to ``sc2_pathing/``).
   * - ``truth``
     - The in-game recording (relative to ``sc2_pathing/``; not in the repository).

Output of a port
----------------

CSV with at least ``loop, tag, x, y``, one row per unit after every ``step``, at
``<out>/<data_groups|data_enemy>/<scenario>_traj.csv`` — the layout of the Python ``data_sim/``. The C++
simulator writes coordinates with ``%.17g`` so that every double reads back exactly.

Acceptance tools
----------------

.. list-table::
   :header-rows: 1
   :widths: 34 66

   * - Command
     - Checks
   * - ``check_port.py <out> [--map M] [--same 1e-4] [--tol 0.02] [-v]``
     - Missing rows; the largest and mean difference from the Python reference (``≤ --same`` counts as the
       same); the error against the game per category, which must not be worse than Python's by more
       than ``--tol`` cells. Exit code 1 on missing rows or a worse category. *Needs the recordings.*
   * - ``sim_cpp/tools/compare_exact.py <out> [--map M] [--only S]``
     - Re-runs each scenario in Python at full precision and compares every coordinate for exact equality.
       *Needs the recordings.*
   * - ``sim_cpp/tools/compare_bench.py <dump>``
     - Exact comparison on the benchmark points (up to 3,200 units), from ``sim_cpp bench --dump``.
   * - ``sim_cpp/tools/check_hashes.py <out> <manifest>``
     - Byte-for-byte comparison with a SHA-256 manifest from ``sim_cpp/portable/reference/``; skips files
       that are not present. *Needs nothing but the repository.*
   * - ``sim_cpp/tools/ensemble_compare.py --a DIRS --b DIRS``
     - Accuracy of two model variants as ensembles (one plain run plus ``--jitter`` runs each), per category,
       with Welch's *t*.

Reverse test: ``check_port.py`` run on the output of a deliberately worse simulator (re-planning every 32
loops instead of 8) flags 11 worse categories, so the tolerance does catch real regressions. For crowds of
48 units the noise of a one-step perturbation is about 0.04 cells, so the fixed 0.02 tolerance is on the
strict side there (:doc:`fixed-point`).

Exporting again
---------------

.. code-block:: powershell

   py -3.12 sc2_pathing\export_scenarios.py

Re-exporting needs the recordings in ``data_groups/`` and ``data_enemy/`` and, for ladder maps, the
exported map data in ``data_maps/``.
