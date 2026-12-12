# 在 Windows 上打包可移植测试包：源码 + 测试脚本 + 参考结果清单 + 场景数据，输出 sim_cpp/portable/dist/sim_kit_<日期>.tar.gz
#   powershell -ExecutionPolicy Bypass -File sim_cpp\portable\make_kit.ps1
$ErrorActionPreference = "Stop"
$kit = Split-Path -Parent $MyInvocation.MyCommand.Path          # sim_cpp/portable
$sim = Split-Path -Parent $kit                                    # sim_cpp
$root = Split-Path -Parent $sim                                   # 项目根目录（有 sim_cpp 和 sc2_pathing）
# 脚本和清单统一成 LF 换行（bash 读不了 CRLF）
$lf = Get-ChildItem $kit -Recurse -File -Include *.sh, *.pbs, *.sha256, *.txt, *.md
$lf += Get-Item "$sim\CMakeLists.txt"
foreach ($f in $lf) {
    $t = [IO.File]::ReadAllText($f.FullName, [Text.Encoding]::UTF8).Replace("`r`n", "`n")
    [IO.File]::WriteAllText($f.FullName, $t, (New-Object Text.UTF8Encoding($false)))
}
New-Item -ItemType Directory -Force "$kit\dist" | Out-Null
$out = "$kit\dist\sim_kit_$(Get-Date -Format yyyyMMdd).tar.gz"
$items = @("sim_cpp/CMakeLists.txt", "sim_cpp/src", "sim_cpp/tools/omp_overhead.cpp", "sim_cpp/portable/README.md",
           "sim_cpp/portable/build.sh", "sim_cpp/portable/verify.sh", "sim_cpp/portable/scale.sh", "sim_cpp/portable/hwinfo.sh",
           "sim_cpp/portable/job_verify.pbs", "sim_cpp/portable/job_scale.pbs", "sim_cpp/portable/reference",
           "sc2_pathing/port_data")
Push-Location $root
try { tar.exe -czf $out @items } finally { Pop-Location }
$size = [math]::Round((Get-Item $out).Length / 1MB, 2)
Write-Output "kit: $out ($size MB)"
