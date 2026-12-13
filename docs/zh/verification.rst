验证
====

这个项目的大多数结论是“这些字节没有变”。这一页列出检查了什么、和什么比、各需要什么。

.. list-table::
   :header-rows: 1
   :widths: 40 36 24

   * - 结论
     - 工具
     - 需要
   * - C++ 浮点版和 Python 逐位一致（242 个场景）
     - ``sim_cpp/tools/compare_exact.py``
     - 录像
   * - ……在基准点上也一致，最多 3,200 个单位
     - ``sim_cpp bench --dump`` + ``sim_cpp/tools/compare_bench.py``
     - 本仓库（平地基准点）
   * - 移植版不比 Python 版差
     - ``sc2_pathing/check_port.py``
     - 录像
   * - 输出和 Windows 参考结果逐字节相同
     - ``sim_cpp/tools/check_hashes.py``、``portable/verify.sh``
     - 本仓库（94 个场景另需地图网格）
   * - 输出与线程数无关
     - ``sim_cpp bench --threads 1 2 4 8 16``\ （状态哈希）、``run`` + ``check_hashes.py``
     - 本仓库
   * - 只影响速度的改动不改变输出
     - ``run --naive`` vs ``run``；``bench`` 的状态哈希
     - 本仓库
   * - 新的碰撞顺序和旧的一样准
     - ``run --jitter`` + ``tools/ensemble_compare.py``
     - 录像

参考清单
--------

``sim_cpp/portable/reference/`` 里是在 Windows 上用 MSVC 生成的 SHA-256 清单：

``scenarios_float.sha256``
   浮点版全部 242 个输出。
``scenarios_fx_global.sha256``、``scenarios_fx_colored.sha256``
   定点版，全局碰撞顺序和四色碰撞顺序（任意线程数）。
``bench_dump_fx.sha256``
   16 个标准基准点跑完后的位置（``bench --dump``）。
``scale_hashes.txt``
   扩展性测试的状态哈希。

148 个平地场景在新克隆的仓库里就能检查（:doc:`quickstart`）。另外 94 个在天梯图上，需要每张图的可走网格放在
``sc2_pathing/port_data/maps/``。

生成地图网格
------------

网格来自游戏，所以不分发。装好《星际争霸 II》和 Ladder2019Season3 地图包之后（见 :doc:`measurement`）：

.. code-block:: powershell

   .venv\Scripts\python.exe sc2_pathing\export_map.py --all
   py -3.12 -c "import sys; sys.path.insert(0, 'sc2_pathing'); import export_scenarios as e; [e.export_map(m) for m in ['AcropolisLE', 'DiscoBloodbathLE', 'EphemeronLE', 'ThunderbirdLE', 'TritonLE', 'WintersGateLE', 'WorldofSleepersLE']]"

第一条命令写出 ``sc2_pathing/data_maps/``；第二条把每张图转成 ``port_data/maps/<地图>.txt``。之后所有场景、带
``map_trip`` 的 ``bench`` 和 ``bench --army`` 都能跑。

Linux 测试包
------------

``sim_cpp/portable/`` 用来在另一台机器上检查跨平台确定性、测扩展性。需要 CMake 和 GCC 或 Intel oneAPI，不往系统里
安装任何东西。

.. list-table::
   :header-rows: 1
   :widths: 24 76

   * - 文件
     - 作用
   * - ``build.sh``
     - 用 ``icpx`` 和 ``g++`` 各编一份（``sim_cpp/build-icpx``、``build-gcc``），再给第一个可用的编译器编一份激进
       浮点优化的对照版（``build-<编译器>-fast``）。
   * - ``verify.sh <可执行文件> <输出目录> [线程数]``
     - 跑 242 个场景的四种定点模式（全局 / 着色 × 1 / N 线程）和浮点版、16 个基准点和扩展性状态哈希，和
       ``reference/`` 比较。写出 ``verify_summary.txt`` 和 ``.json``。
   * - ``scale.sh``
     - 强扩展（51,200 和 409,600 个单位）、弱扩展（每线程 3,200 个单位）、最好的串行版，以及本机上限（纯计算
       循环和顺序读内存）。
   * - ``hwinfo.sh``
     - 记录 CPU、NUMA 布局、编译器和 OpenMP 设置。
   * - ``job_verify.pbs``、``job_scale.pbs``
     - 在集群节点上跑这两步的 PBS 作业脚本。
   * - ``make_kit.ps1``
     - 在 Windows 上打包。

目前的结果（WSL 2 里的 Ubuntu，GCC 15.2，和 Windows 测量用的是同一颗 CPU）：

.. list-table::
   :header-rows: 1
   :widths: 34 18 18 10 10 10

   * - Linux 构建
     - 定点，全局 1 / 16 线程
     - 定点，着色 1 / 16 线程
     - 基准点
     - 扩展性哈希
     - 浮点
   * - GCC 15，``-O2 -ffp-contract=off``
     - 242 / 242
     - 242 / 242
     - 16 / 16
     - 16 / 16
     - 242 / 242
   * - GCC 15，``-O3 -ffast-math -march=native``
     - 242 / 242
     - 242 / 242
     - 16 / 16
     - 16 / 16
     - **94 / 242**

还没测：Intel 编译器、另一种 CPU、ARM。

可移植性要点
------------

* ``unordered_map`` 只用来按键查找，从不遍历；``std::sort`` 只排互不相同的键；导航网格构建用有序的
  ``std::map`` / ``std::set``。
* 定点版不调用 ``pow``、``exp``、``atan2`` 之类结果随数学库而变的函数，也不用 ``long double``。
* ``bigint.hpp`` 在 MSVC 上用内建函数，在 GCC / Clang 上用 ``unsigned __int128``；两者都是精确的模运算。
* 命令行参数在两个系统上都是 UTF-8 的 ``std::string``\ （Windows 上在 ``wmain`` 里转换）。
