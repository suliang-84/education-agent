"""电路图规格 → PNG：节点（坐标）+ 导线（折线）+ 元件（画在两个节点之间）。只支持中学常见元件，遇到不认识的元件整张图放弃（SpecError）。"""
import math

import numpy as np
from matplotlib.patches import Circle, FancyArrowPatch, Polygon

from .style import INK, LW, SpecError, as_points, new_figure, text, to_png

PARTS = {"battery", "resistor", "rheostat", "bulb", "ammeter", "voltmeter", "switch", "capacitor", "motor", "ground", "wire"}
HALF = {"resistor": 6.0, "rheostat": 7.0, "battery": 2.0, "capacitor": 2.0, "switch": 6.0, "bulb": 5.0, "ammeter": 5.0, "voltmeter": 5.0, "motor": 5.0}
ROUND = {"bulb", "ammeter", "voltmeter", "motor"}


def _seg(ax, a, b):
    ax.plot([a[0], b[0]], [a[1], b[1]], color=INK, lw=LW, solid_capstyle="round", zorder=2)


ALIASES = {"lamp": "bulb", "light": "bulb", "lightbulb": "bulb", "cell": "battery", "sliding_rheostat": "rheostat", "slide_rheostat": "rheostat"}


def _part(ax, p: dict, nodes: dict) -> None:
    kind = ALIASES.get(p.get("kind"), p.get("kind"))
    if kind not in PARTS:
        raise SpecError(f"不支持的元件：{kind}")
    try:
        a, b = nodes[p["from"]], nodes[p["to"]]
    except KeyError:
        raise SpecError("元件引用了不存在的节点") from None
    d = b - a
    length = float(np.linalg.norm(d))
    if length < 1e-6:
        raise SpecError("元件两端重合")
    u = d / length
    n = np.array([-u[1], u[0]])
    m = (a + b) / 2
    half = HALF.get(kind, 0.0)
    if kind == "wire":
        _seg(ax, a, b)
    elif kind == "ground":                                  # 从 from 接线到 to，在 to 处画接地符号（横线逐渐变短）
        _seg(ax, a, b)
        for i, w in enumerate((5.0, 3.2, 1.4)):
            c = b + u * (i * 1.8)
            ax.plot(*zip(c - n * w, c + n * w), color=INK, lw=LW, zorder=3)
    elif kind in ("battery", "capacitor"):
        gap = 1.6
        _seg(ax, a, m - u * gap)
        _seg(ax, m + u * gap, b)
        short, long_ = (8.0, 4.5) if p.get("flip") else (4.5, 8.0)      # 默认 to 端是长板（正极）
        for off, ln in ((-gap, short), (gap, long_)):
            c = m + u * off
            ax.plot(*zip(c - n * ln / 2, c + n * ln / 2), color=INK, lw=LW + (0.8 if ln < 6 else 0), zorder=3)
        if kind == "battery":
            sgn = -1 if p.get("flip") else 1
            text(ax, *(m + u * gap * sgn + n * 6 + u * 2.2 * sgn), "+", 9, ha="center", va="center")
    elif kind in ("resistor", "rheostat"):
        _seg(ax, a, m - u * half)
        _seg(ax, m + u * half, b)
        w = 2.6
        ax.add_patch(Polygon([m - u * half + n * w, m + u * half + n * w, m + u * half - n * w, m - u * half - n * w], fc="white", ec=INK, lw=LW, zorder=3))
        if kind == "rheostat":
            ax.add_patch(FancyArrowPatch(tuple(m + n * (w + 7) + u), tuple(m + n * w + u), arrowstyle="-|>", mutation_scale=9, color=INK, lw=LW, zorder=4))
    elif kind in ROUND:
        r = half
        _seg(ax, a, m - u * r)
        _seg(ax, m + u * r, b)
        ax.add_patch(Circle(m, r, fc="white", ec=INK, lw=LW, zorder=3))
        if kind == "bulb":
            for s in (1, -1):
                q = (u + s * n) / math.sqrt(2) * r * 0.707
                ax.plot([m[0] - q[0], m[0] + q[0]], [m[1] - q[1], m[1] + q[1]], color=INK, lw=LW, zorder=4)
        else:
            text(ax, *m, {"ammeter": "A", "voltmeter": "V", "motor": "M"}[kind], 11, ha="center", va="center", zorder=4)
    elif kind == "switch":
        _seg(ax, a, m - u * half)
        _seg(ax, m + u * half, b)
        tip = m + u * half if p.get("closed") else m + u * half * 0.9 + n * 5.5
        _seg(ax, m - u * half, tip)
        for q in (m - u * half, m + u * half):
            ax.add_patch(Circle(q, 0.9, fc="white", ec=INK, lw=1.2, zorder=4))
    if p.get("label"):
        side = -1 if p.get("label_side") == -1 else 1
        q = b + u * 6 if kind == "ground" else m + n * side * ((half + 5.0) if kind in ROUND else 7.0)
        text(ax, *q, str(p["label"]), 11, ha="center", va="center", zorder=5)


def render(spec: dict) -> bytes:
    try:
        nodes = {k: np.array(as_points(v)) for k, v in (spec.get("nodes") or {}).items()}
    except AttributeError:
        raise SpecError("节点格式不对") from None
    parts = spec.get("parts") or []
    if len(nodes) < 2 or not parts:
        raise SpecError("电路图至少要有两个节点和一个元件")
    xs, ys = [v[0] for v in nodes.values()], [v[1] for v in nodes.values()]
    w, h = max(max(xs) - min(xs), 20) + 28, max(max(ys) - min(ys), 20) + 28
    fig, ax = new_figure(6.0, max(2.6, min(6.0 * h / w, 6.5)))
    ax.set_xlim(min(xs) - 14, max(xs) + 14)
    ax.set_ylim(min(ys) - 14, max(ys) + 14)
    for wire in spec.get("wires") or []:
        for i in range(len(wire) - 1):
            try:
                _seg(ax, nodes[wire[i]], nodes[wire[i + 1]])
            except (KeyError, TypeError):
                raise SpecError("导线引用了不存在的节点") from None
    for p in parts:
        _part(ax, p, nodes)
    for d in spec.get("dots") or []:
        if d in nodes:
            ax.add_patch(Circle(nodes[d], 1.0, fc=INK, ec=INK, zorder=5))
    for a in spec.get("arrows") or []:
        try:
            ax.add_patch(FancyArrowPatch(tuple(as_points(a["from"])), tuple(as_points(a["to"])), arrowstyle="-|>", mutation_scale=11, color=INK, lw=LW, zorder=6))
        except (KeyError, TypeError):
            pass
    for t in spec.get("texts") or []:
        try:
            x, y = as_points(t["at"])
            text(ax, x, y, str(t["text"]), 10.5, ha="center", va="center")
        except (KeyError, TypeError):
            pass
    return to_png(fig)
