// sc2_pathing/sim/world.py 的逐行移植（第一阶段：平地）。为了逐位一致：
//   - 浮点表达式的运算顺序和 Python 完全相同（a * b * c = (a * b) * c，a += b * c 先算右边）
//   - Python 的 min(a, b) 在 b < a 时返回 b，否则返回 a；max(a, b) 在 b > a 时返回 b：用 pymin / pymax 照搬
//   - min(..., key=...) 并列时取第一个
//   - 遍历顺序都按 id
#include "world.hpp"

#include <algorithm>
#include <cmath>

#include "pyfloat.hpp"

using namespace cfg;

Opt g_opt;

namespace {
inline double pymin(double a, double b) { return b < a ? b : a; }
inline double pymax(double a, double b) { return b > a ? b : a; }
inline double dist(double ax, double ay, double bx, double by) {
    return std::sqrt((ax - bx) * (ax - bx) + (ay - by) * (ay - by));
}
}  // namespace

World::World(std::vector<Unit> us, std::vector<Rect> rects, Rect bounds, std::shared_ptr<Terrain> terrain)
    : units(std::move(us)), rects_(std::move(rects)), bounds_(bounds), terrain_(std::move(terrain)), pf_(rects_, bounds_) {
    std::sort(units.begin(), units.end(), [](const Unit& a, const Unit& b) { return a.id < b.id; });
    if (terrain_ && !rects_.empty()) terrain_->set_rects(rects_);   // 和 Python 一样：水晶塔盖进导航网格
    for (Unit& u : units) {
        u.best = py::inf;
        u.px = u.x;
        u.py = u.y;
        u.home = {u.x, u.y};
        maxr_ = std::max(maxr_, u.r);
    }
}

Unit& World::add_unit(double r, double speed, int owner, double x, double y) {
    int uid = units.empty() ? 0 : units.back().id + 1;
    if (terrain_) {   // Python：terrain.walkable_point
        const NavMesh& m = terrain_->mesh();
        if (m.locate(x, y) == -1) {
            std::optional<Pt> p = m.nearest_walkable(x, y);
            if (p) {
                x = p->x;
                y = p->y;
            }
        }
    }
    Unit u;
    u.id = uid;
    u.tag = "u" + std::to_string(uid);
    u.r = r;
    u.v = speed / LOOPS_PER_GAME_SECOND;
    u.owner = owner;
    u.x = x;
    u.y = y;
    u.best = py::inf;
    u.px = x;
    u.py = y;
    u.home = {x, y};
    units.push_back(u);
    maxr_ = std::max(maxr_, r);
    static_(units.back());
    pairs_valid_ = false;
    return units.back();
}

// ---------- 空间网格 ----------
void World::build_grid(SpatialGrid& g, const std::vector<int>& ids, double margin) {
    g.build(ids, [&](int i) { return std::make_pair(units[i].x, units[i].y); }, 2.0 * maxr_ + margin,
            bounds_.x0 - 2.0, bounds_.y0 - 2.0, bounds_.x1 + 2.0, bounds_.y1 + 2.0);
}

// 可能接触的单位对（圆心距 < 半径和 + margin），按 (i, j) 的原顺序；同时记下每个单位建表时的位置。
// 格子边长 = 2·最大半径 + margin，只需看 3×3 个格子
void World::build_pairs(double margin) {
    scratch_.resize(units.size());
    for (size_t i = 0; i < units.size(); ++i) scratch_[i] = int(i);
    build_grid(grid_, scratch_, margin);
    pairs_.clear();
    for (Unit& a : units) {
        a.ax = a.x;
        a.ay = a.y;
        int cx = grid_.cx(a.x), cy = grid_.cy(a.y);
        double ar = a.r + margin;
        scratch2_.clear();
        for (int iy = std::max(0, cy - 1); iy <= std::min(grid_.ny() - 1, cy + 1); ++iy)
            for (int ix = std::max(0, cx - 1); ix <= std::min(grid_.nx() - 1, cx + 1); ++ix)
                for (const int* p = grid_.begin(ix, iy); p != grid_.end(ix, iy); ++p) {
                    if (*p <= a.id) continue;
                    const Unit& b = units[*p];
                    double R = ar + b.r;
                    double dx = a.x - b.x, dy = a.y - b.y;
                    if (dx * dx + dy * dy < R * R) scratch2_.push_back(*p);
                }
        std::sort(scratch2_.begin(), scratch2_.end());
        for (int b : scratch2_) pairs_.push_back({a.id, b});
    }
}

// 共用候选对：任一单位离建表时的位置超过 (SHARED − PAIR)/2 就要重找。这样每轮开始时共用列表一定包含
// "每轮重找（余量 PAIR_MARGIN）"会找到的全部单位对，多出来的不接触、resolve 直接返回 —— 结果逐位相同
bool World::pairs_need_rebuild() const {
    double lim = (SHARED_MARGIN - PAIR_MARGIN) * 0.5;
    double lim2 = lim * lim;
    for (const Unit& u : units) {
        double dx = u.x - u.ax, dy = u.y - u.ay;
        if (dx * dx + dy * dy > lim2) return true;
    }
    return false;
}

// ---------- 指令 ----------
void World::move(const std::vector<int>& ids_in, double tx, double ty) {
    std::vector<int> ids = ids_in;
    std::sort(ids.begin(), ids.end());
    ++cmd_;
    std::vector<Unit*> us;
    for (int id : ids) us.push_back(&units[id]);
    double x0 = us[0]->x, x1 = us[0]->x, y0 = us[0]->y, y1 = us[0]->y;
    for (Unit* u : us) {
        x0 = pymin(x0, u->x); x1 = pymax(x1, u->x);
        y0 = pymin(y0, u->y); y1 = pymax(y1, u->y);
    }
    double cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    bool inside = x0 <= tx && tx <= x1 && y0 <= ty && ty <= y1;
    double ox0 = us[0]->x - us[0]->r, ox1 = us[0]->x + us[0]->r, oy0 = us[0]->y - us[0]->r, oy1 = us[0]->y + us[0]->r;
    for (Unit* u : us) {
        ox0 = pymin(ox0, u->x - u->r); ox1 = pymax(ox1, u->x + u->r);
        oy0 = pymin(oy0, u->y - u->r); oy1 = pymax(oy1, u->y + u->r);
    }
    bool formation = us.size() > 1 && !inside && pymax(ox1 - ox0, oy1 - oy0) <= FORMATION_MAX_SIDE;
    for (Unit* u : us) {
        u->goal = formation ? Pt{tx + u->x - cx, ty + u->y - cy} : Pt{tx, ty};
        u->has_goal = true;
        u->converge = us.size() > 1 && !formation;
        u->state = State::Move;
        u->base_state = State::Idle;
        u->path.clear();
        u->since_plan = 0;
        u->cmd = cmd_;
        u->best = py::inf;
        u->stuck = 0;
        u->detour_side = 0;
        u->flee_src = nullptr;
    }
    group_size_[cmd_] = int(us.size());
}

void World::hold(const std::vector<int>& ids) {
    for (int id : ids) {
        Unit& u = units[id];
        u.state = u.base_state = State::Hold;
        u.has_goal = false;
        u.path.clear();
        u.home = {u.x, u.y};
        u.detour_side = 0;
        u.flee_src = nullptr;
        u.leash = true;
    }
}

