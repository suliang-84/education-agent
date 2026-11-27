"""错题本：未确认 / 已放弃的外部题自动清理。

- 判定（select_purge）是纯函数；执行（purge_stale）删数据库行并物理删除原图。
- 规则（07 §17.2.3 / §17.8）：
    待确认 / 识别失败，7 天没人处理 → 清理；
    学生点了「暂不入本」→ 1 天后清理（留一天宽限，防误点）；
    识别中 / 分析中卡了 1 天以上 → 任务已丢（服务重启等），清理；
    已确认入本的、或已经生成错题记录的，永远不清理。
"""
from datetime import UTC, datetime, timedelta

from loguru import logger
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.services import wrong_files

UNCONFIRMED_DAYS = 7
DISCARDED_DAYS = 1
STUCK_DAYS = 1


def select_purge(items: list[dict], now: datetime, unconfirmed_days: float = UNCONFIRMED_DAYS,
                 discarded_days: float = DISCARDED_DAYS, stuck_days: float = STUCK_DAYS) -> list[dict]:
    """items 每项含 status / updated_at / has_record；返回该清理的那些"""
    limits = {"to_confirm": unconfirmed_days, "failed": unconfirmed_days, "removed": discarded_days,
              "parsing": stuck_days, "analyzing": stuck_days}
    out = []
    for it in items:
        limit = limits.get(it["status"])
        if limit is None or it.get("has_record"):
            continue
        if now - it["updated_at"] >= timedelta(days=limit):
            out.append(it)
    return out


async def purge_stale(db: AsyncSession, now: datetime | None = None) -> dict:
    """扫描并清理，返回 {"items": 删了几道题, "files": 删了几张图}；调用方负责 commit 之后再删文件"""
    now = now or datetime.now(UTC)
    rows = (await db.execute(text("""
        SELECT x.id::text id, x.status, x.updated_at, x.image_path,
               EXISTS (SELECT 1 FROM wrong_answer_records r WHERE r.external_item_id = x.id) has_record
        FROM wb_external_items x
        WHERE x.status <> 'confirmed' AND x.updated_at < :cutoff"""), {"cutoff": now - timedelta(days=min(DISCARDED_DAYS, STUCK_DAYS))})).mappings().all()
    victims = select_purge([dict(r) for r in rows], now)
    if not victims:
        return {"items": 0, "files": 0}
    ids = [v["id"] for v in victims]
    await db.execute(text("DELETE FROM wb_external_items WHERE id = ANY(CAST(:ids AS uuid[]))"), {"ids": ids})     # 识别任务随之级联删除
    await db.commit()
    files = sum(1 for v in victims if wrong_files.delete_file(v["image_path"]))     # 数据库先提交，再删文件：失败最多留下孤儿文件，不会出现「记录在、图没了」
    logger.info("错题清理：删除 {} 道未确认 / 已放弃的题，{} 张原图", len(ids), files)
    return {"items": len(ids), "files": files}
