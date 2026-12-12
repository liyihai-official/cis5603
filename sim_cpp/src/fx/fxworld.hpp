// 定点版世界：规则和 world.hpp / sc2_pathing/sim/world.py 完全相同，数值全部是 Q12 整数（1 = 1/4096 格）。
// 小数常数改成整数或精确分数：1/16 = 256，小狗半径 0.375 = 1536，LOOKAHEAD 2.5 = 10240，
// 0.4（同向余弦）→ 5·点积 ≥ 2·|a||b|，1.2（到达半径系数）→ 6/5，0.3（被堵判定）→ 10·移动 < 3·速度。
//
// 并行（OpenMP，g_par.threads > 1）。两类阶段：
//   1. 结果和串行逐位相同的阶段：
//      - 移动（advance）：每个单位独立推进，看路只看本 loop 开始时静止的单位；串行版里"本 loop 刚到达的
//        低 id 单位"也会挡路，这种情况先推测执行、再按 id 顺序检查，确实受影响的单位恢复原状串行重算（很少发生）
//        （检查本身也先并行判断，只从第一个需要重算的单位开始串行）
//      - 候选碰撞对的查找（按锚点定义、局部更新，见 fxworld.cpp 的"候选碰撞对"一节）、每轮之后的地形 / 矩形推出、
//        放弃判定、归位、锁定（没有"没武器"单位时，三步合成一个循环）、到达链的候选筛选和"一定到达"的预判
//      - 各种网格、锚点格子、方块的建立：两级并行的稳定计数排序（fxpar.hpp），和串行排序逐位相同；
//        方块内容跨轮保留，每轮只挪换了方块的单位
//   2. 碰撞解析：串行版按全局 (i, j) 顺序逐对推（Gauss–Seidel），依赖链长度和单位数同阶，没法在保持顺序的前提下并行。
//      g_par.colored = true 时改用"分块着色"顺序：每一轮按单位当前位置把世界切成方块（边长见 assign_blocks，
//      大于候选对当前最大距离的 2 倍），按 (bx 奇偶, by 奇偶) 分 4 色；同色方块涉及的单位互不相交，可以同时处理；
//      方块内按 (i, j) 顺序，颜色按 0~3 依次。顺序只取决于位置和最大半径：和线程数、候选对余量、重建时机都无关。
//      它和全局顺序不同，是一次模型变化；集合比较显示准确度不变（sim_cpp/README.md 第五阶段）。
#pragma once
#include <map>
#include <memory>
#include <string>
#include <vector>

#include "../world.hpp"   // Opt / g_opt、State
#include "fx.hpp"
#include "fxgrid.hpp"
#include "fxpar.hpp"
#include "fxpath.hpp"
#include "fxterrain.hpp"

namespace fxcfg {
using fx::q;
constexpr q FORMATION_MAX_SIDE = 6 * fx::ONE;
constexpr q LOOKAHEAD = 10240;            // 2.5
constexpr int LOOKAHEAD_ITERS = 6;
constexpr q RETURN_DIST = 4506;           // 1.1（4505.6 四舍五入）
constexpr int RETURN_DELAY = 2;
constexpr int GIVE_UP_LOOPS = 260;
constexpr q PROGRESS_EPS = 1024;          // 0.25
constexpr int REPLAN_EVERY = 8;
constexpr int RELAX_ITERS = 3;
constexpr int HARD_ITERS = 4;
constexpr q WALL_SLOP = 256;              // 1/16
constexpr q RECT_SLOP = 0;
constexpr q HOLD_SLOP = 256;
constexpr q PRESS_SLOP = 256;
constexpr q MOVER_SLOP = 256;
constexpr bool ARRIVED_RETURN = false;
constexpr int DETOUR_FLIP = 16;
constexpr q FLEE_DIST = 5 * fx::ONE;
constexpr q ACQUIRE_RANGE = 6 * fx::ONE;
constexpr q KEEP_RANGE = 25395;           // 6.2（25395.2）
constexpr int FLEE_DELAY = 10;
constexpr int ENEMY_WAIT = 130;
constexpr int ENEMY_WAIT_GAP = 8;
constexpr q DETOUR_GAP = 205;             // 0.05（204.8）
constexpr q ARRIVE_GAP = 205;             // 0.05
constexpr q PAIR_MARGIN = fx::ONE;        // 1.0（只影响速度）
constexpr q SHARED_MARGIN = 6144;         // 1.5（共用候选对的默认余量；只影响速度，可用 FxPar::shared_margin 改）
// 分块着色的方块边长 = 2·(2·最大半径 + 2·BLOCK_MARGIN − PAIR_MARGIN) + 1/4096（推导见 FxWorld::assign_blocks）。
// BLOCK_MARGIN 是候选对余量允许的上限（固定的模型常数）：方块只取决于它和最大半径，调候选对余量（速度参数）不改变结果
constexpr q BLOCK_MARGIN = 2 * fx::ONE;
static_assert(SHARED_MARGIN <= BLOCK_MARGIN && PAIR_MARGIN <= BLOCK_MARGIN, "block size must cover the pair margin");
}  // namespace fxcfg