// ---------- 每 loop 更新 ----------
void World::step() {
    ++loop;
    if (g_opt.grid) {   // 看路只关心静止单位，它们在移动阶段不动；本阶段刚到达而变静止的单位记在 new_static_ 里
        scratch_.clear();
        for (const Unit& u : units)
            if (!u.moving()) scratch_.push_back(u.id);
        build_grid(static_grid_, scratch_, PAIR_MARGIN);
    }
    new_static_.clear();
    for (Unit& u : units) {
        u.pushed = false;
        u.pressed = false;
        u.eblock = false;
        u.budget = u.v;
        u.dx = u.dy = 0.0;
        u.moved = dist(u.x, u.y, u.px, u.py);
        u.px = u.x;
        u.py = u.y;
        if (u.moving()) advance(u);
    }
    const size_t n = units.size();
    if (!g_opt.across_loops) pairs_valid_ = false;
    for (int k = 0; k < RELAX_ITERS + HARD_ITERS; ++k) {
        bool hard = k >= RELAX_ITERS;
        if (!g_opt.grid) {   // 直接版本：逐对检查（参照、A/B 用）
            for (size_t i = 0; i < n; ++i)
                for (size_t j = i + 1; j < n; ++j) resolve(units[i], units[j], hard);
        } else {
            if (!g_opt.share_pairs) {
                build_pairs(PAIR_MARGIN);   // 每轮重找
            } else if (!pairs_valid_ || pairs_need_rebuild()) {
                if (pairs_valid_) ++pair_rebuilds;
                build_pairs(SHARED_MARGIN);
                pairs_valid_ = true;
            }
            for (const auto& [a, b] : pairs_) resolve(units[a], units[b], hard);
        }
        for (Unit& u : units) static_memo(u);
    }
    if (!g_opt.share_pairs) pairs_valid_ = false;
    if (g_opt.grid) {   // 之后位置不再变：到达判定用全部单位的网格，锁定用按阵营分开的网格
        scratch_.resize(units.size());
        for (size_t i = 0; i < units.size(); ++i) scratch_[i] = int(i);
        build_grid(grid_, scratch_, PAIR_MARGIN);
        std::map<int, std::vector<int>> by_owner;
        for (const Unit& u : units) by_owner[u.owner].push_back(u.id);
        owner_grid_.clear();
        for (auto& [ow, ids] : by_owner) build_grid(owner_grid_[ow], ids, PAIR_MARGIN);
    }
    arrival_chain();
    progress();
    return_home();
    acquire();
}

void World::advance(Unit& u) {
    if (u.path.empty() || u.since_plan >= REPLAN_EVERY) {
        std::optional<std::vector<Pt>> p;   // nullopt = Python 的 None；空列表和 None 要区分（repath 可能返回 []）
        if (terrain_) {
            const Terrain& t = *terrain_;
            if (CORRIDOR_REUSE && !u.path.empty() && u.corridor && u.has_ckey && u.ckey_goal == u.goal &&
                u.ckey_r == u.r && u.ckey_ver == t.version)
                p = t.mesh().repath(*u.corridor, {u.x, u.y});   // 还在走廊里：只重跑漏斗
            if (!p) {
                auto pc = t.mesh().path_corridor({u.x, u.y}, u.goal, u.r);
                p = std::move(pc.first);
                u.corridor = std::move(pc.second);
                if (p && !p->empty()) {
                    u.has_ckey = true;
                    u.ckey_goal = p->back();
                    u.ckey_r = u.r;
                    u.ckey_ver = t.version;
                }
            }
        } else {
            p = pf_.path({u.x, u.y}, u.goal, u.r);
            u.corridor = nullptr;
            if (!p->empty()) {
                u.has_ckey = true;
                u.ckey_goal = p->back();
                u.ckey_r = u.r;
                u.ckey_ver = 0;
            }
        }
        if (!p || p->empty()) {   // 不可达：原地停下
            arrive(u);
            return;
        }
        u.path = *p;
        u.goal = p->back();   // 地形寻路可能把点在悬崖上的终点挪到最近的可走处
        u.since_plan = 0;
    }
    u.since_plan += 1;
    bool has_detour = false;
    Pt detour{0, 0};
    if (u.detour_side == 0) {
        // 第一次遇到挡路：两侧都试一下，选总路程短的一侧（并列取先试的左侧），之后保持
        struct Opt { double len; double side; Pt c; };
        std::vector<Opt> opts;
        for (double s : {1.0, -1.0}) {
            Pt c;
            if (!look_ahead(u, s, c)) break;
            Pt g = u.path[0];
            opts.push_back({dist(u.x, u.y, c.x, c.y) + dist(c.x, c.y, g.x, g.y), s, c});
        }
        if (opts.empty()) {
            u.detour_side = 0;
        } else {
            const Opt* best = &opts[0];
            for (const Opt& o : opts)
                if (o.len < best->len) best = &o;
            detour = best->c;
            has_detour = true;
            u.detour_side = best->side;
        }
    } else {
        u.blocked = (u.moved < 0.3 * u.v) ? u.blocked + 1 : 0;
        if (DETOUR_FLIP && u.blocked >= DETOUR_FLIP) {
            u.detour_side = -u.detour_side;
            u.blocked = 0;
        }
        has_detour = look_ahead(u, u.detour_side, detour);
        if (!has_detour) u.detour_side = 0;
    }
    if (has_detour) {
        double dx = detour.x - u.x, dy = detour.y - u.y;
        double dl = std::sqrt(dx * dx + dy * dy);
        if (dl > 1e-9) {
            double s = pymin(u.v, dl) / dl;
            u.dx = dx * s;
            u.dy = dy * s;
            u.x += u.dx;
            u.y += u.dy;
        }
        return;
    }
    double budget = u.v, x = u.x, y = u.y;
    while (budget > 0.0 && !u.path.empty()) {
        Pt w = u.path[0];
        double d = dist(x, y, w.x, w.y);
        if (d <= budget) {
            x = w.x;
            y = w.y;
            budget = budget - d;
            u.path.erase(u.path.begin());
        } else {
            x += (w.x - x) / d * budget;
            y += (w.y - y) / d * budget;
            budget = 0.0;
        }
    }
    u.dx = x - u.x;
    u.dy = y - u.y;
    u.x = x;
    u.y = y;
    if (u.path.empty()) arrive(u);
}

