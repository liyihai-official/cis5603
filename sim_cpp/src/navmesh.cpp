// sc2_pathing/sim/navmesh.py 的逐行移植。注意和 Python 语义对齐的地方：
//   - Python int() 对浮点是向零截断 → (long long) 强转；math.floor → std::floor
//   - dict / set 只用于成员判断或按 sorted() 遍历的地方，用 std::map / std::set 即可；按插入顺序遍历的地方照搬顺序
//   - list.pop() 取最后一个、list.remove(x) 删第一个、list.index(x) 找第一个
#include "navmesh.hpp"

#include <algorithm>
#include <cmath>
#include <numeric>
#include <set>
#include <tuple>

#include "bigint.hpp"
#include "pyfloat.hpp"
#include "pyrandom.hpp"

namespace {

constexpr long long SCALE = 1LL << 16;
constexpr long long SUPER = 1LL << 30;
constexpr int SMALL_COMPONENT = 4;

inline double ndist(Pt a, Pt b) {   // Python 版 navmesh._dist：只用 − × + sqrt
    double dx = a.x - b.x, dy = a.y - b.y;
    return std::sqrt(dx * dx + dy * dy);
}

// ---------------- 精确几何谓词（整数，256 位中间结果）----------------
int orient_sign(long long ax, long long ay, long long bx, long long by, long long cx, long long cy) {
    I256 r = I256(bx - ax) * I256(cy - ay) - I256(by - ay) * I256(cx - ax);
    return r.sign();
}

int incircle_sign(long long ax, long long ay, long long bx, long long by, long long cx, long long cy, long long dx,
                  long long dy) {
    I256 adx(ax - dx), ady(ay - dy), bdx(bx - dx), bdy(by - dy), cdx(cx - dx), cdy(cy - dy);
    I256 ad = adx * adx + ady * ady;
    I256 bd = bdx * bdx + bdy * bdy;
    I256 cd = cdx * cdx + cdy * cdy;
    I256 r = adx * (bdy * cd - bd * cdy) - ady * (bdx * cd - bd * cdx) + ad * (bdx * cdy - bdy * cdx);
    return r.sign();
}

// ---------------- 约束边在中途经过别的格点时切开 ----------------
std::vector<std::pair<IPt, IPt>> split_at_vertices(const std::vector<std::pair<IPt, IPt>>& segments,
                                                   const std::set<IPt>& vertex_set) {
    std::vector<std::pair<IPt, IPt>> res;
    for (const auto& [a, b] : segments) {
        long long dx = b.first - a.first, dy = b.second - a.second;
        long long g = std::gcd(std::llabs(dx), std::llabs(dy));
        std::vector<IPt> cuts{a};
        for (long long k = 1; k < g; ++k) {
            IPt p{a.first + dx / g * k, a.second + dy / g * k};   // dx 能被 g 整除：和 Python 的 // 相同
            if (vertex_set.count(p)) cuts.push_back(p);
        }
        cuts.push_back(b);
        for (size_t i = 0; i + 1 < cuts.size(); ++i) res.push_back({cuts[i], cuts[i + 1]});
    }
    return res;
}

// ---------------- Delaunay（Bowyer–Watson）----------------
struct Delaunay {
    std::vector<IPt> P{{-SUPER, -SUPER}, {SUPER, -SUPER}, {0, SUPER}};
    std::vector<std::array<int, 3>> V{{0, 1, 2}};
    std::vector<std::array<int, 3>> N{{-1, -1, -1}};
    std::vector<char> alive{1};
    int last = 0;
    std::map<IPt, int> index;

    int locate(long long px, long long py) const {
        int t = last;
        for (;;) {
            const auto& v = V[t];
            bool moved = false;
            for (int i = 0; i < 3; ++i) {
                const IPt& a = P[v[(i + 1) % 3]];
                const IPt& b = P[v[(i + 2) % 3]];
                if (orient_sign(a.first, a.second, b.first, b.second, px, py) < 0) {
                    t = N[t][i];
                    moved = true;
                    break;
                }
            }
            if (!moved) return t;
        }
    }

