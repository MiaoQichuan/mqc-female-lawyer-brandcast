#!/usr/bin/env python3
"""生成 docs/hero.png —— README 顶部效果图。

图里的成品是**真出的**，不是设计稿：先跑 compose.py 出 examples/ 的成品，
再拼成效果图。所以效果图永远等于当前版本的真实输出——
版式退化了效果图会跟着难看，这是有意的。

用法:
    for f in examples/*.json; do python3 scripts/compose.py $f -o /tmp/sh_$(basename $f .json); done
    python3 scripts/make_hero.py
"""
import glob, os, sys
from PIL import Image, ImageDraw
sys.path.insert(0, 'scripts')
import compose as C
RED, INK, SUB, TINT = C.T.RED, C.T.INK_SOFT, C.T.SUB, C.T.TINT

W, PAD = 1760, 56
H = 2060
cv = Image.new('RGB', (W, H), C.T.PAPER)
d = ImageDraw.Draw(cv)

d.rectangle([0, 0, W, 152], fill=RED)
d.text((PAD, 32), 'mqc-female-lawyer-brandcast',
       font=C.font(50, True, serif=True), fill=C.T.PAPER)
d.text((PAD, 100), '一套固定的风格，播成多种内容形态',
       font=C.font(27), fill=(234, 200, 203))
tag = 'MIT · 53 张女律师形象素材随代码开源'
d.text((W - PAD - d.textlength(tag, font=C.font(23)), 108),
       tag, font=C.font(23), fill=(226, 186, 190))

def label(x, y, t, s):
    d.text((x, y), t, font=C.font(31, True, serif=True), fill=INK)
    tw = d.textlength(t, font=C.font(31, True, serif=True))
    d.text((x + tw + 18, y + 10), s, font=C.font(21), fill=SUB)

# ── 上半：九宫格整版（主打形态，要看得清）
y = 200
label(PAD, y, '朋友圈九宫格', '八股七段结构 · 菱形跨格构图 · 九张拼成完整版面')
y += 54
prev = '/tmp/sh_wechat9-yin-yang-contract/wechat9_预览.png'
im = Image.open(prev)
side = 900
im = im.resize((side, side), Image.LANCZOS)
cv.paste(im, (PAD, y))

# 右侧：说明九宫格的结构
tx = PAD + side + 56
ty = y + 10
d.text((tx, ty), '第 1 张封面 / 第 9 张末页 / 中间七段',
       font=C.font(26, True, serif=True), fill=RED)
ty += 52
rows = [('01', '场景', '给一个能对号入座的具体情况'),
        ('02', '结论', '直接给答案，图内一句话 + 下方展开'),
        ('03', '要件', '结论成立要哪几个条件'),
        ('04', '依据', '★ 法条卡固定在这一格（中心格）'),
        ('05', '误区', '大多数人在哪里想错了'),
        ('06', '例外', '什么情况下结论反过来'),
        ('07', '行动', '具体动作 + 时效期限')]
for n, t, s in rows:
    d.text((tx, ty), n, font=C.font(25, True, serif=True), fill=RED)
    d.text((tx + 46, ty + 1), t, font=C.font(24, True), fill=INK)
    d.text((tx + 46 + 68, ty + 4), s, font=C.font(21), fill=SUB)
    ty += 46
ty += 26
d.text((tx, ty), '为什么法条固定在中心格', font=C.font(23, True), fill=INK)
ty += 38
for ln in ['中心格整格落在浅灰菱形内部——四角到菱形',
           '中心距离都是 1080，菱形半径 1723。放别的格，',
           '斜边会从卡片上穿过去，一半压灰一半压白。',
           '这是几何约束，不是审美偏好。']:
    d.text((tx, ty), ln, font=C.font(21), fill=SUB); ty += 32

y += side + 66

# ── 下半：另外三种形态
label(PAD, y, '同一份内容，换个形态', '小红书 3:4 / 公众号封面与插图 / 竖版长图')
y += 56
col = (W - PAD * 2 - 80) // 3

# 小红书：三张 3:4
xhs = sorted(glob.glob('/tmp/sh_xhs-yin-yang-contract/xhs_0*.png'))[:3]
hh = 480; sw = int(hh * 1242 / 1656)
xhs = xhs[:2]          # 只放两张，给后两列留够宽度
for i, p in enumerate(xhs):
    cv.paste(Image.open(p).resize((sw, hh), Image.LANCZOS), (PAD + i * (sw + 10), y))
d.text((PAD, y + hh + 12), '小红书 3:4 · 七种版式自动路由',
       font=C.font(21), fill=SUB)

# 公众号：封面 + 一张插图
x2 = PAD + len(xhs) * (sw + 10) + 44
wcov = '/tmp/sh_wechat-yin-yang-contract/wechat_cover.png'
im = Image.open(wcov); ww = 430
im = im.resize((ww, int(im.height * ww / im.width)), Image.LANCZOS)
cv.paste(im, (x2, y)); cy = y + im.height + 10
win = sorted(glob.glob('/tmp/sh_wechat-yin-yang-contract/wechat_0*.png'))
if win:
    im2 = Image.open(win[0])
    im2 = im2.resize((ww, int(im2.height * ww / im2.width)), Image.LANCZOS)
    cv.paste(im2, (x2, cy)); cy += im2.height + 10
d.text((x2, y + hh + 12), '公众号 · 封面 2.35:1 + 正文插图',
       font=C.font(21), fill=SUB)

# 长图：整张缩略
x3 = x2 + ww + 44
lp = '/tmp/sh_lp/longpic.png'
if os.path.exists(lp):
    im3 = Image.open(lp)
    lw = max(180, min(300, W - PAD - x3))
    lh = min(hh, int(im3.height * lw / im3.width))
    im3 = im3.resize((lw, int(im3.height * lw / im3.width)), Image.LANCZOS)
    cv.paste(im3.crop((0, 0, lw, lh)), (x3, y))
    d.text((x3, y + hh + 12), '竖版长图（截取顶部）', font=C.font(21), fill=SUB)

y += hh + 62

# ── 底部卖点
d.rectangle([0, y, W, H], fill=TINT)
yy = y + 40
for t, s in [('位置写死', '所有元素落在预定义槽位。灌 5 倍字数也不越界——缩字号、截断，绝不溢出'),
             ('图文相符', '53 张按八股段位 + 情绪极性匹配。语义会误导读者的组合直接 FAIL'),
             ('法条核实', '可插拔法律 MCP。已废止的法、走样的规范用语、绝对化承诺，都会被拦下')]:
    d.text((PAD, yy), t, font=C.font(28, True, serif=True), fill=RED)
    d.text((PAD + 176, yy + 6), s, font=C.font(23), fill=INK)
    yy += 68

cv.save('docs/hero.png', optimize=True)
print('docs/hero.png', cv.size, os.path.getsize('docs/hero.png')//1024, 'KB')
