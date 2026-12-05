# 草稿 HTML

草稿要同时给浏览器和转换器看，写法是受限的。转换器遇到写不了的东西会直接报错，
按报错改草稿，别绕过去——绕过去的结果是 pptx 和草稿对不上。

画布固定 1280×720（16:9）。`deck.css` 开头要有这两行：

```css
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:"Noto Sans CJK SC",sans-serif}
```

字体要用本机装了的，否则浏览器和 pptx 出来的字不一样。macOS 自带 Noto Sans CJK SC；
要衬线体用 Songti SC。

写法：

- 每个要显示的元素都绝对定位：`position:absolute` 加 `left`/`top`，单位 px。
  坐标相对最近的定位祖先；不写定位的容器是透明容器，自己不占位。
- `width`、`height`、`font-size`、`border`、`padding`、`margin` 都用 px。
- 底色写 `background` 或 `background-color`，纯色；圆角写 `border-radius`。
- 文字元素用 `h1`–`h6`、`p`、`li`、`span`；行内强调用 `<strong>`、`<em>`。
- 图片写 `<img src="../figures/x.png">`，本地文件，路径相对草稿文件。
- 讲稿写在 body 上：`<body data-notes="这页讲什么、怎么过渡">`。
  转 pptx 时进演讲者注释，不印在页面上（见 [ADR-0001](../../../docs/adr/0001-讲进演讲者注释.md)）。
- 写不了的东西：flex/grid 布局、transform、阴影、渐变、float。转换器会报错。

一个例子。位置和样式写在 `deck.css` 里，每页只改文字：

```html
<!doctype html>
<html><head><meta charset="utf-8"><link rel="stylesheet" href="../deck.css"></head>
<body data-notes="先讲问题，再给做法。">
  <h1 class="title">标题</h1>
  <div class="card" style="left:88px"><h2>小标题</h2><p>一段说明。</p></div>
</body></html>
```

## 渲染草稿

下面命令里的 `<skill目录>` 指这个 skill 所在目录，也就是 SKILL.md 的上级目录。

```bash
ego-browser nodejs -e 'const m = await import("file://<skill目录>/scripts/render_html_slides.mjs");
console.log(await m.renderSlides({ files: ["<绝对路径>/drafts/slide-03.html"], outdir: "<绝对路径>/preview" }));'
```

浏览器动作只走 ego-browser。

## 改稿

用户说「这页标题再大点」「这张图不要了」，改的是 `drafts/slide-03.html`（图在 `deck.css` 里就改 css），
改完重新渲染这一页再发。别的页不动。

## 把一页转成 pptx

给「二、改已有的」加页用：把这一页草稿单独转成一份只有一页的 pptx，再插进目标 deck。

```bash
python3 <skill目录>/scripts/html_slides_to_pptx.py drafts/slide-08.html --out final/slide-08.pptx
```
