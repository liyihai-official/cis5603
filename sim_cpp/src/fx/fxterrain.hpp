// 定点版真实地形：在浮点版 Terrain / NavMesh 已经建好的拓扑（三角形、邻接、跳表、连通块）上，
// 用顶点的精确整数坐标（Q16）做全部查询：点定位、最近可走点、孤岛吸附、三角形 A*、半径收缩、漏斗、走廊式重算；
// 墙从整数顶点重新生成（Q12），推出也全部是整数运算。
// 单位坐标是 Q12，进来时 ×16 变 Q16（精确），路点出去时四舍五入回 Q12。
#pragma once
#include <memory>
#include <optional>
#include <unordered_map>
#include <utility>
#include <vector>

#include "../terrain.hpp"
#include "fxpath.hpp"

struct FxCorridor {
    std::vector<int> tris;
    std::unordered_map<int, int> index;
    std::vector<std::pair<FPt, FPt>> portals;   // Q16
    FPt goal16;                                 // Q16
};

class FxTerrain {
public:
    explicit FxTerrain(std::shared_ptr<Terrain> t);
    // 路点（Q12，不含起点）；nullopt = 不可达
    std::pair<std::optional<std::vector<FPt>>, std::shared_ptr<FxCorridor>> path_corridor(FPt start, FPt goal, fx::q rad) const;
    std::optional<std::vector<FPt>> repath(const FxCorridor& corr, FPt start) const;
    void push_out(fx::q& x, fx::q& y, fx::q r_unit, fx::q slop, bool use_cache) const;
    int locate12(FPt p) const { return locate16(p.x * 16, p.y * 16); }
    std::optional<FPt> nearest_walkable(FPt p) const;   // Q12
    std::optional<FPt> nearest_located(FPt p) const;    // Q12：最近的、中心在某个三角形里的格子中心
    int version() const { return t_->version; }
    // 本线程自上次调用以来 A* 从堆里弹出的节点数（统计用；线程局部，所以并行寻路时不用加锁）
    static long long take_astar_pops();
    fx::q w12() const { return fx::q(t_->w) * fx::ONE; }
    fx::q h12() const { return fx::q(t_->h) * fx::ONE; }

private:
    int locate16(int64_t x, int64_t y) const;
    bool contains16(int t, int64_t x, int64_t y) const;
    std::pair<std::optional<FPt>, int> snap_to_component(FPt p12, int cid) const;
    std::optional<std::vector<FPt>> path16(FPt s16, FPt g16, int64_t r16) const;
    std::pair<std::optional<std::vector<FPt>>, std::shared_ptr<FxCorridor>> corridor16(FPt s16, FPt g16, int64_t r16) const;

    std::shared_ptr<Terrain> t_;
    const NavMesh* m_;
    struct W12 { fx::q ax, ay, bx, by; };
    std::vector<W12> walls_;
    std::vector<std::vector<int>> hash_;   // 格子（1 格 = 4096），下标偏移 2
    int hw_ = 0, hh_ = 0;
    // 墙列表按查询方框缓存：每个线程一份（thread_local，见 push_out），用 uid_ 区分不同的地形对象
    unsigned long long uid_ = 0;
    void walls_near(fx::q x, fx::q y, fx::q r, std::vector<int>& out) const;
};
