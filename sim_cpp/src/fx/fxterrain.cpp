#include "fxterrain.hpp"

#include <algorithm>
#include <atomic>
#include <stdexcept>
#include <tuple>

#include "../pyfloat.hpp"   // heapq

using namespace fx;

namespace {
constexpr int64_t S16 = 1 << 16;      // Q16 的 1 格
constexpr int SMALL_COMPONENT = 4;

inline int64_t len16(int64_t dx, int64_t dy) { return int64_t(isqrt_round(uint64_t(dx * dx + dy * dy))); }
inline int64_t dist16(FPt a, FPt b) { return len16(a.x - b.x, a.y - b.y); }
inline int64_t orient16(FPt a, FPt b, FPt c) { return (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x); }
inline FPt to12(FPt p16) { return {rdiv(p16.x, 16), rdiv(p16.y, 16)}; }

// Mononen 的 simple stupid funnel，Q16 整数，朝向判断精确
std::vector<FPt> funnel16(FPt start, FPt goal, const std::vector<std::pair<FPt, FPt>>& portals) {
    std::vector<std::pair<FPt, FPt>> ps;
    ps.reserve(portals.size() + 2);
    ps.push_back({start, start});
    ps.insert(ps.end(), portals.begin(), portals.end());
    ps.push_back({goal, goal});
    std::vector<FPt> pts{start};
    FPt apex = start, L = start, R = start;
    size_t ai = 0, li = 0, ri = 0, i = 1;
    while (i < ps.size()) {
        FPt l = ps[i].first, r = ps[i].second;
        if (orient16(apex, R, r) >= 0) {
            if (apex == R || orient16(apex, L, r) < 0) {
                R = r;
                ri = i;
            } else {
                pts.push_back(L);
                apex = L;
                ai = li;
                L = R = apex;
                li = ri = ai;
                i = ai + 1;
                continue;
            }
        }
        if (orient16(apex, L, l) <= 0) {
            if (apex == L || orient16(apex, R, l) > 0) {
                L = l;
                li = i;
            } else {
                pts.push_back(R);
                apex = R;
                ai = ri;
                L = R = apex;
                li = ri = ai;
                i = ai + 1;
                continue;
            }
        }
        ++i;
    }
    if (!(pts.back() == goal)) pts.push_back(goal);
    std::vector<FPt> out{pts[0]};
    for (size_t k = 1; k < pts.size(); ++k)
        if (!(pts[k] == out.back())) out.push_back(pts[k]);
    return out;
}

std::pair<FPt, FPt> shrink16(FPt left, FPt right, int64_t rad) {
    if (rad <= 0) return {left, right};
    int64_t dx = right.x - left.x, dy = right.y - left.y;
    int64_t L = len16(dx, dy);
    if (L <= 2 * rad) {
        FPt m{floordiv(left.x + right.x, 2), floordiv(left.y + right.y, 2)};
        return {m, m};
    }
    int64_t ox = rdiv(dx * rad, L), oy = rdiv(dy * rad, L);
    return {FPt{left.x + ox, left.y + oy}, FPt{right.x - ox, right.y - oy}};
}
}  // namespace

FxTerrain::FxTerrain(std::shared_ptr<Terrain> t) : t_(std::move(t)), m_(&t_->mesh()) {
    static std::atomic<unsigned long long> next_uid{1};
    uid_ = next_uid++;
    const NavMesh& m = *m_;
    for (size_t k = 0; k < m.tv.size(); ++k)   // 和 Terrain::build 同样的顺序，只是用整数顶点（Q16 → Q12 四舍五入）
        for (int i = 0; i < 3; ++i)
            if (m.tn[k][i] == -1) {
                const IPt& a = m.Pi[m.tv[k][(i + 1) % 3]];
                const IPt& b = m.Pi[m.tv[k][(i + 2) % 3]];
                walls_.push_back({rdiv(a.first, 16), rdiv(a.second, 16), rdiv(b.first, 16), rdiv(b.second, 16)});
            }
    hw_ = t_->w + 4;
    hh_ = t_->h + 4;
    hash_.assign(size_t(hw_) * hh_, {});
    for (size_t k = 0; k < walls_.size(); ++k) {
        const W12& wl = walls_[k];
        int64_t y0 = floordiv(qmin(wl.ay, wl.by), ONE) - 1, y1 = floordiv(qmax(wl.ay, wl.by), ONE) + 2;
        int64_t x0 = floordiv(qmin(wl.ax, wl.bx), ONE) - 1, x1 = floordiv(qmax(wl.ax, wl.bx), ONE) + 2;
        for (int64_t yy = y0; yy < y1; ++yy)
            for (int64_t xx = x0; xx < x1; ++xx) {
                int64_t gx = xx + 2, gy = yy + 2;
                if (gx < 0 || gy < 0 || gx >= hw_ || gy >= hh_) throw std::runtime_error("fx wall hash out of range");
                hash_[size_t(gy) * hw_ + size_t(gx)].push_back(int(k));
            }
    }
}

