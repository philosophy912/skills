/**
 * 常用版式。
 *
 * 拷进工作目录改，不要改这个模板。
 *
 * 页面代码拿到的是 ctx：{ px, pt, layouts, shapes, charts }。
 * layouts 里的每个函数都绑好了 ctx，页面直接调 ctx.layouts.cover(slide, t, {...})。
 *
 * 版式跟着内容走——并列才并排，因果才流程，层级才树。不要每页都是三张卡。
 */

export function px(value) {
  return value / 96;
}

export function pt(value) {
  return value * 0.75;
}

const CJK = /[⺀-鿿豈-﫿︰-﹏＀-￯]/;

function textUnits(text) {
  let total = 0;
  for (const ch of String(text)) {
    total += CJK.test(ch) ? 1 : 0.55;
  }
  return total;
}

/** 估算一段文字占几行。粗略但够用，页面出图后还要人眼复核。 */
export function estimateLines(text, widthPx, fontSizePx) {
  const perLine = Math.max(1, widthPx / fontSizePx);
  return Math.max(1, Math.ceil(textUnits(text) / perLine));
}

function addText(slide, t, opts) {
  const {
    x,
    y,
    w,
    h,
    text,
    size = t.size.body,
    bold = false,
    color = t.color.ink,
    font = t.font.body,
    align = 'left',
    valign = 'top',
    lineHeight = 1.45,
  } = opts;
  slide.addText(String(text), {
    x: px(x),
    y: px(y),
    w: px(w),
    h: px(h),
    fontSize: pt(size),
    bold,
    color,
    fontFace: font,
    align,
    valign,
    margin: 0,
    wrap: true,
    lineSpacing: pt(size * lineHeight),
  });
}

function titleBlock(slide, t, text) {
  const lines = estimateLines(text, 1280 - t.grid.margin * 2, t.size.title);
  const height = lines * t.size.title * 1.25;
  addText(slide, t, {
    x: t.grid.margin,
    y: t.grid.top,
    w: 1280 - t.grid.margin * 2,
    h: height,
    text,
    size: t.size.title,
    bold: true,
    font: t.font.title,
    lineHeight: 1.25,
  });
  return t.grid.top + height;
}

/** 整页大字：封面、章节过渡。 */
function cover(slide, t, data, ctx) {
  const { title, subtitle, meta } = data;
  const titleLines = estimateLines(title, 1280 - t.grid.margin * 2, t.size.title);
  const titleHeight = titleLines * t.size.title * 1.25;
  addText(slide, t, {
    x: t.grid.margin,
    y: 250,
    w: 1280 - t.grid.margin * 2,
    h: titleHeight,
    text: title,
    size: t.size.title,
    bold: true,
    font: t.font.title,
    lineHeight: 1.25,
  });
  if (subtitle) {
    addText(slide, t, {
      x: t.grid.margin,
      y: 250 + titleHeight + t.grid.gutter,
      w: 1280 - t.grid.margin * 2,
      h: t.size.subtitle * 1.5,
      text: subtitle,
      size: t.size.subtitle,
      color: t.color.muted,
    });
  }
  if (meta) {
    addText(slide, t, {
      x: t.grid.margin,
      y: 720 - t.grid.margin - t.size.note * 1.5,
      w: 1280 - t.grid.margin * 2,
      h: t.size.note * 1.5,
      text: meta,
      size: t.size.note,
      color: t.color.muted,
    });
  }
  return ctx;
}

/** 要点页：标题 + 一串短语。每条前面一条短横线，不用图标。 */
function bullets(slide, t, data, ctx) {
  const { title, items } = data;
  let y = titleBlock(slide, t, title) + t.grid.gutter;
  const width = 1280 - t.grid.margin * 2 - 32;
  for (const item of items) {
    const lines = estimateLines(item, width, t.size.body);
    const height = lines * t.size.body * 1.45;
    slide.addShape(ctx.shapes.LINE, {
      x: px(t.grid.margin),
      y: px(y + t.size.body * 0.62),
      w: px(16),
      h: 0,
      line: { color: t.color.accent, width: 1.5 },
    });
    addText(slide, t, {
      x: t.grid.margin + 32,
      y,
      w: width,
      h: height,
      text: item,
      size: t.size.body,
    });
    y += height + t.grid.gutter;
  }
  return ctx;
}

