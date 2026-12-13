"""Build the project page into a static folder (default: _site/).

    python web/build.py [--out _site]

Needs Python 3.10+ with Jinja2 and Pygments (both come with Sphinx: pip install -r docs/requirements.txt).
The figures are drawn from the result files in this repository and the code excerpts are cut from the
sources at build time, so the page always matches the commit it was built from. The documentation is
built separately with Sphinx into <out>/docs/en and <out>/docs/zh (see .github/workflows/pages.yml).
"""
import argparse
import hashlib
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

import figures
import replays
import snippets

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
REPO_URL = "https://github.com/liyihai-official/cis5603"
SITE_URL = "https://cis5603.liyihai.com"


def git_ref():
    sha = os.environ.get("GITHUB_SHA")
    if not sha:
        try:
            sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True,
                                 check=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            sha = ""
    return sha or "main"


def asset_version():
    """Short hash of the static files, so browsers fetch new CSS / JS after a change."""
    h = hashlib.sha256()
    for p in sorted((HERE / "static").rglob("*")):
        if p.is_file():
            h.update(p.read_bytes())
    return h.hexdigest()[:10]


def count_lines(*globs):
    files = [p for g in globs for p in REPO.glob(g) if p.is_file()]
    return len(files), sum(len(p.read_text(encoding="utf-8-sig", errors="replace").splitlines()) for p in files)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(REPO / "_site"))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    ref = git_ref()
    nav_svg, nav_info = figures.navmesh()
    figs = {k: fn() for k, fn in figures.ALL.items()}
    figs["navmesh"] = nav_svg
    code = {k: snippets.render(k, ref, REPO_URL) for k in snippets.SNIPPETS}

    stats = {
        "py_sim": count_lines("sc2_pathing/sim/*.py"),
        "py_tools": count_lines("sc2_pathing/*.py"),
        "cpp_float": count_lines("sim_cpp/src/*.cpp", "sim_cpp/src/*.hpp"),
        "cpp_fx": count_lines("sim_cpp/src/fx/*.cpp", "sim_cpp/src/fx/*.hpp"),
        "scenarios": len(list(REPO.glob("sc2_pathing/port_data/scenarios/*.json"))),
        "patch_parallel": count_lines("lg_lacam_parallel/lg-parallel.patch")[1],
        "patch_profiling": count_lines("lg_lacam_parallel/lg-profiling.patch")[1],
    }

    # static files first: the simulator replays are written next to them
    assets = out / "assets"
    if assets.exists():
        shutil.rmtree(assets)
    shutil.copytree(HERE / "static", assets)
    replay_info = replays.build(assets)

    env = Environment(loader=FileSystemLoader(HERE / "templates"), autoescape=False, undefined=StrictUndefined,
                      trim_blocks=True, lstrip_blocks=True)
    ctx = dict(
        fig=figs, code=code, nav=nav_info, replays=replay_info, p1=figures.part1_numbers(), stats=stats,
        repo=REPO_URL, site=SITE_URL, ref=ref, short_ref=ref[:7],
        tree=f"{REPO_URL}/tree/{ref}", blob=f"{REPO_URL}/blob/{ref}",
        built=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        asset_v=asset_version(),
    )
    for name in ("index.html", "404.html"):
        (out / name).write_text(env.get_template(name).render(**ctx), encoding="utf-8")

    print(f"wrote {out / 'index.html'} (ref {ref[:7]}; mesh: {nav_info})")


if __name__ == "__main__":
    main()
