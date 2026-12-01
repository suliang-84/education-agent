"""试卷批改的 ORM 模型：表名、关键列、与迁移 SQL 的列一致"""
import re
from pathlib import Path

from app.models.exam import EgPage, EgPaper, EgQuestion, EgTask

SQL = (Path(__file__).resolve().parents[1] / "migrations" / "add_exam_grading.sql").read_text(encoding="utf-8")


def sql_columns(table: str) -> set[str]:
    body = re.search(rf"CREATE TABLE IF NOT EXISTS {table} \((.*?)\n\);", SQL, re.S).group(1)
    return {m.group(1) for m in (re.match(r"\s+(\w+)\s+[A-Z]", line) for line in body.splitlines()) if m and m.group(1) != "CONSTRAINT"}


def test_table_names():
    assert [m.__tablename__ for m in (EgPaper, EgPage, EgQuestion, EgTask)] == ["eg_papers", "eg_pages", "eg_questions", "eg_tasks"]


def test_model_columns_match_migration():
    for model in (EgPaper, EgPage, EgQuestion, EgTask):
        assert {c.name for c in model.__table__.columns} == sql_columns(model.__tablename__), model.__tablename__


def test_models_are_registered_in_package():
    import app.models as models
    assert models.EgPaper is EgPaper and models.EgQuestion is EgQuestion
