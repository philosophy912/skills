# 写页面

页面用 JS 写，产物直接是 pptx。不走 HTML，不做翻译——pptx 里放什么，图里就是什么。

下面命令里的 `<skill目录>` 指这个 skill 所在目录，也就是 SKILL.md 的上级目录。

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
