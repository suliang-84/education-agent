"""老错题补全：让 AI 给还没有错因的平台训练错题判断错因（学生改过的不动）。

用法（在 manage-backend 目录下）：
    uv run python scripts/backfill_wrong_causes.py                 # 最近的 50 条
    uv run python scripts/backfill_wrong_causes.py --limit 200     # 指定条数
    uv run python scripts/backfill_wrong_causes.py --student 48    # 只补某个学生
每条错题调用一次大模型；信息不足 / 把握不大的会被跳过（不标），可以之后再跑。
"""
import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import wrong_cause  # noqa: E402


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=50)
    ap.add_argument("--student", type=int, default=None)
    ap.add_argument("--concurrency", type=int, default=3)
    a = ap.parse_args()
    stats = await wrong_cause.backfill(limit=a.limit, student_id=a.student, concurrency=a.concurrency)
    print(f"共 {stats['total']} 条：已标注 {stats['set']}，跳过（信息不足 / 把握不大）{stats['skip']}，失败 {stats['fail']}")


if __name__ == "__main__":
    asyncio.run(main())