// ---------- 点定位（Q16，精确整数）----------
bool FxTerrain::contains16(int t, int64_t x, int64_t y) const {
    const auto& v = m_->tv[t];
    for (int i = 0; i < 3; ++i) {
        const IPt& a = m_->Pi[v[(i + 1) % 3]];
        const IPt& b = m_->Pi[v[(i + 2) % 3]];
        if ((b.first - a.first) * (y - a.second) - (b.second - a.second) * (x - a.first) < 0) return false;
    }
    return true;
}

int FxTerrain::locate16(int64_t x, int64_t y) const {
    const auto& jump = m_->jump();
    int w = m_->width(), h = m_->height();
    int64_t cx = std::clamp<int64_t>(floordiv(x, S16), 0, w - 1);
    int64_t cy = std::clamp<int64_t>(floordiv(y, S16), 0, h - 1);
    int t = jump[cy][cx];
    if (t == -1) {
        for (int64_t yy = std::max<int64_t>(0, cy - 1); yy < std::min<int64_t>(h, cy + 2) && t == -1; ++yy)
            for (int64_t xx = std::max<int64_t>(0, cx - 1); xx < std::min<int64_t>(w, cx + 2); ++xx)
                if (jump[yy][xx] != -1) {
                    t = jump[yy][xx];
                    break;
                }
    }
    if (t != -1) {
        for (int step = 0; step < 200; ++step) {
            const auto& v = m_->tv[t];
            int next = -2;
            for (int i = 0; i < 3; ++i) {
                const IPt& a = m_->Pi[v[(i + 1) % 3]];
                const IPt& b = m_->Pi[v[(i + 2) % 3]];
                if ((b.first - a.first) * (y - a.second) - (b.second - a.second) * (x - a.first) < 0) {
                    next = m_->tn[t][i];
                    break;
                }
            }
            if (next == -2) return t;
            t = next;
            if (t == -1) break;
        }
    }
    for (size_t k = 0; k < m_->tv.size(); ++k)
        if (contains16(int(k), x, y)) return int(k);
    return -1;
}

std::optional<FPt> FxTerrain::nearest_walkable(FPt p) const {
    const Grid& W = m_->grid();
    int w = m_->width(), h = m_->height();
    int64_t cx = floordiv(p.x, ONE), cy = floordiv(p.y, ONE);
    bool found = false;
    int64_t bd = 0;
    FPt bp;
    for (int r = 0; r < 12; ++r) {
        for (int64_t yy = std::max<int64_t>(0, cy - r); yy < std::min<int64_t>(h, cy + r + 1); ++yy)
            for (int64_t xx = std::max<int64_t>(0, cx - r); xx < std::min<int64_t>(w, cx + r + 1); ++xx)
                if (W[yy][xx]) {
                    q ex = xx * ONE + HALF - p.x, ey = yy * ONE + HALF - p.y;
                    int64_t dd = ex * ex + ey * ey;
                    if (!found || dd < bd) {
                        found = true;
                        bd = dd;
                        bp = {xx * ONE + HALF, yy * ONE + HALF};
                    }
                }
        if (found) return bp;
    }
    return std::nullopt;
}