    int insert(IPt p) {
        auto it = index.find(p);
        if (it != index.end()) return it->second;
        int pi = int(P.size());
        P.push_back(p);
        index[p] = pi;
        long long px = p.first, py = p.second;
        int t0 = locate(px, py);
        std::set<int> cav{t0};
        std::vector<int> stack{t0};
        while (!stack.empty()) {
            int t = stack.back();
            stack.pop_back();
            for (int n : N[t]) {
                if (n != -1 && !cav.count(n)) {
                    const IPt &a = P[V[n][0]], &b = P[V[n][1]], &c = P[V[n][2]];
                    if (incircle_sign(a.first, a.second, b.first, b.second, c.first, c.second, px, py) > 0) {
                        cav.insert(n);
                        stack.push_back(n);
                    }
                }
            }
        }
        std::map<int, int> first, second;
        std::vector<int> fresh;
        for (int t : cav) {   // std::set 有序 = Python 的 sorted(cav)
            std::array<int, 3> v = V[t];
            for (int i = 0; i < 3; ++i) {
                int n = N[t][i];
                if (n == -1 || !cav.count(n)) {
                    int a = v[(i + 1) % 3], b = v[(i + 2) % 3];
                    int nt = int(V.size());
                    V.push_back({a, b, pi});
                    N.push_back({-1, -1, n});
                    alive.push_back(1);
                    if (n != -1) {
                        auto& nn = N[n];
                        for (int k = 0; k < 3; ++k)
                            if (nn[k] == t) { nn[k] = nt; break; }   // nn.index(t)：第一个
                    }
                    first[a] = nt;
                    second[b] = nt;
                    fresh.push_back(nt);
                }
            }
            alive[t] = 0;
        }
        for (int nt : fresh) {
            int a = V[nt][0], b = V[nt][1];
            N[nt][0] = first[b];
            N[nt][1] = second[a];
        }
        last = fresh[0];
        return pi;
    }

    std::set<std::pair<int, int>> edges() const {
        std::set<std::pair<int, int>> es;
        for (size_t t = 0; t < V.size(); ++t) {
            if (!alive[t]) continue;
            for (int i = 0; i < 3; ++i) {
                int a = V[t][i], b = V[t][(i + 1) % 3];
                es.insert(a < b ? std::make_pair(a, b) : std::make_pair(b, a));
            }
        }
        return es;
    }
};

struct CDT {
    Delaunay d;
    std::set<std::pair<int, int>> segs;
    int unrecovered = 0;
};

CDT build_cdt(const std::vector<IPt>& points, const std::vector<std::pair<IPt, IPt>>& segments, int max_rounds = 20,
              uint32_t seed = 1) {
    CDT r;
    Delaunay& d = r.d;
    std::set<IPt> uniq(points.begin(), points.end());
    std::vector<IPt> pts(uniq.begin(), uniq.end());   // sorted(set(points))
    PyRandom(seed).shuffle(pts);
    for (const IPt& p : pts) d.insert({p.first * SCALE, p.second * SCALE});
    auto& segs = r.segs;
    auto sorted_pair = [](int a, int b) { return a < b ? std::make_pair(a, b) : std::make_pair(b, a); };
    for (const auto& [a, b] : segments) {
        int ia = d.index.at({a.first * SCALE, a.second * SCALE});
        int ib = d.index.at({b.first * SCALE, b.second * SCALE});
        segs.insert(sorted_pair(ia, ib));
    }
    std::vector<std::pair<int, int>> missing;
    for (int round = 0; round < max_rounds; ++round) {
        auto es = d.edges();
        missing.clear();
        for (const auto& s : segs)   // std::set 有序 = sorted(...)
            if (!es.count(s)) missing.push_back(s);
        if (missing.empty()) break;
        for (const auto& [a, b] : missing) {
            IPt pa = d.P[a], pb = d.P[b];
            if ((pa.first + pb.first) % 2 != 0 || (pa.second + pb.second) % 2 != 0) continue;   // 精度用完了
            int m = d.insert({(pa.first + pb.first) / 2, (pa.second + pb.second) / 2});   // 和为偶数：/ 与 // 相同
            segs.erase({a, b});
            segs.insert(sorted_pair(a, m));
            segs.insert(sorted_pair(m, b));
        }
    }
    r.unrecovered = int(missing.size());
    return r;
}

inline double orient_f(Pt a, Pt b, Pt c) { return (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x); }

}  // namespace

