"""题图重画：坐标 / 框的纯函数、渲染器、单题流程（假模型）、落库与状态流转、巡检、接口输出"""
import json
from datetime import UTC, datetime, timedelta

import pytest
from PIL import Image
from sqlalchemy import select, text

from app.models.exam import EgQuestion
from app.services import exam_figure, exam_paper, figure, wrong_files
from tests.exam_factory import (  # noqa: F401
    PNG,  # noqa: F401  (autouse 夹具随导入生效)
    _cleanup_page_files,
    _no_auto_figures,
)
from tests.test_exam_runner import add_questions, make_paper

TRI = {"points": [{"id": "A", "xy": [50, 80]}, {"id": "B", "xy": [10, 10]}, {"id": "C", "xy": [90, 10]}, {"id": "D", "def": ["midpoint", "B", "C"]}],
       "segments": [["A", "B"], ["B", "C"], ["C", "A"], ["A", "D"]], "right_angles": [["A", "D", "B"]]}
CIRCUIT = {"nodes": {"a": [10, 10], "b": [10, 50], "c": [60, 50], "d": [60, 10]}, "wires": [["a", "b", "c", "d", "a"]],
           "parts": [{"kind": "battery", "from": "a", "to": "b"}, {"kind": "resistor", "from": "b", "to": "c", "label": "R"}]}


# ── 纯函数 ──
def test_clean_bbox_orders_clamps_and_rejects_tiny():
    assert exam_figure.clean_bbox([300, 400, 100, 200]) == [100, 200, 300, 400]
    assert exam_figure.clean_bbox([-50, 0, 1200, 500]) == [0, 0, 1000, 500]
    assert exam_figure.clean_bbox([10, 10, 20, 500]) is None          # 太窄
    assert exam_figure.clean_bbox("x") is None
    assert exam_figure.clean_bbox(None) is None


def test_grow_union_and_region_mapping():
    assert exam_figure.grow([10, 20, 900, 990], 50) == [0, 0, 950, 1000]
    assert exam_figure.union([[100, 100, 300, 300], [200, 50, 500, 250]]) == [100, 50, 500, 300]
    region = [200, 400, 600, 800]                                      # 区域宽 400 高 400
    assert exam_figure.to_page_bbox([0, 0, 1000, 1000], region) == region
    assert exam_figure.to_page_bbox([500, 500, 1000, 1000], region) == [400, 600, 600, 800]


def _ink_image(draw_fn):
    from PIL import ImageDraw
    im = Image.new("RGB", (200, 150), "white")
    draw_fn(ImageDraw.Draw(im))
    return im


def test_touches_edge_detects_ink_crossing_the_border():
    assert not exam_figure.touches_edge(Image.new("RGB", (200, 150), "white"))                       # 空白
    assert not exam_figure.touches_edge(_ink_image(lambda d: d.line([(40, 40), (150, 100)], fill="black", width=3)))   # 笔迹都在里面
    assert exam_figure.touches_edge(_ink_image(lambda d: d.line([(100, 50), (199, 50)], fill="black", width=3)))      # 右边被切
    assert exam_figure.touches_edge(_ink_image(lambda d: d.line([(60, 0), (60, 80)], fill="black", width=3)))         # 上边被切
    assert not exam_figure.touches_edge(_ink_image(lambda d: d.point((0, 0), fill="black")))                          # 零星噪点不算


async def test_locate_expands_the_box_when_the_crop_touches_the_edge(monkeypatch):
    sizes = []

    def fake_touches(im, *a, **k):
        sizes.append(im.size)
        return len(sizes) == 1                                       # 第一次裁出来贴边，扩一次后就好了
    monkeypatch.setattr(exam_figure, "touches_edge", fake_touches)
    out = await exam_figure.locate(lambda m, a: FakeModel()(m), imgs(), "5", "如图")
    assert out is not None and len(sizes) == 2 and sizes[1][0] > sizes[0][0]


def test_crop_and_grid_keep_expected_sizes():
    im = Image.new("RGB", (1000, 500), "white")
    assert exam_figure.crop(im, [100, 200, 600, 800]).size == (500, 300)
    assert exam_figure.with_grid(im).size == im.size
    assert exam_figure.data_url(im).startswith("data:image/jpeg;base64,")


# ── 渲染器 ──
def test_render_geometry_and_circuit_return_png():
    for kind, spec in (("geometry", TRI), ("function", TRI), ("circuit", CIRCUIT)):
        assert figure.render(kind, spec)[:8] == b"\x89PNG\r\n\x1a\n"


