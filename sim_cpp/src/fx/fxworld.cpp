// 定点版世界：逐条对应 world.cpp（浮点参照版），数值全部是整数。每处换算的写法：
//   a * b（两个 Q12）→ mul(a, b)；a / b → qdiv(a, b)；a * b * c → 一次舍入的 rdiv(a*b*c, ONE²)；
//   sqrt(dx² + dy²) → len(dx, dy)；比较时尽量保留 Q24 中间值、不先舍入。
// 并行的做法和哪些阶段逐位不变见 fxworld.hpp 开头。
#include "fxworld.hpp"

#include <algorithm>
#include <cassert>
#include <chrono>
#include <cstddef>
#include <stdexcept>
#ifdef _OPENMP
#include <omp.h>
#endif

using namespace fx;
using namespace fxcfg;

FxPar g_par;

namespace {
inline int thread_id() {
#ifdef _OPENMP
    return omp_get_thread_num();
#else
    return 0;
#endif
}
inline int team_size() {
#ifdef _OPENMP
    return omp_get_num_threads();
#else
    return 1;
#endif
}

// FxHot 里的 int32：存回去之前确认没有溢出（坐标范围在构造时检查过，这里只是保险）
inline int32_t n32(q v) {
    assert(v >= INT32_MIN && v <= INT32_MAX);
    return int32_t(v);
}

// 每 loop 开始时的重置（只动自己）。让路预算、pressed 在 hot_in 里重置
inline void reset_unit(FxUnit& u) {
    u.pushed = u.eblock = false;
    u.dx = u.dy = 0;
    u.moved = dist(u.x, u.y, u.px, u.py);
    u.px = u.x;
    u.py = u.y;
    u.arrived_now = false;
}
}  // namespace

FxWorld::Ctx& FxWorld::ctx() { return ctx_[thread_id()]; }

FxWorld::FxWorld(std::vector<FxUnit> us, std::vector<FRect> rects, FRect bounds, std::shared_ptr<FxTerrain> terrain)
    : units(std::move(us)), rects_(std::move(rects)), bounds_(bounds), terrain_(std::move(terrain)), pf_(rects_, bounds_) {
    std::sort(units.begin(), units.end(), [](const FxUnit& a, const FxUnit& b) { return a.id < b.id; });
    if (terrain_ && !rects_.empty()) throw std::runtime_error("fixed-point terrain with rects is not supported yet");
    for (FxUnit& u : units) {
        u.best = BIG;
        u.px = u.x;
        u.py = u.y;
        u.home = {u.x, u.y};
        maxr_ = qmax(maxr_, u.r);
        any_unarmed_ = any_unarmed_ || u.unarmed;
        if (!terrain_) pf_.prepare(u.r);   // 可见图按半径缓存：先建好，并行寻路时只读
        if (std::find(owners_seen_.begin(), owners_seen_.end(), u.owner) == owners_seen_.end()) owners_seen_.push_back(u.owner);
    }
    n_owners_ = int(owners_seen_.size());
    check_range();
}

// FxHot 用 int32 存 Q12：地图边界、半径、速度、推挤优先级都要在范围内（±2^28 = ±65536 格，远大于任何 SC2 地图）
void FxWorld::check_range(const FxUnit* only) const {
    const q lim = q(1) << 28;
    auto in = [&](q v) { return v > -lim && v < lim; };
    if (!in(bounds_.x0) || !in(bounds_.x1) || !in(bounds_.y0) || !in(bounds_.y1)) throw std::runtime_error("map bounds too large for FxHot");
    const FxUnit* b = only ? only : units.data();
    const FxUnit* e = only ? only + 1 : units.data() + units.size();
    for (const FxUnit* p = b; p != e; ++p) {
        const FxUnit& u = *p;
        if (!in(u.x) || !in(u.y) || u.r < 0 || u.r >= lim || u.v < 0 || u.v >= lim || u.pp < INT16_MIN || u.pp > INT16_MAX)
            throw std::runtime_error("unit field out of FxHot range (id " + std::to_string(u.id) + ")");
    }
}

// 移动阶段之后把碰撞阶段要用的字段抄进 FxHot（推出记忆、锚点不动：它们只存在 FxHot 里、跨 loop 保留）
void FxWorld::hot_in(int i) {
    const FxUnit& u = units[i];
    FxHot& h = hot_[i];
    h.x = n32(u.x);
    h.y = n32(u.y);
    h.px = n32(u.px);
    h.py = n32(u.py);
    h.dx = n32(u.dx);
    h.dy = n32(u.dy);
    h.r = n32(u.r);
    h.v = n32(u.v);
    h.budget = h.v;   // 每 loop 的让路预算 = 速度
    h.owner = u.owner;
    h.pp = int16_t(u.pp);
    h.state = uint8_t(u.state);
    h.pushed = h.pressed = h.eblock = false;
}

// 最后一轮推出之后抄回去：位置和之后的阶段要读的两个标志
void FxWorld::hot_out(int i) {
    FxUnit& u = units[i];
    const FxHot& h = hot_[i];
    u.x = h.x;
    u.y = h.y;
    u.pushed = h.pushed;
    u.eblock = h.eblock;
}

FxUnit& FxWorld::add_unit(q r, q v, int owner, q x, q y) {
    int uid = units.empty() ? 0 : units.back().id + 1;
    if (terrain_ && terrain_->locate12({x, y}) == -1) {
        auto p = terrain_->nearest_walkable({x, y});
        if (p) {
            x = p->x;
            y = p->y;
        }
    }
    FxUnit u;
    u.id = uid;
    u.tag = "u" + std::to_string(uid);
    u.r = r;
    u.v = v;
    u.owner = owner;
    u.x = x;
    u.y = y;
    u.best = BIG;
    u.px = x;
    u.py = y;
    u.home = {x, y};
    units.push_back(u);
    maxr_ = qmax(maxr_, r);
    if (!terrain_) pf_.prepare(r);
    if (std::find(owners_seen_.begin(), owners_seen_.end(), owner) == owners_seen_.end()) owners_seen_.push_back(owner);
    n_owners_ = int(owners_seen_.size());
    static_(units.back().x, units.back().y, r);
    pairs_valid_ = false;
    check_range(&units.back());
    return units.back();
}

unsigned long long FxWorld::state_hash() const {
    unsigned long long h = 1469598103934665603ULL;
    auto mix = [&](int64_t v) {
        for (int k = 0; k < 8; ++k) {
            h ^= (unsigned long long)((v >> (8 * k)) & 0xFF);
            h *= 1099511628211ULL;
        }
    };
    for (const FxUnit& u : units) {
        mix(u.x);
        mix(u.y);
    }
    return h;
}

// ---------- 指令 ----------
void FxWorld::move(const std::vector<int>& ids_in, q tx, q ty) {
    std::vector<int> ids = ids_in;
    std::sort(ids.begin(), ids.end());
    ++cmd_;
    std::vector<FxUnit*> us;
    for (int id : ids) us.push_back(&units[id]);
    q x0 = us[0]->x, x1 = x0, y0 = us[0]->y, y1 = y0;
    for (FxUnit* u : us) {
        x0 = qmin(x0, u->x); x1 = qmax(x1, u->x);
        y0 = qmin(y0, u->y); y1 = qmax(y1, u->y);
    }
    bool inside = x0 <= tx && tx <= x1 && y0 <= ty && ty <= y1;
    q ox0 = us[0]->x - us[0]->r, ox1 = us[0]->x + us[0]->r, oy0 = us[0]->y - us[0]->r, oy1 = us[0]->y + us[0]->r;
    for (FxUnit* u : us) {
        ox0 = qmin(ox0, u->x - u->r); ox1 = qmax(ox1, u->x + u->r);
        oy0 = qmin(oy0, u->y - u->r); oy1 = qmax(oy1, u->y + u->r);
    }
    bool formation = us.size() > 1 && !inside && qmax(ox1 - ox0, oy1 - oy0) <= FORMATION_MAX_SIDE;
    for (FxUnit* u : us) {
        // 目标 + 自身相对包围盒中心的偏移：u − (x0 + x1)/2 = (2u − x0 − x1)/2
        u->goal = formation ? FPt{tx + rdiv(2 * u->x - x0 - x1, 2), ty + rdiv(2 * u->y - y0 - y1, 2)} : FPt{tx, ty};
        u->converge = us.size() > 1 && !formation;
        u->state = State::Move;
        u->base_state = State::Idle;
        u->path.clear();
        u->since_plan = 0;
        u->cmd = cmd_;
        u->best = BIG;
        u->stuck = 0;
        u->detour_side = 0;
        u->flee_src = nullptr;
    }
    if (int(cmd_sqrtn_.size()) <= cmd_) cmd_sqrtn_.resize(size_t(cmd_) + 1, 0);
    cmd_sqrtn_[cmd_] = q(isqrt_round(uint64_t(us.size()) * uint64_t(ONE * ONE)));   // √N，Q12
}