// ---------------- 网格 → 边界 ----------------
std::vector<std::vector<IPt>> extract_loops(const Grid& W) {
    int h = int(W.size()), w = int(W[0].size());
    auto walk = [&](int x, int y) { return 0 <= x && x < w && 0 <= y && y < h && W[y][x]; };
    std::map<IPt, std::vector<IPt>> out;   // 键按 sorted() 遍历；每个键的列表按追加顺序
    for (int y = 0; y < h; ++y)
        for (int x = 0; x < w; ++x) {
            if (!W[y][x]) continue;
            if (!walk(x, y - 1)) out[{x, y}].push_back({x + 1, y});
            if (!walk(x + 1, y)) out[{x + 1, y}].push_back({x + 1, y + 1});
            if (!walk(x, y + 1)) out[{x + 1, y + 1}].push_back({x, y + 1});
            if (!walk(x - 1, y)) out[{x, y + 1}].push_back({x, y});
        }
    std::vector<IPt> keys;
    for (auto& kv : out) keys.push_back(kv.first);
    std::vector<std::vector<IPt>> loops;
    for (const IPt& start : keys) {
        while (!out[start].empty()) {
            std::vector<IPt> loop{start};
            IPt prev = start;
            IPt cur = out[start].back();
            out[start].pop_back();
            while (cur != start) {
                loop.push_back(cur);
                auto& nxt = out[cur];
                IPt choice;
                if (nxt.size() == 1) {
                    choice = nxt.back();
                    nxt.pop_back();
                } else {   // 对角相接的夹点：优先右转
                    long long dx = cur.first - prev.first, dy = cur.second - prev.second;
                    IPt right{cur.first + dy, cur.second - dx};
                    auto it = std::find(nxt.begin(), nxt.end(), right);
                    choice = (it != nxt.end()) ? right : nxt[0];
                    nxt.erase(std::find(nxt.begin(), nxt.end(), choice));
                }
                prev = cur;
                cur = choice;
            }
            loops.push_back(loop);
        }
    }
    return loops;
}

std::vector<IPt> simplify_loop(const std::vector<IPt>& loop) {
    long long n = (long long)loop.size();
    if (n < 4) return loop;
    std::vector<IPt> dirs(n);
    for (long long i = 0; i < n; ++i)
        dirs[i] = {loop[(i + 1) % n].first - loop[i].first, loop[(i + 1) % n].second - loop[i].second};
    std::vector<char> keep(n, 1);
    long long i = 0;
    while (i < n) {
        IPt a = dirs[i], b = dirs[(i + 1) % n];
        if (a.first * b.first + a.second * b.second == 0) {
            long long j = i;
            while (j - i + 1 < n && dirs[(j + 1) % n] == (((j - i) % 2 == 1) ? a : b)) ++j;
            long long seg = j - i + 1;
            seg -= seg % 2;
            if (seg >= 4) {
                for (long long k = 1; k < seg; ++k)
                    if (k % 2 == 1) keep[(i + k) % n] = 0;
                i += seg;
                continue;
            }
        }
        ++i;
    }
    std::vector<IPt> pts;
    for (long long k = 0; k < n; ++k)
        if (keep[k]) pts.push_back(loop[k]);
    bool changed = true;
    while (changed && pts.size() > 3) {
        changed = false;
        std::vector<IPt> out;
        long long m = (long long)pts.size();
        for (long long k = 0; k < m; ++k) {
            const IPt& p0 = pts[(k - 1 + m) % m];
            const IPt& p1 = pts[k];
            const IPt& p2 = pts[(k + 1) % m];
            if ((p1.first - p0.first) * (p2.second - p1.second) - (p1.second - p0.second) * (p2.first - p1.first) == 0) {
                changed = true;
                continue;
            }
            out.push_back(p1);
        }
        if (changed) pts = out;
    }
    return pts;
}

