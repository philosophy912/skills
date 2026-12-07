/**
 * 找 pptxgenjs。
 *
 * 顺序：skill 目录的 node_modules → 全局 npm root。都不在就报错，让用户跑
 * scripts/ensure_deps.mjs。刻意不做「装不上就自动切回旧路线」——两条路线并存会让
 * SKILL.md 的指令产生歧义。
 */

import { spawnSync } from "node:child_process";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

export const SKILL_DIR = dirname(dirname(fileURLToPath(import.meta.url)));

const require = createRequire(import.meta.url);

/** 全局 npm root，比如 ~/.npm-global/lib/node_modules。拿不到返回 null。 */
export function globalNodeModules() {
  const result = spawnSync("npm", ["root", "-g"], { encoding: "utf8" });
  if (result.status !== 0 || !result.stdout) {
    return null;
  }
  const root = result.stdout.trim();
  return root ? root : null;
}

/**
 * 解析 pptxgenjs 的入口文件。
 *
 * require.resolve 的 paths 是「从哪个目录开始找」，也就是它会在 <path>/node_modules 里找，
 * 所以传的是**含有 node_modules 的目录**。
 */
export function locate() {
  const candidates = [SKILL_DIR];
  const globalRoot = globalNodeModules();
  if (globalRoot) {
    candidates.push(dirname(globalRoot));
  }
  for (const base of candidates) {
    try {
      return require.resolve("pptxgenjs", { paths: [base] });
    } catch {
      // 换下一个地方找
    }
  }
  return null;
}

/** 载入 pptxgenjs 的构造器。找到不了就抛错。 */
export async function load() {
  const path = locate();
  if (!path) {
    throw new Error(
      "找不到 pptxgenjs。先跑 `node scripts/ensure_deps.mjs` 装依赖，" +
        "或 `npm install --prefix <skill目录>`。",
    );
  }
  try {
    const required = require(path);
    return required.default ?? required;
  } catch {
    const imported = await import(pathToFileURL(path).href);
    return imported.default ?? imported;
  }
}

/** skill 目录的 node_modules 在不在。 */
export function localInstallPath() {
  return join(SKILL_DIR, "node_modules", "pptxgenjs");
}
