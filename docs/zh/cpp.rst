C++ 模拟器
==========

``sim_cpp/`` 是 Python 模拟器的移植版，不依赖任何第三方库（JSON 解析器是手写的 ``src/json.hpp``）。同一个可执行
文件里有两种数值版本：``src/`` 里的浮点移植版，和 Python 逐位一致；``src/fx/`` 里的定点版（``--fixed``），也只有
它支持多线程。

编译
----

.. code-block:: powershell
   :caption: Windows：Visual Studio 2022（MSVC 14.41）

   cmd /c sim_cpp\build.bat          # → sim_cpp\build\sim_cpp.exe

``build.bat`` 的编译选项是 ``/O2 /std:c++17 /fp:precise /MD /openmp``。要和 Python 一致，有两条是必须的：
``/fp:precise`` 且不加 ``/arch:AVX2``\ （不重排运算、不生成乘加合并指令），以及 ``/MD``\ （动态链接系统 C 运行库
``ucrtbase.dll``，和 CPython 用同一份 ``sqrt``）。

.. code-block:: bash
   :caption: Linux 或 macOS：CMake ≥ 3.16，支持 OpenMP 的 GCC / Clang / Intel oneAPI

   cmake -S sim_cpp -B sim_cpp/build-linux -DCMAKE_BUILD_TYPE=Release
   cmake --build sim_cpp/build-linux -j      # → sim_cpp/build-linux/sim_cpp

CMake 构建用 ``-O2`` 加 ``-ffp-contract=off -fno-fast-math``\ （Intel 编译器用 ``-fp-model=precise``），并保留
``assert``。``-DSIM_FP_FAST=ON`` 编出故意激进的对照版（``-O3 -ffast-math -march=native``），用来说明定点版输出不变。

命令
----

``sim_cpp run``
~~~~~~~~~~~~~~~

.. code-block:: text

   sim_cpp run <scenario.json | 目录> --out <目录> [--map 地图名] [--only 名字片段] [--naive]
               [--fixed [--threads N] [--colored] [--par-min N] [--jitter 种子]
                        [--margin X] [--no-local] [--local-frac N] [--reanchor N]]

跑对照场景，写出 ``<out>/<data_groups|data_enemy>/<场景>_traj.csv``。天梯图的可走网格从场景目录同级的
``port_data/maps/`` 读，每张图的导航网格只建一次。

.. list-table::
   :header-rows: 1
   :widths: 24 76

   * - 选项
     - 含义
   * - ``--map 地图名``
     - 只跑这张图上的场景（``Flat64``、``ThunderbirdLE`` ……）。
   * - ``--only 名字片段``
     - 只跑名字里含这一段的场景。
   * - ``--naive``
     - 关掉所有只影响速度的优化（逐对检查的直接版本）。输出必须不变。
   * - ``--fixed``
     - 用 1/4096 定点版（:doc:`fixed-point`）。下面所有选项都需要它。
   * - ``--threads N``
     - OpenMP 线程数。不加 ``--colored`` 时，碰撞解析仍按全局顺序串行，输出和 1 线程完全相同。
   * - ``--colored``
     - 碰撞解析改用四色分块顺序：可以并行，与 ``N`` 无关，但和全局顺序是不同的模型（:doc:`parallel`）。不能和
       ``--naive`` 一起用。
   * - ``--par-min N``
     - 单位少于 ``N`` 个（默认 1024）时整个 loop 串行；``0`` 强制走并行代码（测试用）。
   * - ``--jitter 种子``
     - 每个单位的起点在 x、y 上各挪 −1、0 或 +1 个 1/4096：集合比较用的噪声带。
   * - ``--margin X``、``--no-local``、``--local-frac N``、``--reanchor N``
     - 候选碰撞对的余量（1–2，默认 1.5）和局部更新的参数。只影响速度。

``sim_cpp bench``
~~~~~~~~~~~~~~~~~

.. code-block:: text

   sim_cpp bench [--quick | --scale | --army [--map 地图名]] [--only 场景...] [--size N... | --sizes N...]
                 [--reps N] [--loops N] [--label 标签] [--compare F.json] [--dump 目录]
                 [--naive] [--fixed] [--colored] [--threads N...] [--par-min N] [--profile]

给模拟器计时：每个点先预热，再计时固定数量的 loop；重复 ``--reps`` 次（默认 3）取中位数。结果写到
``sim_cpp/bench_results/bench_<时间>_<标签>.json``。

