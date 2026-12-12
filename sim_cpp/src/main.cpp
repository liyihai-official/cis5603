// sim_cpp：SC2 寻路 / 推挤复现模拟器的 C++ 版。
//
// 用法：
//   sim_cpp run <场景目录或文件> --out <输出目录> [--map 地图名] [--only 名字片段]
//     场景来自 sc2_pathing/port_data/scenarios/，地图网格来自同级的 port_data/maps/；
//     输出写到 <输出目录>/<data_groups|data_enemy>/<采集文件名>_traj.csv，和 Python 版 data_sim/ 的布局相同，
//     可以直接交给 sc2_pathing/check_port.py 验收。
//   sim_cpp bench [--quick] [--reps 3] [--label 名字] [--compare 结果.json] [--dump 目录] [--only 场景 ...]
//                     [--size 6400 ...] [--loops N]
//     性能基准（和 sc2_pathing/bench.py 相同的场景和计时），结果写到 sim_cpp/bench_results/。
//   sim_cpp selftest
//     打印 random.Random(1) 的前几个 getrandbits(32) 和 shuffle(range(10)) 的结果，和 Python 比对。
// run / bench 都可以加 --naive：关掉全部只影响速度的优化（逐对检查的直接版本），用于 A/B 和排错。
// run / bench 都可以加 --fixed：用定点版（src/fx/，Q12 整数，没有浮点）代替浮点版。
// 定点版的并行：--threads N（OpenMP；逐位不变的阶段并行，碰撞仍按全局顺序串行），
//   --colored（碰撞改用分块着色顺序，可以并行；不同线程数逐位相同，但和全局顺序的结果不同 = 模型变化）。
// run --jitter SEED：每个单位的起点在 x、y 上各随机挪 −1/0/+1 个 1/4096（定点版），用来测噪声带。
// bench --scale：扩展性测试的大世界（tile_cross / tile_mixed，3200~51200 个单位）；--threads 1 2 4 8 16 依次跑。
#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <filesystem>
#include <string>
#include <vector>

#include "bench.hpp"
#include "fx/fxrun.hpp"
#include "platform.hpp"
#include "pyrandom.hpp"
#include "scenario.hpp"

namespace fs = std::filesystem;

static int usage() {
    std::fprintf(stderr,
                 "usage: sim_cpp run <scenario.json|dir> --out <dir> [--map NAME] [--only substr] [--naive] [--fixed]\n"
                 "                   [--threads N] [--colored] [--par-min N] [--jitter SEED]      (these need --fixed)\n"
                 "       sim_cpp bench [--quick | --scale | --army [--map NAME]] [--reps N] [--label L] [--compare F.json] [--dump DIR] [--only CASE...]\n"
                 "                     [--size N... | --sizes N...] [--loops N] [--naive] [--fixed] [--colored] [--threads N...]\n"
                 "       sim_cpp selftest\n");
    return 2;
}


static void set_naive() {
    g_opt.grid = g_opt.share_pairs = g_opt.across_loops = g_opt.static_memo = g_opt.wall_cache = false;
}

// 可执行文件所在的目录（基准结果默认写到它上一级的 bench_results/）
static fs::path exe_dir() {
#ifdef _WIN32
    wchar_t buf[MAX_PATH];
    GetModuleFileNameW(nullptr, buf, MAX_PATH);
    return fs::path(buf).parent_path();
#else
    std::error_code ec;
    fs::path p = fs::read_symlink("/proc/self/exe", ec);
    return ec ? fs::current_path() : p.parent_path();
#endif
}

// 命令行参数一律是 UTF-8 的 std::string（Windows 上由 wmain 转换），路径用 fs::u8path 构造
using Args = std::vector<std::string>;

