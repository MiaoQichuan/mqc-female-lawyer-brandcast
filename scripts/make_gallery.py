#!/usr/bin/env python3
"""生成 docs/gallery-characters.png —— 形象素材展示图。

为什么是脚本而不是一张手工拼的图
--------------------------------
README 里的图是**派生物**。手工拼的图改了素材之后不会自动跟着变，
时间一长就和实际内容不一致，而走样的那张永远是没人看的那张。
所以它从 manifest 生成：改了素材、加了新编号，重跑一次即可。

用法:  python3 scripts/make_gallery.py    （在仓库根目录跑）
"""
import os, sys
import yaml
from PIL import Image, ImageDraw
sys.path.insert(0, 'scripts')
import compose as C

M = {a['id']: a for a in yaml.safe_load(open('assets/manifest-f.yaml'))['assets']}
RED = C.T.RED; INK = C.T.INK_SOFT; SUB = C.T.SUB; TINT = C.T.TINT

# 每组挑代表：优先挑画面完整、语义清晰的
GROUPS = [
    ('A', '神态', '同一张脸的十种情绪，是整套一致性的基准',
     ['A01', 'A02', 'A04', 'A05', 'A08']),
    ('B', '动作', '手势与肢体，用来指向、否定、递交、签署',
     ['B01', 'B04', 'B08', 'B09', 'B13']),
    ('C', '场景', '白板、讲台、天平、放大镜——普法内容的典型情境',
     ['C01', 'C02', 'C05', 'C07', 'C09']),
    ('D', '叙事组件', '气泡、流程框、时间轴。**图内留白可以排字**，图文合成一体',
     ['D01', 'D05', 'D07', 'D10', 'D12']),
    ('E', '表情', '换气用。全程严肃很闷，中间穿一张',
     ['E03', 'E04', 'E05']),
]

W = 1600
PAD = 56
CELL = 280
GAP = 20
probe = ImageDraw.Draw(Image.new('RGB', (8, 8)))

# 先算总高
h = PAD + 130
for g, name, desc, ids in GROUPS:
    h += 92 + CELL + 46
h += PAD

cv = Image.new('RGB', (W, h), C.T.PAPER)
d = ImageDraw.Draw(cv)

# 顶部标题带
d.rectangle([0, 0, W, 118], fill=RED)
f = C.font(46, True, serif=True)
d.text((PAD, 32), '女律师 IP 形象素材集', font=f, fill=C.T.PAPER)
f2 = C.font(24)
t2 = '53 张 · 1254×1254 · 透明底 PNG · 编号语义化'
d.text((W - PAD - d.textlength(t2, font=f2), 48), t2, font=f2, fill=(232, 196, 199))

y = 118 + 46
for gid, name, desc, ids in GROUPS:
    # 组标题：深红大写字母 + 组名
    fg = C.font(52, True, serif=True)
    d.text((PAD, y - 6), gid, font=fg, fill=RED)
    fn = C.font(32, True, serif=True)
    d.text((PAD + 52, y + 4), name, font=fn, fill=INK)
    fd = C.font(23)
    d.text((PAD + 52 + d.textlength(name, font=fn) + 22, y + 14),
           desc.replace('**', ''), font=fd, fill=SUB)
    y += 78

    x = PAD
    for i in ids:
        # 浅灰底衬托透明底素材
        d.rounded_rectangle([x, y, x + CELL, y + CELL], radius=12, fill=TINT)
        art = Image.open(f'assets/characters-f/{i}.png').convert('RGBA')
        art = art.resize((CELL - 16, CELL - 16), Image.LANCZOS)
        cv.paste(art, (x + 8, y + 8), art)
        # 编号与名称
        fi = C.font(20, True)
        d.text((x + 2, y + CELL + 8), i, font=fi, fill=RED)
        fnm = C.font(19)
        # 编号宽度实测，别写死偏移——D10/E05 这类编号宽度不同会叠字
        d.text((x + 2 + d.textlength(i, font=fi) + 12, y + CELL + 9),
               M[i]['name'], font=fnm, fill=SUB)
        x += CELL + GAP
    y += CELL + 46

cv.save('docs/gallery-characters.png', optimize=True)
print('docs/gallery-characters.png', cv.size,
      os.path.getsize('docs/gallery-characters.png') // 1024, 'KB')
