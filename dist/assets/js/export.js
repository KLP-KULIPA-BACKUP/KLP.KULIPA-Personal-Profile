/* KULIPA — 文章一键导出图片
 * 在文章页点击「导出图片」，把当前文章按站点的阅读排版分页渲染成 PNG，
 * 打包成 ZIP 下载。无外部依赖，全部在浏览器本地完成。 */
(function () {
  "use strict";

  var CREEPER = [
    "EEEEEEEEEE",
    "EGGGGGGGGE",
    "EGGGGGGGGE",
    "EGGBBBBBGE",
    "EGBBBBBBBE",
    "EGBBGGBBBE",
    "EGBBBBBBBE",
    "EGGBBBBBGE",
    "EGGGGGGGGE",
    "EEEEEEEEEE",
  ];
  var CREEPER_COLORS = { E: "#376f24", G: "#7ac74f", B: "#181812" };

  var PAGE_W = 800;
  var PAGE_H = 1131;
  var MARGIN_X = 66;
  var MARGIN_TOP = 104;
  var MARGIN_BOTTOM = 104;
  var CONTENT_W = PAGE_W - MARGIN_X * 2;
  var CONTENT_BOTTOM = PAGE_H - MARGIN_BOTTOM;

  var INK = "#162230";
  var INK_SOFT = "#4a5768";
  var INK_FAINT = "#7b8798";
  var LINE = "#d7e0ec";
  var PAPER = "#f3f6fb";
  var ACCENT = "#2f6fbf";

  var FONT_SERIF = '"KULIPA Serif", "Noto Serif SC", "Songti SC", serif';
  var FONT_SANS = '"Instrument Sans", "Noto Sans SC", system-ui, sans-serif';

  /* 每个版式的字号 / 行高 / 段前间距 / 字重 / 颜色 */
  var STYLES = {
    eyebrow: { size: 15, leading: 1.7, before: 0, weight: 600, color: ACCENT, font: FONT_SANS, tracking: 0.18 },
    title: { size: 34, leading: 1.42, before: 14, weight: 700, color: INK, font: FONT_SERIF },
    deck: { size: 16.5, leading: 1.7, before: 14, weight: 400, color: INK_SOFT, font: FONT_SERIF },
    meta: { size: 12.5, leading: 1.7, before: 8, weight: 500, color: INK_FAINT, font: FONT_SANS, tracking: 0.06 },
    h2: { size: 23, leading: 1.5, before: 26, weight: 650, color: INK, font: FONT_SERIF },
    h3: { size: 19, leading: 1.52, before: 18, weight: 600, color: INK, font: FONT_SERIF },
    p: { size: 17, leading: 2.02, before: 12, weight: 400, color: INK, font: FONT_SERIF },
    li: { size: 17, leading: 1.98, before: 4, weight: 400, color: INK, font: FONT_SERIF },
    quote: { size: 16, leading: 1.95, before: 14, weight: 400, color: INK_SOFT, font: FONT_SERIF },
  };

  function el(selector) {
    return document.querySelector(selector);
  }

  function text(node, fallback) {
    if (!node) return fallback || "";
    return (node.textContent || "").replace(/\s+/g, " ").trim();
  }

  /* 把文章正文 DOM 拆成可排版的块 */
  function extractBlocks(prose) {
    var blocks = [];
    if (!prose) return blocks;
    var children = prose.children;
    for (var i = 0; i < children.length; i++) {
      var node = children[i];
      var tag = node.tagName.toLowerCase();
      if (tag === "h2" || tag === "h3" || tag === "h4") {
        blocks.push({ type: tag === "h2" ? "h2" : "h3", text: text(node) });
      } else if (tag === "p") {
        blocks.push({ type: "p", text: text(node) });
      } else if (tag === "ul" || tag === "ol") {
        var items = node.querySelectorAll(":scope > li");
        for (var j = 0; j < items.length; j++) {
          blocks.push({ type: "li", text: text(items[j]) });
        }
      } else if (tag === "blockquote") {
        var inner = node.querySelectorAll("p,li");
        if (inner.length === 0) inner = [node];
        for (var k = 0; k < inner.length; k++) {
          blocks.push({ type: "quote", text: text(inner[k]) });
        }
      } else {
        var raw = text(node);
        if (raw) blocks.push({ type: "p", text: raw });
      }
    }
    return blocks;
  }

  /* 逐字/逐词拆行：CJK 逐字，拉丁字母成词 */
  var CJK_RE = /[\u2E80-\u9FFF\uF900-\uFAFF\uFF00-\uFFEF]/;
  function tokenize(str) {
    var tokens = [];
    var word = "";
    for (var i = 0; i < str.length; i++) {
      var ch = str[i];
      if (ch === " " || ch === "\t") {
        if (word) { tokens.push(word); word = ""; }
        tokens.push(" ");
      } else if (CJK_RE.test(ch)) {
        if (word) { tokens.push(word); word = ""; }
        tokens.push(ch);
      } else {
        word += ch;
      }
    }
    if (word) tokens.push(word);
    return tokens;
  }

  function wrapLine(ctx, line, tokens, maxW, out) {
    for (var i = 0; i < tokens.length; i++) {
      var tok = tokens[i];
      if (tok === " ") continue;
      var candidate = line.length > 0 ? line + " " + tok : tok;
      if (ctx.measureText(candidate).width > maxW && line.length > 0) {
        out.push(line);
        line = tok;
      } else {
        line = candidate;
      }
      while (ctx.measureText(line).width > maxW && line.length > 1) {
        var cut = line.length - 1;
        while (cut > 1 && ctx.measureText(line.slice(0, cut)).width > maxW) cut--;
        out.push(line.slice(0, cut));
        line = line.slice(cut);
      }
    }
    out.push(line);
    return out;
  }

  function buildFlow(article) {
    var flow = [];
    var kicker = text(el(".article-kicker"), "");
    if (kicker) flow.push({ type: "eyebrow", text: kicker });
    var title = text(el(".article-title"), "");
    if (title) flow.push({ type: "title", text: title });
    var deck = text(el(".article-deck"), "");
    if (deck) flow.push({ type: "deck", text: deck });
    var meta = text(el(".article-meta-line"), "");
    if (meta) flow.push({ type: "meta", text: meta });
    var prose = el(".article-prose");
    var blocks = extractBlocks(prose);
    for (var i = 0; i < blocks.length; i++) flow.push(blocks[i]);
    var takeaway = text(el(".takeaway p"), "");
    if (takeaway) {
      flow.push({ type: "h2", text: "可带走的一点" });
      flow.push({ type: "quote", text: takeaway });
    }
    return flow;
  }

  /* 分页：产出每页的排版行 {text, style, x, y} */
  function paginate(flow) {
    var canvas = document.createElement("canvas");
    var ctx = canvas.getContext("2d");
    var pages = [];
    var cur = { lines: [], y: MARGIN_TOP };
    pages.push(cur);

    function startPage() {
      cur = { lines: [], y: MARGIN_TOP };
      pages.push(cur);
    }

    for (var i = 0; i < flow.length; i++) {
      var item = flow[i];
      var style = STYLES[item.type] || STYLES.p;
      ctx.font = style.weight + " " + style.size + "px " + style.font;
      var lines = [];
      wrapLine(ctx, "", tokenize(item.text), CONTENT_W, lines);
      if (lines.length === 0) continue;

      var lead = style.leading * style.size;
      var gap = i === 0 ? 0 : style.before;
      if (cur.y + gap + lead > CONTENT_BOTTOM && cur.lines.length > 0) {
        startPage();
        gap = 0;
      }
      cur.y += gap;
      for (var j = 0; j < lines.length; j++) {
        if (cur.y + lead > CONTENT_BOTTOM) {
          startPage();
          gap = 0;
        }
        cur.lines.push({ text: lines[j], style: item.type, x: MARGIN_X, y: cur.y });
        cur.y += lead;
      }
    }
    return pages;
  }

  function drawCreeper(ctx, x, y, size) {
    var cell = size / 10;
    for (var r = 0; r < CREEPER.length; r++) {
      for (var c = 0; c < CREEPER[r].length; c++) {
        var ch = CREEPER[r][c];
        if (CREEPER_COLORS[ch]) {
          ctx.fillStyle = CREEPER_COLORS[ch];
          ctx.fillRect(x + c * cell, y + r * cell, cell + 0.6, cell + 0.6);
        }
      }
    }
  }

  function renderPage(page, index, total, title, columnLabel, slug, siteName) {
    var canvas = document.createElement("canvas");
    canvas.width = PAGE_W;
    canvas.height = PAGE_H;
    var ctx = canvas.getContext("2d");
    ctx.fillStyle = PAPER;
    ctx.fillRect(0, 0, PAGE_W, PAGE_H);
    ctx.strokeStyle = LINE;
    ctx.lineWidth = 1;
    ctx.strokeRect(0.5, 0.5, PAGE_W - 1, PAGE_H - 1);

    /* 页眉 */
    drawCreeper(ctx, MARGIN_X, 46, 18);
    ctx.fillStyle = INK;
    ctx.font = "600 15px " + FONT_SANS;
    ctx.textBaseline = "middle";
    ctx.fillText(siteName, MARGIN_X + 28, 56);
    ctx.fillStyle = INK_FAINT;
    ctx.font = "500 12px " + FONT_SANS;
    ctx.textAlign = "right";
    ctx.fillText(columnLabel || "手记", PAGE_W - MARGIN_X, 56);
    ctx.textAlign = "left";
    ctx.strokeStyle = LINE;
    ctx.beginPath();
    ctx.moveTo(MARGIN_X, 80);
    ctx.lineTo(PAGE_W - MARGIN_X, 80);
    ctx.stroke();

    /* 正文行 */
    for (var i = 0; i < page.lines.length; i++) {
      var line = page.lines[i];
      var st = STYLES[line.style] || STYLES.p;
      ctx.font = st.weight + " " + st.size + "px " + st.font;
      ctx.fillStyle = st.color;
      ctx.textBaseline = "top";
      var lh = st.leading * st.size;
      if (line.y + lh > CONTENT_BOTTOM) continue;
      if (line.style === "li") {
        ctx.fillText("·  " + line.text, line.x, line.y);
      } else if (line.style === "eyebrow" || line.style === "meta") {
        ctx.letterSpacing = st.tracking ? st.tracking + "px" : "0px";
        ctx.fillText(line.text, line.x, line.y);
        ctx.letterSpacing = "0px";
      } else {
        ctx.fillText(line.text, line.x, line.y);
      }
    }

    /* 页脚 */
    ctx.strokeStyle = LINE;
    ctx.beginPath();
    ctx.moveTo(MARGIN_X, PAGE_H - 62);
    ctx.lineTo(PAGE_W - MARGIN_X, PAGE_H - 62);
    ctx.stroke();
    ctx.fillStyle = INK_FAINT;
    ctx.font = "500 11.5px " + FONT_SANS;
    ctx.textBaseline = "middle";
    ctx.fillText(siteName + " · " + slug, MARGIN_X, PAGE_H - 46);
    ctx.textAlign = "right";
    ctx.fillStyle = ACCENT;
    ctx.font = "600 12.5px " + FONT_SANS;
    var label = String(index + 1).padStart(2, "0") + " / " + String(total).padStart(2, "0");
    ctx.fillText(label, PAGE_W - MARGIN_X, PAGE_H - 46);
    ctx.textAlign = "left";

    return canvas;
  }

  /* ---- 最小 ZIP（仅 store，无压缩）---- */
  var CRC_TABLE = (function () {
    var table = new Uint32Array(256);
    for (var n = 0; n < 256; n++) {
      var c = n;
      for (var k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
      table[n] = c >>> 0;
    }
    return table;
  })();

  function crc32(bytes) {
    var c = 0xffffffff;
    for (var i = 0; i < bytes.length; i++) {
      c = CRC_TABLE[(c ^ bytes[i]) & 0xff] ^ (c >>> 8);
    }
    return (c ^ 0xffffffff) >>> 0;
  }

  function zipFiles(files) {
    var enc = new TextEncoder();
    var chunks = [];
    var central = [];
    var offset = 0;

    function u16(arr, v) { arr.push(v & 0xff, (v >>> 8) & 0xff); }
    function u32(arr, v) { arr.push(v & 0xff, (v >>> 8) & 0xff, (v >>> 16) & 0xff, (v >>> 24) & 0xff); }

    var dosDate = ((46 << 9) | (12 << 5) | 19) >>> 0; // 2026-12-19
    var dosTime = 0;

    for (var i = 0; i < files.length; i++) {
      var name = files[i].name;
      var data = files[i].bytes;
      var nameBytes = enc.encode(name);
      var crc = crc32(data);

      var local = [];
      u32(local, 0x04034b50);
      u16(local, 20);
      u16(local, 0);
      u16(local, 0);
      u16(local, dosTime);
      u16(local, dosDate);
      u32(local, crc);
      u32(local, data.length);
      u32(local, data.length);
      u16(local, nameBytes.length);
      u16(local, 0);
      chunks.push(new Uint8Array(local));
      chunks.push(nameBytes);
      chunks.push(data);

      var cd = [];
      u32(cd, 0x02014b50);
      u16(cd, 20);
      u16(cd, 20);
      u16(cd, 0);
      u16(cd, 0);
      u16(cd, dosTime);
      u16(cd, dosDate);
      u32(cd, crc);
      u32(cd, data.length);
      u32(cd, data.length);
      u16(cd, nameBytes.length);
      u16(cd, 0);
      u16(cd, 0);
      u16(cd, 0);
      u16(cd, 0);
      u32(cd, 0);
      u32(cd, offset);
      central.push(new Uint8Array(cd));
      central.push(nameBytes);

      offset += local.length / 4 + nameBytes.length + data.length;
    }

    var centralBytes = [];
    var centralSize = 0;
    for (var j = 0; j < central.length; j++) {
      chunks.push(central[j]);
      centralSize += central[j].length;
    }

    var eocd = [];
    u32(eocd, 0x06054b50);
    u16(eocd, 0);
    u16(eocd, 0);
    u16(eocd, files.length);
    u16(eocd, files.length);
    u32(eocd, centralSize);
    u32(eocd, offset);
    u16(eocd, 0);
    chunks.push(new Uint8Array(eocd));

    var total = 0;
    for (var t = 0; t < chunks.length; t++) total += chunks[t].length;
    var out = new Uint8Array(total);
    var pos = 0;
    for (var p = 0; p < chunks.length; p++) {
      out.set(chunks[p], pos);
      pos += chunks[p].length;
    }
    return out;
  }

  function download(bytes, filename) {
    var blob = new Blob([bytes], { type: "application/zip" });
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(function () { URL.revokeObjectURL(url); }, 2000);
  }

  function setBusy(button, busy) {
    if (!button) return;
    if (busy) {
      button.dataset.label = button.innerHTML;
      button.disabled = true;
      button.innerHTML = '<span class="export-spinner" aria-hidden="true"></span><span>正在生成…</span>';
    } else {
      if (button.dataset.label) button.innerHTML = button.dataset.label;
      button.disabled = false;
    }
  }

  async function runExport(button) {
    var article = el(".article-shell");
    if (!article) return;
    setBusy(button, true);
    try {
      if (document.fonts && document.fonts.ready) {
        try { await document.fonts.ready; } catch (e) { /* 忽略 */ }
      }
      await new Promise(function (r) { setTimeout(r, 60); });

      var slug = article.getAttribute("data-article-slug") || "note";
      var title = text(el(".article-title"), "文章");
      var columnLabel = text(el(".article-kicker"), "手记");
      var siteName = text(el(".article-author-name"), "苦力怕.KULIPA");
      var flow = buildFlow(article);
      if (flow.length === 0) throw new Error("没有可导出的内容。");

      var pages = paginate(flow);
      var files = [];
      for (var i = 0; i < pages.length; i++) {
        var canvas = renderPage(pages[i], i, pages.length, title, columnLabel, slug, siteName);
        var blob = await new Promise(function (resolve) {
          canvas.toBlob(function (b) { resolve(b); }, "image/png");
        });
        if (!blob) throw new Error("图片生成失败。");
        var bytes = await blob.arrayBuffer();
        var name = slug + "-" + String(i + 1).padStart(2, "0") + ".png";
        files.push({ name: name, bytes: new Uint8Array(bytes) });
      }
      var zipBytes = zipFiles(files);
      download(zipBytes, slug + ".zip");
    } catch (err) {
      window.alert("导出失败：" + (err && err.message ? err.message : err));
    } finally {
      setBusy(button, false);
    }
  }

  function init() {
    var triggers = document.querySelectorAll("[data-export-images]");
    if (!triggers.length) return;
    for (var i = 0; i < triggers.length; i++) {
      (function (btn) {
        btn.addEventListener("click", function () {
          runExport(btn);
        });
      })(triggers[i]);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
