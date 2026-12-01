"""试卷批改配置：保存（合并 + 校验 + 写 system_configs）"""
import pytest

from app.services import exam_grading_config as cfg


async def test_save_then_load_round_trip(rollback_db):
    saved = await cfg.save(rollback_db, {**cfg.DEFAULTS, "max_pages": 4, "daily_upload_limit": 9}, admin_id=1)
    assert saved["max_pages"] == 4
    loaded = await cfg.load(rollback_db)
    assert loaded["max_pages"] == 4 and loaded["daily_upload_limit"] == 9 and loaded["rejudge_limit"] == 3


async def test_save_rejects_invalid_and_keeps_old_value(rollback_db):
    await cfg.save(rollback_db, {**cfg.DEFAULTS, "max_pages": 5}, admin_id=1)
    with pytest.raises(ValueError):
        await cfg.save(rollback_db, {**cfg.DEFAULTS, "max_pages": 99}, admin_id=1)
    assert (await cfg.load(rollback_db))["max_pages"] == 5


async def test_load_falls_back_to_defaults_when_stored_value_is_broken(rollback_db):
    from sqlalchemy import text
    await rollback_db.execute(text("UPDATE system_configs SET value = '{坏的' WHERE key = 'exam_grading_config'"))
    assert await cfg.load(rollback_db) == cfg.DEFAULTS
