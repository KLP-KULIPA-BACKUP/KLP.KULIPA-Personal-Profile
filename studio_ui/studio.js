/* ==========================================================================
   KULIPA Studio — interaction. Keep it small, direct, and quiet.
   ========================================================================== */
(() => {
  "use strict";

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const state = {
    site: null,
    posts: [],
    git: null,
    current: null,          // slug currently shown
    kind: "write",          // write | read
    detailOpen: false,
    dirty: {},              // slug -> Set(field)
    saveTimers: {},
    lastSaved: {},
    pendingPreview: null,
  };

  const dom = {};
  let booted = false;

  /* ------------------------------------------------------------------ utils */
  const todayISO = () => new Date().toISOString().slice(0, 10);
  const fmtDate = (value) => value || "";
  const fmtLocal = (value) => {
    if (!value) return "";
    const d = new Date(`${value}T00:00:00`);
    if (isNaN(d)) return value;
    return `${d.getFullYear()}.${String(d.getMonth() + 1).padStart(2, "0")}.${String(d.getDate()).padStart(2, "0")}`;
  };
  const slugify = (value) => String(value || "").toLowerCase().trim().replace(/[^a-z0-9\u4e00-\u9fff]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 80);
  const uniqSlug = (value) => {
    const base = slugify(value) || `post-${Date.now()}`;
    let slug = base;
    let i = 2;
    while (state.posts.some((p) => p.slug === slug)) { slug = `${base}-${i++}`; }
    return slug;
  };
  const minutesFor = (body) => Math.max(1, Math.round((String(body || "").match(/\S+/g) || []).length / 320));
  const readingProgress = (body) => Math.max(1, minutesFor(body));
  const sanitizeFilename = (name) => String(name || "").replace(/[\\/:*?"<>|]+/g, "-").slice(0, 90) || "post";
  const oneOf = (obj, keys) => {
    const out = {};
    for (const key of keys) { if (obj && obj[key] !== undefined) out[key] = obj[key]; }
    return out;
  };

  async function request(method, url, body) {
    const init = { method, headers: { Accept: "application/json" }, cache: "no-store" };
    if (body !== undefined) {
      init.headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(body);
    }
    const response = await fetch(url, init);
    const text = await response.text();
    let data = null;
    if (text) { try { data = JSON.parse(text); } catch { data = { detail: text.slice(0, 300) }; } }
    if (!response.ok) {
      const message = data && data.detail ? data.detail : `请求失败（${response.status}）`;
      const error = new Error(message);
      error.status = response.status;
      throw error;
    }
    return data;
  }
  const get = (url) => request("GET", url);
  const post = (url, body) => request("POST", url, body);
  const put = (url, body) => request("PUT", url, body);
  const del = (url) => request("DELETE", url);

  /* -------------------------------------------------------------- toasts */
  function toast(message, kind = "info") {
    const node = document.createElement("div");
    node.className = `toast${kind === "error" ? " is-error" : ""}`;
    node.setAttribute("role", kind === "error" ? "alert" : "status");
    node.innerHTML = `<span class="toast-mark" aria-hidden="true">${kind === "error" ? "⚠" : "✿"}</span><span>${esc(message)}</span>`;
    dom.toastRegion.appendChild(node);
    const remove = () => { node.classList.add("is-leaving"); setTimeout(() => node.remove(), 240); };
    setTimeout(remove, kind === "error" ? 5200 : 2800);
    node.addEventListener("click", remove);
  }

  /* --------------------------------------------------------------- modal */
  function closeModal() {
    if (dom.modal.open) { dom.modal.close(); }
  }
  function openModal(title, contentHTML) {
    dom.modalTitle.textContent = title;
    dom.modalBody.innerHTML = contentHTML;
    dom.modal.open = true;
    const first = $("input, button", dom.modalBody);
    if (first) first.focus();
  }
  dom.modalCancel?.addEventListener?.("click", closeModal);

  /* -------------------------------------------------------------- boot */
  function setBoot(message, done) {
    if (!dom.boot) return;
    if (done) {
      dom.boot.classList.add("is-done");
      setTimeout(() => dom.boot.remove(), 320);
      booted = true;
      return;
    }
    if (message) dom.bootText.textContent = message;
  }
  async function boot() {
    try {
      setBoot("正在打开写作台…");
      const [site, data] = await Promise.all([get("/api/site"), get("/api/state")]);
      state.site = site;
      state.posts = data.posts || [];
      state.git = data.git || null;
      renderSiteForm();
      renderPublish();
      renderPostList();
      renderGitIndicator();
      // Open the newest published post, or start a fresh note.
      const latest = [...state.posts].sort((a, b) => String(b.date).localeCompare(String(a.date))).find((p) => p.status === "published");
      if (latest) {
        loadPost(latest.slug);
      } else {
        showEmptyEditor();
      }
      setBoot(null, true);
    } catch (error) {
      setBoot(`无法连接写作台：${error.message}`);
      dom.bootText.textContent = `无法连接写作台：${error.message}`;
      const retry = document.createElement("button");
      retry.className = "btn btn-quiet";
      retry.type = "button";
      retry.style.marginTop = "14px";
      retry.textContent = "重新连接";
      retry.addEventListener("click", () => location.reload());
      dom.boot.appendChild(retry);
    }
  }

  /* ----------------------------------------------------------- sidebar UI */
  function setActiveTab(key) {
    $$(".side-tab").forEach((tab) => tab.setAttribute("aria-selected", String(tab.dataset.tab === key)));
    $$(".side-pane").forEach((pane) => pane.classList.toggle("is-active", pane.dataset.pane === key));
    if (key !== "posts") { saveCurrent(true); }
    if (key === "publish") { refreshGit(); }
    if (key === "site") { renderSiteForm(); }
  }
  function toggleSidebar(force) {
    const open = force ?? !dom.studioBody.classList.contains("sidebar-open");
    dom.studioBody.classList.toggle("sidebar-open", open);
    dom.sidebarScrim.hidden = !open;
    const button = $("#btn-toggle-sidebar");
    if (button) {
      button.setAttribute("aria-expanded", String(open));
      button.title = open ? "收起目录" : "展开目录";
    }
  }

  /* -------------------------------------------------------------- posts */
  function renderPostList() {
    const query = $("#list-search")?.value.trim().toLowerCase() || "";
    const filter = $("#list-filter")?.value || "all";
    const draftFilter = $("#list-status")?.value || "all";
    const items = state.posts.filter((post) => {
      if (draftFilter === "published" && post.status !== "published") return false;
      if (draftFilter === "drafts" && post.status !== "draft") return false;
      if (!query) return true;
      const haystack = [post.title, post.summary, post.column, post.axis, post.date, ...(post.tags || []), post.body].join(" ").toLowerCase();
      return haystack.includes(query);
    });
    const published = items.filter((p) => p.status === "published").sort((a, b) => String(b.date).localeCompare(String(a.date)));
    const drafts = items.filter((p) => p.status !== "published").sort((a, b) => String(b.date).localeCompare(String(a.date)));
    const html = [];
    if (filter === "intj") {
      const only = published.filter((p) => p.column === "intj");
      html.push(groupLabel("INTJ · 记录", only.length));
      html.push(only.map(postItem).join(""));
      const dIntj = drafts.filter((p) => p.column === "intj");
      html.push(groupLabel("INTJ 草稿", dIntj.length));
      html.push(dIntj.map(postItem).join(""));
    } else if (filter === "notes") {
      const only = published.filter((p) => p.column === "notes");
      html.push(groupLabel("手记", only.length));
      html.push(only.map(postItem).join(""));
      const dNotes = drafts.filter((p) => p.column === "notes");
      html.push(groupLabel("手记草稿", dNotes.length));
      html.push(dNotes.map(postItem).join(""));
    } else {
      html.push(groupLabel("已发布", published.length));
      html.push(published.map(postItem).join(""));
      html.push(groupLabel("草稿", drafts.length));
      html.push(drafts.map(postItem).join(""));
    }
    dom.postList.innerHTML = html.join("") || `<div class="post-list-empty">还没有文章。点上方「新建手记」开始写。</div>`;
    $$(".post-item", dom.postList).forEach((item) => item.addEventListener("click", () => loadPost(item.dataset.slug)));
    markSelected();
  }
  function groupLabel(label, count) {
    return `<div class="post-group-label">${esc(label)}<span>${count}</span></div>`;
  }
  function postItem(post) {
    const dirty = !!state.dirty[post.slug]?.size;
    return `
      <button type="button" class="post-item${post.status !== "published" ? " is-draft" : ""}${post.slug === state.current ? " is-selected" : ""}" data-slug="${esc(post.slug)}">
        <span class="post-item-title">${esc(post.title)}</span>
        <span class="post-item-meta">
          <time>${esc(fmtLocal(post.date))}</time>
          ${post.column === "intj" ? `<span class="mi-intj">INTJ</span>` : `<span class="mi-notes">手记</span>`}
          ${post.status !== "published" ? `<span class="mi-draft">草稿</span>` : ""}
          ${post.sample ? `<span class="mi-sample">示例</span>` : ""}
          ${dirty ? `<span class="mi-unsaved">未保存</span>` : ""}
        </span>
      </button>`;
  }
  function markSelected() {
    $$(".post-item", dom.postList).forEach((item) => item.classList.toggle("is-selected", item.dataset.slug === state.current));
  }
  function filterChips() {
    const chip = document.createDocumentFragment();
    [["all", "全部"], ["intj", "INTJ"], ["notes", "手记"]]
      .forEach(([value, label]) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = `filter-chip${value === ($("#list-filter")?.value || "all") ? " is-active" : ""}`;
        btn.dataset.filter = value;
        btn.textContent = label;
        chip.appendChild(btn);
      });
    return chip;
  }

  function postsPaneInit() {
    dom.postList = $("#post-list");
    const filterBar = $(".post-filters");
    if (filterBar && !filterBar.childElementCount) {
      filterBar.appendChild(filterChips());
      $$(".filter-chip", filterBar).forEach((btn) => btn.addEventListener("click", () => {
        $("#list-filter").value = btn.dataset.filter;
        renderPostList();
        $$(".filter-chip", filterBar).forEach((b) => b.classList.toggle("is-active", b.dataset.filter === btn.dataset.filter));
      }));
    }
    const search = $("#list-search");
    search?.addEventListener("input", () => renderPostList());
    $("#list-status")?.addEventListener("change", renderPostList);
    $("#btn-new-note")?.addEventListener("click", () => createPost("notes"));
    $("#btn-new-intj")?.addEventListener("click", () => createPost("intj"));
  }

  async function createPost(column) {
    const title = column === "intj" ? "新的 INTJ 记录" : "新的手记";
    const payload = {
      title,
      column,
      status: "draft",
      date: todayISO(),
      sample: false,
      axis: column === "intj" ? "present" : "present",
      tags: [],
    };
    try {
      const post = await post("/api/posts", payload);
      state.posts.push(post);
      renderPostList();
      loadPost(post.slug, true);
      toast(column === "intj" ? "已创建 INTJ 记录" : "已创建手记");
    } catch (error) {
      toast(error.message, "error");
    }
  }

  function findPost(slug) {
    return state.posts.find((p) => p.slug === slug) || null;
  }
  async function loadPost(slug, skipSave = false) {
    if (slug && slug !== state.current) {
      if (!skipSave) await saveCurrent(true);
    }
    let post = findPost(slug);
    if (!post) {
      try {
        post = await get(`/api/posts/${encodeURIComponent(slug)}`);
        const index = state.posts.findIndex((p) => p.slug === slug);
        if (index >= 0) state.posts[index] = post; else state.posts.push(post);
      } catch (error) {
        toast(`无法打开 ${esc(slug)}：${error.message}`, "error");
        return;
      }
    }
    state.current = post.slug;
    state.dirty[post.slug] = new Set();
    state.kind = "write";
    dom.emptyEditor.hidden = true;
    dom.editorLayout.hidden = false;
    dom.sidebar.classList.remove("is-active");
    renderEditor();
    renderPostList();
    const target = $("#doc-body");
    if (target) target.focus();
  }
  function showEmptyEditor() {
    state.current = null;
    dom.editorLayout.hidden = true;
    dom.emptyEditor.hidden = false;
    dom.toolbar.hidden = true;
    markSelected();
  }

  /* --------------------------------------------------------------- editor */
  function currentPost() {
    return findPost(state.current);
  }
  function kindLabel(post) {
    if (!post) return "手记";
    if (post.column === "intj") {
      const axis = { past: "过去", present: "当下", future: "未来" }[post.axis] || post.axis || "当下";
      return `INTJ · ${axis}`;
    }
    return "手记";
  }
  function renderEditor() {
    const post = currentPost();
    if (!post) { showEmptyEditor(); return; }
    dom.toolbar.hidden = false;
    dom.toolbarCrumb.textContent = `${kindLabel(post)} · ${post.status === "published" ? "已发布" : "草稿"}`;
    dom.docKind.textContent = kindLabel(post);
    $("#doc-title").value = post.title || "";
    $("#doc-summary").value = post.summary || "";
    $("#doc-body").value = post.body || "";
    dom.docTitle.value = post.title || "";
    dom.docSummary.value = post.summary || "";
    dom.docBody.value = post.body || "";
    dom.draftDot.hidden = true;
    dom.draftDot.className = "draft-dot";
    $("#doc-date").value = post.date || "";
    $("#doc-tags").value = (post.tags || []).join(", ");
    $("#doc-slug").value = post.slug || "";
    $("#doc-slug").disabled = true;
    $("#doc-status").checked = post.status === "published";
    $("#doc-featured").checked = !!post.featured;
    $("#doc-sample").checked = !!post.sample;
    $("#doc-axis").value = post.axis || "present";
    if (post.column !== "intj") $("#doc-axis-field").hidden = true;
    $("#doc-takeaway").value = post.takeaway || "";
    updateStats();
    updateDetailDrawerState();
    dom.detailOpen = false;
    dom.detailsDrawer.open = false;
    dom.readArea.innerHTML = renderMarkdownSafe(post.body || "");
    dom.writeArea.hidden = false;
    dom.readArea.hidden = true;
    dom.docBody.hidden = true;
    dom.docStats.hidden = true;
    dom.docTitle.hidden = false;
    dom.docSummary.hidden = false;
    dom.writingTools.hidden = false;
    dom.mobileTabs.hidden = false;
    setKind("write");
    dom.detailToggle?.setAttribute?.("aria-expanded", "false");
    updateSaveIndicator();
  }
  function setKind(kind) {
    state.kind = kind;
    const isRead = kind === "read";
    dom.docTitle.hidden = isRead;
    dom.docSummary.hidden = isRead;
    dom.writingTools.hidden = isRead;
    dom.writeArea.hidden = isRead;
    dom.readArea.hidden = !isRead;
    dom.docStats.hidden = !isRead;
    dom.mobileTabs.hidden = true;
    if (isRead) {
      dom.readArea.innerHTML = renderMarkdownSafe(dom.docBody.value || "");
      updateStats();
      scrollEditorTop();
    } else {
      dom.docBody.value = currentPost()?.body || "";
      updateStats();
    }
    $$(".mobile-editor-tabs button").forEach((btn) => btn.setAttribute("aria-selected", String(btn.dataset.mode === kind)));
  }
  function updateStats() {
    const post = currentPost();
    if (!post) return;
    const body = dom.docBody.value || "";
    const words = (body.match(/\S+/g) || []).length;
    const minutes = readingProgress(body);
    dom.docStats.textContent = `${words.toLocaleString("en-US")} 字 · 约 ${minutes} 分钟 · ${fmtLocal(post.date)}`;
    if (dom.readArea) dom.readArea.setAttribute("data-words", String(words));
  }
  function updateDetailDrawerState() {
    const open = dom.detailOpen;
    dom.detailToggle?.setAttribute("aria-expanded", String(open));
    dom.detailsDrawer.open = open;
  }
  function scrollEditorTop() {
    dom.editorScroll.scrollTo({ top: 0, behavior: "smooth" });
  }

  /* ------------------------------------------------- markdown preview */
  function renderMarkdownSafe(text) {
    const holder = document.createElement("div");
    try {
      holder.innerHTML = window.KULIPA_MARKDOWN?.render ? window.KULIPA_MARKDOWN.render(text) : `<pre>${esc(text)}</pre>`;
    } catch {
      holder.innerHTML = `<pre>${esc(text)}</pre>`;
    }
    return holder.innerHTML;
  }
  function schedulePreview() {
    const body = dom.docBody.value || "";
    clearTimeout(state.pendingPreview);
    state.pendingPreview = setTimeout(async () => {
      const post = currentPost();
      if (!post) return;
      try {
        const result = await post("/api/preview", { markdown: body });
        dom.readArea.innerHTML = result.html;
        dom.readArea.setAttribute("data-words", String(result.word_count ?? 0));
      } catch (error) {
        dom.readArea.textContent = error.message;
      }
    }, 240);
  }

  /* -------------------------------------------------------------- saving */
  function markDirty(field) {
    if (!state.current) return;
    if (!state.dirty[state.current]) state.dirty[state.current] = new Set();
    state.dirty[state.current].add(field);
    updateSaveIndicator();
  }
  function clearDirty(field) {
    if (!state.current) return;
    if (state.dirty[state.current]) state.dirty[state.current].delete(field);
    updateSaveIndicator();
  }
  function updateSaveIndicator() {
    const dirty = state.current && state.dirty[state.current]?.size > 0;
    dom.saveState.dataset.state = dirty ? "dirty" : "clean";
    dom.saveStateText.textContent = dirty ? "有未保存的修改" : "已保存";
    dom.saveButton.classList.toggle("is-dirty", dirty);
    dom.draftDot.hidden = !dirty;
    dom.draftDot.className = `draft-dot ${dirty ? "is-draft" : "is-saved"}`;
    if (!dirty) {
      const post = currentPost();
      dom.draftDot.title = post?.status === "published" ? "已发布" : "草稿";
    } else {
      dom.draftDot.title = "未保存";
    }
    markSelected();
  }
  function collectPost() {
    const post = currentPost();
    if (!post) return null;
    const tags = (dom.docTags.value || "").split(/[,，、]/).map((t) => t.trim()).filter(Boolean);
    const title = dom.docTitle.value.trim();
    return {
      title,
      summary: dom.docSummary.value.trim(),
      body: dom.docBody.value,
      column: post.column || "notes",
      axis: post.column === "intj" ? (dom.docAxis.value || "present") : "present",
      date: dom.docDate.value || todayISO(),
      tags,
      takeaway: dom.docTakeaway.value.trim(),
      status: dom.docStatus.checked ? "published" : "draft",
      featured: dom.docFeatured.checked,
      sample: dom.docSample.checked,
    };
  }
  function scheduleSave() {
    if (!state.current) return;
    clearTimeout(state.saveTimers[state.current]);
    state.saveTimers[state.current] = setTimeout(() => saveCurrent(true), 650);
  }
  async function saveCurrent(silent = false) {
    if (!state.current) return true;
    const post = currentPost();
    if (!post) return false;
    const payload = collectPost();
    if (payload.title === post.title && payload.summary === post.summary && payload.body === post.body &&
      payload.date === post.date && payload.takeaway === (post.takeaway || "") && payload.status === post.status &&
      payload.featured === !!post.featured && payload.sample === !!post.sample && payload.axis === (post.axis || "present") &&
      (payload.tags || []).join(",") === (post.tags || []).join(",")) {
      // Nothing meaningful changed; still clear dirty state.
      state.dirty[post.slug] = new Set();
      updateSaveIndicator();
      return true;
    }
    dom.saveState.dataset.state = "saving";
    dom.saveStateText.textContent = "正在保存…";
    try {
      const saved = await put(`/api/posts/${encodeURIComponent(post.slug)}`, payload);
      const index = state.posts.findIndex((p) => p.slug === saved.slug);
      if (index >= 0) state.posts[index] = saved; else state.posts.push(saved);
      state.dirty[post.slug] = new Set();
      renderPostList();
      updateSaveIndicator();
      if (!silent) toast("已保存到本机");
      return true;
    } catch (error) {
      dom.saveState.dataset.state = "error";
      dom.saveStateText.textContent = "保存失败";
      toast(error.message, "error");
      return false;
    }
  }

  /* --------------------------------------------------------- toolbar */
  function toolbarInit() {
    dom.toolbar = $("#toolbar");
    dom.toolbarCrumb = $("#toolbar-crumb");
    dom.saveButton = $("#btn-save");
    dom.saveState = $("#save-state");
    dom.saveStateText = $("#save-state-text");
    dom.draftDot = $("#draft-dot");
    dom.docKind = $("#doc-kind");
    dom.docStats = $("#doc-stats");
    dom.docTitle = $("#doc-title");
    dom.docSummary = $("#doc-summary");
    dom.docBody = $("#doc-body");
    dom.docTags = $("#doc-tags");
    dom.docDate = $("#doc-date");
    dom.docSlug = $("#doc-slug");
    dom.docStatus = $("#doc-status");
    dom.docFeatured = $("#doc-featured");
    dom.docSample = $("#doc-sample");
    dom.docAxis = $("#doc-axis");
    dom.docTakeaway = $("#doc-takeaway");
    dom.writeArea = $("#write-area");
    dom.readArea = $("#read-area");
    dom.writingTools = $("#writing-tools");
    dom.mobileTabs = $("#mobile-editor-tabs");
    dom.detailsDrawer = $("#details-drawer");
    dom.detailToggle = $("#btn-details");
    dom.editorScroll = $("#editor-scroll");
    dom.editorLayout = $("#editor-layout");
    dom.emptyEditor = $("#empty-editor");
    dom.studioBody = $("#studio-body");
    dom.sidebar = $("#sidebar");
    dom.sidebarScrim = $("#sidebar-scrim");
    dom.toastRegion = $("#toast-region");
    dom.modal = $("#modal");
    dom.modalTitle = $("#modal-title");
    dom.modalBody = $("#modal-body");
    dom.modalCancel = $("#modal-cancel");
    dom.boot = $("#boot-screen");
    dom.bootText = $("#boot-text");
    dom.postList = $("#post-list");

    dom.saveButton.addEventListener("click", () => saveCurrent(false));
    $("#btn-publish-now").addEventListener("click", publishNow);
    $("#btn-preview-article").addEventListener("click", () => {
      if (!state.current) return;
      saveCurrent(true).then(() => { window.open(`/preview/${encodeURIComponent(state.current)}`, "_blank", "noopener"); });
    });
    $("#btn-preview-site").addEventListener("click", () => { window.open("/index.html", "_blank", "noopener"); });
    $("#btn-toggle-sidebar").addEventListener("click", () => toggleSidebar());
    dom.sidebarScrim.addEventListener("click", () => toggleSidebar(false));
    $$(".side-tab").forEach((tab) => tab.addEventListener("click", () => setActiveTab(tab.dataset.tab)));
    dom.detailToggle.addEventListener("click", () => {
      dom.detailOpen = !dom.detailOpen;
      updateDetailDrawerState();
    });

    dom.docTitle.addEventListener("input", () => { markDirty("title"); scheduleSave(); });
    dom.docSummary.addEventListener("input", () => { markDirty("summary"); scheduleSave(); });
    dom.docBody.addEventListener("input", () => { markDirty("body"); scheduleSave(); schedulePreview(); updateStats(); });
    dom.docTags.addEventListener("input", () => { markDirty("tags"); scheduleSave(); });
    dom.docDate.addEventListener("change", () => { markDirty("date"); scheduleSave(); });
    dom.docTakeaway.addEventListener("input", () => { markDirty("takeaway"); scheduleSave(); });
    dom.docStatus.addEventListener("change", () => { markDirty("status"); scheduleSave(); renderEditor(); });
    dom.docFeatured.addEventListener("change", () => { markDirty("featured"); scheduleSave(); });
    dom.docSample.addEventListener("change", () => { markDirty("sample"); scheduleSave(); });
    dom.docAxis.addEventListener("change", () => { markDirty("axis"); scheduleSave(); renderEditor(); });

    $$(".writing-tools button").forEach((btn) => btn.addEventListener("click", () => insertMarkdown(btn.dataset.action)));
    $$(".mobile-editor-tabs button").forEach((btn) => btn.addEventListener("click", () => setKind(btn.dataset.mode)));
    $("#btn-delete").addEventListener("click", () => deleteCurrent());
    $("#btn-cancel-delete").addEventListener("click", closeModal);
    $("#btn-confirm-delete").addEventListener("click", () => {
      const slug = $("#delete-slug")?.value;
      if (slug) deletePost(slug);
      closeModal();
    });

    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        if (dom.modal.open) { closeModal(); return; }
        if (dom.studioBody.classList.contains("sidebar-open")) { toggleSidebar(false); return; }
        if (document.activeElement === dom.docBody || document.activeElement === dom.docTitle || document.activeElement === dom.docSummary) {
          document.activeElement.blur();
        }
        return;
      }
      if ((event.ctrlKey || event.metaKey) && (event.key === "s" || event.key === "S")) {
        event.preventDefault();
        saveCurrent(false);
      }
      if ((event.ctrlKey || event.metaKey) && (event.key === "k" || event.key === "K")) {
        event.preventDefault();
        const search = $("#list-search");
        if (search) { search.focus(); search.select(); }
      }
    });
    window.addEventListener("beforeunload", (event) => {
      if (state.current && state.dirty[state.current]?.size) {
        event.preventDefault();
        event.returnValue = "";
      }
    });
  }
  function insertMarkdown(action) {
    const target = dom.docBody;
    if (!target) return;
    target.focus();
    const value = target.value;
    const start = target.selectionStart ?? value.length;
    const end = target.selectionEnd ?? start;
    const before = value.slice(0, start);
    const after = value.slice(end);
    const blockStart = before.lastIndexOf("\n") + 1;
    let snippet = "";
    let caret = null;
    switch (action) {
      case "h2": snippet = "## 小标题\n"; break;
      case "quote": snippet = "> 在这里写下引述。\n"; break;
      case "list": snippet = "- 第一点\n- 第二点\n"; break;
      case "code": snippet = "```text\n代码或命令\n```\n"; break;
      case "hr": snippet = "\n---\n"; break;
      default: break;
    }
    const newValue = before + snippet + after;
    target.value = newValue;
    if (caret === null) caret = before.length + snippet.length;
    target.setSelectionRange(caret, caret);
    target.dispatchEvent(new Event("input", { bubbles: true }));
  }
  async function deleteCurrent() {
    if (!state.current) return;
    const post = currentPost();
    openModal("删除文章", `
      <div class="modal-body">
        <p>确定要删除《${esc(post?.title || state.current)}》吗？</p>
        <p>文章文件会从本机移除，已推送到 GitHub 的版本需要重新提交才能同步删除。此操作无法撤销。</p>
        <input type="hidden" id="delete-slug" value="${esc(state.current)}">
      </div>
      <div class="modal-actions">
        <button type="button" class="btn btn-quiet" id="btn-cancel-delete">先不删</button>
        <button type="button" class="btn btn-danger-solid" id="btn-confirm-delete">确认删除</button>
      </div>`);
  }
  async function deletePost(slug) {
    try {
      await del(`/api/posts/${encodeURIComponent(slug)}`);
      state.posts = state.posts.filter((p) => p.slug !== slug);
      delete state.dirty[slug];
      if (state.current === slug) {
        const latest = [...state.posts].sort((a, b) => String(b.date).localeCompare(String(a.date)))[0];
        if (latest) loadPost(latest.slug); else showEmptyEditor();
      }
      renderPostList();
      toast("文章已删除");
    } catch (error) {
      toast(error.message, "error");
    }
  }

  /* --------------------------------------------------------------- site form */
  function renderSiteForm() {
    const site = state.site || {};
    dom.siteName.value = site.name || "苦力怕.KULIPA";
    dom.siteTagline.value = site.tagline || "";
    dom.siteLang.value = site.lang || "zh-CN";
    dom.siteBaseUrl.value = site.baseUrl || "";
    dom.siteAuthor.value = site.author || "苦力怕.KULIPA";
    dom.siteAuthorBio.value = site.authorBio || "";
    dom.siteDescription.value = site.description || "";
    dom.siteKeywords.value = (site.keywords || []).join(", ");
    dom.siteFooter.value = site.footer || "";
    dom.siteReadMinutes.value = site.readMinutes || 3;
    dom.siteShowUnpublished.checked = site.showUnpublished !== false;
    dom.siteShowShare.checked = site.showShare !== false;
    dom.siteComment.checked = !!site.comment;
    dom.siteCommentProvider.value = site.commentProvider || "giscus";
    dom.siteCommentRepo.value = site.commentRepo || "";
    dom.siteCommentRepoId.value = site.commentRepoId || "";
    dom.siteCommentCategory.value = site.commentCategory || "General";
    dom.siteCommentMapping.value = site.commentMapping || "pathname";
  }
  function siteFormInit() {
    dom.siteForm = $("#site-form");
    dom.siteName = $("#site-name");
    dom.siteTagline = $("#site-tagline");
    dom.siteLang = $("#site-lang");
    dom.siteBaseUrl = $("#site-base-url");
    dom.siteAuthor = $("#site-author");
    dom.siteAuthorBio = $("#site-author-bio");
    dom.siteDescription = $("#site-description");
    dom.siteKeywords = $("#site-keywords");
    dom.siteFooter = $("#site-footer");
    dom.siteReadMinutes = $("#site-read-minutes");
    dom.siteShowUnpublished = $("#site-show-unpublished");
    dom.siteShowShare = $("#site-show-share");
    dom.siteComment = $("#site-comment");
    dom.siteCommentProvider = $("#site-comment-provider");
    dom.siteCommentRepo = $("#site-comment-repo");
    dom.siteCommentRepoId = $("#site-comment-repo-id");
    dom.siteCommentCategory = $("#site-comment-category");
    dom.siteCommentMapping = $("#site-comment-mapping");
    const save = $("#site-save");
    save.addEventListener("click", async () => {
      const keywords = (dom.siteKeywords.value || "").split(/[,，、]/).map((k) => k.trim()).filter(Boolean);
      const payload = {
        name: dom.siteName.value.trim(),
        tagline: dom.siteTagline.value.trim(),
        lang: dom.siteLang.value,
        baseUrl: dom.siteBaseUrl.value.trim().replace(/\/+$/, ""),
        author: dom.siteAuthor.value.trim(),
        authorBio: dom.siteAuthorBio.value.trim(),
        description: dom.siteDescription.value.trim(),
        keywords,
        footer: dom.siteFooter.value.trim(),
        readMinutes: Number(dom.siteReadMinutes.value) || 3,
        showUnpublished: dom.siteShowUnpublished.checked,
        showShare: dom.siteShowShare.checked,
        comment: dom.siteComment.checked,
        commentProvider: dom.siteCommentProvider.value,
        commentRepo: dom.siteCommentRepo.value.trim(),
        commentRepoId: dom.siteCommentRepoId.value.trim(),
        commentCategory: dom.siteCommentCategory.value,
        commentMapping: dom.siteCommentMapping.value,
      };
      save.disabled = true;
      try {
        const site = await put("/api/site", payload);
        state.site = site;
        toast("站点设置已保存");
      } catch (error) {
        toast(error.message, "error");
      } finally {
        save.disabled = false;
      }
    });
  }

  /* -------------------------------------------------------------- publish */
  function renderGitIndicator() {
    const git = state.git || {};
    const connected = git.is_repo && git.owner_repo;
    const dirty = git.changes?.length || (state.current && state.dirty[state.current]?.size);
    dom.gitBadge.textContent = connected ? (dirty ? "待发布" : "已同步") : "未连接";
    dom.gitBadge.className = `pub-badge ${connected ? (dirty ? "is-warn" : "is-ok") : "is-neutral"}`;
  }
  async function refreshGit() {
    try {
      const git = await get("/api/git/status");
      state.git = git;
      renderGitIndicator();
      renderPublish();
    } catch (error) {
      toast(error.message, "error");
    }
  }
  function renderPublish() {
    const git = state.git || {};
    const connected = git.is_repo && git.owner_repo;
    const repo = git.owner_repo || "苦力怕.KULIPA/kuipa.github.io";
    const branch = git.branch || "main";
    const changes = git.changes || [];
    const publishedCount = state.posts.filter((p) => p.status === "published").length;
    dom.publishPane.innerHTML = `
      <div class="pub-hero">
        <span class="pub-hero-kicker">发布</span>
        <h2>把此刻写下的文字，送到线上。</h2>
        <p>保存、生成静态网页、提交并推送，全部在本地完成。GitHub Pages 会自动更新站点。</p>
      </div>
      <div class="pub-card">
        <div class="pub-card-head"><span class="pub-step">1</span><h3>保存</h3><span class="pub-badge ${connected ? "is-neutral" : "is-neutral"}">本机</span></div>
        <p>所有修改先保存到本机 <code>content/posts/</code>。写作台会自动保存，也可用工具栏的「保存」或 <kbd>⌘S</kbd> 立即保存。</p>
      </div>
      <div class="pub-card">
        <div class="pub-card-head"><span class="pub-step">2</span><h3>生成静态网页</h3><span class="pub-badge is-ok">自动</span></div>
        <p>发布时会在本机 <code>dist/docs/</code> 重建完整站点：首页、目录、INTJ 板块、单篇阅读页、搜索与 RSS。</p>
        <p class="pub-note">当前已发布 ${publishedCount} 篇，草稿 ${state.posts.length - publishedCount} 篇。</p>
      </div>
      <div class="pub-card">
        <div class="pub-card-head"><span class="pub-step">3</span><h3>推送到 GitHub</h3><span class="pub-badge ${connected ? (git.needs_identity ? "is-warn" : (changes.length ? "is-warn" : "is-ok")) : "is-neutral"}">${connected ? (git.needs_identity ? "待配置身份" : (changes.length ? "可发布" : "已同步")) : "未连接"}</span></div>
        ${connected ? `
          <div class="pub-repo">仓库：<a href="https://github.com/${esc(repo)}" target="_blank" rel="noopener">${esc(repo)}</a></div>
          <p>分支：<code>${esc(branch)}</code>。若页面地址是 <code>https://&lt;用户名&gt;.github.io/&lt;仓库名&gt;</code>，即可直接访问。</p>
          ${git.pages_url ? `<p>Pages：<a href="${esc(git.pages_url)}" target="_blank" rel="noopener">${esc(git.pages_url)}</a></p>` : ""}
          ${git.needs_identity ? `
            <div class="field" style="margin-top:10px">
              <label class="field-label" for="pub-name">Git 提交身份<small>仅写入本机仓库</small></label>
              <input type="text" id="pub-name" placeholder="你的名字" value="${esc(git.user_name || "")}" style="margin-bottom:8px">
              <input type="email" id="pub-email" placeholder="you@example.com" value="${esc(git.user_email || "")}" class="${!git.user_email ? "is-invalid" : ""}">
            </div>
            <button type="button" class="btn btn-quiet" id="btn-pub-identity">保存身份</button>
          ` : ""}
          ${changes.length ? `
            <ul class="pub-changes">
              ${changes.slice(0, 30).map((change) => `<li><span>${esc(change.status)}</span><em>${esc(change.path)}</em></li>`).join("")}
              ${changes.length > 30 ? `<li><span>·</span><em>…… 共 ${changes.length} 项</em></li>` : ""}
            </ul>
          ` : `<p class="pub-note">本机仓库与 GitHub 当前没有待推送的改动。</p>`}
          <button type="button" class="btn btn-solid" id="btn-pub-now">保存并推送到 GitHub</button>
          <button type="button" class="btn btn-quiet" id="btn-pub-build-only">仅生成静态网页</button>
        ` : `
          <div class="field" style="margin-bottom:10px">
            <label class="field-label" for="pub-remote">GitHub 仓库地址<small>支持 https 或 ssh</small></label>
            <input type="text" id="pub-remote" placeholder="https://github.com/你的名字/kuipa.github.io.git" value="${esc(state.site?.repository?.url || "")}">
          </div>
          <div class="field-grid">
            <div class="field">
              <label class="field-label" for="pub-branch">分支</label>
              <input type="text" id="pub-branch" value="${esc(git.branch || "main")}">
            </div>
            <div class="field">
              <label class="field-label" for="pub-cname">自定义域名<small>可选</small></label>
              <input type="text" id="pub-cname" placeholder="kuipa.example.com">
            </div>
          </div>
          <div class="field" style="margin-top:12px">
            <label class="field-label" for="pub-name">Git 提交身份<small>仅写入本机仓库</small></label>
            <input type="text" id="pub-name" placeholder="你的名字" value="${esc(git.user_name || "")}">
          </div>
          <div class="field" style="margin-top:8px">
            <label class="field-label" for="pub-email">邮箱<small>必填</small></label>
            <input type="email" id="pub-email" placeholder="you@example.com" value="${esc(git.user_email || "")}" class="${!git.user_email ? "is-invalid" : ""}">
          </div>
          <button type="button" class="btn btn-solid" id="btn-pub-connect">连接并推送</button>
        `}
        <div class="pub-more">
          <details>
            <summary>首次部署需要做什么？</summary>
            <p>在 GitHub 仓库的 <code>Settings → Pages → Build and deployment</code> 中，把 <strong>Source</strong> 设为 <strong>Deploy from a branch</strong>：分支填你使用的分支，目录填根目录 <code>/</code>。若使用自定义域名，在仓库 <code>Settings → Pages</code> 里添加。</p>
            <ol>
              <li>用上方表单连接仓库，填写提交身份。</li>
              <li>写作台会初始化本机仓库、首次推送，并保存配置。</li>
              <li>之后每次点「保存并推送」，站点都会更新。</li>
            </ol>
          </details>
        </div>
      </div>`;
    dom.publishPane = $("#publish-pane");
    dom.publishPane = dom.publishPane; // alias kept
    const pane = dom.publishPane;
    pane.innerHTML = dom.publishPane.innerHTML;
    $("#btn-pub-connect")?.addEventListener("click", () => connectGit());
    $("#btn-pub-now")?.addEventListener("click", () => publishNow());
    $("#btn-pub-build-only")?.addEventListener("click", () => buildOnly());
    $("#btn-pub-identity")?.addEventListener("click", async () => {
      const name = $("#pub-name").value.trim();
      const email = $("#pub-email").value.trim();
      if (!email) { toast("请填写邮箱", "error"); return; }
      try {
        await post("/api/git/connect", { name, email });
        toast("Git 身份已保存");
        refreshGit();
      } catch (error) {
        toast(error.message, "error");
      }
    });
  }
  async function connectGit() {
    const remote = $("#pub-remote")?.value.trim();
    const branch = $("#pub-branch")?.value.trim() || "main";
    const name = $("#pub-name")?.value.trim();
    const email = $("#pub-email")?.value.trim();
    if (!remote) { toast("请填写 GitHub 仓库地址", "error"); return; }
    if (!email) { toast("请填写提交邮箱", "error"); return; }
    const button = $("#btn-pub-connect");
    button.disabled = true;
    button.textContent = "正在连接…";
    try {
      await post("/api/git/connect", { remote, branch, name, email });
      toast("仓库已连接，开始首次推送");
      await refreshGit();
      await publishNow();
    } catch (error) {
      toast(error.message, "error");
      button.disabled = false;
      button.textContent = "连接并推送";
    }
  }
  async function publishNow() {
    const button = $("#btn-pub-now") || dom.saveButton;
    const label = button.textContent;
    button.disabled = true;
    button.textContent = "正在发布…";
    try {
      const result = await post("/api/git/publish", {});
      toast(`发布完成：${result.message}`);
      await refreshGit();
      if (state.site && result.siteUrl) { window.open(result.siteUrl, "_blank", "noopener"); }
    } catch (error) {
      if (error.status === 409) {
        openModal("需要配置提交身份", `
          <div class="modal-body">
            <p>当前仓库尚未配置 Git 提交身份。请先填写姓名与邮箱，写作台会写入本机仓库，然后继续发布。</p>
            <div class="field">
              <label class="field-label" for="modal-pub-name">姓名</label>
              <input type="text" id="modal-pub-name" placeholder="你的名字">
            </div>
            <div class="field">
              <label class="field-label" for="modal-pub-email">邮箱</label>
              <input type="email" id="modal-pub-email" placeholder="you@example.com">
            </div>
          </div>
          <div class="modal-actions">
            <button type="button" class="btn btn-quiet" id="modal-pub-cancel">取消</button>
            <button type="button" class="btn btn-solid" id="modal-pub-save">保存并重试</button>
          </div>`);
        $("#modal-pub-cancel").addEventListener("click", closeModal);
        $("#modal-pub-save").addEventListener("click", async () => {
          const name = $("#modal-pub-name").value.trim();
          const email = $("#modal-pub-email").value.trim();
          if (!email) { toast("请填写邮箱", "error"); return; }
          try {
            await post("/api/git/connect", { name, email });
            closeModal();
            await publishNow();
          } catch (e) { toast(e.message, "error"); }
        });
      } else if (error.status === 400) {
        openModal("发布未能完成", `<div class="modal-body"><p>${esc(error.message)}</p></div><div class="modal-actions"><button type="button" class="btn btn-solid" id="modal-ok">知道了</button></div>`);
        $("#modal-ok")?.addEventListener("click", closeModal);
      } else {
        toast(error.message, "error");
      }
    } finally {
      button.disabled = false;
      button.textContent = label;
    }
  }
  async function buildOnly() {
    const button = $("#btn-pub-build-only");
    button.disabled = true;
    button.textContent = "正在生成…";
    try {
      const result = await post("/api/build", {});
      toast(result.message || "静态网页已生成");
      await refreshGit();
    } catch (error) {
      toast(error.message, "error");
    } finally {
      button.disabled = false;
      button.textContent = "仅生成静态网页";
    }
  }

  /* ------------------------------------------------------------- lifecycle */
  function init() {
    toolbarInit();
    postsPaneInit();
    siteFormInit();
    dom.modalCancel?.addEventListener?.("click", closeModal);
    dom.modal?.addEventListener?.("cancel", (event) => { event.preventDefault(); closeModal(); });
    window.addEventListener("hashchange", () => { if (location.hash === "#publish") setActiveTab("publish"); });
    if (location.hash === "#publish") setActiveTab("publish");
    boot();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
