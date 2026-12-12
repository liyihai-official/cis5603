#include "fxpath.hpp"

#include <tuple>

#include "../pyfloat.hpp"   // heapq（模板，和数值类型无关）

using namespace fx;

namespace {
constexpr q CORNER_PAD = 4;   // 1e-3 格 ≈ 4/4096：拐点稍微往外放

// 精确分数 n/d（d > 0）的比较
struct Frac {
    int64_t n, d;
};
inline bool gt(Frac a, Frac b) { return a.n * b.d > b.n * a.d; }
inline bool lt(Frac a, Frac b) { return a.n * b.d < b.n * a.d; }

// 线段 a→b 是否穿过矩形内部（贴边不算：矩形每边往里缩 1 个单位，对应浮点版的 EPS）。Liang–Barsky，t 用精确分数
bool seg_hits_rect(q ax, q ay, q bx, q by, const FRect& r) {
    q x0 = r.x0 + 1, y0 = r.y0 + 1, x1 = r.x1 - 1, y1 = r.y1 - 1;
    q dx = bx - ax, dy = by - ay;
    Frac t0{0, 1}, t1{1, 1};
    const q ps[4] = {-dx, dx, -dy, dy};
    const q qs[4] = {ax - x0, x1 - ax, ay - y0, y1 - ay};
    for (int k = 0; k < 4; ++k) {
        q p = ps[k], qq = qs[k];
        if (p == 0) {
            if (qq < 0) return false;
        } else {
            Frac t = p > 0 ? Frac{qq, p} : Frac{-qq, -p};
            if (p < 0) {
                if (gt(t, t1)) return false;
                if (gt(t, t0)) t0 = t;
            } else {
                if (lt(t, t0)) return false;
                if (lt(t, t1)) t1 = t;
            }
        }
    }
    return gt(t1, t0);
}

bool inside(q x, q y, const FRect& r) { return r.x0 < x && x < r.x1 && r.y0 < y && y < r.y1; }
}  // namespace

bool FxPathfinder::clear(FPt a, FPt b, const std::vector<FRect>& inf) {
    for (const FRect& r : inf)
        if (seg_hits_rect(a.x, a.y, b.x, b.y, r)) return false;
    return true;
}

const FxPathfinder::Graph& FxPathfinder::graph(q rad) {
    auto it = cache_.find(rad);
    if (it != cache_.end()) return it->second;
    Graph g;
    for (const FRect& r : rects_) g.inf.push_back({r.x0 - rad, r.y0 - rad, r.x1 + rad, r.y1 + rad});
    q bx0 = bounds_.x0 + rad, by0 = bounds_.y0 + rad, bx1 = bounds_.x1 - rad, by1 = bounds_.y1 - rad;
    for (const FRect& r : g.inf) {
        const FPt corners[4] = {{r.x0 - CORNER_PAD, r.y0 - CORNER_PAD}, {r.x1 + CORNER_PAD, r.y0 - CORNER_PAD},
                                {r.x0 - CORNER_PAD, r.y1 + CORNER_PAD}, {r.x1 + CORNER_PAD, r.y1 + CORNER_PAD}};
        for (const FPt& c : corners) {
            if (!(bx0 <= c.x && c.x <= bx1 && by0 <= c.y && c.y <= by1)) continue;
            bool in_any = false;
            for (const FRect& o : g.inf)
                if (inside(c.x, c.y, o)) { in_any = true; break; }
            if (!in_any) g.nodes.push_back(c);
        }
    }
    size_t n = g.nodes.size();
    g.adj.assign(n, {});
    for (size_t i = 0; i < n; ++i)
        for (size_t j = i + 1; j < n; ++j)
            if (clear(g.nodes[i], g.nodes[j], g.inf)) {
                q d = fx::dist(g.nodes[i].x, g.nodes[i].y, g.nodes[j].x, g.nodes[j].y);
                g.adj[i].push_back({int(j), d});
                g.adj[j].push_back({int(i), d});
            }
    return cache_.emplace(rad, std::move(g)).first->second;
}

std::vector<FPt> FxPathfinder::path(FPt start, FPt goal, q rad) {
    const Graph& g = graph(rad);
    if (clear(start, goal, g.inf)) return {goal};
    int n = int(g.nodes.size());
    int S = n, G = n + 1;
    std::vector<FPt> pts = g.nodes;
    pts.push_back(start);
    pts.push_back(goal);
    auto h = [&](int i) { return fx::dist(pts[i].x, pts[i].y, goal.x, goal.y); };
    std::vector<std::pair<int, q>> start_edges;
    for (int i = 0; i < n; ++i)
        if (clear(start, g.nodes[i], g.inf)) start_edges.push_back({i, fx::dist(g.nodes[i].x, g.nodes[i].y, start.x, start.y)});
    std::vector<char> goal_vis(n, 0);
    for (int i = 0; i < n; ++i) goal_vis[i] = clear(g.nodes[i], goal, g.inf) ? 1 : 0;
    std::vector<q> dist(n + 2, BIG);
    std::vector<int> prev(n + 2, -1);
    dist[S] = 0;
    using Item = std::tuple<q, q, int>;
    std::vector<Item> heap{Item(h(S), 0, S)};
    while (!heap.empty()) {
        auto [f, gg, u] = py::heappop(heap);
        (void)f;
        if (u == G) break;
        if (gg > dist[u]) continue;
        std::vector<std::pair<int, q>> nbrs = (u == S) ? start_edges : g.adj[u];
        if (u < n && goal_vis[u]) nbrs.push_back({G, h(u)});
        for (auto& [v, w] : nbrs) {
            q ng = gg + w;
            if (ng < dist[v]) {   // 整数代价没有浮点误差，不需要 1e-12 的容差
                dist[v] = ng;
                prev[v] = u;
                py::heappush(heap, Item(ng + h(v), ng, v));
            }
        }
    }
    if (prev[G] == -1) return {goal};
    std::vector<FPt> out;
    for (int u = G; u != S; u = prev[u]) out.push_back(pts[u]);
    return std::vector<FPt>(out.rbegin(), out.rend());
}
