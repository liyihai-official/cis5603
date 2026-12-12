// 平地寻路：在按单位半径膨胀的矩形障碍上建可见图 + A*（sc2_pathing/sim/pathing.py 的逐行移植）。
#pragma once
#include <map>
#include <vector>

struct Pt {
    double x, y;
    bool operator==(const Pt& o) const { return x == o.x && y == o.y; }
};

struct Rect {
    double x0, y0, x1, y1;
};

class Pathfinder {
public:
    Pathfinder() = default;
    Pathfinder(const std::vector<Rect>& rects, const Rect& bounds) : rects_(rects), bounds_(bounds) {}
    // 路点列表（不含起点，最后一个是终点）；找不到路时返回 {goal}
    std::vector<Pt> path(Pt start, Pt goal, double rad);

private:
    struct Graph {
        std::vector<Rect> inf;
        std::vector<Pt> nodes;
        std::vector<std::vector<std::pair<int, double>>> adj;
    };
    const Graph& graph(double rad);
    static bool clear(Pt a, Pt b, const std::vector<Rect>& inf);

    std::vector<Rect> rects_;
    Rect bounds_{0, 0, 0, 0};
    std::map<double, Graph> cache_;   // Python 按 round(rad, 4) 缓存；场景里的半径两两相差远大于 1e-4，按原值等价
};