static int bench_main(const Args& argv) {
    const int argc = int(argv.size());
    BenchArgs a;
    fs::path root = exe_dir().parent_path();   // sim_cpp/
    a.maps_dir = root.parent_path() / "sc2_pathing" / "port_data" / "maps";
    a.out_dir = root / "bench_results";
    for (int i = 2; i < argc; ++i) {
        const std::string& s = argv[i];
        auto next = [&]() { return fs::u8path(argv[++i]); };
        auto more = [&]() { return i + 1 < argc && argv[i + 1][0] != '-'; };
        if (s == "--quick") a.quick = true;
        else if (s == "--fixed") a.fixed = true;
        else if (s == "--scale") a.scale = true;
        else if (s == "--army") a.army = true;
        else if (s == "--map" && i + 1 < argc) a.map = argv[++i];
        else if (s == "--colored") a.colored = true;
        else if (s == "--par-min" && i + 1 < argc) g_par.min_units = std::stoi(argv[++i]);
        else if (s == "--profile") g_par.profile = true;
        else if (s == "--margin" && i + 1 < argc) g_par.shared_margin = fx::from_double(std::stod(argv[++i]));
        else if (s == "--no-local") g_par.local_pairs = false;
        else if (s == "--reanchor" && i + 1 < argc) g_par.reanchor_div = std::stoi(argv[++i]);
        else if (s == "--slot-pad" && i + 1 < argc) g_par.slot_pad = std::stoi(argv[++i]);
        else if (s == "--local-frac" && i + 1 < argc) g_par.local_aff_frac = std::stoi(argv[++i]);
        else if (s == "--threads") {
            while (more()) a.threads.push_back(std::stoi(argv[++i]));
        } else if (s == "--sizes") {
            a.replace_sizes = true;
            while (more()) a.extra_sizes.push_back(std::stoi(argv[++i]));
        }
        else if (s == "--naive") set_naive();
        else if (s == "--reps" && i + 1 < argc) a.reps = std::stoi(argv[++i]);
        else if (s == "--loops" && i + 1 < argc) a.loops = std::stoi(argv[++i]);
        else if (s == "--label" && i + 1 < argc) a.label = argv[++i];
        else if (s == "--compare" && i + 1 < argc) a.compare = next();
        else if (s == "--dump" && i + 1 < argc) a.dump_dir = next();
        else if (s == "--maps" && i + 1 < argc) a.maps_dir = next();
        else if (s == "--out-dir" && i + 1 < argc) a.out_dir = next();
        else if (s == "--only") {
            while (more()) a.only.push_back(argv[++i]);
        } else if (s == "--size") {
            while (more()) a.extra_sizes.push_back(std::stoi(argv[++i]));
        } else return usage();
    }
    return run_bench(a);
}

static int selftest() {
    PyRandom r(1);
    std::printf("getrandbits(32):");
    for (int i = 0; i < 5; ++i) std::printf(" %u", r.getrandbits(32));
    std::vector<int> v{0, 1, 2, 3, 4, 5, 6, 7, 8, 9};
    PyRandom(1).shuffle(v);
    std::printf("\nshuffle(range(10)):");
    for (int x : v) std::printf(" %d", x);
    std::printf("\n");
    return 0;
}

