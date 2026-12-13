Python API
==========

Generated from the source of ``sc2_pathing/sim/``. The docstrings and comments in the code are written in
Chinese; :doc:`simulator` describes the same modules in English.

A minimal run, from ``sc2_pathing/``:

.. code-block:: python

   from sim.units import TYPES
   from sim.world import Unit, World

   lings = [Unit(i, str(i), TYPES["ZERGLING"], 1, 20.0 + (i % 6), 30.0 + i // 6) for i in range(24)]
   w = World(lings, rects=[(40.0, 28.0, 42.0, 36.0)], bounds=(0.0, 0.0, 80.0, 64.0))
   w.move(w.units, (60.0, 32.0))      # one group order: formation kept or converge, as in the game
   for _ in range(200):
       w.step()                       # one game loop (1/16 game second)
   print([(round(u.x, 3), round(u.y, 3)) for u in w.units[:3]])

``sim.world``
-------------

.. automodule:: sim.world
   :members: Unit, World
   :undoc-members:

``sim.units``
-------------

.. automodule:: sim.units
   :members:
   :undoc-members:

``sim.pathing``
---------------

.. automodule:: sim.pathing
   :members:
   :undoc-members:

``sim.navmesh``
---------------

.. automodule:: sim.navmesh
   :members:
   :undoc-members:

``sim.terrain``
---------------

.. automodule:: sim.terrain
   :members:
   :undoc-members:

``sim.scenario``
----------------

.. automodule:: sim.scenario
   :members:
   :undoc-members:
