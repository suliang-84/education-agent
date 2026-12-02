"""合成一页「已作答试卷」：印刷体题干（黑）+ 红笔作答，用来冒烟验证识别 / 判分链路（不是真实手写，不能代替真实照片的准确率评估）。

用法（在 manage-backend 目录下，Pillow 只在临时环境里装，不改项目依赖；字体用 macOS 自带的宋体 / 黑体）：
    uv run --with pillow python scripts/make_synthetic_exam_page.py /tmp/page1.jpg
    uv run python scripts/try_exam_grading.py --subject 数学 --grade 八年级 /tmp/page1.jpg
这页有 5 题，预期结果：第 1 题错、第 2 题对、第 3 题对、第 4 题未作答（故意留空）、第 5 题错（a²+b² 漏了 2ab，应为 13）。
"""
import sys
from PIL import Image, ImageDraw, ImageFont

OUT = sys.argv[1]
W, H = 1240, 1754
img = Image.new("RGB", (W, H), "white")
d = ImageDraw.Draw(img)
F = lambda n, p="/System/Library/Fonts/Songti.ttc": ImageFont.truetype(p, n)
hand = ImageFont.truetype("/System/Library/Fonts/STHeiti Medium.ttc", 40)
RED = (200, 30, 30)

d.text((W // 2, 70), "八年级数学 期中模拟卷", font=F(52), fill="black", anchor="mm")
d.text((W // 2, 135), "姓名：________   班级：________   总分：______", font=F(30), fill="black", anchor="mm")
d.text((80, 210), "一、选择题（每小题 3 分）", font=F(36), fill="black")

y = 290
d.text((80, y), "1. 2+3×4=（    ）", font=F(36), fill="black"); d.text((420, y - 4), "B", font=hand, fill=RED)
d.text((120, y + 60), "A. 14      B. 20      C. 24      D. 9", font=F(34), fill="black")
y += 190
d.text((80, y), "2. 下列数中是质数的是（    ）", font=F(36), fill="black"); d.text((560, y - 4), "C", font=hand, fill=RED)
d.text((120, y + 60), "A. 9      B. 15      C. 17      D. 21", font=F(34), fill="black")

y += 210
d.text((80, y), "二、填空题（每小题 3 分）", font=F(36), fill="black")
y += 80
d.text((80, y), "3. 解方程 2x+6=14，x=", font=F(36), fill="black"); d.line((470, y + 44, 600, y + 44), fill="black", width=2); d.text((510, y - 6), "4", font=hand, fill=RED)
y += 90
d.text((80, y), "4. 把小数 0.25 化成最简分数：", font=F(36), fill="black"); d.line((660, y + 44, 800, y + 44), fill="black", width=2)       # 故意留空：未作答

y += 120
d.text((80, y), "三、解答题（共 10 分）", font=F(36), fill="black")
y += 80
d.text((80, y), "5. 已知 a+b=5，ab=6，求 a²+b² 的值。", font=F(36), fill="black")
d.text((120, y + 90), "(a+b)²=25", font=hand, fill=RED)
d.text((120, y + 150), "a²+b²=25-6=19", font=hand, fill=RED)
img.save(OUT, "JPEG", quality=88)
print("saved", OUT, img.size)