/** 两栏页：左标题 + 左栏内容，右标题 + 右栏内容。 */
function twoColumn(slide, t, data, ctx) {
  const { title, left, right } = data;
  const top = titleBlock(slide, t, title) + t.grid.gutter;
  const columnWidth = (1280 - t.grid.margin * 2 - t.grid.gutter) / 2;
  for (const [index, column] of [left, right].entries()) {
    const x = t.grid.margin + index * (columnWidth + t.grid.gutter);
    if (column.heading) {
      addText(slide, t, {
        x,
        y: top,
        w: columnWidth,
        h: t.size.subtitle * 1.4,
        text: column.heading,
        size: t.size.subtitle,
        bold: true,
        font: t.font.title,
      });
    }
    let y = top + (column.heading ? t.size.subtitle * 1.4 : 0) + t.grid.gutter / 2;
    for (const item of column.items || []) {
      const lines = estimateLines(item, columnWidth - 24, t.size.body);
      const height = lines * t.size.body * 1.45;
      addText(slide, t, {
        x: x + 24,
        y,
        w: columnWidth - 24,
        h: height,
        text: item,
        size: t.size.body,
      });
      y += height + 24;
    }
  }
  return ctx;
}

/** 流程页：节点 + 箭头。因果关系才用，超过四个节点分两行。 */
function flow(slide, t, data, ctx) {
  const { title, steps } = data;
  const top = titleBlock(slide, t, title) + t.grid.gutter;
  const perRow = steps.length > 4 ? Math.ceil(steps.length / 2) : steps.length;
  const arrowGap = 40;
  const nodeWidth = (1280 - t.grid.margin * 2 - arrowGap * (perRow - 1)) / perRow;
  const nodeHeight = 132;

  steps.forEach((step, index) => {
    const row = Math.floor(index / perRow);
    const column = index % perRow;
    const x = t.grid.margin + column * (nodeWidth + arrowGap);
    const y = top + row * (nodeHeight + 56);

    slide.addShape(ctx.shapes.RECTANGLE, {
      x: px(x),
      y: px(y),
      w: px(nodeWidth),
      h: px(nodeHeight),
      fill: { color: step.emphasis ? t.color.accentSoft : t.color.panel },
      line: { color: step.emphasis ? t.color.accent : t.color.rule, width: 1 },
      rectRadius: 0.06,
    });
    addText(slide, t, {
      x: x + 16,
      y: y + 20,
      w: nodeWidth - 32,
      h: t.size.body * 1.4,
      text: step.label,
      size: t.size.body,
      bold: true,
      align: 'center',
    });
    if (step.note) {
      addText(slide, t, {
        x: x + 16,
        y: y + 20 + t.size.body * 1.4 + 8,
        w: nodeWidth - 32,
        h: t.size.note * 1.4,
        text: step.note,
        size: t.size.note,
        color: t.color.muted,
        align: 'center',
      });
    }

    const isLastInRow = column === perRow - 1;
    if (!isLastInRow && index < steps.length - 1) {
      slide.addShape(ctx.shapes.LINE, {
        x: px(x + nodeWidth),
        y: px(y + nodeHeight / 2),
        w: px(arrowGap),
        h: 0,
        line: { color: t.color.muted, width: 1.5, endArrowType: 'triangle' },
      });
    }
  });
  return ctx;
}

