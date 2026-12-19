/* ==========================================================================
   KULIPA — quiet interactions for a static journal
   No dependencies, no network requests, no analytics. Preferences live only
   in this browser through localStorage.
   ========================================================================== */
(function () {
  'use strict';

  var doc = document;
  var html = doc.documentElement;
  var body = doc.body;
  var STORE = { theme: 'kulipa:theme', font: 'kulipa:font', reader: 'kulipa:reader' };
  var THEMES = ['paper', 'care', 'night'];
  var THEME_LABELS = { paper: '天青', care: '护眼', night: '夜墨' };
  var THEME_COLORS = { paper: '#F3F6FB', care: '#E8EEF4', night: '#0F1722' };
  var FONT_LABELS = { '-1': '小一号', '0': '标准', '1': '舒适', '2': '舒展', '3': '大号', '4': '特大号' };
  var FONT_SIZES = { '-1': 16.5, '0': 18, '1': 19.5, '2': 21, '3': 23, '4': 25 };
  var isArticle = html.dataset.page === 'article';
  var reduceMotion = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : { matches: false };
  var root = function () { return html.dataset.root || ''; };

  /* ---------- Local preference storage ---------- */
  function readPreference(key) {
    try { return window.localStorage.getItem(key); } catch (error) { return null; }
  }
  function writePreference(key, value) {
    try { window.localStorage.setItem(key, value); } catch (error) { /* private / file mode */ }
  }
  function $(selector, scope) { return (scope || doc).querySelector(selector); }
  function $all(selector, scope) { return Array.prototype.slice.call((scope || doc).querySelectorAll(selector)); }

  var theme = THEMES.indexOf(html.dataset.theme) >= 0 ? html.dataset.theme : 'paper';
  var lastCareBase = theme !== 'care' ? theme : 'paper';
  var fontValue = parseInt(html.dataset.font, 10);
  if (!(fontValue >= -1 && fontValue <= 4)) { fontValue = 0; }

  /* ---------- The reading lamp ---------- */
  function applyTheme(next, options) {
    var opts = options || {};
    if (THEMES.indexOf(next) < 0) { return; }
    if (next === 'care' && theme !== 'care') { lastCareBase = theme; }
    theme = next;
    html.dataset.theme = next;
    if (opts.persist !== false) { writePreference(STORE.theme, next); }
    var meta = $('meta[name="theme-color"]');
    if (meta) { meta.setAttribute('content', THEME_COLORS[next]); }
    $all('[data-set-theme]').forEach(function (button) {
      var selected = button.dataset.setTheme === next;
      button.setAttribute('aria-checked', selected ? 'true' : 'false');
      button.tabIndex = selected ? 0 : -1;
    });
    $all('[data-toggle-care]').forEach(function (button) {
      var on = next === 'care';
      button.setAttribute('aria-pressed', on ? 'true' : 'false');
      button.title = on ? '退出护眼，回到' + THEME_LABELS[lastCareBase] : '切换护眼模式';
    });
  }

  function applyFont(next, options) {
    var opts = options || {};
    var value = Math.max(-1, Math.min(4, parseInt(next, 10) || 0));
    fontValue = value;
    html.dataset.font = String(value);
    if (opts.persist !== false) { writePreference(STORE.font, String(value)); }
    $all('[data-font-label]').forEach(function (label) {
      label.textContent = FONT_LABELS[String(value)];
      label.setAttribute('title', '正文约 ' + String(FONT_SIZES[String(value)]).replace('.5', '.5') + ' px');
    });
    $all('[data-font-step]').forEach(function (button) {
      var step = parseInt(button.dataset.fontStep, 10);
      button.disabled = (step < 0 && value <= -1) || (step > 0 && value >= 4);
    });
  }

  function toggleCare() {
    if (theme === 'care') { applyTheme(lastCareBase === 'care' ? 'paper' : lastCareBase); }
    else { applyTheme('care'); }
  }

  /* ---------- Popover: appearance ---------- */
  var appearancePanel = $('#appearance-panel');
  var appearanceTriggers = $all('[data-toggle-appearance]');
  var lastAppearanceTrigger = null;

  function appearanceOpen() { return Boolean(appearancePanel && !appearancePanel.hidden); }

  function closeAppearance(options) {
    var opts = options || {};
    if (!appearancePanel) { return; }
    var wasOpen = !appearancePanel.hidden;
    appearancePanel.hidden = true;
    appearanceTriggers.forEach(function (button) { button.setAttribute('aria-expanded', 'false'); });
    if (wasOpen && opts.restore !== false && lastAppearanceTrigger && doc.contains(lastAppearanceTrigger) && lastAppearanceTrigger.offsetParent !== null) {
      lastAppearanceTrigger.focus({ preventScroll: true });
    }
    lastAppearanceTrigger = null;
  }

  function openAppearance(trigger) {
    if (!appearancePanel) { return; }
    closeMobileMenu({ restore: false });
    if (searchOpen) { closeSearch({ restore: false }); }
    lastAppearanceTrigger = trigger || doc.activeElement;
    appearancePanel.hidden = false;
    appearanceTriggers.forEach(function (button) { button.setAttribute('aria-expanded', 'true'); });
    var selected = $('.theme-option[aria-checked="true"]', appearancePanel) || $('.theme-option', appearancePanel);
    if (selected) { selected.focus({ preventScroll: true }); }
  }

  if (appearancePanel) {
    applyTheme(theme, { persist: false });
    applyFont(fontValue, { persist: false });
    var fontLabel = $('[data-font-label]', appearancePanel);
    if (fontLabel) { fontLabel.setAttribute('aria-live', 'polite'); }

    doc.addEventListener('click', function (event) {
      var target = event.target instanceof Element ? event.target : null;
      if (!target) { return; }
      var trigger = target.closest('[data-toggle-appearance]');
      if (trigger) {
        if (appearanceOpen()) { closeAppearance({ restore: false }); } else { openAppearance(trigger); }
        return;
      }
      if (target.closest('[data-close-appearance]')) { closeAppearance(); return; }
      var themeButton = target.closest('[data-set-theme]');
      if (themeButton) { applyTheme(themeButton.dataset.setTheme); return; }
      var fontButton = target.closest('[data-font-step]');
      if (fontButton && !fontButton.disabled) { applyFont(fontValue + parseInt(fontButton.dataset.fontStep, 10)); return; }
      if (target.closest('[data-toggle-care]')) { toggleCare(); return; }
      if (appearanceOpen() && !appearancePanel.contains(target) && !target.closest('#appearance-panel')) {
        closeAppearance({ restore: false });
      }
    });

    var themeOptions = $('.theme-options', appearancePanel);
    if (themeOptions) {
      themeOptions.addEventListener('keydown', function (event) {
        var keys = ['ArrowRight', 'ArrowDown', 'ArrowLeft', 'ArrowUp', 'Home', 'End'];
        if (keys.indexOf(event.key) < 0) { return; }
        event.preventDefault();
        var current = THEMES.indexOf(theme);
        if (event.key === 'Home') { current = 0; }
        else if (event.key === 'End') { current = THEMES.length - 1; }
        else if (event.key === 'ArrowRight' || event.key === 'ArrowDown') { current = (current + 1) % THEMES.length; }
        else { current = (current + THEMES.length - 1) % THEMES.length; }
        applyTheme(THEMES[current]);
        var nextButton = $('[data-set-theme="' + THEMES[current] + '"]', appearancePanel);
        if (nextButton) { nextButton.focus({ preventScroll: true }); }
      });
    }
  }

  /* ---------- Focus helpers ---------- */
  function focusableIn(container) {
    if (!container) { return []; }
    return $all('a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])', container)
      .filter(function (element) { return element.offsetParent !== null && !element.hidden; });
  }

  /* ---------- Mobile index ---------- */
  var mobileMenu = $('#mobile-menu');
  var menuButtons = $all('[data-menu-toggle]');

  function mobileMenuOpen() { return Boolean(mobileMenu && !mobileMenu.hidden); }

  function closeMobileMenu(options) {
    var opts = options || {};
    if (!mobileMenu) { return; }
    var wasOpen = !mobileMenu.hidden;
    mobileMenu.hidden = true;
    body.classList.remove('menu-open');
    menuButtons.forEach(function (button) {
      button.setAttribute('aria-expanded', 'false');
      button.setAttribute('aria-label', '打开目录');
    });
    if (wasOpen && opts.restore !== false) {
      var button = menuButtons[0];
      if (button && button.offsetParent !== null) { button.focus({ preventScroll: true }); }
    }
  }

  function openMobileMenu() {
    if (!mobileMenu) { return; }
    if (appearanceOpen()) { closeAppearance({ restore: false }); }
    if (searchOpen) { closeSearch({ restore: false }); }
    mobileMenu.hidden = false;
    body.classList.add('menu-open');
    menuButtons.forEach(function (button) {
      button.setAttribute('aria-expanded', 'true');
      button.setAttribute('aria-label', '关闭目录');
    });
    var first = $('.mobile-nav-link', mobileMenu);
    if (first) { first.focus({ preventScroll: true }); }
  }

  menuButtons.forEach(function (button) {
    button.addEventListener('click', function () {
      if (mobileMenuOpen()) { closeMobileMenu(); } else { openMobileMenu(); }
    });
  });
  if (mobileMenu) {
    mobileMenu.addEventListener('click', function (event) {
      var link = event.target instanceof Element ? event.target.closest('.mobile-nav-link') : null;
      if (link) { closeMobileMenu({ restore: false }); }
    });
  }

  /* ---------- Search ---------- */
  var searchDialog = $('#search-dialog');
  var searchInput = $('#search-input');
  var searchResults = $('#search-results');
  var searchCount = $('#search-count');
  var searchChips = $all('[data-search-scope]');
  var searchOpen = false;
  var lastSearchTrigger = null;
  var searchScope = 'all';
  var selectedResult = -1;
  var currentMatches = [];
  var index = window.KULIPA_SEARCH_INDEX && Array.isArray(window.KULIPA_SEARCH_INDEX.items) ? window.KULIPA_SEARCH_INDEX.items : [];
  var AXIS_BADGES = { past: 'I · 来路', present: 'II · 此刻', future: 'III · 远方' };

  function fold(value) {
    return String(value || '').normalize('NFKC').toLowerCase();
  }
  function escapeRegExp(value) {
    return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  }
  function makeElement(tag, className, text) {
    var node = doc.createElement(tag);
    if (className) { node.className = className; }
    if (text !== undefined) { node.textContent = text; }
    return node;
  }
  function appendMarked(container, text, terms) {
    if (!terms.length || !text) { container.textContent = text || ''; return; }
    var pattern;
    try {
      pattern = new RegExp('(' + terms.slice().sort(function (a, b) { return b.length - a.length; }).map(escapeRegExp).join('|') + ')', 'gi');
    } catch (error) {
      container.textContent = text;
      return;
    }
    var parts = String(text).split(pattern);
    parts.forEach(function (part) {
      if (!part) { return; }
      if (terms.some(function (term) { return fold(term) === fold(part); })) {
        var mark = doc.createElement('mark');
        mark.textContent = part;
        container.appendChild(mark);
      } else {
        container.appendChild(doc.createTextNode(part));
      }
    });
  }
  function resultHref(item) { return root() + String(item.url || '').replace(/^\//, ''); }
  function shortDate(value) {
    return /^\d{4}-\d{2}-\d{2}$/.test(String(value || '')) ? String(value).replace(/-/g, '.') : '';
  }

  function scoreItem(item, terms) {
    var title = fold(item.title);
    var summary = fold(item.summary);
    var tags = fold((item.tags || []).join(' '));
    var content = fold(item.body);
    var score = 0;
    for (var i = 0; i < terms.length; i += 1) {
      var term = terms[i];
      if (title.indexOf(term) >= 0) { score += 24; }
      if (summary.indexOf(term) >= 0) { score += 9; }
      if (tags.indexOf(term) >= 0) { score += 6; }
      if (content.indexOf(term) >= 0) { score += 2; }
    }
    return score;
  }

  function findMatches() {
    var raw = searchInput ? searchInput.value : '';
    var terms = fold(raw).trim().split(/\s+/).filter(Boolean);
    var pool = index.map(function (item, position) {
      return { item: item, position: position, haystack: fold([item.title, item.summary, item.body, (item.tags || []).join(' ')].join('\n')) };
    }).filter(function (entry) {
      return searchScope === 'all' || entry.item.column === searchScope;
    });
    if (terms.length) {
      pool = pool.filter(function (entry) {
        return terms.every(function (term) { return entry.haystack.indexOf(term) >= 0; });
      });
      pool.forEach(function (entry) { entry.score = scoreItem(entry.item, terms); });
      pool.sort(function (a, b) { return b.score - a.score || a.position - b.position; });
    }
    return { terms: terms, items: pool.map(function (entry) { return entry.item; }) };
  }

  function excerptAround(item, terms) {
    var summary = String(item.summary || '').trim();
    var content = String(item.body || '').replace(/\s+/g, ' ').trim();
    if (!terms.length) { return summary || content.slice(0, 118) + (content.length > 118 ? '…' : ''); }
    var foldedSummary = fold(summary);
    if (summary && terms.some(function (term) { return foldedSummary.indexOf(term) >= 0; })) { return summary; }
    var lower = content.toLowerCase();
    var hitAt = -1;
    var hitLength = 0;
    terms.forEach(function (term) {
      var position = lower.indexOf(term);
      if (position >= 0 && (hitAt < 0 || position < hitAt)) { hitAt = position; hitLength = term.length; }
    });
    if (hitAt < 0) { return summary || content.slice(0, 118) + (content.length > 118 ? '…' : ''); }
    var start = Math.max(0, hitAt - 34);
    var end = Math.min(content.length, hitAt + hitLength + 88);
    return (start > 0 ? '…' : '') + content.slice(start, end).trim() + (end < content.length ? '…' : '');
  }

  function updateSelection(index) {
    if (!currentMatches.length) { selectedResult = -1; return; }
    selectedResult = Math.max(0, Math.min(currentMatches.length - 1, index));
    $all('.search-result', searchResults).forEach(function (node, i) {
      node.setAttribute('aria-selected', i === selectedResult ? 'true' : 'false');
    });
    var active = $('.search-result[aria-selected="true"]', searchResults);
    if (searchInput) {
      if (active && active.id) { searchInput.setAttribute('aria-activedescendant', active.id); }
      else { searchInput.removeAttribute('aria-activedescendant'); }
    }
    if (active) { active.scrollIntoView({ block: 'nearest' }); }
  }

  function renderSearch() {
    if (!searchResults) { return; }
    searchResults.textContent = '';
    var found = findMatches();
    var terms = found.terms;
    var items = found.items;
    currentMatches = items;
    selectedResult = -1;
    if (searchCount) {
      if (!index.length) { searchCount.textContent = '索引还没有准备好'; }
      else if (!terms.length) { searchCount.textContent = '共 ' + items.length + ' 篇，可直接选择'; }
      else if (!items.length) { searchCount.textContent = '没有找到相符的文字'; }
      else { searchCount.textContent = '找到 ' + items.length + ' 篇相关的文字'; }
    }
    if (!items.length) {
      var empty = makeElement('div', 'search-empty');
      var strong = makeElement('strong', '', index.length ? '没有找到相符的文字' : '文字索引尚未生成');
      var hint = makeElement('p', '', index.length
        ? (searchScope === 'all' ? '换一个更短的词，或减少关键词再试试。' : '可以切换到“全部”，或换一个词再试试。')
        : '运行一次本地构建后，这里就能搜索全部文章了。');
      empty.appendChild(strong);
      empty.appendChild(hint);
      searchResults.appendChild(empty);
      if (searchInput) { searchInput.removeAttribute('aria-activedescendant'); }
      return;
    }
    var fragment = doc.createDocumentFragment();
    items.slice(0, 50).forEach(function (item, i) {
      var link = makeElement('a', 'search-result');
      link.href = resultHref(item);
      link.id = 'search-option-' + i;
      link.setAttribute('role', 'option');
      link.setAttribute('aria-selected', 'false');
      link.tabIndex = -1;
      var isIntj = item.column === 'intj';
      var badge = makeElement('span', 'search-result-badge' + (isIntj ? ' is-roman axis-' + (item.axis || 'present') : ''));
      badge.textContent = isIntj ? (AXIS_BADGES[item.axis] || 'INTJ') : '手记';
      var main = makeElement('span', 'search-result-main');
      var title = makeElement('span', 'search-result-title');
      appendMarked(title, item.title || '', terms);
      var summary = makeElement('span', 'search-result-summary');
      appendMarked(summary, excerptAround(item, terms), terms);
      main.appendChild(title);
      main.appendChild(summary);
      var meta = makeElement('span', 'search-result-meta');
      var pieces = [];
      if (shortDate(item.date)) { pieces.push(shortDate(item.date)); }
      if (item.minutes) { pieces.push('约 ' + item.minutes + ' 分钟'); }
      meta.textContent = pieces.join(' · ');
      link.appendChild(badge);
      link.appendChild(main);
      if (meta.textContent) { link.appendChild(meta); }
      fragment.appendChild(link);
    });
    searchResults.appendChild(fragment);
    searchResults.scrollTop = 0;
    updateSelection(0);
  }

  function openSearch(trigger) {
    if (!searchDialog || !searchInput) { return; }
    closeAppearance({ restore: false });
    closeMobileMenu({ restore: false });
    lastSearchTrigger = trigger || doc.activeElement;
    searchOpen = true;
    searchDialog.hidden = false;
    body.classList.add('search-open');
    searchInput.setAttribute('aria-expanded', 'true');
    searchInput.focus({ preventScroll: true });
    searchInput.select();
    renderSearch();
  }

  function closeSearch(options) {
    var opts = options || {};
    if (!searchDialog) { return; }
    var wasOpen = searchOpen;
    searchOpen = false;
    searchDialog.hidden = true;
    body.classList.remove('search-open');
    if (searchInput) { searchInput.setAttribute('aria-expanded', 'false'); searchInput.removeAttribute('aria-activedescendant'); }
    if (wasOpen && opts.restore !== false && lastSearchTrigger && doc.contains(lastSearchTrigger) && lastSearchTrigger.offsetParent !== null) {
      lastSearchTrigger.focus({ preventScroll: true });
    }
    lastSearchTrigger = null;
  }

  function moveSearchSelection(direction) {
    if (!currentMatches.length) { return; }
    updateSelection((selectedResult + direction + currentMatches.length) % currentMatches.length);
  }

  function openSelectedResult() {
    var item = currentMatches[selectedResult];
    if (!item) { return; }
    closeSearch({ restore: false });
    window.location.href = resultHref(item);
  }

  if (searchDialog && searchInput) {
    searchInput.setAttribute('role', 'combobox');
    searchInput.setAttribute('aria-autocomplete', 'list');
    searchInput.setAttribute('aria-controls', 'search-results');
    searchInput.setAttribute('aria-expanded', 'false');
    if (searchCount) { searchCount.setAttribute('aria-live', 'polite'); searchCount.setAttribute('aria-atomic', 'true'); }
    searchChips.forEach(function (chip) { chip.setAttribute('aria-controls', 'search-results'); });
    searchInput.addEventListener('input', renderSearch);
    searchInput.addEventListener('search', renderSearch);
    searchChips.forEach(function (chip) {
      chip.addEventListener('click', function () {
        searchScope = chip.dataset.searchScope || 'all';
        searchChips.forEach(function (other) {
          var active = other === chip;
          other.classList.toggle('is-active', active);
          other.setAttribute('aria-selected', active ? 'true' : 'false');
        });
        renderSearch();
        searchInput.focus({ preventScroll: true });
      });
    });
    if (searchResults) {
      searchResults.addEventListener('pointermove', function (event) {
        var target = event.target instanceof Element ? event.target.closest('.search-result') : null;
        if (!target || !searchResults.contains(target)) { return; }
        var position = $all('.search-result', searchResults).indexOf(target);
        if (position >= 0 && position !== selectedResult) { updateSelection(position); }
      });
    }

    doc.addEventListener('click', function (event) {
      var target = event.target instanceof Element ? event.target : null;
      if (!target) { return; }
      var trigger = target.closest('[data-open-search]');
      if (trigger) {
        event.preventDefault();
        if (searchOpen) { searchInput.focus({ preventScroll: true }); } else { openSearch(trigger); }
        return;
      }
      if (target.closest('[data-close-search]')) { closeSearch(); }
    });
  }

  /* ---------- Reading mode & progress ---------- */
  var progressFill = $('[data-progress-fill]');
  var progressLabel = $('[data-progress-label]');
  var readerExit = $('.reader-exit');
  var readerEnter = $('.reader-enter');
  var scrollTicking = false;

  function readerActive() { return isArticle && html.dataset.reader === 'on'; }
  function clamp(value, low, high) { return Math.max(low, Math.min(high, value)); }
  function scrollRange() { return Math.max(0, html.scrollHeight - window.innerHeight); }
  function readingProgress() {
    var range = scrollRange();
    return range <= 0 ? 0 : clamp(window.scrollY / range, 0, 1);
  }
  function updateProgress() {
    if (!isArticle || !readerActive()) { return; }
    var percent = readingProgress();
    if (progressFill) { progressFill.style.width = (percent * 100).toFixed(2) + '%'; }
    if (progressLabel) { progressLabel.textContent = Math.round(percent * 100) + '%'; }
  }
  function stripReadQuery() {
    try {
      var address = new URL(window.location.href);
      if (address.searchParams.has('read')) {
        address.searchParams.delete('read');
        window.history.replaceState(null, '', address.pathname + address.search + address.hash);
      }
    } catch (error) { /* ignore file:// or restricted history */ }
  }
  function setReader(next, options) {
    var opts = options || {};
    if (!isArticle) { return; }
    next = Boolean(next);
    if (next === readerActive()) { return; }
    var progress = readingProgress();
    if (next) {
      if (appearanceOpen()) { closeAppearance({ restore: false }); }
      writePreference(STORE.reader, 'on');
      html.dataset.reader = 'on';
    } else {
      writePreference(STORE.reader, 'off');
      html.dataset.reader = 'off';
      stripReadQuery();
    }
    updateProgress();
    if (!opts.silent) {
      window.requestAnimationFrame(function () {
        var previousBehavior = html.style.scrollBehavior;
        html.style.scrollBehavior = 'auto';
        window.scrollTo(0, progress * scrollRange());
        window.requestAnimationFrame(function () {
          html.style.scrollBehavior = previousBehavior;
          if (next) {
            if (readerExit) { readerExit.focus({ preventScroll: true }); }
          } else if (readerEnter && readerEnter.offsetParent !== null) {
            readerEnter.focus({ preventScroll: true });
          }
          updateProgress();
        });
      });
    }
  }

  if (isArticle) {
    doc.addEventListener('click', function (event) {
      var target = event.target instanceof Element ? event.target.closest('[data-toggle-reader]') : null;
      if (target) { setReader(!readerActive()); }
    });
  }

  /* ---------- Small scroll cues ---------- */
  var header = $('.site-header');
  var backTop = $('[data-back-top]');
  var backTopVisible = false;

  function updateOnScroll() {
    scrollTicking = false;
    var scrolled = window.scrollY > 12;
    if (header) { header.classList.toggle('is-scrolled', scrolled); }
    if (backTop) {
      var visible = window.scrollY > Math.max(520, window.innerHeight * 0.7);
      if (visible !== backTopVisible) {
        backTopVisible = visible;
        backTop.classList.toggle('is-visible', visible);
        backTop.setAttribute('aria-hidden', visible ? 'false' : 'true');
        backTop.tabIndex = visible ? 0 : -1;
      }
    }
    if (isArticle) { updateProgress(); }
  }
  function queueScrollUpdate() {
    if (scrollTicking) { return; }
    scrollTicking = true;
    window.requestAnimationFrame(updateOnScroll);
  }
  if (backTop) { backTop.tabIndex = -1; backTop.setAttribute('aria-hidden', 'true'); }
  window.addEventListener('scroll', queueScrollUpdate, { passive: true });
  window.addEventListener('resize', function () {
    if (window.innerWidth > 900 && mobileMenuOpen()) { closeMobileMenu({ restore: false }); }
    updateOnScroll();
  }, { passive: true });
  if (backTop) {
    backTop.addEventListener('click', function () {
      window.scrollTo({ top: 0, behavior: reduceMotion.matches ? 'auto' : 'smooth' });
      var brand = $('.site-header .brand');
      if (brand) { brand.focus({ preventScroll: true }); }
    });
  }

  /* ---------- Keyboard: one calm, predictable map ---------- */
  function isTyping(target) {
    if (!(target instanceof Element)) { return false; }
    if (target.isContentEditable) { return true; }
    var tag = target.tagName;
    return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT';
  }

  doc.addEventListener('keydown', function (event) {
    var key = event.key;
    var target = event.target instanceof Element ? event.target : null;
    var typing = isTyping(target);

    if ((event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey && key.toLowerCase() === 'k') {
      event.preventDefault();
      if (searchOpen) { searchInput.focus({ preventScroll: true }); searchInput.select(); }
      else { openSearch(doc.activeElement); }
      return;
    }

    if (key === 'Escape') {
      if (searchOpen) { event.preventDefault(); closeSearch(); return; }
      if (appearanceOpen()) { event.preventDefault(); closeAppearance(); return; }
      if (mobileMenuOpen()) { event.preventDefault(); closeMobileMenu(); return; }
      if (readerActive() && !event.ctrlKey && !event.metaKey && !event.altKey) { event.preventDefault(); setReader(false); return; }
    }

    if (searchOpen) {
      if (key === 'ArrowDown') { event.preventDefault(); moveSearchSelection(1); return; }
      if (key === 'ArrowUp') { event.preventDefault(); moveSearchSelection(-1); return; }
      if (key === 'Enter' && selectedResult >= 0) { event.preventDefault(); openSelectedResult(); return; }
      if (key === 'Tab' && searchDialog) {
        var focusables = focusableIn(searchDialog);
        if (!focusables.length) { event.preventDefault(); return; }
        var first = focusables[0];
        var last = focusables[focusables.length - 1];
        var active = doc.activeElement;
        if (event.shiftKey && (active === first || !searchDialog.contains(active))) { event.preventDefault(); last.focus(); }
        else if (!event.shiftKey && (active === last || !searchDialog.contains(active))) { event.preventDefault(); first.focus(); }
        return;
      }
      return;
    }

    if (typing || event.isComposing || event.ctrlKey || event.metaKey || event.altKey) { return; }
    if (key === '/' && !event.shiftKey) {
      event.preventDefault();
      openSearch(doc.activeElement);
      return;
    }
    if (!appearanceOpen() && !mobileMenuOpen() && isArticle && key.toLowerCase() === 'r' && !event.shiftKey) {
      event.preventDefault();
      setReader(!readerActive());
    }
  });

  /* ---------- Same-device tabs & bfcache ---------- */
  window.addEventListener('storage', function (event) {
    if (event.key === STORE.theme && THEMES.indexOf(event.newValue) >= 0) {
      applyTheme(event.newValue, { persist: false });
    } else if (event.key === STORE.font) {
      var next = parseInt(event.newValue, 10);
      if (next >= -1 && next <= 4) { applyFont(next, { persist: false }); }
    }
  });
  window.addEventListener('pageshow', function (event) {
    if (!event.persisted) { return; }
    if (searchOpen) { closeSearch({ restore: false }); }
    if (appearanceOpen()) { closeAppearance({ restore: false }); }
    if (mobileMenuOpen()) { closeMobileMenu({ restore: false }); }
    if (!isArticle) {
      lastCareBase = readPreference(STORE.theme) === 'night' ? 'night' : 'paper';
    }
    updateOnScroll();
  });

  /* ---------- Opening frame ---------- */
  applyTheme(theme, { persist: false });
  updateOnScroll();
  if (readerActive()) { updateProgress(); }
  if (isArticle && window.location.search.indexOf('read=1') > -1) { writePreference(STORE.reader, 'on'); }
})();
