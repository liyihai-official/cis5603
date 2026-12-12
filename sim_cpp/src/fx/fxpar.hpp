// 并行小工具（OpenMP）。每个函数的结果都和对应的串行写法逐位相同、与线程数无关（只影响速度）。
// threads <= 1 时走串行写法（没有并行区的开销）。
#pragma once
#include <algorithm>
#include <cstdint>
#include <type_traits>
#include <vector>
#ifdef _OPENMP
#include <omp.h>
#endif

namespace fxpar {

inline int tid() {
#ifdef _OPENMP
    return omp_get_thread_num();
#else
    return 0;
#endif
}
inline int team() {
#ifdef _OPENMP
    return omp_get_num_threads();
#else
    return 1;
#endif
}
// 线程 t（共 nt 个）负责的连续一段 [lo, hi)
inline void chunk(int n, int t, int nt, int& lo, int& hi) {
    lo = int(int64_t(n) * t / nt);
    hi = int(int64_t(n) * (t + 1) / nt);
}

struct NoPad {
    int operator()(int) const { return 0; }
};
struct NoPost {
    void operator()(int, int) const {}
};

// 稳定计数排序（分桶）：把 0..n-1 按格子号 cell_fn(k)（0..nb−1）分桶，格子内保持 k 升序。
//   cell_fn(k) 对每个 k 恰好调用一次（由负责这段 k 的线程调用），结果存进 cell[k]；
//   pad(m)：有 m 项的格子额外留几个空位（NoPad = 不留）；
//   start（大小 nb + 1）：格子 c 从 start[c] 开始，cnt（可为空）：每格项数；start[nb] = 总长（含空位）；
//   size_fn(total) 在写之前调用一次（让调用方准备好输出数组）；emit(pos, k) 把第 k 项写到位置 pos；
//   post(t, nt) 在同一个并行区里、所有项写完之后由每个线程调用（串行时 post(0, 1)），省一次并行区的开销。
// 并行时分两级：先按"格子组"（连续 G 个格子，组数约 16·T）稳定分发 —— 每个线程负责一段连续的 k、各有一份组直方图，
// 前缀和按（组，线程）顺序排，所以同一组里小的 k 在前；再各组并行地按格子稳定分发。和串行版逐位相同。
class BucketSort {
public:
    template <class CellFn, class Pad, class Size, class Emit, class Post>
    int run(int n, int nb, int threads, CellFn cell_fn, int* cell, Pad pad, std::vector<int>& start, std::vector<int>* cnt,
            Size size_fn, Emit emit, Post post) {
        constexpr bool padded = !std::is_same<Pad, NoPad>::value;
        start.resize(size_t(nb) + 1);
        std::vector<int>& m = cnt ? *cnt : cnt_;
        m.resize(nb);
        fill_.resize(nb);
        if (threads <= 1) {
            std::fill(m.begin(), m.end(), 0);
            for (int k = 0; k < n; ++k) ++m[cell[k] = cell_fn(k)];
            int run = 0;
            for (int c = 0; c < nb; ++c) {
                start[c] = fill_[c] = run;
                run += m[c] + pad(m[c]);
            }
            start[nb] = run;
            size_fn(run);
            for (int k = 0; k < n; ++k) emit(fill_[cell[k]]++, k);
            post(0, 1);
            return run;
        }
        const int G = std::max(1, (nb + 16 * threads - 1) / (16 * threads));
        const int ng = (nb + G - 1) / G;
        hist_.assign(size_t(threads) * ng, 0);
        grp_.resize(size_t(ng) + 1);
        gtot_.resize(size_t(ng) + 1);
        tmp_.resize(n);
        if (!padded) size_fn(n);
#pragma omp parallel num_threads(threads)
        {
            const int t = tid(), nt = team();
            int lo, hi;
            chunk(n, t, nt, lo, hi);
            int* h = hist_.data() + size_t(t) * ng;
            for (int k = lo; k < hi; ++k) ++h[(cell[k] = cell_fn(k)) / G];
#pragma omp barrier
#pragma omp single
            {
                int run = 0;
                for (int g = 0; g < ng; ++g) {
                    grp_[g] = run;
                    for (int s = 0; s < nt; ++s) {
                        int& c = hist_[size_t(s) * ng + g];
                        const int v = c;
                        c = run;
                        run += v;
                    }
                }
                grp_[ng] = run;
            }
            for (int k = lo; k < hi; ++k) tmp_[h[cell[k] / G]++] = k;
#pragma omp barrier
            if (padded) {
                // 组内每格计数，算出每组（含空位）的总长；再排组的前缀和；最后各组分发
#pragma omp for schedule(dynamic, 1)
                for (int g = 0; g < ng; ++g) {
                    const int c0 = g * G, c1 = std::min(nb, c0 + G);
                    std::fill(m.begin() + c0, m.begin() + c1, 0);
                    for (int p = grp_[g]; p < grp_[g + 1]; ++p) ++m[cell[tmp_[p]]];
                    int tot = 0;
                    for (int c = c0; c < c1; ++c) tot += m[c] + pad(m[c]);
                    gtot_[g + 1] = tot;
                }
#pragma omp single
                {
                    gtot_[0] = 0;
                    for (int g = 0; g < ng; ++g) gtot_[g + 1] += gtot_[g];
                    size_fn(gtot_[ng]);
                }
#pragma omp for schedule(dynamic, 1)
                for (int g = 0; g < ng; ++g) {
                    const int c0 = g * G, c1 = std::min(nb, c0 + G);
                    int run = gtot_[g];
                    for (int c = c0; c < c1; ++c) {
                        start[c] = fill_[c] = run;
                        run += m[c] + pad(m[c]);
                    }
                    for (int p = grp_[g]; p < grp_[g + 1]; ++p) {
                        const int k = tmp_[p];
                        emit(fill_[cell[k]]++, k);
                    }
                }
            } else {
#pragma omp for schedule(dynamic, 1)
                for (int g = 0; g < ng; ++g) {
                    const int c0 = g * G, c1 = std::min(nb, c0 + G);
                    std::fill(m.begin() + c0, m.begin() + c1, 0);
                    for (int p = grp_[g]; p < grp_[g + 1]; ++p) ++m[cell[tmp_[p]]];
                    int run = grp_[g];
                    for (int c = c0; c < c1; ++c) {
                        start[c] = fill_[c] = run;
                        run += m[c];
                    }
                    for (int p = grp_[g]; p < grp_[g + 1]; ++p) {
                        const int k = tmp_[p];
                        emit(fill_[cell[k]]++, k);
                    }
                }
            }
            post(t, nt);
        }
        start[nb] = padded ? gtot_[ng] : n;
        return start[nb];
    }