static int real_main(const Args& argv) {
    const int argc = int(argv.size());
    // OpenMP 工作线程在并行区之间的等待方式（用户自己设了就不动；必须在 OpenMP 运行库初始化之前设）。
    // 实测（MSVC OpenMP，16 线程）：被动等待（PASSIVE，睡眠）每次开并行区约 22 µs、每次 barrier 约 17 µs；
    // 自旋等待（ACTIVE）约 2.7 µs / 2.3 µs，但自旋的线程会抢主线程所在的物理核，串行段变慢。
    //   全局 (i, j) 碰撞顺序：每轮有一大段串行碰撞 → PASSIVE（ACTIVE 慢 15~25%）
    //   分块着色顺序（--colored）：几乎全是并行段，同步点多 → ACTIVE（快 16~39%）
    bool colored_flag = false;
    for (int i = 1; i < argc; ++i) colored_flag = colored_flag || argv[i] == "--colored";
    platform::set_env_if_unset("OMP_WAIT_POLICY", colored_flag ? "ACTIVE" : "PASSIVE");
    if (argc >= 2 && argv[1] == "selftest") return selftest();
    if (argc >= 2 && argv[1] == "bench") return bench_main(argv);
    if (argc < 3 || argv[1] != "run") return usage();
    fs::path src = fs::u8path(argv[2]), out;
    std::string map_filter, only;
    bool fixed = false, naive = false;
    int jitter = 0;
    for (int i = 3; i < argc; ++i) {
        const std::string& a = argv[i];
        if (a == "--out" && i + 1 < argc) out = fs::u8path(argv[++i]);
        else if (a == "--map" && i + 1 < argc) map_filter = argv[++i];
        else if (a == "--only" && i + 1 < argc) only = argv[++i];
        else if (a == "--naive") set_naive(), naive = true;
        else if (a == "--fixed") fixed = true;
        else if (a == "--threads" && i + 1 < argc) g_par.threads = std::stoi(argv[++i]);
        else if (a == "--colored") g_par.colored = true;
        else if (a == "--par-min" && i + 1 < argc) g_par.min_units = std::stoi(argv[++i]);
        else if (a == "--margin" && i + 1 < argc) g_par.shared_margin = fx::from_double(std::stod(argv[++i]));
        else if (a == "--no-local") g_par.local_pairs = false;
        else if (a == "--reanchor" && i + 1 < argc) g_par.reanchor_div = std::stoi(argv[++i]);
        else if (a == "--local-frac" && i + 1 < argc) g_par.local_aff_frac = std::stoi(argv[++i]);
        else if (a == "--jitter" && i + 1 < argc) jitter = std::stoi(argv[++i]);
        else return usage();
    }
    if (out.empty()) return usage();
    if ((g_par.threads > 1 || g_par.colored || jitter) && !fixed) {
        std::fprintf(stderr, "--threads / --colored / --jitter need --fixed\n");
        return 2;
    }
    if (g_par.colored && naive) {
        std::fprintf(stderr, "--colored needs the spatial grid; it cannot be combined with --naive\n");
        return 2;
    }
    std::vector<fs::path> files;
    if (fs::is_directory(src)) {
        for (auto& e : fs::directory_iterator(src))
            if (e.path().extension() == ".json") files.push_back(e.path());
        std::sort(files.begin(), files.end());
    } else {
        files.push_back(src);
    }
    int ran = 0, failed = 0;
    long long loops = 0;
    auto t0 = std::chrono::steady_clock::now();
    for (const fs::path& f : files) {
        try {
            Scenario sc = load_scenario(f);
            if (!only.empty() && sc.name.find(only) == std::string::npos) continue;
            if (!map_filter.empty() && sc.map != map_filter) continue;
            std::shared_ptr<Terrain> terrain;
            if (sc.map != "Flat64") terrain = get_terrain(f.parent_path().parent_path() / "maps", sc.map);
            std::string ref = sc.reference;   // data_sim/<data_groups|data_enemy>/<文件名>
            const std::string prefix = "data_sim/";
            if (ref.compare(0, prefix.size(), prefix) == 0) ref = ref.substr(prefix.size());
            loops += fixed ? run_scenario_fx(sc, out / fs::u8path(ref), terrain, jitter)
                           : run_scenario(sc, out / fs::u8path(ref), terrain);
            ++ran;
        } catch (const std::exception& e) {
            ++failed;
            std::fprintf(stderr, "[fail] %s: %s\n", f.u8string().c_str(), e.what());
        }
    }
    double secs = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    std::printf("ran %d scenarios (%lld loops) in %.2fs; failed %d\n", ran, loops, secs, failed);
    return failed ? 1 : 0;
}
#ifdef _WIN32
int wmain(int argc, wchar_t** argv) {
    Args args;
    for (int i = 0; i < argc; ++i) args.push_back(std::filesystem::path(argv[i]).u8string());
    return real_main(args);
}
#else
int main(int argc, char** argv) { return real_main(Args(argv, argv + argc)); }
#endif