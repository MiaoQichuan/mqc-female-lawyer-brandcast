# GitHub 开源操作指南

面向 **Windows + GitHub Desktop**（命令行 git 常连接超时，所以全走图形界面）。

---

## 第一步 · 建本地仓库

GitHub Desktop → **Create a New Repository on your local drive…**

| 字段 | 填什么 |
|---|---|
| Name | `mqc-female-lawyer-brandcast` |
| Local path | 和现有仓库同一个父目录，比如 `D:\GitHub` |
| Description | 先留空，第四步统一填 |
| Initialize with a README | **不勾**（仓库自带 README.md，勾了会冲突） |
| Git ignore | **None**（自带 .gitignore） |
| License | **None**（自带 LICENSE） |

点 Create repository。它会生成 `D:\GitHub\mqc-female-lawyer-brandcast`，
里面只有一个隐藏的 `.git` 文件夹。

## 第二步 · 把文件放进去

解压 `mqc-female-lawyer-brandcast.zip`，把里面 `mqc-female-lawyer-brandcast\` **的内容**
（不是那层文件夹本身）全部复制到刚创建的目录。

复制完检查一下根目录应该长这样（六个文件 + 六个文件夹）：

```
.gitignore   AUTHOR.md   CHANGELOG.md   LICENSE   README.md   SKILL.md
assets/   docs/   examples/   references/   scripts/   tests/
```

## 第三步 · 提交前核对

回到 GitHub Desktop，Changes 里会出现一百多个文件。**先核对这四件事再提交**：

1. **素材有没有进来** — 在 Changes 上方的搜索框输入 `characters`，
   应该看到 `assets/characters-f/` 53 个（真实形象）和 `assets/characters/` 53 个（占位图）。
   **两边都要有** —— 占位图缺了，别人克隆下来 manifest 指向空文件
2. **`.private` 不在列表里** — 搜 `private`，应该搜不到。那是本地私有版标记
3. **`assets/brand/` 里没有头像照片** — `.gitignore` 已挡，确认一下
4. **`out/`、`layout.json`、`.mqc-usage.json` 不在列表里** — 都是运行时产物

Summary 填 `初始提交：v1.0.0`，点 **Commit to main**。

## 第四步 · 发布到 GitHub

点 **Publish repository**。

- Name 保持 `mqc-female-lawyer-brandcast`
- Description 填下面「Description」一节的中文版
- **取消勾选 "Keep this code private"** —— 勾着就不是开源了

发布后浏览器打开仓库，右上齿轮（About 旁边）填 Topics 和 Website。

## 第五步 · 补仓库门面

在 GitHub 网页上：

1. **About → Topics** — 粘下面那 20 个
2. **Settings → General → Social preview → Upload an image** —
   选 `docs/social-preview.png`（已按 1280×640 做好）
3. **Releases → Create a new release** — Tag `v1.0.0`，正文见下面一节

## 第六步 · 验证别人能用

**这一步别省。** 换个目录，用 GitHub Desktop 的
**Clone a repository from the Internet…** 把自己刚发布的仓库克隆下来，然后在那个目录跑：

```
python scripts\doctor.py
python tests\run_checks.py
```

两条都过，才说明推上去的东西是完整的。**在原目录跑不算** ——
原目录有那些被 .gitignore 挡掉的文件，测不出「克隆下来缺东西」这类问题。

---

# 仓库设置清单

开源时照这份填。改动请同步 README。

## 仓库名

```
mqc-female-lawyer-brandcast
```

## Description（仓库简介，260 字符内）

中文版：

```
女律师 IP 形象内容工作台 · Claude Skill。内置 53 张形象素材，输入一段法律内容，输出朋友圈九宫格 / 小红书 3:4 / 公众号封面与插图 / 长图。版面位置写死不溢出，配图按语义匹配，法条走可插拔 MCP 核实。
```

英文版（如需双语）：

```
A Claude Skill that turns legal content into publish-ready image sets — WeChat Moments 3x3, Xiaohongshu 3:4, WeChat Official Account covers & inline art. 53 built-in character assets, fixed layout slots, semantic asset matching, pluggable legal-citation verification.
```

## Topics（GitHub 最多 20 个）

```
claude-skill
agent-skill
anthropic
ai-agent
mcp
legal-tech
legaltech
chinese-law
legal-content
content-automation
social-media
wechat
xiaohongshu
image-composition
typography
chinese-typography
pillow
design-system
brand-identity
lawyer
```

## Website

留空，或填你的公众号 / 个人站。

## About 区勾选

- [x] Releases
- [ ] Packages
- [x] Deployments —— 不需要，取消勾选
- [x] Issues
- [ ] Discussions —— 看你想不想接社区提问
- [ ] Wiki —— 文档已在 `references/`，不需要

## Social preview 图

用 `docs/social-preview.png`（1280×640，已按 GitHub 要求做好）。
不要直接用 `hero.png`——那是竖版 1760×2060，分享时会被裁掉大半。

## 首个 Release

- Tag: `v1.0.0`
- Title: `v1.0.0 — 首个公开版本`
- 正文：从 `CHANGELOG.md` 摘 v10 那一节，重点写三条——
  53 张形象素材随代码开源、五种输出形态、R1–R14 校验规则

## README 里的图

| 文件 | 用途 | 重新生成 |
|---|---|---|
| `docs/hero.png` | README 顶部效果图 | `scripts/make_hero.py` |
| `docs/gallery-characters.png` | 形象素材展示 | `scripts/make_gallery.py` |
| `docs/social-preview.png` | GitHub 分享卡 1280×640 | `scripts/make_social.py` |

三张都是**派生物**，别手工改图。改了素材或版式引擎之后：

```bash
for f in examples/*.json; do
  python3 scripts/compose.py $f -o /tmp/sh_$(basename $f .json)
done
python3 scripts/make_gallery.py
python3 scripts/make_hero.py
python3 scripts/make_social.py
```

**效果图里的成品是真出的**，不是设计稿——版式退化了效果图会跟着难看，这是有意的。

## 发布前最后检查

```bash
python3 scripts/doctor.py        # 环境与素材完整性
python3 tests/run_checks.py      # 187 项，含开源就绪检查
```

`tests/run_checks.py` 里的 `test_opensource_ready` 会验：LICENSE 区分两套素材授权、
`.gitignore` 挡住未开源素材与出图产物、README 说明了授权与免责、
`theme.yaml` 的身份字段是占位值（不是你的真实身份）。

**确认 `.private` 不在仓库里**——那是本地私有版的标记，`.gitignore` 已挡。
