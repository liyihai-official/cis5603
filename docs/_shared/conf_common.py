"""Sphinx settings shared by the English (docs/en) and Chinese (docs/zh) documentation.

Each language has its own source tree with the same page names, so the language switch in the sidebar
can link a page to its counterpart. Build both with:

    sphinx-build -b html docs/en _site/docs/en
    sphinx-build -b html docs/zh _site/docs/zh
"""
import os
import re
import subprocess
import sys
from pathlib import Path

SHARED = Path(__file__).resolve().parent
REPO = SHARED.parents[1]
REPO_URL = "https://github.com/liyihai-official/cis5603"
SITE_URL = "https://cis5603.liyihai.com"

# The Python reference simulator is documented from its source (sc2_pathing/sim/).
sys.path.insert(0, str(REPO / "sc2_pathing"))


def _ref():
    sha = os.environ.get("GITHUB_SHA")
    if not sha:
        try:
            sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True,
                                 check=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            sha = ""
    return sha or "main"


REF = _ref()

FONTS = ("https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500"
         "&family=Noto+Serif+SC:wght@400;600&family=Source+Serif+4:ital,opsz,wght@0,8..60,400;0,8..60,600;"
         "1,8..60,400&display=swap")

SERIF = '"Source Serif 4", "Source Serif Pro", "Noto Serif SC", Georgia, "Songti SC", "SimSun", serif'
MONO = '"IBM Plex Mono", ui-monospace, "SFMono-Regular", Menlo, Consolas, monospace'


def _verbatim_docstring(app, what, name, obj, options, lines):
    """The simulator's docstrings are plain Chinese text, not reStructuredText: show them as written."""
    if not any(l.strip() for l in lines):
        return
    body = [".. container:: docstring-raw", "", "   .. code-block:: text", ""]
    body += ["      " + l if l.strip() else "" for l in lines]
    lines[:] = body + [""]


_CJK = r"[⺀-⿿　-〿぀-ヿ㐀-䶿一-鿿豈-﫿＀-￯]"
_CJK_BREAK = re.compile(rf"(?<={_CJK})[ \t]*\n[ \t]*(?={_CJK})")


def _is_cjk(ch):
    return bool(ch) and re.match(_CJK, ch) is not None


def _join_cjk(app, doctree, docname):
    """reStructuredText puts a space where a paragraph's source line breaks, and needs spaces around links;
    in Chinese both show up as stray gaps. Remove whitespace that sits between two CJK characters, also
    across the edge of a link or other inline element whose text starts or ends with a CJK character."""
    from docutils import nodes
    skip = (nodes.literal_block, nodes.literal, nodes.raw, nodes.comment)
    for node in list(doctree.findall(nodes.Text)):
        parent = node.parent
        if parent is None or isinstance(parent, skip):
            continue
        t = _CJK_BREAK.sub("", str(node))
        i = parent.index(node)
        # neighbours with visible text (an external link is followed by an empty target node)
        prev = next((s.astext() for s in reversed(parent.children[:i]) if s.astext()), "")
        nxt = next((s.astext() for s in parent.children[i + 1:] if s.astext()), "")
        stripped = t.lstrip(" \n")
        if prev and _is_cjk(prev[-1]) and stripped and _is_cjk(stripped[0]):
            t = stripped
        stripped = t.rstrip(" \n")
        if nxt and _is_cjk(nxt[0]) and stripped and _is_cjk(stripped[-1]):
            t = stripped
        if t != str(node):
            parent.replace(node, nodes.Text(t))


def _setup(app):
    app.connect("autodoc-process-docstring", _verbatim_docstring)
    app.connect("doctree-resolved", _join_cjk)


