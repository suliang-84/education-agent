"""错题本：外部错题的题图重画——和试卷批改同一套流程（exam_figure.redraw），只是对象换成「录入的错题」。

识别时模型判断题目带图（has_figure）→ 后台把图重画成系统风格，校验通过才展示；失败显示「暂未能还原」并保留原图入口。
状态记在 wb_external_items.figure_status（none / pending / ok / failed），和识别、AI 解答互不阻塞。
"""
import asyncio
import time
from datetime import UTC, datetime, timedelta

from loguru import logger
from sqlalchemy import select, text

from app.core.database import AsyncSessionLocal
from app.models.student import WbExternalItem
from app.services import exam_figure, exam_grading_config, exam_runner, wrong_files

AUTO = True                    # 识别完成后是否自动起后台任务（测试里关掉）
CONCURRENCY = 3
_sem: asyncio.Semaphore | None = None
_tasks: set[asyncio.Task] = set()


def _semaphore() -> asyncio.Semaphore:
    global _sem
    if _sem is None:
        _sem = asyncio.Semaphore(CONCURRENCY)
    return _sem


def figure_view(status: str | None, path: str | None, has_figure: bool | None) -> dict | None:
    """接口返回的题图：没有图的题返回 None；url 是 30 分钟的临时地址"""
    if not has_figure:
        return None
    st = status or "none"
    return {"status": st, "url": wrong_files.url(path) if st == "ok" else None}


async def redraw_image(call, image_path: str | None, stem: str) -> exam_figure.Result:
    """一张图片里的配图重画（页图 = 这张图本身）；读不到图记为 failed"""
    im = exam_figure.load_image(image_path)
    if im is None:
        return exam_figure.Result("failed", reason="no_image")
    return await exam_figure.redraw(call, [im], "1", (stem or "")[:40].replace("\n", " "))


async def mark_pending(db, item: WbExternalItem) -> None:
    item.has_figure, item.figure_status, item.figure_path, item.figure_kind, item.figure_score = True, "pending", None, None, None
    item.figure_at = datetime.now(UTC)


async def run_item(item_id: str, call=None, session_factory=None) -> None:
    """重画一道错题的配图（后台任务）；不抛异常"""
    sf = session_factory or AsyncSessionLocal
    async with _semaphore():
        started = time.monotonic()
        try:
            async with sf() as db:
                item = (await db.execute(select(WbExternalItem).where(WbExternalItem.id == item_id).execution_options(populate_existing=True))).scalar_one_or_none()
                if item is None or item.figure_status != "pending":
                    return
                cfg = await exam_grading_config.load(db)
                path, stem = item.image_path, item.stem_text
            do_call = exam_runner.make_call("grade_figure", cfg, call)
            res = await redraw_image(do_call, path, stem)
            key = exam_figure._save_png(res.png) if res.png else None
            async with sf() as db:
                item = (await db.execute(select(WbExternalItem).where(WbExternalItem.id == item_id).execution_options(populate_existing=True))).scalar_one_or_none()
                if item is not None and item.figure_status == "pending":
                    item.figure_status, item.figure_path, item.figure_kind, item.figure_score = res.status, key, res.kind, res.score
                    await db.commit()
            logger.info("错题题图重画 item={} -> {} kind={} score={} reason={} {:.0f}s", item_id, res.status, res.kind, res.score, res.reason, time.monotonic() - started)
        except Exception as e:      # noqa: BLE001
            logger.warning("错题题图重画异常 item={} err={!r}", item_id, e)
            async with sf() as db:
                await db.execute(text("UPDATE wb_external_items SET figure_status = 'failed' WHERE id = :i AND figure_status = 'pending'"), {"i": item_id})
                await db.commit()


def spawn(item_id: str, call=None, session_factory=None) -> None:
    t = asyncio.create_task(run_item(item_id, call=call, session_factory=session_factory))
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)


async def sweep_pending(session_factory=None, now: datetime | None = None) -> int:
    """pending 超过 15 分钟（服务重启 / 任务中断）置为 failed"""
    sf = session_factory or AsyncSessionLocal
    cutoff = (now or datetime.now(UTC)) - timedelta(minutes=exam_figure.STUCK_MINUTES)
    async with sf() as db:
        n = (await db.execute(text("UPDATE wb_external_items SET figure_status = 'failed' WHERE figure_status = 'pending' AND figure_at < :c RETURNING 1"), {"c": cutoff})).rowcount
        await db.commit()
    if n:
        logger.warning("错题题图重画超时恢复：{} 道题置为 failed", n)
    return n
