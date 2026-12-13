Python API
==========

从 ``sc2_pathing/sim/`` 的源码生成，说明文字就是代码里的 docstring。同样的模块在 :doc:`simulator` 里有概述。

一个最小的例子，在 ``sc2_pathing/`` 目录下运行：

.. code-block:: python

   from sim.units import TYPES
   from sim.world import Unit, World

   lings = [Unit(i, str(i), TYPES["ZERGLING"], 1, 20.0 + (i % 6), 30.0 + i // 6) for i in range(24)]
   w = World(lings, rects=[(40.0, 28.0, 42.0, 36.0)], bounds=(0.0, 0.0, 80.0, 64.0))
   w.move(w.units, (60.0, 32.0))      # 一条群体指令：和游戏一样，自动判断保持阵型还是汇聚
   for _ in range(200):
       w.step()                       # 一个游戏 loop（1/16 游戏秒）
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