void FxWorld::hold(const std::vector<int>& ids) {
    for (int id : ids) {
        FxUnit& u = units[id];
        u.state = u.base_state = State::Hold;
        u.path.clear();
        u.home = {u.x, u.y};
        u.detour_side = 0;
        u.flee_src = nullptr;
        u.leash = true;
    }
}

// ---------- 空间网格、候选碰撞对、分块（只影响速度；分块着色时决定处理顺序）----------
void FxWorld::build_grid(FxGrid& g, const int* ids, int n, q margin) {
    g.build(ids, n, [&](int i) { return std::make_pair(units[i].x, units[i].y); }, 2 * maxr_ + margin,
            bounds_.x0 - 2 * ONE, bounds_.y0 - 2 * ONE, bounds_.x1 + 2 * ONE, bounds_.y1 + 2 * ONE, nthreads());
}

// 按阵营分开的锁定网格：锁定只查其他阵营，只有一个阵营时没人会查，不用建（结果不变）。
// 先按阵营稳定分桶（一列、每个阵营一行，阵营内 id 升序），再逐个阵营建网格
void FxWorld::build_owner_grids() {
    if (!g_opt.grid || n_owners_ < 2) return;
    const int n = int(units.size());
    std::vector<int> sorted_owners = owners_seen_;
    std::sort(sorted_owners.begin(), sorted_owners.end());
    own_cell_.resize(n);
    sort_.run(
        n,
        [&](int i) { return int(std::lower_bound(sorted_owners.begin(), sorted_owners.end(), units[i].owner) - sorted_owners.begin()); },
        own_cell_.data(), n_owners_, nthreads(), nullptr, own_start_, own_items_);
    for (int k = 0; k < n_owners_; ++k)
        build_grid(owner_grid_[sorted_owners[k]], own_items_.data() + own_start_[k], own_start_[k + 1] - own_start_[k], PAIR_MARGIN);
}

// ---------- 候选碰撞对：按锚点定义，局部更新 ----------
// 每个单位有一个锚点 (ax, ay)。候选表完全由锚点决定：cand_[a] = { b > a : |锚点 a − 锚点 b| < a.r + b.r + margin }（升序）。
// 只要每个单位离自己的锚点不超过 lim = (margin − PAIR_MARGIN)/2，当前距离 < 半径和 + PAIR_MARGIN 的一对，
// 锚点距离就 < 半径和 + margin，一定在表里 —— 和"每轮用 PAIR_MARGIN 重找"等价（只多出不接触的对，resolve 直接返回）。
// 某些单位离锚点太远时，只把它们重新锚定，并重算锚点格子里它们旧、新锚点周围 3×3 格中所有单位的表：
// 一对的锚点距离 < 2·maxr + margin = 格子边长，所以表里含有（或应该含有）这个单位的，只可能在这些格子里。
// 这样表始终和"按当前锚点从头建"完全相同（分块着色的方块大小推导要求表里没有过时的对）。
// 受影响的单位超过 1/local_aff_frac（或走远的超过 1/4）时整张重建更便宜。

int FxWorld::acell(q x, q y) const {
    int cx = int(std::clamp<int64_t>(floordiv(x - acx0_, acell_size_), 0, acnx_ - 1));
    int cy = int(std::clamp<int64_t>(floordiv(y - acy0_, acell_size_), 0, acny_ - 1));
    return cy * acnx_ + cx;
}

// 把 a 的候选（升序）接在 out 后面，返回个数
int FxWorld::list_for(int a, q margin, std::vector<int>& out) const {
    const size_t s0 = out.size();
    const FxHot& A = hot_[a];
    const int c = acell_of_[a], cx = c % acnx_, cy = c / acnx_;
    const q ar = q(A.r) + margin, ax = A.ax, ay = A.ay;
    const AEnt* ent = aent_.data();
    for (int iy = std::max(0, cy - 1); iy <= std::min(acny_ - 1, cy + 1); ++iy)
        for (int ix = std::max(0, cx - 1); ix <= std::min(acnx_ - 1, cx + 1); ++ix) {
            const int cc = iy * acnx_ + ix;
            const AEnt* e = ent + aoff_[cc];
            for (int j = 0, m = acnt_[cc]; j < m; ++j) {
                if (e[j].id <= a) continue;
                q R = ar + e[j].r, dx = ax - e[j].x, dy = ay - e[j].y;
                if (dx * dx + dy * dy < R * R) out.push_back(e[j].id);
            }
        }
    std::sort(out.begin() + s0, out.end());
    return int(out.size() - s0);
}

// 连续数组按 id 顺序排布，每个单位的区段比表长多留 g_par.slot_pad 个空位：局部更新时装得下就原地改，
// 装不下就挪到数组末尾（这个单位暂时失去内存连续性）；挪走的单位多了就按 id 顺序重新紧凑排布（这里）。
// 并行：每个线程负责一段连续的 id，先各自求和，排好段的前缀和，再各自写偏移、复制（一个并行区）
void FxWorld::layout_compact() {
    const int n = int(units.size());
    const int T = nthreads();
    const int pad = g_par.slot_pad;
    auto place = [&](int lo, int hi, size_t run) {
        for (int a = lo; a < hi; ++a) {
            std::copy(pflat_.begin() + poff_[a], pflat_.begin() + poff_[a] + pcnt_[a], pflat2_.begin() + run);
            poff_[a] = run;
            pcap_[a] = pcnt_[a] + pad;
            run += pcap_[a];
        }
    };
    if (T <= 1) {
        size_t run = 0;
        for (int a = 0; a < n; ++a) run += size_t(pcnt_[a]) + pad;
        pflat2_.resize(run);
        place(0, n, 0);
    } else {
        poff_part_.assign(size_t(T) + 1, 0);
#pragma omp parallel num_threads(T)
        {
            const int t = fxpar::tid(), nt = fxpar::team();
            int lo, hi;
            fxpar::chunk(n, t, nt, lo, hi);
            size_t s = 0;
            for (int a = lo; a < hi; ++a) s += size_t(pcnt_[a]) + pad;
            poff_part_[t + 1] = s;
#pragma omp barrier
#pragma omp single
            {
                for (int u = 0; u < nt; ++u) poff_part_[u + 1] += poff_part_[u];
                pflat2_.resize(poff_part_[nt]);
            }
            place(lo, hi, poff_part_[t]);
        }
    }
    pflat_.swap(pflat2_);
    relocated_ = 0;
}
// 重排锚点格子：格子内按 id 升序，每格多留 1 + 个数/4 个空位。reanchor = true 时先把每个单位的锚点设成当前位置
// （整张重建），否则按现有锚点（acell_of_、ax/ay）重排。一个并行区：分桶 + 写项 + 算容量。
// 第一遍按 id 顺序读单位时顺便把要写的项抄进紧凑的 asrc_，写项时（按格子顺序，跳着访问）只读它，不再去读单位本身
void FxWorld::alayout(bool reanchor) {
    const int n = int(units.size());
    const int nb = acnx_ * acny_;
    const int T = nthreads();
    acell_of_.resize(n);
    acap_.resize(nb);
    asrc_.resize(n);
    sort_.run(
        n, nb, T,
        [&](int i) {
            FxHot& h = hot_[i];
            if (reanchor) {
                h.ax = h.x;
                h.ay = h.y;
                acell_of_[i] = acell(h.x, h.y);
            }
            asrc_[i] = {h.ax, h.ay, i, h.r};
            return acell_of_[i];
        },
        acell_of_.data(), [](int m) { return 1 + m / 4; }, aoff_, &acnt_, [&](int total) { aent_.resize(total); },
        [&](int pos, int i) { aent_[pos] = asrc_[i]; },
        [&](int t, int nt) {
            int lo, hi;
            fxpar::chunk(nb, t, nt, lo, hi);
            for (int c = lo; c < hi; ++c) acap_[c] = acnt_[c] + 1 + acnt_[c] / 4;
        });
    arelocated_ = 0;
}

