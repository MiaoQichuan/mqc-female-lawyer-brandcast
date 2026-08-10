#!/usr/bin/env python3
"""
run_checks.py — 回归测试

改过 compose.py / pick.py / selfcheck.py 之后跑这个。退出码 0 全过、1 有失败。

    python3 tests/run_checks.py
    python3 tests/run_checks.py -v      # 打印每项细节

示例是唯一真相源，直接从 examples/ 加载，不另外维护 fixtures——
两份会走样，而走样的那份永远是没人看的那份。

这里断言的是**几何和结构**，不是"好不好看"。好不好看只有眼睛能判断，
所以跑完测试还是要 view 一眼成品。
"""

import glob, json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPTS = os.path.join(ROOT, 'scripts')
EXAMPLES = os.path.join(ROOT, 'examples')
sys.path.insert(0, SCRIPTS)

from PIL import Image                                          # noqa: E402
import numpy as np                                             # noqa: E402
import yaml                                                    # noqa: E402

VERBOSE = '-v' in sys.argv
RESULTS = []


def check(name, cond, detail=''):
    RESULTS.append((name, bool(cond), detail))
    if VERBOSE or not cond:
        mark = '✓' if cond else '✗'
        print(f'  {mark} {name}' + (f'  — {detail}' if detail else ''))


def run(script, *args):
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, script), *args],
                       capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


# ---------------------------------------------------------------- 素材与索引

def test_assets():
    mani = yaml.safe_load(open(os.path.join(ROOT, 'assets/manifest.yaml')))
    ids = [a['id'] for a in mani['assets']]
    check('manifest 无重复编号', len(ids) == len(set(ids)))
    missing = [a['id'] for a in mani['assets']
               if not os.path.exists(os.path.join(ROOT, 'assets', a['file']))]
    check('manifest 里每条都有对应图片', not missing, f'缺 {missing}' if missing else '')
    on_disk = {os.path.basename(p)[:-4]
               for p in glob.glob(os.path.join(ROOT, 'assets/characters/*.png'))}
    orphan = sorted(on_disk - set(ids))
    check('没有未登记的素材文件', not orphan, f'多出 {orphan}' if orphan else '')
    no_role = [a['id'] for a in mani['assets'] if not a.get('roles')]
    check('每条素材都标了八股段位', not no_role, f'缺 {no_role}' if no_role else '')
    zones = [a for a in mani['assets'] if 'text_zone' in a]
    bad = [a['id'] for a in zones
           if a['text_zone']['x'] + a['text_zone']['w'] > mani['canvas'][0]
           or a['text_zone']['y'] + a['text_zone']['h'] > mani['canvas'][1]]
    check('图内文字容器坐标都在画布内', not bad, f'越界 {bad}' if bad else '')


# ---------------------------------------------------------------- 主题一致性

