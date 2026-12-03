"""几何图规格 → PNG。点可以直接给坐标，也可以由其它点定义（中点 / 垂足 / 对称点 / 交点 / 线段上的点），约束点用 numpy 求解，保证几何关系精确。"""
import math

import numpy as np
from matplotlib.patches import Arc, Circle

from .style import ACC, FILL, INK, SOFT, SpecError, as_points, new_figure, text, to_png


def _foot(p, a, b):
    ab = b - a
    return a + np.dot(p - a, ab) / np.dot(ab, ab) * ab


def _intersect(a, b, c, d):
    m = np.array([[b[0] - a[0], c[0] - d[0]], [b[1] - a[1], c[1] - d[1]]])
    s, _ = np.linalg.solve(m, c - a)
    return a + s * (b - a)


def solve_points(points: list[dict]) -> dict[str, np.ndarray]:
    """依赖其它点的点按依赖顺序求解；有循环 / 引用不存在的点就放弃那个点"""
    pts: dict[str, np.ndarray] = {}
    pending = list(points)
    for _ in range(50):
        if not pending:
            break
        rest = []
        for p in pending:
            pid = p.get("id")
            if not isinstance(pid, str):
                continue
            if "xy" in p:
                pts[pid] = np.array(as_points(p["xy"]))
                continue
            d = p.get("def") or []
            try:
                k = d[0]
                if k == "midpoint":
                    pts[pid] = (pts[d[1]] + pts[d[2]]) / 2
                elif k == "foot":
                    pts[pid] = _foot(pts[d[1]], pts[d[2]], pts[d[3]])
                elif k == "reflect":
                    if d[2] == "Y":
                        q = pts[d[1]]
                        pts[pid] = np.array([2 * pts.get("_yaxis_x", np.zeros(2))[0] - q[0], q[1]])
                    elif d[2] == "X":
                        q = pts[d[1]]
                        pts[pid] = np.array([q[0], 2 * pts.get("_xaxis_y", np.zeros(2))[1] - q[1]])
                    else:
                        pts[pid] = 2 * _foot(pts[d[1]], pts[d[2]], pts[d[3]]) - pts[d[1]]
                elif k == "intersect":
                    pts[pid] = _intersect(pts[d[1]], pts[d[2]], pts[d[3]], pts[d[4]])
                elif k == "lerp":
                    pts[pid] = pts[d[1]] + float(d[3]) * (pts[d[2]] - pts[d[1]])
                else:
                    continue                      # 不认识的定义：丢掉
            except (KeyError, IndexError, ValueError, np.linalg.LinAlgError, TypeError):
                rest.append(p)
        if len(rest) == len(pending):
            break
        pending = rest
    return pts


def _ticks(v) -> list[tuple[float, str]]:
    out = []
    for t in v if isinstance(v, list) else []:
        try:
            out.append((float(t[0]), str(t[1])))
        except (TypeError, ValueError, IndexError):
            pass
    return out


def _unit(v):
    n = np.linalg.norm(v)
    return v / n if n > 1e-9 else np.array([1.0, 0.0])


