#!/usr/bin/env python3
"""
pick.py — 智能选材

把 plan.json 里 "asset": "auto" 的小节，按段位 / 关键词 / 情绪自动匹配素材。

用法:
    python3 pick.py plan.json                 # 原地填充
    python3 pick.py plan.json -o filled.json  # 输出到新文件
    python3 pick.py plan.json --explain       # 打印每一节的选择理由

选材规则（按权重）:
    1. 八股段位匹配        权重最高。scene / conclusion / basis / elements /
                          myth / exception / action / closing / emotion
    2. 文本关键词命中       文本里出现素材 use_when、emotion、名称里的词
    3. 容器适配            短句 + 结论类 → 优先带对话气泡的；三段式 → D07
    4. 跨期轮换            最近用过的降权，避免每期都是同几张
    5. 套内去重            硬约束，同一套图绝不重复
    6. 节奏                相邻两节不同组；连续三节不能都是 A 组静态图

历史记录默认写在 ./.mqc-usage.json，跨期轮换靠它。删掉它会重新开始。
"""

import argparse, json, os, random, re, sys
from collections import defaultdict
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, '..', 'assets')

W_ROLE = 4.0
W_PREFERRED = 3.0        # 首选池加成。比轮换惩罚大，所以贴切度压过轮换。
                         # **注意这是加成，不是白名单**——池外只要过了硬约束照样能选中，
                         # 当白名单用会让素材库一半永远轮不上（踩过坑）
W_UNDERUSED = 2.2        # 冷门素材加成。素材库的价值在使用面，
                         # 光靠"上期用过就排除"不够——它只看最近一期，
                         # 长期看仍然会形成几张高频、一批永不出场
W_KEYWORD = 1.3
W_CONTAINER = 1.6
W_RECENT = -2.4        # 轮换惩罚。**故意小于首选池加成**——
                       # 宁可跟上期重复，也不用会误导读者的图
W_SAMEGROUP = -1.8
W_STATIC_RUN = -2.2
JITTER = 0.5          # 轻微随机，避免同样输入永远同样结果

# 文本里出现这些词，直接给对应素材加分
CUES = {
    'D07': ['三步', '三个步骤', '流程', '第一步'],
    'D12': ['时效', '期限', '多久', '几年', '几个月', '起算', '除斥'],
    'D04': ['对比', '两种', '区别', '差别', '哪个'],
    'C07': ['审查', '条款', '合同里', '逐条', '细看', '陷阱'],
    'B04': ['法条', '司法解释', '规定', '民法典'],
    'C05': ['庭审', '开庭', '出庭', '代理意见', '法院'],
    'B14': ['判决', '裁判', '判了', '胜诉', '败诉'],
    'B10': ['和解', '调解', '协商', '签约'],
    'C10': ['维权', '路径', '一步步', '推进'],
    'D10': ['红线', '千万', '风险', '警惕', '严重'],
    'D05': ['误区', '错误', '以为', '误以为', '不能'],
    'D06': ['正确', '应当', '建议', '可以'],
    'C02': ['一句话', '记住', '结论就是'],
    'D09': ['为什么', '怎么办', '找谁', '算不算', '？', '?'],
}


def load_manifest():
    doc = yaml.safe_load(open(os.path.join(ASSETS, 'manifest.yaml')))
    return doc['assets']


def load_mapping():
    """图片与内容的映射约束。见 assets/image-mapping.yaml。"""
    p2 = os.path.join(ASSETS, 'image-mapping.yaml')
    if not os.path.exists(p2):
        return {}
    return yaml.safe_load(open(p2, encoding='utf-8'))


def polarity_of(asset, mp):
    """一张图的情绪极性。正负混杂时取负——宁可保守。"""
    pol = mp.get('polarity', {})
    emo = set(asset.get('emotion', []))
    if emo & set(pol.get('negative', [])):
        return 'negative'
    if emo & set(pol.get('positive', [])):
        return 'positive'
    return 'neutral'


