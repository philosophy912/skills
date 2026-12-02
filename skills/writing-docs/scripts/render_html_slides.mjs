/**
 * 把 HTML 草稿页渲染成 PNG，用于改稿时的视觉评审。
 *
 * 只走 ego-browser，不引入任何 npm 依赖。用法：
 *
 *   ego-browser nodejs -e 'const m = await import("file:///abs/path/render_html_slides.mjs");
 *   console.log(await m.renderSlides({ files: ["/abs/slide-01.html"], outdir: "/abs/preview" }));'
 *
 * job:
 *   files   待渲染的 html 文件（绝对路径），按顺序出图
 *   outdir  png 输出目录（绝对路径）
 *   width   画布宽，默认 1280
 *   height  画布高，默认 720
 *   scale   像素倍率，默认 2（出 2560×1440 的图，看得清小字）
 *   finish  渲染完是否关掉 task space，默认 true
 */

import { mkdir } from "node:fs/promises";
import { basename, join } from "node:path";

const DEFAULTS = { width: 1280, height: 720, scale: 2, finish: true };

// 浏览器默认给 h1/p 加外边距，pptx 里没有。预览端先归零，
// 转换端按同一套假设算，两边才对得上；作者自己写的 margin 仍然生效。
const RESET = "*{margin:0;padding:0;box-sizing:border-box}";

async function shoot(page, file, outdir, opts) {
  const name = basename(file).replace(/\.html?$/i, "");
  const target = join(outdir, `${name}.png`);
  await page.cdp("Emulation.setDeviceMetricsOverride", {
    width: opts.width,
    height: opts.height,
    deviceScaleFactor: opts.scale,
    mobile: false,
  });
  await page.goto(`file://${file}`);
  await page.waitForLoadState("load");
  try {
    await page.evaluate((reset) => {
      const style = document.createElement("style");
      style.textContent = reset;
      document.head.appendChild(style);
      return true;
    }, RESET);
    await page.evaluate(async () => {
      await document.fonts.ready;
      return true;
    });
  } catch {
    // 字体接口不可用时不等它，截完自审时再看字形对不对。
  }
  try {
    await page.screenshot({ path: target });
  } catch {
    await page.screenshot({ path: target });
  }
  return target;
}

export async function renderSlides(job) {
  const opts = { ...DEFAULTS, ...job };
  if (!Array.isArray(opts.files) || opts.files.length === 0) {
    throw new Error("renderSlides 需要 files 数组");
  }
  await mkdir(opts.outdir, { recursive: true });

  const task = await taskSpace("ppt draft preview");
  const page = task.page("p1");
  const written = [];
  try {
    for (const file of opts.files) {
      written.push(await shoot(page, file, opts.outdir, opts));
    }
  } finally {
    if (opts.finish) {
      try {
        await task.finish({ keep: [] });
      } catch {
        // 关不掉就算了，别让渲染结果丢掉。
      }
    }
  }
  return written;
}
