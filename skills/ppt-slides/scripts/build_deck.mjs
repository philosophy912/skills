#!/usr/bin/env node
/**
 * 把工作目录里的页面文件拼成一份 pptx。
 *
 *   node scripts/build_deck.mjs --workdir temp/<ts> --out temp/<ts>/final/deck.pptx
 *   node scripts/build_deck.mjs --workdir temp/<ts> --only 03 --out temp/<ts>/final/slide-03.pptx
 *
 * 工作目录里要有 theme.mjs、layouts.mjs、slides/*.mjs。
 * 每页文件导出一个 draw(slide, theme, ctx)，可选地再导出 notes（演讲者注释）。
 *
 * 页面按文件名顺序拼，所以文件名用两位数字开头：01-cover.mjs、02-....mjs。
 */

import { spawnSync } from "node:child_process";
import { access, mkdir, readdir } from "node:fs/promises";
import { basename, dirname, join } from "node:path";
import { pathToFileURL } from "node:url";

import { load, SKILL_DIR } from "./pptxgen_loader.mjs";

const CANVAS_W = 1280; // px
const CANVAS_H = 720; // px

async function requireFile(path, what) {
  try {
    await access(path);
  } catch {
    throw new Error(`缺${what}：${path}`);
  }
}

function parseArgs(argv) {
  const args = { workdir: null, out: null, only: null };
  for (let index = 0; index < argv.length; index += 1) {
    const key = argv[index];
    if (key === "--workdir") {
      args.workdir = argv[++index];
    } else if (key === "--out") {
      args.out = argv[++index];
    } else if (key === "--only") {
      args.only = argv[++index];
    } else {
      throw new Error(`不认识的参数：${key}`);
    }
  }
  if (!args.workdir || !args.out) {
    throw new Error("用法：--workdir <目录> --out <文件> [--only NN]");
  }
  return args;
}

async function importModule(path) {
  return import(pathToFileURL(path).href);
}

async function main() {
  const args = parseArgs(process.argv.slice(2));

  await requireFile(join(args.workdir, "theme.mjs"), "主题文件 theme.mjs");
  await requireFile(join(args.workdir, "layouts.mjs"), "版式文件 layouts.mjs");

  const themeModule = await importModule(join(args.workdir, "theme.mjs"));
  const theme = themeModule.theme ?? themeModule.default;
  if (!theme?.font || !theme?.color) {
    throw new Error("theme.mjs 要导出 theme，至少含 font 和 color");
  }

  const layoutModule = await importModule(join(args.workdir, "layouts.mjs"));
  const layoutFns = layoutModule.layouts ?? layoutModule.default;
  const px = layoutModule.px ?? ((value) => value / 96);
  const pt = layoutModule.pt ?? ((value) => value * 0.75);

  const PptxGenJS = await load();
  const pptx = new PptxGenJS();
  pptx.defineLayout({ name: "DECK", width: CANVAS_W / 96, height: CANVAS_H / 96 });
  pptx.layout = "DECK";
  pptx.theme = {
    headFontFace: theme.font.title ?? theme.font.body,
    bodyFontFace: theme.font.body,
  };

  const ctx = { px, pt, shapes: pptx.shapes, charts: pptx.charts, layouts: {} };
  for (const [name, value] of Object.entries(layoutFns)) {
    if (typeof value === "function") {
      ctx.layouts[name] = (slide, t, data) => value(slide, t, data, ctx);
    }
  }

  const slidesDir = join(args.workdir, "slides");
  let files;
  try {
    files = (await readdir(slidesDir)).filter((name) => name.endsWith(".mjs")).sort();
  } catch {
    throw new Error(`没有 slides 目录：${slidesDir}`);
  }
  if (files.length === 0) {
    throw new Error(`slides/ 里没有页面文件：${slidesDir}`);
  }

  let picked = files;
  if (args.only) {
    picked = files.filter((name) => basename(name).startsWith(args.only));
    if (picked.length === 0) {
      throw new Error(`slides/ 里没有 ${args.only} 开头的页面`);
    }
  }

  for (const file of picked) {
    const pageModule = await importModule(join(slidesDir, file));
    const draw = pageModule.draw ?? pageModule.default;
    if (typeof draw !== "function") {
      throw new Error(`${file} 要导出 draw(slide, theme, ctx)`);
    }
    const slide = pptx.addSlide();
    slide.background = { color: theme.color.bg ?? "FFFFFF" };
    await draw(slide, theme, ctx);
    if (typeof pageModule.notes === "string" && pageModule.notes.trim()) {
      slide.addNotes(pageModule.notes.trim());
    }
  }

  await mkdir(dirname(args.out), { recursive: true });
  await pptx.writeFile({ fileName: args.out });

  // PptxGenJS 把同一个字体名写进 <a:latin> 和 <a:ea>。像 Georgia、Menlo 这种
  // 没有中文字形的西文字体，中文会渲成豆腐块。把 <a:ea> 换成 theme.font.cjk。
  if (theme.font.cjk) {
    const fix = spawnSync(
      "python3",
      [join(SKILL_DIR, "scripts", "set_ea_fonts.py"), args.out, "--cjk", theme.font.cjk, "--in-place"],
      { encoding: "utf8" },
    );
    if (fix.status !== 0) {
      throw new Error(`东亚字体没改成，中文可能显示成方块：${(fix.stderr || "").trim()}`);
    }
  }

  console.log(`${args.out}（${picked.length} 页）`);
}

main().catch((error) => {
  console.error(error.message);
  process.exit(1);
});
