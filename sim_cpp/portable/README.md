# 可移植测试包（Linux / Aurora）

在别的机器上做两件事：

1. **跨平台逐位一致**：Linux 上用 Intel oneAPI（icpx）和 GCC 编译，把定点版的输出和 Windows / MSVC 上的参考结果逐字节比较（242 个对照场景、16 个标准基准点、扩展性测试的状态哈希）。浮点版也比一次作为对照；另外编一份激进浮点优化的对照版（`-O3 -ffast-math -march=…`，icpx 用 `-fp-model=fast`），看定点版是否仍不变
2. **多核扩展性**：强扩展（51200、409600 个单位）、弱扩展（每线程 3200 个单位）、最好的串行版、本机上限校准（纯计算循环和顺序读内存），在 Aurora 一个节点的 102 个可用物理核上测到 102 线程

整个过程不需要把任何账号、密码或一次性口令交给别人：上传、提交作业、取回结果都由你自己在终端里完成。

## 包里有什么

| 文件 | 作用 |
|---|---|
| `build.sh` | 编译 icpx 和 GCC 两个版本（`sim_cpp/build-icpx/`、`sim_cpp/build-gcc/`），外加第一个可用编译器的激进浮点优化对照版（`build-icpx-fast/`；Aurora 上目标架构固定为计算节点的 sapphirerapids） |
| `verify.sh` | 逐位一致检查，结果写 `verify_summary.txt / .json` |
| `scale.sh` | 扩展性测试，结果是若干基准 JSON 和 `ceiling.txt` |
| `hwinfo.sh` | 记录 CPU、NUMA、编译器、OpenMP 环境 |
| `job_verify.pbs` | Aurora 作业：所有编出来的版本的逐位一致检查（debug 队列，≤ 50 分钟） |
| `job_scale.pbs` | Aurora 作业：两个编译器的扩展性测试（capacity 队列，≤ 3 小时） |
| `reference/` | Windows / MSVC 参考结果的 SHA-256 清单和状态哈希 |
| `make_kit.ps1` | （Windows 上）重新打包 |

## 预期结果（在 WSL 的 Ubuntu / GCC 15 上预演过）

| 构建 | 定点版：242 个场景（全局 / 着色 × 1 / N 线程）、16 个基准点、状态哈希 | 浮点版 242 个场景 |
|---|---|---|
| GCC 15，`-O2 -ffp-contract=off` | 全部相同 | 242 相同 |
| GCC 15，`-O3 -ffast-math -march=native` | 全部相同 | 94 相同、148 不同 |

浮点版在严格的浮点规则下也能和 MSVC 一致（它不调用 pow / exp 之类结果随数学库而变的函数），但只要允许编译器重排运算就会变；定点版不受影响。Aurora 上要看的是 Intel 编译器和另一种 CPU（Xeon Max）是否同样如此。

## 在 Aurora 上的步骤

以下 `<用户名>`、`<项目名>`、`<目录>` 换成你自己的。登录时输入 MobilePASS+ 的口令。

1. 上传测试包（在你自己的电脑上）：

   ```
   scp sim_kit_<日期>.tar.gz <用户名>@aurora.alcf.anl.gov:/lus/flare/projects/<项目名>/<目录>/
   ```

2. 登录、解包、编译（登录节点即可，几分钟）：

   ```
   ssh <用户名>@aurora.alcf.anl.gov
   cd /lus/flare/projects/<项目名>/<目录>
   tar xzf sim_kit_<日期>.tar.gz
   bash sim_cpp/portable/build.sh
   ```

   正常会看到 `OK: build-icpx/...`、`OK: build-icpx-fast/...` 和 `OK: build-gcc/...`。编译失败就把输出发给我。

3. 先提交逐位一致检查（在解包的这一层目录提交，作业要从项目目录提交，不要在 home 里）：

   ```
   qsub -A <项目名> sim_cpp/portable/job_verify.pbs
   qstat -u <用户名>
   ```

   结束后同一目录下会有 `results_verify_<时间>.tar.gz`；`cat results_verify_*/icpx/verify_summary.txt` 可以直接看结论。

4. 再提交扩展性测试：

   ```
   qsub -A <项目名> sim_cpp/portable/job_scale.pbs
   ```

   capacity 队列可能要排队。只想先测一个编译器：`qsub -A <项目名> -v COMPILERS=icpx sim_cpp/portable/job_scale.pbs`。

5. 把两个结果包下载回来（在你自己的电脑上），交给我分析：

   ```
   scp <用户名>@aurora.alcf.anl.gov:/lus/flare/projects/<项目名>/<目录>/results_*.tar.gz .
   ```

## 设置说明

- **线程绑定**：Aurora 每个节点 2 个插槽 × 52 个物理核，0 号和 52 号核留给系统，可用 102 个。作业里设 `OMP_PLACES="{1}:51:1,{53}:51:1"`（每个物理核一个线程）、`OMP_PROC_BIND=close`（先排满插槽 0 的 51 个核，再到插槽 1）；扩展性作业最后再用 `spread`（两个插槽一开始就都用上）测一次 tile_cross 作对照
- **HBM**：每颗 CPU 有 64 GB HBM（flat 模式，NUMA 节点 2、3）。扩展性作业在 102 线程下把 409600 个单位的 tile_cross 再用 HBM 跑一次（`numactl --interleave=2,3`）
- **队列**：debug 队列的节点不独占（别人的作业可能同时在跑），只用来做逐位一致检查；计时用 capacity 队列
- **编译选项**：CMake 里 `-O2`，浮点不重排、不合并乘加（icpx 用 `-fp-model=precise`）。定点版只用整数和正确舍入的 sqrt，结果本来就不依赖这些选项
- 以上 Aurora 细节来自 ALCF 文档（2026-11 查阅：Running Jobs on Aurora、Getting Started、Compiling and Linking）；如果文档更新了（队列名、保留核），以文档为准
