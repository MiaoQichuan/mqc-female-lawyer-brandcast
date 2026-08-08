#!/usr/bin/env python3
"""
doctor.py — 装好之后先跑这个

一次 git clone 或解压只给你代码，不给你系统里的字体和 Python 包。
这个脚本报告什么齐了、什么缺了、缺的怎么装，跑完再动手就不会撞墙。

    python3 scripts/doctor.py
"""

import glob, importlib, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WIN = sys.platform.startswith('win')
MAC = sys.platform == 'darwin'
PLAT = 'Windows' if WIN else ('macOS' if MAC else 'Linux')

issues, warns, oks = [], [], []


def ok(m):
    oks.append(m)


def warn(m):
    warns.append(m)


def bad(m):
    issues.append(m)


# ---------------------------------------------------------------- Python 包

def check_packages():
    need = {
        'PIL': ('pillow', '出图，必需'),
        'yaml': ('pyyaml', '读 manifest 和 theme，必需'),
        'numpy': ('numpy', '自检里的像素测量，必需'),
        'scipy': ('scipy', '只有重测素材坐标时才用到，可选'),
    }
    miss = []
    for mod, (pkg, why) in need.items():
        try:
            importlib.import_module(mod)
            ok(f'{pkg} 已安装')
        except ImportError:
            (warn if '可选' in why else bad)(f'缺 {pkg} —— {why}')
            miss.append(pkg)
    if miss:
        flag = '' if WIN else ' --break-system-packages'
        print(f'\n  安装命令：\n    pip install {" ".join(miss)}{flag}\n')


# ---------------------------------------------------------------- 中文字体

def check_fonts():
    """按 compose.py 的同一套候选表检查，避免两边判断不一致。"""
    sys.path.insert(0, HERE)
    try:
        import compose
    except Exception as e:
        bad(f'compose.py 导入失败：{e}')
        return

    for serif, label in ((False, '黑体（正文）'), (True, '宋体（标题）')):
        f = compose._load_face(40, True, serif)
        if f:
            ok(f'{label} → {f.getname()[0]}')
        elif serif:
            warn(f'没有{label}，会退回黑体。标题的宋体质感会丢，但不影响出图')
        else:
            bad(f'没有{label}，出图会直接失败')

    if not compose._load_face(40, True, False):
        print('\n  中文字体安装：')
        if WIN:
            print('    下载思源黑体 / 思源宋体（Adobe 开源，OFL 协议），双击安装即可')
            print('    或确认 C:\\Windows\\Fonts 下有 msyh.ttc（微软雅黑）')
        elif MAC:
            print('    系统自带 PingFang / Songti，正常不会缺。若缺请检查字体册')
        else:
            print('    apt-get install fonts-noto-cjk fonts-noto-cjk-extra')
        print()


# ---------------------------------------------------------------- 素材完整性

def check_assets():
    try:
        import yaml
    except ImportError:
        warn('缺 pyyaml，跳过素材检查')
        return
    mp = os.path.join(ROOT, 'assets/manifest.yaml')
    if not os.path.exists(mp):
        bad('找不到 assets/manifest.yaml')
        return
    mani = yaml.safe_load(open(mp, encoding='utf-8'))
    ids = [a['id'] for a in mani['assets']]
    miss = [a['id'] for a in mani['assets']
            if not os.path.exists(os.path.join(ROOT, 'assets', a['file']))]
    if miss:
        bad(f'manifest 登记了但文件不在：{miss}')
    else:
        ok(f'素材 {len(ids)} 张齐全')

    on_disk = {os.path.basename(p)[:-4]
               for p in glob.glob(os.path.join(ROOT, 'assets/characters/*.png'))}
    orphan = sorted(on_disk - set(ids))
    if orphan:
        warn(f'有未登记的素材文件：{orphan}——跑测量脚本补进 manifest，或删掉')

    # 女版素材集
    mfp = os.path.join(ROOT, 'assets/manifest-f.yaml')
    if os.path.exists(mfp):
        mf = yaml.safe_load(open(mfp, encoding='utf-8'))
        fm = [a['id'] for a in mf['assets']]
        fmiss = [a['id'] for a in mf['assets']
                 if not os.path.exists(os.path.join(ROOT, 'assets', a['file']))]
        if fmiss:
            bad(f'女版索引登记了但文件不在：{fmiss}')
        else:
            ok(f'女版素材 {len(fm)} 张齐全')
        if set(fm) != set(ids):
            warn(f'女版与男版编号不一致：女缺 {sorted(set(ids)-set(fm))}、'
                 f'女多 {sorted(set(fm)-set(ids))}')
        lf = (yaml.safe_load(open(os.path.join(ROOT, 'assets/theme.yaml'),
                                  encoding='utf-8'))['brand'].get('logo_female'))
        if lf and os.path.exists(os.path.join(ROOT, 'assets', lf)):
            ok('女版 logo 在（末页头像会随形象切换）')
        else:
            bad('缺女版 logo——选女版时末页头像会还是男版')
    else:
        warn('没有 assets/manifest-f.yaml，女版形象不可用')

    if not os.path.exists(os.path.join(ROOT, 'assets/logo.png')):
        bad('缺 assets/logo.png——末页和封面的圆形头像用它')
    else:
        ok('logo.png 在')