bool World::blocks(const Unit& u, const Unit& o) const {
    if (&o == &u || o.moving()) return false;
    if (o.owner != u.owner) return true;
    return o.state == State::Hold && u.pp <= o.pp;
}

bool World::look_ahead(const Unit& u, double side, Pt& out) {
    double tx = u.path[0].x, ty = u.path[0].y;
    bool has = false;
    Pt cand{0, 0};
    // 候选挡路者：只可能是静止单位，离 u 不超过 √((LOOKAHEAD+r)² + (u.r+r)²) < LOOKAHEAD + u.r + 2r（再加余量）；
    // 网格关掉时就是全部单位。两种情况都按 id 顺序遍历
    std::vector<int>& near = la_near_;
    if (g_opt.grid) {
        static_grid_.query(u.x, u.y, LOOKAHEAD + u.r + 2 * maxr_ + PAIR_MARGIN, near);
        if (!new_static_.empty()) {
            near.insert(near.end(), new_static_.begin(), new_static_.end());
            std::sort(near.begin(), near.end());
        }
    } else {
        near.resize(units.size());
        for (size_t i = 0; i < units.size(); ++i) near[i] = int(i);
    }
    for (int it = 0; it < LOOKAHEAD_ITERS; ++it) {
        double dx = tx - u.x, dy = ty - u.y;
        double L = std::sqrt(dx * dx + dy * dy);
        if (L < 1e-9) break;
        double ux = dx / L, uy = dy / L;
        double reach = pymin(L, LOOKAHEAD);
        const Unit* hit = nullptr;
        double best_t = py::inf;
        for (int oi : near) {
            const Unit& o = units[oi];
            if (!blocks(u, o)) continue;
            double wx = o.x - u.x, wy = o.y - u.y;
            double t = wx * ux + wy * uy;
            if (t <= 0.0 || t > reach + o.r) continue;
            double lat = wx * -uy + wy * ux;
            if (std::fabs(lat) < u.r + o.r && t < best_t) {
                hit = &o;
                best_t = t;
            }
        }
        if (!hit) break;
        double nx = -uy * side, ny = ux * side;
        double gap = u.r + hit->r + 0.05;
        tx = hit->x + nx * gap;
        ty = hit->y + ny * gap;
        cand = {tx, ty};
        has = true;
    }
    if (has) out = cand;
    return has;
}

void World::arrive(Unit& u) {
    new_static_.push_back(u.id);   // 只在 advance 里调用：本 loop 之后的单位看路时它已经是静止的
    if (u.state == State::Return) {
        u.state = u.base_state;
    } else {
        u.state = u.base_state = State::Idle;
        u.home = {u.x, u.y};
        u.leash = ARRIVED_RETURN;
    }
    u.has_goal = false;
    u.path.clear();
    u.unpushed = 0;
}