// 往格子 c 加一项；装不下就把这个格子挪到数组末尾（容量放大一些）
void FxWorld::ainsert(int c, const AEnt& e) {
    if (acnt_[c] == acap_[c]) {
        const int cap = acnt_[c] + 2 + acnt_[c] / 4;
        const int off = int(aent_.size());
        aent_.resize(size_t(off) + cap);
        std::copy(aent_.begin() + aoff_[c], aent_.begin() + aoff_[c] + acnt_[c], aent_.begin() + off);
        aoff_[c] = off;
        acap_[c] = cap;
        ++arelocated_;
    }
    aent_[size_t(aoff_[c]) + acnt_[c]++] = e;
}
void FxWorld::full_pairs(q margin) {
    using clk = std::chrono::steady_clock;
    clk::time_point t0 = g_par.profile ? clk::now() : clk::time_point{};
    auto lap = [&](int k) {
        if (!g_par.profile) return;
        clk::time_point t1 = clk::now();
        prof[k] += std::chrono::duration<double, std::milli>(t1 - t0).count();
        t0 = t1;
    };
    const int n = int(units.size());
    const int T = nthreads();
    acell_size_ = 2 * maxr_ + margin;
    acx0_ = bounds_.x0 - 2 * ONE;
    acy0_ = bounds_.y0 - 2 * ONE;
    acnx_ = int(floordiv(bounds_.x1 + 2 * ONE - acx0_, acell_size_) + 1);
    acny_ = int(floordiv(bounds_.y1 + 2 * ONE - acy0_, acell_size_) + 1);
    alayout(true);
    lap(8);
    // 按段找候选：每段是连续的一段 id，候选依次接在这段自己的缓冲区后面（段内按 id 顺序），顺便记下每段（含空位）的总长
    const int pad = g_par.slot_pad;
    const int C = T > 1 ? 32 * T : 1;
    chunk_buf_.resize(C);
    chunk_tot_.resize(size_t(C) + 1);
    pcnt_.resize(n);
    pcap_.resize(n);
    poff_.resize(n);
#pragma omp parallel for schedule(dynamic, 1) num_threads(T) if (T > 1)
    for (int ch = 0; ch < C; ++ch) {
        int lo, hi;
        fxpar::chunk(n, ch, C, lo, hi);
        std::vector<int>& buf = chunk_buf_[ch];
        buf.clear();
        size_t tot = 0;
        for (int a = lo; a < hi; ++a) {
            pcnt_[a] = list_for(a, margin, buf);
            tot += size_t(pcnt_[a]) + pad;
        }
        chunk_tot_[ch + 1] = tot;
    }
    lap(10);
    // 排进连续数组：段的前缀和（串行，C 项），再各段并行复制
    chunk_tot_[0] = 0;
    for (int ch = 0; ch < C; ++ch) chunk_tot_[ch + 1] += chunk_tot_[ch];
    pflat_.resize(chunk_tot_[C]);
#pragma omp parallel for schedule(dynamic, 1) num_threads(T) if (T > 1)
    for (int ch = 0; ch < C; ++ch) {
        int lo, hi;
        fxpar::chunk(n, ch, C, lo, hi);
        const int* src = chunk_buf_[ch].data();
        size_t run = chunk_tot_[ch];
        for (int a = lo; a < hi; ++a) {
            std::copy(src, src + pcnt_[a], pflat_.begin() + run);
            src += pcnt_[a];
            poff_[a] = run;
            pcap_[a] = pcnt_[a] + pad;
            run += pcap_[a];
        }
    }
    relocated_ = 0;
    lap(11);
    ++full_rebuilds;
}

// 返回 false = 受影响的单位太多（超过 1/local_aff_frac），什么都没改，调用方改做整张重建
bool FxWorld::local_pairs(q margin, const std::vector<int>& far) {
    using clk = std::chrono::steady_clock;
    clk::time_point t0 = g_par.profile ? clk::now() : clk::time_point{};
    auto lap = [&](int k) {
        if (!g_par.profile) return;
        clk::time_point t1 = clk::now();
        prof[k] += std::chrono::duration<double, std::milli>(t1 - t0).count();
        t0 = t1;
    };
    const int n = int(units.size());
    const int nb = acnx_ * acny_;
    // 1. 先标出受影响的格子（还不改任何东西）：走远的单位旧、新锚点格子周围的 3×3 格。受影响的单位 = 这些格子里的单位
    //    （每个单位只在一个格子里，不会重复）。挪格子前后这个集合相同：只有走远的单位换格子，旧、新格子都标了。
    //    边标边数，超过 1/local_aff_frac 立刻放弃
    old_cell_.resize(far.size());
    new_cell_.resize(far.size());
    for (size_t k = 0; k < far.size(); ++k) {
        old_cell_[k] = acell_of_[far[k]];
        new_cell_[k] = acell(hot_[far[k]].x, hot_[far[k]].y);
    }
    amark_.resize(nb, 0);
    mcells_.clear();
    int64_t naff = 0;
    auto mark_around = [&](int c) {
        const int cx = c % acnx_, cy = c / acnx_;
        for (int iy = std::max(0, cy - 1); iy <= std::min(acny_ - 1, cy + 1); ++iy)
            for (int ix = std::max(0, cx - 1); ix <= std::min(acnx_ - 1, cx + 1); ++ix) {
                const int cc = iy * acnx_ + ix;
                if (amark_[cc]) continue;
                amark_[cc] = 1;
                mcells_.push_back(cc);
                naff += acnt_[cc];
            }
    };
    for (size_t k = 0; k < far.size(); ++k) {
        mark_around(old_cell_[k]);
        if (new_cell_[k] != old_cell_[k]) mark_around(new_cell_[k]);
        if (naff * g_par.local_aff_frac > n) {   // 局部更新不划算
            for (int c : mcells_) amark_[c] = 0;
            lap(9);
            return false;
        }
    }
    // 2. 重新锚定，挪格子
    for (size_t k = 0; k < far.size(); ++k) {
        const int u = far[k];
        FxHot& U = hot_[u];
        U.ax = U.x;
        U.ay = U.y;
        const int oc = old_cell_[k], nc = new_cell_[k];
        AEnt* e = aent_.data() + aoff_[oc];
        int j = 0;
        while (e[j].id != u) ++j;
        if (nc == oc) {
            e[j].x = U.x;
            e[j].y = U.y;
        } else {
            e[j] = e[--acnt_[oc]];
            ainsert(nc, {U.x, U.y, u, U.r});
            acell_of_[u] = nc;
        }
    }
    if (int64_t(arelocated_) * 16 > nb) {
        alayout(false);
        ++anchor_relayouts;
    }
    // 3. 受影响的单位
    aff_.clear();
    for (int c : mcells_) {
        const AEnt* e = aent_.data() + aoff_[c];
        for (int j = 0; j < acnt_[c]; ++j) aff_.push_back(e[j].id);
        amark_[c] = 0;
    }
    lap(9);
    // 4. 重算这些单位的表并写回：装得下原地改（并行；找候选只读锚点格子，不读 pflat_），
    //    装不下的记下来，之后串行重算一遍、挪到数组末尾；挪走的太多就整体重新紧凑排布
    const int na = int(aff_.size());
    ovf_.assign(na, 0);
#pragma omp parallel for schedule(dynamic, 16) num_threads(g_par.threads) if (par_ && na >= 256)
    for (int k = 0; k < na; ++k) {
        const int a = aff_[k];
        std::vector<int>& tmp = ctx().q3;
        tmp.clear();
        const int sz = list_for(a, margin, tmp);
        if (sz > pcap_[a]) {
            ovf_[k] = 1;
            continue;
        }
        pcnt_[a] = sz;
        std::copy(tmp.begin(), tmp.end(), pflat_.begin() + poff_[a]);
    }
    lap(10);
    std::vector<int>& tmp = ctx_[0].q3;
    for (int k = 0; k < na; ++k) {
        if (!ovf_[k]) continue;
        const int a = aff_[k];
        tmp.clear();
        const int sz = list_for(a, margin, tmp);
        poff_[a] = pflat_.size();
        pcap_[a] = sz + g_par.slot_pad;
        pflat_.resize(pflat_.size() + pcap_[a]);
        ++relocated_;
        pcnt_[a] = sz;
        std::copy(tmp.begin(), tmp.end(), pflat_.begin() + poff_[a]);
    }
    if (int64_t(relocated_) * 16 > n) {
        layout_compact();
        ++slot_relayouts;
    }
    lap(11);
    ++local_updates;
    local_far += (long long)far.size();
    local_aff += na;
    return true;
}
// 分块着色：每一轮按单位的**当前**位置分块（所以结果只取决于位置，和候选对什么时候重建、余量多大无关）。
// 候选表里的一对 (a, b) 当前距离 < 2·maxr + 2·margin − PAIR_MARGIN（建表距离 + 两边各自离锚点 ≤ (margin − PAIR)/2），
// 方块边长取 2·(2·maxr + 2·BLOCK_MARGIN − PAIR_MARGIN) + 1/4096 > 2 倍这个距离：同色方块的候选对涉及的单位互不相交。
// 不接触的候选对 resolve 直接返回、没有作用，所以多出来的候选不影响结果。
void FxWorld::blk_geom() {
    blk_size_ = 2 * (2 * maxr_ + 2 * BLOCK_MARGIN - PAIR_MARGIN) + 1;
    blk_x0_ = bounds_.x0 - 2 * ONE;
    blk_y0_ = bounds_.y0 - 2 * ONE;
    blk_nx_ = int(floordiv(bounds_.x1 + 2 * ONE - blk_x0_, blk_size_) + 1);
    blk_ny_ = int(floordiv(bounds_.y1 + 2 * ONE - blk_y0_, blk_size_) + 1);
}

