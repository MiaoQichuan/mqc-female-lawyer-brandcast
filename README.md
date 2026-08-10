<p align="center">
  <img src="assets/logo-f.png" width="128" alt="女律师 IP 形象内容工作台"/>
</p>

<h1 align="center">mqc-female-lawyer-brandcast · 女律师 IP 形象内容工作台</h1>
<p align="center"><b>一套风格，播成多种内容 · One Style, Every Format</b></p>

<p align="center">
  <img src="https://img.shields.io/badge/version-1.0.0-6B7280" alt="version 1.0.0"/>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-6B7280" alt="License: MIT"/></a>
  <img src="https://img.shields.io/badge/Python-3.10+-6B7280" alt="Python 3.10+"/>
  <img src="https://img.shields.io/badge/Built%20with-Claude-D97757?logo=anthropic&logoColor=white" alt="Built with Claude"/>
  <img src="https://img.shields.io/badge/Claude-Skill-D97757?logo=anthropic&logoColor=white" alt="Claude Skill"/>
  <img src="https://img.shields.io/badge/tests-216%20checks-6B7280" alt="216 regression guards"/>
  <img src="https://img.shields.io/badge/%E5%BD%A2%E8%B1%A1%E7%B4%A0%E6%9D%90-53%20%E5%BC%A0-991B1B" alt="53 张形象素材"/>
  <img src="https://img.shields.io/badge/output-%E4%B9%9D%E5%AE%AB%E6%A0%BC%20%C2%B7%20%E5%B0%8F%E7%BA%A2%E4%B9%A6%20%C2%B7%20%E5%85%AC%E4%BC%97%E5%8F%B7%20%C2%B7%20%E9%95%BF%E5%9B%BE-991B1B" alt="输出形态"/>
  <img src="https://img.shields.io/badge/%E6%A0%A1%E9%AA%8C%E8%A7%84%E5%88%99-R1%E2%80%93R14-6B7280" alt="校验规则 R1–R14"/>
  <img src="https://img.shields.io/badge/%E6%B3%95%E6%9D%A1%E6%A0%B8%E5%AE%9E-%E5%8F%AF%E6%8F%92%E6%8B%94%20MCP-6B7280" alt="法条核实：可插拔 MCP"/>
  <img src="https://img.shields.io/badge/%E8%84%B1%E6%95%8F-PII%20scrubbed-6B7280" alt="脱敏"/>
</p>

---

# mqc-female-lawyer-brandcast

> 输入一段法律内容，输出成套图文——朋友圈九宫格、小红书 3:4、公众号封面与正文插图、竖版长图。
> **风格是常量，内容形态是变量。**
> 不画图：它做的是把内容拆成固定结构、把素材按语义匹配到位置、把法条核实做成会失败的检查。

![效果图](docs/hero.png)

**关键词** ｜ Claude Skill · Agent Skill · 法律科普 · 普法图文 · 律师自媒体 ·
IP 形象素材库 · 朋友圈九宫格 · 小红书图文 · 公众号配图 · 版面自动排版 ·
法条核实 · MCP · 北大法宝 · 中文排版

给 Claude 用的 Skill。内置 **53 张女律师漫画形象素材**，输入一段法律内容，
输出成套图文——朋友圈九宫格、小红书 3:4 多图、公众号（封面 + 正文插图组）、
单张方图、竖版长图。风格是常量，内容形态是变量。

不是画图工具。它不生成图片，它做三件事：**把内容拆成固定结构、把素材按语义
匹配到位置、把法条核实做成会失败的检查。**

---

## 输出形态

同一份 `plan.json`，改一个 `format` 字段就换形态。风格不变，版面规则各自适配平台。

| format | 产出 | 平台约束 |
|---|---|---|
| `wechat9` | 9 张 1080 方图 + 整体预览 | 朋友圈九宫格。**格间缝隙已计入**——氛围层画在 `3×cell + 2×gutter` 的画布上再切片，发出去菱形斜边才严丝合缝 |
| `xhs` | N 张 1242×1656 | 小红书。七种版式自动路由；内容必须吃满 ≥72% 画布高度，逐张刷的时候欠填看着像漏排 |
| `wechat` | 封面 2.35:1 + 次条 1:1 + N 张正文插图 | 公众号。**核心信息落在封面居中的 1:1 安全区内**——微信会把它裁成方形做历史列表和分享缩略图 |
| `square` | N 张 1080×1080 | 单张散图 |
| `longpic` | 1 张 1080 宽竖长图 | 知识星球、社群转发 |

