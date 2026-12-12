@echo off
rem Build sim_cpp.exe with MSVC (Release). Run from any directory.
rem Flags that matter for bit-exact agreement with the Python version:
rem   /fp:precise  no reassociation, no FMA contraction (and no /arch:AVX2, so no FMA instructions)
rem   /MD          link the system C runtime (ucrtbase.dll) dynamically: same pow / sqrt as CPython
rem   /openmp      threads for the fixed-point version (--threads); results do not depend on the thread count
setlocal
set "HERE=%~dp0"
set "PATH=%PATH%;%ProgramFiles(x86)%\Microsoft Visual Studio\Installer"
call "%ProgramFiles%\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat" >nul
if errorlevel 1 (echo vcvars64 failed & exit /b 1)
if not exist "%HERE%build" mkdir "%HERE%build"
cd /d "%HERE%build"
cl /nologo /O2 /std:c++17 /EHsc /fp:precise /MD /openmp /W3 /utf-8 /D_CRT_SECURE_NO_WARNINGS ^
   "%HERE%src\main.cpp" "%HERE%src\world.cpp" "%HERE%src\pathing.cpp" "%HERE%src\scenario.cpp" ^
   "%HERE%src\navmesh.cpp" "%HERE%src\terrain.cpp" "%HERE%src\bench.cpp" ^
   "%HERE%src\fx\fxpath.cpp" "%HERE%src\fx\fxterrain.cpp" "%HERE%src\fx\fxworld.cpp" "%HERE%src\fx\fxrun.cpp" ^
   /Fe:sim_cpp.exe
if errorlevel 1 (echo BUILD FAILED & exit /b 1)
echo BUILD OK: %HERE%build\sim_cpp.exe
