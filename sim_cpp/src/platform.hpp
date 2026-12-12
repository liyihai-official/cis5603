// 平台相关的几件小事（Windows / Linux）：打开文件写、设置环境变量（程序所在目录在 main.cpp 里，那里才需要 windows.h）。
// 这里不包含 windows.h：它定义的 near / far / small 等宏会污染包含本文件的代码。
// 路径一律用 std::filesystem::path；命令行参数在 main.cpp 里统一转成 UTF-8 的 std::string。
#pragma once
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <string>

#ifndef _WIN32
#include <unistd.h>
#endif

namespace platform {

// 以二进制方式打开文件写（Windows 上用宽字符路径，中文目录名也能用）
inline FILE* open_write(const std::filesystem::path& p) {
#ifdef _WIN32
    return _wfopen(p.wstring().c_str(), L"wb");
#else
    return std::fopen(p.c_str(), "wb");
#endif
}

// 环境变量没设过时才设（用户自己设了就不动）
inline void set_env_if_unset(const char* name, const char* value) {
    const char* cur = std::getenv(name);
    if (cur && *cur) return;
#ifdef _WIN32
    _putenv_s(name, value);
#else
    setenv(name, value, 0);
#endif
}

}  // namespace platform
