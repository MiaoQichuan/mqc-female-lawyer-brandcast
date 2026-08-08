#!/usr/bin/env python3
"""
checkpoint.py — 出图前的强制交互，问题由脚本生成

用法:
    python3 scripts/checkpoint.py plan.json            # 打印问题，原样给用户看
    python3 scripts/checkpoint.py plan.json --record \\
        --name "缪奇川" --title "律师 / 法律 AI 博主 / 畅销书作者" \\
        --closing "转发给需要的朋友" --style male
    python3 scripts/checkpoint.py plan.json --skip      # 用户不想填，走兜底

为什么是脚本而不是一段"请你去问用户"的指引
------------------------------------------------
这个 Skill 的原则是：模型供语义，脚本供一切必须每次一样的东西。
交互问题原先是个例外——SKILL.md 只是**请**模型去问三件事，
于是匆忙的模型会漏掉一条、把选项改个说法、或者自己多问一条。
末页的署名和风格是会直接印在成品上的，问错了整套图都得重出。

所以问题从 plan 里生成：措辞每次一样，选项固定编号，用户回一个数字就行。

兜底
----
用户不回答、或者明确说"随便"，不能卡住流程。`--skip` 写入一段中性的通用收尾，
不冒用他的身份、不替他做承诺。默认风格取 theme.yaml 的 character_set。
"""

import argparse, json, os, sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

STYLES = [
    ('male',   '男版', '53 张素材'),
    ('female', '女版', '53 张素材，编号与男版一一对应'),
]

# 兜底话术。刻意写得平稳：不冒用身份、不替他做承诺、不写社会任职。
#
# 注意：作者区（姓名 / 头衔 / 社会任职）的兜底不在这里，在 theme.yaml 的
# brand.fallback_* 里，由 compose.py 的 author_block() 统一取。
# **兜底时绝不能退回默认的具名信息**——把没经用户确认的内容挂到一个具名律师
# 加四项社会任职上，那是替人背书。
FALLBACK = {
    'cta': '以上内容供参考。\n具体个案情况不同，建议结合实际咨询专业意见。',
    'cta_label': '小结',
}


def load_theme():
    p = os.path.join(ROOT, 'assets', 'theme.yaml')
    return yaml.safe_load(open(p, encoding='utf-8')) if os.path.exists(p) else {}


def ask(plan, theme):
    brand = theme.get('brand', {})
    n_sec = len(plan.get('sections', []))
    fmt = plan.get('format', 'wechat9')
    where = {'wechat9': '第 9 张图（末页）', 'xhs': '最后一页',
             'wechat': '正文末尾', 'longpic': '长图尾部',
             'square': '最后一张'}.get(fmt, '最后一页')

    out = []
    out.append('=' * 64)
    out.append('出图前确认（三件事，回一次就行）')
    out.append(f'这些内容会印在 {where}。填错了整套图要重出，所以先问清楚。')
    out.append('=' * 64)

    out.append('\n① 署名怎么写')
    out.append(f'   现在 theme.yaml 里存的是：')
    out.append(f'     姓名   {brand.get("name", "(空)")}')
    out.append(f'     头衔   {brand.get("role", "(空)")}')
    out.append('   直接用这个就回「用默认」；要改就把姓名和头衔写给我。')

    out.append('\n② 用哪套形象')
    out.append('   ⚠ 选女版时署名要一起确认——默认署名是男版作者的，')
    out.append('     女版形象配男版署名会对不上。不确认就走兜底的中性作者区。')
    for i, (_k, name, note) in enumerate(STYLES, 1):
        out.append(f'   {i}. {name}    {note}')
    cur = theme.get('character_set', 'male')
    cur_name = dict((k, n) for k, n, _ in STYLES).get(cur, cur)
    out.append(f'   回编号。当前默认是 {cur_name}。')

    out.append(f'\n③ 收尾话术（这套图共 {n_sec} 节）')
    out.append('   最后一屏要说的一句话。比如「转发给需要的朋友」、')
    out.append('   「有具体问题欢迎留言」，或者你自己的说法。')
    out.append('   不想写就回「兜底」，我会用一段中性的通用收尾——')
    out.append('   不冒用你的身份、不替你做任何承诺。')

    out.append('\n' + '=' * 64)
    out.append('三条都回答完再出图。用户没回答就不要往下走，')
    out.append('除非他明确说跳过——那时候跑 --skip。')
    out.append('=' * 64)
    return '\n'.join(out)


def record(plan, args, theme):
    brand = theme.get('brand', {})
    cp = plan.setdefault('checkpoint', {})

    if args.skip:
        plan.update(FALLBACK)
        plan['footer'] = ''            # 不填署名，作者区走 fallback_* 的中性版
        cp.update(confirmed=False, fallback=True, name_source='fallback',
                  style=args.style or theme.get('character_set', 'male'))
        return ('已按兜底处理：\n'
                '  收尾   中性通用话术\n'
                '  作者区 「内容说明 / 法律科普 · 仅供参考 / 三条免责说明」\n'
                '         **不出姓名、不出头衔、不出社会任职**')

    msgs = []
    if args.name:
        plan['footer'] = args.name
        cp['name_source'] = 'user'
        msgs.append(f'署名 → {args.name}')
    else:
        plan['footer'] = brand.get('name', '')
        cp['name_source'] = 'default'
    if args.title:
        cp['title_override'] = args.title
        msgs.append(f'头衔 → {args.title}（写入 checkpoint，出图时覆盖 brand.role）')
    if args.closing:
        plan['cta'] = args.closing
        cp['closing_source'] = 'user'
        msgs.append(f'收尾 → {args.closing}')
    else:
        plan['cta'] = FALLBACK['cta']
        cp['closing_source'] = 'fallback'
        msgs.append('收尾 → 未提供，用中性通用话术')

    style = args.style or theme.get('character_set', 'male')
    if style not in [k for k, _n, _d in STYLES]:
        sys.exit(f'风格只能是 {[k for k, _n, _d in STYLES]}，收到 {style}')
    cp['style'] = style
    # 选了女版却没给署名 → 退到中性作者区。默认署名属于男版作者，
    # 套在女版形象上是身份错配，比留空更糟。
    if style == 'female' and not args.name:
        plan['footer'] = ''
        cp['name_source'] = 'fallback'
        msgs.append('形象为女版但未指定署名 → 作者区走中性版（不出具名信息）')
    plan['character_set'] = style
    msgs.append(f'形象 → {dict((k, n) for k, n, _ in STYLES)[style]}')

    cp['confirmed'] = True
    cp['fallback'] = False
    return '\n'.join('  ' + m for m in msgs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('plan')
    ap.add_argument('--record', action='store_true', help='把答案写回 plan')
    ap.add_argument('--skip', action='store_true', help='用户不填，走兜底')
    ap.add_argument('--name'), ap.add_argument('--title')
    ap.add_argument('--closing'), ap.add_argument('--style')
    ap.add_argument('-o', '--out')
    a = ap.parse_args()

    plan = json.load(open(a.plan, encoding='utf-8'))
    theme = load_theme()

    if not (a.record or a.skip):
        print(ask(plan, theme))
        return

    msg = record(plan, a, theme)
    out = a.out or a.plan
    json.dump(plan, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'已写入 {out}')
    print(msg)
    if plan.get('checkpoint', {}).get('fallback'):
        print('\n注意：兜底版整个作者区都是中性的，不出现任何具名信息。'
              '\n这套图如果要挂在某人名下发布，必须回头补上他确认过的姓名和头衔——'
              '\n不能靠默认值顶上，那等于替他背书。')


if __name__ == '__main__':
    main()