def test_geometry_derived_points_are_solved():
    pts = figure.geometry.solve_points(TRI["points"])
    assert list(pts["D"]) == [50, 10]
    foot = figure.geometry.solve_points([{"id": "A", "xy": [0, 0]}, {"id": "B", "xy": [10, 0]}, {"id": "P", "xy": [4, 5]}, {"id": "F", "def": ["foot", "P", "A", "B"]}])
    assert list(foot["F"]) == [4, 0]


@pytest.mark.parametrize("kind,spec", [
    ("geometry", {"points": [{"id": "A", "xy": [1, 1]}]}),                                   # 点太少
    ("geometry", {"points": "oops"}),
    ("circuit", {"nodes": {"a": [0, 0], "b": [1, 1]}, "parts": []}),                         # 没有元件
    ("circuit", {"nodes": {"a": [0, 0], "b": [9, 9]}, "parts": [{"kind": "flux_capacitor", "from": "a", "to": "b"}]}),
    ("circuit", {"nodes": {"a": [0, 0], "b": [9, 9]}, "parts": [{"kind": "resistor", "from": "a", "to": "zzz"}]}),   # 引用不存在的节点
    ("chemistry", TRI),                                                                      # 不支持的类型
    ("geometry", ["not", "a", "dict"]),
])
def test_render_rejects_bad_specs(kind, spec):
    with pytest.raises(figure.SpecError):
        figure.render(kind, spec)


# ── 单题流程（假模型） ──
class FakeModel:
    """按提示词里的特征词识别是哪一步，返回预设；记录每步被调用的次数"""

    def __init__(self, figures=None, refine=None, spec=TRI, check=None, spec_seq=None, check_seq=None):
        self.figures = figures if figures is not None else [{"image": 1, "bbox": [100, 100, 500, 500], "kind": "geometry"}]
        self.refine, self.spec, self.spec_seq = refine if refine is not None else {"bbox": [50, 50, 950, 950]}, spec, spec_seq
        self.check = check if check is not None else {"score": 9, "ok": True, "diffs": []}
        self.check_seq = check_seq
        self.calls: list[str] = []

    async def __call__(self, messages):
        t = messages[0]["content"][-1]["text"]
        if "所有图形" in t:
            step, out = "locate", {"figures": self.figures}
        elif "紧致外框" in t:
            step, out = "refine", self.refine
        elif "几何图识别助手" in t or "电路图识别助手" in t:
            step = "spec"
            out = self.spec_seq.pop(0) if self.spec_seq else self.spec
        else:
            step, out = "check", self.check_seq.pop(0) if self.check_seq else self.check
        self.calls.append(step)
        if isinstance(out, BaseException):
            raise out
        return {"text": out if isinstance(out, str) else json.dumps(out), "usage": {}, "model": "fake"}


def imgs(n=1):
    return [Image.new("RGB", (800, 1000), "white") for _ in range(n)]


async def run(fake, n=1):
    return await exam_figure.redraw(lambda m, a: fake(m), imgs(n), "5", "如图，在△ABC中")


async def test_redraw_ok_runs_all_steps_and_returns_png():
    fake = FakeModel()
    res = await run(fake)
    assert (res.status, res.kind, res.score) == ("ok", "geometry", 9)
    assert res.png[:4] == b"\x89PNG"
    assert fake.calls == ["locate", "refine", "spec", "check", "check"]          # 校验做两次，都要通过


async def test_redraw_circuit_uses_circuit_spec():
    res = await run(FakeModel(figures=[{"image": 1, "bbox": [100, 100, 500, 500], "kind": "circuit"}], spec=CIRCUIT))
    assert (res.status, res.kind) == ("ok", "circuit")


async def test_redraw_not_found():
    res = await run(FakeModel(figures=[]))
    assert (res.status, res.reason) == ("failed", "not_found")


async def test_redraw_unsupported_kind_skips_later_steps():
    fake = FakeModel(figures=[{"image": 1, "bbox": [100, 100, 500, 500], "kind": "chemistry"}])
    res = await run(fake)
    assert (res.status, res.kind, res.reason) == ("failed", "chemistry", "unsupported")
    assert "spec" not in fake.calls and "check" not in fake.calls


async def test_redraw_falls_back_to_coarse_box_when_refine_fails():
    res = await run(FakeModel(refine={"bbox": None}))
    assert res.status == "ok"