int FxWorld::block_of(const FxHot& u) const {
    int bx = int(std::clamp<int64_t>(floordiv(u.x - blk_x0_, blk_size_), 0, blk_nx_ - 1));
    int by = int(std::clamp<int64_t>(floordiv(u.y - blk_y0_, blk_size_), 0, blk_ny_ - 1));
    return by * blk_nx_ + bx;
}

// 每轮开始时：blk_of_ 已经是按当前位置的方块号（移动 / 推出的并行循环里顺便算好）。只把换了方块的单位挪过去：
// 从旧方块里删掉、二分插进新方块（方块内保持 id 升序，和"从头稳定排序"完全相同）；换的单位超过 1/32 时整体重建
void FxWorld::assign_blocks() {
    using clk = std::chrono::steady_clock;
    clk::time_point t0 = g_par.profile ? clk::now() : clk::time_point{};
    const int n = int(units.size());
    const int T = nthreads();
    if (!blk_valid_ || int(bcur_.size()) != n) {
        blk_rebuild();
    } else {
        fxpar::compact(n, [&](int i) { return blk_of_[i] != bcur_[i]; }, T, bchanged_, part_);
        if (int64_t(bchanged_.size()) * 32 > n) {
            blk_rebuild();
        } else if (!bchanged_.empty()) {
            bool emptiness = false;   // 有方块变空或变成非空：颜色表要重排
            for (int i : bchanged_) {
                const int ob = bcur_[i], nb = blk_of_[i];
                int* s = bunits_.data() + boff_[ob];
                int* p = std::lower_bound(s, s + bcnt_[ob], i);
                std::copy(p + 1, s + bcnt_[ob], p);
                if (--bcnt_[ob] == 0) emptiness = true;
                if (bcnt_[nb] == bcap_[nb]) {   // 装不下：把这个方块挪到数组末尾，容量放大一些
                    const int cap = bcnt_[nb] + 4 + bcnt_[nb] / 4;
                    const int off = int(bunits_.size());
                    bunits_.resize(size_t(off) + cap);
                    std::copy(bunits_.begin() + boff_[nb], bunits_.begin() + boff_[nb] + bcnt_[nb], bunits_.begin() + off);
                    boff_[nb] = off;
                    bcap_[nb] = cap;
                    ++brelocated_;
                }
                s = bunits_.data() + boff_[nb];
                p = std::lower_bound(s, s + bcnt_[nb], i);
                std::copy_backward(p, s + bcnt_[nb], s + bcnt_[nb] + 1);
                *p = i;
                if (++bcnt_[nb] == 1) emptiness = true;
                bcur_[i] = nb;
            }
            ++blk_updates;
            blk_moves += (long long)bchanged_.size();
            if (int64_t(brelocated_) * 8 > blk_nx_ * blk_ny_) blk_rebuild();
            else if (emptiness) blk_colors();
        }
    }
    if (g_par.profile) prof[12] += std::chrono::duration<double, std::milli>(clk::now() - t0).count();
}

// 整体重建：稳定计数排序（两级并行，方块内 id 升序），每个方块多留 4 + 个数/4 个空位
void FxWorld::blk_rebuild() {
    const int n = int(units.size());
    const int nb = blk_nx_ * blk_ny_;
    const int T = nthreads();
    bcur_.resize(n);
    bcap_.resize(nb);
    sort_.run(
        n, nb, T, [&](int i) { return blk_of_[i]; }, bcur_.data(), [](int m) { return 4 + m / 4; }, boff_, &bcnt_,
        [&](int total) { bunits_.resize(total); }, [&](int pos, int i) { bunits_[pos] = i; },
        [&](int t, int nt) {
            int lo, hi;
            fxpar::chunk(nb, t, nt, lo, hi);
            for (int b = lo; b < hi; ++b) bcap_[b] = bcnt_[b] + 4 + bcnt_[b] / 4;
        });
    brelocated_ = 0;
    blk_valid_ = true;
    ++blk_rebuilds;
    blk_colors();
}

// 每种颜色的非空方块，按"方块里最小的 id"排：同色方块互不相交，先后顺序不影响结果，按内存顺序访问单位更快
void FxWorld::blk_colors() {
    const int nb = blk_nx_ * blk_ny_;
    for (auto& cb : color_blocks_) cb.clear();
    for (int b = 0; b < nb; ++b)
        if (bcnt_[b]) color_blocks_[((b % blk_nx_) & 1) | (((b / blk_nx_) & 1) << 1)].push_back(b);
    for (auto& cb : color_blocks_)
        std::sort(cb.begin(), cb.end(), [&](int x, int y) { return bunits_[boff_[x]] < bunits_[boff_[y]]; });
}
// 离锚点的程度：2 = 超过 lim（必须重新锚定），1 = 超过 lim/reanchor_div（触发更新时顺便重新锚定，
// 免得它们紧接着又触发一次），0 = 没事
char FxWorld::far_level(const FxHot& u) const {
    const q lim = (g_par.shared_margin - PAIR_MARGIN) / 2, lim_r = lim / g_par.reanchor_div;
    const q dx = u.x - u.ax, dy = u.y - u.ay, d2 = dx * dx + dy * dy;
    return d2 > lim * lim ? 2 : (d2 > lim_r * lim_r ? 1 : 0);
}

// 标出 far_，返回有没有必须重新锚定的单位
bool FxWorld::find_far() {
    const int n = int(units.size());
    far_.resize(n);
    int need = 0;
#pragma omp parallel for schedule(static) reduction(| : need) num_threads(g_par.threads) if (par_)
    for (int i = 0; i < n; ++i) {
        far_[i] = far_level(hot_[i]);
        need |= far_[i] == 2;
    }
    return need != 0;
}

void FxWorld::collide_pass(bool hard) {
    if (!g_par.colored) {   // 全局 (i, j) 顺序：串行
        const int n = int(units.size());
        for (int a = 0; a < n; ++a) {
            FxHot& ua = hot_[a];
            const int* p = pflat_.data() + poff_[a];
            for (int k = 0; k < pcnt_[a]; ++k) resolve(ua, hot_[p[k]], hard);
        }
        return;
    }
    assign_blocks();
    // 分块着色：颜色依次，同色方块并行，方块内按 (i, j)。同色方块互不相交，谁先谁后、哪个线程做都不影响结果
    auto do_block = [&](int blk) {
        const int* bu = bunits_.data() + boff_[blk];
        for (int p = 0, m = bcnt_[blk]; p < m; ++p) {
            const int a = bu[p];
            FxHot& ua = hot_[a];
            const int* pb = pflat_.data() + poff_[a];
            for (int j = 0; j < pcnt_[a]; ++j) resolve(ua, hot_[pb[j]], hard);
        }
    };
    for (int c = 0; c < 4; ++c) {
        const std::vector<int>& bl = color_blocks_[c];
        const int nb = int(bl.size());
#pragma omp parallel for schedule(dynamic, 2) num_threads(g_par.threads) if (par_)
        for (int k = 0; k < nb; ++k) do_block(bl[k]);
    }
}

