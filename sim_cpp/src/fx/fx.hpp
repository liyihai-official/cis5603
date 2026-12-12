// 定点数核心：Q12（1 = 1/4096 格，和 SC2 坐标的格点一致；实测见 sc2_pathing/notes 的"坐标精度"）。
// 全部是 64 位整数运算，没有浮点：换编译器、换 CPU 结果都逐位相同（锁步联网的前提）。
// 量级：坐标 ≤ 2^20（256 格），坐标差 ≤ 2^21，平方 ≤ 2^42；Q12 × Q12 = Q24；乘积中间值都留在 2^60 以内。
// 舍入：乘除都"四舍五入、0.5 远离 0"（对称，避免一直向下取整带来的系统偏差）；开方四舍五入。
#pragma once
#include <cstdint>
#include <limits>

namespace fx {

using q = int64_t;                 // 定点数（默认 Q12）
constexpr int FB = 12;
constexpr q ONE = 1 << FB;         // 1.0
constexpr q HALF = ONE / 2;
constexpr q BIG = std::numeric_limits<int64_t>::max() / 4;   // "无穷大"（减一个常数不会溢出）

// n / d，四舍五入（0.5 远离 0）；d ≠ 0
inline int64_t rdiv(int64_t n, int64_t d) {
    if (d < 0) { n = -n; d = -d; }
    return n >= 0 ? (n + d / 2) / d : -((-n + d / 2) / d);
}
// 定点乘法 a·b（两个 Q12 → Q12）
inline q mul(q a, q b) { return rdiv(a * b, ONE); }
// 定点除法 a / b（→ Q12）
inline q qdiv(q a, q b) { return rdiv(a * ONE, b); }
// 三个 Q12 连乘，只舍入一次（→ Q12）
inline q mul3(q a, q b, q c) { return rdiv(a * b * c, ONE * ONE); }

// 64 位无符号整数的整数平方根（向下取整）。两种写法结果逐位相同（都等于 ⌊√x⌋），只是速度不同：
//   默认：硬件浮点开方只当初值，再用整数修正到 r² ≤ x < (r+1)²。结果由这两个整数不等式唯一确定，
//         和浮点开方的精度、舍入模式、编译选项都无关（初值差多少，修正循环就多走几步），所以仍然逐位可复现。
//         它是定点版里唯一碰浮点的地方，速度和浮点版持平。
//   /DFX_PURE_INT：逐位试商（无分支），完全不用浮点指令，适合没有硬件浮点或要求"零浮点"的平台；慢约 1.3 倍。
#ifndef FX_PURE_INT
}  // namespace fx
#include <cmath>
namespace fx {
inline uint64_t isqrt_floor(uint64_t x) {
    uint64_t r = uint64_t(std::sqrt(double(x)));
    while (r * r > x) --r;
    while ((r + 1) * (r + 1) <= x) ++r;
    return r;
}
#else
inline uint64_t isqrt_floor(uint64_t x) {
    if (x == 0) return 0;
    uint64_t r = 0, bit = uint64_t(1) << 62;
    while (bit > x) bit >>= 2;
    while (bit) {   // 无分支写法（条件传送）：每一位是否取 1 几乎随机，分支预测不准
        uint64_t t = r + bit;
        uint64_t m = uint64_t(0) - uint64_t(x >= t);   // 取 1 时全 1，否则 0
        x -= t & m;
        r = (r >> 1) + (bit & m);
        bit >>= 2;
    }
    return r;
}
#endif
// 四舍五入的整数平方根：(r + 0.5)² = r² + r + 0.25，x > r² + r 时进位
inline uint64_t isqrt_round(uint64_t x) {
    uint64_t r = isqrt_floor(x);
    return (x - r * r > r) ? r + 1 : r;
}
// 向量长度：Q12 分量 → 平方和是 Q24 → 开方回 Q12
inline q len(q dx, q dy) { return q(isqrt_round(uint64_t(dx * dx + dy * dy))); }
inline q dist(q ax, q ay, q bx, q by) { return len(ax - bx, ay - by); }

inline q qmin(q a, q b) { return b < a ? b : a; }
inline q qmax(q a, q b) { return b > a ? b : a; }
inline q qabs(q a) { return a < 0 ? -a : a; }
// 向下取整的整数除法（d > 0），用于格子下标
inline int64_t floordiv(int64_t n, int64_t d) { return n >= 0 ? n / d : -((-n + d - 1) / d); }

// 浮点 → Q12（只在读输入时用；输入坐标本来就在 1/4096 格点上，这里是精确转换）
inline q from_double(double v) {
    double s = v * double(ONE);
    return q(s >= 0 ? s + 0.5 : s - 0.5);
}
inline double to_double(q v) { return double(v) / double(ONE); }

}  // namespace fx