## 它解决的问题

自媒体做法律内容，出错的地方很固定：

| 问题 | 这个 Skill 的做法 |
|---|---|
| 每次版式都不一样，九张图一起看能看出歪 | 位置写死成槽位（`assets/grid.yaml`），无论多少字都按这个规矩排 |
| 配图和内容对不上，甚至情绪相反 | 素材按八股段位 + 情绪极性匹配，语义会误导的组合直接 FAIL |
| 法条条号写错 | 禁止凭记忆写条号；可插拔法律 MCP 取证；未核实的清单必须转达 |
| **条号对了但引的法已废止** | 单独一类检查——这类错核实条号发现不了 |
| 文字太多顶出画布 | 溢出不是选项：缩字号 → 截断报警 → 绝不越界 |
| 每期都用同几张图 | 跨期轮换，但**贴切度优先于轮换** |

## 快速开始

```bash
# 0. 环境自检——缺什么、怎么装，它会说清楚
python3 scripts/doctor.py

# 1. 生成骨架（八股七段已填好，不用从零写）
python3 scripts/skeleton.py --title "阴阳合同哪一份算数" \
    --kicker "建工实务" -o plan.json

# 2. 往骨架里填字，然后自动选素材
python3 scripts/pick.py plan.json --explain

# 3. 出图前的强制交互：署名 / 男女形象 / 收尾话术
python3 scripts/checkpoint.py plan.json          # 把问题给用户看
python3 scripts/checkpoint.py plan.json --record --name "..." --style male

# 4. 出图
python3 scripts/compose.py plan.json -o out/

# 5. 校验（14 条规则，不可跳过）
python3 scripts/selfcheck.py plan.json out/
python3 scripts/verify_report.py plan.json       # 法条核实清单
```

依赖：`pip install pillow pyyaml numpy scipy`。中文字体走系统的思源/Noto，
`doctor.py` 会按平台给安装命令。

## 核心设计原则

**模型只产语义，脚本负责像素。**

你（或 Claude）产出的是 `plan.json`——说清每一节讲什么、用哪个段位、配哪张素材。
所有空间布局（尺寸、间距、对齐、折行、画框）全部由 `compose.py` 计算。
不要在 plan 里指定坐标，也不要绕过脚本手工拼图。

这条原则带来两个结果：出图是确定性的（同一个 plan 永远出同一套图），
以及排版问题可以被机器检查（`selfcheck.py` 实测渲染后的像素）。

## 目录

```
SKILL.md                  Skill 主文件：触发条件、工作流、视觉规范
assets/
  grid.yaml               版面槽位——看不见的辅助线，位置写死在这里
  theme.yaml              视觉 token + 品牌身份（公开版是占位值，用前要改）
  manifest.yaml           素材索引：编号、语义标签、坐标
  manifest-f.yaml         第二套形象的索引（开源的那套走这个，默认）
  image-mapping.yaml      图文映射：段位首选池、禁用清单、情绪极性
  legal-checks.yaml       内容准确性规则：已废止法律、规范用语、脱敏模式
  verify-sources.yaml     法律数据源注册表，按信任档位分四档
  characters-f/           形象素材 53 张（随代码开源）
  characters/             第二套素材位（仓库里是占位图）
scripts/
  doctor.py               环境自检
  skeleton.py             生成 plan 骨架
  pick.py                 智能选材
  checkpoint.py           强制交互（问题由脚本生成，不让模型自己编）
  compose.py              排版引擎
  selfcheck.py            校验器 R1–R14
  verify_report.py        法条核实清单
references/               规范文档，Claude 按需读
examples/                 可运行示例，**唯一真相源**
tests/run_checks.py       216 项回归，退出码 0/1
```

## 形象素材

![形象素材](docs/gallery-characters.png)

53 张，按语义编号分五组：**A 神态 / B 动作 / C 场景 / D 叙事组件 / E 表情**。
上图每组挑了几张代表，不是全部。

编号不是文件名而已，它带语义——`manifest.yaml` 里每张都标了
八股段位（能用在哪一段）、情绪词（什么表情）、图内文字容器坐标（哪块留白能排字）。
选材器靠这三样匹配内容，不靠人挑。

**D 组特殊**：气泡、流程框、时间轴、对比分屏。它们的图内留白是**真的能排字**的，
排版引擎会把短句直接写进气泡里，图文合成一体，而不是图一块字一块。

