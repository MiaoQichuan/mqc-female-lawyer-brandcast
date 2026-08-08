---
name: 作者名片
skill: mqc-female-lawyer-brandcast
project: 女律师 IP 形象内容工作台 · Female Lawyer Brandcast
version: 1.0.0
last_updated: 2026-08-08
---

<p align="center">
  <img src="assets/logo-f.png" width="96" alt="女律师 IP 形象内容工作台 Female Lawyer Brandcast"/>
</p>

<h1 align="center">女律师 IP 形象内容工作台 · Female Lawyer Brandcast</h1>
<p align="center"><b>一套风格，播成多种内容 · One Style, Every Format</b></p>

---

本 skill（`mqc-female-lawyer-brandcast`）把一段法律内容变成成套图文——**朋友圈九宫格、
小红书 3:4、公众号封面与正文插图、竖版长图**。内置 53 张女律师 IP 形象素材，
形象与版式都是常量，内容形态是变量。

它不生成图片。它做三件事：**把内容拆成固定结构、把素材按语义匹配到位置、
把法条核实做成会失败的检查。**

---

## 作者

<!-- 头像文件不随代码分发，见 assets/brand/README.md。缺文件时这一行不显示图，不影响其余内容。 -->
<img src="assets/brand/miaoqichuan-avatar.png" width="88" align="right" alt="缪奇川"/>

**缪奇川　MIAO QICHUAN**
律师 · 法律 AI 博主 · 讲师 · 畅销书作者

北京执业律师 · 朝阳律协海商海事法专业委员会委员 · 中国政法大学知识产权研究院研究员 ·
亚太国际仲裁院（APIAC）国际仲裁调解员 · iCourt 法律 AI 研究院特聘专家顾问 ·
《法律人养虾手册》作者。

---

## 方法论

法律人的 AI 工具，不该是一条提示词，而应是一个**工作系统**。本项目遵循三条原则：

- **场景极度垂直** · 只做一件事——把法律内容变成能直接发布的成套图文；
- **SOP 极度精简** · 每一步判断都有明确规则、可复现结果，弱模型也能稳；
- **交付极度优雅** · 输出看起来像专业设计的版面，而非模板套出来的图。

落到"图"上就是：**模型只产语义，脚本负责像素。** 你产出的是 `plan.json`——
说清每一节讲什么、用哪个段位、配哪张素材；所有空间布局由脚本计算。
这条分工带来两个结果：出图是确定性的（同一份 plan 永远出同一套图），
以及排版问题可以被机器检查。

具体到三层约束：

- **结构** · 任何法律问题都拆进固定七段——场景、结论、要件、依据、误区、例外、行动。
  顺序写死，不因内容而变；
- **版面** · 所有元素落在预定义槽位。文字塞不进就缩字号、缩到下限就截断，
  **绝不越界**。字数上限是硬约束，规矩说了算不是字数说了算；
- **内容** · 法条不准凭记忆写。走可插拔的法律 MCP 取证，
  **已废止的法、走样的规范用语、绝对化承诺、未脱敏的案例**——每一类都有对应的检查会 FAIL。

视觉只有一条主张——**克制的灰阶 + 唯一深红重点**（`#991B1B`，与本系列 LOGO 同源），
秩序感来自对齐、留白、层级，不靠装饰。

---

## 同系列

- [`mqc-litigation-visual-redraw`](https://github.com/MiaoQichuan/mqc-litigation-visual-redraw)
  · 新诉讼可视化 —— 把凌乱或「AI 味」的诉讼图重画为可直接进诉讼材料的图

两个项目共用同一套视觉语言（奇川风），也共用同一条工程路径：
**确定性脚本 + 可复跑的回归断言 + 明确的能力圈**。

---

## 联系

- **公众号**：奇川律师
- **GitHub**：[@MiaoQichuan](https://github.com/MiaoQichuan)
- **邮箱**：miaoqichuan@hotmail.com

---

<p align="center"><b>一套风格，播成多种内容 · One Style, Every Format</b><br/>
女律师 IP 形象内容工作台 Female Lawyer Brandcast · 缪奇川 出品 · v1.0.0</p>
