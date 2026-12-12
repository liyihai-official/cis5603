// 和 CPython 逐位一致需要的几样小东西。
#pragma once
#include <cmath>
#include <limits>
#include <vector>

namespace py {

constexpr double inf = std::numeric_limits<double>::infinity();

// 注：Python 的 x ** 2 调用 C 库的 pow(x, 2.0)，在 Windows 的 ucrtbase 上并不总等于 x*x（实测 200 万个随机数里
// 1028 个不同），math.dist 也是 CPython 自己的补偿求和算法。为了能逐位移植，Python 参照版已经把这两种写法
// 全部换成了乘法 + sqrt（对照场景输出保留 4 位小数时一个都没变），所以这里只需要普通的 x * x。

// heapq 的原样移植（CPython Lib/heapq.py 的 _siftdown / _siftup）：键值相等时的出队顺序取决于堆的内部结构，
// 用 std::priority_queue 会和 Python 不一样。T 需要支持 operator<（和 Python 元组的字典序比较一致）。
template <class T>
void siftdown(std::vector<T>& heap, size_t startpos, size_t pos) {
    T newitem = heap[pos];
    while (pos > startpos) {
        size_t parentpos = (pos - 1) >> 1;
        const T& parent = heap[parentpos];
        if (newitem < parent) {
            heap[pos] = parent;
            pos = parentpos;
            continue;
        }
        break;
    }
    heap[pos] = newitem;
}

template <class T>
void siftup(std::vector<T>& heap, size_t pos) {
    size_t endpos = heap.size();
    size_t startpos = pos;
    T newitem = heap[pos];
    size_t childpos = 2 * pos + 1;
    while (childpos < endpos) {
        size_t rightpos = childpos + 1;
        if (rightpos < endpos && !(heap[childpos] < heap[rightpos])) childpos = rightpos;
        heap[pos] = heap[childpos];
        pos = childpos;
        childpos = 2 * pos + 1;
    }
    heap[pos] = newitem;
    siftdown(heap, startpos, pos);
}

template <class T>
void heappush(std::vector<T>& heap, const T& item) {
    heap.push_back(item);
    siftdown(heap, 0, heap.size() - 1);
}

template <class T>
T heappop(std::vector<T>& heap) {
    T lastelt = heap.back();
    heap.pop_back();
    if (!heap.empty()) {
        T returnitem = heap[0];
        heap[0] = lastelt;
        siftup(heap, 0);
        return returnitem;
    }
    return lastelt;
}

}  // namespace py
