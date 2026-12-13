Python 参照模拟器
=================

``sc2_pathing/sim/`` 把测到的移动规则复现成一个确定性的模拟器。它是所有移植版对照的参照，并且和交互沙盒共用，
改一条规则，两边一起变。

模块
----

.. list-table::
   :header-rows: 1
   :widths: 22 78

   * - 模块
     - 内容
   * - ``units.py``
     - 单位表：实测的半径和速度、从游戏数据读出的 ``AlliedPushPriority``，以及有没有武器。
   * - ``pathing.py``
     - 平地：按单位半径膨胀的轴对齐矩形障碍上建可见图，在上面跑 A*。障碍都是矩形（建筑）时是精确最短路。
   * - ``navmesh.py``
     - 真实地形：可走网格 → 边界环 → 1:1 台阶改成 45° 斜线 → 精确整数谓词（坐标 × 2\ :sup:`16`）的保形约束
       Delaunay 三角剖分 → Jump and Walk 点定位 → 以边中点为代价的三角形 A* → 按单位半径收缩的漏斗。
       还有走廊式重算（``repath``）。
   * - ``terrain.py``
     - 把导航网格包装成和 ``pathing.py`` 相同的接口，把单位推出地形边界，放建筑后重建网格。
   * - ``world.py``
     - 单位、规则常数和每个 loop 的更新。
   * - ``scenario.py``
     - 在指令下达的 loop 重建一次采集到的实验，下同样的指令，按和录像相同的 CSV 布局输出。

从源码生成的 API 见 :doc:`api`。

一个 loop 里的规则
------------------

所有规则都来自实测（:doc:`measurement`）。``World.step`` 里依次是：

1. **移动。**\ 单位沿路点满速前进（游戏里加速度可以忽略），每 ``REPLAN_EVERY`` = 8 个 loop 重新寻路。真实地形上，
   如果单位还在上次 A* 的三角形走廊里，只重跑漏斗（``CORRIDOR_REUSE``）。
2. **碰撞**，对候选碰撞对按固定的 ``(i, j)`` 顺序做 ``RELAX_ITERS`` + ``HARD_ITERS`` 轮：

   * 两个方向不同的移动单位侧滑避让，位移按速度平方的比例分担；
   * 两个同向的移动单位沿连心线分开，后面的多承担一些；
   * 移动单位把闲置的友军推开，每个 loop 最多推开友军自身的速度那么多，剩下的由移动方承担；
   * 坚守的单位只给 ``AlliedPushPriority`` 严格更高的单位让路；
   * 敌军从不让路；被闲置敌军挡住 ``ENEMY_WAIT`` = 130 个 loop 的单位停下；
   * 接触容差：对推不动的单位和地形墙，允许 1/16 格的重叠。
3. **到达。**\ 汇聚到同一点的单位，碰到同一指令里已到达的单位、且离终点不超过 ``1.2 · r · √N + r`` 时停下。
4. **放弃。**\ 连续 ``GIVE_UP_LOOPS`` = 260 个 loop 没有进展就放弃。
5. **归位。**\ 被推开超过 1.1 格的闲置单位自己走回原位；更小的位移保留。
6. **阵型。**\ 目标在整组包围盒之外、且包围盒（含半径）不超过 ``FORMATION_MAX_SIDE`` = 6 格时，群体指令保持阵型；
   否则汇聚。
7. **看路。**\ 路线上 ``LOOKAHEAD`` = 2.5 格内有推不动的单位，就从它旁边绕过去；被堵住 ``DETOUR_FLIP`` 个 loop
   后换另一侧。
8. **锁定与走开。**\ 站定 ``FLEE_DELAY`` = 10 个 loop 的单位锁定 6 格内最近的敌军；被锁定的、没有武器的闲置单位
   正背向走开 5 格。

**确定性。**\ 单位按 id 顺序处理，模拟器只用 +、−、×、÷ 和开方，这些运算 IEEE 754 保证正确舍入。刻意不用
``math.dist`` 和 ``x ** 2``：前者是 CPython 特有的补偿求和算法，后者调用 C 库的 ``pow``，Windows 上它不总等于
``x * x``。所以两个独立进程的结果逐位相同，C++ 移植版也能做到。全部常数导出在 ``port_data/constants.json``
（:doc:`scenarios`）。

