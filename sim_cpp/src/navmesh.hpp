// 真实地形导航网格：网格 → 边界多边形 → 约束（保形）Delaunay → Jump and Walk + 三角形 A* + 带半径漏斗。
// sc2_pathing/sim/navmesh.py 的逐行移植。构建阶段的几何判断用精确整数（坐标 × 2^16，256 位中间结果），
// 插点顺序用和 CPython 相同的随机数（random.Random(1).shuffle），保证三角剖分和 Python 完全一样。
#pragma once
#include <array>
#include <map>
#include <memory>
#include <optional>
#include <unordered_map>
#include <utility>
#include <vector>

#include "pathing.hpp"   // Pt

using Grid = std::vector<std::vector<char>>;   // W[y][x]，1 = 可走
using IPt = std::pair<long long, long long>;   // 格点坐标（整数）

std::vector<std::vector<IPt>> extract_loops(const Grid& W);
std::vector<IPt> simplify_loop(const std::vector<IPt>& loop);

// 走廊：上次完整 A* 的三角形序列和按半径收缩好的边（repath 复用）
struct Corridor {
    std::vector<int> tris;                       // [ts, t1, ..., tg]
    std::unordered_map<int, int> index;          // 三角形 → 在 tris 里的位置
    std::vector<std::pair<Pt, Pt>> portals;      // portals[j] 是 tris[j] 和 tris[j+1] 之间的边 (left, right)
    Pt goal{0, 0};
};

class NavMesh {
public:
    NavMesh(const Grid& W, const std::vector<std::vector<IPt>>& loops);
    int locate(double x, double y) const;                       // -1 = 不在可走区域
    std::optional<Pt> nearest_walkable(double x, double y) const;
    std::optional<Pt> nearest_located(double x, double y) const;   // 最近的、中心在某个三角形里的格子中心
    // (路点, 走廊)；不可达时路点为 nullopt。走廊为 nullptr 的情况见 Python 版 path_corridor
    std::pair<std::optional<std::vector<Pt>>, std::shared_ptr<Corridor>> path_corridor(Pt start, Pt goal, double rad) const;
    std::optional<std::vector<Pt>> path(Pt start, Pt goal, double rad) const { return path_corridor(start, goal, rad).first; }
    std::optional<std::vector<Pt>> repath(const Corridor& corr, Pt start) const;   // 不在走廊里返回 nullopt

    std::vector<Pt> P;                          // 顶点（浮点，= 整数坐标 / 2^16）
    std::vector<IPt> Pi;                        // 顶点的精确整数坐标（Q16：格 × 2^16），定点版用
    const Grid& grid() const { return W_; }
    int width() const { return w_; }
    int height() const { return h_; }
    const std::vector<std::vector<int>>& jump() const { return jump_; }
    const std::vector<int>& comp() const { return comp_; }
    const std::vector<int>& comp_size() const { return comp_size_; }
    std::vector<std::array<int, 3>> tv;         // 三角形顶点（逆时针）
    std::vector<std::array<int, 3>> tn;         // tn[t][i] = 对着第 i 个顶点那条边另一侧的三角形，-1 = 约束边 / 边界
    int unrecovered = 0;

private:
    bool contains(int t, double x, double y, double eps = 1e-9) const;
    void build_jump_table();
    void build_components();
    std::pair<std::optional<Pt>, int> snap_to_component(Pt p, int cid, int max_r = 8) const;
    static std::pair<Pt, Pt> shrink(Pt left, Pt right, double rad);

    Grid W_;
    int h_ = 0, w_ = 0;
    std::vector<std::vector<int>> jump_;
    std::vector<int> comp_, comp_size_;
};

std::vector<Pt> funnel(Pt start, Pt goal, const std::vector<std::pair<Pt, Pt>>& portals);