def render(spec: dict) -> bytes:
    P = solve_points(spec.get("points") or [])
    if len(P) < 2:
        raise SpecError("几何图至少要有两个点")
    xs, ys = [v[0] for v in P.values()], [v[1] for v in P.values()]
    fig, ax = new_figure(3.8, 3.2)

    if spec.get("grid"):
        x0, x1, y0, y1 = min(xs) - 6, max(xs) + 6, min(ys) - 6, max(ys) + 6
        for x in np.arange(math.floor(x0 / 8) * 8, x1 + 1, 8):
            ax.plot([x, x], [y0, y1], color=SOFT, lw=0.7, ls=(0, (3, 3)), zorder=0)
        for y in np.arange(math.floor(y0 / 8) * 8, y1 + 1, 8):
            ax.plot([x0, x1], [y, y], color=SOFT, lw=0.7, ls=(0, (3, 3)), zorder=0)

    axes = spec.get("axes")
    if isinstance(axes, dict) and axes.get("origin") in P:
        o = P[axes["origin"]]
        xt, yt = _ticks(axes.get("x_ticks")), _ticks(axes.get("y_ticks"))
        x0, x1 = min(xs + [o[0]] + [t[0] for t in xt]) - 8, max(xs + [t[0] for t in xt]) + 12
        y0, y1 = min(ys + [o[1]] + [t[0] for t in yt]) - 8, max(ys + [t[0] for t in yt]) + 12
        for pos, label in xt:                                 # 坐标轴刻度：短线 + 数字
            ax.plot([pos, pos], [o[1] - 1, o[1] + 1], color=INK, lw=1, zorder=2)
            text(ax, pos, o[1] - 4, label, 8, ha="center", va="center")
        for pos, label in yt:
            ax.plot([o[0] - 1, o[0] + 1], [pos, pos], color=INK, lw=1, zorder=2)
            text(ax, o[0] - 4.5, pos, label, 8, ha="right", va="center")
        ax.annotate("", xy=(x1, o[1]), xytext=(x0, o[1]), arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.3), annotation_clip=False)
        ax.annotate("", xy=(o[0], y1), xytext=(o[0], y0), arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.3), annotation_clip=False)
        text(ax, x1, o[1] - 5, str(axes.get("x_label", "x")), 9, italic=True)
        text(ax, o[0] + 2, y1, str(axes.get("y_label", "y")), 9, italic=True)
    else:
        axes = None

    for fl in spec.get("fills") or []:
        try:
            q = [P[i] for i in fl["points"]]
            ax.fill([p[0] for p in q], [p[1] for p in q], color=FILL, zorder=0.5, lw=0)
        except (KeyError, TypeError):
            pass

    for dm in spec.get("dims") or []:
        try:
            a, b = P[dm["from"]], P[dm["to"]]
            d = _unit(b - a)
            nrm = np.array([-d[1], d[0]]) * float(dm.get("off", 8))
            ax.annotate("", xy=b + nrm, xytext=a + nrm, arrowprops=dict(arrowstyle="<|-|>", color=INK, lw=1, shrinkA=0, shrinkB=0), annotation_clip=False)
            for e in (a, b):
                ax.plot(*zip(e, e + nrm * 1.15), color=INK, lw=0.7, zorder=1)
            m = (a + b) / 2 + nrm * 1.9
            text(ax, m[0], m[1], str(dm.get("text", "")), 9, italic=True, ha="center", va="center")
        except (KeyError, TypeError, ValueError):
            pass

    def seg(a, b, ls="-", color=INK, lw=1.4):
        if a in P and b in P:
            ax.plot([P[a][0], P[b][0]], [P[a][1], P[b][1]], color=color, lw=lw, ls=ls, solid_capstyle="round", zorder=2)

    for pair in spec.get("segments") or []:
        if isinstance(pair, list) and len(pair) == 2:
            seg(*pair)
    for pair in spec.get("dashed") or []:
        if isinstance(pair, list) and len(pair) == 2:
            seg(*pair, ls=(0, (4, 3)), color=ACC)

    lo = np.array([min(xs) - 12, min(ys) - 12])
    hi = np.array([max(xs) + 12, max(ys) + 12])
    for ln in spec.get("lines") or []:                      # 整条直线（如 y=1、直线 l）：过两点，延伸到画布边缘
        try:
            a, b = P[ln["through"][0]], P[ln["through"][1]]
            d = _unit(b - a)
            ts = [t for k in (0, 1) if abs(d[k]) > 1e-9 for t in ((lo[k] - a[k]) / d[k], (hi[k] - a[k]) / d[k])]
            t0, t1 = min(ts), max(ts)
            e0, e1 = a + d * t0, a + d * t1
            ax.plot([e0[0], e1[0]], [e0[1], e1[1]], color=INK, lw=1.4, ls=(0, (4, 3)) if ln.get("dashed") else "-", zorder=2)
            if ln.get("label"):
                text(ax, e1[0] + 2, e1[1] + 2, str(ln["label"]), 9.5, italic=True, ha="left", va="bottom")
        except (KeyError, IndexError, TypeError, ValueError):
            pass
    for c in spec.get("circles") or []:
        try:
            r = float(np.linalg.norm(P[c["through"]] - P[c["center"]])) if "through" in c else float(c.get("r", 10))
            ax.add_patch(Circle(P[c["center"]], r, fill=False, ec=ACC, lw=1.1, zorder=1))
        except (KeyError, TypeError, ValueError):
            pass
    for a in spec.get("arcs") or []:
        try:
            o, s, e = P[a["center"]], P[a["from"]], P[a["to"]]
            r = float(np.linalg.norm(s - o))
            t1 = math.degrees(math.atan2(s[1] - o[1], s[0] - o[0]))
            t2 = math.degrees(math.atan2(e[1] - o[1], e[0] - o[0]))
            ax.add_patch(Arc(o, 2 * r, 2 * r, theta1=t1, theta2=t2 if t2 > t1 else t2 + 360, ec=ACC, lw=1.1, zorder=1))
        except (KeyError, TypeError, ValueError):
            pass

    for tri in spec.get("right_angles") or []:
        try:
            a, v, b = (P[x] for x in tri)
            u1, u2, s = _unit(a - v), _unit(b - v), 4
            ax.plot(*zip(v + u1 * s, v + (u1 + u2) * s, v + u2 * s), color=INK, lw=1, zorder=3)
        except (KeyError, TypeError, ValueError):
            pass
    for m in spec.get("angle_marks") or []:
        try:
            v, a, b = P[m["at"]], P[m["from"]], P[m["to"]]
            t1 = math.degrees(math.atan2(a[1] - v[1], a[0] - v[0]))
            t2 = math.degrees(math.atan2(b[1] - v[1], b[0] - v[0]))
            d = (t2 - t1) % 360
            if d > 180:
                t1, d = t2, 360 - d
            ax.add_patch(Arc(v, 10, 10, theta1=t1, theta2=t1 + d, ec=ACC, lw=1.1, zorder=3))
            if m.get("text"):
                mid = math.radians(t1 + d / 2)
                text(ax, v[0] + 8.5 * math.cos(mid), v[1] + 8.5 * math.sin(mid), str(m["text"]), 7.5, color=ACC, ha="center", va="center")
        except (KeyError, TypeError, ValueError):
            pass
    for grp in spec.get("tick_marks") or []:
        try:
            for segs in grp if isinstance(grp[0][0], str) else [grp]:
                a, b = P[segs[0]], P[segs[1]]
                mid, d = (a + b) / 2, _unit(b - a)
                nrm = np.array([-d[1], d[0]])
                ax.plot(*zip(mid - nrm * 1.6, mid + nrm * 1.6), color=INK, lw=1.2, zorder=3)
        except (KeyError, IndexError, TypeError):
            pass

    for k in spec.get("dots") or []:
        if k in P:
            ax.plot(*P[k], "o", color=INK, ms=3.5, zorder=4)
    centre = np.array([np.mean(xs), np.mean(ys)])
    for k, v in P.items():                                  # 点的字母放在远离图形中心的一侧
        if k.startswith("_") or k in ("X", "Y"):
            continue
        away = _unit(v - centre) if np.linalg.norm(v - centre) > 1e-6 else np.array([0.0, 1.0])
        text(ax, v[0] + away[0] * 4.2, v[1] + away[1] * 4.2, k, 9.5, italic=True, ha="center", va="center", zorder=5)
    for t in spec.get("texts") or []:
        try:
            at = P.get(t["at"]) if isinstance(t["at"], str) else np.array(as_points(t["at"]))
            if at is not None:
                text(ax, at[0], at[1], str(t["text"]), 8, ha="center", zorder=5)
        except (KeyError, TypeError):
            pass

    ax.autoscale()
    ax.margins(0.14)
    if axes:
        o = P[axes["origin"]]
        lx, ly = ax.get_xlim(), ax.get_ylim()
        ax.set_xlim(min(lx[0], o[0] - 8), max(lx[1], max(xs) + 14))
        ax.set_ylim(min(ly[0], o[1] - 8), max(ly[1], max(ys) + 14))
    return to_png(fig)
