# 写页面

页面用 JS 写，产物直接是 pptx。不走 HTML，不做翻译——pptx 里放什么，图里就是什么。

下面命令里的 `<skill目录>` 指这个 skill 所在目录，也就是 SKILL.md 的上级目录。

## 做一份新的：六步

SKILL.md 只留骨架，细节在这里。全程守着**一页一稿一图**：每页先渲染成图给用户看，点头才做下一页。

### 1. 拷问提纲

像 grilling 一样拷问用户的提纲与内容，**一次问一个问题**，问到这些问题都有答案：

- 这场分享多长、什么场合、听众是谁、技术水平如何
- 整场路线：观众从哪里出发、到哪里结束
- 每一页让观众带走什么；哪页承重、哪页可删
- 每页的图从哪来（见 [craft](craft.md)「图规则」）
- 哪些内容吃不准，需要用户补

用户说「别问了，直接做」就停，假设写进页面清单。

拷问完沉淀**页面清单**：每页四样——结论式标题、图（注明来源：用户提供 / agent 画 / 占位）、
要点（短语）、讲（演讲者注释：这页讲什么、怎么过渡）。交用户确认；结构问题在这一步拦住。

完成标准：五类问题都有答案或用户叫停；页面清单经用户确认。

### 2. 风格小样

默认先出 2–3 个**风格小样**：拿一页典型内容，按不同风格各排一版给用户挑。
小样就是真实页面，出图方式跟后面每一页一样。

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
不要模板脸，也不要 AI 味：哪些元素该删、版式怎么排，见 [craft](craft.md)。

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

主回路。一次一页，顺序固定：

1. 写 `slides/03-flow.mjs`（文件名带页码）。新页照页面清单写；改页只改这一页，不碰别的文件。
2. 生成这一页：`build_deck.mjs --workdir temp/<ts> --only 03 --out temp/<ts>/final/slide-03.pptx`
3. 渲染成图：`render_slides.py` 渲这一页到 `temp/<ts>/preview`
4. 读这张 PNG，顺带自查：文字有没有溢出、对齐歪没歪、有没有互相遮挡、中文有没有断在奇怪的地方，
   以及有没有 AI 味（见 [craft](craft.md)）。
5. 图已经在对话里了，补一句话说清这页要讲什么。
6. **停下等回复**。用户点头 → 做下一页；用户说哪里不对 → 只改这一页，回到第 2 步。

用户没说好之前不做下一页。宁可慢，也不要做完一叠再让人返工。

完成标准：每一页都有用户点头的渲染图；「待定」项都记在页面清单里。

### 5. 整份过目

全部页面点头之后，把整份生成出来再过一遍眼（命令见下面「生成和看图」）。
给用户看整份的图，问一句「就这版交付吗」，等用户明确说可以再收尾。
用户这时提改动，就回「4. 逐页生产」改那一页，改完重新确认。

完成标准：用户看过整份渲染图并明确说可以。

### 6. 交付

交 `final/deck.pptx`。交付说明写三件事：哪些图还等着用户给、
哪些内容标着「待定」、字体有没有跨端替换的风险。

完成标准：三件事都写进了交付说明。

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

`theme.mjs` 和 `layouts.mjs` 从 `<skill目录>/templates/` 拷过来再改。改坏了就重新拷。

## 一页长什么样

每页一个文件，文件名两位数字开头：`01-cover.mjs`、`02-flow.mjs`。**数字不补零，排序会乱。**

```js
export function draw(slide, t, ctx) {
  ctx.layouts.flow(slide, t, {
    title: '新路线只做一遍活',
    steps: [
      { label: '写页面', note: 'slides/03.mjs' },
      { label: '生成 pptx', note: 'build_deck.mjs' },
      { label: '交付', note: '原生可编辑', emphasis: true },
    ],
  });
}

export const notes = '这页讲什么、有什么保留、可能被问什么。';
```

- `draw(slide, t, ctx)` 必须导出。`t` 是主题，`ctx` 是工具箱。
- `notes` 可选，写进演讲者注释，不印在页面上。
- 页面之间互不相识，改一页只改这一个文件。

## ctx 里有什么

| 字段 | 是什么 |
|---|---|
| `ctx.layouts` | 常用版式：`cover` `bullets` `twoColumn` `flow` `bigNumber` `chart` `text` `panel` `rule` |
| `ctx.shapes` | PptxGenJS 的形状名，如 `RECTANGLE` `OVAL` `LINE` `RIGHT_ARROW` |
| `ctx.charts` | PptxGenJS 的图表类型，如 `BAR` `LINE` `PIE` `DOUGHNUT` |
| `ctx.px(v)` | px 转英寸（÷96） |
| `ctx.pt(v)` | px 转 pt（×0.75） |

## 常用版式

版式跟着内容走——并列才并排，因果才流程，层级才树。**不要每页都是三张卡。**

```js
ctx.layouts.cover(slide, t, { title, subtitle, meta });
ctx.layouts.bullets(slide, t, { title, items: ['短语', '短语'] });
ctx.layouts.twoColumn(slide, t, { title, left: { heading, items }, right: { heading, items } });
ctx.layouts.flow(slide, t, { title, steps: [{ label, note, emphasis }] });
ctx.layouts.bigNumber(slide, t, { title, number, unit, caption });
ctx.layouts.chart(slide, t, { title, type: ctx.charts.BAR, data, caption });
```

版式不够用就自己拼，用 `ctx.layouts.text` / `panel` / `rule` / `background` 和
`slide.addShape` / `addTable`。