# ---------------------------------------------------------------- 参考文档

def check_verify_registry():
    try:
        import yaml
    except ImportError:
        return
    rp = os.path.join(ROOT, 'assets/verify-sources.yaml')
    if not os.path.exists(rp):
        bad('缺 assets/verify-sources.yaml——法条核实的数据源注册表')
        return
    reg = yaml.safe_load(open(rp, encoding='utf-8'))
    n1 = sum(1 for s in reg['sources'] if s['tier'] == 1)
    n2 = sum(1 for s in reg['sources'] if s['tier'] == 2)
    withep = sum(1 for s in reg['sources'] if s.get('endpoints'))
    ok(f'数据源注册表：{len(reg["sources"])} 个源（官方 {n1}、商业库 {n2}），'
       f'{withep} 个有实测接入信息')
    # 有的源另外提供 CLI，那条路脚本能走，不经 LLM
    import shutil
    for s2 in reg['sources']:
        cli = (s2.get('cli') or {}).get('install', '')
        if not cli:
            continue
        cmd = cli.split()[-1].split('/')[-1].replace('@', '')
        exe = 'pkulaw-mcp' if 'pkulaw' in cli else cmd
        if shutil.which(exe):
            ok(f'{s2["name"]} CLI 已安装（脚本可直接调，零 token）')
        else:
            warn(f'{s2["name"]} CLI 未安装（可选）——装了脚本就能不经 LLM 校验引用：'
                 f'\n      {cli}')
    print('\n  法律 MCP 是可插拔的，Skill 不预装也不依赖任何一家。')
    print('  开工时由模型探测手上有哪些工具，探测不到就走联网检索官方库。')
    print('  新增或替换数据源改 assets/verify-sources.yaml，不用动代码。\n')


def check_docs():
    need = ['scope.md', 'citation-rules.md', 'eight-part.md',
            'layout-recipes.md', 'mapping.md', 'verification.md']
    miss = [f for f in need
            if not os.path.exists(os.path.join(ROOT, 'references', f))]
    if miss:
        bad(f'references 缺：{miss}')
    else:
        ok(f'参考文档 {len(need)} 份齐全')
    if not glob.glob(os.path.join(ROOT, 'examples/*.json')):
        warn('examples/ 是空的——回归测试没有输入可跑')
    else:
        ok('examples 有可运行示例')


# ---------------------------------------------------------------- 冒烟测试

def smoke():
    exs = sorted(glob.glob(os.path.join(ROOT, 'examples/*.json')))
    if not exs or issues:
        warn('跳过冒烟测试（有阻塞问题或没有示例）')
        return
    import subprocess, tempfile
    tmp = tempfile.mkdtemp()
    r = subprocess.run([sys.executable, os.path.join(HERE, 'compose.py'),
                        exs[0], '-o', tmp], capture_output=True, text=True)
    n = len(glob.glob(os.path.join(tmp, '*.png')))
    if r.returncode == 0 and n:
        ok(f'冒烟测试通过，用 {os.path.basename(exs[0])} 出了 {n} 张图')
    else:
        bad('冒烟测试失败：' + (r.stderr.strip().splitlines() or ['无输出'])[-1])


def main():
    print(f'环境自检 · {PLAT} · Python {sys.version.split()[0]}\n')
    check_packages()
    check_fonts()
    check_assets()
    check_verify_registry()
    check_docs()
    smoke()

    for m in oks:
        print(f'  ✓ {m}')
    for m in warns:
        print(f'  ⚠ {m}')
    for m in issues:
        print(f'  ✗ {m}')

    print()
    if issues:
        print(f'{len(issues)} 个问题会导致出图失败，按上面的安装提示处理完再用。')
        sys.exit(1)
    if warns:
        print('有可选项缺失，核心功能可用。')
    else:
        print('一切就绪。')


if __name__ == '__main__':
    main()