def configure(ns, lang):
    """Fill the namespace of a conf.py. `lang` is "en" or "zh"."""
    zh = lang == "zh"
    ns.update(
        project="cis5603",
        author="Yihai Li",
        copyright="2026, Yihai Li",
        language="zh_CN" if zh else "en",
        extensions=[
            "sphinx.ext.autodoc",
            "sphinx.ext.extlinks",
            "sphinx_copybutton",
        ],
        templates_path=[str(SHARED / "_templates")],
        html_static_path=[str(SHARED / "_static")],
        html_css_files=[FONTS, "custom.css"],
        html_favicon=str(SHARED / "_static" / "favicon.svg"),
        html_theme="furo",
        html_title="cis5603 · 文档" if zh else "cis5603 · Documentation",
        html_short_title="文档" if zh else "Docs",
        html_baseurl=f"{SITE_URL}/docs/{lang}/",
        html_copy_source=False,
        html_show_sourcelink=False,
        html_last_updated_fmt="%Y-%m-%d",
        html_context={"doc_lang": lang, "repo_url": REPO_URL},
        html_sidebars={"**": [
            "sidebar/brand.html", "sidebar/lang.html", "sidebar/search.html", "sidebar/scroll-start.html",
            "sidebar/navigation.html", "sidebar/scroll-end.html", "sidebar/variant-selector.html",
        ]},
        html_theme_options={
            "source_repository": REPO_URL,
            "source_branch": "main",
            "source_directory": f"docs/{lang}/",
            "top_of_page_buttons": ["view"],
            "footer_icons": [{
                "name": "GitHub", "url": REPO_URL, "class": "",
                "html": '<svg stroke="currentColor" fill="currentColor" stroke-width="0" viewBox="0 0 16 16">'
                        '<path fill-rule="evenodd" d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17'
                        '.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52'
                        '-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64'
                        '-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0'
                        ' 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87'
                        ' 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016'
                        ' 8c0-4.42-3.58-8-8-8z"></path></svg>',
            }],
            "light_css_variables": {
                "font-stack": SERIF,
                "font-stack--headings": SERIF,
                "font-stack--monospace": MONO,
                "color-brand-primary": "#1d1c1a",
                "color-brand-content": "#1c4f8a",
                "color-brand-visited": "#1c4f8a",
                "color-background-primary": "#fbfaf7",
                "color-background-secondary": "#f2f0ea",
                "color-background-hover": "#e9e6dd",
                "color-background-border": "#d8d4c9",
                "color-foreground-primary": "#1d1c1a",
                "color-foreground-secondary": "#4b4943",
                "color-foreground-muted": "#7b786f",
                "color-code-background": "#f2f0ea",
                "color-inline-code-background": "#efece4",
                "color-highlighted-background": "#f3e6c4",
                "color-admonition-title-background--note": "#e8eef6",
                "color-admonition-title--note": "#1c4f8a",
            },
            "dark_css_variables": {
                "font-stack": SERIF,
                "font-stack--headings": SERIF,
                "font-stack--monospace": MONO,
                "color-brand-primary": "#e7e4dc",
                "color-brand-content": "#8fb8ea",
                "color-brand-visited": "#8fb8ea",
                "color-background-primary": "#161614",
                "color-background-secondary": "#1f1e1b",
                "color-background-hover": "#2a2925",
                "color-background-border": "#3a3833",
                "color-foreground-primary": "#e7e4dc",
                "color-foreground-secondary": "#bdb9ae",
                "color-foreground-muted": "#8b877c",
                "color-code-background": "#1f1e1b",
                "color-inline-code-background": "#24231f",
            },
        },
        pygments_style="tango",
        pygments_dark_style="native",
        # links into the repository at the commit the docs were built from
        extlinks={
            "src": (f"{REPO_URL}/blob/{REF}/%s", "%s"),
            "tree": (f"{REPO_URL}/tree/{REF}/%s", "%s"),
        },
        # autodoc: numpy is only used to read exported game data, which is not in the repository
        autodoc_mock_imports=["numpy"],
        autodoc_member_order="bysource",
        autodoc_typehints="none",
        copybutton_prompt_text=r"^(\$ |PS> |> )",
        copybutton_prompt_is_regexp=True,
        exclude_patterns=["_build"],
        setup=_setup,
        rst_epilog=f"""
.. |repo| replace:: {REPO_URL}
.. |site| replace:: {SITE_URL}
""",
    )
