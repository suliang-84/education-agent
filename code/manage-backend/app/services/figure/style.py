"""题图重画的统一风格：颜色、线宽、字体，以及 matplotlib 画布 → PNG 的公共出口（几何图 / 电路图共用）"""
import io
from collections.abc import Iterable

from matplotlib import font_manager
from matplotlib.figure import Figure

INK, ACC, SOFT, FILL = "#2b2f4a", "#4F46E5", "#c9cde6", "#d9dbe8"
LW = 1.6
FONT_CANDIDATES = ("PingFang SC", "Noto Sans CJK SC", "Source Han Sans SC", "WenQuanYi Micro Hei", "Microsoft YaHei", "Heiti SC", "Arial Unicode MS")


def _pick_fonts() -> list[str]:
    have = {f.name for f in font_manager.fontManager.ttflist}
    return [n for n in FONT_CANDIDATES if n in have] + ["DejaVu Sans"]


FONTS = _pick_fonts()


class SpecError(ValueError):
    """规格不合法 / 无法画出：上层据此把这张图记为「未还原」"""


def new_figure(width: float, height: float, dpi: int = 170):
    """不经 pyplot 全局状态，线程里并发画图互不影响"""
    fig = Figure(figsize=(width, height), dpi=dpi)
    fig.patch.set_facecolor("white")
    ax = fig.subplots()
    ax.set_aspect("equal")
    ax.axis("off")
    return fig, ax


def to_png(fig: Figure) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight", pad_inches=0.15, facecolor="white")
    return buf.getvalue()


def text(ax, x: float, y: float, s: str, size: float = 9.5, *, italic: bool = False, color: str = INK, **kw) -> None:
    ax.text(x, y, s, color=color, fontsize=size, style="italic" if italic else "normal", family=FONTS, **kw)


def as_points(v: Iterable) -> list[float]:
    try:
        x, y = (float(i) for i in v)
    except (TypeError, ValueError):
        raise SpecError("坐标格式不对") from None
    return [x, y]
