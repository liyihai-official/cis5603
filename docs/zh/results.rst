结果文件
========

仓库保留了项目主页上每个数字背后的小结果文件。站点构建时，主页的图就是从它们画出来的（``web/figures.py``）。

第一部分
--------

:src:`lg_lacam_parallel/bench_lg_parallel.csv`
   195 次求解：3 张地图 × 5 个场景 ×（原版求解器 + 4 种线程数 × 3 种批大小），1,000 个智能体，窗口 20，每个跑一次。
   列的含义见 :doc:`part1`。用于图 1 和时间分布表。

第二部分：在游戏里测的
----------------------

:tree:`sc2_pathing/data_perf`
   《星际争霸 II》每个 loop 的耗时，每个实验和规模一个 JSON 文件：``perf_move_n*`` 和 ``perf_cross_n*``\ （Flat64
   上的小狗）、``air_move_n*`` / ``air_attack_n*``\ （航母）、``battle_n*``\ （Flat128 上的混编大军；图 2）、
   ``path_<地图>_<group|individual>_n*``\ （Thunderbird 和 Flat128 上的大群寻路）。每个文件里的 ``rec`` 是每次计时
   请求一条记录：``loop``、``phase``\ （``idle`` / ``run``）、每 loop 毫秒数、单位数和活动量。``summarize_perf.py``
   打印汇总。

:src:`sc2_pathing/sim_report.md`
   Python 模拟器和游戏的比较：按场景、按类别的位置误差，以及群体实验的噪声底。

第二部分：模拟器基准
--------------------

:tree:`sc2_pathing/bench_results`
   Python 基准，按时间顺序：基线、墙缓存、走廊式重算、共用候选对、休眠。

:tree:`sim_cpp/bench_results`
   C++ 基准。每个 ``bench_<时间>_<标签>.json`` 有 ``label``、``reps``、``fixed``、``colored`` 和列表 ``results``，
   每个点包括 ``case``、``n``、``threads``、``ms_per_loop``、``us_per_unit``、``loops``、``ms_min``、``ms_max`` 和
   最终状态的 ``hash``。

:tree:`sim_cpp/bench_results/perf_page_20261125`
   一次测量里所有版本交替运行（两轮，每点 3 次中位数），由 ``make_datasets.py`` 汇总成：``ladder.json``\ （版本
   阶梯；图 4）、``scaling.json`` 和 ``ceiling.json``\ （强扩展和本机上限；图 5）、``stages.json``、``history.json``。
   原始数据是 ``perf_all.json``。

:tree:`sim_cpp/bench_results/realmap_final`
   真实地图测量：Thunderbird 上的 16 支部队（800–12,800 个单位），以及另外 6 张天梯图各 3,200 个单位，含分阶段
   计时（``*.txt``）和汇总的 ``realmap.json``\ （图 3b）。

:src:`sim_cpp/validation/ensemble_global_vs_colored.md`
   两种碰撞顺序的集合比较（:doc:`parallel`）。

测量条件
--------

* 第一部分：Apple 芯片的 Mac，macOS 15，AppleClang 17.0.0，``-O3``；每个配置跑一次。
* 第二部分：AMD Ryzen 9 8945H（8 核 16 线程），63.3 GB 内存，Windows 11 Pro；MSVC 14.41 ``/O2 /openmp``；
  Python 3.12.4；厂商的“Silent”电源模式，未固定频率。这台笔记本在不同时间段之间有 10–20% 的漂移，所以版本之间的
  比较都是同一时间段内新旧交替的 A/B，不同时间段的数字不要直接比。
* 《星际争霸 II》Base98745 版本，非实时模式；时间包含 API 开销。
