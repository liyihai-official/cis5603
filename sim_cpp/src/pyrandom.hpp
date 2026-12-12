// CPython random 模块的 MT19937 + shuffle 的原样移植：导航网格构建用 random.Random(1).shuffle(点) 决定插点顺序，
// 顺序不同三角剖分就不同。对应 CPython 3.12 的 Modules/_randommodule.c（init_genrand / init_by_array /
// genrand_uint32 / getrandbits）和 Lib/random.py（_randbelow_with_getrandbits / shuffle）。
// 自检：sim_cpp.exe selftest 打印前几个 getrandbits(32)，和 Python 的 random.Random(1).getrandbits(32) 比。
#pragma once
#include <cstdint>
#include <utility>
#include <vector>

class PyRandom {
public:
    explicit PyRandom(uint32_t seed) {   // random.Random(seed)，seed 是小的非负整数：key = [seed]
        uint32_t key[1] = {seed};
        init_by_array(key, 1);
    }
    uint32_t genrand_uint32() {
        static const uint32_t mag01[2] = {0x0u, 0x9908b0dfu};
        uint32_t y;
        if (mti_ >= N) {
            int kk;
            for (kk = 0; kk < N - M; kk++) {
                y = (mt_[kk] & UPPER) | (mt_[kk + 1] & LOWER);
                mt_[kk] = mt_[kk + M] ^ (y >> 1) ^ mag01[y & 0x1u];
            }
            for (; kk < N - 1; kk++) {
                y = (mt_[kk] & UPPER) | (mt_[kk + 1] & LOWER);
                mt_[kk] = mt_[kk + (M - N)] ^ (y >> 1) ^ mag01[y & 0x1u];
            }
            y = (mt_[N - 1] & UPPER) | (mt_[0] & LOWER);
            mt_[N - 1] = mt_[M - 1] ^ (y >> 1) ^ mag01[y & 0x1u];
            mti_ = 0;
        }
        y = mt_[mti_++];
        y ^= (y >> 11);
        y ^= (y << 7) & 0x9d2c5680u;
        y ^= (y << 15) & 0xefc60000u;
        y ^= (y >> 18);
        return y;
    }
    uint32_t getrandbits(int k) {   // 只需要 k ≤ 32
        if (k <= 0) return 0;
        return genrand_uint32() >> (32 - k);
    }
    uint64_t randbelow(uint64_t n) {   // _randbelow_with_getrandbits
        int k = 0;
        for (uint64_t t = n; t; t >>= 1) ++k;   // n.bit_length()
        uint64_t r = getrandbits(k);
        while (r >= n) r = getrandbits(k);
        return r;
    }
    template <class T>
    void shuffle(std::vector<T>& x) {
        if (x.size() < 2) return;
        for (size_t i = x.size() - 1; i >= 1; --i) {
            size_t j = size_t(randbelow(i + 1));
            std::swap(x[i], x[j]);
            if (i == 1) break;
        }
    }

private:
    static const int N = 624, M = 397;
    static const uint32_t UPPER = 0x80000000u, LOWER = 0x7fffffffu;
    uint32_t mt_[N];
    int mti_ = N + 1;

    void init_genrand(uint32_t s) {
        mt_[0] = s;
        for (mti_ = 1; mti_ < N; mti_++) mt_[mti_] = 1812433253u * (mt_[mti_ - 1] ^ (mt_[mti_ - 1] >> 30)) + uint32_t(mti_);
    }
    void init_by_array(const uint32_t* key, size_t key_length) {
        init_genrand(19650218u);
        size_t i = 1, j = 0;
        size_t k = (size_t(N) > key_length ? size_t(N) : key_length);
        for (; k; k--) {
            mt_[i] = (mt_[i] ^ ((mt_[i - 1] ^ (mt_[i - 1] >> 30)) * 1664525u)) + key[j] + uint32_t(j);
            i++;
            j++;
            if (i >= size_t(N)) { mt_[0] = mt_[N - 1]; i = 1; }
            if (j >= key_length) j = 0;
        }
        for (k = N - 1; k; k--) {
            mt_[i] = (mt_[i] ^ ((mt_[i - 1] ^ (mt_[i - 1] >> 30)) * 1566083941u)) - uint32_t(i);
            i++;
            if (i >= size_t(N)) { mt_[0] = mt_[N - 1]; i = 1; }
        }
        mt_[0] = 0x80000000u;
        mti_ = N;
    }
};