// ---------- 每 loop 更新 ----------
void FxWorld::step() {
    ++loop;
    const int n = int(units.size());
    const int nt = std::max(1, g_par.threads);
    if (int(ctx_.size()) < nt) ctx_.resize(nt);
    const bool par = nt > 1 && g_opt.grid && n >= g_par.min_units;
    par_ = par;
    if (g_par.colored && !g_opt.grid) throw std::runtime_error("colored collision order needs the spatial grid (no --naive)");
    if (g_par.shared_margin < PAIR_MARGIN || g_par.shared_margin > BLOCK_MARGIN) throw std::runtime_error("shared margin out of range");
    using clk = std::chrono::steady_clock;
    clk::time_point t0 = g_par.profile ? clk::now() : clk::time_point{};
    auto lap = [&](int k) {   // 分阶段计时（--profile）
        if (!g_par.profile) return;
        clk::time_point t1 = clk::now();
        prof[k] += std::chrono::duration<double, std::milli>(t1 - t0).count();
        t0 = t1;
    };
    if (g_opt.grid) {   // 看路只关心本 loop 开始时静止的单位（按 id 升序，并行的稳定筛选）
        fxpar::compact(n, [&](int i) { return !units[i].moving(); }, nthreads(), scratch_, part_);
        build_grid(static_grid_, scratch_.data(), int(scratch_.size()), PAIR_MARGIN);
    }
    lap(0);
    // 碰撞阶段的热数据：移动阶段每个单位推进完就抄进 hot_（单位的数据正在缓存里）；
    // 分块着色时顺便算好第 0 轮的方块号
    colored_ = g_par.colored && g_opt.grid;
    if (colored_) {
        blk_geom();
        blk_of_.resize(n);
    }
    hot_.resize(n);
    new_static_.clear();
    if (par) {
        advance_parallel();
    } else {
        Ctx& c = ctx_[0];
        c.extra = &new_static_;
        c.rec = nullptr;
        c.arrived = &new_static_;
        for (int i = 0; i < n; ++i) {
            FxUnit& u = units[i];
            reset_unit(u);
            if (u.moving()) advance(u, c);
            hot_in(i);
            if (colored_) blk_of_[i] = block_of(hot_[i]);
        }
    }
    if (g_par.profile) {
        for (Ctx& c : ctx_) {
            prof[15] += c.t_plan;
            prof[16] += c.t_look;
            pstat[0] += double(c.n_plan);
            pstat[1] += double(c.n_astar);
            pstat[2] += double(c.n_reuse);
            pstat[3] += double(c.n_pops);
            pstat[4] += double(c.n_look);
            c.t_plan = c.t_look = 0;
            c.n_plan = c.n_astar = c.n_reuse = c.n_pops = c.n_look = 0;
        }
    }
    lap(1);
    if (!g_opt.across_loops) pairs_valid_ = false;
    // 下一轮开头"哪些单位离锚点太远"在本轮推出的同一遍里顺便标出（推出之后到下一轮开头位置不再变，结果相同）。
    // 有单位必须重新锚定时，把超过 lim/reanchor_div 的也一起重新锚定（局部更新），或者整张重建
    far_.resize(n);
    arr_cand_.resize(n);
    int need_next = -1;   // −1 = 还没算
    int any_arrive = 0;
    const int iters = RELAX_ITERS + HARD_ITERS;
    for (int k = 0; k < iters; ++k) {
        bool hard = k >= RELAX_ITERS;
        if (!g_opt.grid) {
            for (int i = 0; i < n; ++i)
                for (int j = i + 1; j < n; ++j) resolve(hot_[i], hot_[j], hard);
        } else {
            if (!g_opt.share_pairs) {
                full_pairs(PAIR_MARGIN);
            } else if (!pairs_valid_) {
                full_pairs(g_par.shared_margin);
                pairs_valid_ = true;
            } else if (need_next >= 0 ? need_next != 0 : find_far()) {
                fxpar::compact(n, [&](int i) { return far_[i] != 0; }, nthreads(), far_list_, part_);
                // 走远的单位太多就直接整张重建；否则先算受影响的单位有多少，不划算再整张重建
                if (!g_par.local_pairs || int64_t(far_list_.size()) * 4 > n || !local_pairs(g_par.shared_margin, far_list_))
                    full_pairs(g_par.shared_margin);
            }
            lap(2);
            collide_pass(hard);
        }
        lap(3);
        // 推出（只动自己：逐位不变）。推出之后到下一轮分块之前位置不再变，顺便算好下一轮的方块号；
        // 最后一轮之后把位置和标志抄回 FxUnit，顺便挑出到达链的候选（只看单位自己，见 arrival_candidate）
        const bool last = k == iters - 1;
        const bool pre_blk = colored_ && !last;
        int nd = 0, na = 0;
        auto body = [&](int i, int& nd_, int& na_) {
            FxHot& h = hot_[i];
            static_memo(h);
            far_[i] = far_level(h);
            nd_ |= far_[i] == 2;
            if (pre_blk) blk_of_[i] = block_of(h);
            if (last) {
                hot_out(i);
                na_ |= (arr_cand_[i] = arrival_candidate(units[i]));
            }
        };
#pragma omp parallel for schedule(dynamic, 128) reduction(| : nd, na) num_threads(nt) if (par)
        for (int i = 0; i < n; ++i) body(i, nd, na);
        need_next = nd;
        any_arrive = na;
        lap(4);
    }
    if (!g_opt.share_pairs) pairs_valid_ = false;
    build_owner_grids();   // 到达判定用的全体网格在 arrival_chain 里按需建
    lap(5);
    if (any_arrive) arrival_chain();   // 前面的单位到达会影响后面的（链式），见 arrival_chain
    lap(6);
    rules();
    lap(7);
}
// 推测执行：每个移动单位独立推进（看路不考虑本 loop 刚到达的单位），记下看路的每次迭代；
// 然后按 id 顺序检查：如果某个 id 更小、本 loop 刚到达的单位会挡住它（会改变某次迭代的结果），
// 恢复原状、带上这些到达者串行重算 —— 和串行版的 new_static_ 完全相同，所以结果逐位相同。
// 检查本身也并行：在"它前面都不用重算"的假设下，比它 id 小的到达者就是推测结果里的那些，每个单位可以独立判断；
// 第一个需要重算的单位之前假设都成立，从它开始按原来的方式串行。没人需要重算（几乎总是这样）就不用串行走一遍
void FxWorld::advance_parallel() {
    const int n = int(units.size());
    const int T = g_par.threads;
    save_.resize(n);
    la_rec_.resize(n);
    was_moving_.resize(n);
    arr_flag_.resize(n);
#pragma omp parallel for schedule(dynamic, 32) num_threads(T)
    for (int i = 0; i < n; ++i) {
        FxUnit& u = units[i];
        reset_unit(u);
        was_moving_[i] = u.moving();
        arr_flag_[i] = 0;
        if (!u.moving()) {
            hot_in(i);
            if (colored_) blk_of_[i] = block_of(hot_[i]);
            continue;
        }
        Save& s = save_[i];
        s.path.assign(u.path.begin(), u.path.end());
        s.corridor = u.corridor;
        s.has_ckey = u.has_ckey;
        s.ckey_goal = u.ckey_goal;
        s.ckey_r = u.ckey_r;
        s.ckey_ver = u.ckey_ver;
        s.goal = u.goal;
        s.since_plan = u.since_plan;
        s.detour_side = u.detour_side;
        s.blocked = u.blocked;
        s.x = u.x;
        s.y = u.y;
        s.state = u.state;
        s.base_state = u.base_state;
        s.home = u.home;
        s.leash = u.leash;
        s.unpushed = u.unpushed;
        la_rec_[i].clear();
        Ctx& c = ctx();
        c.extra = nullptr;
        c.rec = &la_rec_[i];
        c.arrived = nullptr;
        advance(u, c);
        arr_flag_[i] = u.arrived_now;
        hot_in(i);
        if (colored_) blk_of_[i] = block_of(hot_[i]);
    }
    using clk = std::chrono::steady_clock;
    clk::time_point t0 = g_par.profile ? clk::now() : clk::time_point{};
    std::vector<int>& arr = new_static_;   // 已确定的、id 更小的本 loop 到达者（升序）
    fxpar::compact(n, [&](int i) { return arr_flag_[i] != 0; }, T, spec_arr_, part_);
    int first_need = n;
    if (!spec_arr_.empty()) {
        const int lo = spec_arr_[0] + 1;   // 第一个到达者之前没有更早的到达者，不用查
        std::vector<int> local(size_t(T), n);
#pragma omp parallel num_threads(T)
        {
            int mine = n;
#pragma omp for schedule(dynamic, 64)
            for (int i = lo; i < n; ++i) {
                if (!was_moving_[i] || la_rec_[i].empty() || i > mine) continue;
                const int cnt = int(std::lower_bound(spec_arr_.begin(), spec_arr_.end(), i) - spec_arr_.begin());
                if (needs_repair(units[i], spec_arr_.data(), cnt)) mine = std::min(mine, i);
            }
            local[fxpar::tid()] = mine;
        }
        for (int v : local) first_need = std::min(first_need, v);
    }
    // first_need 之前：推测的到达都已确定
    arr.clear();
    for (int a : spec_arr_) {
        if (a >= first_need) break;
        arr.push_back(a);
    }
    Ctx& c0 = ctx_[0];
    for (int i = first_need; i < n; ++i) {
        if (!was_moving_[i]) continue;
        FxUnit& u = units[i];
        if (!arr.empty() && !la_rec_[i].empty() && needs_repair(u, arr.data(), int(arr.size()))) {
            const Save& s = save_[i];
            u.path.assign(s.path.begin(), s.path.end());
            u.corridor = s.corridor;
            u.has_ckey = s.has_ckey;
            u.ckey_goal = s.ckey_goal;
            u.ckey_r = s.ckey_r;
            u.ckey_ver = s.ckey_ver;
            u.goal = s.goal;
            u.since_plan = s.since_plan;
            u.detour_side = s.detour_side;
            u.blocked = s.blocked;
            u.x = s.x;
            u.y = s.y;
            u.state = s.state;
            u.base_state = s.base_state;
            u.home = s.home;
            u.leash = s.leash;
            u.unpushed = s.unpushed;
            u.dx = u.dy = 0;
            u.arrived_now = false;
            ++repairs;
            c0.extra = &arr;
            c0.rec = nullptr;
            c0.arrived = nullptr;
            advance(u, c0);
            hot_in(i);
            if (colored_) blk_of_[i] = block_of(hot_[i]);
        }
        if (u.arrived_now) arr.push_back(i);
    }
    if (g_par.profile) prof[13] += std::chrono::duration<double, std::milli>(clk::now() - t0).count();
}

