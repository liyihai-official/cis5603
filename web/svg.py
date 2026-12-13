"""A very small SVG writer for the charts on the project page.

The charts are written as inline SVG so that they use the page's fonts and colours (CSS variables)
and follow the language switch: a label given in two languages becomes two <text> elements with
lang="en" / lang="zh", and the page's CSS shows one of them.
"""
from html import escape


def num(v):
    """Short, stable number formatting for SVG attributes."""
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


class Lin:
    """Linear scale from a data interval to a pixel interval."""

    def __init__(self, d0, d1, r0, r1):
        self.d0, self.d1, self.r0, self.r1 = d0, d1, r0, r1

    def __call__(self, v):
        return self.r0 + (v - self.d0) * (self.r1 - self.r0) / (self.d1 - self.d0)


class Log(Lin):
    """Logarithmic scale (base 10 for ticks, any positive domain)."""

    def __call__(self, v):
        import math
        return self.r0 + (math.log10(v) - math.log10(self.d0)) * (self.r1 - self.r0) / (
            math.log10(self.d1) - math.log10(self.d0))


class Fig:
    def __init__(self, w, h, fig_id, cls="chart"):
        self.w, self.h, self.id, self.cls = w, h, fig_id, cls
        self.parts = []

    def add(self, s):
        self.parts.append(s)

    # ---- primitives -------------------------------------------------------------------------
    def line(self, x1, y1, x2, y2, cls="", **kw):
        self.add(f'<line x1="{num(x1)}" y1="{num(y1)}" x2="{num(x2)}" y2="{num(y2)}"{_attrs(cls, kw)}/>')

    def rect(self, x, y, w, h, cls="", **kw):
        self.add(f'<rect x="{num(x)}" y="{num(y)}" width="{num(w)}" height="{num(h)}"{_attrs(cls, kw)}/>')

    def poly(self, pts, cls="", closed=False, **kw):
        p = " ".join(f"{num(x)},{num(y)}" for x, y in pts)
        tag = "polygon" if closed else "polyline"
        self.add(f'<{tag} points="{p}"{_attrs(cls, kw)}/>')

    def circle(self, x, y, r, cls="", **kw):
        self.add(f'<circle cx="{num(x)}" cy="{num(y)}" r="{num(r)}"{_attrs(cls, kw)}/>')

    def marker(self, kind, x, y, s=3.2, cls=""):
        """Point marker: o (circle), s (square), ^ (triangle), d (diamond), * (star)."""
        if kind == "o":
            self.circle(x, y, s, cls)
        elif kind == "s":
            self.rect(x - s * 0.9, y - s * 0.9, s * 1.8, s * 1.8, cls)
        elif kind == "^":
            self.poly([(x, y - s * 1.15), (x + s * 1.1, y + s * 0.8), (x - s * 1.1, y + s * 0.8)], cls, closed=True)
        elif kind == "d":
            self.poly([(x, y - s * 1.2), (x + s, y), (x, y + s * 1.2), (x - s, y)], cls, closed=True)
        elif kind == "*":
            import math
            pts = []
            for k in range(10):
                r = s * 1.6 if k % 2 == 0 else s * 0.7
                a = -math.pi / 2 + k * math.pi / 5
                pts.append((x + r * math.cos(a), y + r * math.sin(a)))
            self.poly(pts, cls, closed=True)

    def text(self, x, y, en, zh=None, cls="", anchor="start", base="auto", **kw):
        """A label. With `zh`, two <text> elements are written and the page shows one of them."""
        a = f' text-anchor="{anchor}"' if anchor != "start" else ""
        b = f' dominant-baseline="{base}"' if base != "auto" else ""
        extra = _attrs(cls, kw)
        if zh is None or zh == en:
            self.add(f'<text x="{num(x)}" y="{num(y)}"{a}{b}{extra}>{escape(str(en))}</text>')
        else:
            self.add(f'<text x="{num(x)}" y="{num(y)}"{a}{b}{extra} lang="en">{escape(str(en))}</text>')
            self.add(f'<text x="{num(x)}" y="{num(y)}"{a}{b}{extra} lang="zh">{escape(str(zh))}</text>')

    def group(self, inner, transform="", cls=""):
        t = f' transform="{transform}"' if transform else ""
        c = f' class="{cls}"' if cls else ""
        self.add(f"<g{t}{c}>" + "".join(inner) + "</g>")

    # ---- axes -------------------------------------------------------------------------------
    def yaxis(self, sc, ticks, x0, x1, fmt=num, grid=True, label=None):
        """Horizontal grid lines with tick labels on the left of x0."""
        for v in ticks:
            y = sc(v)
            if grid:
                self.line(x0, y, x1, y, "grid")
            self.text(x0 - 6, y, fmt(v), cls="tick", anchor="end", base="middle")
        if label:
            self.text(x0 - 6, sc(ticks[-1]) - 14, *label, cls="axlabel", anchor="start")

    def xaxis(self, sc, ticks, y0, fmt=num, labels=None, label=None, x_end=None):
        """Baseline at y0 with tick labels below it."""
        xs = [sc(v) for v in ticks]
        self.line(min(xs) if x_end is None else x_end[0], y0, max(xs) if x_end is None else x_end[1], y0, "axis")
        for i, v in enumerate(ticks):
            x = sc(v)
            self.line(x, y0, x, y0 + 4, "axis")
            self.text(x, y0 + 16, labels[i] if labels else fmt(v), cls="tick", anchor="middle")
        if label:
            self.text((xs[0] + xs[-1]) / 2, y0 + 34, *label, cls="axlabel", anchor="middle")

    def svg(self):
        # The figure's <figcaption> describes the chart; the drawing itself is hidden from screen readers.
        return (f'<svg class="{self.cls}" id="{self.id}" viewBox="0 0 {num(self.w)} {num(self.h)}" '
                f'width="{num(self.w)}" height="{num(self.h)}" aria-hidden="true" '
                f'xmlns="http://www.w3.org/2000/svg">' + "".join(self.parts) + "</svg>")


def _attrs(cls, kw):
    out = f' class="{cls}"' if cls else ""
    for k, v in kw.items():
        out += f' {k.replace("_", "-")}="{escape(str(v))}"'
    return out
