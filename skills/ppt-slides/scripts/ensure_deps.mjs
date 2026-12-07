#!/usr/bin/env node
/**
 * 依赖自检：pptxgenjs 能不能解析，不能就地装到 skill 目录。
 *
 * 只装本地，不碰全局环境（全局安装要么没权限，要么污染别的项目）。
 *
 *   node scripts/ensure_deps.mjs
 *
 * 退出码：0 装好了；1 装不上。
 */

import { spawnSync } from "node:child_process";
import { locate, localInstallPath, SKILL_DIR } from "./pptxgen_loader.mjs";

const existing = locate();
if (existing) {
  console.log(`pptxgenjs 就绪：${existing}`);
  process.exit(0);
}

console.log("没找到 pptxgenjs，装到 skill 目录…");
const result = spawnSync(
  "npm",
  ["install", "--prefix", SKILL_DIR, "--no-audit", "--no-fund"],
  { encoding: "utf8" },
);

if (result.error) {
  console.error(`跑 npm 失败：${result.error.message}`);
  console.error("手动装一次：npm install --prefix <skill目录>");
  process.exit(1);
}

if (result.status !== 0) {
  const detail = (result.stderr || result.stdout || "").trim();
  console.error(`npm install 退出码 ${result.status}${detail ? `：${detail}` : ""}`);
  console.error("手动装一次：npm install --prefix <skill目录>");
  process.exit(1);
}

const installed = locate();
if (!installed) {
  console.error(`装完了还是解析不到 pptxgenjs（期望装到 ${localInstallPath()}）`);
  process.exit(1);
}

console.log(`pptxgenjs 已装好：${installed}`);