// 推测时记下的看路迭代里，有没有哪一次会被 arrived[0..cnt) 中的某个单位改变结果（成为更近的挡路者；并列时保守地算改变）
bool FxWorld::needs_repair(const FxUnit& u, const int* arrived, int cnt) const {
    for (int k = 0; k < cnt; ++k) {
        const FxUnit& o = units[arrived[k]];
        if (!blocks(u, o)) continue;
        q wx = o.x - u.px, wy = o.y - u.py;   // 看路时 u 在 (px, py)
        for (const LaIter& it : la_rec_[u.id]) {
            int64_t t = wx * it.ux + wy * it.uy;
            if (t <= 0 || t > (it.reach + o.r) * ONE) continue;
            int64_t lat = wx * -it.uy + wy * it.ux;
            if (qabs(lat) < (u.r + o.r) * ONE && t <= it.best_t) return true;
        }
    }
    return false;
}

void FxWorld::advance(FxUnit& u, Ctx& c) {
    using clk = std::chrono::steady_clock;
    const bool prof_on = g_par.profile;
    if (u.path.empty() || u.since_plan >= REPLAN_EVERY) {
        clk::time_point tp = prof_on ? clk::now() : clk::time_point{};
        ++c.n_plan;
        std::optional<std::vector<FPt>> p;
        if (terrain_) {
            const FxTerrain& t = *terrain_;
            if (cfg::CORRIDOR_REUSE && !u.path.empty() && u.corridor && u.has_ckey && u.ckey_goal == u.goal &&
                u.ckey_r == u.r && u.ckey_ver == t.version())
                p = t.repath(*u.corridor, {u.x, u.y});
            if (p) ++c.n_reuse;
            if (!p) {
                ++c.n_astar;
                auto pc = t.path_corridor({u.x, u.y}, u.goal, u.r);
                c.n_pops += FxTerrain::take_astar_pops();
                p = std::move(pc.first);
                u.corridor = std::move(pc.second);
                if (p && !p->empty()) {
                    u.has_ckey = true;
                    u.ckey_goal = p->back();
                    u.ckey_r = u.r;
                    u.ckey_ver = t.version();
                }
            }
        } else {
            p = pf_.path({u.x, u.y}, u.goal, u.r);
            u.corridor = nullptr;
        }
        if (prof_on) c.t_plan += std::chrono::duration<double, std::milli>(clk::now() - tp).count();
        if (!p || p->empty()) {
            arrive(u, c);
            return;
        }
        u.goal = p->back();
        u.path = std::move(*p);
        u.since_plan = 0;
    }
    u.since_plan += 1;
    clk::time_point tl = prof_on ? clk::now() : clk::time_point{};
    bool has_detour = false;
    FPt detour;
    if (u.detour_side == 0) {
        struct Opt2 { q len; int side; FPt c; };
        Opt2 opts[2];
        int no = 0;
        for (int s : {1, -1}) {
            FPt cc;
            if (!look_ahead(u, s, cc, c)) break;
            FPt g = u.path[0];
            opts[no++] = {dist(u.x, u.y, cc.x, cc.y) + dist(cc.x, cc.y, g.x, g.y), s, cc};
        }
        if (no == 0) {
            u.detour_side = 0;
        } else {
            const Opt2* best = &opts[0];
            for (int k = 0; k < no; ++k)
                if (opts[k].len < best->len) best = &opts[k];
            detour = best->c;
            has_detour = true;
            u.detour_side = best->side;
        }
    } else {
        u.blocked = (10 * u.moved < 3 * u.v) ? u.blocked + 1 : 0;   // moved < 0.3·v
        if (DETOUR_FLIP && u.blocked >= DETOUR_FLIP) {
            u.detour_side = -u.detour_side;
            u.blocked = 0;
        }
        has_detour = look_ahead(u, u.detour_side, detour, c);
        if (!has_detour) u.detour_side = 0;
    }
    if (prof_on) c.t_look += std::chrono::duration<double, std::milli>(clk::now() - tl).count();
    if (has_detour) {
        q dx = detour.x - u.x, dy = detour.y - u.y;
        q dl = len(dx, dy);
        if (dl > 0) {
            q m = qmin(u.v, dl);
            u.dx = rdiv(dx * m, dl);
            u.dy = rdiv(dy * m, dl);
            u.x += u.dx;
            u.y += u.dy;
        }
        return;
    }
    q budget = u.v, x = u.x, y = u.y;
    while (budget > 0 && !u.path.empty()) {
        FPt w = u.path[0];
        q d = dist(x, y, w.x, w.y);
        if (d <= budget) {
            x = w.x;
            y = w.y;
            budget -= d;
            u.path.erase(u.path.begin());
        } else {
            x += rdiv((w.x - x) * budget, d);
            y += rdiv((w.y - y) * budget, d);
            budget = 0;
        }
    }
    u.dx = x - u.x;
    u.dy = y - u.y;
    u.x = x;
    u.y = y;
    if (u.path.empty()) arrive(u, c);
}

bool FxWorld::blocks(const FxUnit& u, const FxUnit& o) const {
    if (&o == &u || o.moving()) return false;
    if (o.owner != u.owner) return true;
    return o.state == State::Hold && u.pp <= o.pp;
}

bool FxWorld::look_ahead(const FxUnit& u, int side, FPt& out, Ctx& c) {
    ++c.n_look;
    q tx = u.path[0].x, ty = u.path[0].y;
    bool has = false;
    FPt cand;
    std::vector<int>& nearby = c.nearby;
    if (g_opt.grid) {
        static_grid_.query(u.x, u.y, LOOKAHEAD + u.r + 2 * maxr_ + PAIR_MARGIN, nearby);
        if (c.extra && !c.extra->empty()) {
            nearby.insert(nearby.end(), c.extra->begin(), c.extra->end());
            std::sort(nearby.begin(), nearby.end());
        }
    } else {
        nearby.resize(units.size());
        for (size_t i = 0; i < units.size(); ++i) nearby[i] = int(i);
    }
    for (int it = 0; it < LOOKAHEAD_ITERS; ++it) {
        q dx = tx - u.x, dy = ty - u.y;
        q L = len(dx, dy);
        if (L == 0) break;
        q ux = qdiv(dx, L), uy = qdiv(dy, L);   // Q12 单位向量
        q reach = qmin(L, LOOKAHEAD);
        const FxUnit* hit = nullptr;
        int64_t best_t = BIG;
        for (int oi : nearby) {
            const FxUnit& o = units[oi];
            if (!blocks(u, o)) continue;
            q wx = o.x - u.x, wy = o.y - u.y;
            int64_t t = wx * ux + wy * uy;   // Q24，不先舍入
            if (t <= 0 || t > (reach + o.r) * ONE) continue;
            int64_t lat = wx * -uy + wy * ux;
            if (qabs(lat) < (u.r + o.r) * ONE && t < best_t) {
                hit = &o;
                best_t = t;
            }
        }
        if (c.rec) c.rec->push_back({ux, uy, reach, best_t});
        if (!hit) break;
        q nx = -uy * side, ny = ux * side;
        q gap = u.r + hit->r + DETOUR_GAP;
        tx = hit->x + mul(nx, gap);
        ty = hit->y + mul(ny, gap);
        cand = {tx, ty};
        has = true;
    }
    if (has) out = cand;
    return has;
}

void FxWorld::arrive(FxUnit& u, Ctx& c) {
    u.arrived_now = true;
    if (c.arrived) c.arrived->push_back(u.id);
    if (u.state == State::Return) {
        u.state = u.base_state;
    } else {
        u.state = u.base_state = State::Idle;
        u.home = {u.x, u.y};
        u.leash = ARRIVED_RETURN;
    }
    u.path.clear();
    u.unpushed = 0;
}

