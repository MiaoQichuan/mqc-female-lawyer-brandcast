# 做你自己的形象素材集

公开版的 `assets/characters/` 与 `assets/characters-f/` 里是**占位图**——
真实形象是作者的个人 IP，不随代码一起开源。

好消息是：**代码不依赖任何特定形象。** 它依赖的是 `assets/manifest.yaml` 描述的
编号、语义标签和坐标。换一套素材，改一次 manifest，整套排版和校验照样跑。

---

## 一、先想清楚要不要做全套

53 张是完整版。但**你可以只做一部分**，代码不会因为缺图而崩——
`pick.py` 只在候选池里挑，池子小就是选择少一点。

如果只想试一下，做这 12 张就够跑通九宫格八股：

| 段位 | 最少要有 |
|---|---|
| 场景 | 一张困惑或思考的（对应 D09/A02） |
| 结论 | 一张举牌子或对话气泡的（C02/D01）——**这类有图内文字容器，是版式亮点** |
| 要件 | 一张白板前讲解的（C01） |
| 依据 | 一张翻书查证的（B04） |
| 误区 | 一张打叉或摆手否定的（D05/B08） |
| 例外 | 一张画圈或对比分屏的（D06/D04） |
| 行动 | 一张三步流程框的（D07）——**多格容器，能放三段短文字** |
| 封面/末页 | 一张抱胸正面像 + 一张圆形头像用的（A01 + logo） |

做完把 `manifest.yaml` 里没做的条目删掉，或者留着但把 `file` 指向占位图。

## 二、风格要求

排版引擎假设素材是这个样子的，偏离太多会不好看：

- **黑白灰线稿**。整套视觉只有白、浅灰、深红三色，彩色人物会打架
- **画布正方形，统一尺寸**（本仓库用 1254×1254）
- **人物顶天立地**，四周不留大片空白——留白由版式负责，不由素材负责
- **透明底 PNG**，除了带文字容器的那几张（气泡、牌子、白板、流程框保留白底，
  因为那片白就是版面的一部分）

## 三、怎么批量生成

用图生图（image-to-image）从一张定妆图出发，逐张改动作表情。关键是一致性：

**每一张都用同一张参考图。** 不要拿上一张的输出当下一张的输入——
偏差会逐张累积，跑到第 20 张时人已经不是同一个人了。这是批量生成唯一会致命的错误，
模型和 Agent 都很喜欢"基于上次结果继续优化"，所以要在指令里写死。

提示词的结构是「锁定咒 + 改动句」：

```
以我上传的这张图为唯一参考。请严格保持人物的五官、脸型、发型、
眼镜款式、神态、服装样式，以及黑白漫画线稿的画风完全一致。
纯白背景，不要出现任何文字、字母、水印。输出正方形 1:1。

只做以下改动：<一句话描述这张要的动作或表情>
```

前一段每次都一样，后一段每张不同。负向提示词至少要含
`color, photorealistic, 3D, watermark, text, extra fingers, different face, no glasses`。

**先跑 5 张试片再开整批。** 挑只改表情、姿势不动的那几张（成功率最高），
比对参考图检查：还是同一个人吗、发型变了吗、有没有变彩色、手指数量对吗。
五张里两张以上不合格，说明模型的图生图一致性不够，换模型比硬跑 53 张划算。

## 四、坐标必须重测，不能沿用

这一步最容易被跳过，跳过的后果是**气泡里的字压到脸上**。

`manifest.yaml` 里每条有两组坐标：

- `subject_bbox` —— 人物实际占的范围。排版时用来裁掉四周空白
- `text_zone` —— 图内可以写字的封闭区域（气泡内部、牌子表面、白板）

这两组值**因人而异**。本仓库做男女两套时实测过：同一个编号，
女版的白板容器 498×798，男版是 429×942；女版气泡 642×606，男版 495×435。
差这么多，照抄一定出问题。

测量脚本（需要 `scipy`）：

