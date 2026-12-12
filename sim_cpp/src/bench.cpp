// 性能基准：和 sc2_pathing/bench.py 完全相同的场景、规模、预热和计时 loop 数，结果可以直接对比。
//   flat_move  平地，N 只小狗一个方阵，群体移动到 25 格外（汇聚）
//   flat_cross 平地，两队各 N/2 迎面对穿
//   flat_idle  平地，N 只闲置小狗
//   flat_mixed 平地，3/4 闲置，1/4 从旁边走过
//   map_trip   真实地图 Thunderbird，N 只小狗走 (89,123) → (117,58)
// 扩展性测试用的大世界（--scale；Python 版没有，只有 C++）：世界由 64×32 格的小块拼成，每块 400 只小狗，
// 块数 = N/400，所以单位密度和每块的行为不随 N 变（弱扩展的前提）。两种块都让单位从第一个 loop 起就互相挤：
//   tile_cross 两队各 200 只，间隔约 2 格，迎面对穿（碰撞最重）
//   tile_mixed 300 只闲置 + 100 只从紧挨着的位置穿过闲置方阵
//   tile_sparse 360 只闲置 + 40 只穿过（只有一成在走）
//   tile_hetero 同 tile_cross，但每块一种速度（0.70~1.00 倍，7 档）
//   （后两个 --scale 默认不跑，用 --only 指定）
// 真实地图上的多支部队（--army；--map 选地图，默认 Thunderbird）：在地图最大的连通可走区域里按"最远点采样"选 16 个出生点，
// 每个出生点一支部队（N/16 只小狗），第 g 支开到第 (g + 8) % 16 支的出生点，部队交叉穿过地图，要绕墙、过路口：
//   map_army 全部同一阵营（友军互相让路）
//   map_war  相邻两支分属两个阵营（敌军不让路、互相挡）
// --dump <目录>：每个点第一次跑完后把所有单位的位置写出来，tools/compare_bench.py 在 Python 里跑同样的步数逐位比对。
// --threads 1 2 4 8 16：每个点依次用这些线程数跑（只对 --fixed 有效），打印相对第一个线程数的加速比，
// 并比较每次跑完的状态哈希 —— 不同线程数必须逐位相同。
#include "platform.hpp"
#include "bench.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <fstream>
#include <map>
#include <sstream>
#include <string>
#include <vector>

#include "fx/fxrun.hpp"
#include "json.hpp"
#include "world.hpp"

namespace fs = std::filesystem;

