"""Code excerpts shown on the project page.

Each excerpt is cut from the repository at build time between two patterns, so it never drifts from
the code; its GitHub link carries the commit and the exact line range. Lines of a .patch file lose their
leading "+". Highlighting is done by Pygments with CSS classes (colours live in style.css).
"""
import re
from html import escape
from pathlib import Path

from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import CppLexer, PythonLexer

REPO = Path(__file__).resolve().parents[1]

# name: (file, first-line pattern, last-line pattern, lexer[, extra lines after the last match])
SNIPPETS = {
    "batch": ("lg_lacam_parallel/lg-parallel.patch", r"// plan the pending batch, then commit it",
              r"^\+  \};$", CppLexer),
    "shuffle": ("lg_lacam_parallel/lg-parallel.patch", r"// expand, in random order\.",
                r"std::swap\(C\[k\], C\[rng", CppLexer, 1),
    "dist": ("sc2_pathing/sim/navmesh.py", r"^def _dist\(a, b\):", r"return math\.sqrt", PythonLexer),
    "fx": ("sim_cpp/src/fx/fx.hpp", r"^// n / d，四舍五入", r"^inline q mul3", CppLexer),
    "colored": ("sim_cpp/src/fx/fxworld.cpp", r"^void FxWorld::collide_pass", r"^}$", CppLexer),
}


def cut(name):
    path, first, last = SNIPPETS[name][:3]
    extra = SNIPPETS[name][4] if len(SNIPPETS[name]) > 4 else 0
    lines = (REPO / path).read_text(encoding="utf-8-sig").splitlines()
    a = next(i for i, s in enumerate(lines) if re.search(first, s))
    b = next(i for i in range(a, len(lines)) if re.search(last, lines[i])) + extra
    body = lines[a:b + 1]
    if path.endswith(".patch"):
        body = [s[1:] if s.startswith("+") else s for s in body]
    # drop the common indentation
    ind = min((len(s) - len(s.lstrip(" ")) for s in body if s.strip()), default=0)
    body = [s[ind:] for s in body]
    return path, a + 1, b + 1, "\n".join(body)


def code_lines(html, plain):
    """Wrap each source line in its own block so that long lines wrap with a hanging indent
    (the continuation sits two characters right of the line's own indentation) instead of scrolling.
    `html` is Pygments output without wrapping: flat <span class="..">…</span> tokens, possibly spanning
    lines (docstrings); a span left open at the end of a line is closed there and reopened on the next."""
    out, carry = [], None
    hl, pl = html.split("\n"), plain.split("\n")
    assert len(hl) == len(pl), (len(hl), len(pl))
    for h, p in zip(hl, pl):
        if carry:
            h = carry + h
        opens = re.findall(r'<span class="[^"]*">', h)
        carry = opens[-1] if h.count("<span") > h.count("</span>") else None
        if carry:
            h += "</span>"
        indent = len(p) - len(p.lstrip(" "))
        out.append(f'<span class="l" style="--i:{indent}ch">{h if p.strip() else " "}</span>')
    return "".join(out)


def render(name, ref, repo_url):
    path, a, b, code = cut(name)
    lexer = SNIPPETS[name][3]()
    html = highlight(code, lexer, HtmlFormatter(nowrap=True)).rstrip("\n")
    url = f"{repo_url}/blob/{ref}/{path}#L{a}-L{b}"
    return (f'<div class="excerpt"><div class="excerpt-head"><a href="{url}"><code>{escape(path)}</code>'
            f'<span class="lines">L{a}–{b}</span></a></div><pre class="wrap"><code>{code_lines(html, code)}</code></pre></div>')
