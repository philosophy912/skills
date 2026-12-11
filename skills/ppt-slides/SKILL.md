---
name: ppt-slides
description: 做和改本地 .pptx 幻灯片：拷问提纲、逐页出图确认，交付原生可编辑的 pptx；也能直接改已经做好的 pptx。用户要做 PPT、改 PPT、调整某页时使用。
disable-model-invocation: true
---

# ppt-slides

把用户的提纲和内容做成可编辑的 .pptx，也改已经做好的 .pptx。用户出内容与判断，agent 出手艺。

全程只有一条规矩：**一页一稿一图**。每页先渲染成图给用户看，用户点头才做下一页；
改一页只重写那一页。中间用户随时插话，不用等一整叠做完。
来历见 [ADR-0002](../../docs/adr/0002-先出图逐页确认再转原生.md)；流程后来由
[ADR-0006](../../docs/adr/0006-PPT页面直接用PptxGenJS写.md) 改过——渲染器从浏览器换成了 LibreOffice，规矩没变。

页面用 JS 写，产物直接就是 pptx。渲染出来的 PNG 就是交付物本身。用户只有想法、没有提纲也一样走：从拷问开始。

## 两条入口

| 用户要什么 | 走哪条 |
|---|---|
| 做一份新的 | 「一、做新的」 |
| 改一份已经做好的 pptx | 「二、改已有的」 |

改已有的先找草稿：在 `temp/*/final/` 下找内容与用户这份 pptx 完全相同的文件（比 sha256，命令见
[edit-pptx](references/edit-pptx.md)「找草稿」）。

- 找到：回「一、做新的」改草稿。单页改动走「4. 逐页生产」；超过 3 页或全篇统一改动，按「二、改已有的」
  「3. 过目」的样张 + 整批流程走。
- 找不到：走「二、改已有的」。
- 两种情况都不反问用户要草稿。

## 依赖

```bash
node <skill目录>/scripts/ensure_deps.mjs
```

它把 `pptxgenjs` 装到 skill 目录的 `node_modules`，不碰全局环境。
渲染要 LibreOffice（soffice）和 poppler（pdftoppm），缺了 `render_slides.py` 会自己报错说明。

## 工作目录

开工先建 `temp/<时间戳>_<slug>/`：`outline.md`（页面清单）、`theme.mjs`、`layouts.mjs`、
`slides/`（每页一个 .mjs）、`preview/`、`figures/`、`final/`。
`theme.mjs` 和 `layouts.mjs` 从 `<skill目录>/templates/` 拷过来再改。中断后从这里捡起继续。

## 一、做新的

每一步的细节和完成标准见 [build-slides](references/build-slides.md)「做一份新的：六步」。

1. **拷问提纲**——一次问一个问题，问透场合、路线、每页带走什么、图从哪来；沉淀页面清单交用户确认。
2. **风格小样**——出 2–3 张一页样张让用户挑风格和字体，挑定后写进 `theme.mjs` / `layouts.mjs`。
3. **问答补内容**——按页面清单逐页问缺什么，答不上来的记「待定」，不替他编。
4. **逐页生产**——写一页 → 生成 → 渲染 → 读图自查 → **停下等用户点头**。这是主回路。
5. **整份过目**——全部点头后生成整份，问一句「就这版交付吗」，等明确答复。
6. **交付**——交 `final/deck.pptx`，说明三件事：还等着用户给的图、标着「待定」的内容、字体跨端替换的风险。

## 二、改已有的

没有草稿的 pptx 走这条；有草稿的整批改动也借用这里的「过目」和「写回」。
命令、形状引用和库层写法见 [edit-pptx](references/edit-pptx.md)。

1. **看结构**——`dump` 出每页形状、文字、字号、位置、讲，再渲染成图看一遍。只改用户点名的页和内容。
2. **改**——改文字 `replace-text`、换图 `replace-image`、删页换序 `delete` / `reorder`；
   改几何样式用 `set-geom` / `set-style` / `split-run`；新增形状用 `add-*`；按内容定位用 `find`。
   加页或整页重做（图表、连接线体系）写一页页面代码再 `insert`。**要改多处就 import 库层，一次开包一次写回。**
   所有改动写到工作目录里的新文件，不改用户的原文件。
3. **过目**——**改一页 → 只渲这一页（`--pages`）→ 看图 → 逐条对照用户诉求自查**。
   改动涉及 3 页以内逐页点头；超过 3 页先在 1–2 页上做样张，点头后整批改。
4. **写回**——跑一遍 `check_deck.py`（见 [check-deck](references/check-deck.md)），用户点头后覆盖原文件，
   覆盖前留一份 `<原文件名>.bak`。交付说明写三件事：改了哪些页、哪些页是整页重做的、哪些改动没做。

## 两条通则

- **位图要么原样保留，要么整块用原生形状重画，别动像素。** 逐像素映射会破坏抗锯齿，渲出来发虚，
  也很难和相邻元素保持一致。做法见 [edit-pptx](references/edit-pptx.md)「位图红线」。
- **并行只用于只读勘察**：多个子代理各看各的页、只产出改法清单；改动由主线程串行落。

## references

| 文件 | 讲什么 |
|---|---|
| [build-slides](references/build-slides.md) | 做新的六步细节、写页面的 API、字体、生成与看图 |
| [edit-pptx](references/edit-pptx.md) | 直改：形状引用三件套、全部命令、库层写法、位图红线、并行约定 |
| [check-deck](references/check-deck.md) | 交付前检查：查什么、查不出什么、阈值 |
| [craft](references/craft.md) | 设计手艺：反 AI 味、版式与文字规则、图规则、交稿前自查 |
| [design-seeds](references/design-seeds.md) | 配色与字体种子、字体候选、真模板文件 |
