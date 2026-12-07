# 设计种子

做 PPT 时的配色、字体和版式参考。每场按主题换一套，不要模板脸。

这些是**设计要点，不是可编辑的模板文件**——渐变、装饰形状那类效果不值得追，
只取它的配色和排版气质，页面自己画。

## 配色与字体

| 种子 | 气质 | 配色 | 原模板字体 | 页数 | 适合什么场合 | SlidesCarnival |
|---|---|---|---|---|---|---|
| agile-release-plan | 中性企业 / 淡紫点缀 / 规划看板 | 浅灰 #F2F2F2、深褐 #4A433C、淡紫 #E9E1FF | 标题 Roboto Bold；正文 Roboto Regular | 14 | 发布评审、项目状态汇报等正式场合 | [详情页](https://www.slidescarnival.com/template/agile-release-plan/343553) |
| change-management-process-flow-diagrams | 深绿薄荷 / 柔和流程 / 圆角色块 | 深绿 #00463F、薄荷 #DEFFED、粉彩 #FFDEDE #DEEDFF #F9FFDE | 标题 Barlow Bold；正文 Barlow Regular | 7 | 变更管理、流程培训等以流程图为主的场合 | [详情页](https://www.slidescarnival.com/template/change-management-process-flow-diagrams-2/331002) |
| cloud-computing-seminar | 黑红编辑风 / 高对比 / 硬朗 | 黑 #000000、白 #FFFFFF、橘红 #FE2E00 | 标题 Lora；正文 Open Sans Condensed | 15 | 技术科普、分享会等需要强视觉记忆点的场合 | [详情页](https://www.slidescarnival.com/template/cloud-computing-seminar-slides/333044) |
| cybersecurity-awareness-training | 米黄极简 / 衬线标题 / 培训讲义 | 淡黄 #FFF5BE、炭黑 #2A2A2A、白 #FFFFFF | 标题 Forum；正文 DM Sans | 17 | 内部安全意识培训、合规宣讲等长内容场合 | [详情页](https://www.slidescarnival.com/template/cybersecurity-awareness-training/343525) |
| product-data-visualization | 奶油底 / 高饱和点缀 / 数据故事 | 奶油 #FFF8F4、炭黑 #1A1A1A、紫 #7902FE、橙 #FEA73A | 标题 Noto Sans Bold；正文 Noto Sans Regular | 16 | 产品数据复盘、增长汇报等指标叙事场合 | [详情页](https://www.slidescarnival.com/template/product-data-visualization/343536) |
| sprint-planning | 大地色复古 / 温和 / 手作感 | 米白 #FFF9E5、橄榄 #8C8662、深棕 #683226、深青 #213737 | 标题 Marcellus；正文 Assistant | 12 | Sprint 计划、复盘等团队内部工作坊 | [详情页](https://www.slidescarnival.com/template/sprint-planning/343541) |

字体名是原模板用的那套，**本机多半没装**。都是 Google Fonts 上的开源字体，想用先装到系统。
但装了就只有你自己看得见——pptx 发出去，对端没这个字体就会替换，换行位置跟着漂。
要跨机器看的东西，用下面「字体候选」里的，别用原模板的字体。

## 字体候选

pptx 里写一个对端没有的字体名，换行就会漂。所以字体只有两个来源：
本机装了的（自己看没问题，发出去要小心），和双端都自带的（稳）。

跑一次拿到本机实测的清单：

```bash
node <skill目录>/scripts/font_candidates.mjs --list --out temp/<ts>/fonts.md
```

**A 档｜双端同名西文**——macOS 和 Windows 都自带，家族名和字宽度量基本一致：

> Arial、Arial Black、Arial Narrow、Georgia、Tahoma、Times New Roman、
> Trebuchet MS、Verdana、Courier New

**B 档｜中文，写 Windows 家族名**——Windows 原生命中，macOS 端由系统替换：

| pptx 里写 | Windows | macOS 替换成 | 气质 |
|---|---|---|---|
| `SimHei` | 黑体 | Heiti SC | 硬朗，正文首选 |
| `SimSun` | 宋体 | Songti SC | 传统，标题和引用 |
| `KaiTi` | 楷体 | Kaiti SC | 手写感，少量用 |

