---
name: ppt-slides
description: 做和改本地 .pptx 幻灯片：拷问提纲、逐页出图确认，交付原生可编辑的 pptx；也能直接改已经做好的 pptx。用户要做 PPT、改 PPT、调整某页时使用。
---

# ppt-slides

把用户的提纲和内容做成可编辑的 .pptx，也改已经做好的 .pptx。用户出内容与判断，agent 出手艺。

全程只有一条规矩：**一页一稿一图**。每页先渲染成图给用户看，用户点头才做下一页；
改一页只重写那一页。中间用户随时插话，不用等一整叠做完。
这条规矩的来历见 [ADR-0002](../../docs/adr/0002-先出图逐页确认再转原生.md)。
流程本身后来由 [ADR-0006](../../docs/adr/0006-PPT页面直接用PptxGenJS写.md) 改过——
渲染器从浏览器换成了 LibreOffice，「先出图逐页确认」这条没变。

页面用 JS 写，产物直接就是 pptx。渲染出来的 PNG 就是交付物本身——
没有「草稿 → 翻译成 pptx」这一层，也就没有翻译不出来的部分。
写法见 [build-slides](references/build-slides.md)。

用户只有想法、没有提纲也一样走：从拷问开始。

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

开工前跑一次，缺什么装什么：

```bash
node <skill目录>/scripts/ensure_deps.mjs
```

它把 `pptxgenjs` 装到 skill 目录的 `node_modules`，不碰全局环境。
渲染要 LibreOffice（soffice）和 poppler（pdftoppm），缺了 `render_slides.py` 会自己报错说明。

## 工作目录

开工先建 `temp/<时间戳>_<slug>/`：

```
outline.md      页面清单
theme.mjs       字体、配色、字号、间距
layouts.mjs     常用版式
slides/         每页一个 .mjs
preview/        渲染出来的图，给用户看
figures/        图片素材
final/          交付的 pptx
```

`theme.mjs` 和 `layouts.mjs` 从 `<skill目录>/templates/` 拷过来再改，改坏了重新拷。

页面文件名用两位数字：`01-cover.mjs`、`02-flow.mjs`。生成时按文件名顺序拼页，
数字不补零，排序会乱。

中断后从这里捡起继续。

## 一、做新的

### 1. 拷问提纲

像 grilling 一样拷问用户的提纲与内容，**一次问一个问题**，问到这些问题都有答案：

- 这场分享多长、什么场合、听众是谁、技术水平如何
- 整场路线：观众从哪里出发、到哪里结束
- 每一页让观众带走什么；哪页承重、哪页可删
- 每页的图从哪来（见 [craft](references/craft.md)「图规则」）
- 哪些内容吃不准，需要用户补

用户说「别问了，直接做」就停，假设写进页面清单。

拷问完沉淀**页面清单**：每页四样——结论式标题、图（注明来源：用户提供 / agent 画 / 占位）、
要点（短语）、讲（演讲者注释：这页讲什么、怎么过渡）。交用户确认；结构问题在这一步拦住。

完成标准：五类问题都有答案或用户叫停；页面清单经用户确认。

### 2. 风格小样

默认先出 2–3 个**风格小样**：拿一页典型内容，按不同风格各排一版给用户挑。
小样就是真实页面，出图方式跟后面每一页一样（见 [build-slides](references/build-slides.md)「生成和看图」）。

**字体也是要挑的**，不是 agent 替他定。先看候选：

```bash
node <skill目录>/scripts/font_candidates.mjs --list --out temp/<ts>/fonts.md
```

里面分两档：A 档是 macOS 和 Windows 都自带的同名西文字体；B 档是中文，写 Windows 家族名，
macOS 端靠系统替换成 Songti SC / Heiti SC / Kaiti SC。

再出样张，让用户看图挑：

```bash
node <skill目录>/scripts/font_candidates.mjs --demo temp/<ts>/font-demo
python3 <skill目录>/scripts/render_slides.py temp/<ts>/font-demo/font-demo.pptx \
     --outdir temp/<ts>/font-demo/preview
```

技术类底子，但每场要随主题变——配色、字体气质、版式母题换着来。
不要模板脸，也不要 AI 味：哪些元素该删、版式怎么排，见 [craft](references/craft.md)。