def allowed_for(role, asset, mp):
    """这张图能不能用在这一段。返回 (能不能, 不能的原因)。

    两道硬约束，都不看分数：
      · 禁用清单——语义会误导读者的
      · 情绪极性——段位管「讲什么」，极性管「什么表情」
    """
    seg = (mp.get('segments') or {}).get(role) or {}
    avoid = seg.get('avoid') or {}
    if asset['id'] in avoid:
        return False, avoid[asset['id']].strip().replace('\n', ' ')
    allow = ((mp.get('polarity') or {}).get('allow') or {}).get(role)
    if allow:
        pol = polarity_of(asset, mp)
        if pol not in allow:
            return False, f'情绪极性 {pol} 不在这一段允许的 {allow} 里'
    return True, ''


def load_history(path):
    if path and os.path.exists(path):
        try:
            return json.load(open(path))
        except Exception:
            pass
    return {'recent': []}


def save_history(path, hist):
    if not path:
        return
    try:
        json.dump(hist, open(path, 'w'), ensure_ascii=False, indent=1)
    except Exception as e:
        print(f'  (历史记录写入失败，不影响出图: {e})', file=sys.stderr)


def keyword_score(a, text):
    """文本里命中素材语义标签的次数。"""
    if not text:
        return 0, []
    hits = []
    for w in a.get('use_when', []) + a.get('emotion', []) + [a.get('name', '')]:
        for token in re.split(r'[、，,\s]+', w):
            if len(token) >= 2 and token in text:
                hits.append(token)
    return min(len(set(hits)), 3), sorted(set(hits))


def container_score(a, text):
    """图内容器适不适合这段文字。"""
    z = a.get('text_zone')
    n = len(text or '')
    if z:
        cap = z.get('max_chars', 999)
        n_box = 1 + len(z.get('siblings', []))
        if '|' in (text or ''):
            parts = [p.strip() for p in text.split('|')]
            if len(parts) == n_box and all(len(p) <= cap for p in parts):
                return 2.0
            return -1.5
        if n_box > 1:
            return -1.5                      # 多格素材配单段文字，不合适
        if 0 < n <= cap:
            return 1.4
        return -0.8                          # 有容器却放不下，浪费了
    if '|' in (text or ''):
        return -2.0                          # 分段文字给了没有多格容器的素材
    return 0.2


