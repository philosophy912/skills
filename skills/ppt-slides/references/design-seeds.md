# 设计种子

做 PPT 时的配色、字体和版式参考。每场按主题换一套，不要模板脸。

这些是**设计要点，不是可编辑的模板文件**——渐变、装饰形状那类效果没法用受限的草稿语法复现，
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

字体名是原模板用的那套，**本机多半没装**。都是 Google Fonts 上的开源字体，想用先装到系统；
不装就换成 macOS 自带的（黑体系 Noto Sans CJK SC，衬线 Songti SC）。不管用哪套，
浏览器和 pptx 必须写同一个字体名，否则两边字宽对不上。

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
