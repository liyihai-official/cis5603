// 世界与每 loop 的更新：sc2_pathing/sim/world.py 的移植（第一阶段：平地 + 矩形障碍，逐对检查的直接版本）。
// 规则和常数的来源、含义见 Python 版文件头和 sc2_pathing/REPORT_CONTEXT.md 第 5 节。
// Python 版的空间网格、候选对共用、休眠等优化都已证明和逐对检查逐位相同，这里先写直接版本求正确，之后再加优化。
#pragma once
#include <map>
#include <memory>
#include <string>
#include <vector>

#include "grid.hpp"
#include "pathing.hpp"
#include "terrain.hpp"

// 只影响速度、不影响结果的优化开关（运行时可关，方便 A/B 和排错）。全部开 / 全部关的输出逐位相同
struct Opt {
    bool grid = true;          // 碰撞对、看路、锁定、到达判定只查附近（空间网格）
    bool share_pairs = true;   // 候选对 7 轮共用（余量 SHARED_MARGIN，单位移动过多当场重找）
    bool across_loops = true;  // 候选对跨 loop 复用（同一条规则）
    bool static_memo = true;   // 地形 / 矩形推出按位置记忆化
    bool wall_cache = true;    // 地形墙列表按查询方框缓存
};
extern Opt g_opt;

namespace cfg {   // 和 sim/world.py 的常数保持一致（改那边要同步改这里）
constexpr int LOOPS_PER_GAME_SECOND = 16;
constexpr double FORMATION_MAX_SIDE = 6.0;
constexpr double LOOKAHEAD = 2.5;
constexpr int LOOKAHEAD_ITERS = 6;
constexpr double RETURN_DIST = 1.1;
constexpr int RETURN_DELAY = 2;
constexpr int GIVE_UP_LOOPS = 260;
constexpr double PROGRESS_EPS = 0.25;
constexpr int REPLAN_EVERY = 8;
constexpr int RELAX_ITERS = 3;
constexpr int HARD_ITERS = 4;
constexpr double WALL_SLOP = 1.0 / 16;
constexpr double RECT_SLOP = 0.0;
constexpr double HOLD_SLOP = 1.0 / 16;
constexpr double SAME_DIR_COS = 0.4;
constexpr double PRESS_SLOP = 1.0 / 16;
constexpr double SAME_DIR_REAR = 0.5;
constexpr double MOVER_SLOP = 1.0 / 16;
constexpr bool ARRIVED_RETURN = false;
constexpr int DETOUR_FLIP = 16;
constexpr double ARRIVAL_K = 1.2;
constexpr double FLEE_DIST = 5.0;
constexpr double ACQUIRE_RANGE = 6.0;
constexpr double KEEP_RANGE = 6.2;
constexpr int FLEE_DELAY = 10;
constexpr int ENEMY_WAIT = 130;
constexpr int ENEMY_WAIT_GAP = 8;
constexpr bool CORRIDOR_REUSE = true;
constexpr double PAIR_MARGIN = 1.0;     // 空间网格的余量（只影响速度）
constexpr double SHARED_MARGIN = 1.5;   // 共用候选对的余量；单位离建表位置超过 (SHARED − PAIR)/2 就重找
}  // namespace cfg

enum class State { Idle, Move, Hold, Return };

struct Unit {
    int id = 0;
    std::string tag, type;
    int owner = 1;
    double r = 0, v = 0;          // 半径；每 loop 速度 = 格/游戏秒 ÷ 16
    int pp = 0;                   // AlliedPushPriority
    bool unarmed = false;
    double x = 0, y = 0;
    State state = State::Idle, base_state = State::Idle;
    bool has_goal = false;
    Pt goal{0, 0};
    std::vector<Pt> path;
    int cmd = -1;                 // -1 = Python 的 None
    bool converge = false;
    Pt home{0, 0};
    bool leash = true;
    bool pushed = false, pressed = false;
    double budget = 0;
    int unpushed = 0;
    double best = 0;              // 初始化时设为 inf
    int stuck = 0, since_plan = 0;
    double dx = 0, dy = 0;
    double px = 0, py = 0;
    double detour_side = 0;       // 0 = None，否则 +1 / -1
    double moved = 0;
    int blocked = 0, still = 0;
    bool eblock = false;
    int ewait = 0, ewait_gap = 0, acq = 0;
    Unit* target = nullptr;
    Unit* flee_src = nullptr;
    bool has_flee_dir = false;
    double fdx = 0, fdy = 0;
    double ax = 0, ay = 0;                // 候选对建表时的位置
    bool has_s = false;                   // 地形推出记忆：上次在 (sx, sy) 推出时没动
    double sx = 0, sy = 0;
    std::shared_ptr<Corridor> corridor;   // 上次完整 A* 的走廊（真实地形）
    bool has_ckey = false;                // 走廊键 (终点, 半径, 地图版本)；任何一项变了走廊就作废
    Pt ckey_goal{0, 0};
    double ckey_r = 0;
    int ckey_ver = 0;

    bool moving() const { return state == State::Move || state == State::Return; }
};

class World {
public:
    // terrain 为空 = 平地 + 矩形障碍（可见图寻路）；否则用真实地形的导航网格
    World(std::vector<Unit> units, std::vector<Rect> rects, Rect bounds, std::shared_ptr<Terrain> terrain = nullptr);
    void move(const std::vector<int>& ids, double tx, double ty);
    void hold(const std::vector<int>& ids);
    void step();
    // 和 Python World.add_unit 相同（真实地形上先挪到可走处，再做一次推出）。只能在开始模拟前调用：
    // units 扩容会让单位之间的指针（target / flee_src）失效
    Unit& add_unit(double r, double speed, int owner, double x, double y);

    int loop = 0;
    std::vector<Unit> units;      // 按 id 排序，id = 下标；模拟开始后不再增删，指针稳定
    long long pair_rebuilds = 0;  // 共用候选对因单位移动过多而重找的次数（统计用）

private:
    void advance(Unit& u);
    bool blocks(const Unit& u, const Unit& o) const;
    bool look_ahead(const Unit& u, double side, Pt& out);
    void arrive(Unit& u);
    void resolve(Unit& a, Unit& b, bool hard_only);
    static double slop(const Unit& mover);
    static void push_out(Unit& mover, const Unit& other, double R);
    static void push(Unit& a, Unit& b, double dx, double dy, double d, double R, double wa);
    void static_(Unit& u);
    void static_memo(Unit& u);
    void arrival_chain();
    void progress();
    void acquire();
    void return_home();
    void build_grid(SpatialGrid& g, const std::vector<int>& ids, double margin);
    void build_pairs(double margin);
    bool pairs_need_rebuild() const;

    std::vector<Rect> rects_;
    Rect bounds_;
    std::shared_ptr<Terrain> terrain_;
    Pathfinder pf_;
    int cmd_ = 0;
    std::map<int, int> group_size_;
    double maxr_ = 0;
    SpatialGrid grid_;                         // 碰撞后：到达判定
    std::map<int, SpatialGrid> owner_grid_;    // 碰撞后，按阵营分开：锁定只查其他阵营（没有敌军时不用搜）
    SpatialGrid static_grid_;                  // 本 loop 开始时的静止单位：看路
    std::vector<int> new_static_;              // 本 loop 移动阶段刚到达而变静止的单位
    std::vector<std::pair<int, int>> pairs_;   // 候选碰撞对，按 (i, j) 顺序
    bool pairs_valid_ = false;
    std::vector<int> scratch_, scratch2_, scratch3_, la_near_;
};
