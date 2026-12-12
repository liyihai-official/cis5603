#include "terrain.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <sstream>
#include <stdexcept>

Terrain::Terrain(const Grid& base) : base_(base) {
    h = int(base.size());
    w = int(base[0].size());
    build();
}

std::shared_ptr<Terrain> Terrain::from_file(const std::filesystem::path& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) throw std::runtime_error("cannot open map file");
    int W = 0, H = 0;
    in >> W >> H;
    Grid g(H, std::vector<char>(W, 0));
    std::string row;
    for (int y = 0; y < H; ++y) {
        in >> row;
        if (int(row.size()) != W) throw std::runtime_error("bad map row");
        for (int x = 0; x < W; ++x) g[y][x] = row[x] == '1';
    }
    return std::make_shared<Terrain>(g);
}

void Terrain::set_rects(const std::vector<Rect>& rects) {
    rects_ = rects;
    build();
}

void Terrain::build() {
    ++version;
    Grid W = base_;
    for (const Rect& r : rects_)
        for (long long yy = std::max(0LL, (long long)std::floor(r.y0)); yy < std::min((long long)h, (long long)std::ceil(r.y1)); ++yy)
            for (long long xx = std::max(0LL, (long long)std::floor(r.x0)); xx < std::min((long long)w, (long long)std::ceil(r.x1)); ++xx)
                W[yy][xx] = 0;
    std::vector<std::vector<IPt>> loops;
    for (const auto& lp : extract_loops(W)) loops.push_back(simplify_loop(lp));
    mesh_ = std::make_unique<NavMesh>(W, loops);
    const NavMesh& m = *mesh_;
    walls_.clear();
    for (size_t t = 0; t < m.tv.size(); ++t)
        for (int i = 0; i < 3; ++i)
            if (m.tn[t][i] == -1) {   // 三角形逆时针 → 可走一侧在左
                const Pt& a = m.P[m.tv[t][(i + 1) % 3]];
                const Pt& b = m.P[m.tv[t][(i + 2) % 3]];
                walls_.push_back({a.x, a.y, b.x, b.y});
            }
    hw_ = w + 4;
    hh_ = h + 4;
    hash_.assign(size_t(hw_) * hh_, {});
    near_cache_.clear();
    for (size_t k = 0; k < walls_.size(); ++k) {
        const Wall& wl = walls_[k];
        long long y0 = (long long)std::floor(std::min(wl.ay, wl.by)) - 1, y1 = (long long)std::floor(std::max(wl.ay, wl.by)) + 2;
        long long x0 = (long long)std::floor(std::min(wl.ax, wl.bx)) - 1, x1 = (long long)std::floor(std::max(wl.ax, wl.bx)) + 2;
        for (long long yy = y0; yy < y1; ++yy)
            for (long long xx = x0; xx < x1; ++xx) {
                long long gx = xx + 2, gy = yy + 2;
                if (gx < 0 || gy < 0 || gx >= hw_ || gy >= hh_) throw std::runtime_error("wall hash out of range");
                hash_[size_t(gy) * hw_ + size_t(gx)].push_back(int(k));
            }
    }
}

void Terrain::walls_near(double x, double y, double r, std::vector<int>& out) const {
    out.clear();
    long long y0 = (long long)std::floor(y - r), y1 = (long long)std::floor(y + r);
    long long x0 = (long long)std::floor(x - r), x1 = (long long)std::floor(x + r);
    for (long long yy = y0; yy <= y1; ++yy)
        for (long long xx = x0; xx <= x1; ++xx) {
            long long gx = xx + 2, gy = yy + 2;
            if (gx < 0 || gy < 0 || gx >= hw_ || gy >= hh_) continue;
            const auto& c = hash_[size_t(gy) * hw_ + size_t(gx)];
            out.insert(out.end(), c.begin(), c.end());
        }
    std::sort(out.begin(), out.end());   // Python：去重后按墙编号排序
    out.erase(std::unique(out.begin(), out.end()), out.end());
}

void Terrain::push_out(double& ux, double& uy, double r_unit, double slop, bool use_cache) const {
    double r = r_unit - slop;
    thread_local std::vector<int> local;
    const std::vector<int>* near = &local;
    double R = r_unit + 1.0;
    if (use_cache) {
        long long x0 = (long long)std::floor(ux - R), x1 = (long long)std::floor(ux + R);
        long long y0 = (long long)std::floor(uy - R), y1 = (long long)std::floor(uy + R);
        unsigned long long key = (unsigned long long)((x0 + 8) & 0xFFFF) | ((unsigned long long)((x1 + 8) & 0xFFFF) << 16) |
                                 ((unsigned long long)((y0 + 8) & 0xFFFF) << 32) | ((unsigned long long)((y1 + 8) & 0xFFFF) << 48);
        auto it = near_cache_.find(key);
        if (it == near_cache_.end()) {
            walls_near(ux, uy, R, local);
            it = near_cache_.emplace(key, local).first;
        }
        near = &it->second;
    } else {
        walls_near(ux, uy, R, local);
    }
    for (int k : *near) {
        const Wall& wl = walls_[k];
        double ax = wl.ax, ay = wl.ay, bx = wl.bx, by = wl.by;
        double dx = bx - ax, dy = by - ay;
        double L2 = dx * dx + dy * dy;
        if (L2 <= 0.0) continue;
        double t = ((ux - ax) * dx + (uy - ay) * dy) / L2;
        t = t < 0.0 ? 0.0 : (t > 1.0 ? 1.0 : t);
        double cx = ax + dx * t, cy = ay + dy * t;
        double ox = ux - cx, oy = uy - cy;
        double d = std::sqrt(ox * ox + oy * oy);
        if (d >= r) continue;   // 没碰到（薄墙另一面的线段也会被查到，必须先判距离）
        double side = dx * (uy - ay) - dy * (ux - ax);   // > 0 在可走一侧
        double L = std::sqrt(L2);
        double nx = -dy / L, ny = dx / L;   // 指向可走一侧的法线
        if ((side < 0.0 && 0.0 < t && t < 1.0) || d <= 1e-9) {   // 圆心已经穿到墙后面：从墙上推回可走一侧
            ux = cx + nx * r;
            uy = cy + ny * r;
        } else {
            ux += ox / d * (r - d);
            uy += oy / d * (r - d);
        }
    }
}
