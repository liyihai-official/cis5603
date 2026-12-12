// 真实地形：导航网格 + 单位与地形边界的碰撞（sc2_pathing/sim/terrain.py 的移植）。
// Python 版 push_out 的按方框缓存 / 包围盒快速排除只影响速度、结果逐位相同，这里先写直接版本。
#pragma once
#include <filesystem>
#include <memory>
#include <string>
#include <unordered_map>
#include <vector>

#include "navmesh.hpp"

class Terrain {
public:
    explicit Terrain(const Grid& base);
    static std::shared_ptr<Terrain> from_file(const std::filesystem::path& path);   // port_data/maps/<地图>.txt
    void set_rects(const std::vector<Rect>& rects);                        // 盖上建筑占地，整张重建
    // 把圆推回可走一侧，离墙至少 半径 − slop（x、y 原地修改）。use_cache：墙列表按查询方框缓存（结果相同）
    void push_out(double& x, double& y, double r_unit, double slop, bool use_cache = true) const;
    const NavMesh& mesh() const { return *mesh_; }
    struct Wall { double ax, ay, bx, by; };
    const std::vector<Wall>& walls() const { return walls_; }

    int w = 0, h = 0;
    int version = 0;   // 地图每变一次加 1：单位缓存的走廊随之作废

private:
    void build();
    void walls_near(double x, double y, double r, std::vector<int>& out) const;

    Grid base_;
    std::vector<Rect> rects_;
    std::unique_ptr<NavMesh> mesh_;
    std::vector<Wall> walls_;
    std::vector<std::vector<int>> hash_;   // 稠密格子，下标偏移 2（墙登记的格子范围是 [-1, w+1]）
    int hw_ = 0, hh_ = 0;
    // walls_near 的结果只取决于查询方框覆盖的格子（4 个取整边界），按方框缓存：集合和顺序都相同
    mutable std::unordered_map<unsigned long long, std::vector<int>> near_cache_;
};
