# NOTES：局部引导构造的计时与代码阅读

基于提交 `ca70a63`。本次只加了计时（新增 `lacam/include/profiler.hpp`，改动 `local_guide.cpp`、`lacam.cpp`、`main.cpp` 共 28 行），不改变算法。行号指打过补丁后的文件。

## 1. 循环在哪，顺序怎么定

- 文件 `lacam/src/local_guide.cpp`，函数 `LocalGuide::construct(Q_from, order)`（124 行）。每个智能体的窗口时空 A* 是其中的 lambda `update_guide_path`（167 行）。
- 调用点：`LaCAM::set_new_config`（`lacam.cpp` 216 行），LaCAM 每次搜索迭代调用一次，紧接着才跑 PIBT。
- 顺序：默认直接用 `H->order`，即 LaCAM 高层节点按 PIBT 式动态优先级降序排好的顺序（`lacam.cpp` 43 行）。只有加 `--lg_collision_sort` 才改为按上一轮碰撞代价降序。论文写的是后者，但代码默认关闭，README 的命令也没开。
- 一次 `construct` 的三段：(a) 250 行起，上一步"照着引导走"的智能体把旧路径左移一格并登记进碰撞表；(b) 262 行起的细化循环，重复 `NUM_REFINE` 次；(c) 310 行起，取每条路径的第 1 步作为 PIBT 的偏好，并把碰撞表清空。

## 2. 规划一个智能体时读写什么

| 数据 | 读/写 | 说明 |
|---|---|---|
| `CT.body`（顶点×时间→智能体列表）、`CT.body_last` | A* 中只读 | 别人的引导路径。写入在 A* 之外：规划前 `clearPath(i)`，规划后 `enrollPath(i)` |
| `D`（距离表） | 只读 | 启动时一次算完，不是惰性的 |
| `global_guide->get(i, v)` | 默认只读 | 加 `--gg` 时是惰性 BFS，会写 `guide_table[i]`，但只动智能体 i 自己那一行 |
| `Vertex::actions`（共享地图上的邻接表） | **读且写** | 225 行 `std::shuffle(C, MT)` 原地打乱。`LaCAM::solve` 151 行也在打乱同一批数组 |
| `MT`（LocalGuide 的随机数发生器） | **写** | 所有智能体共用一条随机序列 |
| `guide_paths[i]`、`cached_collision_costs[i]`、`Q_to[i]`、`step_counters[i]` | 写 | 只动自己那一格 |

## 3. 怎么排除自己的旧路径

物理删除再加回：298 行 `CT.clearPath(i, guide_paths[i])` 先把自己从表里摘掉，A* 结束后 305 行 `CT.enrollPath(i, ...)` 登记新路径。`getCollisionCost` 有一个 `exclude_agent` 参数能做同样的事，但局部引导没用它。没被 (a) 段登记的智能体，`clearPath` 在表里找不到自己，`body` 不变。

## 4. A* 的临时内存

- `CLOSED`：成员变量，`WINDOW × |V|` 个指针，所有智能体共用，每次搜索后按 `CLOSED_idx` 逐项清零。
- 节点池 `wspp_nodes`：成员变量，构造时预分配 10000 个，所有智能体共用；**取节点没有越界检查**。实测单次搜索最多用 4639 个（room-64-64-8），窗口更大时有越界风险。
- `OPEN`：每次搜索新建的局部 `priority_queue`。
- `wspp_node_idx`、`CLOSED_idx` 已经是 `thread_local`。

## 5. 已有的多线程

- `dist_table.cpp` 36 行：每个智能体一个 `std::async` 做 BFS（1000 个智能体就起 1000 个线程）。
- `plns.cpp` 39、54 行：`std::async` 并发跑 `--plns_num_refiners` 个 LNS，仅 `--lns` 时启用。
- `local_guide.cpp`：包含了 `<thread>` `<mutex>` `<atomic>` 却没有用到，另有"Changed to thread-local variable""Serial ... (original implementation)"等注释。**作者很可能试过把这个循环并行化，公开代码里只留下了串行版。**没有 OpenMP。

## 6. 计时输出（大算例）

命令：`build/main -m assets/maze-128-128-10.map -i assets/maze-128-128-10-random-1.scen -N 1000 -v 3 -t 30 --lg --lg_window 20`
机器：2 核 Xeon 2.1GHz 云主机，Linux，GCC 13。**在 Mac 上要重跑**：速度不同，而且 `std::shuffle` 在不同标准库下结果不同，代价数字也会不同。

```
solved  comp_time_ms: 6017  makespan: 551 (lb=516, ub=1.07)  sum_of_costs: 217579 (lb=196145, ub=1.11)  sum_of_loss: 212747
profile lg_construct_ms: 4731.2 (78.6%)  pibt_ms: 95.9 (1.6%)  other_ms: 1190.4 (19.8%)  lg_calls: 551  us_per_agent_plan: 8.59
profile-detail  lg_astar_ms: 4196.2 (88.7% of lg)  lg_table_update_ms: 535.0  lg_snapshot_copy_ms: 68.0  solve_ms: 5734.9
                agent_plans: 551000 (at_goal: 338522)  us_per_astar: 19.75  nodes_per_astar: 201.5 (max 3415)  pibt_calls: 551
```