namespace {

constexpr double LING_R = 0.375, LING_SPEED = 2.953;   // sim/units.py 的 ZERGLING
constexpr int WARMUP = 4;

// 真实地图上的出生点：最大连通区域里、周围 3 格内都可走的格点（每 4 格取一个），按最远点采样选 K 个（结果是确定的）
std::vector<std::pair<double, double>> army_spawns(const Terrain& t, int K) {
    const NavMesh& m = t.mesh();
    const auto& comp = m.comp();
    const auto& cs = m.comp_size();
    const int big = int(std::max_element(cs.begin(), cs.end()) - cs.begin());
    auto inside = [&](double x, double y) {
        int tr = m.locate(x, y);
        return tr >= 0 && comp[tr] == big;
    };
    std::vector<std::pair<double, double>> cand;
    const double off[8][2] = {{-3, 0}, {3, 0}, {0, -3}, {0, 3}, {-2, -2}, {2, 2}, {-2, 2}, {2, -2}};
    for (int y = 4; y + 4 < t.h; y += 4)
        for (int x = 4; x + 4 < t.w; x += 4) {
            const double px = x + 0.5, py = y + 0.5;
            bool ok = inside(px, py);
            for (int k = 0; ok && k < 8; ++k) ok = inside(px + off[k][0], py + off[k][1]);
            if (ok) cand.push_back({px, py});
        }
    if (int(cand.size()) < K) throw std::runtime_error("not enough open spawn points on this map");
    std::vector<std::pair<double, double>> out{cand[0]};
    std::vector<double> md(cand.size(), 1e300);
    while (int(out.size()) < K) {
        const auto& last = out.back();
        size_t bi = 0;
        for (size_t i = 0; i < cand.size(); ++i) {
            const double dx = cand[i].first - last.first, dy = cand[i].second - last.second;
            md[i] = std::min(md[i], dx * dx + dy * dy);
            if (md[i] > md[bi]) bi = i;
        }
        out.push_back(cand[bi]);
    }
    return out;
}

// 多支部队的单位摆放和指令（浮点坐标）：建浮点版或定点版世界时共用
struct ArmyUnit {
    double x, y;
    int owner, group;
};
constexpr int ARMY_GROUPS = 16;
std::vector<ArmyUnit> army_units(const std::vector<std::pair<double, double>>& sp, int n, bool war) {
    std::vector<ArmyUnit> out;
    for (int g = 0; g < ARMY_GROUPS; ++g) {
        const int m = n / ARMY_GROUPS + (g < n % ARMY_GROUPS ? 1 : 0);
        const int cols = std::max(1, int(std::ceil(std::sqrt(double(m)))));
        for (int i = 0; i < m; ++i)
            out.push_back({sp[g].first + (double(i % cols) - double(cols - 1) / 2) * 0.8,
                           sp[g].second + (double(i / cols) - (double(m) / double(cols) - 1) / 2) * 0.8, war ? 1 + g % 2 : 1, g});
    }
    return out;
}

int loops_for(int n) {   // bench.py 的 LOOPS
    static const std::map<int, int> L{{100, 60}, {400, 30}, {800, 20}, {1600, 12}, {3200, 8}};
    auto it = L.find(n);
    if (it != L.end()) return it->second;
    return n < 400 ? 60 : 20;
}

// bench.py 的 block()：逐项照搬浮点运算顺序
std::vector<Unit> block(int n, double cx, double cy, int start = 0, double sp = 0.8) {
    int cols = std::max(1, int(std::ceil(std::sqrt(double(n)))));
    std::vector<Unit> out;
    for (int i = 0; i < n; ++i) {
        Unit u;
        u.id = start + i;
        u.tag = "u" + std::to_string(start + i);
        u.type = "ZERGLING";
        u.r = LING_R;
        u.v = LING_SPEED / cfg::LOOPS_PER_GAME_SECOND;
        u.owner = 1;
        u.x = cx + (double(i % cols) - double(cols - 1) / 2) * sp;
        u.y = cy + (double(i / cols) - (double(n) / double(cols) - 1) / 2) * sp;
        out.push_back(u);
    }
    return out;
}

std::vector<int> ids_of(const std::vector<Unit>& us) {
    std::vector<int> v;
    for (const Unit& u : us) v.push_back(u.id);
    return v;
}

// 平地场景的描述：单位、边界、按顺序下的移动指令。浮点版和定点版从同一份描述建世界
struct Move {
    std::vector<int> ids;
    double tx, ty;
};
struct Setup {
    std::vector<Unit> units;
    Rect bounds{0, 0, 128, 128};
    std::vector<Move> moves;
};

void add(Setup& s, std::vector<Unit> us, bool move, double tx = 0, double ty = 0) {
    if (move) s.moves.push_back({ids_of(us), tx, ty});
    s.units.insert(s.units.end(), us.begin(), us.end());
}

Setup flat_setup(const std::string& c, int n) {
    Setup s;
    if (c == "flat_move") add(s, block(n, 30, 64), true, 55, 64);
    else if (c == "flat_cross") {
        add(s, block(n / 2, 40, 64), true, 88, 64);
        add(s, block(n - n / 2, 88, 64, n / 2), true, 40, 64);
    } else if (c == "flat_idle") add(s, block(n, 64, 64), false);
    else if (c == "flat_mixed") {
        int k = n / 4;
        add(s, block(n - k, 64, 76), false);
        add(s, block(k, 20, 40, n - k), true, 108, 40);
    } else if (c == "tile_cross" || c == "tile_mixed" || c == "tile_sparse" || c == "tile_hetero") {
        const int T = std::max(1, n / 400);
        const int tx = std::max(1, int(std::ceil(std::sqrt(T / 2.0)))), ty = (T + tx - 1) / tx;
        const double TW = 64, TH = 32;
        s.bounds = {0, 0, TW * tx, TH * ty};
        int id = 0;
        for (int k = 0; k < T; ++k) {
            double ox = (k % tx) * TW, oy = (k / tx) * TH;
            if (c == "tile_cross" || c == "tile_hetero") {
                auto a = block(200, ox + 25, oy + 16, id), b = block(200, ox + 39, oy + 16, id + 200);
                if (c == "tile_hetero") {   // 每块一种速度（0.70~1.00 倍小狗速度，7 档）：各块走远的时机错开，像真实对局里不同兵种
                    const double f = 0.70 + 0.05 * (k % 7);
                    for (Unit& u : a) u.v *= f;
                    for (Unit& u : b) u.v *= f;
                }
                add(s, a, true, ox + 52, oy + 16);
                add(s, b, true, ox + 12, oy + 16);
            } else if (c == "tile_mixed") {
                add(s, block(300, ox + 36, oy + 16, id), false);
                add(s, block(100, ox + 23, oy + 16, id + 300), true, ox + 58, oy + 16);
            } else {   // tile_sparse：大片闲置单位里只有少数在走
                add(s, block(360, ox + 32, oy + 16, id), false);
                add(s, block(40, ox + 19, oy + 16, id + 360), true, ox + 58, oy + 16);
            }
            id += 400;
        }
    } else {
        throw std::runtime_error("unknown case " + c);
    }
    return s;
}

std::unique_ptr<World> make(const std::string& c, int n, const fs::path& maps_dir, const std::string& map) {
    if (c == "map_army" || c == "map_war") {
        auto t = get_terrain(maps_dir, map);
        auto sp = army_spawns(*t, ARMY_GROUPS);
        auto w = std::make_unique<World>(std::vector<Unit>{}, std::vector<Rect>{}, Rect{0.0, 0.0, double(t->w), double(t->h)}, t);
        std::vector<std::vector<int>> ids(ARMY_GROUPS);
        for (const ArmyUnit& a : army_units(sp, n, c == "map_war")) ids[a.group].push_back(w->add_unit(LING_R, LING_SPEED, a.owner, a.x, a.y).id);
        for (int g = 0; g < ARMY_GROUPS; ++g) {
            const auto& d = sp[(g + ARMY_GROUPS / 2) % ARMY_GROUPS];
            if (!ids[g].empty()) w->move(ids[g], d.first, d.second);
        }
        return w;
    }
    if (c == "map_trip") {
        auto t = get_terrain(maps_dir, "ThunderbirdLE");
        auto w = std::make_unique<World>(std::vector<Unit>{}, std::vector<Rect>{}, Rect{0.0, 0.0, double(t->w), double(t->h)}, t);
        const double sx = 89.0, sy = 123.0;
        int cols = std::max(1, int(std::ceil(std::sqrt(double(n)))));
        w->units.reserve(n);
        std::vector<int> ids;
        for (int i = 0; i < n; ++i) {
            double x = sx + (double(i % cols) - double(cols - 1) / 2) * 0.8;
            double y = sy + (double(i / cols) - (double(n) / double(cols) - 1) / 2) * 0.8;
            ids.push_back(w->add_unit(LING_R, LING_SPEED, 1, x, y).id);
        }
        w->move(ids, 117.0, 58.0);
        return w;
    }
    Setup s = flat_setup(c, n);
    auto w = std::make_unique<World>(s.units, std::vector<Rect>{}, s.bounds);
    for (const Move& m : s.moves) w->move(m.ids, m.tx, m.ty);
    return w;
}

// 定点版：同样的单位摆放（先按浮点算好，再转成 Q12），同样的指令
std::unique_ptr<FxWorld> make_fx(const std::string& c, int n, const fs::path& maps_dir, const std::string& map) {
    using fx::from_double;
    auto T = [](double v) { return from_double(v); };
    if (c == "map_army" || c == "map_war") {
        auto t = get_terrain(maps_dir, map);
        auto sp = army_spawns(*t, ARMY_GROUPS);
        auto ft = fx_terrain(t);
        auto w = std::make_unique<FxWorld>(std::vector<FxUnit>{}, std::vector<FRect>{}, FRect{0, 0, ft->w12(), ft->h12()}, ft);
        w->units.reserve(n);
        std::vector<std::vector<int>> ids(ARMY_GROUPS);
        for (const ArmyUnit& a : army_units(sp, n, c == "map_war"))
            ids[a.group].push_back(w->add_unit(T(LING_R), T(LING_SPEED / cfg::LOOPS_PER_GAME_SECOND), a.owner, T(a.x), T(a.y)).id);
        for (int g = 0; g < ARMY_GROUPS; ++g) {
            const auto& d = sp[(g + ARMY_GROUPS / 2) % ARMY_GROUPS];
            if (!ids[g].empty()) w->move(ids[g], T(d.first), T(d.second));
        }
        return w;
    }
    if (c == "map_trip") {
        auto ft = fx_terrain(get_terrain(maps_dir, "ThunderbirdLE"));
        auto w = std::make_unique<FxWorld>(std::vector<FxUnit>{}, std::vector<FRect>{}, FRect{0, 0, ft->w12(), ft->h12()}, ft);
        const double sx = 89.0, sy = 123.0;
        int cols = std::max(1, int(std::ceil(std::sqrt(double(n)))));
        w->units.reserve(n);
        std::vector<int> ids;
        for (int i = 0; i < n; ++i) {
            double x = sx + (double(i % cols) - double(cols - 1) / 2) * 0.8;
            double y = sy + (double(i / cols) - (double(n) / double(cols) - 1) / 2) * 0.8;
            ids.push_back(w->add_unit(T(LING_R), T(LING_SPEED / cfg::LOOPS_PER_GAME_SECOND), 1, T(x), T(y)).id);
        }
        w->move(ids, T(117.0), T(58.0));
        return w;
    }
    Setup s = flat_setup(c, n);
    std::vector<FxUnit> us;
    us.reserve(s.units.size());
    for (const Unit& u : s.units) us.push_back(to_fx(u));
    auto w = std::make_unique<FxWorld>(std::move(us), std::vector<FRect>{}, to_fx(s.bounds));
    for (const Move& m : s.moves) w->move(m.ids, T(m.tx), T(m.ty));
    return w;
}

inline double ux(const Unit& u) { return u.x; }
inline double uy(const Unit& u) { return u.y; }
inline double ux(const FxUnit& u) { return fx::to_double(u.x); }
inline double uy(const FxUnit& u) { return fx::to_double(u.y); }

// 跑完后的状态哈希（FNV-1a）：浮点版用 double 的位模式，定点版用 Q12 整数
unsigned long long hash_world(const World& w) {
    unsigned long long h = 1469598103934665603ULL;
    for (const Unit& u : w.units)
        for (double v : {u.x, u.y}) {
            unsigned long long b;
            std::memcpy(&b, &v, 8);
            for (int k = 0; k < 8; ++k) {
                h ^= (b >> (8 * k)) & 0xFF;
                h *= 1099511628211ULL;
            }
        }
    return h;
}
unsigned long long hash_world(const FxWorld& w) { return w.state_hash(); }

void reset_prof(World&) {}
void reset_prof(FxWorld& w) {
    for (double& p : w.prof) p = 0;
    for (double& p : w.pstat) p = 0;
}
std::string prof_line(const World&, int) { return ""; }
std::string prof_line(const FxWorld& w, int loops) {
    if (!g_par.profile) return "";
    std::string s = "    phases ms/loop:";
    char buf[256];
    for (int k = 0; k < FxWorld::NPROF; ++k) {
        std::snprintf(buf, sizeof buf, " %s %.3f", FxWorld::prof_names[k], w.prof[k] / loops);
        s += buf;
    }
    std::snprintf(buf, sizeof buf, " | repairs %lld | per loop: full %.2f local %.2f", w.repairs, double(w.full_rebuilds) / w.loop,
                  double(w.local_updates) / w.loop);
    s += buf;
    if (w.local_updates) {
        std::snprintf(buf, sizeof buf, " (far %.0f aff %.0f per update) relayouts %lld/%lld", double(w.local_far) / w.local_updates,
                      double(w.local_aff) / w.local_updates, w.slot_relayouts, w.anchor_relayouts);
        s += buf;
    }
    if (w.pstat[0] > 0) {   // 寻路：每 loop 的规划次数（完整 A* / 走廊重算）、A* 弹出的节点数、看路次数
        std::snprintf(buf, sizeof buf, " | path per loop: plan %.1f (A* %.1f, reuse %.1f) pops %.0f look %.0f", w.pstat[0] / loops,
                      w.pstat[1] / loops, w.pstat[2] / loops, w.pstat[3] / loops, w.pstat[4] / loops);
        s += buf;
    }
    if (w.blk_rebuilds || w.blk_updates) {
        std::snprintf(buf, sizeof buf, " | blocks per loop: rebuild %.2f update %.2f (moved %.0f per update)", double(w.blk_rebuilds) / w.loop,
                      double(w.blk_updates) / w.loop, w.blk_updates ? double(w.blk_moves) / w.blk_updates : 0.0);
        s += buf;
    }
    return s;
}
std::string g_last_prof;
double g_first_ms = 0;
std::string g_first_stats;
std::string first_stats(const World&) { return ""; }
std::string first_stats(const FxWorld& w) {   // 第一个 loop 的寻路统计（g_par.profile 时）
    if (!g_par.profile) return "";
    char b[160];
    std::snprintf(b, sizeof b, " (A* %.0f, pops %.0f, plan cpu %.2f ms)", w.pstat[1], w.pstat[3], w.prof[15]);
    return b;
}

// 预热 + 计时；dump 非空时写出跑完后的位置
template <class W>
double time_world(W& w, int loops, int& units, unsigned long long& hash, const fs::path& dump) {
    auto f0 = std::chrono::steady_clock::now();
    w.step();
    g_first_ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - f0).count();
    g_first_stats = first_stats(w);
    for (int i = 1; i < WARMUP; ++i) w.step();
    reset_prof(w);
    auto t0 = std::chrono::steady_clock::now();
    for (int i = 0; i < loops; ++i) w.step();
    double ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count() / loops;
    g_last_prof = prof_line(w, loops);
    if (!g_last_prof.empty()) {
        char b[96];
        std::snprintf(b, sizeof b, " | first loop %.2f ms", g_first_ms);
        g_last_prof += b + g_first_stats;
    }
    units = int(w.units.size());
    hash = hash_world(w);
    if (!dump.empty()) {
        fs::create_directories(dump.parent_path());
        FILE* f = platform::open_write(dump);
        std::fprintf(f, "loops,%d\nid,x,y\n", WARMUP + loops);
        for (const auto& u : w.units) std::fprintf(f, "%d,%.17g,%.17g\n", u.id, ux(u), uy(u));
        std::fclose(f);
    }
    return ms;
}