// ---------- 碰撞（只读写 a、b 两个单位）----------
// 碰撞函数都在 FxHot 上算：int32 字段一律先扩成 q（int64）再参与运算，写回时 n32，所以和 int64 存的结果逐位相同
void FxWorld::resolve(FxHot& a, FxHot& b, bool hard_only) {
    q dx = q(a.x) - b.x, dy = q(a.y) - b.y;
    q R = q(a.r) + b.r;
    int64_t d2 = dx * dx + dy * dy;
    if (d2 >= R * R) return;
    q d = q(isqrt_round(uint64_t(d2)));
    bool am = a.moving(), bm = b.moving();
    if (hard_only) {
        if (am == bm) return;
        FxHot& mover = am ? a : b;
        FxHot& other = am ? b : a;
        bool ally = mover.owner == other.owner;
        if (ally && ((other.is(State::Idle) && other.budget > 0) || (other.is(State::Hold) && mover.pp > other.pp))) return;
        push_out(mover, other, R - slop(mover));
        return;
    }
    if (am && bm) {
        R -= MOVER_SLOP;
        if (d >= R) return;
        const q adx = a.dx, ady = a.dy, bdx = b.dx, bdy = b.dy;
        q la = len(adx, ady), lb = len(bdx, bdy);
        int64_t dot = adx * bdx + ady * bdy;   // Q24
        if (la > 0 && lb > 0 && 5 * dot >= 2 * la * lb) {   // 夹角余弦 ≥ 0.4
            q hx = qdiv(adx, la) + qdiv(bdx, lb), hy = qdiv(ady, la) + qdiv(bdy, lb);
            q hl = len(hx, hy);
            q f = (d > 0 && hl > 0) ? rdiv((dx * hx + dy * hy) * ONE, d * hl) : 0;   // 余弦，Q12
            if (f > 0) a.pressed = true;
            else if (f < 0) b.pressed = true;
            push(a, b, dx, dy, d, R, HALF - rdiv(f, 4));   // 0.5 − 0.5·f·SAME_DIR_REAR(0.5)
            return;
        }
        int64_t pa = q(a.v) * a.v, pb = q(b.v) * b.v;   // Q24
        q wa = rdiv(pa * ONE, pa + pb);
        q rvx = adx - bdx, rvy = ady - bdy;
        q rl = len(rvx, rvy);
        if (rl > 0) {
            q nx = qdiv(-rvy, rl), ny = qdiv(rvx, rl);
            q lat = rdiv(dx * nx + dy * ny, ONE);
            if (lat < 0) {
                nx = -nx;
                ny = -ny;
                lat = -lat;
            }
            q need = qmin(R - lat, R - d);
            a.x = n32(a.x + rdiv(nx * need * wa, ONE * ONE));
            a.y = n32(a.y + rdiv(ny * need * wa, ONE * ONE));
            b.x = n32(b.x - rdiv(nx * need * (ONE - wa), ONE * ONE));
            b.y = n32(b.y - rdiv(ny * need * (ONE - wa), ONE * ONE));
            return;
        }
        push(a, b, dx, dy, d, R, wa);
        return;
    }
    if (!am && !bm) {
        if (a.is(State::Hold) && b.is(State::Hold)) return;
        q wa = a.is(State::Hold) ? 0 : (b.is(State::Hold) ? ONE : HALF);
        push(a, b, dx, dy, d, R, wa);
        return;
    }
    FxHot& mover = am ? a : b;
    FxHot& other = am ? b : a;
    bool ally = mover.owner == other.owner;
    bool other_yields = ally && (other.is(State::Idle) || (other.is(State::Hold) && mover.pp > other.pp));
    if (!other_yields) {
        if (!ally && other.is(State::Idle)) mover.eblock = true;
        push_out(mover, other, R - slop(mover));
        return;
    }
    q ov = R - d;
    q give = qmin(ov, q(other.budget));
    other.budget = n32(other.budget - give);
    q w_other = ov > 0 ? qdiv(give, ov) : ONE;
    push(a, b, dx, dy, d, R, am ? (ONE - w_other) : w_other);
}

q FxWorld::slop(const FxHot& m) { return HOLD_SLOP + (m.pressed ? PRESS_SLOP : 0); }

void FxWorld::push_out(FxHot& mover, const FxHot& other, q R) {
    q wx = q(mover.x) - other.x, wy = q(mover.y) - other.y;
    if (wx * wx + wy * wy >= R * R) return;
    q sx = q(mover.px) - other.x, sy = q(mover.py) - other.y;
    q sl = len(sx, sy);
    if (sl == 0) {
        sx = wx;
        sy = wy;
        sl = len(sx, sy);
        if (sl == 0) {
            sx = ONE;
            sy = 0;
            sl = ONE;
        }
    }
    q nx = qdiv(sx, sl), ny = qdiv(sy, sl);
    q wn = rdiv(wx * nx + wy * ny, ONE);
    int64_t disc = wn * wn - (wx * wx + wy * wy) + R * R;   // Q24
    if (disc <= 0) return;
    q t = -wn + q(isqrt_round(uint64_t(disc)));
    if (t > 0) {
        mover.x = n32(mover.x + rdiv(nx * t, ONE));
        mover.y = n32(mover.y + rdiv(ny * t, ONE));
    }
}

void FxWorld::push(FxHot& a, FxHot& b, q dx, q dy, q d, q R, q wa) {
    q nx, ny;
    if (d == 0) {
        nx = ONE;
        ny = 0;
    } else {
        nx = qdiv(dx, d);
        ny = qdiv(dy, d);
    }
    q ov = R - d;
    if (wa > 0) {
        a.x = n32(a.x + rdiv(nx * ov * wa, ONE * ONE));
        a.y = n32(a.y + rdiv(ny * ov * wa, ONE * ONE));
        if (!a.moving()) a.pushed = true;
    }
    if (wa < ONE) {
        b.x = n32(b.x - rdiv(nx * ov * (ONE - wa), ONE * ONE));
        b.y = n32(b.y - rdiv(ny * ov * (ONE - wa), ONE * ONE));
        if (!b.moving()) b.pushed = true;
    }
}

void FxWorld::static_memo(FxHot& h) {
    if (g_opt.static_memo && h.has_s && h.x == h.sx && h.y == h.sy) return;
    q x = h.x, y = h.y;
    const q x0 = x, y0 = y;
    static_(x, y, h.r);
    h.x = n32(x);
    h.y = n32(y);
    if (x == x0 && y == y0) {
        h.has_s = true;
        h.sx = h.x;
        h.sy = h.y;
    }
}

// 地形 / 矩形 / 边界推出（只看这一个单位：位置 (x, y)、半径 rad）
void FxWorld::static_(q& x, q& y, q rad) {
    if (terrain_) {
        terrain_->push_out(x, y, rad, WALL_SLOP, g_opt.wall_cache);
        x = qmin(qmax(x, bounds_.x0 + rad), bounds_.x1 - rad);
        y = qmin(qmax(y, bounds_.y0 + rad), bounds_.y1 - rad);
        return;
    }
    q r = rad - RECT_SLOP;
    for (const FRect& rc : rects_) {
        q cx = qmin(qmax(x, rc.x0), rc.x1), cy = qmin(qmax(y, rc.y0), rc.y1);
        q ddx = x - cx, ddy = y - cy;
        q dd = len(ddx, ddy);
        if (dd >= r) continue;
        if (dd > 0) {
            x += rdiv(ddx * (r - dd), dd);
            y += rdiv(ddy * (r - dd), dd);
        } else {
            const q keys[4] = {x - rc.x0, rc.x1 - x, y - rc.y0, rc.y1 - y};
            int bi = 0;
            for (int i = 1; i < 4; ++i)
                if (keys[i] < keys[bi]) bi = i;
            if (bi == 0) x = rc.x0 - r;
            else if (bi == 1) x = rc.x1 + r;
            else if (bi == 2) y = rc.y0 - r;
            else y = rc.y1 + r;
        }
    }
    x = qmin(qmax(x, bounds_.x0 + rad), bounds_.x1 - rad);
    y = qmin(qmax(y, bounds_.y0 + rad), bounds_.y1 - rad);
}
// ---------- 到达 / 放弃 / 回位 / 锁定 ----------
// 到达链的候选：正在汇聚移动、离目标不超过 1.2·r·√N + r 的单位。这些条件只取决于单位自己的位置和状态，
// 而链里只有处理到 u 时才会改 u 的状态，所以候选集合和串行逐个判断完全相同（在最后一轮推出的并行循环里顺便算）
char FxWorld::arrival_candidate(const FxUnit& u) const {
    if (u.state != State::Move || !u.converge) return 0;
    const q lim = rdiv(6 * u.r * cmd_sqrtn_.at(u.cmd), 5 * ONE) + u.r;   // 1.2·r·√N + r
    return dist(u.x, u.y, u.goal.x, u.goal.y) <= lim ? 1 : 0;
}

