// 读 sc2_pathing/port_data/scenarios/*.json（格式见 sc2_pathing/export_scenarios.py 开头），跑模拟，写轨迹 CSV。
#pragma once
#include <filesystem>
#include <string>
#include <vector>

#include "world.hpp"

struct Command {
    int loop = 0;            // 在这个 loop 的 step 之前下达
    bool move = true;        // false = hold
    std::vector<int> ids;
    double tx = 0, ty = 0;
};

struct Scenario {
    std::string name, map, reference;
    Rect bounds{0, 0, 0, 0};
    std::vector<Rect> rects;
    int start_loop = 0, end_loop = 0;
    std::vector<Unit> units;
    std::vector<Command> commands;
};

Scenario load_scenario(const std::filesystem::path& file);

// 真实地图的地形（按地图名缓存，和 Python 的 _TERRAIN_CACHE 一样同一张图只建一次）；maps_dir = port_data/maps
std::shared_ptr<Terrain> get_terrain(const std::filesystem::path& maps_dir, const std::string& map);

// 跑完整个场景，把每个 loop step 之后每个单位的位置写成 CSV（loop,tag,x,y；坐标 %.17g，能逐位读回）。
// terrain 为空 = 平地。返回模拟的 loop 数。
int run_scenario(const Scenario& sc, const std::filesystem::path& out_csv, std::shared_ptr<Terrain> terrain);