// nearest_walkable 给的点（最近可走格子的中心）不一定在导航网格里：建网格时边界的台阶改成了斜线，墙角处可走格子的中心
// 可能被切到网格外面。这时改找最近的、中心在某个三角形里的格子（跳表里有三角形的格子）。距离和遍历顺序同 nearest_walkable
std::optional<FPt> FxTerrain::nearest_located(FPt p) const {
    const auto& jump = m_->jump();
    int w = m_->width(), h = m_->height();
    int64_t cx = floordiv(p.x, ONE), cy = floordiv(p.y, ONE);
    bool found = false;
    int64_t bd = 0;
    FPt bp;
    for (int r = 0; r < 12; ++r) {
        for (int64_t yy = std::max<int64_t>(0, cy - r); yy < std::min<int64_t>(h, cy + r + 1); ++yy)
            for (int64_t xx = std::max<int64_t>(0, cx - r); xx < std::min<int64_t>(w, cx + r + 1); ++xx)
                if (jump[yy][xx] != -1) {
                    q ex = xx * ONE + HALF - p.x, ey = yy * ONE + HALF - p.y;
                    int64_t dd = ex * ex + ey * ey;
                    if (!found || dd < bd) {
                        found = true;
                        bd = dd;
                        bp = {xx * ONE + HALF, yy * ONE + HALF};
                    }
                }
        if (found) return bp;
    }
    return std::nullopt;
}

std::pair<std::optional<FPt>, int> FxTerrain::snap_to_component(FPt p, int cid) const {
    const auto& jump = m_->jump();
    const auto& comp = m_->comp();
    int w = m_->width(), h = m_->height();
    int64_t x = floordiv(p.x, ONE), y = floordiv(p.y, ONE);
    bool found = false;
    int64_t bd = 0;
    FPt bp;
    int bt = -1;
    for (int r = 0; r <= 8; ++r) {
        for (int64_t yy = std::max<int64_t>(0, y - r); yy < std::min<int64_t>(h, y + r + 1); ++yy)
            for (int64_t xx = std::max<int64_t>(0, x - r); xx < std::min<int64_t>(w, x + r + 1); ++xx) {
                int t = jump[yy][xx];
                if (t != -1 && comp[t] == cid) {
                    q ex = xx * ONE + HALF - p.x, ey = yy * ONE + HALF - p.y;
                    int64_t dd = ex * ex + ey * ey;
                    if (!found || dd < bd) {
                        found = true;
                        bd = dd;
                        bp = {xx * ONE + HALF, yy * ONE + HALF};
                        bt = t;
                    }
                }
            }
        if (found) return {bp, bt};
    }
    return {std::nullopt, -1};
}

// ---------- A* + 漏斗（Q16）----------
namespace {
thread_local long long t_astar_pops = 0;   // 统计：本线程 A* 弹出的节点数
}
long long FxTerrain::take_astar_pops() {
    const long long v = t_astar_pops;
    t_astar_pops = 0;
    return v;
}

std::optional<std::vector<FPt>> FxTerrain::path16(FPt s16, FPt g16, int64_t r16) const {
    return corridor16(s16, g16, r16).first;
}

std::pair<std::optional<std::vector<FPt>>, std::shared_ptr<FxCorridor>> FxTerrain::path_corridor(FPt start, FPt goal,
                                                                                                 q rad) const {
    auto r = corridor16({start.x * 16, start.y * 16}, {goal.x * 16, goal.y * 16}, rad * 16);
    if (r.first)
        for (FPt& p : *r.first) p = to12(p);
    return r;
}

std::optional<std::vector<FPt>> FxTerrain::repath(const FxCorridor& corr, FPt start) const {
    int ts = locate12(start);
    if (ts == -1) return std::nullopt;
    auto it = corr.index.find(ts);
    if (it == corr.index.end()) return std::nullopt;
    int j = it->second;
    if (j == int(corr.tris.size()) - 1) return std::vector<FPt>{to12(corr.goal16)};
    std::vector<std::pair<FPt, FPt>> rest(corr.portals.begin() + j, corr.portals.end());
    std::vector<FPt> f = funnel16({start.x * 16, start.y * 16}, corr.goal16, rest);
    std::vector<FPt> out;
    for (size_t k = 1; k < f.size(); ++k) out.push_back(to12(f[k]));
    return out;
}

