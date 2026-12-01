"""试卷批改质量验证（手动，调用真实大模型）：拿一份试卷的照片跑「识别 → 判分」，打印每题结果，用来评估准确率。

用法（在 manage-backend 目录下）：
    uv run python scripts/try_exam_grading.py --subject 数学 --grade 八年级 p1.jpg p2.jpg p3.jpg
    uv run python scripts/try_exam_grading.py --subject 数学 --grade 八年级 --no-grade p1.jpg      # 只测识别
    uv run python scripts/try_exam_grading.py --subject 数学 --grade 八年级 --out /tmp/r.json p1.jpg
图片按页序依次传入。不读写数据库：知识点候选集为空，所以不测知识点映射；每次运行会产生真实的大模型费用。
"""
import argparse
import asyncio
import base64
import json
import mimetypes
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core import llm  # noqa: E402
from app.services import exam_grading, exam_recognition  # noqa: E402

MAX_MB = 8


def data_url(path: Path) -> str:
    kind = mimetypes.guess_type(path.name)[0] or "image/jpeg"
    if path.stat().st_size > MAX_MB * 1024 * 1024:
        print(f"⚠ {path.name} 超过 {MAX_MB}MB，真实上传时前端会先压缩到长边 2000px；这里原样发送，可能被模型拒绝")
    return f"data:{kind};base64,{base64.b64encode(path.read_bytes()).decode()}"


async def recognize(subject: str, grade: str, images: list[Path]) -> tuple[list[dict], dict]:
    usage = {"prompt_tokens": 0, "completion_tokens": 0}

    async def one(i: int, p: Path) -> dict:
        t = time.time()
        msgs = exam_recognition.build_messages(subject, grade, i, len(images), data_url(p))
        r = await llm.chat_messages(msgs, vision=True, temperature=0)
        usage["prompt_tokens"] += r["usage"]["prompt_tokens"]
        usage["completion_tokens"] += r["usage"]["completion_tokens"]
        page = exam_recognition.parse_page(r["text"])
        print(f"  第 {i} 页：识别 {len(page['questions'])} 题，{time.time() - t:.1f}s，模型 {r['model']}"
              + (f"，备注：{page['page_note']}" if page["page_note"] else ""))
        return page

    pages = await asyncio.gather(*(one(i, p) for i, p in enumerate(images, start=1)))
    return exam_recognition.merge_pages(list(pages)), usage


async def grade(subject: str, grade_name: str, questions: list[dict]) -> tuple[dict[int, dict], dict]:
    usage = {"prompt_tokens": 0, "completion_tokens": 0}
    settled: dict[int, dict] = {}
    todo = []
    for q in questions:
        s = exam_grading.presettle(q)
        if s:
            settled[q["seq_no"]] = s
        else:
            todo.append(q)

    async def one(batch: list[dict]) -> None:
        try:
            r = await llm.chat_messages(exam_grading.build_messages(subject, grade_name, batch, []), temperature=0, max_tokens=6000)
            usage["prompt_tokens"] += r["usage"]["prompt_tokens"]
            usage["completion_tokens"] += r["usage"]["completion_tokens"]
            settled.update(exam_grading.parse_batch(r["text"], batch, []))
        except Exception as e:      # 与正式流程一致：整批失败 → 无法判定
            print(f"  ⚠ 批次 {batch[0]['seq_no']}~{batch[-1]['seq_no']} 失败：{e}")
            settled.update({q["seq_no"]: exam_grading.failed_batch_result() for q in batch})

    await asyncio.gather(*(one(b) for b in exam_grading.batches(todo)))
    return settled, usage


def show(questions: list[dict], settled: dict[int, dict]) -> None:
    for q in questions:
        flags = ("⚠核对 " if q["needs_check"] else "") + ("▣含图 " if q["has_figure"] else "") + ("○未答 " if q["is_blank"] else "")
        print(f"\n[{q['seq_no']}] 第{q['page_no']}页 {q['question_type'] or '?'} {flags}")
        print(f"  题干：{q['stem_text'][:120]}")
        print(f"  作答：{q['student_answer'] or '（空）'}")
        s = settled.get(q["seq_no"])
        if s:
            print(f"  判定：{exam_grading.LABEL[s['result']]}（把握 {s['judge_confidence']}）  参考答案：{s['reference_answer']}")
            if s["wrong_reason"]:
                print(f"  说明：{s['wrong_reason']}")


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("images", nargs="+", type=Path)
    ap.add_argument("--subject", required=True)
    ap.add_argument("--grade", required=True)
    ap.add_argument("--no-grade", action="store_true", help="只测识别，不判分")
    ap.add_argument("--out", type=Path, default=None, help="把结果存成 JSON，方便对照")
    a = ap.parse_args()
    for p in a.images:
        if not p.is_file():
            sys.exit(f"找不到图片：{p}")

    print(f"识别 {len(a.images)} 页 …")
    questions, u1 = await recognize(a.subject, a.grade, a.images)
    print(f"合并后共 {len(questions)} 题；token：{u1}")
    settled: dict[int, dict] = {}
    if not a.no_grade:
        print("判分 …")
        settled, u2 = await grade(a.subject, a.grade, questions)
        print(f"token：{u2}")
    show(questions, settled)
    if settled:
        print("\n汇总：", exam_grading.summarize([settled[q["seq_no"]]["result"] for q in questions]))
    if a.out:
        a.out.write_text(json.dumps({"questions": questions, "settled": {str(k): v for k, v in settled.items()}}, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"已保存：{a.out}")


if __name__ == "__main__":
    asyncio.run(main())