// ---------- 碰撞 ----------
void World::resolve(Unit& a, Unit& b, bool hard_only) {
    double dx = a.x - b.x, dy = a.y - b.y;
    double R = a.r + b.r;
    double d2 = dx * dx + dy * dy;
    if (d2 >= R * R) return;
    double d = std::sqrt(d2);
    bool am = a.moving(), bm = b.moving();
    if (hard_only) {
        if (am == bm) return;
        Unit& mover = am ? a : b;
        Unit& other = am ? b : a;
        bool ally = mover.owner == other.owner;
        if (ally && ((other.state == State::Idle && other.budget > 0.0) ||
                     (other.state == State::Hold && mover.pp > other.pp)))
            return;
        push_out(mover, other, R - slop(mover));
        return;
    }
    if (am && bm) {
        R -= MOVER_SLOP;
        if (d >= R) return;
        double la = std::sqrt(a.dx * a.dx + a.dy * a.dy);
        double lb = std::sqrt(b.dx * b.dx + b.dy * b.dy);
        if (la > 1e-9 && lb > 1e-9 && (a.dx * b.dx + a.dy * b.dy) >= SAME_DIR_COS * la * lb) {
            double hx = a.dx / la + b.dx / lb, hy = a.dy / la + b.dy / lb;
            double hl = std::sqrt(hx * hx + hy * hy);
            double f = (d > 1e-9 && hl > 1e-9) ? ((dx * hx + dy * hy) / (d * hl)) : 0.0;
            if (f > 0.0) a.pressed = true;
            else if (f < 0.0) b.pressed = true;
            push(a, b, dx, dy, d, R, 0.5 - 0.5 * f * SAME_DIR_REAR);
            return;
        }
        double pa = a.v * a.v, pb = b.v * b.v;   // v^SPEED_EXP（SPEED_EXP = 2）
        double wa = pa / (pa + pb);
        double rvx = a.dx - b.dx, rvy = a.dy - b.dy;
        double rl = std::sqrt(rvx * rvx + rvy * rvy);
        if (rl > 1e-9) {
            double nx = -rvy / rl, ny = rvx / rl;
            double lat = dx * nx + dy * ny;
            if (lat < 0.0) {
                nx = -nx;
                ny = -ny;
                lat = -lat;
            }
            double need = pymin(R - lat, R - d);
            a.x += nx * need * wa;
            a.y += ny * need * wa;
            b.x -= nx * need * (1.0 - wa);
            b.y -= ny * need * (1.0 - wa);
            return;
        }
        push(a, b, dx, dy, d, R, wa);
        return;
    }
    if (!am && !bm) {
        if (a.state == State::Hold && b.state == State::Hold) return;
        double wa = a.state == State::Hold ? 0.0 : (b.state == State::Hold ? 1.0 : 0.5);
        push(a, b, dx, dy, d, R, wa);
        return;
    }
    Unit& mover = am ? a : b;
    Unit& other = am ? b : a;
    bool ally = mover.owner == other.owner;
    bool other_yields = ally && (other.state == State::Idle || (other.state == State::Hold && mover.pp > other.pp));
    if (!other_yields) {
        if (!ally && other.state == State::Idle) mover.eblock = true;
        push_out(mover, other, R - slop(mover));
        return;
    }
    double ov = R - d;
    double give = pymin(ov, other.budget);
    other.budget -= give;
    double w_other = ov > 0.0 ? give / ov : 1.0;
    push(a, b, dx, dy, d, R, am ? (1.0 - w_other) : w_other);
}

double World::slop(const Unit& mover) { return HOLD_SLOP + (mover.pressed ? PRESS_SLOP : 0.0); }

void World::push_out(Unit& mover, const Unit& other, double R) {
    double wx = mover.x - other.x, wy = mover.y - other.y;
    if (wx * wx + wy * wy >= R * R) return;
    double sx = mover.px - other.x, sy = mover.py - other.y;
    double sl = std::sqrt(sx * sx + sy * sy);
    if (sl < 1e-9) {
        sx = mover.x - other.x;
        sy = mover.y - other.y;
        sl = std::sqrt(sx * sx + sy * sy);
        if (sl < 1e-9) {
            sx = 1.0;
            sy = 0.0;
            sl = 1.0;
        }
    }
    double nx = sx / sl, ny = sy / sl;
    wx = mover.x - other.x;
    wy = mover.y - other.y;
    double wn = wx * nx + wy * ny;
    double disc = wn * wn - (wx * wx + wy * wy) + R * R;
    if (disc <= 0.0) return;
    double t = -wn + std::sqrt(disc);
    if (t > 0.0) {
        mover.x += nx * t;
        mover.y += ny * t;
    }
}