std::pair<std::optional<std::vector<FPt>>, std::shared_ptr<FxCorridor>> FxTerrain::corridor16(FPt start, FPt goal,
                                                                                              int64_t rad) const {
    const auto& comp = m_->comp();
    const auto& comp_size = m_->comp_size();
    int ts = locate16(start.x, start.y);
    if (ts == -1) {
        std::optional<FPt> s2 = nearest_walkable(to12(start));
        // 吸附后的点仍不在网格里时（见 nearest_located），原来会无限递归、栈溢出；改用中心在三角形里的最近格子。
        // 原来能正常运行的情况走不到这里，结果不变
        if (s2 && locate12(*s2) == -1) s2 = nearest_located(to12(start));
        if (!s2) return {std::nullopt, nullptr};
        FPt s16{s2->x * 16, s2->y * 16};
        auto rest = path16(s16, goal, rad);
        if (!rest) return {std::nullopt, nullptr};
        std::vector<FPt> out{s16};
        out.insert(out.end(), rest->begin(), rest->end());
        return {out, nullptr};
    }
    int tg = locate16(goal.x, goal.y);
    if (tg == -1) {
        std::optional<FPt> g2 = nearest_walkable(to12(goal));
        if (!g2) return {std::nullopt, nullptr};
        goal = {g2->x * 16, g2->y * 16};
        tg = locate16(goal.x, goal.y);
    }
    if (ts == -1 || tg == -1) return {std::nullopt, nullptr};
    if (comp[ts] != comp[tg]) {
        if (comp_size[comp[tg]] <= SMALL_COMPONENT) {
            auto [g2, t2] = snap_to_component(to12(goal), comp[ts]);
            if (g2) { goal = {g2->x * 16, g2->y * 16}; tg = t2; }
        } else if (comp_size[comp[ts]] <= SMALL_COMPONENT) {
            auto [s2, t2] = snap_to_component(to12(start), comp[tg]);
            if (s2) { start = {s2->x * 16, s2->y * 16}; ts = t2; }
        }
        if (comp[ts] != comp[tg]) return {std::nullopt, nullptr};
    }
    if (ts == tg) return {std::vector<FPt>{goal}, nullptr};
    std::unordered_map<int, int64_t> gbest{{ts, 0}};
    std::unordered_map<int, std::pair<int, int>> came;
    std::unordered_map<int, FPt> pos{{ts, start}};
    using Item = std::tuple<int64_t, int64_t, int>;
    std::vector<Item> heap{Item(dist16(start, goal), 0, ts)};
    auto gget = [&](int t) {
        auto it = gbest.find(t);
        return it == gbest.end() ? BIG : it->second;
    };
    while (!heap.empty()) {
        auto [f, g, t] = py::heappop(heap);
        ++t_astar_pops;
        (void)f;
        if (t == tg) break;
        if (g > gget(t)) continue;
        const auto& v = m_->tv[t];
        for (int i = 0; i < 3; ++i) {
            int n = m_->tn[t][i];
            if (n == -1) continue;
            const IPt& ai = m_->Pi[v[(i + 1) % 3]];
            const IPt& bi = m_->Pi[v[(i + 2) % 3]];
            FPt a{ai.first, ai.second}, b{bi.first, bi.second};
            if (dist16(a, b) < 2 * rad) continue;
            FPt mid{floordiv(a.x + b.x, 2), floordiv(a.y + b.y, 2)};
            int64_t ng = g + dist16(pos[t], mid);
            if (ng < gget(n)) {
                gbest[n] = ng;
                came[n] = {t, i};
                pos[n] = mid;
                py::heappush(heap, Item(ng + dist16(mid, goal), ng, n));
            }
        }
    }
    if (!came.count(tg)) return {std::nullopt, nullptr};
    auto corr = std::make_shared<FxCorridor>();
    std::vector<std::pair<FPt, FPt>> portals;
    std::vector<int> tris;
    for (int t = tg; t != ts;) {
        auto [pt, i] = came[t];
        const auto& v = m_->tv[pt];
        const IPt& ri = m_->Pi[v[(i + 1) % 3]];
        const IPt& li = m_->Pi[v[(i + 2) % 3]];
        portals.push_back(shrink16({li.first, li.second}, {ri.first, ri.second}, rad));
        tris.push_back(t);
        t = pt;
    }
    std::reverse(portals.begin(), portals.end());
    tris.push_back(ts);
    std::reverse(tris.begin(), tris.end());
    corr->tris = tris;
    for (size_t j = 0; j < tris.size(); ++j) corr->index[tris[j]] = int(j);
    corr->portals = portals;
    corr->goal16 = goal;
    std::vector<FPt> fp = funnel16(start, goal, portals);
    return {std::vector<FPt>(fp.begin() + 1, fp.end()), corr};
}