async def test_redraw_resamples_once_and_passes_on_second_try():
    """同一道题两次独立识别结果会翻转：第一次校验不过，第二次过了就放行"""
    bad, good = {"score": 3, "ok": False, "diffs": ["x"]}, {"score": 9, "ok": True, "diffs": []}
    fake = FakeModel(check_seq=[bad, bad, good, good])
    res = await run(fake)
    assert (res.status, res.score) == ("ok", 9)
    assert fake.calls.count("spec") == 2 and fake.calls.count("locate") == 1          # 定位只做一次


async def test_redraw_stops_after_two_tries_and_keeps_the_best_failure():
    a, b = {"score": 5, "ok": False, "diffs": ["a"]}, {"score": 2, "ok": False, "diffs": ["b"]}
    fake = FakeModel(check_seq=[a, a, b, b])
    res = await run(fake)
    assert (res.status, res.score) == ("failed", 5) and fake.calls.count("spec") == exam_figure.TRIES


async def test_redraw_low_score_is_rejected_with_reason():
    res = await run(FakeModel(check={"score": 3, "ok": False, "diffs": ["缺了一条线"]}))
    assert (res.status, res.score) == ("failed", 3)
    assert "缺了一条线" in res.reason and res.png is None


async def test_redraw_check_says_not_ok_even_with_high_score():
    assert (await run(FakeModel(check={"score": 9, "ok": False, "diffs": []}))).status == "failed"


async def test_redraw_needs_every_independent_check_to_pass():
    """单次校验会误放行：两次校验里只要有一次不过（哪怕另一次给 10 分）就不放行"""
    fake = FakeModel(check_seq=[{"score": 10, "ok": True, "diffs": []}, {"score": 4, "ok": False, "diffs": ["缺了 DF 线"]}] * 2)
    res = await run(fake)
    assert (res.status, res.score) == ("failed", 4) and "缺了 DF 线" in res.reason


async def test_redraw_rejects_when_original_labels_are_missing_from_redraw():
    """模型给 9 分，但原图上的点 M、N 没出现在重画图里：标签对比拦下"""
    res = await run(FakeModel(check={"score": 9, "ok": True, "diffs": [], "orig_labels": ["A", "B", "M", "N"], "redraw_labels": ["a", "B"]}))
    assert (res.status, res.reason) == ("failed", "missing_labels: M,N")


async def test_redraw_passes_when_redraw_has_all_labels_or_extra_ones():
    chk = {"score": 9, "ok": True, "diffs": [], "orig_labels": ["A", "B'"], "redraw_labels": ["A", "B′", "C"]}
    assert (await run(FakeModel(check=chk))).status == "ok"


def test_missing_labels_ignores_non_point_labels_and_missing_lists():
    assert exam_figure.missing_labels({"orig_labels": ["图1", "T5", "A", "10"], "redraw_labels": ["A"]}) == []
    assert exam_figure.missing_labels({"orig_labels": ["A"]}) == ["A"]
    assert exam_figure.missing_labels({"score": 9}) == []              # 没按要求列标签：不做这项检查
    assert exam_figure.missing_labels({"orig_labels": "A", "redraw_labels": None}) == []


async def test_redraw_bad_check_format_fails():
    assert (await run(FakeModel(check={"nope": 1}))).reason == "check_format"


async def test_redraw_retries_spec_once_when_render_fails():
    fake = FakeModel(spec_seq=[{"points": "bad"}, TRI])
    res = await run(fake)
    assert res.status == "ok" and fake.calls.count("spec") == 2


async def test_redraw_gives_up_when_spec_never_renders():
    res = await run(FakeModel(spec={"points": "bad"}))
    assert (res.status, res.reason) == ("failed", "render")


async def test_redraw_recovers_from_garbled_json_once():
    fake = FakeModel(spec_seq=["这不是 JSON", TRI])
    assert (await run(fake)).status == "ok"


async def test_redraw_model_error_becomes_failed_not_exception():
    res = await run(FakeModel(spec=RuntimeError("boom")))
    assert res.status == "failed" and res.reason.startswith("error")


async def test_redraw_merges_boxes_on_same_page():
    fake = FakeModel(figures=[{"image": 1, "bbox": [100, 100, 300, 300], "kind": "geometry"}, {"image": 1, "bbox": [400, 100, 600, 300], "kind": "geometry"}])
    assert (await run(fake)).status == "ok"


