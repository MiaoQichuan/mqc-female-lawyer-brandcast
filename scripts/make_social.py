#!/usr/bin/env python3
"""生成 docs/social-preview.png —— GitHub social preview（1280×640）。

GitHub 分享卡是固定横版比例，用竖版 hero 图会被裁掉大半。
所以单独做一张，左侧文案右侧九宫格整版。

用法同 make_hero.py：先出成品，再跑这个。
"""
import glob, os, sys
from PIL import Image, ImageDraw
sys.path.insert(0, 'scripts')
import compose as C
RED, INK, SUB, TINT = C.T.RED, C.T.INK_SOFT, C.T.SUB, C.T.TINT

W, H = 1280, 640
cv = Image.new('RGB', (W, H), C.T.PAPER)
d = ImageDraw.Draw(cv)
# 左侧深红块放文案，右侧放成品缩略
LW = 620
d.rectangle([0, 0, LW, H], fill=RED)

x = 56
d.text((x, 92), 'mqc-female-lawyer', font=C.font(50, True, serif=True), fill=C.T.PAPER)
d.text((x, 148), 'brandcast', font=C.font(50, True, serif=True), fill=C.T.PAPER)
d.text((x, 232), '一套固定的风格', font=C.font(30), fill=(238, 208, 211))
d.text((x, 274), '播成多种内容形态', font=C.font(30), fill=(238, 208, 211))

yy = 356
for t in ['53 张女律师形象素材，随代码开源',
          '朋友圈九宫格 · 小红书 · 公众号 · 长图',
          '版面位置写死，文字不溢出',
          '法条走可插拔 MCP 核实']:
    d.ellipse([x, yy + 9, x + 9, yy + 18], fill=(232, 196, 199))
    d.text((x + 24, yy), t, font=C.font(23), fill=(232, 200, 203))
    yy += 42

d.text((x, H - 62), 'Claude Skill · MIT', font=C.font(21), fill=(214, 172, 176))

# 右侧：九宫格整版为主（它是主打形态），右缘露一条小红书作为「还有别的形态」的暗示
RW = W - LW
prev = '/tmp/sh_wechat9-yin-yang-contract/wechat9_预览.png'
side = H - 2 * 44
im = Image.open(prev).resize((side, side), Image.LANCZOS)
cv.paste(im, (LW + 30, 44))
xh = sorted(glob.glob('/tmp/sh_xhs-yin-yang-contract/xhs_0*.png'))
if xh:
    rest = W - (LW + 30 + side) - 22
    if rest > 60:
        hh = side
        sw = int(hh * 1242 / 1656)
        img = Image.open(xh[0]).resize((sw, hh), Image.LANCZOS)
        # 只露出左边一条，暗示还有别的形态
        cv.paste(img.crop((0, 0, rest, hh)), (LW + 30 + side + 14, 44))

cv.save('docs/social-preview.png', optimize=True)
print('docs/social-preview.png', cv.size,
      os.path.getsize('docs/social-preview.png')//1024, 'KB')
