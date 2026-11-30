"""把 LaTeX 公式标记转成普通符号（纯函数，可单测）。

模型偶尔仍会输出 `$x^2$`、`\\le` 这类 LaTeX，前端没有公式渲染，会原样露出来。入库前过一遍：
`$...$` 去掉定界符，常见命令换成 Unicode 符号（≤ ≥ × ÷ √ ² π ∠ °），`\\frac{a}{b}` 写成 a/b。
只处理成对的 `$...$` 内部，不动正文里的其他字符；转不了的复杂命令保留原样，不会丢内容。
"""
import re

_SYMBOLS = {
    r"\leq": "≤", r"\le": "≤", r"\geq": "≥", r"\ge": "≥", r"\neq": "≠", r"\ne": "≠", r"\approx": "≈",
    r"\times": "×", r"\div": "÷", r"\pm": "±", r"\cdot": "·", r"\pi": "π", r"\angle": "∠", r"\triangle": "△",
    r"\circ": "°", r"\degree": "°", r"\infty": "∞", r"\therefore": "∴", r"\because": "∵", r"\perp": "⊥",
    r"\parallel": "∥", r"\cong": "≌", r"\sim": "∽", r"\in": "∈", r"\cup": "∪", r"\cap": "∩",
    r"\alpha": "α", r"\beta": "β", r"\theta": "θ", r"\Delta": "Δ", r"\%": "%",
    r"\rightarrow": "→", r"\to": "→", r"\Rightarrow": "⇒", r"\leftrightarrow": "↔",
}
_SPACING = [r"\left", r"\right", r"\,", r"\;", r"\:", r"\!", r"\quad", r"\qquad", r"\ "]
_SUP = str.maketrans("0123456789+-n", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻ⁿ")
_SUB = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
_PAIR = re.compile(r"\$\$(.+?)\$\$|\$(.+?)\$", re.S)
_BRACE = r"\{([^{}]*)\}"


def _wrap(s: str) -> str:
    """分子 / 分母 / 根号内容含运算符或空格时加括号，避免 a+b/c 的歧义"""
    s = s.strip()
    return s if re.fullmatch(r"[\w.°π]+", s) else f"({s})"


def _inner(s: str) -> str:
    for _ in range(3):   # 嵌套命令（分数里套根号）多过几遍
        s = re.sub(r"\\d?frac" + _BRACE + _BRACE, lambda m: f"{_wrap(m[1])}/{_wrap(m[2])}", s)
        s = re.sub(r"\\sqrt\[3\]" + _BRACE, lambda m: f"³√{_wrap(m[1])}", s)
        s = re.sub(r"\\sqrt" + _BRACE, lambda m: f"√{_wrap(m[1])}", s)
        s = re.sub(r"\\(?:text|mathrm|mathbf|operatorname)" + _BRACE, lambda m: m[1], s)
    s = re.sub(r"\\sqrt\s*(\w)", r"√\1", s)
    s = re.sub(r"\^\{?\\circ\}?", "°", s)
    # 命令按长度降序替换，避免 \le 抢在 \leq 前面；命令后必须不是字母，防止误伤 \leftarrow
    for cmd in sorted(_SYMBOLS, key=len, reverse=True):
        # 字母命令后的一个空格是 LaTeX 语法的一部分（\le x），一起吃掉；\% 这类符号命令后不吃
        s = re.sub(re.escape(cmd) + (r"(?![A-Za-z]) ?" if cmd[-1].isalpha() else ""), _SYMBOLS[cmd], s)
    for cmd in _SPACING:
        s = s.replace(cmd, " " if cmd in (r"\ ", r"\,", r"\;", r"\:", r"\quad", r"\qquad") else "")
    s = re.sub(r"\^\{([0-9n+\-]+)\}", lambda m: m[1].translate(_SUP), s)
    s = re.sub(r"\^([0-9n])", lambda m: m[1].translate(_SUP), s)
    s = re.sub(r"_\{([0-9]+)\}", lambda m: m[1].translate(_SUB), s)
    s = re.sub(r"_([0-9])", lambda m: m[1].translate(_SUB), s)
    return re.sub(r"[ \t]{2,}", " ", s).strip()


def to_plain(text: str | None) -> str | None:
    if not text or "$" not in text:
        return text
    return _PAIR.sub(lambda m: _inner(m[1] if m[1] is not None else m[2]), text)
