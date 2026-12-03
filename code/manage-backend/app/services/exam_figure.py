"""试卷批改：题图重画（13 号设计书 §13）。

把含图题的图（几何图 / 简单电路图）重画成系统统一风格，只用于展示，判分仍然用原图。流程（每题一张图）：
定位（模型在叠了坐标网格的页图上框出图，再放大精修外框）→ 裁出单图 → 识别成结构化规格 → 程序渲染 → 对比校验（原图 vs 重画，8 分以上才放行）。
任何一步失败 / 类型不支持 / 校验不过都记为 failed，前端显示「暂未能还原」并提供原图入口——宁可不展示，也不展示一张画错的图。
和判分互不阻塞：识别完成后在后台独立跑，状态记在题目上（figure_status）；巡检把长时间 pending 的置为 failed。
"""
import asyncio
import base64
import io
import json
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from loguru import logger
from PIL import Image, ImageDraw, ImageOps, ImageStat
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.models.exam import EgPage, EgQuestion
from app.services import exam_figure_prompts as prompts
from app.services import exam_grading_config, exam_runner, figure, wrong_files
from app.services.wrong_recognition import extract_json

AUTO = True                    # 识别完成后是否自动起后台任务（测试里关掉）
CONCURRENCY = 3                # 同时重画的图（每张图要 4~5 次模型调用，别给模型服务太大压力）
STEP_TIMEOUT = 240             # 单次模型调用超时（要看图推理，比纯文本慢）
PASS_SCORE = 8                 # 对比校验放行分
STUCK_MINUTES = 15             # pending 超过这个时间视为中断，置为 failed
SUPPORTED = {"geometry": "geometry", "function": "geometry", "circuit": "circuit"}      # 定位出的类型 → 规格提示词 / 渲染器
EXPAND = 120                   # 精修前把粗框向四周外扩（0~1000 归一化）
PAD = 45                       # 精修后的框再外扩一点，防止边缘字母被切掉
CHECKS = 2                     # 每个候选图做几次独立的对比校验（都要通过）
TRIES = 2                      # 每张图最多独立识别 + 渲染 + 校验的次数
EDGE_RETRIES = 2              # 裁图边缘有笔迹时最多再外扩几次
EDGE_GROW = 40                 # 每次外扩（0~1000 归一化）
MAX_SIDE = 1600                # 送模型的页图 / 裁图最长边
_tasks: set[asyncio.Task] = set()
_running: set[str] = set()


@dataclass
class Result:
    status: str                       # ok / failed
    kind: str | None = None
    png: bytes | None = None
    score: int | None = None
    reason: str = ""                  # 失败原因（日志 / 排查用，不给学生看）


# ── 纯函数：图像与坐标 ──
def load_image(path: str | None) -> Image.Image | None:
    """页图 → PIL 图（按 EXIF 转正，限制最长边）；读不到返回 None"""
    key = wrong_files.normalize_key(path)
    f = wrong_files.file_path(key) if key else None
    if not f:
        return None
    try:
        im = ImageOps.exif_transpose(Image.open(f)).convert("RGB")
    except Exception:      # noqa: BLE001
        return None
    im.thumbnail((MAX_SIDE, MAX_SIDE))
    return im


def with_grid(im: Image.Image) -> Image.Image:
    """叠加红色参考网格（线旁标 0~1000 的坐标）：模型在带网格的图上读坐标，框得准得多（实测未叠网格 12 道里只有约 3 道框对，叠网格 + 精修后 10 道）"""
    im = im.copy()
    w, h = im.size
    d = ImageDraw.Draw(im)
    for i in range(1, 10):
        x, y = w * i // 10, h * i // 10
        d.line([(x, 0), (x, h)], fill=(255, 0, 0), width=1)
        d.line([(0, y), (w, y)], fill=(255, 0, 0), width=1)
        d.text((x + 2, 2), str(i * 100), fill=(255, 0, 0))
        d.text((2, y + 2), str(i * 100), fill=(255, 0, 0))
    return im


