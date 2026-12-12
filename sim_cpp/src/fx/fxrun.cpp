#include "../platform.hpp"
#include "fxrun.hpp"

#include <cstdio>
#include <map>
#include <stdexcept>

#include "../pyrandom.hpp"

using namespace fx;

FxUnit to_fx(const Unit& u) {
    FxUnit f;
    f.id = u.id;
    f.tag = u.tag;
    f.owner = u.owner;
    f.r = from_double(u.r);
    f.v = from_double(u.v);   // u.v = 格/游戏秒 ÷ 16，已经是每 loop
    f.pp = u.pp;
    f.unarmed = u.unarmed;
    f.x = from_double(u.x);
    f.y = from_double(u.y);
    return f;
}

FRect to_fx(const Rect& r) { return {from_double(r.x0), from_double(r.y0), from_double(r.x1), from_double(r.y1)}; }

std::shared_ptr<FxTerrain> fx_terrain(const std::shared_ptr<Terrain>& t) {
    static std::map<const Terrain*, std::pair<int, std::shared_ptr<FxTerrain>>> cache;
    auto it = cache.find(t.get());
    if (it != cache.end() && it->second.first == t->version) return it->second.second;
    auto f = std::make_shared<FxTerrain>(t);
    cache[t.get()] = {t->version, f};
    return f;
}

int run_scenario_fx(const Scenario& sc, const std::filesystem::path& out_csv, std::shared_ptr<Terrain> terrain,
                    int jitter_seed) {
    std::vector<FxUnit> us;
    for (const Unit& u : sc.units) us.push_back(to_fx(u));
    if (jitter_seed > 0) {
        PyRandom rng{uint32_t(jitter_seed)};
        for (FxUnit& u : us) {
            u.x += q(rng.getrandbits(32) % 3) - 1;
            u.y += q(rng.getrandbits(32) % 3) - 1;
        }
    }
    std::vector<FRect> rects;
    std::shared_ptr<FxTerrain> ft;
    if (terrain) {
        // 和浮点版 World 的构造一样：建筑盖进导航网格（之后的碰撞、寻路都由地形处理）
        if (!sc.rects.empty()) terrain->set_rects(sc.rects);
        ft = fx_terrain(terrain);
    } else {
        for (const Rect& r : sc.rects) rects.push_back(to_fx(r));
    }
    FxWorld w(std::move(us), std::move(rects), to_fx(sc.bounds), ft);
    w.loop = sc.start_loop;
    std::filesystem::create_directories(out_csv.parent_path());
    FILE* f = platform::open_write(out_csv);
    if (!f) throw std::runtime_error("cannot write " + out_csv.u8string());
    std::fputs("loop,tag,x,y\n", f);
    size_t ci = 0;
    int steps = 0;
    while (w.loop < sc.end_loop) {
        while (ci < sc.commands.size() && sc.commands[ci].loop <= w.loop) {
            const Command& c = sc.commands[ci++];
            if (c.move) w.move(c.ids, from_double(c.tx), from_double(c.ty));
            else w.hold(c.ids);
        }
        w.step();
        ++steps;
        for (const FxUnit& u : w.units)
            std::fprintf(f, "%d,%s,%.17g,%.17g\n", w.loop, u.tag.c_str(), to_double(u.x), to_double(u.y));
    }
    std::fclose(f);
    return steps;
}
