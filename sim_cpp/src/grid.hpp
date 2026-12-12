// 空间网格：只查附近的单位。只影响速度、不影响结果——调用方拿到的是"可能在范围内"的候选（按 id 排序），
// 再自己精确判断；遍历顺序和逐个检查全部单位时相同（Python 版的证明和验证见 sc2_pathing/notes 的优化 1~4）。
// 实现：计数排序装进平铺数组（每个格子里的单位保持 id 顺序），格子下标夹到网格范围内（夹紧只会让下标差变小，
// "距离 < 格子边长的两个单位一定在相邻格子"仍然成立）。
#pragma once
#include <algorithm>
#include <cmath>
#include <vector>

class SpatialGrid {
public:
    // pos(i) 返回第 i 个候选单位的 (x, y)；ids 是参与建网格的单位编号（按 id 升序）
    template <class PosFn>
    void build(const std::vector<int>& ids, PosFn pos, double cell, double x0, double y0, double x1, double y1) {
        cell_ = cell;
        x0_ = x0;
        y0_ = y0;
        nx_ = std::max(1, int(std::floor((x1 - x0) / cell)) + 1);
        ny_ = std::max(1, int(std::floor((y1 - y0) / cell)) + 1);
        start_.assign(size_t(nx_) * ny_ + 1, 0);
        cellof_.resize(ids.size());
        for (size_t k = 0; k < ids.size(); ++k) {
            auto [x, y] = pos(ids[k]);
            int c = cell_index(cx(x), cy(y));
            cellof_[k] = c;
            ++start_[c + 1];
        }
        for (size_t c = 0; c + 1 < start_.size(); ++c) start_[c + 1] += start_[c];
        items_.resize(ids.size());
        fill_ = start_;
        for (size_t k = 0; k < ids.size(); ++k) items_[fill_[cellof_[k]]++] = ids[k];   // 按 id 顺序装入
    }
    int cx(double x) const { return std::clamp(int(std::floor((x - x0_) / cell_)), 0, nx_ - 1); }
    int cy(double y) const { return std::clamp(int(std::floor((y - y0_) / cell_)), 0, ny_ - 1); }
    int cell_index(int ix, int iy) const { return iy * nx_ + ix; }
    // 格子 (ix, iy) 里的单位（按 id 升序）
    const int* begin(int ix, int iy) const { return items_.data() + start_[cell_index(ix, iy)]; }
    const int* end(int ix, int iy) const { return items_.data() + start_[cell_index(ix, iy) + 1]; }
    int nx() const { return nx_; }
    int ny() const { return ny_; }
    // 离 (x, y) 可能在 rad 以内的单位，按 id 升序
    void query(double x, double y, double rad, std::vector<int>& out) const {
        out.clear();
        int ix0 = cx(x - rad), ix1 = cx(x + rad), iy0 = cy(y - rad), iy1 = cy(y + rad);
        for (int iy = iy0; iy <= iy1; ++iy)
            for (int ix = ix0; ix <= ix1; ++ix) out.insert(out.end(), begin(ix, iy), end(ix, iy));
        if ((ix1 > ix0 || iy1 > iy0) && out.size() > 1) std::sort(out.begin(), out.end());
    }

private:
    double cell_ = 1, x0_ = 0, y0_ = 0;
    int nx_ = 1, ny_ = 1;
    std::vector<int> start_, fill_, cellof_, items_;
};