def data_url(im: Image.Image) -> str:
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=88)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def png_url(png: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(png).decode()


def clean_bbox(bb) -> list[float] | None:
    """模型给的框 → 合法的 [x0,y0,x1,y1]（0~1000，x0<x1，y0<y1）；不合法返回 None"""
    try:
        x0, y0, x1, y1 = (float(v) for v in bb)
    except (TypeError, ValueError):
        return None
    x0, x1, y0, y1 = max(0.0, min(x0, x1)), min(1000.0, max(x0, x1)), max(0.0, min(y0, y1)), min(1000.0, max(y0, y1))
    return [x0, y0, x1, y1] if x1 - x0 >= 20 and y1 - y0 >= 20 else None


def grow(bb: list[float], by: float) -> list[float]:
    return [max(0.0, bb[0] - by), max(0.0, bb[1] - by), min(1000.0, bb[2] + by), min(1000.0, bb[3] + by)]


def union(boxes: list[list[float]]) -> list[float]:
    return [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]


def crop(im: Image.Image, bb: list[float]) -> Image.Image:
    w, h = im.size
    return im.crop((int(bb[0] * w / 1000), int(bb[1] * h / 1000), int(bb[2] * w / 1000), int(bb[3] * h / 1000)))


def touches_edge(im: Image.Image, width: int = 3, min_ink: int = 4) -> bool:
    """裁出的图四条边上有没有笔迹穿过：有说明图可能被切掉了一部分（框偏紧）。笔迹 = 明显比整图平均更暗的像素；
    只看贴边的几像素宽的条带，条带里暗像素够多才算（排除零星噪点）"""
    g = im.convert("L")
    w, h = g.size
    if w <= 2 * width or h <= 2 * width:
        return False
    thr = ImageStat.Stat(g).mean[0] * 0.55
    for strip in ((0, 0, w, width), (0, h - width, w, h), (0, 0, width, h), (w - width, 0, w, h)):
        if sum(g.crop(strip).histogram()[: int(thr)]) >= min_ink:
            return True
    return False


def to_page_bbox(inner: list[float], region: list[float]) -> list[float]:
    """区域内的框（0~1000，相对区域）→ 页上的框"""
    rw, rh = region[2] - region[0], region[3] - region[1]
    return [region[0] + inner[0] * rw / 1000, region[1] + inner[1] * rh / 1000, region[0] + inner[2] * rw / 1000, region[1] + inner[3] * rh / 1000]


_LABEL = re.compile(r"^[A-Za-z][A-Za-z0-9′'’]?$")
_CAPTION = re.compile(r"^T\d+$", re.I)                 # 图下的题号标注（T5）不是点


def missing_labels(chk: dict) -> list[str]:
    """原图上有、重画图上没有的点字母（大小写不敏感，只比较单字母 / 字母加数字这类点标签）。模型没按要求列出标签时返回 []（不做这项检查）"""
    def norm(v) -> set[str]:
        return {str(x).strip().upper().replace("′", "'").replace("’", "'") for x in v if _LABEL.match(str(x).strip()) and not _CAPTION.match(str(x).strip())} if isinstance(v, list) else set()
    return sorted(norm(chk.get("orig_labels")) - norm(chk.get("redraw_labels")))


# ── 模型调用 ──
async def _ask(call, content: list[dict], attempt: int = 0) -> dict | None:
    """调一次模型并解析 JSON；格式不对再试一次（关长思考）；仍不行返回 None。网络 / 超时异常由调用方处理"""
    for a in range(2):
        res = await asyncio.wait_for(call([{"role": "user", "content": content}], max(attempt, a)), timeout=STEP_TIMEOUT)
        try:
            out = extract_json(res["text"])
            return out if isinstance(out, dict) else None
        except Exception:      # noqa: BLE001
            continue
    return None


def _img(url: str) -> dict:
    return {"type": "image_url", "image_url": {"url": url}}


async def locate(call, images: list[Image.Image], no: str, stem: str) -> tuple[str, Image.Image] | None:
    """定位这题的图：返回 (类型, 裁好的单图)。找不到返回 None（类型不支持时仍返回，由调用方判断）"""
    out = await _ask(call, [_img(data_url(with_grid(i))) for i in images] + [{"type": "text", "text": prompts.LOCATE.format(no=no, stem=stem)}])
    found = []
    for f in (out or {}).get("figures") or []:
        try:
            idx, bb = int(f["image"]) - 1, clean_bbox(f["bbox"])
        except (KeyError, TypeError, ValueError):
            continue
        if bb and 0 <= idx < len(images):
            found.append((idx, bb, str(f.get("kind") or "other")))
    if not found:
        return None
    idx, kind = found[0][0], found[0][2]
    same = [b for i, b, _ in found if i == idx]                         # 同一页上的多张图（如 图1 / 图2）合成一个区域一起重画
    coarse = union(same)
    region = grow(coarse, EXPAND)
    reg_im = crop(images[idx], region)
    refined = await _ask(call, [_img(data_url(with_grid(reg_im))), {"type": "text", "text": prompts.REFINE.format(no=no, kind=kind, stem=stem)}])
    inner = clean_bbox((refined or {}).get("bbox"))
    final = to_page_bbox(inner, region) if inner else coarse             # 精修失败退回粗框，由后面的对比校验兜底
    out = crop(images[idx], grow(final, PAD))
    for _ in range(EDGE_RETRIES):                                         # 框偏紧会把图的边缘切掉（如字母 C 被切一半）：边上有笔迹就再外扩重裁
        if not touches_edge(out):
            break
        final = grow(final, EDGE_GROW)
        out = crop(images[idx], grow(final, PAD))
    return kind, out


async def _attempt(call, orig: str, kind: str, attempt: int) -> Result:
    """一次「识别规格 → 渲染 → 对比校验」"""
    prompt = prompts.CIRCUIT if SUPPORTED[kind] == "circuit" else prompts.GEOMETRY
    spec = await _ask(call, [_img(orig), {"type": "text", "text": prompt}], attempt)
    if spec is None:
        return Result("failed", kind=kind, reason="spec_format")
    try:
        png = await asyncio.to_thread(figure.render, SUPPORTED[kind], spec)
    except figure.SpecError as e:
        logger.info("题图规格画不出来 kind={} err={}", kind, e)
        return Result("failed", kind=kind, reason="render")
    content = [_img(orig), _img(png_url(png)), {"type": "text", "text": prompts.CHECK}]
    checks = await asyncio.gather(*(_ask(call, content) for _ in range(CHECKS)))      # 多次独立校验都通过才放行：单次校验实测会误放行（漏画线、点不在线上也打 10 分）
    scores = []
    for chk in checks:
        try:
            scores.append(int((chk or {})["score"]))
        except (KeyError, TypeError, ValueError):
            return Result("failed", kind=kind, reason="check_format")
    score = min(scores)
    for chk in checks:
        if int(chk["score"]) < PASS_SCORE or chk.get("ok") is False:
            return Result("failed", kind=kind, score=score, reason="check_rejected: " + json.dumps(chk.get("diffs") or [], ensure_ascii=False)[:300])
        lost = missing_labels(chk)
        if lost:                                                          # 模型打分偏宽松：漏画点 / 元件（如被裁掉的 M、N 点）要靠确定性的标签对比拦下
            return Result("failed", kind=kind, score=score, reason="missing_labels: " + ",".join(lost))
    return Result("ok", kind=kind, png=png, score=score)


async def redraw(call, images: list[Image.Image], no: str, stem: str) -> Result:
    """一道题的图重画全流程；不抛异常（除取消），任何失败都落成 Result(failed)"""
    try:
        located = await locate(call, images, no, stem)
        if located is None:
            return Result("failed", reason="not_found")
        kind, im = located
        if kind not in SUPPORTED:
            return Result("failed", kind=kind, reason="unsupported")
        buf = io.BytesIO()
        im.save(buf, "PNG")
        orig = png_url(buf.getvalue())
        best: Result | None = None
        for attempt in range(TRIES):                                      # 同一道题两次独立识别结果会翻转（实测），多采样一次提高放行率；第二次关长思考（更快，也换个角度）
            res = await _attempt(call, orig, kind, attempt)
            if res.status == "ok":
                return res
            if best is None or (res.score or -1) > (best.score or -1):
                best = res
        assert best is not None
        return best
    except Exception as e:      # noqa: BLE001
        logger.warning("题图重画失败 no={} err={!r}", no, e)
        return Result("failed", reason=f"error: {type(e).__name__}")


# ── 落库与调度 ──
def _save_png(png: bytes) -> str:
    key = wrong_files.new_name("png", wrong_files.EXAM_DIR)
    path = wrong_files.PRIVATE_ROOT / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)
    return key


