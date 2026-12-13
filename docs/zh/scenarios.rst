场景与移植
==========

``sc2_pathing/port_data/`` 是 Python 参照版和任何其他实现之间的约定。``export_scenarios.py`` 从录像生成它；移植版
读同样的输入，按同样的布局写出轨迹，再用下面的工具验收。C++ 模拟器除此之外什么都不读。

文件
----

``constants.json``
   ``sim/world.py`` 里的全部规则常数（``world``）和单位表（``units``：半径、速度（格/游戏秒）、``allied_pp``、
   ``unarmed``）。

``scenarios/<名字>.json``
   一个场景。242 个文件分属 39 个类别；148 个在平地 ``Flat64`` 上，94 个在 7 张天梯图上。

``maps/<地图>.txt``\ （不在仓库里）
   天梯图的可走网格：第一行 ``宽 高``，之后每行一个 ``y``\ （从 0 开始，自下而上），``1`` 表示可走。从本地游戏
   生成（:doc:`verification`）。

场景字段
--------

.. list-table::
   :header-rows: 1
   :widths: 18 82

   * - 字段
     - 含义
   * - ``name``
     - 场景名；前缀就是类别（``duel``、``squeeze``、``form``、``trip``、``count`` ……）。
   * - ``map``
     - ``"Flat64"``\ （平地，只有矩形障碍）或天梯图名，后者需要 ``maps/<地图>.txt``。
   * - ``bounds``
     - ``[x0, y0, x1, y1]``，单位不能出这个范围。
   * - ``rects``
     - 矩形障碍 ``[x0, y0, x1, y1]``\ （水晶塔等建筑；真实地图上也要盖进可走网格）。
   * - ``start_loop``、``end_loop``
     - 从 ``start_loop`` 开始模拟（第一次 ``step`` 之后是 ``start_loop + 1``），到 ``end_loop`` 为止。
   * - ``units``
     - ``[{id, tag, type, radius, speed, allied_pp, unarmed, owner, x, y}]``，按 ``id`` 排序；``speed`` 的单位是
       格/游戏秒（16 个 loop）。
   * - ``commands``
     - ``[{loop, kind: "move" | "hold", ids, target: [x, y] | null}]``，按下达顺序；一条指令在它的 ``loop`` 的
       ``step`` 之前生效。
   * - ``reference``
     - 这个场景的 Python 输出 CSV（相对 ``sc2_pathing/``）。
   * - ``truth``
     - 游戏实测录像（相对 ``sc2_pathing/``；不在仓库里）。

移植版的输出
------------

CSV，至少有 ``loop, tag, x, y`` 四列，每次 ``step`` 之后每个单位一行，放在
``<输出目录>/<data_groups|data_enemy>/<场景>_traj.csv``——和 Python 版 ``data_sim/`` 的布局相同。C++ 模拟器用
``%.17g`` 写坐标，每个 double 都能原样读回。

验收工具
--------

.. list-table::
   :header-rows: 1
   :widths: 34 66

   * - 命令
     - 检查什么
   * - ``check_port.py <输出> [--map M] [--same 1e-4] [--tol 0.02] [-v]``
     - 有没有缺行；和 Python 参照版的最大差和平均差（``≤ --same`` 算一致）；按类别和游戏比的误差，比 Python 版
       差超过 ``--tol`` 格算变差。有缺行或变差时退出码为 1。\ *需要录像。*
   * - ``sim_cpp/tools/compare_exact.py <输出> [--map M] [--only S]``
     - 在 Python 里以完整精度重跑每个场景，逐个坐标比较是否完全相等。\ *需要录像。*
   * - ``sim_cpp/tools/compare_bench.py <dump 目录>``
     - 在基准点上做精确比对（最多 3,200 个单位），输入来自 ``sim_cpp bench --dump``。
   * - ``sim_cpp/tools/check_hashes.py <输出> <清单>``
     - 和 ``sim_cpp/portable/reference/`` 里的 SHA-256 清单逐字节比较；不存在的文件跳过。\ *只需要本仓库。*
   * - ``sim_cpp/tools/ensemble_compare.py --a 目录... --b 目录...``
     - 按类别比较两个模型变体的准确度（每个变体原样一次加若干次 ``--jitter``），给出 Welch *t*。

反向测试：把 ``check_port.py`` 用在一个故意变差的模拟器输出上（每 32 个 loop 而不是 8 个 loop 重新寻路），它能
抓出 11 个变差的类别，说明容差确实能发现真正的退化。对 48 个单位的群体，一个格点扰动带来的噪声约 0.04 格，所以
固定 0.02 的容差在那里偏严（:doc:`fixed-point`）。

重新导出
--------

.. code-block:: powershell

   py -3.12 sc2_pathing\export_scenarios.py

重新导出需要 ``data_groups/`` 和 ``data_enemy/`` 里的录像，天梯图还需要 ``data_maps/`` 里导出的地图数据。
