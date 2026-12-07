#!/usr/bin/env node
/**
 * 字体候选清单 + 字体 demo。
 *
 *   node scripts/font_candidates.mjs --list [--out fonts.md]
 *   node scripts/font_candidates.mjs --demo <outdir>
 *
 * --list 输出「本机实测存在」∩「Windows 自带」的候选。
 * --demo 按候选组合各生成一张单页 pptx，渲染成图给用户挑。
 *
 * 为什么不枚举全部本机字体：pptx 里写一个本机没有的字体名，对端一定会替换，
 * 换行位置就漂。候选只取双端都有的。
 */

import { mkdir, writeFile } from "node:fs/promises";
import { spawnSync } from "node:child_process";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

import { load, SKILL_DIR } from "./pptxgen_loader.mjs";

const CANVAS_W = 1280;
const CANVAS_H = 720;

/** A 档：双端同名，macOS 和 Windows 都自带，度量基本一致。 */
const LATIN_FAMILIES = [
  { family: "Arial", note: "通用无衬线，最稳" },
  { family: "Arial Black", note: "重标题，字面宽" },
  { family: "Arial Narrow", note: "窄体，长标题不换行" },
  { family: "Georgia", note: "衬线，有书卷气" },
  { family: "Tahoma", note: "紧凑无衬线" },
  { family: "Times New Roman", note: "传统衬线" },
  { family: "Trebuchet MS", note: "圆润无衬线，有点人味" },
  { family: "Verdana", note: "字面宽，可读性好" },
  { family: "Courier New", note: "等宽，代码和日志" },
];

/** B 档：中文写 Windows 家族名，macOS 端靠系统替换。 */
const CJK_FAMILIES = [
  { family: "SimHei", name: "黑体", macSubstitute: "Heiti SC", note: "硬朗，正文首选" },
  { family: "SimSun", name: "宋体", macSubstitute: "Songti SC", note: "传统，标题和引用" },
  { family: "KaiTi", name: "楷体", macSubstitute: "Kaiti SC", note: "手写感，少量用" },
];

/** 枚举本机字体家族。fc-list 快，没有就用 system_profiler（慢八九秒）。 */
export function localFamilies() {
  const fc = spawnSync("fc-list", ["--format", "%{family}\\n"], { encoding: "utf8" });
  if (fc.status === 0 && fc.stdout) {
    const families = new Set();
    for (const line of fc.stdout.split("\n")) {
      for (const name of line.split(",")) {
        const trimmed = name.trim();
        if (trimmed) {
          families.add(trimmed);
        }
      }
    }
    return { families, source: "fc-list" };
  }

  const profiler = spawnSync("system_profiler", ["SPFontsDataType"], { encoding: "utf8" });
  if (profiler.status === 0 && profiler.stdout) {
    const families = new Set();
    for (const match of profiler.stdout.matchAll(/^\s*Family:\s*(.+)$/gm)) {
      families.add(match[1].trim());
    }
    return { families, source: "system_profiler" };
  }

  return { families: null, source: null };
}

function buildList() {
  const { families, source } = localFamilies();
  const present = (name) => (families ? families.has(name) : null);

  const lines = [];
  lines.push("# 字体候选");
  lines.push("");
  lines.push(
    families
      ? `本机字体来自 ${source}，下面是「本机有」∩「Windows 自带」的候选。`
      : "本机字体枚举不可用（fc-list 和 system_profiler 都没有），下面只按白名单列出，请自行确认。",
  );
  lines.push("");
  lines.push("## A 档｜双端同名西文");
  lines.push("");
  lines.push("macOS 和 Windows 都自带，家族名和字宽度量基本一致。用在纯西文的标题和正文上。");
  lines.push("");
  lines.push("| 家族 | 本机 | 气质 |");
  lines.push("|---|---|---|");
  for (const item of LATIN_FAMILIES) {
    const here = present(item.family);
    lines.push(`| ${item.family} | ${here === null ? "未知" : here ? "有" : "缺"} | ${item.note} |`);
  }
  lines.push("");
  lines.push("## B 档｜中文，写 Windows 家族名");
  lines.push("");
  lines.push(
    "pptx 里写左边的名字：Windows 原生命中，macOS 端由系统替换成右边那个。" +
      "代价是替换字体字宽不完全一致，换行位置可能漂。",
  );
  lines.push("");
  lines.push("| pptx 里写 | Windows | macOS 替换成 | 气质 |");
  lines.push("|---|---|---|---|");
  for (const item of CJK_FAMILIES) {
    lines.push(
      `| \`${item.family}\` | ${item.name} | ${item.macSubstitute} | ${item.note} |`,
    );
  }
  lines.push("");
  lines.push("## 怎么用");
  lines.push("");
  lines.push(
    "PptxGenJS 一个 run 只能给一个字体名（它同时写进 latin 和 ea），所以中英没法分开设。" +
      "混排页用 B 档的中文字体，它的西文字形也够用；整页纯西文才切到 A 档。",
  );
  lines.push("");
  lines.push("选定的组合写进工作目录的 `theme.mjs` 的 `font` 字段：");
  lines.push("");
  lines.push("```js");
  lines.push("font: { body: 'SimHei', title: 'SimSun', latin: 'Georgia' },");
  lines.push("```");

  return lines.join("\n");
}

/**
 * 字体样张的组合：中文��体 × 西文字体。两个都要挑，所以两两组合。
 *
 * 中文那一列用 fontFace 直接写中文字体（不是靠 <a:ea>），这样预览图里中文的脸
 * 和 PowerPoint 里的一致——LibreOffice 对 <a:ea> 的处理并不稳定，靠它出样张会骗人。
 */