.. list-table::
   :header-rows: 1
   :widths: 24 76

   * - 选项
     - 含义
   * - （默认）
     - 和 ``sc2_pathing/bench.py`` 相同的场景和规模：``flat_move``、``flat_cross``、``flat_idle``、``flat_mixed``
       （100–3,200 个单位）和 ``map_trip``\ （Thunderbird，48–800 个；需要地图数据）。
   * - ``--quick``
     - 小规模。
   * - ``--scale``
     - 大规模合成世界，由 64 × 32 格、每块 400 只小狗的小块拼成，3,200–51,200 个单位：``tile_cross``\ （每块
       两队迎面对穿）、``tile_mixed``\ （300 只闲置 + 100 只穿过）；``tile_sparse`` 和 ``tile_hetero``\ （7 档速度）
       要用 ``--only`` 指定。
   * - ``--army [--map 地图名]``
     - 在天梯图上按最远点采样选 16 个出生点，16 支部队交叉穿过整张地图（``map_army``；分两个阵营时是
       ``map_war``），800–12,800 个单位。需要地图数据。
   * - ``--threads N...``
     - 每个点在每个线程数下各跑一次；打印相对第一个线程数的加速比，并比较最终状态哈希（不同时退出码为 1）。
   * - ``--profile``
     - 分阶段计时（移动、候选对、碰撞、推出、到达……）、细分阶段，以及寻路计数（完整 A* 和走廊重算各多少、
       弹出的节点数，下指令的 loop 单独计时）。
   * - ``--compare F.json``
     - 打印相对以前某个结果文件的加速比。
   * - ``--dump 目录``
     - 写出跑完后的位置，交给 :src:`sim_cpp/tools/compare_bench.py`。
   * - ``--only``、``--size`` / ``--sizes``、``--loops``、``--label``
     - 选场景、增加 / 替换规模、改计时的 loop 数、给输出命名。

``sim_cpp selftest``
~~~~~~~~~~~~~~~~~~~~

打印 C++ 复刻的 CPython MT19937 给出的 ``random.Random(1).getrandbits(32)`` 前几个值和 ``shuffle(range(10))`` 的
结果，用来和 Python 比对。Delaunay 三角剖分的插点顺序、也就是导航网格本身，取决于它。

源文件
------

.. list-table::
   :header-rows: 1
   :widths: 30 52 18

   * - 文件
     - 内容
     - 对应 Python
   * - ``src/world.*``
     - 单位、规则常数、每 loop 的更新
     - ``sim/world.py``
   * - ``src/pathing.*``
     - 平地：膨胀矩形的可见图 + A*
     - ``sim/pathing.py``
   * - ``src/navmesh.*``
     - 网格 → 边界环 → 45° 斜线 → 保形 Delaunay → Jump and Walk、三角形 A*、漏斗、走廊式重算
     - ``sim/navmesh.py``
   * - ``src/terrain.*``
     - 可走网格、放建筑后重建、单位与地形的碰撞
     - ``sim/terrain.py``
   * - ``src/scenario.*``
     - 读场景 JSON、按 loop 下指令、写 CSV
     - ``sim/scenario.py``
   * - ``src/bigint.hpp``
     - 256 位有符号整数，用于精确的 ``orient`` / ``incircle`` 谓词（中间值约 2\ :sup:`128`）
     - Python 整数
   * - ``src/pyrandom.hpp``
     - CPython 的 MT19937、``getrandbits``、``_randbelow``、``shuffle``
     - ``random``
   * - ``src/pyfloat.hpp``
     - CPython ``heapq`` 的 sift 函数，键相等时出队顺序相同
     - ``heapq``
   * - ``src/grid.hpp``
     - 空间网格（计数排序装进平铺数组，格子里保持 id 顺序）
     - ``World._build_grid``
   * - ``src/bench.*``、``src/main.cpp``
     - 性能基准和命令行
     - ``bench.py``
   * - ``src/json.hpp``、``src/platform.hpp``
     - 最小 JSON 解析器；Windows / Linux 共用的文件和环境变量小函数
     - —
   * - ``src/fx/``
     - 定点版（:doc:`fixed-point`）和它的并行（:doc:`parallel`）
     - —
   * - ``tools/``
     - ``check_hashes.py``、``compare_exact.py``、``compare_bench.py``、``ensemble_compare.py``、``omp_overhead.cpp``
     - —

和 Python 逐位一致要处理的事
----------------------------

* Python 的 ``x ** 2`` 调用 ``pow``；Windows 上 ``ucrtbase`` 的 ``pow(x, 2.0)`` 在 200 万个随机输入里有 1,028 个和
  ``x * x`` 不同。``math.dist`` 是补偿求和。Python 参照版因此改成只用乘法和 ``sqrt``\ （没有一个类别的误差变化）。
* 导航网格用精确整数谓词构建；incircle 需要约 128 位，所以 C++ 用 256 位整数。
* 随机插点顺序来自 ``random.Random(1).shuffle``，原样复刻。
* ``heapq`` 在键相等时的出队顺序取决于堆的内部结构，``std::priority_queue`` 会不一样，所以照搬了 CPython 的 sift 函数。
* Python 的 ``min(a, b)`` 在相等时返回 ``a``，``min(..., key=...)`` 返回第一个最小值；``pymin`` / ``pymax`` 照此实现。
* 运算顺序照 Python：``a * b * c`` 是 ``(a * b) * c``；``a += b * c`` 先算右边。
* 单位按 id 顺序处理，碰撞对按 ``(i, j)`` 顺序。
* C++ 的 ``vector`` 追加元素时可能重新分配，指向它的引用先拷贝。
* 项目路径里有中文，Windows 上文件一律通过宽字符路径打开。

结果：全部 242 个场景和 16 个基准点（最多 3,200 个单位）都和 Python 逐位一致。在各个基准点上，单线程移植版比
优化后的 Python 版快 22–92 倍。
