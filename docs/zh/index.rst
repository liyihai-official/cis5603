文档
====

这是 `很多智能体同时搜索时，时间花在哪里？ <../../?lang=zh>`_ 背后代码的文档。项目是天普大学
CIS 5603 人工智能课程（2026 年秋季）的期末项目。项目主页讲过程和结果；这里讲怎样构建、运行和检查仓库里的
每一样东西，以及每个文件、每个选项是做什么的。

仓库分三部分：

``lg_lacam_parallel/``
   第一部分。针对带局部引导（LG）的 LaCAM 公开实现的两个补丁：一个加计时，另一个把引导构造改成分批、
   多线程，并且结果与线程数无关。见 :doc:`part1`。

``sc2_pathing/``
   第二部分的 Python 代码。通过 API 测量《星际争霸 II》的脚本（:doc:`measurement`）、把测到的规则复现出来的
   参照模拟器（:doc:`simulator`），以及导出成与语言无关的 JSON 的 242 个对照场景（:doc:`scenarios`）。

``sim_cpp/``
   第二部分的 C++ 代码。和 Python 逐位一致的移植版（:doc:`cpp`）、在不同编译器和操作系统上逐位一致的 1/4096
   定点版（:doc:`fixed-point`），以及确定性的 OpenMP 并行（:doc:`parallel`）。

只想装个编译器就检查一个结果，从 :doc:`quickstart` 开始。

.. note::

   仓库里的源码注释和各目录的 README 是中文。这些页面里的命令都在仓库根目录下原样可用。侧边栏顶部可以切换到
   英文版。

.. toctree::
   :caption: 入门
   :maxdepth: 2

   quickstart
   layout

.. toctree::
   :caption: 第一部分 · LaCAM
   :maxdepth: 2

   part1

.. toctree::
   :caption: 第二部分 · 星际争霸 II
   :maxdepth: 2

   measurement
   simulator
   scenarios
   cpp
   fixed-point
   parallel
   verification

.. toctree::
   :caption: 参考
   :maxdepth: 2

   results
   api
