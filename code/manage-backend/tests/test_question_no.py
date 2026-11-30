"""去题干开头的题号（纯函数）"""
import pytest

from app.services.question_no import strip_question_no as f


@pytest.mark.parametrize("src,out", [
    ("2. 已知一个三角形", "已知一个三角形"),
    ("2、已知一个三角形", "已知一个三角形"),
    ("12．已知", "已知"),
    ("3) 计算", "计算"),
    ("3）计算", "计算"),
    ("  5. 计算", "计算"),
    ("第3题：计算", "计算"),
    ("第 3 题 计算", "计算"),
    ("例2 计算", "计算"),
    ("【例2】计算", "计算"),
    ("例题3：计算", "计算"),
    ("【4】计算", "计算"),
    ("（3）计算 x 的值", "计算 x 的值"),       # 唯一的序号 → 题号
    ("① 计算 x 的值", "计算 x 的值"),
])
def test_strips_leading_number(src, out):
    assert f(src) == out


@pytest.mark.parametrize("src", [
    "2.5 厘米的线段",                         # 小数
    "3x + 2 = 5，求 x",                        # 系数
    "已知 x=2. 求值",                           # 不在开头
    "A. 2<x<8",                                # 选项
    "100 个苹果分给 3 人",                     # 没有标点
    "（1）求 x；（2）求 y",                    # 多小问：开头的（1）是小问序号，保留
    "① 求 x ② 求 y",
    "2.",                                      # 整条只有题号：不清成空
    "",
])
def test_keeps_content(src):
    assert f(src) == src


def test_only_leading_number_removed_sub_questions_kept():
    assert f("2. 已知函数 y=x。（1）求值；（2）求范围") == "已知函数 y=x。（1）求值；（2）求范围"
    assert f("第2题（1）求值（2）求范围") == "（1）求值（2）求范围"


def test_none():
    assert f(None) is None