## 关于形象素材的授权

**主素材集：53 张女律师形象**，在 `assets/characters-f/` + `logo-f.png`，
随代码一起 MIT 开源，可自由使用、修改、再分发。
默认 `character_set: female`，克隆下来直接就能出成品图。

代码支持两套形象并存。`assets/characters/` 是**扩展位**，仓库里放的是占位图
（那一位对应作者的另一套个人 IP，未开源）。**想加你自己的一套形象**就放进那里、
更新 `manifest.yaml`，然后用 `character_set: male` 或 `checkpoint.py --style male`
切过去，代码不用改——它依赖的是 manifest 描述的编号、语义标签和坐标，
不是特定形象。
做法见 `references/build-your-own-character-set.md`，里面有：

- 最少做哪 12 张就能跑通
- 图生图批量生成的提示词结构与一致性要点
- **坐标测量脚本**（这步不能跳过，跳过会让气泡里的字压到脸上）
- 语义标签与情绪极性怎么填

**`assets/theme.yaml` 的 `brand` 段是占位值，用之前先改成你自己的**——
不改也能跑，但末页会印出「你的姓名 律师」。不想署名就用
`checkpoint.py --skip` 走中性作者区，不要把占位值当署名发出去。

## 校验规则

`selfcheck.py` 的 14 条。**FAIL 必须修完再交付，WARN 要主动说明、不许吞掉。**

| | 查什么 |
|---|---|
| R1–R3 | 素材有效性、九宫格结构、文字量下限 |
| R4 / R10 | 法条核实状态、来源档位与效力状态 |
| R5 / R6 | 配色预算、内容是否被画布裁切 |
| R7 / R8 | 填充度、七格画框一致性（**实测像素**） |
| R9 | 八股段位顺序、法条卡位置 |
| R11 | 强制交互是否完成（含兜底路径） |
| R12 | 每个元素是否落在槽位内、槽位是否重叠（**实测像素**） |
| R13 | 已废止法律、规范用语走样、绝对化承诺、脱敏、期限出处 |
| R14 | 图文是否相符、情绪极性是否冲突 |

有几条是从实际踩坑长出来的，注释里写了原因。比如 R12 上线当天就抓到画框比槽位
大 6px——分镜框四周各加一圈边线，装入尺寸没扣掉，肉眼看不出来。

## 法条核实

**不准凭记忆写条号。** 三个合法来源：用户提供的原文、联网检索到的权威库
（国家法律法规数据库 / 最高法官网 / 中国政府网）、或者标 `verified: false`。

法律 MCP 是**可插拔**的，注册表在 `assets/verify-sources.yaml`——
新增或替换一个源只改那个文件，不动代码。按信任档位分四档，两条硬规矩：

- **工商类数据（企查查、天眼查）不能用来核法条**，那是核当事人主体的
- **效力状态是必填项**。「条号对但这一版已废止」是最隐蔽的错，看起来完全正确

`verify_report.py` 末尾有一个「依据与结论对照」环节，把结论/要件/例外三段与
法条原文并排打出来，逐条问「这个论断是不是这条法条支持的」——
**条号可以完全正确，而结论是从这条法条推不出来的**，这比条号写错更难发现。

## 免责

这个 Skill 帮你把内容做成图，**不替你保证内容正确**。所有校验都是形式检查，
法律判断的责任在使用者。生成的内容发布前请自行核对。

`references/scope.md` 写明了能力圈与执业合规红线（不许写胜诉率、同行比较、
绝对化承诺，案例必须脱敏）。这些约束基于中国律师执业规范，其他司法辖区请自行调整。

## 作者

**缪奇川　MIAO QICHUAN** · 律师 · 法律 AI 博主 · 讲师 · 畅销书作者

完整名片与方法论见 [AUTHOR.md](AUTHOR.md)。同系列还有
[`mqc-litigation-visual-redraw`](https://github.com/MiaoQichuan/mqc-litigation-visual-redraw)
（新诉讼可视化）——两个项目共用同一套视觉语言与工程路径。

> **注意区分两件事**：这里的作者信息是「谁做了这个项目」；
> `assets/theme.yaml` 里的 `brand` 段是「成品图上署谁的名」，那一段在公开版是**占位值**，
> 用之前改成你自己的。不想署名就走 `checkpoint.py --skip` 的中性作者区。

## 许可

代码、规范与配置：MIT。形象素材：作者保留所有权利，公开版只含占位图。
详见 [LICENSE](LICENSE)。
