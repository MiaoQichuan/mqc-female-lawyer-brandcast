#!/usr/bin/env python3
"""
selfcheck.py — 出图后的自动自检

用法:
    python3 selfcheck.py plan.json outdir/

规则编号，FAIL 必须修完再交付，WARN 要在回复里主动说明、不许吞掉。

  R1  素材有效性    编号存在、相邻不重复
  R2  九宫格结构    节数、封面字段
  R3  文字量        每节字数下限；提纲条数
  R4  法条          verified 字段齐全、未核实清单、光条号没原文
  R5  配色          纯黑滥用、红色预算
  R6  边缘          文字或细节是否被画布裁切（色块通铺/人物出血属设计，不算）
  R7  填充度        画面内容覆盖率、底部空白带（像素级实测）
  R8  一致性        九宫格七格的画框尺寸与位置是否对齐
  R9  八股结构      法条卡只在第 5 张；段位顺序固定
  R10 核实记录      来源档位、效力状态、交叉核对是否达到采信标准
  R11 强制交互      末页署名/形象/收尾是否确认过（含兜底路径）
  R12 版面栅格      每个元素是否落在 grid.yaml 的槽位内；槽位是否重叠
  R13 内容准确性    已废止法律、规范用语走样、绝对化承诺、脱敏、期限出处
  R14 图文相符      素材是否与段位语义相符、情绪极性是否冲突、库存核对
"""

import json, os, re, sys, glob
from PIL import Image
import numpy as np
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, '..', 'assets')

MIN_CHARS = {'wechat9': 60, 'xhs': 80, 'longpic': 100, 'square': 40, 'wechat': 30}

issues, warns, oks = [], [], []


def hx(s):
    s = s.lstrip('#')
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def check_text_length(plan):
    fmt = plan.get('format', 'longpic')
    lo = MIN_CHARS.get(fmt, 60)
    short = []
    thin = []
    for i, sec in enumerate(plan['sections'], 1):
        # 封面页、尾页、图内叠字的素材本来就该短，不算
        if sec.get('recipe') in ('cover', 'end'):
            continue
        if sec['asset'] in ('D01', 'D02', 'D03', 'D07', 'C02', 'B09'):
            continue
        pts = sec.get('points')
        if pts:
            # 提纲式条目天然短，下限打六折；但条数太少说明拆得没意义
            n = sum(len(p) for p in pts)
            if len(pts) < 2:
                thin.append(f"第{i}节只有 1 条 points，不该用提纲，改回自然段")
            if n < lo * 0.6:
                short.append(f"第{i}节({sec['asset']}) 提纲共{n}字")
            continue
        n = len(sec.get('text', ''))
        if n < lo:
            short.append(f"第{i}节({sec['asset']}) {n}字")
    for t in thin:
        warns.append(t)
    if short:
        warns.append(f"R3 文字偏短，低于 {fmt} 的 {lo} 字下限：{'；'.join(short)}\n"
                     f"     → 内容太薄，读者看到的就是一组形象照。补充展开或与相邻节合并。")
    else:
        oks.append(f"R3 各节字数达标（≥{lo}）")


def check_laws(plan):
    laws = [l for s in plan['sections'] for l in s.get('laws', [])]
    if not laws:
        oks.append('R4 无法条引用')
        return
    missing = [l for l in laws if 'verified' not in l]
    pending = [l for l in laws if not l.get('verified', False)]
    if missing:
        issues.append(f"{len(missing)} 处法条引用缺 verified 字段——必须显式标注核实状态")
    if pending:
        warns.append(f"R4 {len(pending)} 处法条未核实（**图上不做任何标记**）：\n" +
                     '\n'.join(f"       - {l['source']}" for l in pending) +
                     "\n     → 成品上看不出来，所以这份清单必须原样转达给用户。"
                     "\n       图上不打「待核实」是有意的：那是给作者看的流程标记，"
                     "印在成品上会让读者以为法条本身有疑问。")
    if laws and not missing and not pending:
        oks.append(f"{len(laws)} 处法条引用均已核实")

    # 条号看起来是猜的：写了「第X条」但没有条文原文
    naked = [l for l in laws if '条' in l['source'] and not l.get('text')]
    if naked:
        warns.append(f"{len(naked)} 处只写了条号没有条文原文——"
                     f"条号不确定时应当只写法名，不写条号")


