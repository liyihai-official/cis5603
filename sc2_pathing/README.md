# SC2 寻路 ground truth 采集 + 复现模拟器

> 这个仓库只收录了代码和少量结果文件。文中提到的"笔记"、游戏数据（导出的地图、单位 XML）、原始轨迹（`data*/`）和模拟器输出（`data_sim/`）都没有收录，原因见仓库根目录的 README。

## 交互沙盒（亲手操作复现出来的寻路）
```powershell
.\.venv\Scripts\python.exe sc2_pathing\sandbox.py
.\.venv\Scripts\python.exe sc2_pathing\sandbox.py --map ThunderbirdLE
```
- F9 在平地和 7 张天梯图之间切换；M 显示 CDT 导航网格（蓝 = 内部边，橙 = 地形边界）；真实地图上放水晶塔会重建导航网格（约 0.2 秒）
- 视图 y 轴向上，和游戏小地图方向一致
- 左键框选（单击选一个，双击选同类型，Shift 追加），右键移动（自动判断保持阵型 / 汇聚，顶部会提示），H 坚守，S 停止
- Tab 切换操控阵营（蓝 = 玩家 1，红 = 玩家 2），可以测敌我推挤
- 左侧面板或数字键 1~9 选单位类型，Q 放单位（Shift 放 3×3），W 放水晶塔（右键删），E 删除，Esc 回到选择
- 空格暂停，`.` 单步，`+`/`-` 调速度（基准是 Faster 速度 22.4 loop/秒），滚轮缩放，中键平移
- P 显示路径，R 显示状态圈（白 = 移动，黄 = Hold，青 = 回位中；青线 = 被推开后离原位），G 网格
- 预设：F5 空地、F6 2 格缺口墙、F7 4 格缺口墙、F8 Hold 方阵（小狗绕开，雷兽挤穿）
- 规则和对照用的模拟器是同一份代码（`sim/`），改模拟器沙盒会自动跟着变；68 个单位约 130 步/秒，够实时
- 还没有：真实地图地形（只有平地 + 水晶塔）。闲置的敌方寡妇雷会躲开站定的敌军（规则见下）

