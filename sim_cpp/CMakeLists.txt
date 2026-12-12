# Linux / macOS 构建（Windows 用 build.bat）。
#   cmake -S sim_cpp -B sim_cpp/build-linux -DCMAKE_BUILD_TYPE=Release && cmake --build sim_cpp/build-linux -j
# 编译器：GCC、Clang、Intel oneAPI（icpx）都可以，用 -DCMAKE_CXX_COMPILER=icpx 等选择。
# 浮点规则和 MSVC 的 /fp:precise 相同：不重排运算、不把乘加合并成 FMA（-ffp-contract=off）；
# Intel 编译器默认是快速浮点模式，这里改成 -fp-model=precise。定点版（--fixed）只用整数和正确舍入的 sqrt，
# 所以和编译选项无关；浮点版要和 Python 逐位一致，才需要这些选项（数学库不同时浮点版本来就可能不同）。
cmake_minimum_required(VERSION 3.16)
project(sim_cpp CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()
# -O2（和 MSVC 的 /O2 对应），不加 -DNDEBUG：保留 assert（FxHot 的 int32 溢出检查）
set(CMAKE_CXX_FLAGS_RELEASE "-O2")
# 对照实验：-DSIM_FP_FAST=ON 用激进的浮点优化（允许重排、合并乘加、按本机指令集），看定点版是否仍逐位不变
option(SIM_FP_FAST "aggressive floating-point optimization (cross-flag determinism experiment)" OFF)
# 对照版的目标指令集（-march=…）：本机编译本机跑用 native；在登录节点编译、到计算节点跑时写计算节点的架构（Aurora：sapphirerapids）
set(SIM_FP_FAST_ARCH "native" CACHE STRING "target -march for the SIM_FP_FAST build")

find_package(OpenMP REQUIRED)

set(FP_FLAGS)
if(SIM_FP_FAST)
  if(CMAKE_CXX_COMPILER_ID STREQUAL "IntelLLVM")
    set(FP_FLAGS -O3 -fp-model=fast -march=${SIM_FP_FAST_ARCH})
  else()
    set(FP_FLAGS -O3 -ffast-math -march=${SIM_FP_FAST_ARCH})
  endif()
elseif(CMAKE_CXX_COMPILER_ID STREQUAL "IntelLLVM")
  set(FP_FLAGS -fp-model=precise -ffp-contract=off)
elseif(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
  set(FP_FLAGS -ffp-contract=off -fno-fast-math)
endif()

add_executable(sim_cpp
  src/main.cpp src/world.cpp src/pathing.cpp src/scenario.cpp src/navmesh.cpp src/terrain.cpp src/bench.cpp
  src/fx/fxpath.cpp src/fx/fxterrain.cpp src/fx/fxworld.cpp src/fx/fxrun.cpp)
target_compile_options(sim_cpp PRIVATE ${FP_FLAGS} -Wall)
target_link_libraries(sim_cpp PRIVATE OpenMP::OpenMP_CXX)

# 本机并行上限的校准测试（纯计算循环、顺序读内存）
add_executable(omp_overhead tools/omp_overhead.cpp)
target_compile_options(omp_overhead PRIVATE ${FP_FLAGS})
target_link_libraries(omp_overhead PRIVATE OpenMP::OpenMP_CXX)