// ---------------- 导航网格 ----------------
NavMesh::NavMesh(const Grid& W, const std::vector<std::vector<IPt>>& loops) : W_(W) {
    h_ = int(W.size());
    w_ = int(W[0].size());
    std::vector<std::pair<IPt, IPt>> segments;
    std::vector<IPt> verts;
    for (const auto& lp : loops) {
        verts.insert(verts.end(), lp.begin(), lp.end());
        for (size_t k = 0; k < lp.size(); ++k) segments.push_back({lp[k], lp[(k + 1) % lp.size()]});
    }
    std::set<IPt> vset(verts.begin(), verts.end());
    segments = split_at_vertices(segments, vset);
    CDT c = build_cdt(verts, segments);
    unrecovered = c.unrecovered;
    const Delaunay& d = c.d;
    std::vector<Pt> Pf;
    for (const IPt& p : d.P) Pf.push_back({double(p.first) / double(SCALE), double(p.second) / double(SCALE)});
    std::map<int, int> keep;
    std::vector<int> tris;
    for (size_t t = 0; t < d.V.size(); ++t) {
        const auto& v = d.V[t];
        if (!d.alive[t] || std::min({v[0], v[1], v[2]}) < 3) continue;
        const Pt &a = Pf[v[0]], &b = Pf[v[1]], &cc = Pf[v[2]];
        double gx = (a.x + b.x + cc.x) / 3, gy = (a.y + b.y + cc.y) / 3;
        long long ix = (long long)gx, iy = (long long)gy;   // Python int()：向零截断
        if (0 <= ix && ix < w_ && 0 <= iy && iy < h_ && W[iy][ix]) {
            keep[int(t)] = int(tris.size());
            tris.push_back(int(t));
        }
    }
    P = Pf;
    Pi = d.P;
    for (int t : tris) tv.push_back(d.V[t]);
    for (int t : tris) {
        std::array<int, 3> row;
        for (int i = 0; i < 3; ++i) {
            int n = d.N[t][i];
            int a = d.V[t][(i + 1) % 3], b = d.V[t][(i + 2) % 3];
            std::pair<int, int> e = a < b ? std::make_pair(a, b) : std::make_pair(b, a);
            auto kn = keep.find(n);
            row[i] = (kn != keep.end() && !c.segs.count(e)) ? kn->second : -1;
        }
        tn.push_back(row);
    }
    build_jump_table();
    build_components();
}

void NavMesh::build_components() {
    comp_.assign(tv.size(), -1);
    comp_size_.clear();
    for (size_t s = 0; s < tv.size(); ++s) {
        if (comp_[s] != -1) continue;
        int cid = int(comp_size_.size());
        comp_[s] = cid;
        std::vector<int> st{int(s)};
        int n = 0;
        while (!st.empty()) {
            int u = st.back();
            st.pop_back();
            ++n;
            for (int v : tn[u])
                if (v != -1 && comp_[v] == -1) {
                    comp_[v] = cid;
                    st.push_back(v);
                }
        }
        comp_size_.push_back(n);
    }
}

std::pair<std::optional<Pt>, int> NavMesh::snap_to_component(Pt p, int cid, int max_r) const {
    long long x = (long long)p.x, y = (long long)p.y;
    bool found = false;
    double bd = 0;
    Pt bp{0, 0};
    int bt = -1;
    for (int r = 0; r <= max_r; ++r) {
        for (long long yy = std::max(0LL, y - r); yy < std::min((long long)h_, y + r + 1); ++yy)
            for (long long xx = std::max(0LL, x - r); xx < std::min((long long)w_, x + r + 1); ++xx) {
                int t = jump_[yy][xx];
                if (t != -1 && comp_[t] == cid) {
                    double ex = xx + 0.5 - p.x, ey = yy + 0.5 - p.y;
                    double dd = ex * ex + ey * ey;
                    if (!found || dd < bd) {
                        found = true;
                        bd = dd;
                        bp = {xx + 0.5, yy + 0.5};
                        bt = t;
                    }
                }
            }
        if (found) return {bp, bt};
    }
    return {std::nullopt, -1};
}

