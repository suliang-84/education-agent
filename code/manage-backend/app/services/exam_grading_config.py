"""试卷批改的可配置项：总开关、页数 / 大小 / 题数上限、每日份数、AI 重判次数、低把握阈值。

存放：system_configs 的 exam_grading_config（value_type = json），没保存过的项用默认值，页面保存后整份写入。
merge / validate 是纯函数；load 读数据库（做法同 wrong_book_config）。
"""
import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ai import SystemConfig

KEY = "exam_grading_config"
DEFAULTS = {"enabled": True, "max_pages": 8, "max_image_mb": 8, "max_questions": 60,
            "daily_upload_limit": 5, "rejudge_limit": 3, "attention_threshold": 0.7, "recognize_thinking": True, "figure_grading": True, "figure_redraw": True}
NO_THINKING = {"thinking": {"type": "disabled"}}      # 推理模型的专有参数（同实验 AI）：关闭长思考


def merge(raw: dict | None) -> dict:
    out = dict(DEFAULTS)
    for k in DEFAULTS:
        if raw and k in raw:
            out[k] = raw[k]
    return out


def _int_in(cfg: dict, key: str, lo: int, hi: int, label: str) -> None:
    v = cfg.get(key)
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        raise ValueError(f"{label}必须是 {lo} ~ {hi} 的整数")


def validate(cfg: dict) -> None:
    if not isinstance(cfg.get("enabled"), bool):
        raise ValueError("总开关必须是 true / false")
    _int_in(cfg, "max_pages", 1, 20, "单份试卷最多图片数")
    _int_in(cfg, "max_image_mb", 1, 20, "单张图片大小上限（MB）")
    _int_in(cfg, "max_questions", 10, 200, "单份试卷最多题目数")
    _int_in(cfg, "daily_upload_limit", 1, 50, "每日上传份数")
    _int_in(cfg, "rejudge_limit", 0, 10, "AI 重判次数")
    t = cfg.get("attention_threshold")
    if isinstance(t, bool) or not isinstance(t, (int, float)) or not 0.5 <= t <= 0.95:
        raise ValueError("低把握阈值必须在 0.5 ~ 0.95 之间")
    if not isinstance(cfg.get("recognize_thinking"), bool):
        raise ValueError("识别时长思考开关必须是 true / false")
    if not isinstance(cfg.get("figure_grading"), bool):
        raise ValueError("带图判题开关必须是 true / false")
    if not isinstance(cfg.get("figure_redraw"), bool):
        raise ValueError("题图重画开关必须是 true / false")


def recognize_extra(cfg: dict) -> dict | None:
    """识别（看图）调用的模型专有参数：开启长思考（默认）不传；关闭则传 NO_THINKING，识别约快一倍、省 token"""
    return None if cfg.get("recognize_thinking", True) else NO_THINKING


async def load(db: AsyncSession) -> dict:
    row = (await db.execute(select(SystemConfig).where(SystemConfig.key == KEY))).scalar_one_or_none()
    try:
        raw = json.loads(row.value) if row else None
    except ValueError:
        raw = None
    cfg = merge(raw if isinstance(raw, dict) else None)
    try:
        validate(cfg)
    except ValueError:        # 库里存了不合法的值：退回默认，不让上传接口因此报错
        cfg = merge(None)
    return cfg


async def save(db: AsyncSession, cfg: dict, admin_id: int) -> dict:
    """合并默认值 + 校验后整份写入（不 commit，由调用方提交）；不合法抛 ValueError，库里的旧值不变"""
    cfg = merge(cfg)
    validate(cfg)
    row = (await db.execute(select(SystemConfig).where(SystemConfig.key == KEY))).scalar_one_or_none()
    val = json.dumps(cfg, ensure_ascii=False)
    if row:
        row.value, row.updated_by = val, admin_id
    else:
        db.add(SystemConfig(key=KEY, value=val, value_type="json", description="试卷批改参数（总开关、页数 / 大小 / 题数上限、每日份数、AI 重判次数、低把握阈值）", updated_by=admin_id))
    await db.flush()
    return cfg
