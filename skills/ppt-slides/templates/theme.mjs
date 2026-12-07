/**
 * 主题：字体、配色、字号、间距。
 *
 * 拷进工作目录改，不要改这个模板。
 *
 * 字体怎么选：PptxGenJS 的 fontFace 会同时写进 OOXML 的 <a:latin> 和 <a:ea>，
 * 一个 run 只能给一个字体名，所以混排页用 CJK 字体（它的西文字形也够用），
 * 整页纯西文才切到 latin。
 *
 * CJK 字体一律写 Windows 家族名：Windows 原生命中，macOS 端由系统替换成
 * Heiti SC / Songti SC / Kaiti SC。代价是替换字体字宽不同，换行位置可能漂移。
 */

export const theme = {
  font: {
    body: 'SimHei', // 正文
    title: 'SimHei', // 标题
    latin: 'Georgia', // 纯西文页用；双端同名，度量一致
    // 中文部分实际用的字体（东亚字体）。西文字体没有中文字形，
    // build_deck 生成完会把这个字体写进每个 run 的 <a:ea>，
    // 这样「Georgia 标题 + 中文」是 Georgia 配黑体，不靠渲染器回退。
    cjk: 'SimHei',
  },

  color: {
    ink: '1F2328', // 正文深灰，不用纯黑
    muted: '6B7280',
    accent: '2F6F4E',
    accentSoft: 'E8F0EA',
    bg: 'FFFFFF',
    panel: 'F4F5F3',
    rule: 'D8DAD6',
  },

  size: {
    title: 60, // px。至少是正文 2.5 倍
    subtitle: 32,
    body: 24,
    note: 18,
    caption: 16,
    bigNumber: 160,
  },

  grid: {
    margin: 88, // 页面四周留白
    gutter: 40, // 元素之间的空隙
    top: 96, // 标题基线位置
  },
};

export default theme;
