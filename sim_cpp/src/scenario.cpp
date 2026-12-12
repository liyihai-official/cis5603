#include "platform.hpp"
#include "scenario.hpp"

#include <cstdio>
#include <fstream>
#include <map>
#include <sstream>
#include <stdexcept>

#include "json.hpp"

namespace fs = std::filesystem;

namespace {
Rect to_rect(const json::Value& v) { return {v[0].num, v[1].num, v[2].num, v[3].num}; }
}  // namespace

Scenario load_scenario(const fs::path& file) {
    std::ifstream in(file, std::ios::binary);
    if (!in) throw std::runtime_error("cannot open " + file.u8string());
    std::stringstream ss;
    ss << in.rdbuf();
    std::string text = ss.str();
    json::Value j = json::parse(text);
    Scenario sc;
    sc.name = j["name"].str;
    sc.map = j["map"].str;
    sc.reference = j["reference"].str;
    sc.bounds = to_rect(j["bounds"]);
    for (const auto& r : j["rects"].arr) sc.rects.push_back(to_rect(r));
    sc.start_loop = int(j["start_loop"].num);
    sc.end_loop = int(j["end_loop"].num);
    for (const auto& ju : j["units"].arr) {
        Unit u;
        u.id = int(ju["id"].num);
        u.tag = ju["tag"].str;
        u.type = ju["type"].str;
        u.r = ju["radius"].num;
        u.v = ju["speed"].num / cfg::LOOPS_PER_GAME_SECOND;   // Python: utype.speed / LOOPS_PER_GAME_SECOND
        u.pp = int(ju["allied_pp"].num);
        u.unarmed = ju["unarmed"].b;
        u.owner = int(ju["owner"].num);
        u.x = ju["x"].num;
        u.y = ju["y"].num;
        sc.units.push_back(u);
    }
    for (const auto& jc : j["commands"].arr) {
        Command c;
        c.loop = int(jc["loop"].num);
        c.move = jc["kind"].str == "move";
        for (const auto& id : jc["ids"].arr) c.ids.push_back(int(id.num));
        if (c.move) {
            c.tx = jc["target"][0].num;
            c.ty = jc["target"][1].num;
        }
        sc.commands.push_back(c);
    }
    return sc;
}

std::shared_ptr<Terrain> get_terrain(const fs::path& maps_dir, const std::string& map) {
    static std::map<std::string, std::shared_ptr<Terrain>> cache;
    auto it = cache.find(map);
    if (it != cache.end()) return it->second;
    auto t = Terrain::from_file(maps_dir / fs::u8path(map + ".txt"));
    cache[map] = t;
    return t;
}

int run_scenario(const Scenario& sc, const fs::path& out_csv, std::shared_ptr<Terrain> terrain) {
    World w(sc.units, sc.rects, sc.bounds, std::move(terrain));
    w.loop = sc.start_loop;
    fs::create_directories(out_csv.parent_path());
    FILE* f = platform::open_write(out_csv);
    if (!f) throw std::runtime_error("cannot write " + out_csv.u8string());
    std::fputs("loop,tag,x,y\n", f);
    size_t ci = 0;
    int steps = 0;
    while (w.loop < sc.end_loop) {
        // 和 sim/scenario.py 一样：step 之前下达所有 loop ≤ 当前 loop 的指令（按导出顺序）
        while (ci < sc.commands.size() && sc.commands[ci].loop <= w.loop) {
            const Command& c = sc.commands[ci++];
            if (c.move) w.move(c.ids, c.tx, c.ty);
            else w.hold(c.ids);
        }
        w.step();
        ++steps;
        for (const Unit& u : w.units) std::fprintf(f, "%d,%s,%.17g,%.17g\n", w.loop, u.tag.c_str(), u.x, u.y);
    }
    std::fclose(f);
    return steps;
}
