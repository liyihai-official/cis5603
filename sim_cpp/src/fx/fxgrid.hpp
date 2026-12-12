// 整数坐标的空间网格（和 grid.hpp 相同的思路：只筛候选、按 id 排序、不影响结果），全部整数运算。
#pragma once
#include <algorithm>
#include <vector>

#include "fx.hpp"
#include "fxpar.hpp"

class FxGrid {
public:
    // 格子里按 ids 的顺序排（稳定计数排序）；threads > 1 时用两级并行的计数排序，结果完全相同
    template <class PosFn>
    void build(const int* ids, int n, PosFn pos, fx::q cell, fx::q x0, fx::q y0, fx::q x1, fx::q y1, int threads = 1) {
        cell_ = cell;
        x0_ = x0;
        y0_ = y0;
        nx_ = int(std::max<int64_t>(1, fx::floordiv(x1 - x0, cell) + 1));
        ny_ = int(std::max<int64_t>(1, fx::floordiv(y1 - y0, cell) + 1));
        cellof_.resize(n);
        sort_.run(
            n,
            [&](int k) {
                auto [x, y] = pos(ids[k]);
                return cy(y) * nx_ + cx(x);
            },
            cellof_.data(), nx_ * ny_, threads, ids, start_, items_);
    }
    template <class PosFn>
    void build(const std::vector<int>& ids, PosFn pos, fx::q cell, fx::q x0, fx::q y0, fx::q x1, fx::q y1, int threads = 1) {
        build(ids.data(), int(ids.size()), pos, cell, x0, y0, x1, y1, threads);
    }
    int cx(fx::q x) const { return int(std::clamp<int64_t>(fx::floordiv(x - x0_, cell_), 0, nx_ - 1)); }
    int cy(fx::q y) const { return int(std::clamp<int64_t>(fx::floordiv(y - y0_, cell_), 0, ny_ - 1)); }
    const int* begin(int ix, int iy) const { return items_.data() + start_[iy * nx_ + ix]; }
    const int* end(int ix, int iy) const { return items_.data() + start_[iy * nx_ + ix + 1]; }
    int nx() const { return nx_; }
    int ny() const { return ny_; }
    void query(fx::q x, fx::q y, fx::q rad, std::vector<int>& out) const {
        out.clear();
        int ix0 = cx(x - rad), ix1 = cx(x + rad), iy0 = cy(y - rad), iy1 = cy(y + rad);
        for (int iy = iy0; iy <= iy1; ++iy)
            for (int ix = ix0; ix <= ix1; ++ix) out.insert(out.end(), begin(ix, iy), end(ix, iy));
        if ((ix1 > ix0 || iy1 > iy0) && out.size() > 1) std::sort(out.begin(), out.end());
    }

private:
    fx::q cell_ = fx::ONE, x0_ = 0, y0_ = 0;
    int nx_ = 1, ny_ = 1;
    std::vector<int> start_, cellof_, items_;
    fxpar::BucketSort sort_;
};
