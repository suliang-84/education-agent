"""去掉题干开头的题号（纯函数，可单测）。

图片里的题干常带原试卷的题号（`2.`、`第3题`、`例2`），它不属于题目内容。只删**最开头一处**；
小问序号（`（1）…（2）…`）是题目自身结构，一律保留。小数（`2.5 厘米`）、系数（`3x+2=5`）、选项（`A.`）都不动。
"""
import re

# 明确的题号写法：数字 + 标点 / 第N题 / 例N / 【N】。标点后不能紧跟数字，避免误删小数 2.5
_NUMBERING = [
    re.compile(r"^\s*\d{1,3}\s?[.、．。)）](?!\d)\s*"),
    re.compile(r"^\s*第\s*\d{1,3}\s*题\s*[:：.、．]?\s*"),
    re.compile(r"^\s*[【\[]?\s*例(?:题)?\s*\d{1,3}\s*[】\]]?\s*[:：.、．]?\s*"),
    re.compile(r"^\s*[【\[]\s*\d{1,3}\s*[】\]]\s*"),
]
# 括号 / 带圈数字既可能是题号，也可能是小问序号：只有它是文中唯一一个序号时才当题号删（多小问的题要保留）
_LONE_MARK = re.compile(r"^\s*(?:[（(]\s*\d{1,3}\s*[）)]|[①②③④⑤⑥⑦⑧⑨⑩])\s*")
_ANY_MARK = re.compile(r"[（(]\s*\d{1,3}\s*[）)]|[①-⑩]")


def strip_question_no(text: str | None) -> str | None:
    if not text:
        return text
    for pat in _NUMBERING:
        m = pat.match(text)
        if m:
            rest = text[m.end():]
            return rest if rest.strip() else text      # 整条只有题号时不处理，避免清成空
    m = _LONE_MARK.match(text)
    if m:
        rest = text[m.end():]
        if rest.strip() and not _ANY_MARK.search(rest):
            return rest
    return text