struct Result {
    std::string c;
    int n, loops, reps, threads;
    double ms, ms_min, ms_max;
    unsigned long long hash;
};

}  // namespace

int run_bench(const BenchArgs& a) {
    std::vector<std::pair<std::string, std::vector<int>>> sizes;
    if (a.army)
        sizes = {{"map_army", {800, 1600, 3200, 6400, 12800}}, {"map_war", {800, 1600, 3200, 6400, 12800}}};
    else if (a.scale)
        sizes = {{"tile_cross", {3200, 6400, 12800, 25600, 51200}},
                 {"tile_mixed", {3200, 6400, 12800, 25600, 51200}},
                 {"tile_sparse", {3200, 6400, 12800, 25600, 51200}},
                 {"tile_hetero", {3200, 6400, 12800, 25600, 51200}}};
    else if (a.quick)
        sizes = {{"flat_move", {100, 400}}, {"flat_cross", {100, 400}}, {"flat_idle", {400}}, {"flat_mixed", {400}},
                 {"map_trip", {48, 200}}};
    else
        sizes = {{"flat_move", {100, 400, 1600, 3200}}, {"flat_cross", {100, 400, 1600, 3200}}, {"flat_idle", {400, 1600}},
                 {"flat_mixed", {400, 1600, 3200}}, {"map_trip", {48, 200, 800}}};
    if (!a.extra_sizes.empty() && a.replace_sizes)
        for (auto& [c, ns] : sizes) ns.clear();
    for (auto& [c, ns] : sizes)
        for (int extra : a.extra_sizes)
            if (c != "map_trip" || extra <= 3200) ns.push_back(extra);
    std::vector<int> threads = a.threads.empty() ? std::vector<int>{1} : a.threads;
    if (!a.fixed && (threads.size() > 1 || threads[0] != 1)) {
        std::fprintf(stderr, "--threads only applies to --fixed; running the float version single-threaded\n");
        threads = {1};
    }
    g_par.colored = a.colored;
    std::map<std::pair<std::string, int>, double> ref;
    if (!a.compare.empty()) {
        std::ifstream in(a.compare, std::ios::binary);
        std::stringstream ss;
        ss << in.rdbuf();
        json::Value j = json::parse(ss.str());
        for (const auto& r : j["results"].arr) ref[{r["case"].str, int(r["n"].num)}] = r["ms_per_loop"].num;
    }
    std::printf("| case | units | threads | ms/loop (median) | min~max | us/unit | of 44.6 ms budget | speedup vs %d thr | same state |%s\n",
                threads[0], ref.empty() ? "" : " compare | speedup |");
    std::printf("|---|---|---|---|---|---|---|---|---|%s\n", ref.empty() ? "" : "---|---|");
    std::vector<Result> res;
    bool all_same = true;
    for (auto& [c, ns] : sizes) {
        if (!a.only.empty() && std::find(a.only.begin(), a.only.end(), c) == a.only.end()) continue;
        if (a.only.empty() && (c == "tile_sparse" || c == "tile_hetero")) continue;
        for (int n : ns) {
            int loops = a.loops > 0 ? a.loops : loops_for(n);
            double ms0 = 0;
            unsigned long long h0 = 0;
            for (size_t ti = 0; ti < threads.size(); ++ti) {
                g_par.threads = threads[ti];
                std::vector<double> samples;
                int units = 0;
                unsigned long long h = 0, hrep = 0;
                for (int rep = 0; rep < a.reps; ++rep) {
                    fs::path dump;
                    if (rep == 0 && ti == 0 && !a.dump_dir.empty())
                        dump = a.dump_dir / fs::u8path(c + "_" + std::to_string(n) + ".csv");
                    if (a.fixed) samples.push_back(time_world(*make_fx(c, n, a.maps_dir, a.map), loops, units, hrep, dump));
                    else samples.push_back(time_world(*make(c, n, a.maps_dir, a.map), loops, units, hrep, dump));
                    if (rep == 0) h = hrep;
                    else if (hrep != h) all_same = false;   // 同一线程数的重复也必须相同
                }
                std::vector<double> s = samples;
                std::sort(s.begin(), s.end());
                Result r{c, units, loops, a.reps, threads[ti], s[s.size() / 2], s.front(), s.back(), h};
                res.push_back(r);
                if (ti == 0) {
                    ms0 = r.ms;
                    h0 = h;
                }
                bool same = h == h0;
                all_same = all_same && same;
                std::printf("| %s | %d | %d | %.3f | %.3f~%.3f | %.3f | %.1f%% | %.2fx | %s |", c.c_str(), units, r.threads, r.ms,
                            r.ms_min, r.ms_max, r.ms / units * 1000.0, r.ms / 44.6 * 100.0, ms0 / r.ms, same ? "yes" : "NO");
                auto it = ref.find({c, n});
                if (!ref.empty()) {
                    if (it != ref.end()) std::printf(" %.3f | %.2fx |", it->second, it->second / r.ms);
                    else std::printf(" - | - |");
                }
                std::printf("\n");
                if (!g_last_prof.empty()) std::printf("%s\n", g_last_prof.c_str());
                std::fflush(stdout);
            }
        }
    }
    g_par.threads = 1;
    fs::create_directories(a.out_dir);
    char stamp[32];
    std::time_t now = std::time(nullptr);
    std::tm tmv;
#ifdef _WIN32
    localtime_s(&tmv, &now);
#else
    localtime_r(&now, &tmv);
#endif
    std::strftime(stamp, sizeof stamp, "%Y%m%d_%H%M%S", &tmv);
    fs::path p = a.out_dir / fs::u8path(std::string("bench_") + stamp + "_" + a.label + ".json");
    FILE* f = platform::open_write(p);
    std::fprintf(f, "{\"label\": \"%s\", \"reps\": %d, \"fixed\": %s, \"colored\": %s, \"results\": [\n", a.label.c_str(), a.reps,
                 a.fixed ? "true" : "false", a.colored ? "true" : "false");
    for (size_t i = 0; i < res.size(); ++i) {
        const Result& r = res[i];
        std::fprintf(f, "  {\"case\": \"%s\", \"n\": %d, \"threads\": %d, \"ms_per_loop\": %.4f, \"us_per_unit\": %.4f, \"loops\": %d, "
                        "\"reps\": %d, \"ms_min\": %.4f, \"ms_max\": %.4f, \"hash\": \"%016llx\"}%s\n",
                     r.c.c_str(), r.n, r.threads, r.ms, r.ms / r.n * 1000.0, r.loops, r.reps, r.ms_min, r.ms_max, r.hash,
                     i + 1 < res.size() ? "," : "");
    }
    std::fprintf(f, "]}\n");
    std::fclose(f);
    std::printf("\n[saved] %s\n", p.u8string().c_str());
    if (!all_same) std::printf("WARNING: final states differ between thread counts or repetitions\n");
    return all_same ? 0 : 1;
}