用户挑定后，把字体写进 `theme.mjs`，把定下的版式写进 `layouts.mjs`。后面每页只改文字和位置。

完成标准：用户挑定一个风格和一套字体，`theme.mjs` 已写好。

### 3. 问答补内容

按页面清单逐页过一遍：这一页还缺什么内容，变成一个具体问题问用户。

- 一次问一个问题，按页面清单顺序推进。
- 用户答不上来的记「待定」，留空，不替他编。
- 自己能查到的事实自己查，只把需要用户判断的留给他。
- 给了输入材料（文档、聊天记录）的，先从材料提取答案，材料里没有的才问。

完成标准：页面清单每一页的内容要么有用户提供或确认的答案，要么明确标为「待定」。

### 4. 逐页生产

这是主回路。一次一页，顺序固定：

1. 写 `slides/03-flow.mjs`（文件名带页码）。新页照页面清单写；改页只改这一页，不碰别的文件。
2. 生成这一页：
   ```bash
   node <skill目录>/scripts/build_deck.mjs --workdir temp/<ts> --only 03 \
        --out temp/<ts>/final/slide-03.pptx
   ```
3. 渲染成图：
   ```bash
   python3 <skill目录>/scripts/render_slides.py temp/<ts>/final/slide-03.pptx \
        --outdir temp/<ts>/preview
   ```
4. 读这张 PNG，顺带自查：文字有没有溢出、对齐歪没歪、有没有互相遮挡、中文有没有断在奇怪的地方，
   以及有没有 AI 味（见 [craft](references/craft.md)）。
5. 图已经在对话里了，补一句话说清这页要讲什么。
6. **停下等回复**。用户点头 → 做下一页；用户说哪里不对 → 只改这一页，回到第 2 步。

用户没说好之前不做下一页。宁可慢，也不要做完一叠再让人返工。

完成标准：每一页都有用户点头的渲染图；「待定」项都记在页面清单里。

### 5. 整份过目

全部页面点头之后，把整份生成出来再过一遍眼：

```bash
node <skill目录>/scripts/build_deck.mjs --workdir temp/<ts> --out temp/<ts>/final/deck.pptx
python3 <skill目录>/scripts/render_slides.py temp/<ts>/final/deck.pptx --outdir temp/<ts>/preview
```

给用户看整份的图，问一句「就这版交付吗」，等用户明确说可以再收尾。
用户这时提改动，就回「4. 逐页生产」改那一页，改完重新确认。

完成标准：用户看过整份渲染图并明确说可以。

### 6. 交付

交 `final/deck.pptx`。交付说明写三件事：哪些图还等着用户给、
哪些内容标着「待定」、字体有没有跨端替换的风险。

完成标准：三件事都写进了交付说明。

## 二、改已有的

没有草稿的 pptx 走这条；有草稿的整批改动也借用这里的「过目」和「写回」。命令和现场代码写法见 [edit-pptx](references/edit-pptx.md)。

### 1. 看结构

先 `dump` 出每页的形状、文字、字号、位置、讲（演讲者注释），再把整份渲染成图看一遍，两边对上再动手。
只改用户点名的页和内容，不顺手重排别的。

### 2. 改

| 改动 | 做法 |
|---|---|
| 改文字 | `replace-text`；跨 run 的匹配脚本只报告，现场写 python-pptx 改那个 run |
| 换图 | `replace-image` |
| 删页、换序 | `delete`、`reorder` |
| 加页、改版式 | 照该 deck 现有风格写一页 `slides/NN-xxx.mjs`，用 `build_deck.mjs --only` 生成一页 pptx，再 `insert` 插到指定位置 |
| 改配色、字体 | 现场写 python-pptx 代码 |

所有改动都写到工作目录里的新文件，不改用户的原文件。

### 3. 过目

- 改动涉及 3 页以内：逐页渲染成图，发给用户点头。
- 超过 3 页或全篇统一改动：先在 1–2 页上做样张，用户点头后整批改；改完交整份渲染总览图和改动清单。

完成标准：用户对改动后的图点头。

### 4. 写回

用户点头后覆盖原文件，覆盖前留一份 `<原文件名>.bak`。有草稿目录的，同步更新 `outline.md`（页面清单）。

交付说明写三件事：改了哪些页、哪些页是整页重做的、哪些改动没做（脚本带不走的对象）。