struct FxPar {
    int threads = 1;        // OpenMP 线程数；1 = 串行
    int min_units = 1024;   // 单位少于这个数时整个 loop 串行（并行的固定开销大于收益；结果一样）
    bool profile = false;   // 分阶段计时，累加到 FxWorld::prof
    fx::q shared_margin = fxcfg::SHARED_MARGIN;   // 共用候选对的余量（只影响速度；必须在 PAIR_MARGIN ~ BLOCK_MARGIN 之间）
    bool local_pairs = true;   // 候选对局部更新（只重算走远的单位附近的表）；false = 有单位走远就整张重建。只影响速度
    int local_aff_frac = 4;    // 局部更新要重算的单位超过 1/这个数 时改做整张重建（整张重建还会把所有锚点一起重置，推迟下一次触发）
    int reanchor_div = 1;      // 触发局部更新时，离锚点超过 lim/这个数 的单位也一起重新锚定（1 = 只锚定必须的；实测 1 最好）
    int slot_pad = 4;          // 候选对数组里每个单位多留的空位（局部更新时原地改）
    bool colored = false;   // 碰撞解析用分块着色顺序（可并行，模型变化）；false = 全局 (i, j) 顺序
};
extern FxPar g_par;

// 内存布局（只影响速度）。碰撞阶段（7 轮碰撞解析 + 推出 + 候选对检查 + 分块）要读写的字段另存在紧凑的 FxHot 里（见下）；
// FxUnit 是每 loop 其余阶段用的：第 1 行位置 / 位移 / 半径 / 速度，第 2 行状态、阵营、目标、归位点，
// 第 3 行到达 / 放弃 / 归位 / 锁定的计数和标志，第 4 行锁定方向、路径、走廊；名字等放最后。
struct alignas(64) FxUnit {
    // ---- 缓存行 1 ----
    fx::q x = 0, y = 0;
    fx::q px = 0, py = 0;   // 本 loop 开始时的位置
    fx::q dx = 0, dy = 0;   // 本 loop 移动阶段的位移
    fx::q r = 0, v = 0;
    // ---- 缓存行 2 ----
    int owner = 1, pp = 0;
    State state = State::Idle, base_state = State::Idle;
    int id = 0;
    int cmd = -1;
    FPt goal, home;
    fx::q best = fx::BIG;
    // ---- 缓存行 3 ----
    int stuck = 0, ewait = 0, ewait_gap = 0, unpushed = 0, still = 0, acq = 0;
    bool pushed = false, eblock = false;   // 本 loop 被推过 / 被敌军挡过（碰撞阶段结束时从 FxHot 抄回来）
    bool converge = false, leash = true, unarmed = false;
    bool arrived_now = false;   // 本 loop 的移动阶段里到达（变成静止）
    bool has_flee_dir = false, has_ckey = false;
    FxUnit* target = nullptr;
    FxUnit* flee_src = nullptr;
    int since_plan = 0, detour_side = 0, blocked = 0;
    // ---- 缓存行 4 ----
    fx::q fdx = 0, fdy = 0;   // Q12 单位向量
    fx::q moved = 0;
    std::vector<FPt> path;
    std::shared_ptr<FxCorridor> corridor;
    // ---- 其余 ----
    FPt ckey_goal;
    fx::q ckey_r = 0;
    int ckey_ver = 0;
    std::string tag;
    bool moving() const { return state == State::Move || state == State::Return; }
};