/** 大数字页：一页一个数。单位和数字分开排，否则会跟着一起放大换行。 */
function bigNumber(slide, t, data, ctx) {
  const { title, number, unit, caption } = data;
  titleBlock(slide, t, title);
  const numberWidth = textUnits(number) * t.size.bigNumber * 0.58;
  addText(slide, t, {
    x: t.grid.margin,
    y: 260,
    w: numberWidth + 24,
    h: t.size.bigNumber * 1.05,
    text: number,
    size: t.size.bigNumber,
    bold: true,
    font: t.font.title,
    color: t.color.accent,
    lineHeight: 1.05,
  });
  if (unit) {
    addText(slide, t, {
      x: t.grid.margin + numberWidth + 24,
      y: 260 + t.size.bigNumber * 0.52,
      w: 640 - numberWidth,
      h: t.size.body * 1.6,
      text: unit,
      size: t.size.body,
      color: t.color.muted,
    });
  }
  if (caption) {
    addText(slide, t, {
      x: t.grid.margin,
      y: 260 + t.size.bigNumber * 1.05 + t.grid.gutter,
      w: 760,
      h: t.size.body * 1.5,
      text: caption,
      size: t.size.body,
      color: t.color.muted,
    });
  }
  return ctx;
}

/** 图表页：原生图表，可编辑。 */
function chart(slide, t, data, ctx) {
  const { title, type, data: series, options, caption } = data;
  const top = titleBlock(slide, t, title) + t.grid.gutter;
  const height = caption ? 720 - top - t.grid.margin - t.size.body * 1.6 : 720 - top - t.grid.margin;
  slide.addChart(type, series, {
    x: px(t.grid.margin),
    y: px(top),
    w: px(1280 - t.grid.margin * 2),
    h: px(height),
    showTitle: false,
    showLegend: series.length > 1,
    chartColors: [t.color.accent, t.color.muted, t.color.accentSoft, t.color.rule],
    // 图表里的中文要和全篇一致，所以标签用东亚字体，不用西文字体。
    catAxisLabelFontFace: t.font.cjk ?? t.font.body,
    valAxisLabelFontFace: t.font.cjk ?? t.font.body,
    dataLabelFontFace: t.font.cjk ?? t.font.body,
    ...(options || {}),
  });
  if (caption) {
    addText(slide, t, {
      x: t.grid.margin,
      y: 720 - t.grid.margin - t.size.body * 1.5,
      w: 1280 - t.grid.margin * 2,
      h: t.size.body * 1.5,
      text: caption,
      size: t.size.body,
      color: t.color.muted,
    });
  }
  return ctx;
}

/** 纯文字块，页面自己拼版式时用。 */
function text(slide, t, data, ctx) {
  const { x, y, w, content, size, bold, color, align, font } = data;
  addText(slide, t, {
    x,
    y,
    w,
    h: data.h || 40,
    text: content,
    size: size || t.size.body,
    bold: bold || false,
    color: color || t.color.ink,
    align: align || 'left',
    font: font || t.font.body,
  });
  return ctx;
}

/** 纯色块。页面自己拼版式时用。 */
function panel(slide, t, data, ctx) {
  const { x, y, w, h, fill, stroke, radius } = data;
  slide.addShape(ctx.shapes.RECTANGLE, {
    x: px(x),
    y: px(y),
    w: px(w),
    h: px(h),
    fill: { color: fill || t.color.panel },
    line: stroke ? { color: stroke, width: 1 } : { color: t.color.panel, width: 0 },
    rectRadius: radius === undefined ? 0.06 : radius,
  });
  return ctx;
}

/** 细横线。 */
function rule(slide, t, data, ctx) {
  const { x, y, w, color, weight } = data;
  slide.addShape(ctx.shapes.LINE, {
    x: px(x),
    y: px(y),
    w: px(w),
    h: 0,
    line: { color: color || t.color.rule, width: weight || 1 },
  });
  return ctx;
}

/** 整页底色块。插页到已有 deck 时用这个——slide.background 插不过去。 */
function background(slide, t, data, ctx) {
  const fill = data.fill || t.color.bg;
  slide.addShape(ctx.shapes.RECTANGLE, {
    x: 0,
    y: 0,
    w: px(1280),
    h: px(720),
    fill: { color: fill },
    line: { color: fill, width: 0 },
  });
  return ctx;
}

export const layouts = {
  cover,
  bullets,
  twoColumn,
  flow,
  bigNumber,
  chart,
  text,
  panel,
  rule,
  background,
};

export default layouts;
