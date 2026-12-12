"""Compare sim_cpp outputs with the reference SHA-256 manifests in portable/reference/.

    py -3.12 sim_cpp/tools/check_hashes.py <output dir> sim_cpp/portable/reference/scenarios_float.sha256

Each manifest line is "<sha256>  <relative path>", the format of `sha256sum`. Files listed in the
manifest but missing from the output dir are skipped (for example after `run --map Flat64`), so the
check needs only this repository: no in-game recordings. Exit code 1 if any present file differs.
"""
import hashlib
import sys
from pathlib import Path


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    out, manifest = Path(sys.argv[1]), Path(sys.argv[2])
    same, differ, missing = 0, [], 0
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        want, rel = line.split(maxsplit=1)
        f = out / rel.lstrip("*")
        if not f.exists():
            missing += 1
            continue
        if sha256(f) == want:
            same += 1
        else:
            differ.append(rel)
    print(f"{same} / {same + len(differ)} identical ({missing} listed files not in {out})")
    for rel in differ:
        print("  differs:", rel)
    sys.exit(1 if differ or same == 0 else 0)


if __name__ == "__main__":
    main()