// 碰撞阶段的热数据：每个单位正好一个 64 字节缓存行（FxUnit 里同样的字段散在两行、整个结构 320 字节）。
// Q12 数值用 int32 存，读出来立刻扩成 int64 再算（坐标不超过 ±2^28，构造时检查），所以和 int64 存的结果逐位相同。
// 每 loop：移动阶段之后从 FxUnit 抄进来（位置、位移、状态……，见 FxWorld::hot_in），7 轮碰撞 / 推出 / 候选对 / 分块
// 只读写这里，最后一轮推出之后把位置和两个标志抄回去（hot_out）。推出记忆、锚点、让路预算、pressed 只在这个阶段用，只存在这里。
struct alignas(64) FxHot {
    int32_t x = 0, y = 0;
    int32_t px = 0, py = 0;   // 本 loop 开始时的位置（push_out 用）
    int32_t dx = 0, dy = 0;   // 本 loop 移动阶段的位移
    int32_t r = 0, v = 0;
    int32_t budget = 0;       // 本 loop 还能让出的距离（闲置友军给移动单位让路）
    int32_t sx = 0, sy = 0;   // 推出记忆：上次推出没有挪动它时的位置
    int32_t ax = 0, ay = 0;   // 候选对锚点
    int32_t owner = 0;
    int16_t pp = 0;
    uint8_t state = 0;
    bool pushed = false, pressed = false, eblock = false, has_s = false;
    bool moving() const { return state == uint8_t(State::Move) || state == uint8_t(State::Return); }
    bool is(State s) const { return state == uint8_t(s); }
};
static_assert(sizeof(FxHot) == 64, "FxHot must be exactly one cache line");
class FxWorld {
public:
    FxWorld(std::vector<FxUnit> units, std::vector<FRect> rects, FRect bounds, std::shared_ptr<FxTerrain> terrain = nullptr);
    void move(const std::vector<int>& ids, fx::q tx, fx::q ty);
    void hold(const std::vector<int>& ids);
    void step();
    FxUnit& add_unit(fx::q r, fx::q v, int owner, fx::q x, fx::q y);   // 只能在模拟开始前调用
    unsigned long long state_hash() const;                              // 全部单位坐标的 FNV-1a（锁步比对用）