async def test_redraw_ignores_figure_pointing_at_missing_image():
    assert (await run(FakeModel(figures=[{"image": 2, "bbox": [100, 100, 500, 500], "kind": "geometry"}]), n=1)).reason == "not_found"


# ── 落库与状态流转 ──
def figure_call(fake):
    return lambda m: fake(m)


def real_pages(db_paper_pages):
    """测试页图是假 PNG（读不出来）：把页文件换成真图"""
    for g in db_paper_pages:
        Image.new("RGB", (800, 1000), "white").save(wrong_files.PRIVATE_ROOT / g.image_path)


async def setup_paper(db, student, specs):
    p = await make_paper(db, student, 2, status="graded")
    await add_questions(db, p, specs)
    from app.models.exam import EgPage
    real_pages((await db.execute(select(EgPage).where(EgPage.paper_id == p.id))).scalars().all())
    return p


async def test_mark_pending_only_marks_figure_questions_not_done_before(rollback_db, student):
    p = await setup_paper(rollback_db, student, [(1, {"has_figure": True}), (2, {"has_figure": False}), (3, {"has_figure": True, "figure_status": "ok"}),
                                                  (4, {"has_figure": True, "figure_status": "failed"})])
    assert await exam_figure.mark_pending(rollback_db, p.id) == 1                       # 默认只做还没做过的
    assert await exam_figure.mark_pending(rollback_db, p.id, retry=True) == 1           # 重试连失败的一起重做（seq 1 已 pending 不再算）
    rows = {q.seq_no: q.figure_status for q in (await rollback_db.execute(select(EgQuestion).where(EgQuestion.paper_id == p.id).execution_options(populate_existing=True))).scalars()}
    assert rows == {1: "pending", 2: "none", 3: "ok", 4: "pending"}


async def test_run_paper_saves_ok_and_failed_results(rollback_db, student, session_factory):
    p = await setup_paper(rollback_db, student, [(1, {"has_figure": True, "page_no": 1}), (2, {"has_figure": True, "page_no": 2})])
    await exam_figure.mark_pending(rollback_db, p.id)
    results = [FakeModel(), FakeModel(figures=[])]               # 第 1 题成功，第 2 题找不到图
    qs_by_stem = {}

    async def call(messages):
        t = messages[0]["content"][-1]["text"]
        if "所有图形" in t:                                        # 按题号分配：题干「第1题」→ 成功，「第2题」→ 找不到
            qs_by_stem["cur"] = results[0] if "第1题" in t else results[1]
        return await qs_by_stem["cur"](messages)
    await exam_figure.run_paper(p.id, call=call, session_factory=session_factory)
    rows = {q.seq_no: q for q in (await rollback_db.execute(select(EgQuestion).where(EgQuestion.paper_id == p.id).execution_options(populate_existing=True))).scalars()}
    assert rows[1].figure_status == "ok" and rows[1].figure_kind == "geometry" and rows[1].figure_score == 9
    assert wrong_files.file_path(rows[1].figure_path).read_bytes()[:4] == b"\x89PNG"
    assert rows[2].figure_status == "failed" and rows[2].figure_path is None
    wrong_files.file_path(rows[1].figure_path).unlink()


async def test_run_paper_page_image_missing_marks_failed(rollback_db, student, session_factory):
    p = await make_paper(rollback_db, student, 1, status="graded")               # 页图是假 PNG，读不出来
    await add_questions(rollback_db, p, [(1, {"has_figure": True})])
    await exam_figure.mark_pending(rollback_db, p.id)
    await exam_figure.run_paper(p.id, call=figure_call(FakeModel()), session_factory=session_factory)
    q = (await rollback_db.execute(select(EgQuestion).where(EgQuestion.paper_id == p.id).execution_options(populate_existing=True))).scalar_one()
    assert q.figure_status == "failed"


async def test_run_paper_does_not_touch_question_reset_meanwhile(rollback_db, student, session_factory):
    p = await setup_paper(rollback_db, student, [(1, {"has_figure": True})])
    await exam_figure.mark_pending(rollback_db, p.id)

    async def call(messages):
        await rollback_db.execute(text("UPDATE eg_questions SET figure_status = 'none' WHERE paper_id = CAST(:p AS uuid)"), {"p": p.id})     # 重画期间被重置
        return await FakeModel()(messages)
    await exam_figure.run_paper(p.id, call=call, session_factory=session_factory)
    q = (await rollback_db.execute(select(EgQuestion).where(EgQuestion.paper_id == p.id).execution_options(populate_existing=True))).scalar_one()
    assert q.figure_status == "none" and q.figure_path is None


