#!/usr/bin/env python3
"""
compose.py — 缪奇川 IP 插图合成引擎 v2

用法:
    python3 compose.py plan.json -o outdir/

四种输出:
    longpic  公众号竖长图     1080 宽
    xhs      小红书 3:4       1242x1656，每节一张
    square   正文方图         1080x1080，每节一张
    wechat9  朋友圈九宫格     九张 1080 方图 + 一张整体预览

视觉系统见 assets/theme.yaml。法条引用规则见 references/citation-rules.md。
"""

import argparse, json, os, sys
from PIL import Image, ImageDraw, ImageFont
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, '..', 'assets')


# ----------------------------------------------------------------- 基础设施

def hx(s):
    s = s.lstrip('#')
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


class Theme:
    def __init__(self):
        d = yaml.safe_load(open(os.path.join(ASSETS, 'theme.yaml')))
        b = d['brand']
        self.name = b['name']
        for k in ('red', 'red_deep', 'neutral', 'ink', 'ink_soft', 'ink_line',
                  'sub', 'paper', 'tint', 'rule', 'frame'):
            setattr(self, k.upper(), hx(b[k]))
        self.brand = b
        self.comic = d['comic']
        self.radius = d.get('radius', {})
        self.art_ratio = d.get('art_ratio', {})
        self.fonts = d.get('fonts', {})
        self.character_set = d.get('character_set', 'male')
        self.layout = d['layout']
        self.type = d['type']


T = Theme()
_FONTS = {}


# 中文字体候选。按平台分组，同组内按优先级。
# 用户主力环境是 Windows，所以 Windows 分支必须齐全——只写 Linux 路径的话
# 这个 Skill 在他本机一跑就报「找不到中文字体」。
_FONT_CANDIDATES = {
    'serif': [
        # Linux / 容器
        ('/usr/share/fonts/opentype/noto/NotoSerifCJK-{w}.ttc', 'SC'),
        ('/usr/share/fonts/opentype/noto/NotoSerifCJK-VF.otf.ttc', 'SC'),
        # Windows
        (r'C:\Windows\Fonts\SourceHanSerifSC-{w}.otf', None),
        (r'C:\Windows\Fonts\simsun.ttc', None),          # 宋体
        (r'C:\Windows\Fonts\STZHONGS.TTF', None),        # 华文中宋
        # macOS
        ('/System/Library/Fonts/Supplemental/Songti.ttc', None),
    ],
    'sans': [
        ('/usr/share/fonts/opentype/noto/NotoSansCJK-{w}.ttc', 'SC'),
        ('/usr/share/fonts/opentype/noto/NotoSansCJK-VF.otf.ttc', 'SC'),
        (r'C:\Windows\Fonts\SourceHanSansSC-{w}.otf', None),
        (r'C:\Windows\Fonts\msyhbd.ttc', None),          # 微软雅黑 Bold
        (r'C:\Windows\Fonts\msyh.ttc', None),            # 微软雅黑
        ('/System/Library/Fonts/PingFang.ttc', None),
        ('/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc', None),
    ],
}


def _load_face(size, bold, serif):
    """按平台候选逐个试，返回第一个能用的字体。找不到返回 None。"""
    want = 'Bold' if bold else 'Regular'
    for tmpl, prefer in _FONT_CANDIDATES['serif' if serif else 'sans']:
        path = tmpl.format(w=want)
        if not os.path.exists(path):
            continue
        # .ttc 里有多个地区变体，优先挑简体那一个
        for idx in range(6):
            try:
                cand = ImageFont.truetype(path, size, index=idx)
            except Exception:
                break
            if prefer is None or prefer in cand.getname()[0]:
                return cand
        try:
            return ImageFont.truetype(path, size, index=0)
        except Exception:
            continue
    return None


def font(size, bold=False, serif=False):
    """取字体。serif=True 取宋体——奇川风规定标题用宋体、正文用黑体。"""
    size = int(size)
    key = (size, bold, serif)
    if key in _FONTS:
        return _FONTS[key]
    f = _load_face(size, bold, serif)
    if f is None and serif:
        f = _load_face(size, bold, False)       # 没宋体就退黑体，别直接崩
    if f is None:
        raise RuntimeError(
            '找不到中文字体。跑 scripts/doctor.py 看缺什么、怎么装。\n'
            '  Linux:   apt-get install fonts-noto-cjk\n'
            '  Windows: 装思源宋体/思源黑体，或确认 C:\\Windows\\Fonts 下有 msyh.ttc\n'
            '  macOS:   系统自带 PingFang / Songti，通常无需安装')
    _FONTS[key] = f
    return f


def wrap_cjk(d, text, f, max_w):
    lines, cur, tok = [], '', ''
    for ch in text:
        if ch == '\n':
            lines.append(cur + tok); cur, tok = '', ''
            continue
        if ch.isascii() and not ch.isspace():
            tok += ch
            continue
        if tok:
            if d.textlength(cur + tok, font=f) > max_w and cur:
                lines.append(cur); cur = tok
            else:
                cur += tok
            tok = ''
        if d.textlength(cur + ch, font=f) > max_w and cur:
            lines.append(cur); cur = '' if ch.isspace() else ch
        else:
            cur += ch
    if tok:
        if d.textlength(cur + tok, font=f) > max_w and cur:
            lines.append(cur); cur = tok
        else:
            cur += tok
    if cur:
        lines.append(cur)
    return lines


def text_h(d, text, f, w, gap=0.6):
    return int(len(wrap_cjk(d, text, f, w)) * f.size * (1 + gap))


def put(d, text, f, box, fill=None, gap=0.6, align='left'):
    x, y, w = box[0], box[1], box[2]
    fill = fill or T.INK
    lh = f.size * (1 + gap)
    cy = y
    for ln in wrap_cjk(d, text, f, w):
        tx = x + (w - d.textlength(ln, font=f)) / 2 if align == 'center' else x
        d.text((int(tx), int(cy)), ln, font=f, fill=fill)
        cy += lh
    return int(cy - y)


def _orphan(ls):
    return len(ls) > 1 and len(ls[-1].strip()) == 1


def fit_size(d, text, w, h, bold, hi=96, lo=18):
    best, floor = lo, lo
    while lo <= hi:
        mid = (lo + hi) // 2
        if len(wrap_cjk(d, text, font(mid, bold), w)) * mid * 1.55 <= h:
            best = mid; lo = mid + 1
        else:
            hi = mid - 1
    for s in range(best, max(floor, int(best * 0.72)) - 1, -1):
        ls = wrap_cjk(d, text, font(s, bold), w)
        if len(ls) * s * 1.55 <= h and not _orphan(ls):
            return s
    return best


def paste(canvas, art, x, y):
    x, y = int(x), int(y)
    canvas.paste(art, (x, y), art if art.mode == 'RGBA' else None)


# ----------------------------------------------------------------- 设计部件