def check_colors(outdir, theme):
    """纯黑滥用 + 红色预算。"""
    red = np.array(hx(theme['brand']['red']))
    for p in sorted(glob.glob(os.path.join(outdir, '*.png'))):
        if '预览' in p:
            continue
        a = np.array(Image.open(p).convert('RGB')).astype(int)
        total = a.shape[0] * a.shape[1]

        # 纯黑：三通道都 < 16。线稿本身有黑，所以阈值放宽到 6%
        pure_black = ((a < 16).all(axis=2)).sum() / total
        if pure_black > 0.06:
            warns.append(f"{os.path.basename(p)} 纯黑像素占 {pure_black:.1%}，"
                         f"检查是否有非正文元素用了纯黑")

        # 红色面积。满红底的封面/末页除外
        d = np.abs(a - red).sum(axis=2)
        red_frac = (d < 60).sum() / total
        if 0.06 < red_frac < 0.35:
            warns.append(f"{os.path.basename(p)} 红色占 {red_frac:.1%}，"
                         f"规范要求红色 opt-in、每图 1–2 处，确认没有滥用")
    oks.append('R5 配色已扫描')


def check_edges(outdir):
    """R6 内容不能被画布裁切。

    要区分两类贴边：**色块通铺到边、人物出血**是设计（明确要求过的），
    **文字或细节被裁**是缺陷。用连通域面积和跨度区分——细节是小而局部的。
    只看「边缘暗像素比例」会把满底色的封面误报成裁切。
    """
    from scipy import ndimage
    clipped = []
    for p in sorted(glob.glob(os.path.join(outdir, '*.png'))):
        if '预览' in p:
            continue
        a = np.array(Image.open(p).convert('RGB')).astype(int)
        H, W = a.shape[:2]
        ink = np.abs(a - a[2, 2]).sum(axis=2) > 60
        if not ink.any():
            continue
        lab, n = ndimage.label(ink)
        edge = set(np.unique(np.concatenate(
            [lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
        counts = np.bincount(lab.ravel(), minlength=n + 1)
        boxes = ndimage.find_objects(lab)
        for i in edge:
            sy, sx = boxes[i - 1]
            area = counts[i] / (W * H)
            span = max((sx.stop - sx.start) / W, (sy.stop - sy.start) / H)
            if area > 0.015 or span > 0.85:
                continue                          # 色块 / 人物出血，属设计
            clipped.append(f'{os.path.basename(p)} 处 ({sx.start},{sy.start}) '
                           f'{sx.stop-sx.start}x{sy.stop-sy.start}px')
    if clipped:
        issues.append('R6 有内容被画布裁切：\n' +
                      '\n'.join(f'       - {c}' for c in clipped[:6]) +
                      '\n     → 色块通铺和人物出血是设计，这些是尺寸小的细节，'
                      '说明真的溢出了')
    else:
        oks.append('R6 无内容被裁切（色块通铺与人物出血已排除）')


def check_assets_exist(plan):
    mani = yaml.safe_load(open(os.path.join(ASSETS, 'manifest.yaml')))
    ids = {a['id'] for a in mani['assets']}
    bad = [s['asset'] for s in plan['sections'] if s['asset'] not in ids]
    if bad:
        issues.append(f"R1 素材编号不存在：{', '.join(bad)}")
    # 相邻两节用同一张
    seq = [s['asset'] for s in plan['sections']]
    dup = [seq[i] for i in range(1, len(seq)) if seq[i] == seq[i - 1]]
    if dup:
        warns.append(f"R1 相邻两节用了同一张素材：{', '.join(set(dup))}——换一张，避免呆板")
    if not bad and not dup:
        oks.append('R1 素材编号有效且无相邻重复')


def check_wechat9(plan):
    if plan.get('format') != 'wechat9':
        return
    n = len(plan['sections'])
    if n > 7:
        issues.append(f"R2 wechat9 只有 7 个正文格，当前 {n} 节会被截断——梳理阶段就要压到 7 节以内")
    elif n < 7 and not plan.get('pull_quotes'):
        warns.append(f"只有 {n} 节，剩余 {7 - n} 格会是空的品牌格——"
                     f"在 pull_quotes 里放金句填上")
    if not plan.get('kicker'):
        warns.append('R2 封面缺 kicker 栏目标签')
    if not plan.get('subtitle'):
        warns.append('R2 封面缺 subtitle 副标题')


def _content_bbox(img, bg_tol=12):
    """量出画面里真正有内容的范围。用于填充度和空白带检测。"""
    a = np.array(img.convert('L'))
    # 背景 = 出现最多的那个亮色调（白或浅灰或深红转灰后的值）
    vals, cnt = np.unique(a, return_counts=True)
    bg = int(vals[np.argmax(cnt)])
    ink = np.abs(a.astype(int) - bg) > bg_tol
    if not ink.any():
        return None, 0.0
    rows = np.where(ink.any(axis=1))[0]
    cols = np.where(ink.any(axis=0))[0]
    return (int(cols[0]), int(rows[0]), int(cols[-1]), int(rows[-1])), \
        float(ink.mean())


def check_fill(plan, outdir):
    """R7 填充度：内容要吃满画布，底部不能留一大条空白。"""
    fmt = plan.get('format', 'longpic')
    if fmt in ('longpic', 'wechat'):
        oks.append('R7 填充度：长图 / 公众号插图不适用')
        return
    thin = []
    for p in sorted(glob.glob(os.path.join(outdir, '*.png'))):
        if '预览' in p:
            continue
        im = Image.open(p)
        H = im.height
        bbox, _ = _content_bbox(im)
        if bbox is None:
            issues.append(f"R7 {os.path.basename(p)} 整页空白")
            continue
        # 满底色的封面/末页跳过——它们本来就是整块颜色
        a = np.array(im.convert('L'))
        if (np.abs(a.astype(int) - int(np.median(a))) < 12).mean() > 0.55:
            continue
        bottom_gap = (H - 1 - bbox[3]) / H
        cover = (bbox[3] - bbox[1]) / H
        if bottom_gap > 0.16:
            thin.append(f"{os.path.basename(p)} 底部空 {bottom_gap:.0%}")
        elif cover < 0.72:
            thin.append(f"{os.path.basename(p)} 内容只占 {cover:.0%} 高度")
    if thin:
        warns.append("R7 填充度不足：" + "；".join(thin) +
                     "\n     → 3:4 卡逐张独立刷，欠填看着像漏排。放大画框或补内容，不要留空。")
    else:
        oks.append('R7 各页填充度达标')


def check_consistency(plan, outdir):
    """R8 九宫格七格的画框必须同尺寸同位置——一格不一样，整组就像出了错。

    优先读 layout.json 的 art 槽位记录：那是渲染时写下的权威值。
    早期版本靠「找最长的水平深色线」在像素里定位画框，但那依赖分镜框边线存在；
    边线关掉之后就找不到了，会误报成没对齐。判据不该依赖某个视觉选项。
    """
    if plan.get('format') != 'wechat9':
        return
    lp = os.path.join(outdir, 'layout.json')
    if os.path.exists(lp):
        rows = json.load(open(lp, encoding='utf-8')).get('slots', [])
        arts = [tuple(r['bbox']) for r in rows
                if r['slot'] == 'art' and r.get('bbox')]
        if len(arts) >= 3:
            uniq = set(arts)
            if len(uniq) == 1:
                oks.append(f'R8 七格画框同位同尺寸 {arts[0]}')
            else:
                issues.append(f'R8 七格画框不一致，出现 {len(uniq)} 种：'
                              f'{sorted(uniq)[:3]}'
                              f'\n     → 应由 grid.yaml 的 art 槽位统一，'
                              f'检查是否有素材绕过了槽位')
            return

    # 没有 layout.json 时退回像素法（只在有分镜框边线时可靠）
    tops, sizes = [], []
    for i in range(2, 9):
        p2 = os.path.join(outdir, f'wechat9_{i}.png')
        if not os.path.exists(p2):
            continue
        a = np.array(Image.open(p2).convert('L')).astype(int)
        rowsum = (a < 120).sum(axis=1)
        peak = int(rowsum.max())
        if peak < a.shape[1] * 0.30:
            continue
        cand = np.where(rowsum >= peak * 0.92)[0]
        tops.append(int(cand[0]))
        sizes.append(peak)
    if len(tops) >= 3:
        if max(tops) - min(tops) > 10 or max(sizes) - min(sizes) > 14:
            warns.append(f'R8 像素法测得画框可能不齐（上沿 {min(tops)}–{max(tops)}，'
                         f'边长 {min(sizes)}–{max(sizes)}）——'
                         f'但没有 layout.json 无法确认，建议重新出图')
        else:
            oks.append('R8 七格画框对齐（像素法）')


def check_law_placement(plan):
    """R9 九宫格的法条卡只能放第 5 张（中心格）。

    中心格整格都在浅灰菱形内部，法条卡这种又高又宽的元素放在那里，
    四周底色均匀、边界干净。放在别的格，菱形斜边会从卡片上穿过去。
    """
    if plan.get('format') != 'wechat9':
        return
    secs = plan['sections']
    bad = [i + 1 for i, s2 in enumerate(secs) if s2.get('laws') and i != 3]
    if bad:
        issues.append(
            f"R9 法条卡出现在第 {', '.join(map(str, bad))} 节"
            f"（= 第 {', '.join(str(i + 1) for i in bad)} 张图），"
            f"只能放第 4 节 = 第 5 张图（中心格）"
            f"\n     → 中心格整格在菱形内，别的格菱形斜边会从卡片上穿过。"
            f"把法条并到第 4 节（依据段），或改用正文表述")
    elif any(s2.get('laws') for s2 in secs):
        oks.append('R9 法条卡在第 5 张（中心格）')
    # 段位顺序检查
    want = ['scene', 'conclusion', 'elements', 'basis', 'myth', 'exception', 'action']
    got = [s2.get('role') for s2 in secs[:7]]
    if any(got) and got != want[:len(got)]:
        warns.append(f"R9 八股段位顺序不对：{got}\n"
                     f"     → 固定顺序是 {want}，用 skeleton.py 生成骨架可避免")


def check_verification(plan):
    """R10 法条核实记录的完整性与采信档位。

    脚本调不了 MCP，取证是模型层做的。这里只校验记录本身够不够格——
    尤其拦两种情况：拿工商类数据源（企查查这类）去核法条，以及漏记效力状态。
    「条号对但这一版已废止」是最隐蔽的错，看起来完全正确。
    """
    reg_path = os.path.join(ASSETS, 'verify-sources.yaml')
    if not os.path.exists(reg_path):
        warns.append('R10 缺 assets/verify-sources.yaml，跳过核实档位校验')
        return
    reg = yaml.safe_load(open(reg_path, encoding='utf-8'))
    srcs = {s2['id']: s2 for s2 in reg['sources']}
    tiers, rules = reg['tiers'], reg['rules']

    laws = [(i + 1, l) for i, s2 in enumerate(plan.get('sections', []))
            for l in s2.get('laws', [])]
    if not laws:
        return

    for n, law in laws:
        tag = f"第{n}节 {law.get('source', '(缺 source)')[:24]}"
        ck = law.get('checked') or {}
        claimed = bool(law.get('verified'))

        if claimed and not ck:
            issues.append(f"R10 {tag} 标了 verified 但没有 checked 记录"
                          f"\n     → 采信要有据可查，补 via/tier/status/at 或改回 false")
            continue
        if not ck:
            continue

        miss = [f for f in rules['required_fields'] if not ck.get(f)]
        if miss:
            (issues if claimed else warns).append(
                f"R10 {tag} 核实记录缺 {'、'.join(miss)}")

        via = ck.get('via')
        src = srcs.get(via)
        if via and not src:
            warns.append(f"R10 {tag} 来源 {via} 不在注册表里"
                         f"\n     → 用 verify-sources.yaml 里的 id，或先把这个源登记进去")
        tier = src['tier'] if src else ck.get('tier')
        if tier and not tiers.get(tier, {}).get('can_verify_law'):
            issues.append(
                f"R10 {tag} 用「{tiers.get(tier, {}).get('name', tier)}」核法条"
                f"\n     → 档位 {tier} 是主体或检索辅助类，不能作为法条依据。"
                f"企查查这类只能核当事人主体")

        st = ck.get('status')
        if st and st not in rules['status_enum']:
            warns.append(f"R10 {tag} 效力状态「{st}」不是合法取值")
        if claimed and st in (None, '未确认'):
            issues.append(f"R10 {tag} 标了 verified 但效力状态未确认"
                          f"\n     → 条号对而这一版已废止是最隐蔽的错，status 必填")
        if st in ('已废止', '尚未生效'):
            issues.append(f"R10 {tag} 这一版{st}，不能作为现行依据引用")

        if claimed and tier == 2 and not ck.get('cross'):
            warns.append(f"R10 {tag} 只有单个商业库来源"
                         f"\n     → 商业库存在收录延迟，需第二个不同的库交叉核对")

    good = sum(1 for _n, l in laws if l.get('verified') and l.get('checked'))
    oks.append(f'R10 法条核实记录已扫描（{good}/{len(laws)} 达标）')


def check_checkpoint(plan):
    """R11 强制交互：末页的署名、形象、收尾话术必须确认过才出图。

    这三样直接印在成品上，问错了整套图要重出。所以宁可卡住流程，
    也不要出一套署名错了的图——重出的成本远高于多问一句。
    """
    cp = plan.get('checkpoint')
    if not cp:
        issues.append('R11 没有 checkpoint 记录，说明出图前没做强制交互'
                      '\n     → 跑 python3 scripts/checkpoint.py plan.json，'
                      '把问题原样给用户看，答案用 --record 写回；'
                      '用户明确跳过就用 --skip')
        return
    if cp.get('fallback'):
        warns.append('R11 收尾走的是兜底话术（不体现个人身份）'
                     '\n     → 交付时说明这一点。如果这套图要挂在他名下发布，'
                     '建议补一句他自己的说法')
    elif not cp.get('confirmed'):
        issues.append('R11 checkpoint 存在但 confirmed 不为真'
                      '\n     → 用户还没确认，不要出图')
    style = cp.get('style')
    if style not in ('male', 'female'):
        issues.append(f'R11 形象风格未确认或取值非法：{style!r}'
                      '\n     → 只能是 male 或 female')
    else:
        oks.append(f'R11 强制交互已完成（形象 {style}，'
                   f'收尾{"兜底" if cp.get("fallback") else "自定"}）')


def check_grid(outdir):
    """R12 每个元素必须落在自己的槽位里，槽位之间不许重叠。

    这是「文字不出框、不与图交错」的硬保证。判据不是看渲染图好不好看，
    而是读 compose 输出的布局报告，逐条比对墨迹包围盒与槽位。
    槽位重叠意味着文字会压到图上，所以也要查。
    """
    lp = os.path.join(outdir, 'layout.json')
    if not os.path.exists(lp):
        return
    rep = json.load(open(lp, encoding='utf-8'))
    rows = rep.get('slots', [])
    if not rows:
        return

    out_of_slot = []
    for r in rows:
        bb, box = r.get('bbox'), r['box']
        if not bb:
            continue
        # 允许 2px 抗锯齿余量
        if (bb[0] < box[0] - 2 or bb[1] < box[1] - 2
                or bb[0] + bb[2] > box[0] + box[2] + 2
                or bb[1] + bb[3] > box[1] + box[3] + 2):
            out_of_slot.append(f"{r['page']}/{r['slot']} 墨迹 {bb} 越出槽位 {box}")
    if out_of_slot:
        issues.append('R12 有元素越出槽位：\n' +
                      '\n'.join(f'       - {m}' for m in out_of_slot[:6]) +
                      '\n     → 槽位是硬约束，处理办法是减字数或调 grid.yaml，'
                      '不是让它溢出')

    # 同一页内槽位互不重叠——重叠就意味着文字会和图交错
    pages = {}
    for r in rows:
        pages.setdefault(r['page'], []).append((r['slot'], r['box']))
    overlaps = []
    for page, items in pages.items():
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                (n1, b1), (n2, b2) = items[i], items[j]
                if n1 == n2:
                    continue
                x = max(b1[0], b2[0]) < min(b1[0] + b1[2], b2[0] + b2[2])
                y = max(b1[1], b2[1]) < min(b1[1] + b1[3], b2[1] + b2[3])
                if x and y:
                    overlaps.append(f'{page}: {n1} 与 {n2} 槽位重叠')
    if overlaps:
        issues.append('R12 槽位重叠（文字会和图交错）：\n' +
                      '\n'.join(f'       - {m}' for m in sorted(set(overlaps))[:6]))

    # 槽位空置：某个页面缺了本该有内容的槽位，说明版面留了一块空白
    pages = {}
    for r in rows:
        pages.setdefault(r['page'], set()).add(r['slot'])
    empty = [p2 for p2, names in pages.items()
             if p2.startswith('wechat9_') and 'flow' not in names]
    if empty:
        warns.append(
            f'R12 {len(empty)} 格的 flow 槽位空着：{", ".join(sorted(empty))}'
            '\n     → 正文进了图内容器（牌子/气泡/白板）时下方会空一块。'
            '给这一节加 note 写一段展开，图内一句话结论 + 下方展开，两者不重复')

    ov = rep.get('overflow', [])
    if ov:
        warns.append(f'R12 {len(ov)} 处文字挤不进槽位，已缩字号或截断：\n' +
                     '\n'.join(f'       - {m}' for m in ov[:6]) +
                     '\n     → 没有溢出，但字被压小或截了。'
                     '要保原样就得减字数——槽位说了算，不是字数说了算')
    if not out_of_slot and not overlaps:
        oks.append(f'R12 {len(rows)} 个元素全部落在槽位内，槽位无重叠')


def _all_text(plan):
    """一节里所有会印出来的文字，按节归拢。"""
    out = []
    for i, sec in enumerate(plan.get('sections', []), 1):
        parts = [sec.get('heading', ''), sec.get('text', ''), sec.get('note', '')]
        parts += sec.get('points', []) or []
        for l in sec.get('laws', []):
            parts += [l.get('source', ''), l.get('text', '')]
        out.append((i, ' '.join(p2 for p2 in parts if p2), sec))
    for k in ('title', 'subtitle', 'cta'):
        if plan.get(k):
            out.append((0, plan[k], {}))
    return out


def check_legal_accuracy(plan):
    """R13 内容准确性——针对「条号对了但内容仍然错」的那些情况。

    R4/R10 管的是「这条法条存在吗、核实了吗」。这里管的是四类
    条号核实发现不了的错：
      · 引的法已经废止（旧法条号照样查得到，内容也对）
      · 规范用语走样（「可以」写成「必须」，规范强度就变了）
      · 结论绝对化、出现执业规范禁止的承诺
      · 案例没脱敏
    """
    cfg_p = os.path.join(ASSETS, 'legal-checks.yaml')
    if not os.path.exists(cfg_p):
        warns.append('R13 缺 assets/legal-checks.yaml，跳过内容准确性检查')
        return
    cfg = yaml.safe_load(open(cfg_p, encoding='utf-8'))
    blocks = _all_text(plan)
    joined = ' '.join(t for _i, t, _s in blocks)

    # ---- 已废止的法律：FAIL ----
    hits = []
    for r in cfg.get('repealed', []):
        for al in [r['name']] + r.get('aliases', []):
            if al in joined:
                hits.append(f"《{al}》已于 {r['since']} 废止，"
                            f"应引{r['replaced_by']}")
                break
    if hits:
        issues.append('R13 引用了已废止的法律：\n' +
                      '\n'.join(f'       - {h}' for h in hits) +
                      '\n     → 这类错核实条号发现不了：旧法的条号在任何数据库里'
                      '都查得到，条文内容也对，只是这部法已经不生效了')

    # ---- 条号易平移的法规：WARN ----
    for v in cfg.get('version_sensitive', []):
        if v['keyword'] in joined:
            warns.append(f"R13 引用了《{v['keyword']}》——{v['note']}")

    # ---- 执业规范禁止的表述：FAIL ----
    fb = cfg.get('forbidden', {})
    for group, label in (('outcome_promise', '诉讼结果承诺'),
                         ('peer_comparison', '同行比较')):
        found = [w for w in fb.get(group, []) if w in joined]
        if found:
            issues.append(f'R13 出现{label}：{"、".join(found)}'
                          f'\n     → 执业规范明确禁止，必须删掉')

    # ---- 绝对化断言：WARN ----
    ab = cfg.get('absolutes', {})
    found = [w for w in ab.get('words', []) if w in joined]
    if found:
        warns.append(f'R13 绝对化表述：{"、".join(found)}'
                     f'\n     → {ab.get("suggest", "")}')

    # ---- 规范用语强度：WARN ----
    for m in cfg.get('modality', []):
        orig = m.get('原文', '')
        law_text = ' '.join(l.get('text', '') for _i, _t, sec in blocks
                            for l in (sec.get('laws') or []))
        if orig and orig in law_text:
            bad = [w for w in m.get('误写', []) if w in joined]
            if bad:
                warns.append(
                    f'R13 规范用语可能走样：法条原文是「{orig}」，'
                    f'正文里出现了「{"、".join(bad)}」'
                    f'\n     → {m.get("说明", "")}')

    # ---- 脱敏：WARN ----
    an = cfg.get('anonymize', {})
    for key, label in (('amount', '精确金额'), ('company', '公司全称'),
                       ('case_no', '案号'), ('id', '身份证号或统一社会信用代码')):
        pat = an.get(f'{key}_pattern')
        if not pat:
            continue
        for i, t, _sec in blocks:
            m2 = re.search(pat, t)
            if m2:
                sev = issues if key == 'id' else warns
                where = f'第{i}节' if i else '标题/收尾'
                sev.append(f'R13 {where}出现{label}「{m2.group()[:24]}」'
                           f'\n     → {an.get(f"{key}_suggest", "必须脱敏")}')
                break

    # ---- 期限数字要有出处：WARN ----
    dp = cfg.get('deadline_pattern')
    if dp:
        for i, t, sec in blocks:
            if not i:
                continue
            m3 = re.search(dp, t)
            if not m3:
                continue
            laws = sec.get('laws') or []
            ok_law = any(l.get('verified') and m3.group(1) in (l.get('text') or '')
                         for l in laws)
            if not ok_law:
                warns.append(
                    f'R13 第{i}节出现法定期限「{m3.group()}」但没有已核实的法条支撑'
                    f'\n     → 期限写错读者会照着算时间，'
                    f'后果比条号写错更直接。要么补上带原文的法条，要么去掉这个数字')
                break

    if not any('R13' in m for m in issues + warns):
        oks.append('R13 内容准确性扫描通过（废止法/规范用语/绝对化/脱敏/期限）')


def check_image_mapping(plan):
    """R14 图片必须和内容相符——不只是「这张图能用在这一段」，
    还要「它不会把读者带向相反的理解」。

    两道硬约束（见 assets/image-mapping.yaml）：
      · 禁用清单：语义会误导的。例如 B11 摊手无解放在「例外」段，
        读者会理解成「例外意味着没办法」——语义反了
      · 情绪极性：段位管「讲什么」，极性管「什么表情」。
        「误区」段选到竖大拇指，语义直接反转

    这两条不看分数、不受轮换影响。选材器里已经拦了，这里是出图后复核——
    因为 asset 也可以手工指定，手工指定会绕过选材器。
    """
    mp_p = os.path.join(ASSETS, 'image-mapping.yaml')
    if not os.path.exists(mp_p):
        warns.append('R14 缺 assets/image-mapping.yaml，跳过图文相符检查')
        return
    mp = yaml.safe_load(open(mp_p, encoding='utf-8'))
    mani = yaml.safe_load(open(os.path.join(ASSETS, 'manifest.yaml')))
    A = {a['id']: a for a in mani['assets']}
    segs = mp.get('segments') or {}
    pol = mp.get('polarity') or {}

    bad, off_pool = [], []
    for i, sec in enumerate(plan.get('sections', []), 1):
        role, aid = sec.get('role'), sec.get('asset')
        if not role or aid not in A or role not in segs:
            continue
        seg = segs[role]
        avoid = seg.get('avoid') or {}
        if aid in avoid:
            bad.append(f"第{i}节（{seg.get('label', role)}）用了 {aid} "
                       f"{A[aid]['name']}：{avoid[aid].strip().splitlines()[0]}")
            continue
        allow = (pol.get('allow') or {}).get(role)
        if allow:
            emo = set(A[aid].get('emotion', []))
            p2 = ('negative' if emo & set(pol.get('negative', []))
                  else 'positive' if emo & set(pol.get('positive', []))
                  else 'neutral')
            if p2 not in allow:
                bad.append(f"第{i}节（{seg.get('label', role)}）用了 {aid} "
                           f"{A[aid]['name']}，情绪极性 {p2} 不在允许的 {allow} 里")
                continue
        if aid not in (seg.get('preferred') or []):
            off_pool.append(f"第{i}节 {aid} {A[aid]['name']} 不在首选池")

    if bad:
        issues.append('R14 图文不符：\n' +
                      '\n'.join(f'       - {b}' for b in bad) +
                      '\n     → 这类错不是不好看，是会把读者带向相反的理解。'
                      '换成该段首选池里的素材')
    if off_pool:
        warns.append('R14 有素材不在首选池（语义上可用但不是最贴的）：\n' +
                     '\n'.join(f'       - {o}' for o in off_pool[:5]) +
                     '\n     → 首选池不够用时会放宽，不一定是问题；'
                     '但如果读起来别扭，优先换回首选池')
    if not bad and not off_pool:
        oks.append('R14 图文相符，且全部落在首选池内')
    elif not bad:
        oks.append('R14 图文相符（无禁用、无极性冲突）')

    # 库存核对：E08 不做，manifest 里不该出现
    inv = mp.get('inventory') or {}
    if inv.get('total') and len(A) != inv['total']:
        warns.append(f"R14 库存不符：manifest {len(A)} 张，"
                     f"映射表声明 {inv['total']} 张")
    for nid in (inv.get('not_made') or {}):
        if nid in A:
            issues.append(f'R14 {nid} 声明为不做，但 manifest 里有它')


def main():
    if len(sys.argv) < 3:
        sys.exit('用法: python3 selfcheck.py plan.json outdir/')
    plan = json.load(open(sys.argv[1]))
    outdir = sys.argv[2]
    theme = yaml.safe_load(open(os.path.join(ASSETS, 'theme.yaml')))

    check_assets_exist(plan)
    check_wechat9(plan)
    check_text_length(plan)
    check_laws(plan)
    check_colors(outdir, theme)
    check_edges(outdir)
    check_fill(plan, outdir)
    check_consistency(plan, outdir)
    check_law_placement(plan)
    check_verification(plan)
    check_checkpoint(plan)
    check_grid(outdir)
    check_legal_accuracy(plan)
    check_image_mapping(plan)

    print('=' * 60)
    for o in oks:
        print(f'  ✓ {o}')
    for w in warns:
        print(f'  ⚠ {w}')
    for i in issues:
        print(f'  ✗ {i}')
    print('=' * 60)
    if issues:
        print('有 ✗ 项，修完再交付。')
        sys.exit(1)
    if warns:
        print('有 ⚠ 项，交付时要在回复里主动说明，不要吞掉。')
    else:
        print('自检通过。')


if __name__ == '__main__':
    main()