    int loop = 0;
    std::vector<FxUnit> units;
    // 候选对统计：整张重建次数、局部更新次数、局部更新里走远的单位总数 / 重算表的单位总数、槽装不下而整体重排的次数
    long long full_rebuilds = 0, local_updates = 0, local_far = 0, local_aff = 0, slot_relayouts = 0, anchor_relayouts = 0;
    long long blk_rebuilds = 0, blk_updates = 0, blk_moves = 0;   // 分块：整体重建次数、增量更新次数、增量挪动的单位总数
    long long repairs = 0;   // 并行移动阶段里需要串行重算的单位数（统计用）
    // 分阶段累计耗时（ms，g_par.profile 时）：静止网格、移动、候选对、碰撞、推出、碰撞后网格、到达链、放弃/归位/锁定。
    // 后面是细分（已经算在前面的项里）：整张重建的锚点网格、局部更新的标记 + 重新锚定、找邻居、写回连续数组、
    // 每轮分块（在"碰撞"里）、移动阶段按 id 顺序的检查（在"移动"里）、到达用的全体网格（在"到达链"里）
    // 最后两项是移动阶段里寻路（规划路线：A* / 走廊重算 + 漏斗）和看路（绕开静止单位）的 CPU 时间，各线程相加
    static constexpr int NPROF = 17;
    double prof[NPROF] = {};
    static constexpr const char* prof_names[NPROF] = {"sgrid",   "advance", "pairs",   "collide", "static", "grids",
                                                      "arrival", "rules",   "p.agrid", "p.mark",  "p.search", "p.write",
                                                      "blocks",  "a.walk",  "arr.grid", "a.plan", "a.look"};
    // 寻路统计（g_par.profile 时累计）：规划次数、其中完整 A* 的次数、走廊式重算的次数、A* 弹出的节点数、看路次数
    static constexpr int NPSTAT = 5;
    double pstat[NPSTAT] = {};

private:
    struct LaIter {   // 看路一次迭代：方向（Q12 单位向量）、前探距离、找到的最近挡路者的投影（Q24；没有 = BIG）
        fx::q ux, uy, reach;
        int64_t best_t;
    };
    struct Ctx {   // 每个线程自己的临时空间
        std::vector<int> nearby, q2, q3;
        const std::vector<int>* extra = nullptr;   // 看路时额外当作静止的单位（本 loop 刚到达的）
        std::vector<LaIter>* rec = nullptr;        // 记录看路迭代（推测执行时）
        std::vector<int>* arrived = nullptr;       // 到达时登记到这里
        double t_plan = 0, t_look = 0;              // 统计（g_par.profile）：本线程寻路、看路的 CPU 时间（ms）
        long long n_plan = 0, n_astar = 0, n_reuse = 0, n_pops = 0, n_look = 0;
    };
    struct Save {   // advance 会改的字段（推测执行失败时恢复）
        std::vector<FPt> path;
        std::shared_ptr<FxCorridor> corridor;
        bool has_ckey = false, leash = true;
        FPt ckey_goal, goal, home;
        fx::q ckey_r = 0, x = 0, y = 0;
        int ckey_ver = 0, since_plan = 0, detour_side = 0, blocked = 0, unpushed = 0;
        State state = State::Idle, base_state = State::Idle;
    };

    struct AEnt {   // 锚点格子里的一项：锚点、id、半径（找候选只扫这些连续的项，不用去读单位本身；16 字节）
        int32_t x, y, id, r;
    };

    void advance(FxUnit& u, Ctx& c);
    void advance_parallel();
    bool needs_repair(const FxUnit& u, const int* arrived, int cnt) const;
    bool blocks(const FxUnit& u, const FxUnit& o) const;
    bool look_ahead(const FxUnit& u, int side, FPt& out, Ctx& c);
    void arrive(FxUnit& u, Ctx& c);
    void resolve(FxHot& a, FxHot& b, bool hard_only);
    static fx::q slop(const FxHot& m);
    static void push_out(FxHot& mover, const FxHot& other, fx::q R);
    static void push(FxHot& a, FxHot& b, fx::q dx, fx::q dy, fx::q d, fx::q R, fx::q wa);
    void static_(fx::q& x, fx::q& y, fx::q r);
    void static_memo(FxHot& h);
    void hot_in(int i);
    void hot_out(int i);
    void check_range(const FxUnit* only = nullptr) const;   // only：只检查这一个单位（add_unit 用）
    char arrival_candidate(const FxUnit& u) const;
    void arrival_chain();
    void rules();
    void progress_one(FxUnit& u);
    void acquire_one(FxUnit& o, Ctx& c);
    void return_home_one(FxUnit& u);
    void build_grid(FxGrid& g, const int* ids, int n, fx::q margin);
    void build_owner_grids();
    void full_pairs(fx::q margin);
    bool local_pairs(fx::q margin, const std::vector<int>& far);
    int list_for(int a, fx::q margin, std::vector<int>& out) const;
    void layout_compact();
    void alayout(bool reanchor);
    void blk_geom();
    int block_of(const FxHot& h) const;
    void ainsert(int c, const AEnt& e);
    int acell(fx::q x, fx::q y) const;
    int nthreads() const { return par_ ? g_par.threads : 1; }
    bool find_far();
    char far_level(const FxHot& h) const;
    void collide_pass(bool hard);
    void assign_blocks();
    void blk_rebuild();
    void blk_colors();
    Ctx& ctx();

