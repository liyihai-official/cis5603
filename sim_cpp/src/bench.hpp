#pragma once
#include <filesystem>
#include <string>
#include <vector>

#include "scenario.hpp"

struct BenchArgs {
    bool quick = false;
    bool fixed = false;                    // 定点版 FxWorld（同样的场景，输入转成 Q12）
    bool scale = false;                    // 扩展性测试：tile_cross / tile_mixed，3200~51200 个单位
    bool army = false;                     // 真实地图上的多支部队：map_army / map_war，800~12800 个单位
    std::string map = "ThunderbirdLE";     // map_army / map_war 用的地图
    bool colored = false;                  // 定点版的碰撞用分块着色顺序（可并行）
    bool replace_sizes = false;            // --size 替换默认规模（而不是追加）
    std::vector<int> threads;              // 依次用这些线程数跑（空 = 1）
    int reps = 3;
    int loops = 0;                         // 0 = 和 bench.py 相同的计时 loop 数
    std::string label = "cpp";
    std::filesystem::path compare;         // 对比用的结果 JSON（Python 或 C++ 的都行）
    std::filesystem::path dump_dir;        // 写出每个点跑完后的位置，供逐位比对
    std::filesystem::path maps_dir;        // port_data/maps
    std::filesystem::path out_dir;         // 结果 JSON 写到这里
    std::vector<std::string> only;
    std::vector<int> extra_sizes;          // 额外规模（如 6400、12800）
};

int run_bench(const BenchArgs& a);