async def test_sweep_pending_fails_only_old_pending(rollback_db, student, session_factory):
    p = await setup_paper(rollback_db, student, [(1, {"has_figure": True, "figure_status": "pending"}), (2, {"has_figure": True, "figure_status": "pending"}),
                                                  (3, {"has_figure": True, "figure_status": "ok"})])
    old = datetime.now(UTC) - timedelta(minutes=20)
    await rollback_db.execute(text("UPDATE eg_questions SET updated_at = :t WHERE paper_id = CAST(:p AS uuid) AND seq_no IN (1, 3)"), {"t": old, "p": p.id})
    assert await exam_figure.sweep_pending(session_factory=session_factory) == 1
    rows = {q.seq_no: q.figure_status for q in (await rollback_db.execute(select(EgQuestion).where(EgQuestion.paper_id == p.id).execution_options(populate_existing=True))).scalars()}
    assert rows == {1: "failed", 2: "pending", 3: "ok"}


# ── 接口输出 ──
def test_question_view_exposes_figure_only_for_figure_questions():
    base = dict(graded=True, kp_names={}, record_id=None, rejudge_limit=3)
    plain = EgQuestion(seq_no=1, stem_text="x", has_figure=False, figure_status="none", rejudge_count=0)
    assert exam_paper.question_view(plain, **base)["figure"] is None
    ok = EgQuestion(seq_no=2, stem_text="x", has_figure=True, figure_status="ok", figure_kind="circuit", rejudge_count=0)
    assert exam_paper.question_view(ok, **base, figure_url="/u")["figure"] == {"status": "ok", "url": "/u", "kind": "circuit"}
    failed = EgQuestion(seq_no=3, stem_text="x", has_figure=True, figure_status="failed", rejudge_count=0)
    assert exam_paper.question_view(failed, **base)["figure"] == {"status": "failed", "url": None, "kind": None}


# ── 识别完成后自动触发 ──
async def test_recognition_marks_figure_questions_pending_and_spawns(rollback_db, student, session_factory, monkeypatch):
    from app.services import exam_runner
    from tests.exam_factory import Fake
    from tests.test_exam_runner import rq
    monkeypatch.setattr(exam_figure, "AUTO", True)
    spawned = []
    monkeypatch.setattr(exam_figure, "spawn", lambda pid, call=None, session_factory=None: spawned.append(pid))
    p = await make_paper(rollback_db, student, 1)
    await exam_runner.run_recognition(p.id, call=Fake(pages={1: [rq("如图，求角", has_figure=True), rq("普通题")]}), session_factory=session_factory)
    rows = {q.stem_text: q.figure_status for q in (await rollback_db.execute(select(EgQuestion).where(EgQuestion.paper_id == p.id).execution_options(populate_existing=True))).scalars()}
    assert rows == {"如图，求角": "pending", "普通题": "none"}
    assert spawned == [p.id]


async def test_recognition_does_not_start_figures_when_switch_is_off(rollback_db, student, session_factory, monkeypatch):
    from app.services import exam_grading_config, exam_runner
    from tests.exam_factory import Fake, cfg
    from tests.test_exam_runner import rq
    monkeypatch.setattr(exam_figure, "AUTO", True)
    monkeypatch.setattr(exam_grading_config, "load", cfg(figure_redraw=False))
    spawned = []
    monkeypatch.setattr(exam_figure, "spawn", lambda pid, call=None, session_factory=None: spawned.append(pid))
    p = await make_paper(rollback_db, student, 1)
    await exam_runner.run_recognition(p.id, call=Fake(pages={1: [rq("如图，求角", has_figure=True)]}), session_factory=session_factory)
    q = (await rollback_db.execute(select(EgQuestion).where(EgQuestion.paper_id == p.id).execution_options(populate_existing=True))).scalar_one()
    assert q.figure_status == "none" and spawned == []


async def test_detail_tells_the_page_whether_figure_redraw_is_on(rollback_db, student, monkeypatch):
    from app.services import exam_grading_config
    from tests.exam_factory import cfg
    p = await make_paper(rollback_db, student, 1, status="graded")
    assert (await exam_paper.paper_detail(rollback_db, p))["figure_redraw"] is True
    monkeypatch.setattr(exam_grading_config, "load", cfg(figure_redraw=False))
    assert (await exam_paper.paper_detail(rollback_db, p))["figure_redraw"] is False