def pill(d, text, x, y, bg=None, fg=None, size=26, padx=22, pady=11):
    """小圆角胶囊标签。奇川风的基本零件——用色块代替线。

    文字按**墨迹包围盒**在胶囊里居中，不能按行盒定位。
    汉字的墨迹在行盒里本来就偏下，按行盒放会让字明显往下沉。
    """
    f = font(size, True)
    bb = d.textbbox((0, 0), text, font=f)          # 实测墨迹范围
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    w = int(tw + padx * 2)
    h = int(size + pady * 2)
    d.rounded_rectangle([x, y, x + w, y + h], radius=h // 2, fill=bg or T.RED)
    d.text((x + padx - bb[0], y + (h - th) / 2 - bb[1]), text,
           font=f, fill=fg or T.PAPER)
    return w, h


def soft_divider(d, x0, y, x1, color=None, h=6):
    """用一条小圆角色块代替分隔线——不是线，是极扁的块。"""
    d.rounded_rectangle([int(x0), int(y), int(x1), int(y + h)],
                        radius=h // 2, fill=color or T.RULE)
    return h


def title_block(d, text, x, y, w, size=None, color=None, kicker=None):
    """标题区：可选胶囊 kicker + 大字标题。无竖条、无框线。"""
    size = size or T.type['title']
    used = 0
    if kicker:
        _, kh = pill(d, kicker, x, y, size=26)
        used += kh + 22
    for s2 in range(size, int(size * 0.82), -1):
        if not _orphan(wrap_cjk(d, text, font(s2, True, serif=True), w)):
            size = s2
            break
    used += put(d, text, font(size, True, serif=True), (x, y + used, w),
                fill=color or T.INK_SOFT, gap=0.34)
    return used


def heading_row(d, x, y, w, n, text, size=None, gap=22):
    """序号与标题同一行，按**字面框上下沿**对齐（不是基线）。

    汉字是方块字，字面高约 0.88em；拉丁数字只有 cap-height，约 0.70em。
    同字号画出来数字会明显偏矮，光对基线上下沿仍然错开。
    所以这里实测两者的墨迹包围盒，反解出数字该用多大字号，再按墨迹顶端对齐。
    """
    size = size or T.type['heading']
    ft = font(size, True, serif=True)
    tb = d.textbbox((0, 0), '国', font=ft)          # 汉字字面高
    th = tb[3] - tb[1]

    num = f'{n:02d}' if n is not None else ''
    fn, nb = ft, tb
    if num:
        nsize = size
        for _ in range(12):                          # 迭代逼近，两三轮就收敛
            fn = font(nsize, True, serif=True)
            nb = d.textbbox((0, 0), num, font=fn)
            nh = nb[3] - nb[1]
            if abs(nh - th) <= 1 or nsize > size * 2:
                break
            nsize = max(8, int(round(nsize * th / max(nh, 1))))
        fn = font(nsize, True, serif=True)
        nb = d.textbbox((0, 0), num, font=fn)

    nw = (nb[2] - nb[0]) if num else 0
    tx = x + (nw + gap if num else 0)
    tw = w - (nw + gap if num else 0)
    lines = wrap_cjk(d, text, ft, tw) if text else []

    # 以墨迹顶端为准对齐：绘制原点 = 目标顶端 - 该字体的墨迹上边距
    if num:
        d.text((x - nb[0], y - nb[1]), num, font=fn, fill=T.RED)
    cy = y
    for ln in lines:
        d.text((tx, cy - tb[1]), ln, font=ft, fill=T.INK_SOFT)
        cy += size * 1.44
    used = max(th, (cy - y) - size * 1.44 + th) if lines else th
    return int(used + size * 0.30)


def law_card(canvas, d, law, x, y, w):
    """法条引用：只有深红胶囊 + 文字，**没有底色块**。

    去掉灰底是因为它多引入了一个色面：正文已经在浅灰或白底上，
    再套一层灰卡片就是三层灰叠灰，边界靠明度差撑着，很容易糊。
    深红胶囊本身的辨识度足够——它是这一格唯一的红，读者一眼就能定位。

    图上不打「待核实」：那是给作者看的流程标记，印在成品上会让读者
    以为这条法条本身有疑问。核实状态只在命令行输出和交付清单里体现。
    """
    f_src = font(T.type['law'], True)
    f_txt = font(T.type['law'])
    lab_h = 48
    gap = 18
    h = lab_h + gap + text_h(d, law['source'], f_src, w, 0.45)
    if law.get('text'):
        h += text_h(d, law['text'], f_txt, w, 0.62) + 12

    pill(d, '法条', x, y, size=24, padx=18, pady=8)
    cy = y + lab_h + gap
    cy += put(d, law['source'], f_src, (x, cy, w), fill=T.INK_SOFT, gap=0.45) + 12
    if law.get('text'):
        put(d, law['text'], f_txt, (x, cy, w), gap=0.62)
    return int(h)


def comic_frame(art, tag=None):  # tag 参数保留兼容，标签已移到版面左侧
    """漫画分镜框：浅灰衬底 + 黑细框 + 左上角深红角标。"""
    c = T.comic
    if not c.get('frame_art'):
        return art
    fw, r = c['frame_width'], c['frame_radius']
    W, H = art.width + fw * 2, art.height + fw * 2
    out = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(out)
    if c.get('tint_backing'):
        d.rounded_rectangle([0, 0, W - 1, H - 1], radius=r,
                            fill=alt_surface() + (255,))
        if c.get('halftone'):
            step, rad = c.get('halftone_step', 14), c.get('halftone_dot', 1.6)
            dot = tuple(c.get('halftone_color', [214, 210, 204])) + (255,)
            for yy in range(fw + 6, H - fw - 6, step):
                off = 0 if (yy // step) % 2 == 0 else step // 2
                for xx in range(fw + 6 + off, W - fw - 6, step):
                    d.ellipse([xx - rad, yy - rad, xx + rad, yy + rad], fill=dot)
    paste(out, art, fw, fw)
    d.rounded_rectangle([fw // 2, fw // 2, W - 1 - fw // 2, H - 1 - fw // 2],
                        radius=r, outline=T.FRAME, width=fw)
    return out


# ----------------------------------------------------------------- 素材

def manifest_path():
    """按 character_set 选索引文件。女版素材到位后放 manifest-f.yaml。"""
    if T.character_set == 'female':
        p = os.path.join(ASSETS, 'manifest-f.yaml')
        if not os.path.exists(p):
            raise SystemExit(
                '选了女版但找不到 assets/manifest-f.yaml。\n'
                '  女版 54 张素材还没装进来。装的时候要重测 subject_bbox 与\n'
                '  text_zone——女版身形构图和男版不同，坐标不能沿用。')
        return p
    return os.path.join(ASSETS, 'manifest.yaml')


# ---- 版面栅格：看不见的辅助线 ----
_GRID = None
LAYOUT_LOG = []          # 每个元素落在哪个槽位、实际墨迹到哪，供 selfcheck 验
OVERFLOW_LOG = []        # 被缩字号或截断的记录


def grid():
    global _GRID
    if _GRID is None:
        _GRID = yaml.safe_load(open(os.path.join(ASSETS, 'grid.yaml'),
                                    encoding='utf-8'))
    return _GRID


def slot(*path):
    """取槽位 [x, y, w, h]。取不到就直接报错——宁可停下，不要静默乱排。"""
    node = grid()
    for k in path:
        node = node[k]
    return list(node)


def log_slot(page, name, box, bbox=None):
    LAYOUT_LOG.append({'page': page, 'slot': name,
                       'box': [int(v) for v in box],
                       'bbox': [int(v) for v in bbox] if bbox else None})


def fit_in_slot(d, text, box, *, bold=False, serif=False, start=38,
                min_size=26, gap=0.58, kind='text', page='', name=''):
    """把文字排进固定槽位。

    这是「文字不出框」的实现所在：字号从 start 往下降，直到整段排得进
    box 的高度；降到 min_size 还排不下就截断。**永远不越出槽位。**
    返回实际占用的墨迹包围盒。
    """
    x, y, w, h = box
    size = int(start)
    lines = []
    while size >= min_size:
        f = font(size, bold, serif)
        lines = wrap_cjk(d, text, f, w)
        if h <= 0 or len(lines) * size * (1 + gap) <= h:
            break
        size -= 2
    f = font(size, bold, serif)
    lines = wrap_cjk(d, text, f, w)
    lh = size * (1 + gap)
    if h > 0:
        maxn = max(1, int(h // lh))
        if len(lines) > maxn:
            OVERFLOW_LOG.append(
                f'{page}/{name}: 槽位放不下，已截断 {len(lines) - maxn} 行'
                f'（字号已降到下限 {min_size}）')
            lines = lines[:maxn]
            if lines:
                lines[-1] = lines[-1][:-1] + '…'
    if size < start:
        OVERFLOW_LOG.append(f'{page}/{name}: 字号 {start} → {size} 才排得下')
    return lines, f, lh, size


def draw_in_slot(d, text, box, **kw):
    page, name = kw.get('page', ''), kw.get('name', '')
    lines, f, lh, _size = fit_in_slot(d, text, box, **kw)
    x, y = box[0], box[1]
    fill = kw.get('fill') or T.INK
    x0 = y0 = 10 ** 9
    x1 = y1 = -1
    cy = y
    for ln in lines:
        bb = d.textbbox((x, cy), ln, font=f)
        d.text((x, cy), ln, font=f, fill=fill)
        x0, y0 = min(x0, bb[0]), min(y0, bb[1])
        x1, y1 = max(x1, bb[2]), max(y1, bb[3])
        cy += lh
    bbox = [x0, y0, x1 - x0, y1 - y0] if x1 > 0 else None
    log_slot(page, name, box, bbox)
    return int(cy - y)


def load_manifest():
    doc = yaml.safe_load(open(manifest_path()))
    return {a['id']: a for a in doc['assets']}


def fits_inzone(a, sec_or_text):
    """判断这一节的正文能否放进素材的图内容器。支持自然段和提纲两种。"""
    if isinstance(sec_or_text, dict):
        kind, body, n = sec_body(sec_or_text)
    else:
        kind, body, n = 'text', sec_or_text or '', len(sec_or_text or '')
    if 'text_zone' not in a or not body:
        return False
    z = a['text_zone']
    cap = z.get('max_chars', 999)
    nbox = 1 + len(z.get('siblings', []))

    if kind == 'points':
        # 提纲进容器：只给单格的竖长容器（白板、右侧留白），且总量放得下
        if nbox > 1 or z['h'] < z['w'] * 1.4 and z['w'] < 600:
            return False
        return n <= int(cap * 2.2) and len(body) <= 6 and max(len(p) for p in body) <= 16

    parts = [p.strip() for p in body.split('|')] if '|' in body else [body]
    if len(parts) > nbox:
        return False
    return all(len(p) <= cap for p in parts)


def render_inzone(a, text, target_w, points=None):
    im = Image.open(os.path.join(ASSETS, a['file'])).convert('RGBA')
    z = a['text_zone']
    if points:
        d = ImageDraw.Draw(im)
        ins = int(min(z['w'], z['h']) * 0.08)
        bx, by = z['x'] + ins, z['y'] + ins
        bw, bh = z['w'] - 2 * ins, z['h'] - 2 * ins
        longest = max(len(p) for p in points)
        size = min(int(bh / (len(points) * 2.05)),
                   int(bw / (longest + 1.9)))       # +1.9 给序号缩进和余量
        size = max(size, 18)
        f = font(size, True)
        need = points_h(d, points, f, bw, 0.5, int(size * 0.7))
        cy = by + max(0, (bh - need) / 2)
        draw_points(d, points, f, bx, cy, bw, numbered=True,
                    gap=0.5, item_gap=int(size * 0.7))
        if target_w != im.width:
            r = target_w / im.width
            im = im.resize((target_w, int(im.height * r)), Image.LANCZOS)
        return im
    boxes = [(z['x'], z['y'], z['w'], z['h'])] + \
            [(s['x'], s['y'], s['w'], s['h']) for s in z.get('siblings', [])]
    parts = [p.strip() for p in text.split('|')] if '|' in text else [text]
    d = ImageDraw.Draw(im)
    for i, (x, y, w, h) in enumerate(boxes):
        if i >= len(parts):
            break
        ins = int(min(w, h) * (0.06 if min(w, h) > 500 else 0.10))
        bx, by, bw, bh = x + ins, y + ins, w - 2 * ins, h - 2 * ins
        s = fit_size(d, parts[i], bw, bh, True, hi=int(bh * 0.5))
        f = font(s, True)
        ls = wrap_cjk(d, parts[i], f, bw)
        cy = by + max(0, (bh - len(ls) * s * 1.55) / 2)
        for ln in ls:
            d.text((bx + (bw - d.textlength(ln, font=f)) / 2, cy), ln, font=f, fill=T.INK)
            cy += s * 1.55
    if target_w != im.width:
        r = target_w / im.width
        im = im.resize((target_w, int(im.height * r)), Image.LANCZOS)
    return im


def load_art(a, target_w, trim=True):
    im = Image.open(os.path.join(ASSETS, a['file'])).convert('RGBA')
    if trim:
        x, y, w, h = a['subject_bbox']
        p = 10
        im = im.crop((max(0, x - p), max(0, y - p),
                      min(im.width, x + w + p), min(im.height, y + h + p)))
    r = target_w / im.width
    return im.resize((max(1, target_w), max(1, int(im.height * r))), Image.LANCZOS)


def get_art(a, text, w, inz, tag=None, max_h=None, points=None):
    """取素材并缩放到目标尺寸，最后才加分镜框——先加框再缩放会把框线压细。"""
    art = render_inzone(a, text, w, points) if inz else load_art(a, w)
    if max_h and art.height > max_h:
        r = max_h / art.height
        art = art.resize((max(1, int(art.width * r)), max(1, int(art.height * r))),
                         Image.LANCZOS)
    return comic_frame(art, tag)


def footer(d, W, H, pad, plan, page=None):
    y = H - pad - 36
    soft_divider(d, pad, y - 20, W - pad)
    f = font(T.type['caption'])
    d.ellipse([pad, y + 9, pad + 12, y + 21], fill=T.RED)
    d.text((pad + 26, y), plan.get('footer', T.name), font=f, fill=T.SUB)
    if page:
        d.text((W - pad - d.textlength(page, font=f), y), page, font=f, fill=T.SUB)


def points_h(d, points, f, w, gap=0.62, item_gap=16):
    ind = int(f.size * 1.5)
    return sum(text_h(d, p, f, w - ind, gap) + item_gap for p in points)


def draw_points(d, points, f, x, y, w, numbered=True, gap=0.62, item_gap=16):
    """提纲式排版：深红小序号或浅色圆点 + 缩进文字。比自然段好读得多。"""
    ind = int(f.size * 1.5)
    cy = y
    for i, p in enumerate(points, 1):
        if numbered:
            fn = font(int(f.size * 0.92), True)
            d.text((x + 2, cy + f.size * 0.10), f'{i}', font=fn, fill=T.RED)
        else:
            r = max(4, int(f.size * 0.16))
            cyy = cy + f.size * 0.52
            d.ellipse([x + 6, cyy - r, x + 6 + r * 2, cyy + r], fill=T.INK_LINE)
        cy += put(d, p, f, (x + ind, cy, w - ind), gap=gap) + item_gap
    return int(cy - y)


def sec_body(sec):
    """一节的正文：优先 points 提纲，其次 text 自然段。"""
    pts = sec.get('points')
    if pts:
        return 'points', pts, sum(len(p) for p in pts)
    t = sec.get('text', '')
    return 'text', t, len(t)


def _laws_h(d, sec, w):
    tmp = ImageDraw.Draw(Image.new('RGB', (8, 8)))
    return sum(law_card(None, tmp, l, 0, 0, w) + 22 for l in sec.get('laws', []))


# ----------------------------------------------------------------- 长图

def build_longpic(plan, mani):
    cfg = T.layout['longpic']
    W, PAD = cfg['width'], cfg['pad']
    CW = W - 2 * PAD
    probe = ImageDraw.Draw(Image.new('RGB', (8, 8)))
    f_head = font(T.type['heading'], True, serif=True)
    f_body = font(T.type['body'])

    items, total = [], PAD
    if plan.get('title'):
        h = text_h(probe, plan['title'], font(T.type['title'], True, serif=True), CW, 0.34) + 74
        items.append(('title', plan['title'], h)); total += h

    for i, sec in enumerate(plan['sections']):
        a = mani[sec['asset']]
        kind, body, _ = sec_body(sec)
        text = sec.get('text', '')
        inz = fits_inzone(a, sec)
        ar = T.art_ratio.get('longpic', 0.56)
        w = int(CW * (0.92 if inz else (ar * 0.88 if a['crop'] == 'full' else ar)))
        art = get_art(a, text, w, inz, None,
                      points=body if kind == 'points' else None)
        h = art.height + 68
        if sec.get('heading'):
            h += text_h(probe, sec['heading'], f_head, CW - 110, 0.45) + 78
        if not inz:
            h += (points_h(probe, body, f_body, CW) if kind == 'points'
                  else (text_h(probe, text, f_body, CW) if text else 0)) + 22
        h += _laws_h(probe, sec, CW) + 62
        items.append(('sec', (sec, art, 0), h)); total += h

    outline = [o for o in (x.get('heading', '') for x in plan['sections']) if o]
    ol_h = 0
    if plan.get('toc', True) and len(outline) >= 3:
        rows = (len(outline) + 1) // 2
        ol_h = 46 + rows * 52 + 54
        total += ol_h

    author_h = 380
    total += author_h + 130
    cv = Image.new('RGB', (W, total), T.PAPER)
    d = ImageDraw.Draw(cv)
    y = PAD
    nseq = 0

    for kind, payload, _ in items:
        if kind == 'title':
            y += title_block(d, payload, PAD, y, CW,
                             kicker=plan.get('kicker')) + 44
            if ol_h:
                # 目录：两栏，让读者进正文前先知道有几段、讲什么
                d.rounded_rectangle([PAD, y, W - PAD, y + ol_h - 40],
                                    radius=T.radius.get('block', 12), fill=T.NEUTRAL)
                oy = y + 34
                rows = (len(outline) + 1) // 2
                colw = (CW - 56) // 2
                fo, fn2 = font(28), font(26, True)
                for k, o in enumerate(outline):
                    ox = PAD + 28 + (k // rows) * colw
                    d.text((ox, oy + (k % rows) * 52 + 2), f'{k+1:02d}',
                           font=fn2, fill=T.RED)
                    d.text((ox + 60, oy + (k % rows) * 52), o, font=fo, fill=T.INK_SOFT)
                y += ol_h + 12
        else:
            sec, art, _ = payload
            if sec.get('heading'):
                nseq += 1
                y += heading_row(d, PAD, y, CW, nseq, sec['heading']) + 40
            paste(cv, art, PAD + (CW - art.width) // 2, y)
            y += art.height + 46
            k2, b2, _ = sec_body(sec)
            if b2 and not fits_inzone(mani[sec['asset']], sec):
                y += (draw_points(d, b2, f_body, PAD, y, CW) if k2 == 'points'
                      else put(d, b2, f_body, (PAD, y, CW))) + 16
            for law in sec.get('laws', []):
                y += law_card(cv, d, law, PAD, y, CW) + 22
            y += 38

    # 尾部作者卡：与九宫格末页同构的深红块
    ay = total - author_h - 110
    d.rounded_rectangle([PAD, ay, W - PAD, ay + author_h],
                        radius=T.radius.get('block', 12), fill=T.RED)
    ax = PAD + 44
    aw = CW - 88
    lg = logo_path()
    dia = 150
    tx = ax
    if os.path.exists(lg):
        paste(cv, _round_logo(lg, dia), W - PAD - 44 - dia, ay + 32)
        aw = CW - 88 - dia - 40
    ty = ay + 44
    a_name, a_role, a_bio, _a_named = author_block(plan)
    d.text((tx, ty), a_name, font=font(42, True, serif=True), fill=T.PAPER)
    ty += 58
    if a_role:
        d.text((tx, ty), a_role, font=font(26), fill=(238, 210, 213))
        ty += 46
    items2 = [t.strip() for t in (a_bio or '').split('/') if t.strip()]
    for it in items2[:4]:
        d.text((tx, ty), it, font=font(23), fill=(224, 186, 190))
        ty += 36

    footer(d, W, total, PAD, plan)
    return [('longpic.png', cv)]


# ----------------------------------------------------------------- 小红书

# ---------------------------------------------------------------- 小红书版式配方
#
# X01 cover      封面：kicker + 宋体大标题 + 目录 + 人物出血
# X02 statement   宣言：一句话结论撑满，图退到底部小尺寸
# X03 standard    标准：标题 → 方形画框 → 正文（默认）
# X04 split       并排：左图右文，适合 C08 这类右侧留白素材
# X05 list        清单：提纲为主，图缩到右上角
# X06 law         法条：法条卡为主，图小
# X07 end         尾页：作者信息，与九宫格末页同构
#
# 不指定 recipe 时由 _xhs_recipe() 按内容自动路由。


def _xhs_recipe(sec, a, i, total, plan):
    if sec.get('recipe'):
        return sec['recipe']
    if i == 0 and plan.get('title'):
        return 'cover'
    kind, body, n = sec_body(sec)
    if sec.get('laws') and n < 60:
        return 'law'
    if kind == 'points' and not fits_inzone(a, sec):
        return 'list'
    if n and n <= 24 and not fits_inzone(a, sec):
        return 'statement'
    if a['id'] in ('C08', 'B12', 'C10', 'D07', 'D12'):
        return 'split'
    return 'standard'


def _xhs_frame(cv, a, sec, box, x, y, inz):
    kind, body, _ = sec_body(sec)
    art = render_inzone(a, sec.get('text', ''), 1254,
                        body if kind == 'points' else None) if inz \
        else load_art(a, 1254, trim=True)
    art = comic_frame(_fit_square(art, box))
    paste(cv, art, x, y)
    return art.height


def build_xhs(plan, mani):
    cfg = T.layout['xhs']
    W, H, PAD = cfg['width'], cfg['height'], cfg['pad']
    CW = W - 2 * PAD
    out = []
    secs = plan['sections']
    nseq = 0

    for i, sec in enumerate(secs):
        cv = Image.new('RGB', (W, H), T.PAPER)
        d = ImageDraw.Draw(cv)
        a = mani[sec['asset']]
        kind, body, nchar = sec_body(sec)
        inz = fits_inzone(a, sec)
        rec = _xhs_recipe(sec, a, i, len(secs), plan)
        page = f'{i+1}/{len(secs)}'

        # ---- X01 封面 ----
        if rec == 'cover':
            cv.paste(Image.new('RGB', (W, H), T.RED), (0, 0))
            d = ImageDraw.Draw(cv)
            by = int(H * 0.60)
            x = PAD + 16
            w = W - 2 * x
            outline = [o for o in (t.get('heading', '') for t in secs[1:8]) if o]
            d.rectangle([0, by, W, H], fill=T.PAPER)
            y = PAD + 30
            if plan.get('kicker'):
                fk = font(30, True)
                kx = x
                for ch in plan['kicker']:
                    d.text((kx, y), ch, font=fk, fill=(232, 196, 199))
                    kx += d.textlength(ch, font=fk) + 8
                y += 62
            t = plan['title']
            ts = fit_size(d, t, w, by - y - 60, True, hi=110, lo=44)
            for ln in wrap_cjk(d, t, font(ts, True, serif=True), w):
                d.text((x, y), ln, font=font(ts, True, serif=True), fill=T.PAPER)
                y += ts * 1.30
            art = load_art(mani[plan.get('cover_asset', 'A01')], int(w * 0.46))
            if art.height > H - by + 130:
                r = (H - by + 130) / art.height
                art = art.resize((int(art.width * r), int(art.height * r)), Image.LANCZOS)
            paste(cv, art, W - x - art.width, H - art.height)
            cy = by + 48
            if plan.get('subtitle'):
                cy += put(d, plan['subtitle'], font(44, True, serif=True),
                          (x, cy, w - art.width - 30), fill=T.RED, gap=0.42) + 26
            if outline:
                fo, fn2 = font(27), font(25, True)
                for k, o in enumerate(outline[:6], 1):
                    d.text((x, cy + 2), f'{k:02d}', font=fn2, fill=T.RED)
                    d.text((x + 58, cy), o, font=fo, fill=T.INK_SOFT)
                    cy += 46
            d.text((x, H - PAD - 12), author_block(plan)[0],
                   font=font(26), fill=T.SUB)
            out.append((f'xhs_{i+1:02d}.png', cv))
            continue

        # ---- X07 尾页 ----
        if rec == 'end':
            by = int(H * 0.52)
            cv.paste(Image.new('RGB', (W, by), T.RED), (0, 0))
            d = ImageDraw.Draw(cv)
            x = PAD + 16
            w = W - 2 * x
            cta = plan.get('cta', f'以上 {len(secs)-2} 个要点，供参考。\n具体个案以专业意见为准。')
            fc = font(52, True, serif=True)
            cy = max(PAD + 40, int((by - (60 + text_h(d, cta, fc, w, 0.48))) / 2))
            fk = font(30, True)
            kx = x
            for ch in plan.get('cta_label', '小结'):
                d.text((kx, cy), ch, font=fk, fill=(232, 196, 199))
                kx += d.textlength(ch, font=fk) + 8
            cy += 60
            put(d, cta, fc, (x, cy, w), fill=T.PAPER, gap=0.48)
            lg = logo_path()
            dia = int(W * 0.24)
            lb = by
            if os.path.exists(lg):
                paste(cv, _round_logo(lg, dia), W - PAD - int(W * 0.06) - dia,
                      by - dia // 2)
                lb = by + dia // 2
            a_name, a_role, a_bio, _an = author_block(plan)
            items = [t.strip() for t in (a_bio or '').split('/') if t.strip()]
            f_nm, f_rl, f_it = font(56, True, serif=True), font(31), font(26)
            ih = int(f_it.size * 1.72)
            gh = 56 + 32 + 31 + 62 + len(items) * ih
            ty = lb + 30 + max(0, (H - 56 - (lb + 30) - gh) // 2)
            d.text((x, ty), a_name, font=f_nm, fill=T.INK_SOFT)
            ty += 56 + 32
            if a_role:
                d.text((x, ty), a_role, font=f_rl, fill=T.RED if _an else T.SUB)
                ty += 31 + 62
            for it in items:
                d.text((x, ty), it, font=f_it, fill=T.SUB)
                ty += ih
            out.append((f'xhs_{i+1:02d}.png', cv))
            continue

        y = PAD
        if sec.get('heading'):
            nseq += 1
            y += heading_row(d, PAD, y, CW, nseq, sec['heading'],
                             size=T.type['heading'] + 8) + 44

        # ---- X02 宣言 ----
        if rec == 'statement':
            f_st = font(fit_size(d, body, CW, H * 0.30, True, hi=104, lo=52),
                        True, serif=True)
            y += put(d, body, f_st, (PAD, y, CW), fill=T.INK_SOFT, gap=0.42) + 56
            box = min(CW, H - y - PAD - 90)
            _xhs_frame(cv, a, sec, box, PAD + (CW - box) // 2, y, inz)

        # ---- X04 并排 ----
        elif rec == 'split':
            lh = _laws_h(d, sec, CW)
            box = max(360, min(int(CW * 0.54), H - y - PAD - lh - 110))
            _xhs_frame(cv, a, sec, box, PAD, y, inz)
            tx = PAD + box + 44
            tw = W - PAD - tx
            if body and not inz:
                f = font(36)
                bh = (points_h(d, body, f, tw) if kind == 'points'
                      else text_h(d, body, f, tw))
                by2 = y + max(0, (box - bh) // 2)
                (draw_points(d, body, f, tx, by2, tw) if kind == 'points'
                 else put(d, body, f, (tx, by2, tw), gap=0.62))
            ly = y + box + 44
            for law in sec.get('laws', []):
                ly += law_card(cv, d, law, PAD, ly, CW) + 20

        # ---- X05 清单 ----
        elif rec == 'list':
            f = font(46)
            gap = 34
            ph = points_h(d, body, f, CW, item_gap=gap)
            lh = _laws_h(d, sec, CW)
            box = max(340, min(CW, H - y - ph - lh - PAD - 130))
            _xhs_frame(cv, a, sec, box, PAD + (CW - box) // 2, y, inz)
            ly = y + box + 52
            ly += draw_points(d, body, f, PAD, ly, CW, item_gap=gap) + 16
            for law in sec.get('laws', []):
                ly += law_card(cv, d, law, PAD, ly, CW) + 20

        # ---- X06 法条 ----
        elif rec == 'law':
            bh0 = (text_h(d, body, font(38), CW) + 30) if (body and not inz) else 0
            box = max(340, min(CW, H - y - bh0 - _laws_h(d, sec, CW) - PAD - 120))
            _xhs_frame(cv, a, sec, box, PAD + (CW - box) // 2, y, inz)
            ly = y + box + 44
            if body and not inz:
                ly += put(d, body, font(38), (PAD, ly, CW), gap=0.6) + 24
            for law in sec.get('laws', []):
                ly += law_card(cv, d, law, PAD, ly, CW) + 22

        # ---- X03 标准 ----
        else:
            bh = 0
            if body and not inz:
                bh = (points_h(d, body, font(40), CW) if kind == 'points'
                      else text_h(d, body, font(40), CW)) + 30
            box = min(CW, H - y - bh - _laws_h(d, sec, CW) - PAD - 100)
            box = max(box, 320)
            _xhs_frame(cv, a, sec, box, PAD + (CW - box) // 2, y, inz)
            ly = y + box + 44
            if body and not inz:
                ly += (draw_points(d, body, font(40), PAD, ly, CW) if kind == 'points'
                       else put(d, body, font(40), (PAD, ly, CW), gap=0.6)) + 18
            for law in sec.get('laws', []):
                ly += law_card(cv, d, law, PAD, ly, CW) + 20

        footer(d, W, H, PAD, plan, page)
        out.append((f'xhs_{i+1:02d}.png', cv))
    return out


def build_square(plan, mani):
    cfg = T.layout['square']
    W, H, PAD = cfg['width'], cfg['height'], cfg['pad']
    CW = W - 2 * PAD
    out = []
    f_body = font(T.type['body'] + 4, True)

    for i, sec in enumerate(plan['sections']):
        cv = Image.new('RGB', (W, H), T.PAPER)
        d = ImageDraw.Draw(cv)
        a = mani[sec['asset']]
        kind, body, _ = sec_body(sec)
        text = sec.get('text', '')
        inz = fits_inzone(a, sec)

        if inz or not body:
            art = get_art(a, text, CW, inz, None, max_h=H - 2 * PAD,
                          points=body if kind == 'points' else None)
            paste(cv, art, (W - art.width) // 2, (H - art.height) // 2)
        else:
            bh = text_h(d, text, f_body, CW) + 20
            space = H - 2 * PAD - bh - 24
            art = get_art(a, text, CW, False, None, max_h=space)
            y = PAD
            paste(cv, art, (W - art.width) // 2, y)
            y += art.height + 24
            put(d, text, f_body, (PAD, y, CW), align='center')
        out.append((f'square_{i+1:02d}.png', cv))
    return out


# ----------------------------------------------------------------- 朋友圈九宫格

def _cover_cell(cell, plan, S, SAFE, mani=None):
    """封面：深红满底 + 大标题 + 英文肌理带，底部白块里放副标题、目录和人物。

    目录放在白块里、用小字，不压在深红上——深红区只留标题，气场才干净。
    """
    cell.paste(Image.new('RGB', (S, S), T.RED), (0, 0))
    d = ImageDraw.Draw(cell)
    x = SAFE + 24
    w = S - 2 * x

    outline = [o for o in (sec.get('heading', '') for sec in plan.get('sections', []))][:7]
    outline = [o for o in outline if o]
    block_h = int(S * (0.42 if outline else 0.34))
    by = S - block_h

    # 先量标题，英文肌理带才能安放在标题与白块之间
    y0 = SAFE + 36
    kh = 0
    if plan.get('kicker'):
        kh = 30 + 26
    t = plan.get('title', '')
    tsize = fit_size(d, t, w, (by - y0 - kh) * 0.62, True, hi=80, lo=38)
    tlines = wrap_cjk(d, t, font(tsize, True, serif=True), w)
    title_end = y0 + kh + int(len(tlines) * tsize * 1.30)

    kw = (plan.get('kicker_en') or '').upper()
    gap = by - title_end
    if kw and gap > 96:
        layer = Image.new('RGBA', (S, S), (0, 0, 0, 0))
        dl = ImageDraw.Draw(layer)
        fk = font(min(int(gap * 0.80), int(S * 0.18)), True)
        while dl.textlength(kw, font=fk) > w + 40 and fk.size > 28:
            fk = font(fk.size - 5, True)
        dl.text((x - 4, title_end + (gap - fk.size * 1.18) / 2), kw,
                font=fk, fill=T.PAPER + (32,))
        cell.paste(Image.alpha_composite(cell.convert('RGBA'), layer).convert('RGB'), (0, 0))
        d = ImageDraw.Draw(cell)

    # 底部白块：副标题 + 目录 + 人物
    d.rounded_rectangle([SAFE, by, S - SAFE, S + 60],
                        radius=T.radius.get('cover', 12), fill=T.PAPER)
    art_id = plan.get('cover_asset', 'A01')
    art_w = 0
    if mani and art_id in mani:
        # 人物底部对齐画布、头部主动越过白块上沿，压进深红区。
        # 素材是抠好的透明底，出框是设计语言，不是溢出事故。
        over = int(block_h * 0.30)
        art = load_art(mani[art_id], int(w * 0.46))
        if art.height > block_h + over:
            r = (block_h + over) / art.height
            art = art.resize((int(art.width * r), int(art.height * r)), Image.LANCZOS)
        paste(cell, art, S - SAFE - art.width - 6, S - art.height + 4)
        art_w = art.width

    iw = w - art_w - 24
    cy = by + 40
    if plan.get('subtitle'):
        cy += put(d, plan['subtitle'], font(42, True, serif=True),
                  (x, cy, iw), fill=T.RED, gap=0.4) + 24
    if outline:
        # 两栏排列：单栏七行会把白块拉得又高又瘦，节奏不对
        osz = 24
        fo, fn = font(osz), font(int(osz * 0.9), True)
        rows = (len(outline) + 1) // 2
        colw = iw // 2
        lh = min(osz * 1.72, max(((S - 52) - cy) / max(rows, 1), osz * 1.3))
        for i, o in enumerate(outline):
            col, row = i // rows, i % rows
            ox = x + col * colw
            oy = cy + row * lh
            d.text((ox + 1, oy + 1), f'{i+1:02d}', font=fn, fill=T.RED)
            d.text((ox + int(osz * 1.9), oy), o, font=fo, fill=T.INK_SOFT)
        cy += rows * lh

    d.text((x, S - 62), author_block(plan)[0], font=font(25), fill=T.SUB)

    # kicker 改成无底色的宽字距小字——白胶囊太抢，也是「色块配白字」
    y = y0
    if plan.get('kicker'):
        fk2 = font(28, True)
        kx = x
        for ch in plan['kicker']:
            d.text((kx, y), ch, font=fk2, fill=(232, 196, 199))
            kx += d.textlength(ch, font=fk2) + 7
        y += kh
    ftitle = font(tsize, True, serif=True)
    for ln in tlines:
        d.text((x, y), ln, font=ftitle, fill=T.PAPER)
        y += tsize * 1.30


def logo_path():
    """按 character_set 取 logo。选了女版就必须用女版头像——
    末页头像不在 manifest 里，是跨集切换最容易漏的一环。"""
    key = 'logo_female' if T.character_set == 'female' else 'logo'
    name = T.brand.get(key) or T.brand.get('logo', 'logo.png')
    p2 = os.path.join(ASSETS, name)
    if not os.path.exists(p2) and key == 'logo_female':
        raise SystemExit(f'选了女版但找不到 {name}——女版 logo 未装。')
    return p2


def author_block(plan):
    """末页 / 作者卡要显示的三行。

    用户没在 checkpoint 里确认署名时**必须退到中性版**，不能退回默认的具名信息——
    把没经他确认的内容挂到一个具名律师加四项社会任职上，那是替人背书，
    比排版难看严重得多。
    """
    cp = plan.get('checkpoint') or {}
    named = cp.get('name_source') == 'user' or (
        cp.get('name_source') == 'default' and not cp.get('fallback'))
    b = T.brand
    if not named:
        return (b.get('fallback_headline', '内容说明'),
                b.get('fallback_role', '法律科普 · 仅供参考'),
                b.get('fallback_bio', ''),
                False)
    return (plan.get('footer') or b.get('name', ''),
            cp.get('title_override') or b.get('role', ''),
            b.get('bio', ''),
            True)


def _round_logo(path, size, ring=None):
    """把形象图裁成圆形头像，外圈留一道白边。

    白边不是装饰：圆圈骑在红白交界上时，人物头顶会直接顶到深红，
    挤得很局促。留一圈白，头顶和红色之间才有呼吸。
    """
    if ring is None:
        ring = max(8, int(size * 0.085))
    inner = size - ring * 2
    im = Image.open(path).convert('RGBA')
    sq = min(im.size)
    im = im.crop(((im.width - sq) // 2, 0, (im.width + sq) // 2, sq))
    im = im.resize((inner, inner), Image.LANCZOS)

    bg = Image.new('RGBA', (size, size), T.PAPER + (255,))
    bg.alpha_composite(im, (ring, ring))
    disc = Image.new('L', (size, size), 0)
    ImageDraw.Draw(disc).ellipse([0, 0, size - 1, size - 1], fill=255)
    out = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    out.paste(bg, (0, 0), disc)
    return out


def _cta_cell(cell, plan, S, SAFE, n):
    """末页：上红下白，两块整色通铺到边——不留内缩、不加圆角、不描边。

    logo 骑在两色交界线上、靠右但不贴边。文字左起排在白区，分三层：
    姓名 / 头衔行 / 社会任职逐条列。任职挤成一整段会很闷，必须一条一行。
    """
    by = S // 2
    cell.paste(Image.new('RGB', (S, by), T.RED), (0, 0))
    cell.paste(Image.new('RGB', (S, S - by), T.PAPER), (0, by))
    d = ImageDraw.Draw(cell)
    x = SAFE + 24
    w = S - 2 * x

    # 红区：小结 + 收束语，整组垂直居中
    cta = plan.get('cta', f'以上 {n} 个要点，供参考。\n具体个案以专业意见为准。')
    fcta = font(46, True, serif=True)
    y = max(SAFE + 30, int((by - (56 + text_h(d, cta, fcta, w, 0.48))) / 2))
    fk = font(28, True)
    kx = x
    for ch in plan.get('cta_label', '小结'):
        d.text((kx, y), ch, font=fk, fill=(232, 196, 199))
        kx += d.textlength(ch, font=fk) + 7
    y += 56
    put(d, cta, fcta, (x, y, w), fill=T.PAPER, gap=0.48)

    # logo 骑在交界线上，靠右侧但与右边线留出距离
    lg = logo_path()
    dia = int(S * 0.26)
    logo_bottom = by
    if os.path.exists(lg):
        rx = S - SAFE - int(S * 0.06) - dia
        paste(cell, _round_logo(lg, dia), rx, by - dia // 2)
        logo_bottom = by + dia // 2

    # 白区：姓名 → 头衔行 → 社会任职逐条。取值统一走 author_block，
    # 用户没确认署名时它会返回中性版，不会退回默认的具名信息
    a_name, a_role, a_bio, a_named = author_block(plan)
    items = [t.strip() for t in (a_bio or '').split('/') if t.strip()]
    f_name, f_role, f_item = font(52, True, serif=True), font(29), font(24)
    lh = int(f_item.size * 1.72)
    gh = 52 + 30 + (29 if a_role else 0) + (58 + len(items) * lh if items else 0)
    top, bot = logo_bottom + 26, S - 52
    ty = top + max(0, (bot - top - gh) // 2)

    d.text((x, ty), a_name, font=f_name, fill=T.INK_SOFT)
    ty += 52 + 30
    if a_role:
        # 兜底版的这一行是内容性质说明，不是头衔——用灰不用红，避免读成品牌强调
        d.text((x, ty), a_role, font=f_role, fill=T.RED if a_named else T.SUB)
        ty += 29 + 58
    if items:
        for it in items:
            d.text((x, ty), it, font=f_item, fill=T.SUB)
            ty += lh


def alt_surface():
    """次级面（分镜衬底）的底色。菱形斜边会穿过格子，所以统一用白——
    白色分镜块压在灰白交界上，本身就是把斜边压平的那块「正方形版面」。"""
    return T.PAPER


def gutter_px(S):
    """朋友圈九宫格的格间缝宽（像素）。"""
    return int(S * T.layout['wechat9'].get('gutter_ratio', 0.035))


def ambient_tiles(S, plan):
    """在「含缝」的整版画布上画居中大菱形，再按带缝坐标切九块。

    关键：朋友圈显示时九张图之间有缝，缝会把图推开。
    如果按 3S×3S 无缝画布切片，排到朋友圈里斜边就会错位——
    错位量正好等于缝宽，第 3 张和第 6 张的斜边最容易看出断层。
    所以画布必须是 3S + 2G，切片坐标也带上 G。

    另外：必须是连续的菱形。按格填色拼出来的是十字，不是菱形。
    """
    G = gutter_px(S)
    W = S * 3 + G * 2
    cv = Image.new('RGB', (W, W), T.PAPER)
    if plan.get('art_layer', 'diamond') != 'none':
        d = ImageDraw.Draw(cv)
        c, r = W / 2, W * 0.52
        d.polygon([(c, c - r), (c + r, c), (c, c + r), (c - r, c)], fill=T.TINT)
    tiles = []
    for i in range(9):
        ox, oy = (i % 3) * (S + G), (i // 3) * (S + G)
        tiles.append(cv.crop((ox, oy, ox + S, oy + S)).copy())
    return tiles


def _fit_square(art, box):
    """把素材等比放进一个固定尺寸的正方形里，居中留白。

    七个内容格必须共用同一个正方形画框，否则宽扁的素材（时间轴、四格）
    会长得和别人完全不一样，整组看上去就是一格出了错。
    """
    r = min(box / art.width, box / art.height)
    art = art.resize((max(1, int(art.width * r)), max(1, int(art.height * r))),
                     Image.LANCZOS)
    sq = Image.new('RGBA', (box, box), (0, 0, 0, 0))
    sq.paste(art, ((box - art.width) // 2, (box - art.height) // 2), art)
    return sq


def _content_cell(cell, sec, n, mani, S, SAFE, frame=None):
    """内容格：按 grid.yaml 的槽位排，不做动态分配。

    三个槽位：label（序号+标题）、art（正方形画框）、flow（正文 或 法条卡）。
    **画框位置不受内容多少影响**——这是 07 格那次问题的根治：
    以前画框尺寸由「剩下多少空间」决定，宽扁素材或多字正文都会把它挤变形。
    现在它有自己那块地，谁也动不了。

    正文和法条卡占同一块 flow：八股里第 4 节（依据）用法条卡，其余节用正文，
    所以两者永不同时出现，可以共用一块地而不打架。
    """
    d = ImageDraw.Draw(cell)
    page = f'wechat9_{n + 1}'
    a = mani[sec['asset']]
    kind, body, _ = sec_body(sec)
    inz = fits_inzone(a, sec)
    pts = body if kind == 'points' else None

    # ---- label 槽位：序号 + 标题 ----
    lb = slot('wechat9', 'content', 'label')
    heading = sec.get('heading', '')
    if heading:
        used = heading_row(d, lb[0], lb[1], lb[2], n, heading, size=46)
        log_slot(page, 'label', lb, [lb[0], lb[1], lb[2], min(used, lb[3])])
        if used > lb[3]:
            OVERFLOW_LOG.append(f'{page}/label: 标题超出槽位 {used - lb[3]}px，'
                                f'请把 heading 压到 10 字以内')

    # ---- art 槽位：正方形画框，等比装入后居中 ----
    ar = slot('wechat9', 'content', 'art')
    # 分镜框会在四周各加一圈边线，装入尺寸要先把它扣掉，
    # 否则成品比槽位大一圈——R12 抓到过这个，差 6px。
    fw = T.comic.get('frame_width', 3) if T.comic.get('frame_art') else 0
    box = min(ar[2], ar[3]) - fw * 2
    art = render_inzone(a, sec.get('text', ''), 1254, pts) if inz else \
        load_art(a, 1254, trim=True)
    art = comic_frame(_fit_square(art, box))
    ax = ar[0] + (ar[2] - art.width) // 2
    ay = ar[1] + (ar[3] - art.height) // 2
    paste(cell, art, ax, ay)
    log_slot(page, 'art', ar, [ax, ay, art.width, art.height])

    # ---- flow 槽位：法条 / note / 正文 ----
    #
    # 正文进了图内容器（牌子、气泡、白板）时，flow 就空着了——结论那格
    # 曾经因此下方一片空白。所以这种情况下 flow 放 `note`：
    # **图内一句话结论 + 下方一段展开**，两者不重复。
    fl = slot('wechat9', 'content', 'flow')
    laws = sec.get('laws', [])
    note = sec.get('note')
    if inz and note and not laws:
        mn = grid()['min_size']
        draw_in_slot(d, note, fl, start=36, min_size=mn['body'],
                     gap=0.6, page=page, name='flow')
        return
    if inz and not note and not laws:
        OVERFLOW_LOG.append(
            f'{page}/flow: 正文进了图内容器，下方槽位空着——'
            f'给这一节加 note 写一段展开，别留空')
    if laws:
        cy = fl[1]
        for law in laws:
            h = law_card(cell, d, law, fl[0], cy, fl[2])
            cy += h + 12
        log_slot(page, 'flow', fl, [fl[0], fl[1], fl[2], cy - 12 - fl[1]])
        if cy - 12 > fl[1] + fl[3]:
            OVERFLOW_LOG.append(f'{page}/flow: 法条卡超出槽位 '
                                f'{int(cy - 12 - fl[1] - fl[3])}px，'
                                f'请精简条文原文或只写法名')
    elif not inz and body:
        mn = grid()['min_size']
        if kind == 'points':
            _draw_points_in_slot(d, body, fl, page)
        else:
            draw_in_slot(d, body, fl, start=38, min_size=mn['body'],
                         gap=0.58, page=page, name='flow')


def _draw_points_in_slot(d, points, box, page):
    """提纲式正文排进槽位：先按条数定字号，再逐条画。"""
    x, y, w, h = box
    mn = grid()['min_size']['body']
    size = 38
    while size >= mn:
        f = font(size)
        need = points_h(d, points, f, w, item_gap=int(size * 0.55))
        if need <= h:
            break
        size -= 2
    f = font(size)
    used = draw_points(d, points, f, x, y, w, item_gap=int(size * 0.55))
    log_slot(page, 'flow', box, [x, y, w, min(used, h)])
    if used > h:
        OVERFLOW_LOG.append(f'{page}/flow: 提纲超出槽位 {used - h}px，'
                            f'条数或单条字数要减')
    if size < 38:
        OVERFLOW_LOG.append(f'{page}/flow: 字号 38 → {size} 才排得下')


def _brand_cell(cell, S, SAFE, quote=None, plan=None):
    """留白格：不足七节时填这一格。"""
    d = ImageDraw.Draw(cell)
    m = SAFE + 30
    if quote:
        d.text((m + 54, m + 50), '\u201c', font=font(90, True, serif=True), fill=T.RED)
        f = font(fit_size(d, quote, S - 2 * m - 108, S * 0.38, True, hi=62, lo=28),
                 True, serif=True)
        ls = wrap_cjk(d, quote, f, S - 2 * m - 108)
        y = (S - len(ls) * f.size * 1.5) / 2
        for ln in ls:
            d.text(((S - d.textlength(ln, font=f)) / 2, y), ln, font=f, fill=T.RED_DEEP)
            y += f.size * 1.5
    else:
        f = font(44, True, serif=True)
        nm = author_block(plan)[0] if plan else T.name
        d.text(((S - d.textlength(nm, font=f)) / 2, (S - 44) / 2),
               nm, font=f, fill=T.RED)


def build_wechat9(plan, mani):
    cfg = T.layout['wechat9']
    S, SAFE = cfg['cell'], cfg['safe']
    secs = plan['sections'][:7]
    quotes = list(plan.get('pull_quotes', []))

    tiles = ambient_tiles(S, plan)
    cells = []
    for idx in range(9):
        cell = tiles[idx]
        if idx == 0:
            _cover_cell(cell, plan, S, SAFE, mani)
        elif idx == 8:
            _cta_cell(cell, plan, S, SAFE, len(secs))
        elif idx - 1 < len(secs):
            _content_cell(cell, secs[idx - 1], idx, mani, S, SAFE)
        else:
            _brand_cell(cell, S, SAFE, quotes.pop(0) if quotes else None, plan)
        cells.append(cell)

    out = [(f'wechat9_{i+1}.png', c) for i, c in enumerate(cells)]
    # 预览按真实缝宽拼，所见即朋友圈所得
    G = gutter_px(S)
    M = G * 2
    prev = Image.new('RGB', (S * 3 + G * 2 + M * 2, S * 3 + G * 2 + M * 2),
                     (214, 211, 206))
    for i, c in enumerate(cells):
        prev.paste(c, (M + (i % 3) * (S + G), M + (i // 3) * (S + G)))
    out.append(('wechat9_预览.png', prev.resize((1280, 1280), Image.LANCZOS)))
    return out


# ---------------------------------------------------------------- 公众号
#
# 公众号要的是**正文插图**，不是一张长图。三类产出：
#   wechat_cover.png    首条封面 2.35:1（微信官方推荐 900x383，我们出 1080x460）
#   wechat_square.png   次条封面 1:1 —— 注意微信要求它必须是正文里用过的图
#   wechat_01..N.png    正文插图，宽 1080，高度随内容，插在段落之间
#
# 正文插图一律**横向构图**：公众号竖向滚动，竖图会占满整屏打断阅读节奏。
# 每张自带浅灰圆角底，否则纯白插图会和正文白底糊在一起、没有边界。
#
# W01 concept  左图右文，默认
# W02 points   提纲式，图在左
# W03 law      法条卡为主
# W04 quote    深红满幅金句，用来做段落分隔
# W05 flow     宽扁素材（D07/D12/D04/D08）横向铺开


def _wechat_recipe(sec, a):
    if sec.get('recipe'):
        return sec['recipe']
    kind, body, n = sec_body(sec)
    if sec.get('laws'):
        return 'law'
    if n and n <= 20 and kind == 'text':
        return 'quote'
    if a['id'] in ('D04', 'D07', 'D08', 'D12', 'C08'):
        return 'flow'
    if kind == 'points':
        return 'points'
    return 'concept'


def _wechat_cover(plan, mani, W):
    """头条封面 2.35:1。

    微信会把它裁成中央的方形去做历史列表和分享缩略图，所以
    **标题、kicker、落款这些核心信息必须全部落在居中的 1:1 安全区里**。
    安全区之外只放氛围和人物——被裁掉也不丢信息。
    """
    ratio = T.layout['wechat'].get('cover_ratio', 2.35)
    H = int(W / ratio)
    cv = Image.new('RGB', (W, H), T.RED)
    d = ImageDraw.Draw(cv)
    safe = H                                    # 居中 1:1 安全区
    sx = (W - safe) // 2

    # 安全区左侧：极淡英文肌理，纯氛围
    kw = (plan.get('kicker_en') or '').upper()
    if kw and sx > 80:
        layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        dl = ImageDraw.Draw(layer)
        f = font(int(H * 0.42), True)
        while dl.textlength(kw, font=f) > sx * 1.5 and f.size > 26:
            f = font(f.size - 5, True)
        dl.text((26, (H - f.size * 1.2) / 2), kw, font=f, fill=T.PAPER + (30,))
        cv = Image.alpha_composite(cv.convert('RGBA'), layer).convert('RGB')
        d = ImageDraw.Draw(cv)

    # 安全区右侧：人物，出血到画布右边
    if plan.get('cover_asset', 'A01') in mani:
        art = load_art(mani[plan.get('cover_asset', 'A01')], int(H * 0.92))
        if art.height > H + 20:
            r = (H + 20) / art.height
            art = art.resize((int(art.width * r), int(art.height * r)), Image.LANCZOS)
        paste(cv, art, W - 30 - art.width, H - art.height + 6)

    # 安全区内：核心信息
    x = sx + 34
    w = safe - 68
    y = int(H * 0.16)
    if plan.get('kicker'):
        fk = font(22, True)
        kx = x
        for ch in plan['kicker']:
            d.text((kx, y), ch, font=fk, fill=(232, 196, 199))
            kx += d.textlength(ch, font=fk) + 6
        y += 42
    t = plan.get('title', '')
    ts = fit_size(d, t, w, H * 0.52, True, hi=62, lo=28)
    f = font(ts, True, serif=True)
    for ln in wrap_cjk(d, t, f, w):
        d.text((x, y), ln, font=f, fill=T.PAPER)
        y += ts * 1.26
    if plan.get('subtitle'):
        d.text((x, y + 6), plan['subtitle'], font=font(21), fill=(226, 188, 192))
    d.text((x, H - 44), author_block(plan)[0], font=font(20), fill=(214, 172, 176))
    return cv


def _wechat_square(plan, mani, W=1080):
    """次条 / 分享封面 1:1。

    这张在列表里显示得很小，元素越少越好——一个 logo 加一句极短标题
    比复杂的图文组合有效。副标题、落款、目录一律不放。
    `cover_short` 没给就退到 subtitle，再退到 title。
    """
    cv = Image.new('RGB', (W, W), T.RED)
    d = ImageDraw.Draw(cv)
    x = 78
    w = W - 2 * x
    short = (plan.get('cover_short') or plan.get('square_title')
             or plan.get('subtitle') or plan.get('title', ''))
    short = short.replace('\n', '')

    lg = logo_path()
    dia = int(W * 0.30)
    ts = fit_size(d, short, w, W * 0.34, True, hi=124, lo=44)
    f = font(ts, True, serif=True)
    lines = wrap_cjk(d, short, f, w)
    gap = 58
    gh = (dia + gap if os.path.exists(lg) else 0) + int(len(lines) * ts * 1.24)
    y = (W - gh) // 2
    if os.path.exists(lg):
        paste(cv, _round_logo(lg, dia), (W - dia) // 2, y)
        y += dia + gap
    for ln in lines:
        d.text(((W - d.textlength(ln, font=f)) / 2, y), ln, font=f, fill=T.PAPER)
        y += ts * 1.24
    return cv


def build_wechat(plan, mani):
    cfg = T.layout['wechat']
    W, PAD, MAXH = cfg['width'], cfg['pad'], cfg['max_h']
    CW = W - 2 * PAD
    out = [('wechat_cover.png', _wechat_cover(plan, mani, W)),
           ('wechat_square.png', _wechat_square(plan, mani))]

    probe = ImageDraw.Draw(Image.new('RGB', (8, 8)))
    nseq = 0
    for i, sec in enumerate(plan['sections'], 1):
        a = mani[sec['asset']]
        kind, body, nchar = sec_body(sec)
        inz = fits_inzone(a, sec)
        rec = _wechat_recipe(sec, a)
        f_head = font(40, True, serif=True)
        f_body = font(34)

        # ---- W04 金句：深红满幅，做段落分隔用 ----
        if rec == 'quote':
            fq = font(fit_size(probe, body, CW - 60, 260, True, hi=72, lo=40),
                      True, serif=True)
            H = text_h(probe, body, fq, CW - 60, 0.44) + 150
            cv = Image.new('RGB', (W, H), T.RED)
            d = ImageDraw.Draw(cv)
            put(d, body, fq, (PAD + 30, 62, CW - 60), fill=T.PAPER, gap=0.44)
            d.text((PAD + 30, H - 56), author_block(plan)[0],
                   font=font(22), fill=(226, 180, 184))
            out.append((f'wechat_{i:02d}.png', cv))
            continue

        # 其余版式：浅灰圆角底 + 左图右文（横向构图）
        head_h = 0
        if sec.get('heading'):
            head_h = text_h(probe, sec['heading'], f_head, CW - 110, 0.4) + 34
        box = 400 if rec != 'flow' else int(CW * 0.42)
        if rec == 'flow':
            box = min(int(CW * 0.62), 560)
        if inz:
            box = min(int(CW * 0.66), 620)      # 字在图里，图就该大
        tw = CW - box - 46
        bh = 0
        if body and not inz:
            bh = (points_h(probe, body, f_body, tw) if kind == 'points'
                  else text_h(probe, body, f_body, tw))
        lh = _laws_h(probe, sec, CW)
        H = min(MAXH, max(box + 96 + head_h, head_h + max(box, bh) + 96) + lh)

        cv = Image.new('RGB', (W, H), T.PAPER)
        d = ImageDraw.Draw(cv)
        d.rounded_rectangle([0, 0, W - 1, H - 1],
                            radius=T.radius.get('block', 12), fill=T.TINT)
        y = 48
        if sec.get('heading'):
            nseq += 1
            y += heading_row(d, PAD, y, CW, nseq, sec['heading'], size=40) + 30

        avail = H - y - 48 - lh
        b = min(box, avail)
        art = render_inzone(a, sec.get('text', ''), 1254,
                            body if kind == 'points' else None) if inz \
            else load_art(a, 1254, trim=True)
        art = comic_frame(_fit_square(art, b))
        # 文字已经在图里了就不要再留文字栏——右半空着比什么都难看
        paste(cv, art, PAD + (CW - art.width) // 2 if inz else PAD, y)

        if body and not inz:
            tx = PAD + b + 46
            twx = W - PAD - tx
            th = (points_h(d, body, f_body, twx) if kind == 'points'
                  else text_h(d, body, f_body, twx))
            ty = y + max(0, (b - th) // 2)
            (draw_points(d, body, f_body, tx, ty, twx) if kind == 'points'
             else put(d, body, f_body, (tx, ty, twx), gap=0.62))

        ly = y + b + 34
        for law in sec.get('laws', []):
            ly += law_card(cv, d, law, PAD, ly, CW) + 18
        out.append((f'wechat_{i:02d}.png', cv))
    return out


BUILDERS = {'wechat': build_wechat, 'wechat9': build_wechat9,
            'xhs': build_xhs, 'square': build_square,
            'longpic': build_longpic}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('plan')
    ap.add_argument('-o', '--outdir', default='out')
    a = ap.parse_args()

    plan = json.load(open(a.plan))
    if plan.get('character_set'):
        T.character_set = plan['character_set']
    mani = load_manifest()
    for s in plan['sections']:
        if s['asset'] not in mani:
            sys.exit(f"素材编号不存在: {s['asset']}")

    fmt = plan.get('format', 'longpic')
    if fmt not in BUILDERS:
        sys.exit(f'未知格式 {fmt}，可选: {list(BUILDERS)}')

    os.makedirs(a.outdir, exist_ok=True)
    for name, img in BUILDERS[fmt](plan, mani):
        p = os.path.join(a.outdir, name)
        img.save(p, optimize=True)
        print(f'{p}  {img.width}x{img.height}')

    # 布局报告：每个元素落在哪个槽位、实际墨迹到哪。selfcheck 的 R12 验它。
    if LAYOUT_LOG:
        json.dump({'format': fmt, 'slots': LAYOUT_LOG, 'overflow': OVERFLOW_LOG},
                  open(os.path.join(a.outdir, 'layout.json'), 'w'),
                  ensure_ascii=False, indent=1)
    if OVERFLOW_LOG:
        print(f'\n⚠  {len(OVERFLOW_LOG)} 处文字挤不进槽位（已缩字号或截断，未溢出）：')
        for m in OVERFLOW_LOG:
            print(f'   - {m}')
        print('   槽位是硬约束，处理办法是减字数，不是放宽槽位。')

    pending = [l for s in plan['sections'] for l in s.get('laws', [])
               if not l.get('verified', False)]
    if pending:
        print(f'\n⚠  {len(pending)} 处法条引用未核实（图上不标，只在这里提醒）：')
        for l in pending:
            print(f'   - {l["source"]}')
        print('   成品上看不出来，所以这份清单必须原样转达给用户，不许吞掉。')
        print('   核对无误后把该条 verified 改成 true。')


if __name__ == '__main__':
    main()