macOS 和 Windows **没有一个同名的中文字体家族**，这是硬约束。B 档的代价就是替换字体
字宽不完全一致，换行位置可能漂——所以正文尽量短句，标题别指望在 Windows 上正好断在你要的地方。

A 档那 9 个西文字体**本身都没有中文字形**。所以「Georgia 标题 + 中文」不能只写一个字体名：
`build_deck.mjs` 生成完会把每个 run 的东亚字体（`<a:ea>`）换成 `theme.font.cjk`，
`<a:latin>` 保持 Georgia——中文走黑体，西文走 Georgia，两端一致。写法见
[build-slides](build-slides.md)「字体」。

主题里这样配：

```js
font: {
  title: 'Georgia',   // 西文标题
  body: 'SimHei',     // 正文
  latin: 'Georgia',   // 纯西文页
  cjk: 'SimHei',      // 中文部分实际用的字体
},
```

字体也是要用户挑的：在风格小样那一步出样张（`font_candidates.mjs --demo`），给用户看图选。

### 预览能看出什么，不能看出什么

预览图是 LibreOffice 渲的，字体替换跟 PowerPoint 不完全一样。看样张时记住两点：

- **宋体和黑体在 macOS 预览里长得一样**。`SimSun` 和 `SimHei` 在 LibreOffice 里都被替换成同一张黑体系的脸，
  在 PowerPoint 里 `SimSun` 是宋体（衬线）、`SimHei` 是黑体。楷体（`KaiTi`）差别明显，预览能看出来。
- **版式问题预览是准的，字体长相预览只是参考**。文字溢出、遮挡、换行位置这些，预览图和 PowerPoint 一致；
  中文字体的具体长相，以 PowerPoint 里的为准。

要确切比较宋体和黑体，用一页纯中文样张在 PowerPoint 里打开对比。

## 版式要点

- **agile-release-plan**：封面、8 项议程、发布概览、问题/结果对比、成功指标、范围三档表（Committed/Conditional/Later）、里程碑时间线、依赖与风险表、发布决策页、联系方式、致谢。
- **change-management-process-flow-diagrams**：封面、4 种流程页（5 步详解、5 步紧凑、并列卡片、6 步详解）、字体资源页、credits。
- **cloud-computing-seminar**：封面、目录、网络图示、图文解释、卡片组、云类型对比表（公有/私有）、示例流程、速答测验、要点回顾、Q&A。
- **cybersecurity-awareness-training**：封面、4 项议程、章节过渡、图文内容、双栏清单、81% 大数字页、图表页、事件处置三列表、联系方式。
- **product-data-visualization**：封面、议程、章节过渡、5,500 大数字页、指标卡片（26 周/5 项功能）、图表图文页 ×3、三栏要点卡、感谢页。
- **sprint-planning**：封面、6 项议程、上轮回顾、目标与指标页、团队容量表、任务拆解、Sprint 时间线、完成定义四卡、感谢页。

这些版式名是照着模板的页型记的，用来做页面清单时提示「这类内容该占一页还是拆两页」。

## 想要真的模板文件

需要原汁原味的模板（渐变、装饰形状那类画不出来的效果），去
[SlidesCarnival](https://www.slidescarnival.com) 下 pptx，详情页是 `/template/<slug>/<id>`。

两个坑：

- **站内新模板大多只能走 Canva**：详情页的下载按钮里只有 Canva 彩色可点，
  PowerPoint / Google Slides 是灰的，href 为 "#"。判断标准是页面里有没有
  `/download/<sc-id>/<slug>/pptx` 形式的真实链接。Canva-only 的要登录 Canva 手动导。
- **下载走 ego-browser**：curl 直拉 /download/.../pptx 会挂起超时。先 `waitForEvent("download")`，
  点该链接，再 `download.saveAs(绝对路径)` 存盘；下完用 `python3 -I` 的 zipfile 校验完整性，
  截断文件会抛 BadZipFile。

下下来的 pptx 有内嵌字体，LibreOffice 渲染不出来——预览图和你在 PowerPoint 里看到的会有差别，
用它当底稿改文字时，别拿渲染图当准。
