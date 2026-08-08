#!/usr/bin/env python3
"""
verify_report.py — 生成法条核实清单

    python3 scripts/verify_report.py plan.json

为什么是脚本而不是让模型手写：清单要**每次措辞一样、一条都不漏**。
手写的清单会因为这次内容多就省掉几条，而省掉的往往正是没核实的那几条。
所以清单从 plan 里派生，措辞固定。

图上不打任何「待核实」标记——那会让读者以为法条本身有疑问。
代价是成品上看不出来，所以这份清单是唯一的提示，**必须原样转达给用户**。
"""

import json, os, sys
from datetime import date

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
REG = os.path.join(ROOT, 'assets', 'verify-sources.yaml')


def load_registry():
    reg = yaml.safe_load(open(REG, encoding='utf-8'))
    return ({s['id']: s for s in reg['sources']}, reg['tiers'], reg['rules'])


def judge(law, srcs, tiers, rules):
    """判一条引用能不能算已核实。返回 (结论, 理由列表)。"""
    reasons = []
    ck = law.get('checked') or {}
    claimed = bool(law.get('verified'))

    missing = [f for f in rules['required_fields'] if not ck.get(f)]
    if missing:
        reasons.append(f"记录缺字段：{'、'.join(missing)}")

    via = ck.get('via')
    src = srcs.get(via)
    if via and not src:
        reasons.append(f"来源 {via} 不在注册表里")
    tier = src['tier'] if src else ck.get('tier')

    if tier and not tiers.get(tier, {}).get('can_verify_law', False):
        tname = tiers.get(tier, {}).get('name', tier)
        reasons.append(f"{tname}（档位 {tier}）不能用于核法条")

    status = ck.get('status')
    if status and status not in rules['status_enum']:
        reasons.append(f"效力状态「{status}」不是合法取值")
    if status == '未确认':
        reasons.append('效力状态未确认——条号对但已废止是最隐蔽的错')
    if status in ('已废止', '尚未生效'):
        reasons.append(f'这一版{status}，不能作为现行依据引用')

    cross = ck.get('cross') or []
    if tier == 2 and not cross:
        reasons.append('单个商业库来源，需要第二个不同的库交叉，或改标未确认')

    if '条' in (law.get('source') or '') and not law.get('text'):
        reasons.append('写了条号但没有条文原文——条号不确定时应当只写法名')

    return (not reasons), reasons, claimed


def main():
    if len(sys.argv) < 2:
        sys.exit('用法: python3 verify_report.py plan.json')
    plan = json.load(open(sys.argv[1], encoding='utf-8'))
    srcs, tiers, rules = load_registry()

    laws = [(i + 1, l) for i, s in enumerate(plan.get('sections', []))
            for l in s.get('laws', [])]

    print('=' * 66)
    print('法条引用清单')
    print(f'生成日期 {date.today().isoformat()}   共 {len(laws)} 处')
    print('=' * 66)

    if not laws:
        print('\n本次内容没有法条引用。')
        print('\n如果内容里其实提到了法律规定却没进 laws[]，那是漏记——')
        print('凡是给出规范依据的表述都要有对应的引用记录。')
        return

    bad = []
    for n, (sec, law) in enumerate(laws, 1):
        okj, reasons, claimed = judge(law, srcs, tiers, rules)
        ck = law.get('checked') or {}
        via = ck.get('via')
        name = srcs[via]['name'] if via in srcs else (via or '未记录')
        mark = '已核实' if (okj and claimed) else '**未核实**'

        print(f'\n{n}. {law.get("source", "(缺 source)")}')
        print(f'   状态：{mark}')
        print(f'   来源：{name}'
              + (f'（档位 {srcs[via]["tier"]}）' if via in srcs else ''))
        if ck.get('status'):
            print(f'   效力：{ck["status"]}')
        if ck.get('at'):
            print(f'   检索日期：{ck["at"]}')
        if ck.get('cross'):
            names = [srcs[c]['name'] if c in srcs else c for c in ck['cross']]
            print(f'   交叉核对：{"、".join(names)}')
        if ck.get('url'):
            print(f'   链接：{ck["url"]}')
        if reasons:
            for r in reasons:
                print(f'   ⚠ {r}')
        if claimed and not okj:
            print('   ✗ 标了 verified: true 但不满足采信规则，必须改回 false')
        if not okj:
            bad.append(n)

    # ---- 依据与结论对照 ----
    # 光核「条号对不对」不够。真正的准确性问题是：**这条法条支持你的结论吗。**
    # 条号可以完全正确，而结论是从这条法条推不出来的。
    # 所以把结论/要件/例外三段与法条原文并排打出来，逐条人工确认。
    roles = {'conclusion': '结论', 'elements': '要件', 'exception': '例外'}
    claims = [(roles[s2['role']], s2)
              for s2 in plan.get('sections', [])
              if s2.get('role') in roles]
    if claims and laws:
        print('\n' + '=' * 66)
        print('依据与结论对照')
        print('核条号只能证明这条法条存在。下面要确认的是另一件事：')
        print('**这些论断，是不是这条法条支持的。**条号全对而结论推不出来，')
        print('是比条号写错更难发现的问题。')
        print('=' * 66)
        for law in laws:
            _sec, l = law
            print(f'\n【依据】{l.get("source", "")}')
            txt = (l.get('text') or '').strip()
            print(f'  原文：{txt if txt else "(未记录条文原文——无法对照，这本身就是问题)"}')
            print('  以下论断是否由这条法条支持？逐条回答是 / 否 / 需补充依据：')
            for label, s2 in claims:
                for field in ('text', 'note'):
                    v = (s2.get(field) or '').strip()
                    if v:
                        print(f'    [{label}] {v[:60]}{"…" if len(v) > 60 else ""}')
                for pt in (s2.get('points') or []):
                    print(f'    [{label}] {pt[:60]}')
        print('\n  任何一条回答「否」或「需补充依据」，那一段就不能按现在的写法发出去。')

    print('\n' + '=' * 66)
    if bad:
        print(f'第 {"、".join(map(str, bad))} 处未达到采信标准。')
        print('图上不做任何标记，成品看不出来——**这份清单必须原样转达给用户**。')
        print('用户逐条确认后，把对应的 checked 补齐、verified 改成 true 再重出图。')
    else:
        print('全部引用均已核实并达到采信标准。')
    print('=' * 66)


if __name__ == '__main__':
    main()