async def mark_pending(db: AsyncSession, paper_id: str, question_ids: list[str] | None = None, *, retry: bool = False) -> int:
    """把含图题标为 pending：默认只处理还没做过的（none）；retry=True 时失败的也重做。返回标记的题数"""
    states = ["none", "failed"] if retry else ["none"]
    q = select(EgQuestion).where(EgQuestion.paper_id == paper_id, EgQuestion.has_figure.is_(True), EgQuestion.figure_status.in_(states))
    if question_ids is not None:
        q = q.where(EgQuestion.id.in_(question_ids))
    rows = (await db.execute(q.execution_options(populate_existing=True))).scalars().all()
    for r in rows:
        r.figure_status, r.figure_path, r.figure_kind, r.figure_score = "pending", None, None, None
    await db.flush()
    return len(rows)


async def run_paper(paper_id: str, call=None, session_factory=None) -> None:
    """重画一份试卷里所有 pending 的题图（后台任务）。同一份试卷同时只跑一个：跑的过程中又新增的 pending 由它循环处理。每题独立：一道失败不影响其它"""
    if paper_id in _running:
        return
    _running.add(paper_id)
    try:
        while await _run_pending(paper_id, call, session_factory):
            pass
    finally:
        _running.discard(paper_id)


async def _run_pending(paper_id: str, call, session_factory) -> bool:
    """处理当前所有 pending 的题，返回是否处理了（有就再查一遍有没有新增的）"""
    sf = session_factory or AsyncSessionLocal
    async with sf() as db:
        qs = (await db.execute(select(EgQuestion).where(EgQuestion.paper_id == paper_id, EgQuestion.figure_status == "pending").order_by(EgQuestion.seq_no)
                               .execution_options(populate_existing=True))).scalars().all()
        if not qs:
            return False
        cfg = await exam_grading_config.load(db)
        do_call = exam_runner.make_call("grade_figure", cfg, call)
        pages = {p.page_no: p for p in (await db.execute(select(EgPage).where(EgPage.paper_id == paper_id))).scalars().all()}
        work = [(q.id, q.paper_no or str(q.seq_no), (q.stem_text or "")[:40].replace("\n", " "), q.page_no or 1) for q in qs]
        page_files = {n: p.image_path for n, p in pages.items()}
        sem, lock = asyncio.Semaphore(CONCURRENCY), asyncio.Lock()

        async def one(qid: str, no: str, stem: str, page_no: int) -> None:
            async with sem:
                started = time.monotonic()
                images = [im for im in (load_image(page_files.get(page_no)), load_image(page_files.get(page_no + 1))) if im is not None]
                res = await redraw(do_call, images, no, stem) if images else Result("failed", reason="no_page_image")
                key = _save_png(res.png) if res.png else None
                async with lock:
                    q = (await db.execute(select(EgQuestion).where(EgQuestion.id == qid).execution_options(populate_existing=True))).scalar_one_or_none()
                    if q is not None and q.figure_status == "pending":        # 期间被删 / 被重置的题不覆盖
                        q.figure_status, q.figure_path, q.figure_kind, q.figure_score = res.status, key, res.kind, res.score
                        await db.commit()
                logger.info("题图重画 paper={} no={} -> {} kind={} score={} reason={} {:.0f}s", paper_id, no, res.status, res.kind, res.score, res.reason, time.monotonic() - started)

        await asyncio.gather(*(one(*w) for w in work))
        return True


def spawn(paper_id: str, call=None, session_factory=None) -> None:
    """在后台启动一份试卷的题图重画（不等待）；任务引用放进集合防止被回收"""
    t = asyncio.create_task(run_paper(paper_id, call=call, session_factory=session_factory))
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)


async def sweep_pending(session_factory=None, now: datetime | None = None) -> int:
    """pending 超过 15 分钟（服务重启 / 任务中断）的题置为 failed，返回题数"""
    sf = session_factory or AsyncSessionLocal
    cutoff = (now or datetime.now(UTC)) - timedelta(minutes=STUCK_MINUTES)
    async with sf() as db:
        n = (await db.execute(text("UPDATE eg_questions SET figure_status = 'failed' WHERE figure_status = 'pending' AND updated_at < :c RETURNING 1"), {"c": cutoff})).rowcount
        await db.commit()
    if n:
        logger.warning("题图重画超时恢复：{} 道题置为 failed", n)
    return n or 0
