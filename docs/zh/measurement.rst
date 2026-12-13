在游戏里测量
============

《星际争霸 II》是闭源的，我们对它单位移动的全部了解都来自通过 API 做的受控实验。``sc2_pathing/`` 里的脚本用调试
指令刷出单位、下指令，并记录每个单位在每个游戏 loop 的位置。

.. important::

   这些脚本需要 Windows、本地安装的《星际争霸 II》和暴雪官方地图包。它们的输出（原始录像、导出的地图数据）
   **不在**\ 仓库里，见 :doc:`layout`。

准备
----

* 游戏装在 ``C:\Program Files (x86)\StarCraft II``；API 通过 ``Documents\StarCraft II\ExecuteInfo.txt`` 找到它。
  我们用的是 Base98745 版本（游戏数据 5.0.17）。
* 地图：暴雪 Melee 地图包放在 ``StarCraft II\Maps\Melee\``\ （Flat32–128、Empty128、Simple64–128），Ladder2019Season3
  地图包放在 ``StarCraft II\Maps\Ladder2019Season3\``。
* 装有 ``burnysc2==7.3.0`` 的虚拟环境（``requirements.txt``）。下面和游戏通信的脚本用 ``.venv\Scripts\python.exe``，
  分析脚本用 ``py -3.12``。

每个实验都要注意两点：

* **群体指令。**\ burnysc2 的 ``unit.move()`` 会把群体指令拆成每个单位一条。脚本改为自己拼一条带全部单位 tag 的
  原始 ``ActionRawUnitCommand``，这正是框选后右键发出的指令。
* **随机种子。**\ 每局游戏有自己的随机种子。固定 ``--seed`` 时两次运行的轨迹逐行相同；不固定的话，同样的输入会
  得到不同结果。大多数场景用种子 11、12、13 各跑一次。

采集脚本
--------

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - 脚本
     - 记录什么
   * - ``collect.py``
     - 最早的实验：Flat64 上的一组单位，``--mode group``\ （一条指令）或 ``individual``；``--list`` 列出场景。
   * - ``collect_groups.py``
     - 多个群组，各自移动 / 坚守 / 不下指令；可以加 2 格或 4 格缺口的墙。特殊模式：``--duel A B --offset 0.3``
       （1v1 迎面）、``--squeeze UNIT [--holder ...]``\ （挤过坚守的单位）、``--formation 列 行 间距``\ （阵型阈值）、
       ``--trip 地图 X0 Y0 X1 Y1``\ （天梯图上的长距离移动）、``--mixed``、``--choke``。一定要加 ``--seed``。
   * - ``collect_enemy.py``
     - 敌我推挤，同一进程里两个 bot（内置 AI 会干扰实验）；用没有攻击的单位（未钻地的寡妇雷、高阶圣堂），免得打起来。
   * - ``run_trips.py``
     - 每张天梯图自动挑 3 条长路线并采集；``--types --mixed --chokes`` 和 ``--counts``\ （1–48 只小狗 × 种子
       11/12/13）用于更大的实验矩阵。
   * - ``export_map.py --all``
     - 导出 7 张天梯图的可走网格、中立单位，以及游戏自己的寻路查询结果（``query_pathing``）。
   * - ``sc2_perf.py``、``sc2_perf_air.py``、``sc2_perf_battle.py``、``sc2_perf_path.py``
     - 游戏本身每个 loop 的耗时（非实时模式，每次请求 8 或 16 个 loop）：移动的小狗、航母大群、混编大军交战、
       天梯图上的大群寻路。
   * - ``sc2_block_test.py --n 200``
     - 用建筑堵住路线，记录每个单位什么时候转向（``--no-block`` 是对照）。
   * - ``sc2_raw_coords.py``
     - 未取整的原始坐标，用来检验坐标是不是定点数。

示例：

.. code-block:: powershell

   .\.venv\Scripts\python.exe sc2_pathing\collect_groups.py --duel ZERGLING MARINE --offset 0.3 --seed 11
   .\.venv\Scripts\python.exe sc2_pathing\collect_groups.py --trip ThunderbirdLE 29.5 53.5 90.5 99.5 --seed 11
   .\.venv\Scripts\python.exe sc2_pathing\sc2_perf_battle.py --n 400

分析脚本
--------

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - 脚本
     - 用途
   * - ``analyze_push.py``、``summarize_push.py``
     - 单次推挤实验和轨迹图；跨种子汇总和确定性检查。
   * - ``fit_avoidance.py``
     - 拟合两个移动单位怎样分担避让（速度平方规则，指数 2.27）。
   * - ``analyze_formation.py``、``formation_error.py``
     - 保形系数和 6.0 格的包围盒阈值。
   * - ``summarize_squeeze.py``
     - 按半径汇总哪些单位能挤过坚守的单位。
   * - ``analyze_enemy.py``
     - 敌军（``e*``）和友军（``a*``）场景并排对比；锁定与走开的规则。
   * - ``count_noise.py``
     - 不同数量下游戏自身换种子的噪声，拆成重心差和队形差。
   * - ``analyze_block.py``、``analyze_path_perf.py``
     - 地图变化后的改道；寻路工作的周期性尖峰。
   * - ``coord_precision.py --raw``
     - 坐标、位移和朝向是不是 1/2\ :sup:`k` 的整数倍。
   * - ``navmesh_check.py --all``
     - 给每张天梯图建我们的导航网格，并和 ``query_pathing`` 比较路径长度。
   * - ``astar_cost_experiment.py``
     - 比较三角形 A* 的三种边代价模型。
   * - ``find_chokes.py``
     - 为窄口实验自动找坡口和窄口。
   * - ``summarize_perf.py``
     - 汇总 ``data_perf/``，也就是仓库里收录的游戏耗时数据。

录像格式
--------

每个实验写到 ``data/``、``data_groups/`` 或 ``data_enemy/``\ （不在仓库里）：

``<名字>_traj.csv``
   ``loop, tag, type, x, y, facing, radius, is_idle``：从刷出开始，每个 loop 每个单位一行
   （``collect_groups.py`` 多一列 ``group``，``collect_enemy.py`` 多一列 ``owner``）。
``<名字>_meta.json``
   指令下达的 loop、目标点、起始位置、建筑位置、``query_pathing`` 距离和地图信息。

测出了什么
----------

这些实验得出的规则——速度平方的避让分配、推挤优先级、接触时 1/16 格的重叠、阵型阈值、锁定规则、定点数坐标——
以及它们在哪些地方修正了我们最初参考的二手视频总结，见\ `项目主页 <../../?lang=zh#step2>`_\ 和
``sim/world.py`` 的模块说明（:doc:`api`）。