```python
import glob, os, re, yaml
import numpy as np
from PIL import Image
from scipy import ndimage

def inscribed(mask):
    """最大内接矩形。容器可能是斜的（比如手举的牌子），
    外接矩形会超出实际可写区域，必须用内接。"""
    H, W = mask.shape
    heights = np.zeros(W, dtype=np.int32); best=(0,0,0,0); ba=0
    for y in range(H):
        heights = np.where(mask[y], heights+1, 0)
        st=[]
        for x in range(W+1):
            h = int(heights[x]) if x < W else 0
            start = x
            while st and st[-1][1] >= h:
                sx, sh = st.pop(); a = sh*(x-sx)
                if a > ba: ba=a; best=(sx, y-sh+1, x-sx, sh)
                start = sx
            st.append((start, h))
    return best

for f in sorted(glob.glob('原始素材/*.png')):
    aid = re.search(r'([A-Z]\d{2})', os.path.basename(f)).group(1)
    g = np.array(Image.open(f).convert('L'))
    white = g > 235
    lab, n = ndimage.label(white)
    edge = np.unique(np.concatenate([lab[0], lab[-1], lab[:,0], lab[:,-1]]))
    is_edge = np.zeros(n+1, bool); is_edge[edge] = True
    bg = is_edge[lab] & white                    # 与画布边缘连通的白 = 背景
    ys, xs = np.where(~bg)
    bbox = [int(xs.min()), int(ys.min()),
            int(xs.max()-xs.min()+1), int(ys.max()-ys.min()+1)]

    # 封闭的白色区域 = 图内文字容器
    counts = np.bincount(lab.ravel(), minlength=n+1)
    slices = ndimage.find_objects(lab)
    zones = []
    for i in range(1, n+1):
        if is_edge[i] or counts[i] < 0.02*g.size: continue
        sy, sx = slices[i-1]
        bw, bh = sx.stop-sx.start, sy.stop-sy.start
        if counts[i]/(bw*bh) < 0.70: continue    # 填充率低的不是矩形容器
        sub = (lab[sy, sx] == i)[::3, ::3]
        rx, ry, rw, rh = inscribed(sub)
        zones.append({'x': int(sx.start+rx*3), 'y': int(sy.start+ry*3),
                      'w': int(rw*3), 'h': int(rh*3)})
    zones.sort(key=lambda z: -(z['w']*z['h']))
    print(aid, 'subject_bbox', bbox, 'zones', zones[:2])
```

**开放式留白测不出来。** 像「侧身指向右侧空白」这种，右边的空白和画布边缘连通，
不是封闭区域，脚本会返回空。这类要手工定坐标——量一下人物右边界，
从那里往右留点呼吸空间就是容器。

测完把结果填进 `manifest.yaml`，然后跑：

```bash
python3 scripts/doctor.py            # 检查素材齐不齐
python3 tests/run_checks.py          # 160 项断言，坐标越界会被抓出来
```

## 五、语义标签怎么填

`manifest.yaml` 每条要有：

```yaml
- id: D05
  file: characters/D05.png
  name: 错误示范·叉
  group: D
  crop: bust                 # bust 半身 / full 全身
  transparent: true          # 有图内文字容器的填 false（保留白底）
  emotion: [否定, 警示]       # 情绪词，用于极性判断
  use_when: [常见误区, 错误做法, 不可以]
  roles: [myth]              # 八股段位，pick.py 按这个匹配
  subject_bbox: [...]
```

`roles` 的取值见 `references/eight-part.md`。
`emotion` 的词会被 `assets/image-mapping.yaml` 的极性表判定正负——
**段位管「讲什么」，情绪极性管「什么表情」**，两者都对得上才算图文相符。

填完还要在 `image-mapping.yaml` 里把新素材放进对应段位的 `preferred` 池，
否则 `selfcheck` R14 会提示它「不在首选池」。

## 六、验收

```bash
python3 scripts/doctor.py                        # 素材完整性 + 字体 + 依赖
python3 tests/run_checks.py                      # 160 项，含坐标越界与图文映射
python3 scripts/compose.py examples/*.json -o out/
python3 scripts/selfcheck.py examples/xxx.json out/
```

`tests/run_checks.py` 里的这几条会直接抓住素材问题：

- 容器坐标越界
- 首选池里的素材没标对应段位
- 七格画框没对齐
- 灌 5 倍字数时元素越出槽位

最后**用眼睛看一眼成品**。脚本查不出「难看」，只有眼睛能。
