// 256 位有符号整数（补码，4 个 64 位分段），只用于导航网格构建时的精确几何谓词 orient / incircle。
// Python 版用的是任意精度整数：坐标 × 2^16、超级三角形顶点 ±2^30，坐标差最多约 2^31，
// incircle 的中间结果约 2^126、三项相加到 2^128，超出 64 位和 128 位。256 位足够，这里的运算都是模 2^256 精确的。
#pragma once
#include <cstdint>
#ifdef _MSC_VER
#include <intrin.h>
#endif

// 带进位 / 借位的 64 位加减、64×64→128 位乘法：MSVC 用内建函数，GCC / Clang 用 unsigned __int128（结果相同，都是精确的模运算）
namespace i256 {
inline unsigned char addc(unsigned char c, uint64_t a, uint64_t b, uint64_t* out) {
#ifdef _MSC_VER
    return _addcarry_u64(c, a, b, out);
#else
    unsigned __int128 s = (unsigned __int128)a + b + c;
    *out = uint64_t(s);
    return (unsigned char)(s >> 64);
#endif
}
inline unsigned char subb(unsigned char c, uint64_t a, uint64_t b, uint64_t* out) {
#ifdef _MSC_VER
    return _subborrow_u64(c, a, b, out);
#else
    unsigned __int128 d = (unsigned __int128)a - b - c;
    *out = uint64_t(d);
    return (unsigned char)((d >> 64) & 1);
#endif
}
inline uint64_t mul(uint64_t a, uint64_t b, uint64_t* hi) {
#ifdef _MSC_VER
    return _umul128(a, b, hi);
#else
    unsigned __int128 p = (unsigned __int128)a * b;
    *hi = uint64_t(p >> 64);
    return uint64_t(p);
#endif
}
}  // namespace i256

struct I256 {
    uint64_t w[4] = {0, 0, 0, 0};   // 小端：w[0] 最低

    I256() = default;
    explicit I256(int64_t v) {
        w[0] = uint64_t(v);
        uint64_t ext = v < 0 ? ~uint64_t(0) : 0;
        w[1] = w[2] = w[3] = ext;
    }
    friend I256 operator+(const I256& a, const I256& b) {
        I256 r;
        unsigned char c = 0;
        for (int i = 0; i < 4; ++i) c = i256::addc(c, a.w[i], b.w[i], &r.w[i]);
        return r;
    }
    friend I256 operator-(const I256& a, const I256& b) {
        I256 r;
        unsigned char c = 0;
        for (int i = 0; i < 4; ++i) c = i256::subb(c, a.w[i], b.w[i], &r.w[i]);
        return r;
    }
    friend I256 operator*(const I256& a, const I256& b) {   // 低 256 位（补码乘法模 2^256 对有符号数同样成立）
        I256 r;
        for (int i = 0; i < 4; ++i) {
            uint64_t carry = 0;
            for (int j = 0; i + j < 4; ++j) {
                uint64_t hi;
                uint64_t lo = i256::mul(a.w[i], b.w[j], &hi);
                unsigned char c1 = i256::addc(0, r.w[i + j], lo, &r.w[i + j]);
                unsigned char c2 = i256::addc(0, r.w[i + j], carry, &r.w[i + j]);
                carry = hi + c1 + c2;
            }
        }
        return r;
    }
    int sign() const {
        if (int64_t(w[3]) < 0) return -1;
        return (w[0] | w[1] | w[2] | w[3]) ? 1 : 0;
    }
};
