// 定点版的输入转换和场景运行：读进来的浮点场景（坐标本来就在 1/4096 格点上）转成 Q12，跑 FxWorld，
// 输出时再除以 4096 写成和浮点版相同格式的 CSV（%.17g 精确表示），check_port.py 不用改。
#pragma once
#include <filesystem>
#include <memory>

#include "../scenario.hpp"
#include "fxworld.hpp"

FxUnit to_fx(const Unit& u);
FRect to_fx(const Rect& r);
// 浮点地形（已盖好建筑）→ 定点地形；同一张地形、同一版本只建一次
std::shared_ptr<FxTerrain> fx_terrain(const std::shared_ptr<Terrain>& t);
// jitter_seed > 0：每个单位的起点在 x、y 上各随机挪 −1/0/+1 个 Q12 格点（噪声带实验）
int run_scenario_fx(const Scenario& sc, const std::filesystem::path& out_csv, std::shared_ptr<Terrain> terrain,
                    int jitter_seed = 0);