`background` 画的是一整页色块。`slide.background` 是幻灯片级属性，**插页到已有 deck 时带不过去**，
那种场景用这个代替。

## 坐标和单位

画布固定 **1280×720 px**（= 13.333 × 7.5 英寸，16:9）。所有位置尺寸按 px 写，转换交给 `ctx.px()`。

```js
slide.addText('标题', {
  x: ctx.px(88), y: ctx.px(96), w: ctx.px(1104), h: ctx.px(62),
  fontSize: ctx.pt(60),          // 字号按 px 写，pt 换算交给 ctx.pt()
  bold: true, color: '1F2328', fontFace: 'SimHei',
  margin: 0,                     // 写 0 才和 px 坐标对齐
  wrap: true, valign: 'top',
});
```

几条硬约定：

- **颜色写 `RRGGBB`，不带 `#`。**
- **`margin: 0`**，否则 PptxGenJS 的默认内边距会让文字比坐标低几个像素。
- **文本框不会自动缩字**。宁可把框给宽给高，也不要指望它自适应——文字溢出框外是可见的，出图时看得见。
- 页面四周至少留 88px，元素之间至少 40px。

## 能做的图

| 要什么 | 怎么做 | 可编辑 |
|---|---|---|
| 文字 | `slide.addText` | 是 |
| 色块、圆角块 | `slide.addShape(ctx.shapes.RECTANGLE, {...})` | 是 |
| 圆、箭头等形状 | `ctx.shapes` 里还有 `OVAL` `RIGHT_ARROW` 等 | 是 |
| 连接线 | `ctx.shapes.LINE`，加 `endArrowType: 'triangle'` | 是 |
| 表格 | `slide.addTable(rows, {...})` | 是 |
| 图表 | `slide.addChart(ctx.charts.BAR, data, {...})` | 是 |
| 图片 | `slide.addImage({ path: 'figures/x.png', ... })` | 是（是位图） |

**流程图优先用原生形状和箭头**，不要贴图——贴进去的那块就不能改了。

## 字体

主题里四个字段：

| 字段 | 是什么 |
|---|---|
| `font.title` | 标题的西文字体 |
| `font.body` | 正文的西文字体 |
| `font.latin` | 整页纯西文时用 |
| `font.cjk` | **中文部分实际用的东亚字体** |

PptxGenJS 的 `fontFace` 会把同一个字体名同时写进 `<a:latin>` 和 `<a:ea>`。问题是
Georgia、Menlo、Arial Black 这些西文字体**本身没有中文字形**——`<a:ea>` 指着它们，
中文就渲染成豆腐块（Menlo 和 Arial Black 实测会；Georgia 会回退到系统字体，
但回退到什么字体、换台机器还回不回退，都不归你管）。

所以 `build_deck.mjs` 生成完会自动跑一遍 `scripts/set_ea_fonts.py`，把每个 run 的
`<a:ea>` 改成 `font.cjk`，`<a:latin>` 保持不动。于是「Georgia 标题 + 中文」是
Georgia 配黑体，不靠渲染器回退，Windows 和 macOS 上是同一套。

想手动跑：

```bash
python3 <skill目录>/scripts/set_ea_fonts.py <deck.pptx> --cjk SimHei --in-place
```

`--cjk` 可以写逗号分隔的多个字体，按页序一一对应。

**预览里的中文可能和 PowerPoint 里不完全一样。** `<a:ea>` 是标准 OOXML，PowerPoint 一定照它渲染；
但 LibreOffice 对它的处理不稳定（实测有的加粗状态下生效、有的不生效）。所以：

- 版式问题（溢出、遮挡、换行）看预览图，那是对的；
- 中文字体的具体长相，以 PowerPoint 里的为准；
- **含中文的文本框，`fontFace` 直接写中文字体**，别指望靠 `<a:ea>` 在预览里看出效果。

候选清单和跨端说明见 [design-seeds](design-seeds.md)「字体候选」。

## 生成和看图

```bash
# 全量
node <skill目录>/scripts/build_deck.mjs --workdir temp/<ts> --out temp/<ts>/final/deck.pptx

# 只出一页（改稿用）
node <skill目录>/scripts/build_deck.mjs --workdir temp/<ts> --only 03 \
     --out temp/<ts>/final/slide-03.pptx
```

出图（LibreOffice 转 PDF 再转 PNG）：

```bash
python3 <skill目录>/scripts/render_slides.py temp/<ts>/final/deck.pptx --outdir temp/<ts>/preview
```

单页就渲染单页：

```bash
python3 <skill目录>/scripts/render_slides.py temp/<ts>/final/slide-03.pptx \
     --outdir temp/<ts>/preview
```

整份里只看某几页时用 `--pages`（PDF 那一步仍要整份转，省的是 PNG 光栅化）：

```bash
python3 <skill目录>/scripts/render_slides.py temp/<ts>/final/deck.pptx \
     --outdir temp/<ts>/preview --pages 23,31
```

渲染出来的 PNG **就是交付的 pptx 渲出来的**，用户看到什么就是最后拿到什么。

## 改稿

用户说「这页标题再大点」「这张图不要了」，改 `slides/03.mjs`（样式在 `theme.mjs` /
`layouts.mjs` 里就改那里），改完重新生成、重新渲染这一页再发。别的页不动。

## 依赖

第一次用先跑：

```bash
node <skill目录>/scripts/ensure_deps.mjs
```

它会把 `pptxgenjs` 装到 skill 目录的 `node_modules`，不碰全局环境。