| 1000 个智能体，窗口 20 | 总时间 | 引导构造 | 其中 A* | PIBT | 每次 A* |
|---|---|---|---|---|---|
| maze-128-128-10 | 6.0 s | 78.6% | 88.7% | 1.6% | 19.8 µs |
| room-64-64-8 | 25.3 s | 98.1% | 98.5% | 0.4% | 119.8 µs |
| random-64-64-10 | 1.2 s | 83.6% | 90.6% | 1.8% | 18.0 µs |

- 61% 的"规划"是智能体已在终点的捷径，不跑 A*。maze 上前 40% 的调用占了引导时间的 83%（每次 600–900 个 A*），最后 20% 的调用只占 2%（每次约 14 个）。
- **Mac 实测（同一命令）**：总时间 3032 ms，引导构造 93.6%，其中 A* 占 94.2%（即总时间的 88%），PIBT 1.4%，每次 A* 12.6 µs；`sum_of_costs: 216886`、`makespan: 545` 与打补丁前一致。按 88% 可并行估算，4 线程上限约 2.9 倍，8 线程约 4.4 倍。
- `other` 在这台云主机上偏大：约 0.7 秒是回溯时整份拷贝各节点保存的引导路径（只有 `--lg_save` 可视化才用得到，`set_guide_paths` 从未被调用），约 0.3 秒是距离表（1000 个线程挤在 2 核上）。同样两段在 Mac 的日志里只有约 31 和 26 毫秒，所以 Mac 上引导构造的占比会更高。

## 7. 验证

同一命令、同一 seed，加计时前后的 `result.txt` 除 `comp_time` 一行外完全相同（比较的是完整解，不只是 `sum_of_costs` 和 `makespan`）。共 6 个算例：random-32-32-10 的 400 个智能体和 maze-128-128-10 的 1000 个（各有/无 `--lg`），room-64-64-8 和 random-64-64-10 的 1000 个（有 `--lg`）。原版连跑两次结果也相同，程序是确定性的。`ctest` 5 项全过，计时开销在噪声以内。

## 8. 分批并行版（已实现）

用法：`--lg_threads T --lg_batch B`。两者都为 1（默认）时走原来的串行代码，结果与原版完全一致。代码在 `lacam/src/local_guide_parallel.cpp`，入口 `LocalGuide::construct_batched`。

做法：把需要跑 A* 的智能体按原顺序每 B 个切成一批。批内各自对**同一份**碰撞表做 A*（只读，可多线程），用 `exclude_agent` 忽略自己的旧路径，批内同伴看到的是彼此的旧路径；全批算完后在主线程按顺序把旧路径换成新路径。已在终点的智能体不进批，直接处理。B=1 时语义与原循环相同。

第 2、4 节列出的四个障碍的处理：

1. 邻接表原地打乱和共享随机数：每次搜索从不会被打乱的 `neighbor` 建一份局部列表，用自己的随机数（由 seed、调用次数、细化轮次、智能体编号决定）打乱。因此**结果只取决于批大小，与线程数和调度无关**，但与原版不逐位相同。
2. `CLOSED`、节点池、堆：每个线程一份；节点池按需增长（原串行路径也补了越界检查）。
3. 碰撞表的 `clearPath` / `enrollPath`：只在主线程的提交阶段执行。
4. 计时计数器：每线程累计，汇合后再并入 `PROF`。

线程池是常驻的（T-1 个工作线程加主线程），线程用原子计数器逐个领取智能体；批内搜索数少于 `--lg_min_parallel`（默认 16）时直接在主线程算，所以 B 小于 16 不会真正并行。

验证：(1) 默认参数下 6 个算例的完整解与原版相同；(2) 同一批大小下 1、2、4 线程的完整解相同（3 张地图 × 批大小 16、64）；(3) ThreadSanitizer 下 6 种配置（含 `--gg`、`--lg_collision_sort`、`--lg_k_step_update`、细化 2 轮）无数据竞争告警；(4) 新增单元测试 `tests/test_local_guide_parallel.cpp`，`ctest` 6 项全过。

初步结果（2 核云主机，1000 个智能体，窗口 20；maze 和 random 各 5 个场景，room 3 个）：

| 地图 | 批大小 | 2 线程相对原版 | 2 线程相对同批 1 线程 | 代价相对原版 |
|---|---|---|---|---|
| maze-128-128-10 | 16 / 64 / 256 | 1.46 / 1.50 / 1.53 | 1.48 / 1.54 / 1.61 | +0.1% / +0.6% / +6.4% |
| random-64-64-10 | 16 / 64 / 256 | 1.46 / 1.46 / 1.39 | 1.44 / 1.44 / 1.51 | +0.5% / +1.1% / +5.0% |
| room-64-64-8 | 16 / 64 | 1.83 / 1.97 | 1.78 / 1.83 | -3.6% / +4.5% |

- "相对同批 1 线程"是纯并行加速（两边做的是同一份计算）；"相对原版"还混入了分批导致搜索过程不同的影响。
- 批越大解越差：整队一批（B=1000）时 maze 的代价高出 34%（完全不用引导时高出约 61%）。16 到 64 是合理范围。
- 单线程下分批路径与原路径一样快（每次 A* 的耗时相同）。
- 复现实验：`python3 scripts/bench_lg_parallel.py --maps maze-128-128-10 room-64-64-8 random-64-64-10 --scens 1 2 3 4 5 --threads 1 2 4 8 --batches 16 64 256`，结果写入 CSV 并打印汇总表。