    // 常用形式：不留空位，items[pos] = val ? val[k] : k
    template <class CellFn>
    void run(int n, CellFn cell_fn, int* cell, int nb, int threads, const int* val, std::vector<int>& start, std::vector<int>& items) {
        run(
            n, nb, threads, cell_fn, cell, NoPad{}, start, nullptr, [&](int total) { items.resize(total); },
            [&](int pos, int k) { items[pos] = val ? val[k] : k; }, NoPost{});
    }

private:
    std::vector<int> hist_, grp_, gtot_, tmp_, fill_, cnt_;
};

// 稳定筛选：按 k 升序收集 pred(k) 为真的 k。pred 会被调用两次，必须没有副作用
template <class Pred>
void compact(int n, Pred pred, int threads, std::vector<int>& out, std::vector<int>& part) {
    if (threads <= 1) {
        out.clear();
        for (int k = 0; k < n; ++k)
            if (pred(k)) out.push_back(k);
        return;
    }
    part.assign(size_t(threads) + 1, 0);
#pragma omp parallel num_threads(threads)
    {
        const int t = tid(), nt = team();
        int lo, hi;
        chunk(n, t, nt, lo, hi);
        int c = 0;
        for (int k = lo; k < hi; ++k) c += pred(k) ? 1 : 0;
        part[t + 1] = c;
#pragma omp barrier
#pragma omp single
        {
            for (int s = 0; s < nt; ++s) part[s + 1] += part[s];
            out.resize(part[nt]);
        }
        int p = part[t];
        for (int k = lo; k < hi; ++k)
            if (pred(k)) out[p++] = k;
    }
}

}  // namespace fxpar
