#include "pathing.hpp"

#include <cmath>
#include <tuple>

#include "pyfloat.hpp"

namespace {
constexpr double EPS = 1e-6;
constexpr double CORNER_PAD = 1e-3;

inline double pdist(Pt a, Pt b) {   // 和 Python 版 pathing._dist 相同：只用 − × + sqrt
    double dx = a.x - b.x, dy = a.y - b.y;
    return std::sqrt(dx * dx + dy * dy);
}

// 线段 a→b 是否穿过矩形内部（贴边不算）。Liang–Barsky。
bool seg_hits_rect(double ax, double ay, double bx, double by, const Rect& r) {
    double x0 = r.x0 + EPS, y0 = r.y0 + EPS, x1 = r.x1 - EPS, y1 = r.y1 - EPS;
    double dx = bx - ax, dy = by - ay;
    double t0 = 0.0, t1 = 1.0;
    const double ps[4] = {-dx, dx, -dy, dy};
    const double qs[4] = {ax - x0, x1 - ax, ay - y0, y1 - ay};
    for (int k = 0; k < 4; ++k) {
        double p = ps[k], q = qs[k];
        if (p == 0.0) {
            if (q < 0.0) return false;
        } else {
            double t = q / p;
            if (p < 0.0) {
                if (t > t1) return false;
                if (t > t0) t0 = t;
            } else {
                if (t < t0) return false;
                if (t < t1) t1 = t;
            }
        }
    }
    return t1 - t0 > EPS;
}

bool inside(double x, double y, const Rect& r) {
    return r.x0 + EPS < x && x < r.x1 - EPS && r.y0 + EPS < y && y < r.y1 - EPS;
}
}  // namespace

bool Pathfinder::clear(Pt a, Pt b, const std::vector<Rect>& inf) {
    for (const Rect& r : inf)
        if (seg_hits_rect(a.x, a.y, b.x, b.y, r)) return false;
    return true;
}

const Pathfinder::Graph& Pathfinder::graph(double rad) {
    auto it = cache_.find(rad);
    if (it != cache_.end()) return it->second;
    Graph g;
    for (const Rect& r : rects_) g.inf.push_back({r.x0 - rad, r.y0 - rad, r.x1 + rad, r.y1 + rad});
    double bx0 = bounds_.x0 + rad, by0 = bounds_.y0 + rad, bx1 = bounds_.x1 - rad, by1 = bounds_.y1 - rad;
    for (const Rect& r : g.inf) {
        const Pt corners[4] = {{r.x0 - CORNER_PAD, r.y0 - CORNER_PAD}, {r.x1 + CORNER_PAD, r.y0 - CORNER_PAD},
                               {r.x0 - CORNER_PAD, r.y1 + CORNER_PAD}, {r.x1 + CORNER_PAD, r.y1 + CORNER_PAD}};
        for (const Pt& c : corners) {
            if (!(bx0 <= c.x && c.x <= bx1 && by0 <= c.y && c.y <= by1)) continue;
            bool in_any = false;
            for (const Rect& o : g.inf)
                if (inside(c.x, c.y, o)) { in_any = true; break; }
            if (!in_any) g.nodes.push_back(c);
        }
    }
    size_t n = g.nodes.size();
    g.adj.assign(n, {});
    for (size_t i = 0; i < n; ++i)
        for (size_t j = i + 1; j < n; ++j)
            if (clear(g.nodes[i], g.nodes[j], g.inf)) {
                double d = pdist(g.nodes[i], g.nodes[j]);
                g.adj[i].push_back({int(j), d});
                g.adj[j].push_back({int(i), d});
            }
    return cache_.emplace(rad, std::move(g)).first->second;
}

std::vector<Pt> Pathfinder::path(Pt start, Pt goal, double rad) {
    const Graph& g = graph(rad);
    if (clear(start, goal, g.inf)) return {goal};
    int n = int(g.nodes.size());
    int S = n, G = n + 1;
    std::vector<Pt> pts = g.nodes;
    pts.push_back(start);
    pts.push_back(goal);
    auto h = [&](int i) { return pdist(pts[i], goal); };
    std::vector<std::pair<int, double>> start_edges;
    for (int i = 0; i < n; ++i)
        if (clear(start, g.nodes[i], g.inf)) start_edges.push_back({i, pdist(g.nodes[i], start)});
    std::vector<char> goal_vis(n, 0);
    for (int i = 0; i < n; ++i) goal_vis[i] = clear(g.nodes[i], goal, g.inf) ? 1 : 0;
    std::vector<double> dist(n + 2, py::inf);
    std::vector<int> prev(n + 2, -1);
    dist[S] = 0.0;
    using Item = std::tuple<double, double, int>;   // (f, g, 节点)，和 Python 元组同样按字典序比较
    std::vector<Item> heap{Item(h(S), 0.0, S)};
    while (!heap.empty()) {
        auto [f, gg, u] = py::heappop(heap);
        (void)f;
        if (u == G) break;
        if (gg > dist[u]) continue;
        std::vector<std::pair<int, double>> nbrs = (u == S) ? start_edges : g.adj[u];
        if (u < n && goal_vis[u]) nbrs.push_back({G, h(u)});
        for (auto& [v, w] : nbrs) {
            double ng = gg + w;
            if (ng < dist[v] - 1e-12) {
                dist[v] = ng;
                prev[v] = u;
                py::heappush(heap, Item(ng + h(v), ng, v));
            }
        }
    }
    if (prev[G] == -1) return {goal};
    std::vector<Pt> out;
    for (int u = G; u != S; u = prev[u]) out.push_back(pts[u]);
    return std::vector<Pt>(out.rbegin(), out.rend());
}
