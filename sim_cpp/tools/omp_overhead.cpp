// OpenMP 的固定开销和本机的并行上限（只用来解释性能数字，和模拟器无关）。
//   omp_overhead [T]        开并行区、barrier 的开销（T 线程，默认 16）；分别设 OMP_WAIT_POLICY=PASSIVE / ACTIVE 运行
//   omp_overhead scale [T...]  纯计算（整数开方）和顺序读内存两个核函数在给定线程数下（默认 1 2 4 8 16）的加速比：
//                           前者是"8 核 16 线程 + 全核频率下降"之后计算密集代码能达到的上限，后者是内存带宽的上限
// 编译：cl /O2 /openmp /EHsc /utf-8 omp_overhead.cpp；Linux 上随 sim_cpp 的 CMake 一起编译
#include <omp.h>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

using clk = std::chrono::steady_clock;
static double ms_since(clk::time_point a) { return std::chrono::duration<double, std::milli>(clk::now() - a).count(); }

static int overhead(int T) {
    const int R = 2000;
    volatile int sink = 0;
    for (int r = 0; r < 100; ++r) {
#pragma omp parallel num_threads(T)
        { sink = omp_get_thread_num(); }
    }
    auto t0 = clk::now();
    for (int r = 0; r < R; ++r) {
#pragma omp parallel num_threads(T)
        { sink = omp_get_thread_num(); }
    }
    double empty = ms_since(t0) * 1000 / R;
    auto busy = [](double us) { auto s = clk::now(); while (std::chrono::duration<double, std::micro>(clk::now() - s).count() < us) {} };
    auto t2 = clk::now();
    for (int r = 0; r < R; ++r) {
        busy(20);
#pragma omp parallel num_threads(T)
        { sink = omp_get_thread_num(); }
    }
    double gap = ms_since(t2) * 1000 / R - 20.0;
    auto t4 = clk::now();
#pragma omp parallel num_threads(T)
    {
        for (int r = 0; r < R; ++r) {
#pragma omp barrier
        }
    }
    double bar = ms_since(t4) * 1000 / R;
    std::printf("T=%d  empty region %.2f us | region after 20us serial gap %.2f us (minus gap) | barrier %.2f us\n", T, empty, gap, bar);
    return 0;
}

// 计算密集：每个线程算一段整数开方（和模拟器的 isqrt_round 同一类运算），没有共享数据
static uint64_t isqrt_work(uint64_t lo, uint64_t hi) {
    uint64_t acc = 0;
    for (uint64_t x = lo; x < hi; ++x) {
        uint64_t r = uint64_t(std::sqrt(double(x * 2654435761ULL % 1000000007ULL)));
        acc += r * r;
    }
    return acc;
}

static int scale(const std::vector<int>& threads) {
    const uint64_t N = 400000000ULL;   // 计算量（每次）
    const size_t M = size_t(1) << 26;  // 内存：64M 个 int64 = 512 MB，远大于 L3
    std::vector<int64_t> a(M);
    for (size_t i = 0; i < M; ++i) a[i] = int64_t(i);
    double base_c = 0, base_m = 0;
    std::printf("threads | compute ms  speedup | stream ms  GB/s  speedup\n");
    for (int T : threads) {
        double best_c = 1e30, best_m = 1e30;
        volatile uint64_t sink = 0;
        for (int rep = 0; rep < 3; ++rep) {
            auto t0 = clk::now();
            uint64_t s = 0;
#pragma omp parallel for num_threads(T) reduction(+ : s) schedule(dynamic, 1)
            for (int t = 0; t < 1024; ++t) s += isqrt_work(N * t / 1024, N * (t + 1) / 1024);
            sink = s;
            best_c = std::fmin(best_c, ms_since(t0));
            auto t1 = clk::now();
            int64_t m = 0;
#pragma omp parallel for num_threads(T) reduction(+ : m) schedule(static)
            for (int64_t i = 0; i < int64_t(M); ++i) m += a[size_t(i)];
            sink = uint64_t(m);
            best_m = std::fmin(best_m, ms_since(t1));
        }
        if (base_c == 0) base_c = best_c, base_m = best_m;   // 第一个线程数作基准（通常是 1）
        std::printf("%7d | %10.1f %8.2fx | %9.1f %5.1f %7.2fx\n", T, best_c, base_c / best_c, best_m, double(M) * 8 / best_m / 1e6, base_m / best_m);
    }
    return 0;
}

int main(int argc, char** argv) {
    if (argc > 1 && std::strcmp(argv[1], "scale") == 0) {
        std::vector<int> th;
        for (int i = 2; i < argc; ++i) th.push_back(std::atoi(argv[i]));
        if (th.empty()) th = {1, 2, 4, 8, 16};
        return scale(th);
    }
    return overhead(argc > 1 ? std::atoi(argv[1]) : 16);
}