bool NavMesh::contains(int t, double x, double y, double eps) const {
    const auto& v = tv[t];
    for (int i = 0; i < 3; ++i) {
        const Pt& a = P[v[(i + 1) % 3]];
        const Pt& b = P[v[(i + 2) % 3]];
        if ((b.x - a.x) * (y - a.y) - (b.y - a.y) * (x - a.x) < -eps) return false;
    }
    return true;
}

void NavMesh::build_jump_table() {
    jump_.assign(h_, std::vector<int>(w_, -1));
    for (size_t t = 0; t < tv.size(); ++t) {
        const auto& v = tv[t];
        double xs[3] = {P[v[0]].x, P[v[1]].x, P[v[2]].x};
        double ys[3] = {P[v[0]].y, P[v[1]].y, P[v[2]].y};
        long long ylo = std::max(0LL, (long long)std::min({ys[0], ys[1], ys[2]}));
        long long yhi = std::min((long long)h_, (long long)std::max({ys[0], ys[1], ys[2]}) + 1);
        long long xlo = std::max(0LL, (long long)std::min({xs[0], xs[1], xs[2]}));
        long long xhi = std::min((long long)w_, (long long)std::max({xs[0], xs[1], xs[2]}) + 1);
        for (long long yy = ylo; yy < yhi; ++yy)
            for (long long xx = xlo; xx < xhi; ++xx)
                if (jump_[yy][xx] == -1 && contains(int(t), xx + 0.5, yy + 0.5)) jump_[yy][xx] = int(t);
    }
}

int NavMesh::locate(double x, double y) const {
    long long cx = std::min(std::max((long long)x, 0LL), (long long)w_ - 1);
    long long cy = std::min(std::max((long long)y, 0LL), (long long)h_ - 1);
    int t = jump_[cy][cx];
    if (t == -1) {   // 格子中心不在可走区域：看看周围格子（按 Python 的生成器顺序取第一个）
        for (long long yy = std::max(0LL, cy - 1); yy < std::min((long long)h_, cy + 2) && t == -1; ++yy)
            for (long long xx = std::max(0LL, cx - 1); xx < std::min((long long)w_, cx + 2); ++xx)
                if (jump_[yy][xx] != -1) {
                    t = jump_[yy][xx];
                    break;
                }
    }
    if (t != -1) {
        for (int step = 0; step < 200; ++step) {
            const auto& v = tv[t];
            int next = -2;
            for (int i = 0; i < 3; ++i) {
                const Pt& a = P[v[(i + 1) % 3]];
                const Pt& b = P[v[(i + 2) % 3]];
                if ((b.x - a.x) * (y - a.y) - (b.y - a.y) * (x - a.x) < -1e-12) {
                    next = tn[t][i];
                    break;
                }
            }
            if (next == -2) return t;
            t = next;
            if (t == -1) break;
        }
    }
    for (size_t k = 0; k < tv.size(); ++k)   // 兜底
        if (contains(int(k), x, y)) return int(k);
    return -1;
}

std::optional<Pt> NavMesh::nearest_walkable(double x, double y) const {
    bool found = false;
    double bd = 0;
    Pt bp{0, 0};
    long long cx = (long long)x, cy = (long long)y;
    for (int r = 0; r < 12; ++r) {
        for (long long yy = std::max(0LL, cy - r); yy < std::min((long long)h_, cy + r + 1); ++yy)
            for (long long xx = std::max(0LL, cx - r); xx < std::min((long long)w_, cx + r + 1); ++xx)
                if (W_[yy][xx]) {
                    double ex = xx + 0.5 - x, ey = yy + 0.5 - y;
                    double dd = ex * ex + ey * ey;
                    if (!found || dd < bd) {
                        found = true;
                        bd = dd;
                        bp = {xx + 0.5, yy + 0.5};
                    }
                }
        if (found) return bp;
    }
    return std::nullopt;
}

