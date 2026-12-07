# 直改 pptx

没有草稿的 pptx 用这里的东西改。直改的职责是**呈现层微调**：改既有元素的内容与呈现属性，
外加新增原生形状、文本框、线条和表格；**不做图表**——图表、连接线体系、整页重做设计走页面代码的**重建页**。
这条边界的来历见 [ADR-0007](../../docs/adr/0007-直改只做呈现层微调新增内容禁图表.md)。

两种做法都遵守同一条：**写到新文件，不改输入文件**。

下面命令里的 `<skill目录>` 指这个 skill 所在目录，也就是 SKILL.md 的上级目录。

## 找草稿

用户拿来一份已经做好的 pptx，先看它是不是本技能某次做的：在 `temp/*/final/` 下找内容完全相同的文件。

```bash
python3 -c "import glob,hashlib,sys; mine=hashlib.sha256(open(sys.argv[1],'rb').read()).digest(); print([f for f in glob.glob('temp/*/final/*.pptx') if hashlib.sha256(open(f,'rb').read()).digest()==mine])" <用户的 pptx>
```

列出了文件就回那个草稿目录改；空列表就走下面的直改。用户在 PowerPoint 里另存过的话哈希对不上，也走直改——
这时按草稿重转会盖掉他后来的改动。

## 看结构

```bash
python3 <skill目录>/scripts/pptx_edit.py dump <deck.pptx> [--page N]
```

输出长这样：

```
deck.pptx  3 页  画布 1280×720
## 第 1 页  版式 Blank
讲：先讲问题，再给做法。
- [0] (id=2) 文本框 @88,104 1104×62  52px/700 #12372A  「网关是流量的唯一入口」
- [1] (id=3) 图片 @88,300 336×260  4×2px 9f2c1a7b
- [2] (id=4) 组合 @88,400 800×200
  - [2.0] (id=5) 文本框 @120,440 300×40  28px/700 #12372A  「组里的标题」
```

- 坐标是 1280×720 画布上的 px，照着它写新页。
- 字号写 px（39pt 就是 52px），后面是字重（700 / 400）和颜色。
- 图片后面的 8 位十六进制是内容哈希，两张图靠它区分。

再把整份渲染成图看一遍（只渲要看的页更快）：

```bash
python3 <skill目录>/scripts/render_slides.py <deck.pptx> --outdir <目录> [--pages 23,31]
```

## 形状引用：三件套

每行形状有两个编号，用途不同：

| 写法 | 是什么 | 什么时候用 |
|---|---|---|
| `--shape 2` | 方括号里的**位置下标**（`enumerate(slide.shapes)`），**删改后会变** | 默认 |
| `--shape-id 4` | `(id=…)`，slide XML 里 `<p:cNvPr id>` 的值，页内唯一、**跨页重复** | 要稳定引用、或要在删别的形状之后还指向它 |
| `find` | 按文本定位，输出**全部**候选 | 知道内容、不知道编号 |

组合里的子形状写 `2.0`；`--shape-id` 对子形状同样有效。

**别手抄编号。** 按内容找：

```bash
python3 <skill目录>/scripts/pptx_edit.py find <deck.pptx> --text "写完再改" [--page N]
```

输出每一处候选的页码、位置下标、`shape_id` 和原文。0 命中直接报错，不猜；多命中时全部列出，自己挑。

## 改

```bash
# 改文字：只改单个 run 里的匹配，字体字号颜色都不动
python3 <skill目录>/scripts/pptx_edit.py replace-text <deck.pptx> --old 赋能 --new 帮助 --out <新文件>
#   --page N   只改这一页，可重复
#   --notes   连「讲」一起改

# 换图：位置、尺寸、裁剪都不动
python3 <skill目录>/scripts/pptx_edit.py replace-image <deck.pptx> --page 3 --shape 1 --image <图片> --out <新文件>

# 删页
python3 <skill目录>/scripts/pptx_edit.py delete <deck.pptx> --page 5 --page 7 --out <新文件>

# 换序：把每一页各写一次
python3 <skill目录>/scripts/pptx_edit.py reorder <deck.pptx> --order 3,1,2 --out <新文件>

# 插页：source 只能有一页；--at 省略则追加到末尾
python3 <skill目录>/scripts/pptx_edit.py insert <deck.pptx> --source <一页.pptx> --at 4 --out <新文件>
```

### 改几何与样式

下面这些命令都收 `--page N` 加 `--shape` / `--shape-id`，单位一律是 px（与 dump 一致）：

```bash
# 位置和尺寸
python3 <skill目录>/scripts/pptx_edit.py set-geom <deck.pptx> --page 31 --shape 8 --top 442 --out <新文件>
#   --left --top --width --height 至少给一个

# 颜色、字号、字体、粗细
python3 <skill目录>/scripts/pptx_edit.py set-style <deck.pptx> --page 31 --shape 8 \
     --color 12372A --size 40 --font "Noto Sans CJK SC" --bold 0 --out <新文件>
#   --run N   只改第几个 run（从 0 起，跨段落连续数）；省略则改全部
#   --font    同时写进 latin 和 ea，只写 latin 中文会落到回退字体上

# 把一个 run 按字符位置拆成两段，后半段单独上色
python3 <skill目录>/scripts/pptx_edit.py split-run <deck.pptx> --page 31 --shape 4 \
     --run 0 --at 7 --color C8442C --out <新文件>
#   后半段继承原 run 的字体名、字号、粗细，只有颜色不同
```

`set-geom` 对组合里的子形状按**页面坐标**换算，照 dump 里看到的值写就行。

