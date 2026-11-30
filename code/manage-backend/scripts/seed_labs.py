"""把 scripts/lab_specs/*.json 里的内置实验（弹簧振子、函数图像变换、杠杆平衡条件）写入实验库，作为已启用的初始数据。

幂等：按 meta.code 判断，已存在的跳过。用法（在 manage-backend 目录下）：
    .venv/bin/python scripts/seed_labs.py
这几个规格的自检结果来自前端回归测试（已通过），这里记为 pass；审核记为已通过，方便学生端一开始就有内容。
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import text  # noqa: E402

from app.core.database import AsyncSessionLocal  # noqa: E402
from app.services import lab_service  # noqa: E402

SPEC_DIR = Path(__file__).parent / "lab_specs"
ORDER = {"spring-oscillator": 10, "function-transform": 20, "lever-balance": 30}


async def main() -> None:
    async with AsyncSessionLocal() as db:
        for f in sorted(SPEC_DIR.glob("*.json")):
            spec = json.loads(f.read_text(encoding="utf-8"))
            meta = spec["meta"]
            if (await db.execute(text("SELECT 1 FROM lab_experiments WHERE code = :c AND deleted_at IS NULL"), {"c": meta["code"]})).first():
                print(f"跳过（已存在）：{meta['code']}")
                continue
            summary = (spec["lessons"][0].get("explain") or "")[:60]
            exp_id = await lab_service.create(db, None, meta["name"], meta["subject"], meta.get("grade"), summary, ORDER.get(meta["code"], 100), spec, {"ok": True, "issues": []})
            vid = (await db.execute(text("SELECT current_version_id FROM lab_experiments WHERE id = :i"), {"i": exp_id})).scalar()
            await db.execute(text("UPDATE lab_experiment_versions SET review_status = 'approved', review_note = '内置实验，已通过回归测试' WHERE id = :v"), {"v": vid})
            await lab_service.publish(db, 0, exp_id, vid)
            print(f"已写入并启用：{meta['code']}")
        await db.commit()


if __name__ == "__main__":
    asyncio.run(main())