def test_female_set():
    """女版素材集：编号对齐、坐标是实测值、logo 会切换、身份不错配。"""
    mm = yaml.safe_load(open(os.path.join(ROOT, 'assets/manifest.yaml')))
    mf_p = os.path.join(ROOT, 'assets/manifest-f.yaml')
    check('女版索引存在', os.path.exists(mf_p))
    if not os.path.exists(mf_p):
        return
    mf = yaml.safe_load(open(mf_p))
    M = {a['id']: a for a in mm['assets']}
    F = {a['id']: a for a in mf['assets']}

    check('女版 53 张', len(F) == 53, str(len(F)))
    check('编号与男版一一对应', set(F) == set(M),
          f'女缺{sorted(set(M)-set(F))} 女多{sorted(set(F)-set(M))}')
    check('女版也没有 E08', 'E08' not in F)

    miss = [i for i, a in F.items()
            if not os.path.exists(os.path.join(ROOT, 'assets', a['file']))]
    check('女版每条都有对应图片', not miss, str(miss))
    check('女版文件都指向 characters-f',
          all(a['file'].startswith('characters-f/') for a in F.values()))

    # ── 素材位深：挡住被有损压缩过的图入库
    #
    # 为什么要这条：v11.3 之前这 53 张是 8 位调色板图（mode P），整张只剩 64 色。
    # 头发是大面积深灰过渡，64 色不够铺，压缩靠抖动凑，抖出来的噪点就是头发上那些脏斑。
    # 文件名、尺寸、坐标、透明掩码全都对，212 项断言全过——因为当时没有一条在验位深。
    # 缩略图也看不出来，只有放大看头发才露馅。所以这条断言是唯一能挡住它的地方。
    #
    # 阈值怎么定：实测干净原图每张都是满 256 级灰阶，被压过的那批是 25–48 级，
    # 中间隔着一个数量级，卡 128 两边都不会误判。
    # 注意只管 characters-f —— assets/characters/ 那一位是**占位图**，
    # 层次数只有 4–9 级是故意的，由 test_opensource_ready 按低层次数反过来验它。
    palette, flat, noalpha = [], [], []
    for i, a in sorted(F.items()):
        fp = os.path.join(ROOT, 'assets', a['file'])
        if not os.path.exists(fp):
            continue
        im = Image.open(fp)
        if im.mode == 'P':
            palette.append(i)
        lv = len(np.unique(np.array(im.convert('L'))))
        if lv < 128:
            flat.append(f'{i}:{lv}级')
        if a.get('transparent') and 'A' not in im.convert('LA' if im.mode in
                                                          ('L', 'LA', 'P') else 'RGBA').mode:
            noalpha.append(i)
    check('女版素材不是调色板图（mode P 意味着被量化过）', not palette, str(palette[:5]))
    check('女版素材灰阶层次充足（<128 级说明被有损压缩过，头发会出脏斑）',
          not flat, str(flat[:5]))
    check('声明 transparent 的女版素材真有透明通道', not noalpha, str(noalpha[:5]))

    # logo-f 是 A01 的副本，当初一起被压脏了，所以单独也验一遍
    _th = yaml.safe_load(open(os.path.join(ROOT, 'assets/theme.yaml')))
    lgf = os.path.join(ROOT, 'assets', _th['brand'].get('logo_female', 'x'))
    if os.path.exists(lgf):
        lim = Image.open(lgf)
        check('女版 logo 也没被量化过',
              lim.mode != 'P' and
              len(np.unique(np.array(lim.convert('L')))) >= 128,
              f'{lim.mode} / {len(np.unique(np.array(lim.convert("L"))))}级')

    # 坐标必须是实测的，不能照抄男版——女版身形构图不同
    same = [i for i in F if F[i]['subject_bbox'] == M[i]['subject_bbox']]
    check('女版 subject_bbox 是实测值（与男版不同）',
          len(same) <= 2, f'{len(same)} 张与男版完全相同：{same[:3]}')
    zf = {i for i, a in F.items() if 'text_zone' in a}
    zm = {i for i, a in M.items() if 'text_zone' in a}
    check('女版容器集合与男版一致', zf == zm, f'女{sorted(zf)} 男{sorted(zm)}')
    zsame = [i for i in zf & zm
             if F[i]['text_zone']['w'] == M[i]['text_zone']['w']
             and F[i]['text_zone']['h'] == M[i]['text_zone']['h']]
    check('女版容器坐标也是实测的', not zsame, str(zsame))
    oob = [i for i, a in F.items() if 'text_zone' in a
           and (a['text_zone']['x'] + a['text_zone']['w'] > mf['canvas'][0]
                or a['text_zone']['y'] + a['text_zone']['h'] > mf['canvas'][1])]
    check('女版容器坐标不越界', not oob, str(oob))

    # 语义标签共用——同编号语义相同，映射机制才能对两版都成立
    diff = [i for i in F if F[i].get('roles') != M[i].get('roles')]
    check('两版段位标注一致（映射机制对两版都成立）', not diff, str(diff[:3]))

    # logo 必须按 character_set 切换
    th = yaml.safe_load(open(os.path.join(ROOT, 'assets/theme.yaml')))
    check('theme 声明了女版 logo', bool(th['brand'].get('logo_female')))
    check('女版 logo 文件存在',
          os.path.exists(os.path.join(ROOT, 'assets',
                                      th['brand'].get('logo_female', 'x'))))
    sys.path.insert(0, SCRIPTS)
    import compose as cmp
    old = cmp.T.character_set
    try:
        cmp.T.character_set = 'female'
        pf = cmp.logo_path()
        cmp.T.character_set = 'male'
        pm = cmp.logo_path()
        check('logo 随 character_set 切换', pf != pm,
              f'{os.path.basename(pf)} vs {os.path.basename(pm)}')
    finally:
        cmp.T.character_set = old

    # 选女版又不给署名 → 必须退到中性作者区，不能套用男版身份
    tmp = tempfile.mkdtemp()
    try:
        ex = os.path.join(EXAMPLES, 'wechat9-yin-yang-contract.json')
        ff = os.path.join(tmp, 'f.json')
        run('checkpoint.py', ex, '--record', '--style', 'female', '-o', ff)
        plan = json.load(open(ff))
        check('选女版未指定署名时记为 fallback',
              plan['checkpoint'].get('name_source') == 'fallback',
              str(plan['checkpoint'].get('name_source')))
        cmp.T.character_set = 'female'
        try:
            name, _r, _b, named = cmp.author_block(plan)
            check('女版无署名时作者区为中性版', named is False, name)
            check('女版无署名时不出男版姓名',
                  th['brand']['name'].strip() not in name, name)
        finally:
            cmp.T.character_set = old

        # 两版都要能出图且自检无 FAIL
        for cs in ('male', 'female'):
            p2 = json.load(open(ex))
            p2['character_set'] = cs
            p2['checkpoint'] = dict(p2['checkpoint'], style=cs)
            if cs == 'female':
                p2['footer'] = ''
                p2['checkpoint']['name_source'] = 'fallback'
            pf2 = os.path.join(tmp, f'{cs}.json')
            json.dump(p2, open(pf2, 'w'), ensure_ascii=False)
            od = os.path.join(tmp, cs)
            code, _o = run('compose.py', pf2, '-o', od)
            n = len(glob.glob(od + '/*.png'))
            check(f'{cs} 出图成功', code == 0 and n == 10, f'{n} 张')
            c2, out2 = run('selfcheck.py', pf2, od)
            check(f'{cs} 自检无 FAIL', c2 == 0,
                  [l for l in out2.splitlines() if '✗' in l][:1])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_theme():
    th = yaml.safe_load(open(os.path.join(ROOT, 'assets/theme.yaml')))
    b = th['brand']
    check('唯一强调色是 #991B1B', b['red'].upper() == '#991B1B', b['red'])
    check('没有蓝色 token', not any('blue' in k for k in b))
    # 灰阶层级必须逐级变浅
    lum = lambda h: sum(int(h.lstrip('#')[i:i + 2], 16) for i in (0, 2, 4))
    check('灰阶四级递进正确（ink < ink_soft < ink_line < sub 不成立则报）',
          lum(b['ink']) < lum(b['ink_soft']) < lum(b['ink_line']),
          f"{b['ink']} {b['ink_soft']} {b['ink_line']}")
    check('圆角遵循规范（卡片 rx=12、条形 rx=0）',
          th['radius']['card'] == 12 and th['radius'].get('bar', 0) == 0)
    check('网点默认关闭（规范要求纯平无纹理）', th['comic']['halftone'] is False)


# ---------------------------------------------------------------- 端到端出图

def test_render():
    for ex in sorted(glob.glob(os.path.join(EXAMPLES, '*.json'))):
        name = os.path.basename(ex)
        tmp = tempfile.mkdtemp()
        try:
            code, out = run('compose.py', ex, '-o', tmp)
            pngs = sorted(glob.glob(os.path.join(tmp, '*.png')))
            check(f'{name} 出图成功', code == 0 and pngs,
                  out.strip().splitlines()[-1] if code else f'{len(pngs)} 张')
            if not pngs:
                continue

            plan = json.load(open(ex))
            fmt = plan.get('format')

            # 未核实的法条必须在命令行提醒——图上不标，这是唯一的提示
            if any(l for s in plan['sections'] for l in s.get('laws', [])
                   if not l.get('verified')):
                check(f'{name} 未核实法条有命令行提醒', '未核实' in out)

            if fmt == 'wechat9':
                check(f'{name} 出 9 张 + 预览', len(pngs) == 10, f'{len(pngs)} 张')
                sizes = {Image.open(p).size for p in pngs if '预览' not in p}
                check(f'{name} 九格尺寸统一', len(sizes) == 1, str(sizes))
                _check_frames(name, tmp)
            if fmt == 'wechat':
                cov = os.path.join(tmp, 'wechat_cover.png')
                if os.path.exists(cov):
                    im = Image.open(cov)
                    r = im.width / im.height
                    check(f'{name} 头条封面 2.35:1', abs(r - 2.35) < 0.04, f'{r:.2f}')
                inline = [p for p in pngs if '/wechat_0' in p.replace('\\\\', '/')]
                too_tall = [os.path.basename(p) for p in inline
                            if Image.open(p).height > 1120]
                check(f'{name} 正文插图不超高度上限', not too_tall, str(too_tall))
                narrow = [os.path.basename(p) for p in inline
                          if Image.open(p).width < 900]
                check(f'{name} 正文插图宽度 ≥900', not narrow, str(narrow))

            code2, out2 = run('selfcheck.py', ex, tmp)
            check(f'{name} 自检无 FAIL', code2 == 0,
                  [l for l in out2.splitlines() if '✗' in l][:1])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