void World::push(Unit& a, Unit& b, double dx, double dy, double d, double R, double wa) {
    double nx, ny;
    if (d < 1e-9) {
        nx = 1.0;
        ny = 0.0;
    } else {
        nx = dx / d;
        ny = dy / d;
    }
    double ov = R - d;
    if (wa > 0.0) {
        a.x += nx * ov * wa;
        a.y += ny * ov * wa;
        if (!a.moving()) a.pushed = true;
    }
    if (wa < 1.0) {
        b.x -= nx * ov * (1.0 - wa);
        b.y -= ny * ov * (1.0 - wa);
        if (!b.moving()) b.pushed = true;
    }
}

// 推出只取决于位置：上次在这个位置推出时没动，单位还在原地就跳过（结果逐位相同）
void World::static_memo(Unit& u) {
    if (g_opt.static_memo && u.has_s && u.x == u.sx && u.y == u.sy) return;
    double x = u.x, y = u.y;
    static_(u);
    if (u.x == x && u.y == y) {
        u.has_s = true;
        u.sx = x;
        u.sy = y;
    }
}

void World::static_(Unit& u) {
    if (terrain_) {   // 真实地形：水晶塔已经盖进导航网格，和地形边界一起处理
        terrain_->push_out(u.x, u.y, u.r, WALL_SLOP, g_opt.wall_cache);
        u.x = pymin(pymax(u.x, bounds_.x0 + u.r), bounds_.x1 - u.r);
        u.y = pymin(pymax(u.y, bounds_.y0 + u.r), bounds_.y1 - u.r);
        return;
    }
    double r = u.r - RECT_SLOP;
    for (const Rect& rc : rects_) {
        double cx = pymin(pymax(u.x, rc.x0), rc.x1);
        double cy = pymin(pymax(u.y, rc.y0), rc.y1);
        double ddx = u.x - cx, ddy = u.y - cy;
        double dd = std::sqrt(ddx * ddx + ddy * ddy);
        if (dd >= r) continue;
        if (dd > 1e-9) {
            u.x += ddx / dd * (r - dd);
            u.y += ddy / dd * (r - dd);
        } else {   // 圆心在矩形里：推到最近的边外（并列取第一个）
            const double keys[4] = {u.x - rc.x0, rc.x1 - u.x, u.y - rc.y0, rc.y1 - u.y};
            int bi = 0;
            for (int i = 1; i < 4; ++i)
                if (keys[i] < keys[bi]) bi = i;
            if (bi == 0) u.x = rc.x0 - r;
            else if (bi == 1) u.x = rc.x1 + r;
            else if (bi == 2) u.y = rc.y0 - r;
            else u.y = rc.y1 + r;
        }
    }
    u.x = pymin(pymax(u.x, bounds_.x0 + u.r), bounds_.x1 - u.r);
    u.y = pymin(pymax(u.y, bounds_.y0 + u.r), bounds_.y1 - u.r);
}

// ---------- 到达 / 放弃 / 回位 / 锁定 ----------
void World::arrival_chain() {
    for (Unit& u : units) {
        if (u.state != State::Move || !u.converge) continue;
        double lim = ARRIVAL_K * u.r * std::sqrt(double(group_size_[u.cmd])) + u.r;
        if (dist(u.x, u.y, u.goal.x, u.goal.y) > lim) continue;
        if (g_opt.grid) grid_.query(u.x, u.y, u.r + maxr_ + 0.05, scratch2_);   // 只看是否存在，顺序不影响结果
        else {
            scratch2_.resize(units.size());
            for (size_t i = 0; i < units.size(); ++i) scratch2_[i] = int(i);
        }
        for (int oi : scratch2_) {
            Unit& o = units[oi];
            if (&o != &u && o.cmd == u.cmd && o.state != State::Move && dist(u.x, u.y, o.x, o.y) <= u.r + o.r + 0.05) {
                u.state = u.base_state = State::Idle;
                u.home = {u.x, u.y};
                u.has_goal = false;
                u.path.clear();
                u.leash = ARRIVED_RETURN;
                break;
            }
        }
    }
}

