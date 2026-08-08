#!/usr/bin/env python3
"""
skeleton.py — 生成 plan.json 骨架

九宫格无论讲什么法律问题，结构都一样。所以不要每次从零写 plan，
先生成骨架，再往里填字——结构固定下来，输出才稳定。

用法:
    python3 skeleton.py --title "阴阳合同哪一份算数" -o plan.json
    python3 skeleton.py --format xhs --title "..." -o plan.json
    python3 skeleton.py --show          # 只打印段位说明，不写文件

生成的骨架里：
    role      已按八股顺序填死，不要改
    asset     全是 "auto"，跑 pick.py 自动选材
    heading   给了占位提示，改成 10 字以内的小标题
    text      空的，等你填。第 4 节（依据段）另带一个 laws 空位
"""

import argparse, json, sys

# 八股七段。顺序写死——场景在前是为了让人对号入座，结论紧跟是为了留住注意力，
# 论证放后面。法条固定在第 4 节，因为它对应第 5 张图（中心格），整格在菱形内。
EIGHT_PART = [
    ("scene",      "场景", "这事长什么样。给一个具体到能对号入座的场景，不要抽象描述"),
    ("conclusion", "结论", "直接给答案，不吊胃口。只看这一格也能拿走东西。"
                           "★ 一句话结论会被排进图内的牌子/气泡，所以这一节还要写 note "
                           "作为下方的展开，否则图下面会空一块"),
    ("elements",   "要件", "结论成立需要哪几个条件。拆 2–4 条，缺一不可的说清楚"),
    ("basis",      "依据", "凭什么这么说。★ 法条卡固定放这一节，别的节不许放"),
    ("myth",       "误区", "大多数人在哪里想错了。这一节最容易引发转发"),
    ("exception",  "例外", "什么情况下结论反过来。没有例外就写适用边界"),
    ("action",     "行动", "读者看完能做什么。具体动作 + 时效期限"),
]

MIN_CHARS = {'wechat9': 60, 'xhs': 80, 'wechat': 30, 'longpic': 100, 'square': 40}
LAW_SECTION = 4          # 第 4 节 = 第 5 张图 = 中心格


def build(fmt, title, kicker, subtitle, kicker_en, cover_asset):
    secs = []
    for i, (role, name, hint) in enumerate(EIGHT_PART, 1):
        sec = {
            "role": role,
            "asset": "auto",
            "heading": f"（{name}）10 字以内小标题",
            "text": f"（{hint}）",
        }
        if role == 'conclusion':
            sec["note"] = ('（展开说明，排在图的下方。图内是一句话结论，'
                           '这里写它的适用范围或为什么——不要重复图里那句）')
        if i == LAW_SECTION:
            sec["laws"] = [{
                "source": "《法律名》第X条  ← 条号不确定就只写法名，不许猜",
                "text": "（条文原文，不确定就留空）",
                "verified": False,
                # 核实后按 references/verification.md 填这一块。
                # via 用 assets/verify-sources.yaml 里的 id；status 必填。
                "checked": {"via": "", "tier": 0, "status": "未确认", "at": "",
                            "url": "", "cross": []},
            }]
        secs.append(sec)

    plan = {
        "format": fmt,
        "kicker": kicker or "（2–6 字栏目名）",
        "kicker_en": kicker_en or "",
        "title": title or "（封面标题，用问句）",
        "subtitle": subtitle or "（副标题，一行）",
        "cover_asset": cover_asset,
        "cta": "以上 7 个要点，供参考。\n具体个案以专业意见为准。",
        "pull_quotes": [],
        "sections": secs,
    }
    if fmt != 'wechat9':
        plan.pop("pull_quotes")
    return plan


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--format', default='wechat9',
                    choices=['wechat9', 'xhs', 'wechat', 'square', 'longpic'])
    ap.add_argument('--title', default='')
    ap.add_argument('--kicker', default='')
    ap.add_argument('--subtitle', default='')
    ap.add_argument('--kicker-en', default='')
    ap.add_argument('--cover-asset', default='A01')
    ap.add_argument('-o', '--out')
    ap.add_argument('--show', action='store_true', help='只打印段位说明')
    a = ap.parse_args()

    if a.show:
        print('八股七段（顺序固定，不可改）\n')
        for i, (role, name, hint) in enumerate(EIGHT_PART, 1):
            mark = '  ★ 法条卡放这里（第 5 张图 = 中心格）' if i == LAW_SECTION else ''
            print(f'  第{i}节 → 第{i+1}张图   {name:<4s} {role:<11s}{mark}')
            print(f'           {hint}')
        print(f'\n字数下限：{MIN_CHARS}')
        return

    plan = build(a.format, a.title, a.kicker, a.subtitle, a.kicker_en, a.cover_asset)
    text = json.dumps(plan, ensure_ascii=False, indent=1)
    if a.out:
        open(a.out, 'w').write(text)
        lo = MIN_CHARS.get(a.format, 60)
        print(f'骨架已写入 {a.out}')
        print(f'  七节 role 已按八股填死，asset 全是 auto')
        print(f'  第 {LAW_SECTION} 节带 laws 空位——法条只放这一节')
        print(f'  每节 text 至少 {lo} 字，填完跑：')
        print(f'    python3 pick.py {a.out} --explain')
        print(f'    python3 compose.py {a.out} -o out/')
        print(f'    python3 verify_report.py {a.out}')
        print(f'    python3 selfcheck.py {a.out} out/')
    else:
        print(text)


if __name__ == '__main__':
    main()
