"""题图重画：规格 → 统一风格 PNG。kind = geometry（含坐标系 / 函数图）或 circuit"""
from loguru import logger

from . import circuit, geometry
from .style import SpecError

RENDERERS = {"geometry": geometry.render, "function": geometry.render, "circuit": circuit.render}


def render(kind: str, spec: dict) -> bytes:
    """画不出来（规格不合法 / 类型不支持）抛 SpecError"""
    fn = RENDERERS.get(kind)
    if fn is None or not isinstance(spec, dict):
        raise SpecError("不支持的图形类型")
    try:
        return fn(spec)
    except SpecError:
        raise
    except Exception as e:      # noqa: BLE001  规格来自大模型，任何异常都当「画不出来」
        logger.opt(exception=e).info("题图渲染异常 kind={}", kind)
        raise SpecError(f"渲染失败：{type(e).__name__}") from e


__all__ = ["render", "SpecError", "RENDERERS"]
