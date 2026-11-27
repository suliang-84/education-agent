"""错题本的可配置项：已攻克阈值、复习间隔、每日复习上限。

存放：system_configs 的 wrong_book_config（value_type = json），没保存过的项用默认值，页面保存后整份写入。
merge / validate 是纯函数；load / save 读写数据库。
"""
import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ai import SystemConfig
from app.services.wrong_mastery import MASTERY_THRESHOLD, REVIEW_INTERVALS

KEY = "wrong_book_config"
DEFAULTS = {"threshold": MASTERY_THRESHOLD, "intervals": list(REVIEW_INTERVALS), "daily_review_cap": 20,
            "external_enabled": True, "daily_recognition_cap": 20, "confidence_threshold": 0.7}


def merge(raw: dict | None) -> dict:
    out = {**DEFAULTS, "intervals": list(DEFAULTS["intervals"])}
    for k in DEFAULTS:
        if raw and k in raw:
            out[k] = raw[k]
    return out


def validate(cfg: dict) -> None:
    t = cfg.get("threshold")
    if isinstance(t, bool) or not isinstance(t, (int, float)) or not 0.6 <= t <= 0.95:
        raise ValueError("已攻克阈值必须在 0.6 ~ 0.95 之间")
    iv = cfg.get("intervals")
    if not isinstance(iv, list) or not 1 <= len(iv) <= 12 or any(isinstance(x, bool) or not isinstance(x, int) for x in iv):
        raise ValueError("复习间隔需为 1 ~ 12 个整数天数")
    if any(x < 1 or x > 365 for x in iv) or any(b <= a for a, b in zip(iv, iv[1:])):
        raise ValueError("复习间隔必须是 1 ~ 365 天且逐轮递增")
    cap = cfg.get("daily_review_cap")
    if isinstance(cap, bool) or not isinstance(cap, int) or not 1 <= cap <= 200:
        raise ValueError("每日复习上限必须是 1 ~ 200 的整数")
    if not isinstance(cfg.get("external_enabled"), bool):
        raise ValueError("外部录入开关必须是 true / false")
    rc = cfg.get("daily_recognition_cap")
    if isinstance(rc, bool) or not isinstance(rc, int) or not 1 <= rc <= 500:
        raise ValueError("每学生每日识别上限必须是 1 ~ 500 的整数")
    ct = cfg.get("confidence_threshold")
    if isinstance(ct, bool) or not isinstance(ct, (int, float)) or not 0.3 <= ct <= 0.95:
        raise ValueError("识别置信度阈值必须在 0.3 ~ 0.95 之间")


async def load(db: AsyncSession) -> dict:
    row = (await db.execute(select(SystemConfig).where(SystemConfig.key == KEY))).scalar_one_or_none()
    try:
        raw = json.loads(row.value) if row else None
    except ValueError:
        raw = None
    cfg = merge(raw if isinstance(raw, dict) else None)
    try:
        validate(cfg)
    except ValueError:        # 库里存了不合法的值：退回默认，不让答题接口因此报错
        cfg = merge(None)
    return cfg


async def save(db: AsyncSession, cfg: dict, admin_id: int) -> dict:
    cfg = merge(cfg)
    validate(cfg)
    row = (await db.execute(select(SystemConfig).where(SystemConfig.key == KEY))).scalar_one_or_none()
    val = json.dumps(cfg, ensure_ascii=False)
    if row:
        row.value, row.updated_by = val, admin_id
    else:
        db.add(SystemConfig(key=KEY, value=val, value_type="json", description="错题本：已攻克阈值 / 复习间隔 / 每日复习上限 / 外部录入开关 / 每日识别上限 / 识别置信度阈值", updated_by=admin_id))
    return cfg