    std::vector<FRect> rects_;
    FRect bounds_;
    std::shared_ptr<FxTerrain> terrain_;
    FxPathfinder pf_;
    int cmd_ = 0;
    std::vector<fx::q> cmd_sqrtn_;   // 每条移动指令的 √(组里单位数)，Q12（到达半径用）
    fx::q maxr_ = 0;
    bool any_unarmed_ = false;
    int n_owners_ = 0;
    std::vector<int> owners_seen_;
    std::vector<char> arr_cand_;
    bool par_ = false;   // 本 loop 是否并行（线程数 > 1、开了空间网格、单位数 ≥ min_units）
    FxGrid grid_, static_grid_;
    std::map<int, FxGrid> owner_grid_;
    std::vector<int> new_static_;
    // 候选碰撞对：a 的候选 = 锚点距离 < 半径和 + 余量、id 比 a 大的单位（升序），存在连续数组里：
    // pflat_[poff_[a] .. poff_[a] + pcnt_[a])，区段容量 pcap_[a]（见 layout_compact）。全局顺序 = 按 a 升序遍历。
    // 整张重建时先按段（连续的一段 id）写进各段的缓冲区 chunk_buf_，再一次性排进 pflat_
    std::vector<int> pcnt_, pcap_, pflat_, pflat2_;
    std::vector<size_t> poff_, poff_part_, chunk_tot_;
    std::vector<std::vector<int>> chunk_buf_;
    int relocated_ = 0;
    // 锚点的格子（边长 2·maxr + 余量）：连续数组，格子 c 的项在 aent_[aoff_[c] .. aoff_[c] + acnt_[c])，容量 acap_[c]，
    // 格子内无序；局部更新时原地增删，装不下就把这个格子挪到数组末尾，挪得多了整体重排（alayout）
    fx::q acell_size_ = 0, acx0_ = 0, acy0_ = 0;
    int acnx_ = 0, acny_ = 0;
    std::vector<AEnt> aent_, asrc_;
    std::vector<FxHot> hot_;   // 碰撞阶段的热数据（见 FxHot），下标 = id
    std::vector<int> aoff_, acnt_, acap_, astart_, aitems_, apart_;
    int arelocated_ = 0;
    std::vector<int> acell_of_;
    std::vector<char> far_, amark_, ovf_;
    std::vector<int> far_list_, aff_, mcells_, old_cell_, new_cell_;
    bool pairs_valid_ = false;
    // 分块着色：方块里的单位（升序）存在连续数组里，方块 b 在 bunits_[boff_[b] .. boff_[b] + bcnt_[b])，容量 bcap_[b]；
    // bcur_[i] = 单位 i 现在登记在哪个方块。blk_of_[i] = 按当前位置应在的方块（移动、推出的并行循环里顺便算好）。
    // 每轮只挪换了方块的单位（二分插入，保持升序）；换的多了整体重建。color_blocks_[c] = 颜色 c 的非空方块
    fx::q blk_size_ = 0, blk_x0_ = 0, blk_y0_ = 0;
    int blk_nx_ = 0, blk_ny_ = 0;
    bool blk_valid_ = false, colored_ = false;
    int brelocated_ = 0;
    std::vector<int> boff_, bcnt_, bcap_, bunits_, bcur_, blk_of_, bchanged_;
    std::vector<int> color_blocks_[4];
    fxpar::BucketSort sort_;
    std::vector<int> scratch_, part_;
    std::vector<int> own_cell_, own_start_, own_items_;
    std::vector<Ctx> ctx_;
    std::vector<Save> save_;
    std::vector<std::vector<LaIter>> la_rec_;
    std::vector<char> was_moving_, arr_flag_;
    std::vector<int> spec_arr_;
};
