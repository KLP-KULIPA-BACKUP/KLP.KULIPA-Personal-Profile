/* 导出功能的逻辑测试：用最小 DOM / Canvas 桩在 Node 里跑通完整导出。 */
"use strict";
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const src = fs.readFileSync(path.join(__dirname, "..", "assets", "js", "export.js"), "utf8");

/* ---- 假的 2D 上下文：宽度按字符数估算，其余为空操作 ---- */
function makeCtx() {
  const ctx = {
    font: "",
    fillStyle: "",
    strokeStyle: "",
    lineWidth: 1,
    textBaseline: "alphabetic",
    textAlign: "left",
    letterSpacing: "0px",
    measureText: (s) => ({ width: Array.from(s).length * 32 }),
    fillRect: () => {},
    strokeRect: () => {},
    fillText: () => {},
    beginPath: () => {},
    moveTo: () => {},
    lineTo: () => {},
    stroke: () => {},
  };
  return ctx;
}

/* ---- 假元素 ---- */
function makeNode(tag, textValue, children) {
  const node = {
    tagName: tag.toUpperCase(),
    textContent: textValue || "",
    children: children || [],
    _listeners: {},
    dataset: {},
    setAttribute: function () {},
    getAttribute: function () { return ""; },
    addEventListener: function (ev, fn) { this._listeners[ev] = fn; },
    querySelectorAll: function () { return []; },
    click: function () {},
  };
  return node;
}

const prose = makeNode("div", "", [
  makeNode("h2", "一、显然有联系"),
  makeNode("p", "这是一段用来测试分页与打包的中文正文。它的长度远远超过单行所能容纳的字数，因此排版引擎必须把它拆成多行，并最终拆成多页，用来验证分页逻辑与 ZIP 打包是否都能正常工作，而不是只停留在一页。这里继续追加文字，让这一段足够长，长到足以在阅读宽度下折出多行，从而把页面填满，推动分页发生，确保换行、分页、页码、打包这一整套流程都被真实触发，而不是停留在单页空跑。"),
  makeNode("ul", "", [makeNode("li", "第一项列表内容，同样需要足够长，用来验证列表项的换行处理与分页衔接。这里继续补充文字，让列表项本身也折成多行。"), makeNode("li", "第二项列表内容，继续填充，确保整体行数足以分出多页，并且列表项在分页边界时的处理正确。")]),
  makeNode("blockquote", "", [makeNode("p", "引用块的内容，用来验证引用样式，同时也要足够长，从而验证引用块在分页边界的处理。这里再补一段，保证引用块也会折行并可能跨页。")]),
  makeNode("p", "第二段正文，继续填充内容，确保总行数足以分出多页。第三段再补充一些文字，让整个文档在阅读宽度下累计出足够多的行，从而产生两个以上的页面，完成对分页与打包的完整验证。如果这一页还没有填满，就继续追加文字，直到排版引擎明确把内容切到下一页为止，这样测试才有意义。"),
]);

const article = makeNode("article", "");
article.getAttribute = function (name) { return name === "data-article-slug" ? "test-post" : ""; };

const nodesBySelector = {
  ".article-shell": article,
  ".article-kicker": makeNode("div", "INTJ 档案 / 当下"),
  ".article-title": makeNode("h1", "认知与自信：中间隔着一条看不见的线"),
  ".article-deck": makeNode("p", "用元认知重看认知与自信之间那条看不见的线。"),
  ".article-meta-line": makeNode("span", "2026-12-19 · 约 14 分钟"),
  ".article-prose": prose,
  ".takeaway p": makeNode("p", "迭代与接纳，本可以同时进行。"),
};

const button = makeNode("button", "导出图片");
button.innerHTML = "导出图片";

const captured = { downloadName: null, zipBytes: null };

const documentStub = {
  readyState: "complete",
  querySelector: (sel) => nodesBySelector[sel] || null,
  querySelectorAll: (sel) => (sel === "[data-export-images]" ? [button] : []),
  createElement: (tag) => {
    if (tag === "a") {
      return {
        href: "",
        download: "",
        click: function () { captured.downloadName = this.download; },
      };
    }
    return {
      width: 0,
      height: 0,
      getContext: () => makeCtx(),
      toBlob: (resolve) => {
        const png = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
        resolve({ arrayBuffer: async () => png.buffer.slice(png.byteOffset, png.byteOffset + png.length) });
      },
    };
  },
  body: { appendChild: () => {}, removeChild: () => {} },
  fonts: { ready: Promise.resolve() },
  addEventListener: () => {},
};

let lastBlob = null;
const BlobStub = function (parts) { this.parts = parts; lastBlob = this; };

const sandbox = {
  document: documentStub,
  window: { alert: () => {} },
  TextEncoder,
  Blob: BlobStub,
  URL: { createObjectURL: () => "blob:fake", revokeObjectURL: () => {} },
  setTimeout,
  Promise,
  console,
};

vm.createContext(sandbox);
vm.runInContext(src, sandbox, { filename: "export.js" });

/* 触发导出按钮 */
button._listeners.click();

(async () => {
  // 等待异步流程完成
  await new Promise((r) => setTimeout(r, 200));
  await new Promise((r) => setTimeout(r, 200));

  // 收集 blob 内容：拦截 download 里的 new Blob
  const blob = lastBlob;
  if (!blob) {
    console.error("FAIL: 未产生下载 Blob");
    process.exit(1);
  }
  const bytes = blob.parts[0];
  captured.zipBytes = bytes;

  const head = Buffer.from(bytes.slice(0, 4)).toString("binary");
  if (head !== "PK\x03\x04") {
    console.error("FAIL: ZIP 本地头签名错误: " + head);
    process.exit(1);
  }

  // 数本地文件头数量
  let count = 0;
  const view = new Uint8Array(bytes);
  for (let i = 0; i < view.length - 3; i++) {
    if (view[i] === 0x50 && view[i + 1] === 0x4b && view[i + 2] === 0x03 && view[i + 3] === 0x04) count++;
  }
  const total = Math.round(view.length / 1000);
  console.log("PASS: ZIP 生成成功，文件头数量=" + count + "，大小=" + view.length + " 字节");
  console.log("PASS: 下载文件名=" + captured.downloadName);

  if (count < 2) {
    console.error("FAIL: 期望至少分 2 页，实际 " + count);
    process.exit(1);
  }
  process.exit(0);
})();