def pick_one(sec, assets, used, prev, run, recent, last_set, rng, explain,
             mp=None, tally=None):
    role = sec.get('role')
    text = sec.get('text', '')
    mp = mp or {}
    seg = (mp.get('segments') or {}).get(role) or {}
    preferred = set(seg.get('preferred') or [])
    blocked = {}          # 被硬约束挡掉的，记下来给 --explain 看

    # 先看这个段位有多少候选。候选够多时，硬性排除上一期用过的——
    # 这是「不能每期都出同一张」的保证。但它的优先级低于语义约束：
    # 首选池加成 (3.0) 大于轮换惩罚 (2.4)，所以贴切的图即使上期用过也可能再选中。
    pool = []
    for a in assets:
        if a['id'] in used or (role and role not in a.get('roles', [])):
            continue
        okk, why = allowed_for(role, a, mp) if role else (True, '')
        if not okk:
            blocked[a['id']] = why
            continue
        pool.append(a)
    ban = set(last_set) if len(pool) >= 3 else set()
    if len([a for a in pool if a['id'] not in ban]) < 1:
        ban = set()

    pool_ids = {a['id'] for a in pool}
    scored = []
    for a in assets:
        if a['id'] not in pool_ids or a['id'] in ban:
            continue
        why = []
        s = 0.0
        if role and role in a.get('roles', []):
            s += W_ROLE; why.append(f'段位{role}')
        elif role:
            continue                         # 段位不匹配的直接不考虑
        if a['id'] in preferred:
            s += W_PREFERRED; why.append('首选池')
        # 冷门加成：这一段位里用得比平均少的，加分。
        # 目的是让 53 张都轮得到，而不是几张高频、一批永不出场。
        if tally:
            mine = tally.get(a['id'], 0)
            peer = [tally.get(x['id'], 0) for x in pool] or [0]
            avg = sum(peer) / len(peer)
            if mine < avg:
                boost = min(1.0, (avg - mine) / max(avg, 1)) * W_UNDERUSED
                s += boost
                if boost > 0.6:
                    why.append(f'冷门(用过{mine}次/均{avg:.1f})')
        k, hits = keyword_score(a, text)
        if k:
            s += W_KEYWORD * k; why.append('命中' + '/'.join(hits))
        c = container_score(a, text)
        if abs(c) > 0.3:
            s += W_CONTAINER * c
            why.append('容器适配' if c > 0 else '容器不合')
        for aid, words in CUES.items():
            if a['id'] == aid and any(w in text for w in words):
                s += 2.2; why.append('线索词')
        times = recent.count(a['id'])
        if times:
            last = len(recent) - 1 - recent[::-1].index(a['id'])
            fresh = 1 - last / max(len(recent), 1)
            s += W_RECENT * fresh * (1 + 0.4 * (times - 1))
            why.append(f'近期用过{times}次')
        if prev and a['group'] == prev['group']:
            s += W_SAMEGROUP; why.append('与上一节同组')
        if run >= 2 and a['group'] == 'A':
            s += W_STATIC_RUN; why.append('连续静态图')
        s += rng.uniform(0, JITTER)
        scored.append((s, a, why))

    if not scored:
        msg = ['无可用素材——该段位候选都已用完']
        if blocked:
            msg.append('被语义约束挡掉的：' +
                       '；'.join(f'{k}({v[:20]})' for k, v in list(blocked.items())[:3]))
        return None, msg
    scored.sort(key=lambda t: -t[0])
    best = scored[0]
    if explain:
        alt = '，备选 ' + '/'.join(x[1]['id'] for x in scored[1:3]) if len(scored) > 1 else ''
        return best[1], best[2] + [alt.strip('，')] if alt else best[2]
    return best[1], best[2]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('plan')
    ap.add_argument('-o', '--out')
    ap.add_argument('--history', default='./.mqc-usage.json')
    ap.add_argument('--seed', type=int, default=None)
    ap.add_argument('--explain', action='store_true')
    args = ap.parse_args()

    plan = json.load(open(args.plan))
    assets = load_manifest()
    mp = load_mapping()
    by_id = {a['id']: a for a in assets}
    hist = load_history(args.history)
    recent = hist.get('recent', [])[-24:]
    tally = hist.get('tally', {})          # 累计使用次数，用于长期均衡
    rng = random.Random(args.seed)

    used, prev, run = set(), None, 0
    # 先把用户手动指定的锁住，自动选材不能撞车
    for sec in plan['sections']:
        if sec.get('asset') and sec['asset'] != 'auto':
            used.add(sec['asset'])

    picked = []
    for i, sec in enumerate(plan['sections'], 1):
        if sec.get('asset') and sec['asset'] != 'auto':
            a = by_id.get(sec['asset'])
            picked.append((i, sec, a, ['手动指定']))
            prev, run = a, (run + 1 if a and a['group'] == 'A' else 0)
            continue
        a, why = pick_one(sec, assets, used, prev, run, recent,
                          hist.get('last_set', []), rng, args.explain, mp, tally)
        if a is None:
            print(f'  ✗ 第{i}节选材失败：{why[0]}', file=sys.stderr)
            sys.exit(1)
        sec['asset'] = a['id']
        used.add(a['id'])
        prev = a
        run = run + 1 if a['group'] == 'A' else 0
        picked.append((i, sec, a, why))

    out = args.out or args.plan
    json.dump(plan, open(out, 'w'), ensure_ascii=False, indent=1)

    print(f'已填充 {len(picked)} 节 → {out}')
    for i, sec, a, why in picked:
        role = sec.get('role', '—')
        line = f"  {i:>2}. [{role:<10}] {a['id']}  {a['name']}"
        if args.explain:
            line += f"   ({'；'.join(why)})"
        print(line)

    ids = [a['id'] for _, _, a, _ in picked]
    hist['recent'] = (recent + ids)[-48:]
    hist['last_set'] = ids
    for i in ids:
        tally[i] = tally.get(i, 0) + 1
    hist['tally'] = tally
    save_history(args.history, hist)


if __name__ == '__main__':
    main()