## 复现模拟器（`sim/`）
```powershell
py -3.12 sc2_pathing\sim_compare.py                    # 全部已采集场景（种子 11）对照，写 sim_report.md
py -3.12 sc2_pathing\sim_compare.py --plot hold_push   # 只跑含关键字的场景，并画真实/模拟轨迹叠加图（data_sim/*_overlay.png）
py -3.12 sc2_pathing\sim_determinism.py                # 两个独立进程各跑一次，逐位比对
.\.venv\Scripts\python.exe sc2_pathing\sc2_perf.py --n 400 --scenario cross   # SC2 每 loop 耗时（N 只小狗，move / cross）
.\.venv\Scripts\python.exe sc2_pathing\sc2_perf_air.py --n 150 --scenario attack   # 航母大群（move / attack），Flat128
.\.venv\Scripts\python.exe sc2_pathing\sc2_perf_battle.py --n 400   # 混编大军对打（每方 N 个，地面 + 空军），Flat128
.\.venv\Scripts\python.exe sc2_pathing\sc2_perf_path.py --map ThunderbirdLE --n 400 --cmd group   # 真实地图大群寻路（--map Flat128 对照，--cmd individual）
py -3.12 sc2_pathing\analyze_path_perf.py -v           # 下指令尖峰、移动途中的周期尖峰
py -3.12 sc2_pathing\summarize_perf.py                 # 汇总 data_perf/
.\.venv\Scripts\python.exe sc2_pathing\sc2_block_test.py --n 200   # 堵路实验（--no-block 是对照），data_block/
py -3.12 sc2_pathing\analyze_block.py                  # 每只单位堵路后多久改道
.\.venv\Scripts\python.exe sc2_pathing\sc2_raw_coords.py   # 采未取整的原始坐标（data_raw/）
py -3.12 sc2_pathing\coord_precision.py --raw          # 坐标 / 位移 / 朝向是不是 1/2^k 的倍数（不带 --raw 扫已有轨迹）
```
### 性能基准与移植验收
```powershell
py -3.12 sc2_pathing\bench.py                          # 性能基准（平地 100~3200、真实地图 48~800），每点 3 次取中位数（--reps），写 bench_results/
py -3.12 sc2_pathing\bench.py --compare sc2_pathing\bench_results\bench_20261124_122835_python-baseline.json   # 和基线比
py -3.12 sc2_pathing\export_scenarios.py               # 242 个对照场景导出成语言无关的 JSON（port_data/）
py -3.12 sc2_pathing\check_port.py <输出目录>          # 验收另一个实现：缺行、和 Python 版的差、实测误差是否变差
py -3.12 sc2_pathing\perturb_noise.py count:n48,eidle --seeds 5   # 噪声基线：起点挪 ±1/4096 时类别误差的变化范围
```
- `port_data/scenarios/*.json`：每个场景的地图、边界、矩形障碍、单位（类型参数、阵营、初始位置）、按顺序的指令（哪个 loop、哪些单位、move / hold、目标）、起止 loop，以及 Python 参照输出和 SC2 实测的路径。字段说明见 `export_scenarios.py` 开头
- `port_data/maps/*.txt`：真实地图的可走网格（第一行"宽 高"，之后每行一个 y，'1' = 可走）；`port_data/constants.json`：全部规则常数和单位表
- 新实现的输出和 `data_sim/` 同格式（至少 loop, tag, x, y），放在 `<输出目录>/data_groups|data_enemy/<采集文件名>_traj.csv`
- 验收：差 ≤ 1e-4 算和 Python 版一致；按类别的实测误差比 Python 版差超过 0.02 格算变差；有缺行或变差时退出码为 1。Python 自检 242/242 一致；用"每 32 loop 重算"的输出做反向测试，能抓出 11 个变差的类别
- 两次单独跑基准之间有 10~30% 的机器波动，比较优化前后要在同一进程里新旧交替跑（A/B）。`--reps` 只能压住同一轮内的噪声（离散多在 5% 以内），压不住跨时间段的整体漂移：走廊式重算之后再跑全套，代码没变的平地 / 闲置场景整体"慢了" 10~20%
- C++ 移植（单独目录 `..\sim_cpp\`，见那里的 README）：平地 + 真实地形 + 性能优化完成，**全部 242 个场景、16 个基准点（最大 3200 个单位）和 Python 版逐位一致**；比 Python（已优化）快 22~92×，平地每单位 0.2~0.6 µs、真实地图 1.2~1.8 µs；`check_port.py` 新增 `--map` 只验收某张图。为了可移植，模拟器里的 `math.dist` 和 `** 2` 已换成乘法 + sqrt（对照结果不变）
- C++ **1/4096 定点数版**（`sim_cpp/src/fx/`，`--fixed`）：换编译选项（`/fp:fast /arch:AVX2`）输出逐字节不变（浮点版 159/242 个场景变了）；`check_port.py` 39 个类别里 38 个变化 ≤ 0.02，`count:n48` +0.02，用 `perturb_noise.py` 测得这个类别对 1/4096 起点扰动本身就有 −0.04 ~ +0.09 的变化，所以不算变差；速度和浮点 C++ 持平
- C++ **确定性并行**（定点版加 OpenMP，`--threads N`、`--colored`）：不同线程数结果逐位相同；碰撞解析改用按当前位置分块着色的顺序才能并行，11 次运行的集合比较显示准确度不变；51200 个单位 16 线程 7~15 ms/loop，比最好的串行版快 3.6~4.1×。详见 `..\sim_cpp\README.md` 第五阶段
- 四项优化累计：平地 1600~3200 只约快 3.0~3.8×（每单位 20~28 µs），真实地图 48~800 只约快 2.7~4.1×（30~61 µs）；最新基准 `bench_results/bench_20261124_142159_sleep.json`
- 优化 4（静止单位休眠 + 跨 loop 复用 + 先判距离 + 推出记忆化，`SLEEP` 等 4 个开关）：A/B 1.33~2.28×（纯闲置最多），242 场景逐字节不变；睡着的单位被推动时恢复这一轮、按原顺序重做（全部场景里触发 413 次，输出仍一致）。基准新增 `flat_mixed`（3/4 闲置、1/4 从旁边走过）
- 优化 3（候选碰撞对共用，`SHARE_PAIRS`）：每 loop 只找一次、7 轮共用，单位移动超过 0.25 就当场重找；平地 A/B 快 1.57~1.76×、真实地图 1.17~1.39×，242 场景逐字节不变
- 优化 2（走廊式重算，`CORRIDOR_REUSE`）：真实地图 A/B 再快 1.45~1.73×；定期重算 99% 复用走廊；238/242 场景逐位不变，变的 4 个是 24 只小狗长距离（3 好 1 差，trip:zergling 1.67 → 1.64），`data_sim/` 和 `sim_report.md` 已更新为新参照
- 优化 1（地形碰撞缓存）：真实地图 A/B 快 1.16~1.22×，242 场景逐字节不变。之后对比的参照用 `bench_results/bench_20261124_132741_wallcache.json`（每点 3 次，离散多在 5% 以内）
- Python 基线（`bench_results/bench_20261124_122835_python-baseline.json`，单次运行）：平地每单位 48~88 µs/loop，真实地图 119~165 µs/loop（800 只 132 ms/loop）。目标参考：3000 个地面单位在真实地图上 < 44.6 ms/loop，约每单位 15 µs

- `sim/units.py`：单位表（实测半径、速度；AlliedPushPriority 来自游戏数据）
- `sim/pathing.py`：平地用：按单位半径膨胀矩形障碍的可见图 + A*
- `sim/navmesh.py`：真实地形用：网格 → 边界环 → 台阶改斜线 → 保形 Delaunay（精确整数）→ Jump and Walk + 三角形 A* + 带半径漏斗
- `sim/terrain.py`：把导航网格包成同样的寻路接口，加上单位与地形边界的碰撞；水晶塔盖进网格后重建
- `sim/world.py`：每 loop 更新。规则全部来自实测，见文件头注释和笔记"复现用的推挤规则汇总"
- `sim/scenario.py`：从采集的 meta/CSV 重建指令时刻的状态、下同样的指令、输出同格式 CSV（没下指令的单位在指令前就动了时，改从刷出单位那一刻开始模拟，到指令 loop 再下指令）
- 确定性：单位按 id 固定顺序处理，只用 + − × ÷ sqrt（IEEE 正确舍入），跨进程逐位一致；跨编译器 / 编译选项的逐位一致靠 C++ 的定点数版（SC2 自己用 1/4096，见笔记"坐标精度"）

第一版对照结果（101 个场景，平均位置误差，单位：格）：
- 1v1 迎面（友军/敌军、10 种速度组合）0.01~0.06；闲置堵口 0.13；挤 Hold 0.3；绕 Hold 0.21；阵型 0.35
- 40 个带墙场景里 39 个"穿过墙的数量"和实测一致；21 种单位挤 Hold 能否通过全部一致
- 还不准的：闲置敌军"挡久了自己走开"没实现（eidle 4.5，后来已实现，见下）；单列超车 1.1；大单位硬推 Hold 时自身的偏移（实测 3.8，模拟 ≈0）；8v8 交叉的横向偏移偏小
- 真实地形：7 张天梯图路径长度中位误差 0.13~0.27%；22 条真实长距离移动（7 张图），各图平均位置误差 1.25~2.43 格，单只雷兽 0.16~0.39 格
- 已知无法消除的差异：SC2 的三角形 A* 不保证最短，近似等长的路线上它和我们会选不同分支（三角剖分不同）
- 补测矩阵：5 种单位 0.69~1.59、混编 1.59；窄口里闲置堵口 0.11、两队对穿 0.33 都和实测一致；Hold 堵口原来 2.88、只能过 2~5 只，加上实测的接触容差 1/16（顶着 Hold 单位或地形墙时允许重叠 1/16，`sim/world.py` 的 `WALL_SLOP` / `HOLD_SLOP`）后修好
- 数量梯度 × 换种子（1~48 只小狗、3 张图、3 个种子）：SC2 自己换种子的差异随数量从 0 涨到 1.47，几乎全是"谁挤在哪"，整组重心是确定的。据此改了同向移动单位的碰撞（原来会把群体挤成一路纵队）、移动单位之间的 1/16 容差、汇聚到达半径、到达后不归位、堵住时换边绕
- 闲置敌军"走开"查清了：不是挡久了让路，而是站定约 10 loop 的单位锁定边缘 6 格内最近的敌军，被锁定的没武器闲置单位从它正背向走 5 格（13 段方向误差都 < 0.01°）；被闲置敌军挡住的单位挤约 130 loop 后原地站定。eidle 5.25 → 4.46（SC2 自己换种子差 3.75），新补的 eblock / eflee / eopen 0.01~0.40；顺带把高阶圣堂速度改成实测的 2.0156
- 单位多了以后的开销：SC2 每只在走的单位每 loop 约 5~13 µs、随数量线性增长（800 只多出 6~11 ms/loop）。模拟器原来是平方增长（400 只 111 ms/loop），改成空间网格后线性（22 ms/loop），244 个对照场景输出逐字节不变。航母大群：150 艘航母 + 1200 架小飞机进攻时 SC2 每 loop 34.9 ms（Faster 预算 44.6 ms）；空军停下后会一直慢慢互相推开，停稳前持续耗 CPU（每艘每 loop 约 60 µs）。混编大军对打 1600 个单位每 loop 28 ms：移动 / 推挤每单位约 6~8 µs，交战时约 12~19 µs，全部大致线性。最大规模：300 艘航母 + 2400 架小飞机（约 8 人全航母）每 loop 76 ms，是 Faster 预算的 1.7 倍；混编 2082 个单位交战约 39 ms。调试刷单位在约 2000 个时会被截断（规律未明）。真实地图大群寻路：单位在走时 SC2 每 3~6 loop 做一批约 8 ms 的寻路工作（单位越多越密），群体指令不共用整条路，寻路只让移动开销多 15~20%。见笔记"单位多了以后的开销"
- 堵路实验：地图一变（刷建筑堵死路线），8~400 只单位都在 1~3 loop 内同时改道，远没撞上就转向，说明是"地图变化立刻失效"，不是错开定期重算。但模拟器去掉定期重算后误差翻几倍（小狗 1.67→4.50），被推偏的单位必须定期重新对准；间隔 4~8 已到平台，保持 8
- 坐标精度：SC2 的坐标和每 loop 位移全部是 1/4096 的整数倍（定点数，12 位小数），小狗每 loop 正好走 756/4096 格。见笔记"坐标精度"
- 当前（`sim_report.md`）：各兵种长距离 0.44~1.14、混编 1.22、小狗长距离 1.64、Hold 堵口 0.69（全部 8/8）、阵型 0.20、单列跟车 0.74；数量梯度 4/8/16/24/48 只为 SC2 噪声的 2.8/2.1/1.7/1.8/2.2 倍



在 SC2 里用调试指令刷单位和障碍，下移动指令，逐 game loop 记录坐标，作为复现寻路时的对照数据。

## 环境
- SC2：`C:\Program Files (x86)\StarCraft II`（API 会自动读 `Documents\StarCraft II\ExecuteInfo.txt`）
- 地图：暴雪 Melee 地图包，放在 `StarCraft II\Maps\Melee\`（Flat32/48/64/96/128、Empty128、Simple64/96/128）
- Python：项目根目录 `.venv`（burnysc2 7.3.0）；画图用全局 `py -3.12`（自带 matplotlib）

## 用法
```powershell
.\.venv\Scripts\python.exe sc2_pathing\collect.py --list
.\.venv\Scripts\python.exe sc2_pathing\collect.py --scenario choke --mode group
.\.venv\Scripts\python.exe sc2_pathing\collect.py --scenario choke --mode individual --realtime
py -3.12 sc2_pathing\plot.py                # 画最新一次
py -3.12 sc2_pathing\formation_error.py     # 汇总所有结果的阵型偏差
```

- `--mode group`：一条 `ActionRawUnitCommand` 带全部 unit_tags，等同于框选后右键
- `--mode individual`：每个单位单独一条指令
- 注意：burnysc2 的 `unit.move()` 用的是 `MOVE_MOVE`，不在它的可合并列表里，**会被拆成逐个单位下指令**。所以 collect.py 自己拼原始指令

## 多群组实验（推挤等）
```powershell
.\.venv\Scripts\python.exe sc2_pathing\collect_groups.py --list
.\.venv\Scripts\python.exe sc2_pathing\collect_groups.py --scenario duel_speed --seed 11
py -3.12 sc2_pathing\analyze_push.py duel_speed     # 单次结果 + 轨迹图
py -3.12 sc2_pathing\summarize_push.py              # 跨种子汇总 + 确定性检查
```
- 每个场景由若干群组组成（单位类型、网格、指令 move/hold/无），每个 move 组各发一条群体指令
- **一定要加 `--seed`**：SC2 每局随机种子不同，同样的输入不指定种子会得到不同轨迹；同一种子则逐行一致
- 输出在 `data_groups/`，文件名带 `s<种子>`，CSV 多一列 `group`；移动组停下后还会多观察 96 loop，看被推开的单位是否回位
- 场景可带墙（`wall=True` 或 `wall=2`：x=0 处水晶塔墙、正中 2 格缺口；`wall=4`：4 格缺口），分析时会统计穿过墙的单位数和时刻：`hold_choke_marine / idle_choke_marine / hold_choke_zealot / idle_choke_zealot`（2 格），`hold4_ultralisk / hold4_thor / hold4_lings24 / idle4_ultralisk`（4 格）
- 阵型阈值扫描：`collect_groups.py --formation 4 3 1.6 --seed 11 [--unit ROACH]`，`py -3.12 sc2_pathing\analyze_formation.py` 计算保形系数并画 `data_groups/formation_threshold.png`
- 任意单位挤 Hold：`collect_groups.py --squeeze SIEGETANK --seed 11`（4 格缺口里 4 个 Hold 狂热者；`--holder THOR / ULTRALISK / ARCHON` 换守口单位），`py -3.12 sc2_pathing\summarize_squeeze.py` 按半径汇总谁能挤过去；meta 里会记录单位属性（Massive 等）
- 任意两种单位的 1v1 迎面：`collect_groups.py --duel ZERGLING MARINE --offset 0.3 --seed 11`（可选 REAPER / ZERGLING / GHOST / BANELING / MARINE / SCV / PROBE / DRONE），然后 `py -3.12 sc2_pathing\fit_avoidance.py` 拟合避让分配比例并画 `data_groups/fit_avoidance.png`

## 敌我推挤实验（双 bot）
```powershell
.\.venv\Scripts\python.exe sc2_pathing\collect_enemy.py --list
.\.venv\Scripts\python.exe sc2_pathing\collect_enemy.py --scenario eidle_choke_mine --seed 11
py -3.12 sc2_pathing\analyze_enemy.py      # 敌军(e*)和友军(a*)场景并排对比
```
- 玩家 2 是第二个 bot（同一个 Python 进程），和玩家 1 在同一 loop 下指令；每局要起两个 SC2 客户端，约 30 秒
- 双 bot 里关闭战争迷雾不生效，所以玩家 2 自己记录自己的单位，保存时合并；CSV 多一列 `owner`
- 为了不打起来，守口用未钻地的寡妇雷、穿口用高阶圣堂（都没有攻击）
- 锁定/躲开的专项：`eflee_d4/d6/d7/d8`（站着不动的高阶圣堂在 D 格外）、`eflee_pass`（从旁边走过）、`aflee_d4`（友军对照）、`eblock_1ht/3ht/diag`（推堵口的寡妇雷）、`eopen_1ht`（开阔地）。`eblock_back` 会让 SC2 卡住，别跑
- 输出在 `data_enemy/`。`data_enemy_contaminated/`（小狗穿口时打起来了）和 `data_enemy_fogbug/`（看不到远处敌军）是作废的早期结果

## 真实地图（CDT 导航网格）
```powershell
.\.venv\Scripts\python.exe sc2_pathing\export_map.py --all                 # 导出 7 张天梯图的网格、中立单位、query_pathing 真值
py -3.12 sc2_pathing\navmesh_check.py --all [--radius 0.375] [--plot]      # 构建导航网格并和 query_pathing 对照
.\.venv\Scripts\python.exe sc2_pathing\collect_groups.py --trip ThunderbirdLE 29.5 53.5 90.5 99.5 --seed 11 [--unit ULTRALISK --grid 1 1]
py -3.12 sc2_pathing\sim_compare.py --plot trip_                           # 真实地图上的轨迹对照
py -3.12 sc2_pathing\run_trips.py --all [--dry]                            # 每张图自动挑 3 条长路线并采集（--dry 只打印）
py -3.12 sc2_pathing\run_trips.py --all --types --mixed --chokes           # 补测矩阵：5 种单位、混编、窄口交互（可多开几路并行）
py -3.12 sc2_pathing\run_trips.py AcropolisLE --counts                     # 数量梯度：1/4/8/16/24/48 只小狗 × 种子 11/12/13（count_ 前缀）
py -3.12 sc2_pathing\count_noise.py                                        # 每种数量的 SC2 换种子噪声 vs 模拟误差（拆成重心差 / 队形差）
py -3.12 sc2_pathing\find_chokes.py --n 2 AcropolisLE EphemeronLE ...      # 自动找坡口/窄口，写 data_maps/chokes.json
py -3.12 sc2_pathing\astar_cost_experiment.py                              # 比较三种三角形 A* 代价模型
```
- 地图包：`StarCraft II\Maps\Ladder2019Season3\`（暴雪官方，EULA 同 Melee 包）
- 输出在 `data_maps/`：`<地图>.npz/.json`（导出数据）、`<地图>_navmesh.pkl`（缓存）、`<地图>_mesh.png`（--plot）
- 注意：API 的开局寻路网格只标出自己视野内的矿和气，导出时关了战争迷雾，构建时再自己盖上所有矿（2×1）、气（3×3）、瞭望塔（2×2）

## 输出（`data/`）
- `<场景>_<模式>_<时间>_traj.csv`：`loop, tag, type, x, y, facing, radius, is_idle`，从刷出开始每个 loop 一行一个单位
- `_meta.json`：指令发出的 loop、目标点、起始位置、水晶塔位置、`query_pathing` 距离、地图信息
- `_pathing.npy`：开局时的静态寻路网格 `[y][x]`（不含后刷的水晶塔）
- `_plot.png`：轨迹图 + 按真实半径画的快照

## 首批观察（Flat64，24/12 只小狗，2026-11-23）
| 场景 | group 阵型偏差 | individual 阵型偏差 | 说明 |
|---|---|---|---|
| open（间距 1.0，目标在盒外） | 0.00 | 1.42 | group 整体平移，阵型完全保持 |
| choke（同上 + 2 格缺口） | 0.05 | 1.30 | group 挤过缺口后**重新排回原阵型** |
| box_out（间距 2.0，目标在盒外） | 1.99 | 1.91 | 阵型太散时 group 也会汇聚 |
| box_in（目标在盒内） | 2.36 | 2.36 | 汇聚 |

阵型阈值后来已测出（`collect_groups.py --formation`，见笔记"群体移动：保持阵型还是汇聚"）：单位中心包围盒最长边 ≤ 约 5.2 才保持阵型。

还没搞清的：
- box_out 的 group 模式为什么比 individual 慢约 40%
- 同一场景的 individual 模式第一次跑用了 147 loop，改了指令下发顺序后是 154 loop，需要重复跑来确认结果对顺序是否敏感
