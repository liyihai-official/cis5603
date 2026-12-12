r"""
确定性测试：同一场景在两个独立的 Python 进程里各跑一次，逐 loop 位置的哈希必须完全相同。
（锁步联网的前提：同样的初始状态 + 同样的指令 → 逐位相同的结果）

用法：py -3.12 sc2_pathing\sim_determinism.py
"""

import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CASES = ["hold_push_s11", "form_zergling_6x4_sp1.4_s11", "idle_push_s11", "cross_speed_s11", "eidle_choke_mine_s11", "eblock_3ht_s11",
         "trip_ThunderbirdLE_zergling_133_138_68_62_s11"]

CHILD = r"""
import hashlib, sys
sys.path.insert(0, sys.argv[1])
from pathlib import Path
from sim.scenario import load, build
stem = Path(sys.argv[2])
meta, truth, info = load(stem)
w, _, _ = build(meta, info)
h = hashlib.sha256()
while w.loop < meta["end_loop"]:
    w.step()
    for u in w.units:
        h.update(f"{w.loop},{u.id},{u.x.hex()},{u.y.hex()},{u.state};".encode())
print(h.hexdigest())
"""


def main():
    ok = True
    for case in CASES:
        metas = sorted(list((ROOT / "data_groups").glob(f"{case}_*_meta.json")) +
                       list((ROOT / "data_enemy").glob(f"{case}_*_meta.json")))
        if not metas:
            print(f"{case}: 没有数据，跳过")
            continue
        stem = str(metas[0])[: -len("_meta.json")]
        hs = [subprocess.run([sys.executable, "-c", CHILD, str(ROOT), stem], capture_output=True, text=True,
                             check=True).stdout.strip() for _ in range(2)]
        same = hs[0] == hs[1]
        ok &= same
        print(f"{case:32s} {'一致' if same else '不一致!'}  {hs[0][:16]}  {hs[1][:16]}")
    print("全部一致" if ok else "存在不一致")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