// 链式到达：按 id 顺序，候选 u 身边有同一指令、不在移动的单位就到达（变成静止，可能让后面的候选也到达）。
// 链里状态只会从"移动"变成"静止"，所以本 loop 开始时就不在移动的邻居到链里处理 u 时仍然不在移动：
// 先并行地标出"一开始就有这种邻居"的候选（它们一定到达），串行链里它们不用再查邻居；其余的照原样查
void FxWorld::arrival_chain() {
    const int n = int(units.size());
    const int T = nthreads();
    if (g_opt.grid) {
        using clk = std::chrono::steady_clock;
        clk::time_point t0 = g_par.profile ? clk::now() : clk::time_point{};
        scratch_.resize(n);
#pragma omp parallel for schedule(static) num_threads(T) if (T > 1)
        for (int i = 0; i < n; ++i) scratch_[i] = i;
        build_grid(grid_, scratch_.data(), n, PAIR_MARGIN);
        if (g_par.profile) prof[14] += std::chrono::duration<double, std::milli>(clk::now() - t0).count();
    }
    auto neighbours = [&](const FxUnit& u, std::vector<int>& nb) {
        if (g_opt.grid) {
            grid_.query(u.x, u.y, u.r + maxr_ + ARRIVE_GAP, nb);
        } else {
            nb.resize(units.size());
            for (size_t k = 0; k < units.size(); ++k) nb[k] = int(k);
        }
    };
    auto touches = [&](const FxUnit& u, const FxUnit& o) {
        return &o != &u && o.cmd == u.cmd && o.state != State::Move && dist(u.x, u.y, o.x, o.y) <= u.r + o.r + ARRIVE_GAP;
    };
    // 1. 并行（只读）：一开始就有静止邻居的候选，arr_cand_ 标成 2
#pragma omp parallel for schedule(dynamic, 64) num_threads(T) if (T > 1)
    for (int i = 0; i < n; ++i) {
        if (!arr_cand_[i]) continue;
        const FxUnit& u = units[i];
        std::vector<int>& nb = ctx().q2;
        neighbours(u, nb);
        for (int oi : nb)
            if (touches(u, units[oi])) {
                arr_cand_[i] = 2;
                break;
            }
    }
    // 2. 串行链
    std::vector<int>& nb = ctx_[0].q2;
    for (int i = 0; i < n; ++i) {
        if (!arr_cand_[i]) continue;
        FxUnit& u = units[i];
        bool arrive = arr_cand_[i] == 2;
        if (!arrive) {
            neighbours(u, nb);
            for (int oi : nb)
                if (touches(u, units[oi])) {
                    arrive = true;
                    break;
                }
        }
        if (arrive) {
            u.state = u.base_state = State::Idle;
            u.home = {u.x, u.y};
            u.path.clear();
            u.leash = ARRIVED_RETURN;
        }
    }
}

// 放弃、归位、锁定：放弃和归位只看单位自己；锁定选目标只读别的单位的位置、半径、阵营（这一步里没人改），
// 只有"没武器"的单位被锁定时才会改别的单位（躲开）。所以世界里没有没武器的单位时三步可以合成一个循环、
// 每个单位独立并行（对每个单位仍是放弃 → 归位 → 锁定的顺序）；否则锁定按 id 串行（躲开的链式影响要保持顺序）
void FxWorld::rules() {
    const int n = int(units.size());
    if (par_ && !any_unarmed_) {
#pragma omp parallel for schedule(dynamic, 128) num_threads(g_par.threads)
        for (int i = 0; i < n; ++i) {
            FxUnit& u = units[i];
            progress_one(u);
            return_home_one(u);
            acquire_one(u, ctx());
        }
        return;
    }
#pragma omp parallel for schedule(dynamic, 256) num_threads(g_par.threads) if (par_)
    for (int i = 0; i < n; ++i) {
        progress_one(units[i]);
        return_home_one(units[i]);
    }
    for (int i = 0; i < n; ++i) acquire_one(units[i], ctx_[0]);
}

void FxWorld::progress_one(FxUnit& u) {
    if (!u.moving()) {
        u.ewait = u.ewait_gap = 0;
        return;
    }
    if (u.eblock) {
        u.ewait += 1;
        u.ewait_gap = 0;
    } else {
        u.ewait_gap += 1;
        if (u.ewait_gap > ENEMY_WAIT_GAP) u.ewait = 0;
    }
    q dg = dist(u.x, u.y, u.goal.x, u.goal.y);
    if (dg < u.best - PROGRESS_EPS) {
        u.best = dg;
        u.stuck = 0;
    } else {
        u.stuck += 1;
        if (u.stuck >= GIVE_UP_LOOPS || (ENEMY_WAIT && u.ewait >= ENEMY_WAIT)) {
            bool returning = u.state == State::Return;
            u.state = returning ? u.base_state : State::Idle;
            if (!returning) u.base_state = State::Idle;
            u.home = {u.x, u.y};
            u.path.clear();
        }
    }
}
void FxWorld::acquire_one(FxUnit& o, Ctx& c) {
    o.still = !o.moving() ? o.still + 1 : 0;
    FxUnit* t = o.target;
    if (t && (o.still == 0 || t->owner == o.owner || dist(o.x, o.y, t->x, t->y) - o.r - t->r > KEEP_RANGE)) {
        o.target = nullptr;
        o.acq = 0;
        if (t->flee_src == &o) t->flee_src = nullptr;
        t = nullptr;
    }
    if (o.still == 0) {
        o.acq = 0;
        return;
    }
    if (!t) {
        o.acq += 1;
        if (o.acq < FLEE_DELAY) return;
        FxUnit* best = nullptr;
        q bd = ACQUIRE_RANGE;
        std::vector<int>& cands = c.q2;
        if (g_opt.grid) {
            cands.clear();
            for (auto& [ow, g] : owner_grid_) {
                if (ow == o.owner) continue;
                g.query(o.x, o.y, ACQUIRE_RANGE + o.r + maxr_, c.q3);
                cands.insert(cands.end(), c.q3.begin(), c.q3.end());
            }
            if (owner_grid_.size() > 2) std::sort(cands.begin(), cands.end());
        } else {
            cands.resize(units.size());
            for (size_t i = 0; i < units.size(); ++i) cands[i] = int(i);
        }
        for (int ui : cands) {
            FxUnit& u = units[ui];
            if (u.owner != o.owner) {
                q d = dist(o.x, o.y, u.x, u.y) - o.r - u.r;
                if (d <= bd) {
                    best = &u;
                    bd = d;
                }
            }
        }
        o.target = t = best;
        if (!t) return;
    }
    if (t->unarmed && t->state == State::Idle) {   // 先查常量 unarmed：合并的并行循环里不读别的单位正在变的状态
        q fxv, fyv;
        if (t->flee_src == &o && t->has_flee_dir) {
            fxv = t->fdx;
            fyv = t->fdy;
        } else {
            q ex = t->x - o.x, ey = t->y - o.y;
            q fl = len(ex, ey);
            if (fl > 0) {
                fxv = qdiv(ex, fl);
                fyv = qdiv(ey, fl);
            } else {
                fxv = ONE;
                fyv = 0;
            }
        }
        t->goal = {t->x + mul(fxv, FLEE_DIST), t->y + mul(fyv, FLEE_DIST)};
        t->state = State::Move;
        t->base_state = State::Idle;
        t->path.clear();
        t->since_plan = 0;
        t->converge = false;
        t->best = BIG;
        t->stuck = 0;
        t->detour_side = 0;
        t->flee_src = &o;
        t->has_flee_dir = true;
        t->fdx = fxv;
        t->fdy = fyv;
    }
}

void FxWorld::return_home_one(FxUnit& u) {
    if (u.state != State::Idle && u.state != State::Hold) return;
    if (u.pushed) {
        u.unpushed = 0;
        return;
    }
    u.unpushed += 1;
    if (u.unpushed < RETURN_DELAY) return;
    if (u.leash && dist(u.x, u.y, u.home.x, u.home.y) > RETURN_DIST) {
        u.state = State::Return;
        u.goal = u.home;
        u.path.clear();
        u.best = BIG;
        u.stuck = 0;
    } else {
        u.home = {u.x, u.y};
    }
}
// FxUnit / FxHot 布局（只影响速度）：分组见 fxworld.hpp
#include <cstddef>
#if defined(_MSC_VER)
#pragma warning(push)
#pragma warning(disable : 4996)
#elif defined(__GNUC__)
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Winvalid-offsetof"   // FxUnit 不是标准布局，offsetof 是"有条件支持"；GCC / Clang / MSVC 都支持
#endif
static_assert(offsetof(FxUnit, owner) == 64 && offsetof(FxUnit, stuck) == 128 && offsetof(FxUnit, fdx) == 192 &&
                  offsetof(FxUnit, ckey_goal) == 256,
              "FxUnit field groups must stay in their cache lines");
static_assert(offsetof(FxHot, ax) == 44 && sizeof(FxUnit) == 320, "FxHot / FxUnit sizes");
#if defined(_MSC_VER)
#pragma warning(pop)
#elif defined(__GNUC__)
#pragma GCC diagnostic pop
#endif