交互沙盒
--------

.. code-block:: powershell

   py -3.12 -m pip install pygame==2.6.1
   py -3.12 sc2_pathing\sandbox.py
   py -3.12 sc2_pathing\sandbox.py --map ThunderbirdLE      # 需要导出的地图数据

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - 操作
     - 作用
   * - 左键拖动 / 单击 / 双击
     - 选单位（框选 / 一个 / 同类型全部；Shift 追加）
   * - 右键、``H``、``S``
     - 移动（自动判断保持阵型还是汇聚）、坚守、停止
   * - ``Tab``
     - 切换操控的阵营（蓝 / 红），测敌我推挤
   * - ``1``–``9``、``Q``、``W``、``E``
     - 选单位类型；放单位（Shift：3 × 3）；放水晶塔（右键删除）；删除
   * - ``空格``、``.``、``+`` / ``-``
     - 暂停、单步、调速（基准是 Faster，每秒 22.4 个 loop）
   * - ``P``、``R``、``G``、``M``
     - 显示路径、状态圈、网格、导航网格
   * - ``F5``–``F8``、``F9``
     - 预设（空地、2 格和 4 格缺口、坚守方阵）；在平地和天梯图之间切换

和游戏比较
----------

.. code-block:: powershell

   py -3.12 sc2_pathing\sim_compare.py                    # 全部已采集场景（种子 11）→ sim_report.md
   py -3.12 sc2_pathing\sim_compare.py --plot hold_push   # 只跑名字含关键字的场景，并画叠加图
   py -3.12 sc2_pathing\sim_determinism.py                # 两个进程，逐位比对
   py -3.12 sc2_pathing\perturb_noise.py count:n48,eidle --seeds 5

这些需要录像，不在仓库里；它们的结果是 :src:`sc2_pathing/sim_report.md`。指标是模拟器和游戏之间每个 loop 的平均
位置误差（格），按场景和类别汇总。\ *噪声底*\ 是只换随机种子的两次游戏之间的同一指标；``perturb_noise.py`` 测每个
起点挪动一个 1/4096 格点时类别误差的变化，这是判断另一个舍入方式不同的实现“没有变差”的标尺。

性能基准和四项优化
------------------

.. code-block:: powershell

   py -3.12 sc2_pathing\bench.py                         # 平地 100–3,200 个单位，Thunderbird 48–800 个
   py -3.12 sc2_pathing\bench.py --quick --only flat_move flat_cross flat_idle flat_mixed
   py -3.12 sc2_pathing\bench.py --compare sc2_pathing\bench_results\bench_20261124_122835_python-baseline.json

场景：``flat_move``\ （一个方阵汇聚）、``flat_cross``\ （两队迎面对穿）、``flat_idle``\ （只有碰撞）、``flat_mixed``
（3/4 闲置、1/4 从旁边走过）、``map_trip``\ （Thunderbird，需要地图数据）。选项：``--quick``、``--only``、
``--reps``\ （默认 3，取中位数）、``--label``、``--compare``。

在保持原有配对顺序的空间网格之上，又做了四项优化，每项由一个常数开关，除注明的以外都确认了 242 个场景的输出
逐字节不变：

.. list-table::
   :header-rows: 1
   :widths: 34 66

   * - 优化
     - 效果（新旧交替 A/B）
   * - 地形墙缓存
     - 真实地图快 1.16–1.22 倍
   * - 走廊式重算（``CORRIDOR_REUSE``）
     - Thunderbird 上快 1.45–1.73 倍；242 个场景里 238 个逐位不变，变了的 4 个是 24 只单位的长距离移动，
       类别误差从 1.67 变成 1.64 格——这一项改变了行为
   * - 候选碰撞对跨轮共用（``SHARE_PAIRS``）
     - 快 1.17–1.76 倍
   * - 闲置单位休眠、跨 loop 复用、推出记忆化
     - 快 1.33–2.28 倍（纯闲置最多）

历次结果在 :tree:`sc2_pathing/bench_results`。