void World::progress() {
    for (Unit& u : units) {
        if (!u.moving()) {
            u.ewait = u.ewait_gap = 0;
            continue;
        }
        if (u.eblock) {
            u.ewait += 1;
            u.ewait_gap = 0;
        } else {
            u.ewait_gap += 1;
            if (u.ewait_gap > ENEMY_WAIT_GAP) u.ewait = 0;
        }
        double dg = dist(u.x, u.y, u.goal.x, u.goal.y);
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
                u.has_goal = false;
                u.path.clear();
            }
        }
    }
}

void World::acquire() {
    for (Unit& o : units) {
        o.still = !o.moving() ? o.still + 1 : 0;
        Unit* t = o.target;
        if (t && (o.still == 0 || t->owner == o.owner || dist(o.x, o.y, t->x, t->y) - o.r - t->r > KEEP_RANGE)) {
            o.target = nullptr;
            o.acq = 0;
            if (t->flee_src == &o) t->flee_src = nullptr;
            t = nullptr;
        }
        if (o.still == 0) {
            o.acq = 0;
            continue;
        }
        if (!t) {
            o.acq += 1;
            if (o.acq < FLEE_DELAY) continue;
            Unit* best = nullptr;
            double bd = ACQUIRE_RANGE;
            if (g_opt.grid) {
                // 只有其他阵营的单位可能被选中：分别查各阵营的网格再按 id 合并（同阵营的本来就会被跳过，顺序不变）
                scratch2_.clear();
                for (auto& [ow, g] : owner_grid_) {
                    if (ow == o.owner) continue;
                    g.query(o.x, o.y, ACQUIRE_RANGE + o.r + maxr_, scratch3_);
                    scratch2_.insert(scratch2_.end(), scratch3_.begin(), scratch3_.end());
                }
                if (owner_grid_.size() > 2) std::sort(scratch2_.begin(), scratch2_.end());
            } else {
                scratch2_.resize(units.size());
                for (size_t i = 0; i < units.size(); ++i) scratch2_[i] = int(i);
            }
            for (int ui : scratch2_) {
                Unit& u = units[ui];
                if (u.owner != o.owner) {
                    double d = dist(o.x, o.y, u.x, u.y) - o.r - u.r;
                    if (d <= bd) {
                        best = &u;
                        bd = d;
                    }
                }
            }
            o.target = t = best;
            if (!t) continue;
        }
        if (t->state == State::Idle && t->unarmed) {
            double fx, fy;
            if (t->flee_src == &o && t->has_flee_dir) {
                fx = t->fdx;
                fy = t->fdy;
            } else {
                fx = t->x - o.x;
                fy = t->y - o.y;
                double fl = std::sqrt(fx * fx + fy * fy);
                if (fl > 1e-9) {
                    fx = fx / fl;
                    fy = fy / fl;
                } else {
                    fx = 1.0;
                    fy = 0.0;
                }
            }
            t->goal = {t->x + fx * FLEE_DIST, t->y + fy * FLEE_DIST};
            t->has_goal = true;
            t->state = State::Move;
            t->base_state = State::Idle;
            t->path.clear();
            t->since_plan = 0;
            t->converge = false;
            t->best = py::inf;
            t->stuck = 0;
            t->detour_side = 0;
            t->flee_src = &o;
            t->has_flee_dir = true;
            t->fdx = fx;
            t->fdy = fy;
        }
    }
}

void World::return_home() {
    for (Unit& u : units) {
        if (u.state != State::Idle && u.state != State::Hold) continue;
        if (u.pushed) {
            u.unpushed = 0;
            continue;
        }
        u.unpushed += 1;
        if (u.unpushed < RETURN_DELAY) continue;
        if (u.leash && dist(u.x, u.y, u.home.x, u.home.y) > RETURN_DIST) {
            u.state = State::Return;
            u.goal = u.home;
            u.has_goal = true;
            u.path.clear();
            u.best = py::inf;
            u.stuck = 0;
        } else {
            u.home = {u.x, u.y};
        }
    }
}
