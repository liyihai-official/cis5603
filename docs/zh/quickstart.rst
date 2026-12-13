快速上手
========

最快的检查只需要一个 C++ 编译器和 Python 3：编译 C++ 模拟器，跑 148 个平地对照场景，再把每个输出文件和在
Windows / MSVC 上生成的 SHA-256 哈希逐字节比较。不需要安装游戏，也不需要游戏录像。

需要什么
--------

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - 软件
     - 用途
   * - Python 3.12，``pip install -r requirements.txt``
     - Python 模拟器、分析和画图（numpy、matplotlib）
   * - Windows 上的 Visual Studio 2022（MSVC），或 Linux 上的 CMake ≥ 3.16 加支持 OpenMP 的 GCC / Clang
     - C++ 模拟器（没有第三方库）
   * - Windows、本地安装的《星际争霸 II》、暴雪的 Melee 和 Ladder2019Season3 地图包
     - 只有游戏内实验需要（:doc:`measurement`）；我们用的是 Base98745 版本
   * - 类 Unix 系统、CMake、C++17 编译器，以及上游 LG 仓库
     - 只有第一部分需要（:doc:`part1`）

检查 C++ 模拟器
---------------

克隆仓库，在根目录下操作。

.. code-block:: powershell
   :caption: Windows，MSVC

   git clone https://github.com/liyihai-official/cis5603
   cd cis5603
   cmd /c sim_cpp\build.bat
   sim_cpp\build\sim_cpp.exe run sc2_pathing\port_data\scenarios --map Flat64 --out out_cpp\float
   py -3.12 sim_cpp\tools\check_hashes.py out_cpp\float sim_cpp\portable\reference\scenarios_float.sha256
   sim_cpp\build\sim_cpp.exe run sc2_pathing\port_data\scenarios --map Flat64 --out out_cpp\fx --fixed --colored --threads 16 --par-min 0
   py -3.12 sim_cpp\tools\check_hashes.py out_cpp\fx sim_cpp\portable\reference\scenarios_fx_colored.sha256

.. code-block:: bash
   :caption: Linux，CMake

   git clone https://github.com/liyihai-official/cis5603 && cd cis5603
   cmake -S sim_cpp -B sim_cpp/build-linux -DCMAKE_BUILD_TYPE=Release
   cmake --build sim_cpp/build-linux -j
   sim_cpp/build-linux/sim_cpp run sc2_pathing/port_data/scenarios --map Flat64 --out out_cpp/fx --fixed --colored --threads 16 --par-min 0
   python3 sim_cpp/tools/check_hashes.py out_cpp/fx sim_cpp/portable/reference/scenarios_fx_colored.sha256

``check_hashes.py`` 报告有多少个文件完全相同；只要有一个存在的文件不同，退出码就是 1。清单里有、输出目录里没有的
文件会跳过，所以 ``--map Flat64`` 就够了：另外 94 个场景在天梯图上，它们的可走网格来自游戏，不在仓库里
（怎样生成见 :doc:`verification`）。

两次运行说明了什么：

* **浮点版**\ （``run`` 不加 ``--fixed``）和 Python 参照版逐位相同，但只在严格的浮点规则下成立：``build.bat``
  用 ``/fp:precise``，并且动态链接和 CPython 相同的 C 运行库。在 GCC 15 和 CMake 的默认选项
  （``-O2 -ffp-contract=off``）下浮点哈希也一致；换成 ``-O3 -ffast-math -march=native`` 后 242 个里有 148 个变了
  （:doc:`fixed-point`）。
* **定点版**\ 加\ **四色**\ 碰撞顺序（``--fixed --colored``）在我们试过的所有编译器、编译选项和操作系统上都得到
  相同的字节，``--threads`` 取多少都一样。``--par-min 0`` 让这些小场景也强制走并行代码。

换一个线程数
------------

把定点版用 ``--threads 1`` 或 ``--threads 3`` 再跑一次，输出到新目录，用同一份清单检查。哈希仍然一致：
结果与线程数无关（:doc:`parallel`）。

跑性能基准
----------

这些同样不需要游戏数据。

.. code-block:: powershell

   # 平地基准点，定点版，每点 5 次取中位数
   sim_cpp\build\sim_cpp.exe bench --fixed --only flat_move flat_cross flat_idle flat_mixed --reps 5
   # 大规模合成世界上的强扩展（3,200 到 51,200 个单位）
   sim_cpp\build\sim_cpp.exe bench --fixed --colored --scale --threads 1 2 4 8 16 --reps 3

结果会打印出来，并以 JSON 写到 ``sim_cpp/bench_results/``。``bench`` 还会给每个点打印状态哈希，不同线程数的
哈希不同时退出码为 1。全部选项见 :doc:`cpp`。

跑 Python 模拟器
----------------

.. code-block:: powershell

   py -3.12 -m pip install -r requirements.txt
   py -3.12 sc2_pathing\bench.py --quick --only flat_move flat_cross flat_idle flat_mixed
   py -3.12 -m pip install pygame==2.6.1
   py -3.12 sc2_pathing\sandbox.py

``sandbox.py`` 是一个交互窗口，跑的是同一份模拟器代码：左键框选，右键移动，``H`` 坚守，``M`` 显示导航网格。
按键见 :doc:`simulator`。沙盒里的天梯图需要导出的地图数据；平地直接可用。

接下来
------

* :doc:`layout`：每个目录里有什么。
* :doc:`part1`：把补丁打到 LG 上，重跑第一部分的基准。
* :doc:`verification`：哪些东西是逐字节检查的，怎么检查。