const DEMO_COMBOS = [
  { id: "01-heiti-georgia", label: "中文黑体 + 西文 Georgia", cjk: "SimHei", latin: "Georgia" },
  {
    id: "02-songti-georgia",
    label: "中文宋体 + 西文 Georgia",
    cjk: "SimSun",
    latin: "Georgia",
  },
  { id: "03-kaiti-georgia", label: "中文楷体 + 西文 Georgia", cjk: "KaiTi", latin: "Georgia" },
  {
    id: "04-heiti-trebuchet",
    label: "中文黑体 + 西文 Trebuchet MS",
    cjk: "SimHei",
    latin: "Trebuchet MS",
  },
  {
    id: "05-songti-trebuchet",
    label: "中文宋体 + 西文 Trebuchet MS",
    cjk: "SimSun",
    latin: "Trebuchet MS",
  },
  {
    id: "06-kaiti-trebuchet",
    label: "中文楷体 + 西文 Trebuchet MS",
    cjk: "KaiTi",
    latin: "Trebuchet MS",
  },
];

async function buildDemo(outdir) {
  const PptxGenJS = await load();
  const themeModule = await import(
    pathToFileURL(join(SKILL_DIR, "templates", "theme.mjs")).href
  );
  const base = themeModule.theme;
  await mkdir(outdir, { recursive: true });

  // 六个组合放一份 deck 里——渲染一次就出六张图，不用启六回 soffice。
  const pptx = new PptxGenJS();
  pptx.defineLayout({ name: "DECK", width: CANVAS_W / 96, height: CANVAS_H / 96 });
  pptx.layout = "DECK";

  for (const combo of DEMO_COMBOS) {
    const theme = { ...base, font: { ...base.font, title: combo.cjk, body: combo.cjk } };
    const slide = pptx.addSlide();
    slide.background = { color: theme.color.bg };
    const margin = theme.grid.margin;

    slide.addText("把提纲做成能改的 pptx", {
      x: margin / 96,
      y: 150 / 96,
      w: (CANVAS_W - margin * 2) / 96,
      h: 90 / 96,
      fontSize: theme.size.title * 0.75,
      bold: true,
      color: theme.color.ink,
      fontFace: combo.cjk,
      margin: 0,
      wrap: true,
    });

    slide.addText("One deck, native shapes, no second pass", {
      x: margin / 96,
      y: 250 / 96,
      w: (CANVAS_W - margin * 2) / 96,
      h: 50 / 96,
      fontSize: theme.size.subtitle * 0.75,
      color: theme.color.muted,
      fontFace: combo.latin,
      margin: 0,
      wrap: true,
    });

    slide.addText(
      "页面代码用 PptxGenJS 写，产物直接是 pptx。预览图就是交付物本身——" +
        "不用转原生，不用逐页核对，也不用把某一页降级成不能编辑的整页图。",
      {
        x: margin / 96,
        y: 350 / 96,
        w: 900 / 96,
        h: 120 / 96,
        fontSize: theme.size.body * 0.75,
        color: theme.color.ink,
        fontFace: combo.cjk,
        margin: 0,
        wrap: true,
        lineSpacing: theme.size.body * 1.45 * 0.75,
      },
    );

    slide.addText("4 段变 1 段 · 54% · 2026-12", {
      x: margin / 96,
      y: 520 / 96,
      w: 600 / 96,
      h: 70 / 96,
      fontSize: theme.size.subtitle * 0.75,
      bold: true,
      color: theme.color.accent,
      fontFace: combo.cjk,
      margin: 0,
      wrap: true,
    });

    slide.addNotes(`${combo.label} 的字体样张。`);
  }

  const target = join(outdir, "font-demo.pptx");
  await pptx.writeFile({ fileName: target });

  const index = [
    "# 字体样张",
    "",
    "`font-demo.pptx` 每页一个组合，渲染成 PNG 后对比。中文和西文是两个独立的选择。",
    "",
    "选定后写进工作目录的 `theme.mjs`：",
    "",
    "```js",
    "font: {",
    "  title: 'SimHei',     // 中文标题",
    "  body: 'SimHei',      // 中文正文",
    "  latin: 'Georgia',   // 纯西文的标题和正文",
    "  cjk: 'SimHei',      // 中文部分实际用的字体（东亚字体）",
    "},",
    "```",
    "",
    "| 页 | 组合 |",
    "|---|---|",
    ...DEMO_COMBOS.map((item, index) => `| ${index + 1} | ${item.label} |`),
    "",
  ].join("\n");
  await writeFile(join(outdir, "demo.md"), index, "utf8");
  return [target];
}

async function main() {
  const argv = process.argv.slice(2);
  const list = argv.includes("--list");
  const demoIndex = argv.indexOf("--demo");
  const outIndex = argv.indexOf("--out");

  if (demoIndex !== -1) {
    const outdir = argv[demoIndex + 1];
    if (!outdir) {
      throw new Error("用法：--demo <outdir>");
    }
    const written = await buildDemo(outdir);
    for (const path of written) {
      console.log(path);
    }
    return;
  }

  if (list) {
    const content = buildList();
    if (outIndex !== -1 && argv[outIndex + 1]) {
      const target = argv[outIndex + 1];
      await writeFile(target, content, "utf8");
      console.log(target);
    } else {
      console.log(content);
    }
    return;
  }

  throw new Error("用法：--list [--out fonts.md] 或 --demo <outdir>");
}

main().catch((error) => {
  console.error(error.message);
  process.exit(1);
});