// nearest_walkable 给的格子中心可能不在网格里（边界台阶改成斜线时墙角被切掉）：改找最近的、中心在某个三角形里的格子
std::optional<Pt> NavMesh::nearest_located(double x, double y) const {
    bool found = false;
    double bd = 0;
    Pt bp{0, 0};
    long long cx = (long long)x, cy = (long long)y;
    for (int r = 0; r < 12; ++r) {
        for (long long yy = std::max(0LL, cy - r); yy < std::min((long long)h_, cy + r + 1); ++yy)
            for (long long xx = std::max(0LL, cx - r); xx < std::min((long long)w_, cx + r + 1); ++xx)
                if (jump_[yy][xx] != -1) {
                    double ex = xx + 0.5 - x, ey = yy + 0.5 - y;
                    double dd = ex * ex + ey * ey;
                    if (!found || dd < bd) {
                        found = true;
                        bd = dd;
                        bp = {xx + 0.5, yy + 0.5};
                    }
                }
        if (found) return bp;
    }
    return std::nullopt;
}

std::pair<Pt, Pt> NavMesh::shrink(Pt left, Pt right, double rad) {
    if (rad <= 0) return {left, right};
    double dx = right.x - left.x, dy = right.y - left.y;
    double L = std::sqrt(dx * dx + dy * dy);
    if (L <= 2 * rad) {
        Pt m{(left.x + right.x) / 2, (left.y + right.y) / 2};
        return {m, m};
    }
    double ux = dx / L, uy = dy / L;
    return {Pt{left.x + ux * rad, left.y + uy * rad}, Pt{right.x - ux * rad, right.y - uy * rad}};
}

std::optional<std::vector<Pt>> NavMesh::repath(const Corridor& corr, Pt start) const {
    int ts = locate(start.x, start.y);
    if (ts == -1) return std::nullopt;
    auto it = corr.index.find(ts);
    if (it == corr.index.end()) return std::nullopt;
    int j = it->second;
    if (j == int(corr.tris.size()) - 1) return std::vector<Pt>{corr.goal};
    std::vector<std::pair<Pt, Pt>> rest(corr.portals.begin() + j, corr.portals.end());
    std::vector<Pt> f = funnel(start, corr.goal, rest);
    return std::vector<Pt>(f.begin() + 1, f.end());
}

