第一部分：并行局部引导
======================

``lg_lacam_parallel/`` 里是针对 `allegorywrite/lg_lacam <https://github.com/allegorywrite/lg_lacam>`_
提交 ``ca70a63`` 的两个补丁。上游是 T. Arita 和 K. Okumura 的论文 *Local Guidance for Configuration-Based
Multi-Agent Pathfinding*\ （arXiv:2510.19072）的实现，它扩展了 `LaCAM <https://github.com/kei18/lacam3>`_。

.. list-table::
   :header-rows: 1
   :widths: 32 68

   * - 文件
     - 内容
   * - :src:`lg_lacam_parallel/lg-profiling.patch`
     - 只加计时（``lacam/include/profiler.hpp``，以及 ``local_guide.cpp``、``lacam.cpp``、``main.cpp`` 里的几行）。
       算法不变：加计时前后的完整解相同。
   * - :src:`lg_lacam_parallel/lg-parallel.patch`
     - 分批、多线程的引导构造（``lacam/src/local_guide_parallel.cpp``）、新的求解器选项、单元测试和基准脚本。
       在第一个补丁之后打。
   * - :src:`lg_lacam_parallel/NOTES.md`
     - 读引导循环时的笔记（每次搜索读写什么）、最早的计时结果和并行版的设计。
   * - :src:`lg_lacam_parallel/bench_lg_parallel.csv`
     - 我们的基准结果：195 次求解（见下）。
   * - :src:`lg_lacam_parallel/LICENCE-upstream.txt`
     - 上游的 MIT 许可声明（© 2025 AIST）。

编译
----

.. code-block:: bash

   git clone https://github.com/allegorywrite/lg_lacam
   cd lg_lacam
   git checkout ca70a63
   git submodule update --init third_party/argparse
   git apply ../cis5603/lg_lacam_parallel/lg-profiling.patch   # 只加计时
   git apply ../cis5603/lg_lacam_parallel/lg-parallel.patch    # 分批并行构造
   cmake -B build && make -C build -j4
   ctest --test-dir build

补丁的路径按你克隆本仓库的位置改。``ctest`` 会跑上游的测试和补丁新增的
``tests/test_local_guide_parallel.cpp``。

新的求解器选项
--------------

.. list-table::
   :header-rows: 1
   :widths: 28 72

   * - 选项
     - 含义
   * - ``--lg_threads T``
     - 引导构造用的线程数：常驻的 ``T − 1`` 个工作线程加主线程。默认 1。
   * - ``--lg_batch B``
     - 每批的智能体数。一批里的所有搜索读同一份碰撞表快照。默认 1。``T = B = 1`` 时走原来的串行代码，结果不变。
   * - ``--lg_min_parallel M``
     - 搜索数少于 ``M``\ （默认 16）的批直接在主线程上算。所以 ``B < 16`` 不会真正并行。

示例，在上游命令行的基础上加新选项：

.. code-block:: bash

   build/main -m assets/maze-128-128-10.map -i assets/maze-128-128-10-random-1.scen \
       -N 1000 -v 3 -t 60 --lg --lg_window 20 --lg_threads 8 --lg_batch 64

并行版怎么做
------------

LaCAM 每迭代一次，``LocalGuide::construct`` 就按优先级顺序给每个智能体规划一次窗口为 20 的时空 A*，对着记录了
其他智能体引导路径的碰撞表。每次搜索都看得到前面刚写入的路径（Gauss–Seidel）。``LocalGuide::construct_batched``
改成：

1. 把需要搜索的智能体按原顺序每 ``B`` 个切成一批；已经在终点的智能体当场处理，不进批；
2. **规划**\ 一批：批内所有搜索读同一份碰撞表，汇合之前碰撞表只读；每个智能体忽略自己的旧路径，看到的同批
   伙伴是它们的\ *旧*\ 路径（批内是 Jacobi）；
3. 在主线程上按批内顺序\ **提交**：从表里删掉旧路径，登记新路径。

原代码里有三处耦合，去掉之后第 2 步才能多线程跑：

* **共享的打乱。**\ 原代码用一个所有智能体共用的随机数发生器，原地打乱每个顶点的邻接表。现在每次搜索打乱一份
  私有副本，随机数由种子、调用次数、细化轮次和智能体编号经 splitmix64 派生。
* **共享的临时内存。**\ CLOSED 表、节点池和堆改成每线程一份，节点池按需增长。原来的共享节点池没有越界检查
  （room-64-64-8 上一次搜索最多用了预分配的 10,000 个里的 4,639 个）；串行路径也补上了检查。
* **搜索之间写碰撞表**\ 只在提交阶段发生。

所以解只取决于 ``B``，与 ``T`` 和调度无关；它和原版求解器不逐位相同。

验证
----

* 默认参数下，6 个算例的完整解和原版相同。
* 固定 ``B``\ （16 和 64）时，三张地图上 1、2、4 线程的完整解相同。
* ThreadSanitizer 在 6 种配置下（含 ``--gg``、``--lg_collision_sort``、``--lg_k_step_update`` 和 2 轮细化）没有报告
  数据竞争。
* ``ctest`` 6 项全过。
* 全部 195 次基准运行里，同一地图、场景和批大小下，总代价和完成时间不随线程数变化。

基准
----

.. code-block:: bash

   python3 scripts/bench_lg_parallel.py --maps maze-128-128-10 room-64-64-8 random-64-64-10 \
       --scens 1 2 3 4 5 --threads 1 2 4 8 --batches 16 64 256

这个脚本（由补丁加入）对每张地图、每个场景先跑一次原版求解器（``T = B = 1``），再跑每一种 ``T × B`` 组合，每次
求解在 CSV 里追加一行。

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - 脚本选项
     - 默认值
   * - ``--bin``、``--assets``
     - ``build/main``、``assets``
   * - ``--maps``、``--scens``
     - 必填；``1``
   * - ``--agents``、``--window``、``--refine``
     - 1000、20、1
   * - ``--threads``、``--batches``、``--min_parallel``
     - ``1 2 4``；``16 64 256``；16
   * - ``--time_limit``、``--seed``、``--reps``
     - 60 秒、0、1
   * - ``--out``
     - ``bench_lg_parallel.csv``

``bench_lg_parallel.csv`` 的列：``map, scen, agents, threads, batch, rep, solved, comp_time_ms, makespan,
sum_of_costs, soc_lb, lg_construct_ms, pibt_ms, other_ms, lg_astar_ms, astar_cpu_ms, lg_table_update_ms,
batches, batches_parallel``。``astar_cpu_ms`` 是所有线程的搜索时间之和；``lg_astar_ms`` 是墙钟时间。

我们的结果在一台 Apple 芯片的 Mac 上测得（macOS 15，AppleClang 17.0.0，CMake 4.3，``-O3``），每个配置跑一次；
195 次求解全部成功，求解时间合计 9.8 分钟。芯片型号和核数没有记录。具体数字（时间分布、加速比、分批的代价）见
`项目主页 <../../?lang=zh#part1>`_。
