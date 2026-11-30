"""LaTeX → 普通符号（纯函数）"""
import pytest

from app.services.plain_math import to_plain


@pytest.mark.parametrize("src,out", [
    ("$3$ 和 $5$，第三边长为 $x$", "3 和 5，第三边长为 x"),
    ("A. $2<x<8$ B. $2\\le x\\le 8$ C. $3<x<7$ D. $3\\le x\\le 7$", "A. 2<x<8 B. 2≤x≤8 C. 3<x<7 D. 3≤x≤7"),
    ("$x^2+1$", "x²+1"),
    ("$\\frac{1}{2}$", "1/2"),
    ("$\\frac{a+b}{c}$", "(a+b)/c"),
    ("$\\sqrt{2}$、$\\sqrt{x+1}$", "√2、√(x+1)"),
    ("$\\angle A=35^\\circ$", "∠A=35°"),
    ("$\\angle A = 35^{\\circ}$", "∠A = 35°"),
    ("$3\\times 4\\div 2$", "3×4÷2"),
    ("$a\\leq b$ 与 $a\\geq b$", "a≤b 与 a≥b"),
    ("$\\text{面积}=\\frac{1}{2}ab$", "面积=1/2ab"),
    ("$$x_1+x_2$$", "x₁+x₂"),
])
def test_converts_latex(src, out):
    assert to_plain(src) == out


def test_plain_text_untouched():
    assert to_plain("已知 x²≤4，求 x") == "已知 x²≤4，求 x"
    assert to_plain(None) is None
    assert to_plain("") == ""


def test_single_dollar_not_paired_is_kept():
    assert to_plain("这本书 $5") == "这本书 $5"       # 没有成对的 $ 不动，避免误删金额


def test_unknown_command_is_kept_not_lost():
    assert "\\unknown" in to_plain("$\\unknown{a}$")