def _check_frames(name, outdir):
    """七个内容格的画框必须同尺寸同位置。

    读 layout.json 而不是数像素——像素法依赖分镜框边线存在，
    边线是个可关的视觉选项，判据不该依赖它。
    """
    lp = os.path.join(outdir, 'layout.json')
    if not os.path.exists(lp):
        check(f'{name} 有布局报告可核画框', False)
        return
    rows = json.load(open(lp)).get('slots', [])
    arts = [tuple(r['bbox']) for r in rows if r['slot'] == 'art' and r.get('bbox')]
    check(f'{name} 七格画框同位同尺寸',
          len(arts) >= 3 and len(set(arts)) == 1,
          f'{len(set(arts))} 种：{sorted(set(arts))[:2]}')


# ---------------------------------------------------------------- 八股结构

def test_eight_part():
    want = ['scene', 'conclusion', 'elements', 'basis',
            'myth', 'exception', 'action']
    sys.path.insert(0, SCRIPTS)
    import skeleton
    check('骨架的段位顺序与规范一致',
          [r for r, _n, _h in skeleton.EIGHT_PART] == want)
    check('法条固定在第 4 节', skeleton.LAW_SECTION == 4)

    ex = os.path.join(EXAMPLES, 'wechat9-yin-yang-contract.json')
    plan = json.load(open(ex))
    got = [s.get('role') for s in plan['sections']]
    check('九宫格示例遵循八股顺序', got == want, str(got))
    law_at = [i for i, s in enumerate(plan['sections']) if s.get('laws')]
    check('九宫格示例的法条在第 4 节（第 5 张图）', law_at == [3], str(law_at))


# ---------------------------------------------------------------- 选材器