std::pair<std::optional<std::vector<Pt>>, std::shared_ptr<Corridor>> NavMesh::path_corridor(Pt start, Pt goal,
                                                                                             double rad) const {
    int ts = locate(start.x, start.y);
    if (ts == -1) {
        std::optional<Pt> s2 = nearest_walkable(start.x, start.y);
        // 吸附后的点仍不在网格里时原来会无限递归（栈溢出）；改用中心在三角形里的最近格子。原来能运行的情况结果不变
        if (s2 && locate(s2->x, s2->y) == -1) s2 = nearest_located(start.x, start.y);
        if (!s2) return {std::nullopt, nullptr};
        auto rest = path(*s2, goal, rad);
        if (!rest) return {std::nullopt, nullptr};
        std::vector<Pt> out{*s2};
        out.insert(out.end(), rest->begin(), rest->end());
        return {out, nullptr};
    }
    int tg = locate(goal.x, goal.y);
    if (tg == -1) {
        std::optional<Pt> g2 = nearest_walkable(goal.x, goal.y);
        if (!g2) return {std::nullopt, nullptr};
        goal = *g2;
        tg = locate(g2->x, g2->y);
    }
    if (ts == -1 || tg == -1) return {std::nullopt, nullptr};
    if (comp_[ts] != comp_[tg]) {
        if (comp_size_[comp_[tg]] <= SMALL_COMPONENT) {
            auto [g2, t2] = snap_to_component(goal, comp_[ts]);
            if (g2) { goal = *g2; tg = t2; }
        } else if (comp_size_[comp_[ts]] <= SMALL_COMPONENT) {
            auto [s2, t2] = snap_to_component(start, comp_[tg]);
            if (s2) { start = *s2; ts = t2; }
        }
        if (comp_[ts] != comp_[tg]) return {std::nullopt, nullptr};
    }
    if (ts == tg) return {std::vector<Pt>{goal}, nullptr};
    // A*：三角形之间，代价 = 到穿过的边的中点，启发式 = 到终点的直线距离；宽度 < 2r 的边不能过
    std::unordered_map<int, double> gbest{{ts, 0.0}};
    std::unordered_map<int, std::pair<int, int>> came;
    std::unordered_map<int, Pt> pos{{ts, start}};
    using Item = std::tuple<double, double, int>;
    std::vector<Item> heap{Item(ndist(start, goal), 0.0, ts)};
    auto gget = [&](int t) {
        auto it = gbest.find(t);
        return it == gbest.end() ? py::inf : it->second;
    };
    while (!heap.empty()) {
        auto [f, g, t] = py::heappop(heap);
        (void)f;
        if (t == tg) break;
        if (g > gget(t)) continue;
        const auto& v = tv[t];
        for (int i = 0; i < 3; ++i) {
            int n = tn[t][i];
            if (n == -1) continue;
            const Pt& a = P[v[(i + 1) % 3]];
            const Pt& b = P[v[(i + 2) % 3]];
            if (ndist(a, b) < 2 * rad) continue;
            Pt mid{(a.x + b.x) / 2, (a.y + b.y) / 2};
            double ng = g + ndist(pos[t], mid);
            if (ng < gget(n) - 1e-12) {
                gbest[n] = ng;
                came[n] = {t, i};
                pos[n] = mid;
                py::heappush(heap, Item(ng + ndist(mid, goal), ng, n));
            }
        }
    }
    if (!came.count(tg)) return {std::nullopt, nullptr};   // 不可达
    auto corr = std::make_shared<Corridor>();
    std::vector<std::pair<Pt, Pt>> portals;
    std::vector<int> tris;
    for (int t = tg; t != ts;) {
        auto [pt, i] = came[t];
        const auto& v = tv[pt];
        Pt right = P[v[(i + 1) % 3]], left = P[v[(i + 2) % 3]];   // 从三角形里朝这条边看：逆时针的先后 = 右、左
        portals.push_back(shrink(left, right, rad));
        tris.push_back(t);
        t = pt;
    }
    std::reverse(portals.begin(), portals.end());
    tris.push_back(ts);
    std::reverse(tris.begin(), tris.end());
    corr->tris = tris;
    for (size_t j = 0; j < tris.size(); ++j) corr->index[tris[j]] = int(j);   // 无重复（A* 树上的路径）
    corr->portals = portals;
    corr->goal = goal;
    std::vector<Pt> fp = funnel(start, goal, portals);
    return {std::vector<Pt>(fp.begin() + 1, fp.end()), corr};
}

// Mononen 的 simple stupid funnel（y 轴向上的标准朝向）。portals: [(left, right), ...]
std::vector<Pt> funnel(Pt start, Pt goal, const std::vector<std::pair<Pt, Pt>>& portals) {
    std::vector<std::pair<Pt, Pt>> ps;
    ps.reserve(portals.size() + 2);
    ps.push_back({start, start});
    ps.insert(ps.end(), portals.begin(), portals.end());
    ps.push_back({goal, goal});
    std::vector<Pt> pts{start};
    Pt apex = start, L = start, R = start;
    size_t ai = 0, li = 0, ri = 0;
    size_t i = 1;
    while (i < ps.size()) {
        Pt l = ps[i].first, r = ps[i].second;
        if (orient_f(apex, R, r) >= 0) {   // 右边界收紧
            if (apex == R || orient_f(apex, L, r) < 0) {
                R = r;
                ri = i;
            } else {   // 越过左边界：左端点成为新拐点
                pts.push_back(L);
                apex = L;
                ai = li;
                L = R = apex;
                li = ri = ai;
                i = ai + 1;
                continue;
            }
        }
        if (orient_f(apex, L, l) <= 0) {   // 左边界收紧
            if (apex == L || orient_f(apex, R, l) > 0) {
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
    std::vector<Pt> out{pts[0]};
    for (size_t k = 1; k < pts.size(); ++k)
        if (!(pts[k] == out.back())) out.push_back(pts[k]);
    return out;
}
