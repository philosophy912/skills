# 直改 pptx

没有草稿的 pptx 用这里的东西改。脚本只做常见且能保住原格式的改动，其余现场写 python-pptx 代码。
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
- [0] 文本框 @88,104 1104×62  52px/700 #12372A  「网关是流量的唯一入口」
- [1] 图片 @88,300 336×260  4×2px 9f2c1a7b
- [2] 组合 @88,400 800×200
  - [2.0] 文本框 @120,440 300×40  28px/700 #12372A  「组里的标题」
```

- 坐标是 1280×720 画布上的 px，照着它写新页。
- 字号写 px（39pt 就是 52px），后面是字重（700 / 400）和颜色。
- 图片后面的 8 位十六进制是内容哈希，两张图靠它区分。
- 方括号里的编号就是 `--shape` 要填的；`2.0` 是组合里的子形状。

再把整份渲染成图看一遍：

```bash
python3 <skill目录>/scripts/render_slides.py <deck.pptx> --outdir <目录>
```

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

新页不是从目标 deck 里复制，是单独写一页生成出来的：

```bash
node <skill目录>/scripts/build_deck.mjs --workdir temp/<ts> --only 08 \
     --out temp/<ts>/final/slide-08.pptx
python3 <skill目录>/scripts/render_slides.py temp/<ts>/final/slide-08.pptx \
     --outdir temp/<ts>/preview
```

页面代码怎么写见 [build-slides](build-slides.md)。照目标 deck 现有风格写，
配色和字体从 `pptx_edit.py dump` 的输出里抄。

几条限制：

- `--out` 指向输入文件会被拒绝。
- `replace-text` 遇到跨 run 的匹配（同一个词被拆在几个 run 里）只报告不改，stdout 里有一行「警告」。
- `insert` 只带形状、图片、超链接和「讲」；**源页有图表、SmartArt、音视频、嵌入对象时直接报错**。
  新页要用原生图表，就插不进去——这种页让用户在 PowerPoint 里补，或者整页重做。
- **底色带不过去**：`slide.background` 是幻灯片级属性，插入时不会跟着走。
  目标 deck 底色不是白的，新页第一件事是画一整页的色块
  （`ctx.layouts.background(slide, t, { fill: 'XXXXXX' })`），否则新页会跟周围对不上。
- 一处都没匹配到时脚本报错、不写文件。

## 现场写 python-pptx

脚本覆盖不了的改动照这个模式写，改完存成新文件、渲染、给用户过目。

```python
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Pt

prs = Presentation("in.pptx")
slide = prs.slides[2]  # 第 3 页，下标从 0 起
run = slide.shapes[0].text_frame.paragraphs[0].runs[0]
run.text = "新文字"  # 只改 text，格式不动
slide.notes_slide.notes_text_frame.text = "新讲稿"
prs.save("out.pptx")
```

跨 run 的文字：新文字放进第一个 run，后面的清空。

```python
runs = slide.shapes[0].text_frame.paragraphs[0].runs  # 「赋」+「能」
runs[0].text = "帮助"
runs[1].text = ""
```

改配色、字体：逐个 run 设 font，形状先判断 `has_text_frame`。

```python
for shape in slide.shapes:
    if not shape.has_text_frame:
        continue
    for paragraph in shape.text_frame.paragraphs:
        for run in paragraph.runs:
            run.font.color.rgb = RGBColor.from_string("12372A")
            run.font.size = Pt(39)
```
