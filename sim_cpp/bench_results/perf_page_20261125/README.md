# 性能演进的测量数据（2026-11-25，同一时间段交替测两轮）

- `perf_all.json`：原始测量（`perf_all.ps1` 跑出来；Python 点由 `perf_py.py` 调 `sc2_pathing/bench.py`）
- `make_datasets.py`：把原始测量按两轮求平均、算加速比，生成 `ladder / stages / scaling / ceiling / history.json`
- 旧版本程序当时放在一个临时目录里（`<scratch>`；减少串行部分之前 = 由那一轮开头的源码重建；热数据数组之前 = 当时的程序副本），
  `perf_all.ps1` 里的这两个路径不能直接复用；要重测旧版本，需要先重建这两个旧版本（不在这个仓库里）
- 条件：Ryzen 9 8945H，Windows 11，电源方案 Silent（未改动）；每个点 = 两轮平均，每轮 3 次中位数