def test_pick():
    ex = os.path.join(EXAMPLES, 'wechat9-yin-yang-contract.json')
    plan = json.load(open(ex))
    for s in plan['sections']:
        s['asset'] = 'auto'
    tmp = tempfile.mkdtemp()
    try:
        skel = os.path.join(tmp, 'p.json')
        json.dump(plan, open(skel, 'w'), ensure_ascii=False)
        hist = os.path.join(tmp, 'h.json')
        picks = []
        for _ in range(3):
            code, _out = run('pick.py', skel, '-o', os.path.join(tmp, 'f.json'),
                             '--history', hist)
            if code:
                break
            got = [s['asset'] for s in
                   json.load(open(os.path.join(tmp, 'f.json')))['sections']]
            picks.append(got)
            for s in plan['sections']:
                s['asset'] = 'auto'
            json.dump(plan, open(skel, 'w'), ensure_ascii=False)
        check('选材器跑通三期', len(picks) == 3)
        if len(picks) == 3:
            check('每期套内不重复',
                  all(len(set(p)) == len(p) for p in picks))
            # 跨期轮换：三期之间不该完全一样
            check('跨期有轮换，不是每次同一套',
                  not (picks[0] == picks[1] == picks[2]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- 文档一致性

def test_verification():
    reg = yaml.safe_load(open(os.path.join(ROOT, 'assets/verify-sources.yaml')))
    ids = [s['id'] for s in reg['sources']]
    check('数据源 id 无重复', len(ids) == len(set(ids)))
    bad_tier = [s['id'] for s in reg['sources'] if s['tier'] not in reg['tiers']]
    check('每个源的档位都在 tiers 里有定义', not bad_tier, str(bad_tier))
    ent = [s['id'] for s in reg['sources'] if s.get('kind') == 'entity']
    check('工商类数据源不得标为可核法条',
          all(not reg['tiers'][s['tier']]['can_verify_law']
              for s in reg['sources'] if s['id'] in ent))
    check('注册表登记了官方库（档位 1）',
          any(s['tier'] == 1 for s in reg['sources']))
    check('效力状态枚举包含已废止',
          '已废止' in reg['rules']['status_enum'])
    check('必填字段含效力状态', 'status' in reg['rules']['required_fields'])

    # R10 必须拦住「拿工商数据核法条」和「缺效力状态」
    ex = json.load(open(os.path.join(EXAMPLES, 'wechat9-yin-yang-contract.json')))
    tmp = tempfile.mkdtemp()
    try:
        for name, ck in (('qcc', {'via': 'qcc', 'tier': 3,
                                  'status': '现行有效', 'at': '2026-01-01'}),
                         ('nostatus', {'via': 'pkulaw', 'tier': 2,
                                       'at': '2026-01-01'})):
            p2 = json.loads(json.dumps(ex))
            p2['sections'][3]['laws'][0].update({'verified': True, 'checked': ck})
            pf = os.path.join(tmp, f'{name}.json')
            json.dump(p2, open(pf, 'w'), ensure_ascii=False)
            od = os.path.join(tmp, name)
            run('compose.py', pf, '-o', od)
            code, out = run('selfcheck.py', pf, od)
            check(f'R10 拦住 {name} 这种错误记录', code != 0 and 'R10' in out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_checkpoint():
    ex = os.path.join(EXAMPLES, 'wechat9-yin-yang-contract.json')
    sys.path.insert(0, SCRIPTS)
    import checkpoint as cpm
    check('形象只有男女两档', [k for k, _n, _d in cpm.STYLES] == ['male', 'female'])
    check('兜底话术不含个人身份',
          not any(w in cpm.FALLBACK['cta'] for w in ('缪', '律师', '博主')),
          cpm.FALLBACK['cta'].replace(chr(10), ' '))

    code, out = run('checkpoint.py', ex)
    check('问题生成成功', code == 0)
    for kw in ('署名', '形象', '收尾', '兜底'):
        check(f'问题里问到「{kw}」', kw in out)

    tmp = tempfile.mkdtemp()
    try:
        # 未确认必须 FAIL
        p2 = json.load(open(ex)); p2.pop('checkpoint', None)
        pf = os.path.join(tmp, 'no_cp.json')
        json.dump(p2, open(pf, 'w'), ensure_ascii=False)
        od = os.path.join(tmp, 'o')
        run('compose.py', pf, '-o', od)
        code, out = run('selfcheck.py', pf, od)
        check('R11 拦住未做强制交互的 plan', code != 0 and 'R11' in out)

        # 兜底路径可用且被标记
        sf = os.path.join(tmp, 'skip.json')
        code, _ = run('checkpoint.py', ex, '--skip', '-o', sf)
        check('兜底路径可用', code == 0 and os.path.exists(sf))
        if os.path.exists(sf):
            cp = json.load(open(sf))['checkpoint']
            check('兜底被记录为 fallback', cp.get('fallback') is True)

        # 兜底出的图里**不能出现具名律师信息**——那等于替人背书
        import compose as cmp
        th = yaml.safe_load(open(os.path.join(ROOT, 'assets/theme.yaml')))
        b = th['brand']
        fb_plan = json.load(open(sf)) if os.path.exists(sf) else None
        if fb_plan:
            name, role, bio, named = cmp.author_block(fb_plan)
            check('兜底作者区不是具名的', named is False)
            check('兜底不出真实姓名', b['name'].strip() not in name, name)
            check('兜底不出社会任职',
                  not any(t.strip()[:6] in (bio or '')
                          for t in b['bio'].split('/') if t.strip()))
            check('兜底作者区有内容（不是空白）', bool(name and bio))
        # 具名路径必须能正常出姓名
        named_plan = json.load(open(ex))
        named_plan['footer'] = b['name']
        named_plan['checkpoint'] = {'confirmed': True, 'fallback': False,
                                    'style': 'male', 'name_source': 'user'}
        n2, r2, _b2, ok2 = cmp.author_block(named_plan)
        check('确认署名后正常出姓名与头衔', ok2 and b['name'] in n2 and bool(r2))

        # 女版素材已装入，选女版应当正常出图（这条断言随素材到位而更新）
        ff = os.path.join(tmp, 'f.json')
        run('checkpoint.py', ex, '--record', '--style', 'female', '-o', ff)
        od_f = os.path.join(tmp, 'of')
        code, out = run('compose.py', ff, '-o', od_f)
        check('选女版能正常出图', code == 0 and glob.glob(od_f + '/*.png'),
              out.strip().splitlines()[-1] if code else '')
        # 但女版索引缺失时仍要明确报错，不能静默回退到男版
        import compose as _c
        real = os.path.join(ROOT, 'assets', 'manifest-f.yaml')
        bak = real + '.bak'
        os.rename(real, bak)
        try:
            code2, out2 = run('compose.py', ff, '-o', os.path.join(tmp, 'of2'))
            check('女版索引缺失时明确报错（不静默回退男版）',
                  code2 != 0 and 'manifest-f' in out2, out2.strip()[-60:])
        finally:
            os.rename(bak, real)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_font_stability():
    """字体输出稳定性。三个坑都是实际会导致宋黑混用或整批走样的。"""
    sys.path.insert(0, SCRIPTS)
    import compose as cmp
    from PIL import ImageDraw, Image as _I

    faces = {cmp.font(40, True, True).getname() for _ in range(5)}
    check('同一请求反复取字体结果稳定', len(faces) == 1, str(faces))

    # 缓存键必须含 serif，否则同字号的宋体黑体会互相顶掉 → 整批标题变黑体
    cmp._FONTS.clear()
    sans = cmp.font(40, True, False).getname()[0]
    serif = cmp.font(40, True, True).getname()[0]
    check('缓存键区分宋体与黑体', sans != serif, f'{sans} vs {serif}')

    # 字号必须取整，否则 40.4 和 40 会生成两个 face，同一行字出现两种字重
    check('浮点字号归一到整数',
          cmp.font(40.4, True, True).getname() == cmp.font(40, True, True).getname())

    # 缺字不能崩。生僻字、圈号、罕用汉字在法律文本里真会出现
    d = ImageDraw.Draw(_I.new('RGB', (10, 10)))
    try:
        d.textlength('①②㈠〇龘', font=cmp.font(30))
        check('生僻字不导致崩溃', True)
    except Exception as e:
        check('生僻字不导致崩溃', False, repr(e))

    # 宋体缺失时必须回退黑体而不是抛错——Windows 上可能没装思源宋体
    check('取字体的入口有回退路径', 'serif=False' in open(
        os.path.join(SCRIPTS, 'compose.py')).read())


def test_no_overflow():
    """所有内容必须在画布内。

    判据要区分两类贴边：**色块通铺到边、人物出血**是设计（用户明确要求过），
    **文字或细节被裁**是缺陷。用连通域面积区分——细节是小而局部的。
    """
    from scipy import ndimage
    tmp = tempfile.mkdtemp()
    try:
        pngs = []
        for ex in sorted(glob.glob(os.path.join(EXAMPLES, '*.json'))):
            od = os.path.join(tmp, os.path.basename(ex)[:-5])
            run('compose.py', ex, '-o', od)
            pngs += [p for p in sorted(glob.glob(od + '/*.png')) if '预览' not in p]
        check('有图可检', bool(pngs), f'{len(pngs)} 张')

        clipped = []
        for p in pngs:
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
                    continue                      # 色块/出血，属设计
                clipped.append(f'{os.path.basename(p)}@({sx.start},{sy.start})')
        check('没有文字或细节被画布裁切', not clipped, str(clipped[:4]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_diamond_alignment():
    """九宫格灰色菱形必须严丝合缝。

    验的是：把九格按**朋友圈真实缝宽**摆回去之后，浅灰菱形的斜边是否连续。
    缝隙里没有像素是物理必然，所以采样要排除缝隙行列——不排除的话
    偏差看起来会像错位，实际是缝把灰色吃掉了。
    """
    sys.path.insert(0, SCRIPTS)
    import compose as cmp
    S = cmp.T.layout['wechat9']['cell']
    G = cmp.gutter_px(S)
    check('缝宽已计入（不为 0）', G > 0, f'{G}px')

    W = S * 3 + G * 2
    c, r = W / 2, W * 0.52
    tint = np.array(cmp.T.TINT)
    tiles = cmp.ambient_tiles(S, {'art_layer': 'diamond'})
    check('氛围层切成九块', len(tiles) == 9)

    canvas = np.zeros((W, W), bool)
    for i, t in enumerate(tiles):
        e = np.array(t.convert('RGB')).astype(int)
        oy, ox = (i // 3) * (S + G), (i % 3) * (S + G)
        canvas[oy:oy + S, ox:ox + S] = np.abs(e - tint).sum(axis=2) < 30

    seam = np.zeros(W, bool)
    for a, b in [(S, S + G), (2 * S + G, 2 * S + 2 * G)]:
        seam[a:b] = True

    ok = bad = 0
    for y in range(W):
        if seam[y]:
            continue
        half = r - abs(y - c)
        if half <= 30:
            continue
        for want, side in ((c - half, 'L'), (c + half, 'R')):
            wi = int(round(want))
            if not (0 <= wi < W) or seam[wi]:
                continue
            ins, out = (wi + 3, wi - 3) if side == 'L' else (wi - 3, wi + 3)
            if not (0 <= ins < W and 0 <= out < W):
                continue
            if canvas[y, ins] and not canvas[y, out]:
                ok += 1
            else:
                bad += 1
    total = ok + bad
    rate = ok / total if total else 0
    check('菱形斜边跨缝连续（≥99.5%）', rate >= 0.995,
          f'{ok}/{total} = {rate*100:.2f}%，错位 {bad}（抗锯齿边界）')

    # 反向验证：把同一批切片按**无缝**坐标摆回去，斜边应当出现约等于缝宽的跳变。
    # 这一项存在的意义是证明上面那条检查真的能发现错位——
    # 一个永远通过的检查等于没有检查。
    plain = np.zeros((S * 3, S * 3), bool)
    for i, t in enumerate(tiles):
        e = np.array(t.convert('RGB')).astype(int)
        oy, ox = (i // 3) * S, (i % 3) * S
        plain[oy:oy + S, ox:ox + S] = np.abs(e - tint).sum(axis=2) < 30

    # 在第一条横向接缝上下各取一行，量左边界的落差
    def left_edge(mask, y):
        xs = np.where(mask[y])[0]
        return int(xs.min()) if len(xs) >= 5 else None

    above, below = left_edge(plain, S - 3), left_edge(plain, S + 3)
    if above is None or below is None:
        check('反向验证取到接缝两侧的边界', False, f'{above} / {below}')
    else:
        jump = abs(below - above)
        # 无缝重组时，接缝两侧的斜边会错开约一个缝宽（±抗锯齿几像素）
        check('无缝切片确实会错位（说明本项检查有效）',
              G * 0.6 <= jump <= G * 1.6,
              f'接缝两侧落差 {jump}px，缝宽 {G}px')


def test_grid():
    """版面栅格：槽位定义合法、元素落在槽位内、极端字数也不溢出。

    这是「所有位置定死」的验证。原来的排版按剩余空间动态分配，
    **永远存在溢出的可能**；槽位写死之后溢出从定义上就不可能——
    排不下就缩字号，缩到下限就截断，绝不侵占别的槽位。
    """
    g = yaml.safe_load(open(os.path.join(ROOT, 'assets/grid.yaml')))
    check('栅格文件有九宫格与小红书定义',
          'wechat9' in g and 'xhs' in g)
    check('声明了溢出处理策略（溢出不是选项）',
          bool(g.get('overflow_policy')) and bool(g.get('min_size')))

    # 九宫格内容格的三个槽位必须互不重叠，且都在画布内
    cell = g['wechat9']['cell']
    slots = g['wechat9']['content']
    names = list(slots)
    for n in names:
        x, y, w, h = slots[n]
        check(f'槽位 {n} 在画布内',
              x >= 0 and y >= 0 and x + w <= cell and y + h <= cell,
              str(slots[n]))
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a1, a2 = slots[names[i]], slots[names[j]]
            ox = max(a1[0], a2[0]) < min(a1[0] + a1[2], a2[0] + a2[2])
            oy = max(a1[1], a2[1]) < min(a1[1] + a1[3], a2[1] + a2[3])
            check(f'槽位 {names[i]} 与 {names[j]} 不重叠', not (ox and oy))

    tmp = tempfile.mkdtemp()
    try:
        ex = os.path.join(EXAMPLES, 'wechat9-yin-yang-contract.json')
        od = os.path.join(tmp, 'normal')
        run('compose.py', ex, '-o', od)
        lp = os.path.join(od, 'layout.json')
        check('出图产出布局报告', os.path.exists(lp))
        if os.path.exists(lp):
            rep = json.load(open(lp))
            rows = [r for r in rep['slots'] if r.get('bbox')]
            outs = [r for r in rows
                    if r['bbox'][0] < r['box'][0] - 2
                    or r['bbox'][1] < r['box'][1] - 2
                    or r['bbox'][0] + r['bbox'][2] > r['box'][0] + r['box'][2] + 2
                    or r['bbox'][1] + r['bbox'][3] > r['box'][1] + r['box'][3] + 2]
            check('所有元素落在槽位内', not outs,
                  str([f"{o['page']}/{o['slot']}" for o in outs[:3]]))
            # 七个内容格的画框必须完全同位同尺寸——这是槽位化的直接结果
            arts = [tuple(r['bbox']) for r in rows if r['slot'] == 'art']
            check('七格画框同位同尺寸', len(set(arts)) == 1,
                  f'{len(set(arts))} 种：{sorted(set(arts))[:2]}')

        # 图内叠字的节必须有 note，否则 flow 槽位空着、图下方一片空白
        ex_plan = json.load(open(ex))
        concl = [s2 for s2 in ex_plan['sections'] if s2.get('role') == 'conclusion']
        check('结论节写了 note（图内一句话 + 下方展开）',
              bool(concl and concl[0].get('note')))
        if os.path.exists(lp):
            rep = json.load(open(lp))
            pages = {}
            for r in rep['slots']:
                pages.setdefault(r['page'], set()).add(r['slot'])
            empty = [k for k, v in pages.items()
                     if k.startswith('wechat9_') and 'flow' not in v]
            check('没有 flow 槽位空着的内容格', not empty, str(empty))

        # 反例：去掉 note 应当被 selfcheck 报出空置
        p3 = json.load(open(ex))
        for s2 in p3['sections']:
            s2.pop('note', None)
        nf = os.path.join(tmp, 'nonote.json')
        json.dump(p3, open(nf, 'w'), ensure_ascii=False)
        od3 = os.path.join(tmp, 'nonote')
        run('compose.py', nf, '-o', od3)
        _c, out3 = run('selfcheck.py', nf, od3)
        check('去掉 note 会被报出槽位空置（说明检查有效）', '槽位空着' in out3)

        # 压力测试：灌 5 倍字数，仍不许有元素越出槽位
        p2 = json.load(open(ex))
        long = '这是一段刻意写得非常长的正文，用来测试槽位约束是否真的生效。' * 6
        p2['sections'][0]['text'] = long
        p2['sections'][0]['heading'] = '一个刻意写得很长的小标题用来测试标题槽位'
        p2['sections'][5]['text'] = long
        p2['sections'][2]['points'] = ['条目' * 12] * 7
        sf = os.path.join(tmp, 'stress.json')
        json.dump(p2, open(sf, 'w'), ensure_ascii=False)
        od2 = os.path.join(tmp, 'stress')
        run('compose.py', sf, '-o', od2)
        lp2 = os.path.join(od2, 'layout.json')
        check('压力测试出图成功', os.path.exists(lp2))
        if os.path.exists(lp2):
            rep2 = json.load(open(lp2))
            rows2 = [r for r in rep2['slots'] if r.get('bbox')]
            outs2 = [r for r in rows2
                     if r['bbox'][1] + r['bbox'][3] > r['box'][1] + r['box'][3] + 2]
            check('5 倍字数下仍无元素越出槽位', not outs2,
                  str([f"{o['page']}/{o['slot']}" for o in outs2[:3]]))
            check('压力测试触发了缩字号/截断报警（说明约束真的在生效）',
                  bool(rep2.get('overflow')), f"{len(rep2.get('overflow', []))} 条")
            # 字数暴增但画框位置不能变——画框有自己那块地
            arts2 = [tuple(r['bbox']) for r in rows2 if r['slot'] == 'art']
            check('字数暴增后画框位置不变', len(set(arts2)) == 1)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_legal_accuracy():
    """R13 必须抓住「条号对了但内容仍然错」的那几类。

    这组反例每一条的条号都是真的、都能查到，所以 R4/R10 一个都拦不住。
    这就是 R13 存在的理由。
    """
    cfg = yaml.safe_load(open(os.path.join(ROOT, 'assets/legal-checks.yaml')))
    names = [r['name'] for r in cfg['repealed']]
    check('已废止清单含民法典取代的九部法', len(cfg['repealed']) == 9, str(len(names)))
    for must in ('合同法', '物权法', '侵权责任法'):
        check(f'已废止清单含《{must}》',
              any(must in r['name'] or must in r.get('aliases', [])
                  for r in cfg['repealed']))
    check('禁止表述含胜诉率与同行比较',
          '胜诉率' in cfg['forbidden']['outcome_promise']
          and any('最专业' in w for w in cfg['forbidden']['peer_comparison']))
    check('有脱敏模式（金额/公司/案号/证件号）',
          sum(1 for k in cfg['anonymize'] if k.endswith('_pattern')) >= 4)

    tmp = tempfile.mkdtemp()
    try:
        ex = os.path.join(EXAMPLES, 'wechat9-yin-yang-contract.json')
        base = json.load(open(ex))
        # 每个反例的条号都是真的，能查到——所以只有 R13 拦得住
        cases = [
            ('引已废止的法', {1: {'note': '根据《合同法》第五十二条，该合同无效。'}},
             '已废止'),
            ('诉讼结果承诺', {4: {'text': '这类案子我们的胜诉率很高，可以保证追回。'}},
             '诉讼结果承诺'),
            ('案例未脱敏', {4: {'text': '南通建工集团有限公司案追回 12873400 元。'}},
             '精确金额'),
            ('绝对化断言', {1: {'note': '这种情况一律无效，任何情况下都不例外。'}},
             '绝对化'),
        ]
        for label, patch, expect in cases:
            p2 = json.loads(json.dumps(base))
            for idx, fields in patch.items():
                p2['sections'][idx].update(fields)
            pf = os.path.join(tmp, f'{expect}.json')
            json.dump(p2, open(pf, 'w'), ensure_ascii=False)
            od = os.path.join(tmp, expect)
            run('compose.py', pf, '-o', od)
            _c, out = run('selfcheck.py', pf, od)
            check(f'R13 抓住「{label}」', expect in out and 'R13' in out)

        # 干净的示例不该被误报
        od0 = os.path.join(tmp, 'clean')
        run('compose.py', ex, '-o', od0)
        _c, out0 = run('selfcheck.py', ex, od0)
        check('干净内容不被 R13 误报为 FAIL',
              '✗ R13' not in out0,
              [l for l in out0.splitlines() if '✗ R13' in l][:1])

        # 核实清单必须包含「依据与结论对照」环节
        _c, outv = run('verify_report.py', ex)
        check('核实清单含依据与结论对照', '依据与结论对照' in outv)
        check('对照环节要求逐条回答', '是 / 否 / 需补充依据' in outv)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_image_mapping():
    """图文相符：禁用清单与情绪极性是硬约束，且连跑多期不会跌出安全池。"""
    mp = yaml.safe_load(open(os.path.join(ROOT, 'assets/image-mapping.yaml')))
    mani = yaml.safe_load(open(os.path.join(ROOT, 'assets/manifest.yaml')))
    A = {a['id']: a for a in mani['assets']}

    check('库存声明与实际一致',
          mp['inventory']['total'] == len(A), f"{mp['inventory']['total']} vs {len(A)}")
    check('E08 声明为不做且确实不在库里',
          'E08' in mp['inventory']['not_made'] and 'E08' not in A)

    segs = mp['segments']
    want = ['scene', 'conclusion', 'elements', 'basis', 'myth', 'exception', 'action']
    check('七段都有映射定义', all(r in segs for r in want))
    for r in want:
        pre = segs[r].get('preferred') or []
        check(f'{r} 首选池非空且都在库里',
              pre and all(i in A for i in pre), str([i for i in pre if i not in A]))
        # 首选池自己不能踩禁用清单
        av = set(segs[r].get('avoid') or {})
        check(f'{r} 首选池与禁用清单无交集', not (set(pre) & av), str(set(pre) & av))
        # 首选池必须都在 manifest 的 roles 里
        wrong = [i for i in pre if r not in A[i].get('roles', [])]
        check(f'{r} 首选池的素材都标了该段位', not wrong, str(wrong))

    # 首选池必须是「加成」而非「白名单」：池外过了硬约束的素材也要能进候选。
    # 当白名单用会让素材库一半永远闲置。
    pk = open(os.path.join(SCRIPTS, 'pick.py')).read()
    check('pick.py 注明首选池是加成不是白名单',
          '不是白名单' in pk or '加成，不是白名单' in pk)
    check('pick.py 有冷门素材加成（长期使用面均衡）', 'W_UNDERUSED' in pk)
    for r in want:
        pre = set(segs[r].get('preferred') or [])
        allowed = {i for i, a in A.items() if r in a.get('roles', [])}
        av = set(segs[r].get('avoid') or {})
        # 过了硬约束的素材里，首选池不该只覆盖一小半
        okset = allowed - av
        if len(okset) >= 4:
            check(f'{r} 首选池覆盖率 ≥60%（池太窄会让池外闲置）',
                  len(pre & okset) / len(okset) >= 0.60,
                  f'{len(pre & okset)}/{len(okset)}')

    # 关键回归：B11 不许出现在 exception 段——这是实测踩过的坑
    check('B11 已被 exception 段硬禁用',
          'B11' in (segs['exception'].get('avoid') or {}))

    tmp = tempfile.mkdtemp()
    try:
        base = json.load(open(os.path.join(EXAMPLES,
                                           'wechat9-yin-yang-contract.json')))
        hist = os.path.join(tmp, 'h.json')
        picks = []
        for k in range(5):
            p2 = json.loads(json.dumps(base))
            for s2 in p2['sections']:
                s2['asset'] = 'auto'
            pf = os.path.join(tmp, f'p{k}.json')
            json.dump(p2, open(pf, 'w'), ensure_ascii=False)
            code, _o = run('pick.py', pf, '-o', pf, '--history', hist)
            if code:
                break
            picks.append({s2['role']: s2['asset']
                          for s2 in json.load(open(pf))['sections']
                          if s2.get('role')})
        check('连跑五期都成功', len(picks) == 5, f'{len(picks)} 期')
        # 五期里每一次的每一段都不许踩禁用清单
        viol = [(k + 1, r, a) for k, p3 in enumerate(picks) for r, a in p3.items()
                if a in (segs.get(r, {}).get('avoid') or {})]
        check('连跑五期无一次踩禁用清单', not viol, str(viol[:3]))
        # 而且不许跌出首选池
        off = [(k + 1, r, a) for k, p3 in enumerate(picks) for r, a in p3.items()
               if a not in (segs.get(r, {}).get('preferred') or [])]
        check('连跑五期都留在首选池内', not off, str(off[:3]))
        # 仍然要有轮换——五期不能全一样
        check('五期之间仍有轮换', len({tuple(sorted(p3.items())) for p3 in picks}) > 1)

        # 使用面分布：素材库的价值在于都用得到。
        # 早期版本把首选池当白名单，53 张只有 27 张会被选中——池外永久排除。
        # 这一组断言就是防止那种退化再发生。
        hist2 = os.path.join(tmp, 'dist.json')
        tally = {}
        for k in range(12):
            p4 = json.loads(json.dumps(base))
            for s3 in p4['sections']:
                s3['asset'] = 'auto'
            pf4 = os.path.join(tmp, f'd{k}.json')
            json.dump(p4, open(pf4, 'w'), ensure_ascii=False)
            code4, _o4 = run('pick.py', pf4, '-o', pf4, '--history', hist2)
            if code4:
                break
            for s3 in json.load(open(pf4))['sections']:
                if s3.get('role'):
                    tally[s3['asset']] = tally.get(s3['asset'], 0) + 1
        total = sum(tally.values())
        check('12 期选材跑通', total > 0, f'{total} 次')
        if total:
            # 先算清「结构上不可能出场」的：所有可用段位都被禁用的素材。
            # 它们不该算进覆盖率——那是语义约束的必然结果，不是分配不均。
            impossible = set()
            for i, a in A.items():
                r8 = [r for r in a.get('roles', []) if r in want]
                if not r8 or all(i in (segs[r].get('avoid') or {}) for r in r8):
                    impossible.add(i)
            reachable = set(A) - impossible
            check('结构上不可能出场的素材很少（≤5 张）',
                  len(impossible) <= 5, f'{len(impossible)} 张：{sorted(impossible)}')

            cov = len(set(tally) & reachable) / len(reachable)
            # 12 期 = 84 次选材、53 张素材，样本量本身不够覆盖全库
            #（理论最少 8 期才可能，实测三轮波动在 40–47 张）。
            # 所以阈值按可达素材算，留出波动余量；真正防退化靠下面的垄断检查。
            check('可达素材覆盖率 ≥75%（防止一批素材永远轮不上）',
                  cov >= 0.75, f'{len(set(tally) & reachable)}/{len(reachable)} = {cov*100:.0f}%')
            top = max(tally.values())
            check('无单张垄断（最高频占比 ≤12%）',
                  top / total <= 0.12, f'{top}/{total} = {top/total*100:.0f}%')
            # 分布的形状比覆盖数更能说明问题：高频尾巴不能太重
            hot = [i for i, c in tally.items() if c / total > 0.08]
            check('高频素材不超过 2 张（避免几张挑大梁）',
                  len(hot) <= 2, f'{hot}')

    # 反例：手工把误区段指定成正面情绪的图，R14 必须 FAIL
        bad = json.loads(json.dumps(picks and base or base))
        for s2 in bad['sections']:
            if s2.get('role') == 'myth':
                s2['asset'] = 'B07'
            if s2.get('role') == 'exception':
                s2['asset'] = 'B11'
        bf = os.path.join(tmp, 'bad.json')
        json.dump(bad, open(bf, 'w'), ensure_ascii=False)
        od = os.path.join(tmp, 'bad')
        run('compose.py', bf, '-o', od)
        _c, out = run('selfcheck.py', bf, od)
        check('R14 拦住误区段用正面情绪图', '极性' in out and 'R14' in out)
        check('R14 拦住例外段用 B11', 'B11' in out and '语义反了' in out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_opensource_ready():
    """开源必备项。缺任何一条，别人克隆下来会卡住。"""
    for f in ('LICENSE', 'README.md', 'CHANGELOG.md', '.gitignore'):
        check(f'{f} 存在', os.path.exists(os.path.join(ROOT, f)))
    lic = open(os.path.join(ROOT, 'LICENSE')).read()
    check('LICENSE 单独声明了素材不在 MIT 范围内',
          'characters' in lic and ('保留所有权利' in lic or 'rights reserved' in lic))
    gi = open(os.path.join(ROOT, '.gitignore')).read()
    # 素材目录不能被路径屏蔽——占位图和真实素材同名，屏蔽会把占位图一起挡掉，
    # 别人克隆下来 manifest 指向不存在的文件。防误提交靠下面的内容检查。
    for bad_pat in ('assets/characters/*.png', 'assets/characters-f/*.png',
                    'assets/logo.png', 'assets/logo-f.png'):
        check(f'.gitignore 没有屏蔽素材（{bad_pat}）',
              not any(l.strip() == bad_pat for l in gi.splitlines()))
    check('.gitignore 说明了为什么不屏蔽素材', '按内容判断' in gi)
    check('.gitignore 挡住出图产物与选材历史',
          'out/' in gi and '.mqc-usage.json' in gi)

    rd = open(os.path.join(ROOT, 'README.md')).read()
    check('README 说明了素材是占位图',
          '占位' in rd and 'build-your-own-character-set' in rd)
    check('README 有免责说明（不替用户保证内容正确）',
          '免责' in rd or '不替你保证' in rd)
    # 作者名片与署名规范
    check('AUTHOR.md 存在', os.path.exists(os.path.join(ROOT, 'AUTHOR.md')))
    if os.path.exists(os.path.join(ROOT, 'AUTHOR.md')):
        au = open(os.path.join(ROOT, 'AUTHOR.md')).read()
        check('AUTHOR.md 是本项目的名片（不是诉讼可视化）',
              'mqc-female-lawyer-brandcast' in au
              and 'litigation-visual-redraw' not in au.split('## 同系列')[0])
        check('AUTHOR.md 有作者与方法论两节', '## 作者' in au and '## 方法论' in au)
        check('AUTHOR.md 有联系方式', '## 联系' in au)
    rd3 = open(os.path.join(ROOT, 'README.md')).read()
    check('README 链接了 AUTHOR.md', 'AUTHOR.md' in rd3)
    check('README 区分了「项目作者」与「成品署名」',
          '谁做了这个项目' in rd3 and '成品图上署谁的名' in rd3)

    # 署名写法统一：M 小写，英文名写全，不用 MQC 缩写
    bad_case = []
    for root_, _dirs, files in os.walk(ROOT):
        if '__pycache__' in root_ or '/.git' in root_:
            continue
        for f in files:
            if not f.endswith(('.md', '.yaml', '.py')):
                continue
            fp = os.path.join(root_, f)
            try:
                txt = open(fp, encoding='utf-8').read()
            except Exception:
                continue
            rel = os.path.relpath(fp, ROOT)
            if rel in ('tests/run_checks.py', 'CHANGELOG.md'):
                # 本文件里那三个字母是检查用的字面量；
                # CHANGELOG 要描述「从旧写法改成新写法」，不得不引用旧写法。
                # 这两处例外是有意的——检查的目标是**当前生效的署名**，不是历史记录。
                continue
            # AUTHOR.md 里的 "MIAO QICHUAN" 是姓名全大写排版，属正常
            if 'MQC' in txt.replace('MIAO QICHUAN', ''):
                bad_case.append(rel)
    check('全仓没有大写 MQC（前缀一律小写 mqc）', not bad_case, str(bad_case))
    lic3 = open(os.path.join(ROOT, 'LICENSE')).read()
    check('LICENSE 署名用 Miao Qichuan 全名', 'Miao Qichuan' in lic3)

    # GitHub 开源资料：图与设置清单
    for f in ('docs/hero.png', 'docs/gallery-characters.png',
              'docs/social-preview.png', 'docs/GITHUB.md'):
        check(f'{f} 存在', os.path.exists(os.path.join(ROOT, f)))
    from PIL import Image as _IM
    sp = os.path.join(ROOT, 'docs/social-preview.png')
    if os.path.exists(sp):
        check('social preview 是 GitHub 要求的 1280×640',
              _IM.open(sp).size == (1280, 640), str(_IM.open(sp).size))
    rd2 = open(os.path.join(ROOT, 'README.md')).read()
    check('README 引用了效果图与形象展示',
          'docs/hero.png' in rd2 and 'docs/gallery-characters.png' in rd2)
    check('README 有徽章与关键词', 'img.shields.io' in rd2 and '关键词' in rd2)
    check('README 有输出形态表', 'wechat9' in rd2 and 'longpic' in rd2)
    gh = open(os.path.join(ROOT, 'docs/GITHUB.md')).read()
    check('GITHUB.md 有仓库简介与 topics', 'Description' in gh and 'Topics' in gh)
    # 三张图必须能重新生成——派生物不能手工改
    for sc in ('make_gallery.py', 'make_hero.py', 'make_social.py'):
        check(f'{sc} 在仓库里（图可重新生成）',
              os.path.exists(os.path.join(SCRIPTS, sc)))

    check('素材制作指南存在',
          os.path.exists(os.path.join(ROOT, 'references',
                                      'build-your-own-character-set.md')))
    guide = open(os.path.join(ROOT, 'references',
                              'build-your-own-character-set.md')).read()
    check('指南强调坐标必须重测', '重测' in guide or '不能沿用' in guide)
    check('指南强调每张都用同一参考图', '同一张参考图' in guide)

    # 公开版不该带真实个人身份。
    # 但同一套代码也用于本地私有版（真实素材 + 真实署名），所以这条按仓库状态判断：
    # 只有素材是占位图时才要求身份也是占位值——两者必须同时中性，
    # 出现「占位素材 + 真实署名」或「真实素材 + 占位署名」都是配置错位。
    th = yaml.safe_load(open(os.path.join(ROOT, 'assets/theme.yaml')))
    b = th['brand']
    ph_marker = os.path.join(ROOT, 'assets', 'characters', 'A01.png')
    is_placeholder = (os.path.exists(ph_marker)
                      and os.path.getsize(ph_marker) < 30 * 1024)
    neutral = all(any(w in b[k] for w in ('你的', '社会任职一'))
                  for k in ('name', 'role', 'bio'))
    if is_placeholder:
        check('占位素材版的身份也是占位值（公开版不带真实身份）', neutral,
              f"{b['name']} / {b['role'][:16]}")
    else:
        check('真实素材版配了真实身份（私有版）', not neutral, b['name'])

    # 占位素材要能跑通，否则克隆下来测试全红
    mm = yaml.safe_load(open(os.path.join(ROOT, 'assets/manifest.yaml')))
    miss = [a['id'] for a in mm['assets']
            if not os.path.exists(os.path.join(ROOT, 'assets', a['file']))]
    check('每条素材都有文件（占位也算）', not miss, str(miss))


def test_docs():
    skill = open(os.path.join(ROOT, 'SKILL.md')).read()
    desc = skill.split('description:', 1)[1].split('\n')[0] if 'description:' in skill else ''
    check('触发描述里没有「公众号长图」这种过时说法', '公众号长图' not in desc)
    check('触发描述提到公众号走 wechat', 'wechat' in desc)
    for f in ['scope.md', 'citation-rules.md', 'eight-part.md',
              'layout-recipes.md', 'mapping.md', 'verification.md']:
        check(f'references/{f} 存在',
              os.path.exists(os.path.join(ROOT, 'references', f)))
    # 图上不再标待核实，文档不能还这么写
    bad = []
    for f in glob.glob(os.path.join(ROOT, 'references/*.md')) + \
            [os.path.join(ROOT, 'SKILL.md')]:
        t = open(f).read()
        for line in t.splitlines():
            if '待核实' in line and not any(k in line for k in ('不打', '不标', '不做')):
                bad.append(os.path.basename(f))
                break
    check('文档没有「图上打待核实」的过时说法', not bad, str(set(bad)))


def main():
    print('回归测试\n')
    for fn in (test_assets, test_female_set, test_theme, test_eight_part,
               test_verification, test_legal_accuracy, test_image_mapping,
               test_checkpoint, test_pick,
               test_font_stability, test_no_overflow, test_grid,
               test_diamond_alignment, test_render,
               test_opensource_ready, test_docs):
        print(f'[{fn.__name__}]')
        try:
            fn()
        except Exception as e:
            check(f'{fn.__name__} 本身抛异常', False, repr(e))
        if not VERBOSE:
            print()

    passed = sum(1 for _n, ok, _d in RESULTS if ok)
    failed = [n for n, ok, _d in RESULTS if not ok]
    print(f'\n{passed}/{len(RESULTS)} 通过')
    if failed:
        print('失败项:')
        for n in failed:
            print(f'  - {n}')
        sys.exit(1)
    print('全部通过。注意：这里只验证几何和结构，好不好看还得自己 view 一眼。')


if __name__ == '__main__':
    main()
