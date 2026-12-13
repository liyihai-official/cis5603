目录结构
========

.. code-block:: text

   cis5603/
   ├── lg_lacam_parallel/        第一部分：针对上游 LG 的补丁、笔记、基准 CSV
   ├── sc2_pathing/              第二部分的 Python 代码
   │   ├── sim/                  参照模拟器（导航网格、A*、漏斗、推挤规则）
   │   ├── port_data/            242 个场景的 JSON + 规则常数（所有移植版的输入）
   │   ├── data_perf/            在《星际争霸 II》里测的耗时
   │   ├── bench_results/        Python 模拟器的性能基准
   │   ├── sim_report.md         模拟器 vs 游戏，按场景和类别
   │   └── *.py                  采集、分析、基准和验收脚本
   ├── sim_cpp/                  第二部分的 C++ 代码
   │   ├── src/                  浮点移植版（和 Python 逐位一致）
   │   ├── src/fx/               1/4096 定点版 + 确定性 OpenMP
   │   ├── tools/                比对和测量工具
   │   ├── validation/           两种碰撞顺序的集合比较
   │   ├── bench_results/        C++ 基准、性能数据集、真实地图测量
   │   ├── portable/             Linux 编译和验证包、参考 SHA-256 清单
   │   ├── build.bat             Windows 编译（MSVC）
   │   └── CMakeLists.txt        Linux / macOS 编译
   ├── web/                      项目主页（由 GitHub Actions 构建进站点）
   ├── docs/                     本文档（Sphinx；en/ 和 zh/）
   └── requirements.txt          Python 包和我们用的版本

各部分怎么连起来
----------------

第一部分是独立的：打到另一个仓库（上游 LG）上，产出一个 CSV 文件。

第二部分是一条链。游戏内测量（:doc:`measurement`）定下 Python 模拟器的规则（:doc:`simulator`）。模拟器回放每个
采集到的场景，和游戏比较。然后场景被导出成与语言无关的 JSON（:doc:`scenarios`）；C++ 移植版只读这些 JSON，
按和 Python 版相同的 CSV 布局写出轨迹，于是两者可以逐个文件比较：

.. code-block:: text

   星际争霸 II ──(API，collect*.py)──► 录像 ──► sim/（Python）──► sim_report.md
                                             │
                       export_scenarios.py   ▼
                                       port_data/*.json ──► sim_cpp ──► 轨迹（CSV）
                                                                        │
                     check_port.py · compare_exact.py · check_hashes.py ◄┘

录像和从游戏导出的数据不在仓库里（见下），所以在新克隆的仓库里，这条链从 ``port_data/`` 开始。

没有收录的
----------

游戏数据
   地图文件和从游戏里导出的一切：可走网格、导航网格、单位数据。地图从暴雪官方地图包获取，用 ``export_map.py``
   导出（:doc:`verification`）。

游戏原始录像
   单位轨迹，约 130 MB。是否允许按暴雪的条款再分发尚未核实。没有录像，``sim_compare.py``、``check_port.py`` 和
   ``sim_cpp/tools/compare_exact.py`` 都不能运行，因为 Python 参照版要从录像重建每个场景。:doc:`quickstart`
   里的哈希检查不需要录像。

输出和编译文件
   模拟器输出和编译目录可以重新生成，已写进 ``.gitignore``。

许可
----

为本项目编写的代码和结果文件采用 MIT 许可证（:src:`LICENSE`）。``lg_lacam_parallel/`` 里的补丁修改的是上游 LG
代码，它有自己的 MIT 许可（:src:`lg_lacam_parallel/LICENCE-upstream.txt`，© 2025 AIST）。StarCraft II（星际争霸 II）
是 Blizzard Entertainment, Inc. 的商标；本项目与暴雪没有关联，也未获其认可。
