// 定点版平地寻路：膨胀矩形的可见图 + A*（结构和 pathing.cpp 相同，全部整数；线段裁剪用精确分数）。
#pragma once
#include <map>
#include <vector>

#include "fx.hpp"

struct FPt {
    fx::q x = 0, y = 0;
    bool operator==(const FPt& o) const { return x == o.x && y == o.y; }
};
struct FRect {
    fx::q x0, y0, x1, y1;
};

class FxPathfinder {
public:
    FxPathfinder() = default;
    FxPathfinder(const std::vector<FRect>& rects, const FRect& bounds) : rects_(rects), bounds_(bounds) {}
    std::vector<FPt> path(FPt start, FPt goal, fx::q rad);   // 不含起点；找不到路时 {goal}
    // 先建好这个半径的可见图。所有半径都建好之后 path() 只读，可以多线程同时调用
    void prepare(fx::q rad) { graph(rad); }

private:
    struct Graph {
        std::vector<FRect> inf;
        std::vector<FPt> nodes;
        std::vector<std::vector<std::pair<int, fx::q>>> adj;
    };
    const Graph& graph(fx::q rad);
    static bool clear(FPt a, FPt b, const std::vector<FRect>& inf);
    std::vector<FRect> rects_;
    FRect bounds_{0, 0, 0, 0};
    std::map<fx::q, Graph> cache_;
};