// ---------- 地形碰撞（Q12）----------
void FxTerrain::walls_near(q x, q y, q r, std::vector<int>& out) const {
    out.clear();
    int64_t y0 = floordiv(y - r, ONE), y1 = floordiv(y + r, ONE);
    int64_t x0 = floordiv(x - r, ONE), x1 = floordiv(x + r, ONE);
    for (int64_t yy = y0; yy <= y1; ++yy)
        for (int64_t xx = x0; xx <= x1; ++xx) {
            int64_t gx = xx + 2, gy = yy + 2;
            if (gx < 0 || gy < 0 || gx >= hw_ || gy >= hh_) continue;
            const auto& c = hash_[size_t(gy) * hw_ + size_t(gx)];
            out.insert(out.end(), c.begin(), c.end());
        }
    std::sort(out.begin(), out.end());
    out.erase(std::unique(out.begin(), out.end()), out.end());
}

void FxTerrain::push_out(q& ux, q& uy, q r_unit, q slop, bool use_cache) const {
    q r = r_unit - slop;
    q R = r_unit + ONE;
    thread_local std::vector<int> local;
    struct Cache {
        unsigned long long owner = 0;
        std::unordered_map<unsigned long long, std::vector<int>> m;
    };
    thread_local Cache cache;   // 每个线程一份：并行推出时不用加锁（结果只取决于方框，和哪个线程算的无关）
    const std::vector<int>* near = &local;
    if (use_cache) {
        if (cache.owner != uid_) {
            cache.m.clear();
            cache.owner = uid_;
        }
        int64_t x0 = floordiv(ux - R, ONE), x1 = floordiv(ux + R, ONE), y0 = floordiv(uy - R, ONE), y1 = floordiv(uy + R, ONE);
        unsigned long long key = (unsigned long long)((x0 + 8) & 0xFFFF) | ((unsigned long long)((x1 + 8) & 0xFFFF) << 16) |
                                 ((unsigned long long)((y0 + 8) & 0xFFFF) << 32) | ((unsigned long long)((y1 + 8) & 0xFFFF) << 48);
        auto it = cache.m.find(key);
        if (it == cache.m.end()) {
            walls_near(ux, uy, R, local);
            it = cache.m.emplace(key, local).first;
        }
        near = &it->second;
    } else {
        walls_near(ux, uy, R, local);
    }
    for (int k : *near) {
        const W12& wl = walls_[k];
        q dx = wl.bx - wl.ax, dy = wl.by - wl.ay;
        int64_t L2 = dx * dx + dy * dy;   // Q24
        if (L2 <= 0) continue;
        int64_t tn = (ux - wl.ax) * dx + (uy - wl.ay) * dy;   // Q24
        q t = tn <= 0 ? 0 : (tn >= L2 ? ONE : rdiv(tn * ONE, L2));   // 投影参数，Q12，夹在 [0, 1]
        q cx = wl.ax + mul(dx, t), cy = wl.ay + mul(dy, t);
        q ox = ux - cx, oy = uy - cy;
        q d = len(ox, oy);
        if (d >= r) continue;   // 没碰到（薄墙另一面的线段也会被查到，必须先判距离）
        int64_t side = dx * (uy - wl.ay) - dy * (ux - wl.ax);   // > 0 在可走一侧
        q L = q(isqrt_round(uint64_t(L2)));
        q nx = qdiv(-dy, L), ny = qdiv(dx, L);   // 指向可走一侧的单位法线
        if ((side < 0 && 0 < t && t < ONE) || d == 0) {   // 圆心已经穿到墙后面：从墙上推回可走一侧
            ux = cx + mul(nx, r);
            uy = cy + mul(ny, r);
        } else {
            ux += rdiv(ox * (r - d), d);
            uy += rdiv(oy * (r - d), d);
        }
    }
}