### 新增形状

```bash
python3 <skill目录>/scripts/pptx_edit.py add-text <deck.pptx> --page 1 \
     --left 88 --top 600 --width 400 --height 40 --text "新增一行" \
     --size 24 --color 12372A --bold 1 --out <新文件>
#   --size 与 --color 必填：新加的形状不继承母版与主题的默认格式，不显式写就会和原页对不上
#   --text 里的换行落成新段落

python3 <skill目录>/scripts/pptx_edit.py add-shape <deck.pptx> --page 1 \
     --left 500 --top 600 --width 200 --height 40 --kind rect --line C8442C --fill FFF4E0 --out <新文件>
#   --kind rect / roundrect / oval；--line 必填；--fill 省略则不填色

python3 <skill目录>/scripts/pptx_edit.py add-table <deck.pptx> --page 1 \
     --left 88 --top 650 --width 400 --height 60 --rows 2 --cols 2 --data "方案,成本;A,低" --out <新文件>

python3 <skill目录>/scripts/pptx_edit.py add-connector <deck.pptx> --page 1 \
     --x1 100 --y1 100 --x2 300 --y2 100 --line 0A0A0A --out <新文件>

python3 <skill目录>/scripts/pptx_edit.py delete-shape <deck.pptx> --page 31 --shape 10 --out <新文件>
```

新增之后**必须渲图核对**，并在交付说明里单列新增了哪些元素。
**图表不在这条路上**：python-pptx 加图表要新增 `ppt/charts/chart1.xml`、rels 和内嵌 xlsx，
是唯一会带进新 package 部件的操作。要图表就写一页页面代码，生成后 `insert` 进来。

## 位图红线

**位图要么原样保留，要么整块用原生形状重画——别动像素。**

逐像素映射会破坏文字的抗锯齿边缘，渲出来发虚；也很难和相邻元素保持一致（少个框、底色偏色）。
要改位图里的文字或配色，就用原生文本框加矩形把那一块重画。
「半页位图加半页原生形状」这种状态不存在——它既不是原生页也不是铺图降级，
机器判断不出「这个图片形状该不该被重画」，只能靠人记。

## 并行改多页

**并行只用于只读勘察**：多个子代理各看各的页、只产出改法清单不改文件；改动由主线程串行落。
撞车的根源是多个写者——本次真实会话里两个代理各改同一页的一半，还有代理基于过期副本工作。
skill 里**没有合并命令**，也不做：`merge` 要搬 `slideN.xml` 连同 rels、media、notesSlide，
漏一个就掉图或掉讲，见 [ADR-0009](../../docs/adr/0009-并行只用于只读勘察改动一律串行.md)。

## 改多处：用库层，别发 N 条命令

`pptx_edit.py` 是可 import 的库。要改一页的多处时直接调它，一次开包、一次写回：

```python
import sys
sys.path.insert(0, "<skill目录>/scripts")
from pptx_edit import Deck, set_geom, set_style, split_run

deck = Deck.open_for_edit("in.pptx", "out.pptx")
ref = deck.shape(31, label="8")           # 或 deck.shape(31, shape_id=30)
set_geom(ref, top=442, height=30)
set_style(ref.shape, color="12372A", size=40)
split_run(deck.shape(31, label="4").shape, run=0, at=7, color="C8442C")
deck.save("out.pptx")
```

`Deck` 上还有 `slide(page)`、`find(text, pages)`；库函数有 `find_text`、`set_geom`、`set_style`、
`split_run`、`add_text`、`add_shape`、`add_table`、`add_connector`、`delete_shape`。
脚本覆盖不了的改动照这个模式写，改完存成新文件、渲染、给用户过目。

## 交付前

跑一遍机械体检，再看图自查：

```bash
python3 <skill目录>/scripts/check_deck.py <新文件> [--banned-words <词表>]
```

查什么、查不出什么见 [check-deck](check-deck.md)。

## 几条限制

- `--out` 指向输入文件会被拒绝。
- `replace-text` 遇到跨 run 的匹配（同一个词被拆在几个 run 里）只报告不改，stdout 里有一行「警告」。
  这时用 `split-run` 或 `set-style --run N` 处理那个 run。
- `insert` 只带形状、图片、超链接和「讲」；**源页有图表、SmartArt、音视频、嵌入对象时直接报错**。
  新页要用原生图表，就插不进去——这种页让用户在 PowerPoint 里补，或者整页重做。
- **底色带不过去**：`slide.background` 是幻灯片级属性，插入时不会跟着走。
  目标 deck 底色不是白的，新页第一件事是画一整页的色块
  （`ctx.layouts.background(slide, t, { fill: 'XXXXXX' })`），否则新页会跟周围对不上。
- 一处都没匹配到时脚本报错、不写文件。

## 重建页

要加图表、连接线体系，或者整页重做设计，写一页页面代码生成，再插到指定位置：

```bash
node <skill目录>/scripts/build_deck.mjs --workdir temp/<ts> --only 08 \
     --out temp/<ts>/final/slide-08.pptx
python3 <skill目录>/scripts/render_slides.py temp/<ts>/final/slide-08.pptx \
     --outdir temp/<ts>/preview
python3 <skill目录>/scripts/pptx_edit.py insert <deck.pptx> --source temp/<ts>/final/slide-08.pptx \
     --at 8 --out <新文件>
```

页面代码怎么写见 [build-slides](build-slides.md)。照目标 deck 现有风格写，
配色和字体从 `pptx_edit.py dump` 的输出里抄。
