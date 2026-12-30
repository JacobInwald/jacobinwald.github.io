document.addEventListener('DOMContentLoaded', () => {
  const LINE_HEIGHT_REM = 1.7; // matches .line-numbers-gutter div
  const LEADER_TIMEOUT_MS = 800;
  const DOUBLE_G_TIMEOUT_MS = 500;

  // Everything here is in base.html, so it exists on every page
  const modeEl = document.getElementById('lualine-mode');
  const posEl = document.getElementById('lualine-pos');
  const timeEl = document.getElementById('lualine-time');
  const bufferInfoEl = document.getElementById('lualine-buffer-info');
  const explorer = document.getElementById('nvim-explorer');
  const explorerSearch = document.getElementById('explorer-search');
  const editorPane = document.getElementById('nvim-editor-pane');
  const editorBody = document.querySelector('.editor-body');
  const contentWrapper = document.getElementById('editor-content-wrapper');
  const gutter = document.getElementById('line-numbers-gutter');
  const sidebarToggleBtn = document.getElementById('sidebar-toggle-btn');
  const tabWrapper = document.getElementById('tab-list-wrapper');
  const helpModal = document.getElementById('vim-help-modal');
  const tabElements = Array.from(tabWrapper.querySelectorAll('.tab-item'));
  const treeItems = Array.from(document.querySelectorAll('#explorer-tree .tree-item'));

  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
  const narrowScreen = window.matchMedia('(max-width: 850px)');

  let mode = 'NORMAL'; // 'NORMAL' | 'SEARCH'
  let activeFocus = sessionStorage.getItem('active-focus') || 'EDITOR'; // 'EDITOR' | 'EXPLORER'
  let treeKeyboardIndex = -1;
  let pendingKeys = ''; // '' | '<Space>' | '<Space>b'
  let pendingKeysTimeout = null;
  let gPressed = false;
  let gTimeout = null;

  const TABS = tabElements.map(tab => tab.dataset.path);

  function normalizePath(path) {
    return path.endsWith('/') ? path : `${path}/`;
  }

  let currentPath = normalizePath(window.location.pathname);

  // -------------------------------------------------------------
  // Window focus (Explorer vs Editor)
  // -------------------------------------------------------------
  function setFocus(targetFocus) {
    activeFocus = targetFocus;
    sessionStorage.setItem('active-focus', activeFocus);

    const explorerFocused = activeFocus === 'EXPLORER';
    if (explorerFocused && explorer.classList.contains('collapsed')) toggleSidebar();
    explorer.classList.toggle('focus-active', explorerFocused);
    editorPane.classList.toggle('focus-active', !explorerFocused);

    if (!explorerFocused) clearTreeItemFocus();
    else if (treeKeyboardIndex === -1) setTreeItemFocus(0);
  }

  function getVisibleTreeItems() {
    return treeItems.filter(item => item.style.display !== 'none');
  }

  function setTreeItemFocus(idx) {
    const visibleItems = getVisibleTreeItems();
    if (visibleItems.length === 0) return;

    treeKeyboardIndex = Math.max(0, Math.min(visibleItems.length - 1, idx));
    visibleItems.forEach((item, i) => {
      item.classList.toggle('tree-keyboard-focused', i === treeKeyboardIndex);
    });
    visibleItems[treeKeyboardIndex].scrollIntoView({ block: 'nearest' });
  }

  function clearTreeItemFocus() {
    treeKeyboardIndex = -1;
    treeItems.forEach(item => item.classList.remove('tree-keyboard-focused'));
  }

  // Clicking a pane (or a tab, for the editor) focuses it, like Ctrl+H / Ctrl+L
  document.addEventListener('pointerdown', (e) => {
    if (e.target.closest('.tab-close, #help-toggle, #sidebar-toggle-btn')) return;

    if (e.target.closest('#nvim-explorer')) {
      setFocus('EXPLORER');
      const itemIdx = getVisibleTreeItems().indexOf(e.target.closest('.tree-item'));
      if (itemIdx !== -1) setTreeItemFocus(itemIdx);
    } else if (e.target.closest('#nvim-editor-pane, .tab-item')) {
      setFocus('EDITOR');
    }
  }, true);

  // -------------------------------------------------------------
  // Tabs: pages open as buffers when visited, and stay open for the session
  // -------------------------------------------------------------
  function getOpenTabs() {
    try {
      const stored = JSON.parse(sessionStorage.getItem('open-tabs')) || [];
      return stored.filter(path => TABS.includes(path));
    } catch {
      return [];
    }
  }

  function saveOpenTabs(paths) {
    sessionStorage.setItem('open-tabs', JSON.stringify(paths));
  }

  // Blog posts belong to the blog tab; the landing page has none
  function getCurrentTabPath() {
    return currentPath.startsWith('/blog/') ? '/blog/' : currentPath;
  }

  function openCurrentTab() {
    const path = getCurrentTabPath();
    const openTabs = getOpenTabs();
    if (TABS.includes(path) && !openTabs.includes(path)) saveOpenTabs([...openTabs, path]);
  }

  function renderTabline() {
    const openTabs = getOpenTabs();
    tabElements.forEach((tab) => {
      const position = openTabs.indexOf(tab.dataset.path);
      tab.classList.toggle('active', tab.dataset.path === getCurrentTabPath());
      tab.style.display = position === -1 ? 'none' : 'flex';
      tab.style.order = position;
      tab.querySelector('.tab-num').textContent = position + 1;
    });

    const currentFile = treeItems.find(item => item.pathname === currentPath);
    let bufferName = '[No Name]';
    if (currentFile) bufferName = currentFile.textContent.trim();
    else if (currentPath === '/') bufferName = '[dashboard]';
    bufferInfoEl.innerHTML = `<i class="fa-solid fa-bars-staggered"></i> ${bufferName}`;
    treeItems.forEach(item => item.classList.toggle('selected', item === currentFile));
  }

  function closeTab(path) {
    const openTabs = getOpenTabs();
    const position = openTabs.indexOf(path);
    if (position === -1) return;

    const remaining = openTabs.filter(p => p !== path);
    saveOpenTabs(remaining);
    if (path === getCurrentTabPath()) {
      // Fall back to a neighbouring tab, or the landing page after the last one
      navigate(remaining[Math.min(position, remaining.length - 1)] ?? '/');
    } else {
      renderTabline();
    }
  }

  function closeOtherTabs() {
    saveOpenTabs(getOpenTabs().filter(path => path === getCurrentTabPath()));
    renderTabline();
  }

  // Close on pointerdown, and swallow the click so the tab's link isn't followed
  ['pointerdown', 'click'].forEach((eventType) => {
    tabWrapper.addEventListener(eventType, (e) => {
      const closeBtn = e.target.closest('.tab-close');
      if (!closeBtn) return;

      e.preventDefault();
      e.stopImmediatePropagation();
      if (eventType === 'pointerdown') closeTab(closeBtn.dataset.path);
    }, true);
  });

  function getVisibleTabs() {
    return tabElements
      .filter(tab => tab.style.display !== 'none')
      .sort((a, b) => a.style.order - b.style.order);
  }

  function navigateTab(offset) {
    const visibleTabs = getVisibleTabs();
    if (visibleTabs.length === 0) return;

    const currentIdx = visibleTabs.findIndex(t => t.dataset.path === getCurrentTabPath());
    // With no tab active, going right starts at the first and left at the last
    const startIdx = currentIdx === -1 && offset < 0 ? 0 : currentIdx;
    const targetIdx = (startIdx + offset + visibleTabs.length) % visibleTabs.length;
    navigate(visibleTabs[targetIdx].dataset.path);
  }

  function navigateToVisibleTab(tabNumber) {
    const tab = getVisibleTabs()[tabNumber - 1];
    if (tab) navigate(tab.dataset.path);
  }

  // -------------------------------------------------------------
  // Navigation: swap the page content in place instead of reloading
  // -------------------------------------------------------------
  const pageCache = new Map();
  let latestNavigation = 0;

  function loadPage(path) {
    if (!pageCache.has(path)) {
      const page = fetch(path).then(async (response) => {
        if (!response.ok) throw new Error(`${path}: ${response.status}`);
        const doc = new DOMParser().parseFromString(await response.text(), 'text/html');
        return {
          title: doc.title,
          description: doc.querySelector('meta[name="description"]').content,
          html: doc.getElementById('editor-content-wrapper').innerHTML,
        };
      });
      page.catch(() => pageCache.delete(path));
      pageCache.set(path, page);
    }
    return pageCache.get(path);
  }

  async function navigate(path, { push = true, scroll = 0 } = {}) {
    const navigation = ++latestNavigation;
    let page;
    try {
      page = await loadPage(path);
    } catch {
      window.location.href = path; // let the browser show the real error page
      return;
    }
    if (navigation !== latestNavigation) return; // a newer click won

    if (push && path !== currentPath) window.history.pushState({}, '', path);
    currentPath = path;
    document.title = page.title;
    document.querySelector('meta[name="description"]').content = page.description;
    contentWrapper.innerHTML = page.html;
    if (narrowScreen.matches) setSidebarCollapsed(true);

    openCurrentTab();
    renderTabline();
    generateLineNumbers(); // sets the scrollable height, so it comes before scrolling
    editorPane.scrollTop = scroll;
    updateScrollPos();
  }

  document.addEventListener('click', (e) => {
    const link = e.target.closest('a[href]');
    if (!link || e.defaultPrevented || e.button !== 0) return;
    if (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey || link.target) return;
    // Pages all end in a slash; leave files, anchors and other sites to the browser
    if (link.origin !== window.location.origin || link.hash || !link.pathname.endsWith('/')) return;

    e.preventDefault();
    navigate(link.pathname);
  });

  document.addEventListener('pointerover', (e) => {
    const link = e.target.closest('a[href^="/blog/"]');
    if (link) loadPage(link.pathname).catch(() => {});
  });

  window.addEventListener('popstate', () => {
    const path = normalizePath(window.location.pathname);
    if (path === currentPath) return; // only the #anchor changed
    navigate(path, { push: false, scroll: window.history.state?.scroll ?? 0 });
  });

  // -------------------------------------------------------------
  // Sidebar
  // -------------------------------------------------------------
  function setSidebarCollapsed(isCollapsed) {
    explorer.classList.toggle('collapsed', isCollapsed);
    sidebarToggleBtn.classList.toggle('is-open', !isCollapsed);
  }

  function toggleSidebar() {
    const isCollapsed = !explorer.classList.contains('collapsed');
    setSidebarCollapsed(isCollapsed);
    // On narrow screens it's a temporary overlay, so don't remember it
    if (!narrowScreen.matches) localStorage.setItem('explorer-collapsed', String(isCollapsed));
    generateLineNumbers();
  }

  sidebarToggleBtn.addEventListener('click', toggleSidebar);

  // -------------------------------------------------------------
  // Line numbers & statusline
  // -------------------------------------------------------------
  let highlightedLine = null;

  // Text scales with the window, so this can change
  function getLineHeight() {
    return LINE_HEIGHT_REM * parseFloat(getComputedStyle(document.documentElement).fontSize);
  }

  function getCurrentLine() {
    return Math.floor(editorPane.scrollTop / getLineHeight()) + 1;
  }

  function highlightCurrentLine() {
    const lineEl = gutter.children[Math.min(gutter.children.length, getCurrentLine()) - 1];
    if (lineEl === highlightedLine) return;
    highlightedLine?.classList.remove('current');
    lineEl?.classList.add('current');
    highlightedLine = lineEl;
  }

  function generateLineNumbers() {
    const lineCount = Math.max(1, Math.round(editorBody.clientHeight / getLineHeight()));
    if (gutter.children.length === lineCount) return;

    gutter.innerHTML = Array.from({ length: lineCount }, (_, i) => `<div>${i + 1}</div>`).join('');
    highlightCurrentLine();
  }

  function updateScrollPos() {
    const total = editorPane.scrollHeight - editorPane.clientHeight;
    const current = editorPane.scrollTop;
    const pct = total > 0 ? Math.round((current / total) * 100) : 0;

    let label = `${pct}%`;
    if (current === 0) label = 'Top';
    else if (pct >= 99) label = 'Bot';

    posEl.textContent = `${label} ${getCurrentLine()}:1`;
    highlightCurrentLine();
  }

  function updateTime() {
    const now = new Date();
    const hrs = String(now.getHours()).padStart(2, '0');
    const mins = String(now.getMinutes()).padStart(2, '0');
    timeEl.innerHTML = `<i class="fa-regular fa-clock"></i> ${hrs}:${mins}`;
  }

  function setMode(newMode) {
    mode = newMode;
    modeEl.textContent = mode;
    modeEl.style.background = mode === 'SEARCH' ? 'var(--accent)' : '';
  }

  new ResizeObserver(generateLineNumbers).observe(editorBody);

  let scrollFrame = null;
  let saveScrollTimeout = null;
  editorPane.addEventListener('scroll', () => {
    scrollFrame ??= requestAnimationFrame(() => {
      scrollFrame = null;
      updateScrollPos();
    });
    // Remember the position so Back returns to it
    clearTimeout(saveScrollTimeout);
    const path = currentPath;
    saveScrollTimeout = setTimeout(() => {
      if (path === currentPath) window.history.replaceState({ scroll: editorPane.scrollTop }, '');
    }, 100);
  }, { passive: true });

  // -------------------------------------------------------------
  // Explorer search
  // -------------------------------------------------------------
  function filterTree() {
    const query = explorerSearch.value.toLowerCase().trim();
    treeItems.forEach((item) => {
      item.style.display = item.dataset.name.includes(query) ? 'flex' : 'none';
    });
  }

  explorerSearch.addEventListener('focus', () => setMode('SEARCH'));
  explorerSearch.addEventListener('blur', () => setMode('NORMAL'));
  explorerSearch.addEventListener('input', () => {
    filterTree();
    if (activeFocus === 'EXPLORER') setTreeItemFocus(0);
  });

  // -------------------------------------------------------------
  // Random website button, on articles with a list of links
  // -------------------------------------------------------------
  let lastRandomUrl = null;

  contentWrapper.addEventListener('click', (e) => {
    if (!e.target.closest('#random-link')) return;

    const urls = Array.from(contentWrapper.querySelectorAll('[data-site-link]'), link => link.href);
    const choices = urls.filter(url => url !== lastRandomUrl); // never the same one twice running
    lastRandomUrl = choices[Math.floor(Math.random() * choices.length)];
    window.open(lastRandomUrl, '_blank', 'noopener');
  });

  // -------------------------------------------------------------
  // Help modal
  // -------------------------------------------------------------
  function toggleHelpModal() {
    helpModal.style.display = helpModal.style.display === 'flex' ? 'none' : 'flex';
  }

  function closeHelpModal() {
    helpModal.style.display = 'none';
  }

  document.getElementById('help-toggle').addEventListener('click', toggleHelpModal);
  contentWrapper.addEventListener('click', (e) => {
    if (e.target.closest('#dashboard-help-btn')) toggleHelpModal();
  });
  document.getElementById('close-help-btn').addEventListener('click', closeHelpModal);

  // -------------------------------------------------------------
  // Keyboard shortcuts
  // -------------------------------------------------------------
  function setPendingKeys(keys) {
    clearTimeout(pendingKeysTimeout);
    pendingKeys = keys;
    if (keys) pendingKeysTimeout = setTimeout(() => { pendingKeys = ''; }, LEADER_TIMEOUT_MS);
  }

  // <Space>e, <Space>bd and <Space>bo. Returns true if the key was part of a sequence.
  function handleLeaderKey(e) {
    const key = e.key.toLowerCase();

    if (e.code === 'Space') {
      setPendingKeys('<Space>');
    } else if (pendingKeys === '<Space>' && e.key === 'e') {
      toggleSidebar();
      setPendingKeys('');
    } else if (pendingKeys === '<Space>' && key === 'b') {
      setPendingKeys('<Space>b');
    } else if (pendingKeys === '<Space>b' && key === 'd') {
      closeTab(getCurrentTabPath());
      setPendingKeys('');
    } else if (pendingKeys === '<Space>b' && key === 'o') {
      closeOtherTabs();
      setPendingKeys('');
    } else {
      return false;
    }
    e.preventDefault();
    return true;
  }

  // Shortcuts on the landing page. Returns true if the key was handled.
  function handleDashboardKey(e) {
    const link = Array.from(contentWrapper.querySelectorAll('[data-key]'))
      .find(el => el.dataset.key === e.key.toLowerCase());
    if (!link) return false;

    e.preventDefault();
    link.click();
    return true;
  }

  function onDoubleG(action) {
    clearTimeout(gTimeout);
    if (gPressed) {
      gPressed = false;
      action();
    } else {
      gPressed = true;
      gTimeout = setTimeout(() => { gPressed = false; }, DOUBLE_G_TIMEOUT_MS);
    }
  }

  function handleExplorerKey(e) {
    const visibleItems = getVisibleTreeItems();
    if (visibleItems.length === 0) return;

    switch (e.key) {
      case 'j':
      case 'ArrowDown':
        e.preventDefault();
        setTreeItemFocus(treeKeyboardIndex + 1);
        break;
      case 'k':
      case 'ArrowUp':
        e.preventDefault();
        setTreeItemFocus(treeKeyboardIndex - 1);
        break;
      case 'Enter':
      case 'l':
        e.preventDefault();
        visibleItems[treeKeyboardIndex]?.click();
        break;
      case 'g':
        onDoubleG(() => setTreeItemFocus(0));
        break;
      case 'G':
        setTreeItemFocus(visibleItems.length - 1);
        break;
    }
  }

  function handleEditorKey(e) {
    // Smooth scrolling falls behind when a key is held down
    const scrollBehavior = e.repeat || reducedMotion.matches ? 'auto' : 'smooth';

    switch (e.key) {
      case 'j':
        editorPane.scrollBy({ top: 90, behavior: scrollBehavior });
        break;
      case 'k':
        editorPane.scrollBy({ top: -90, behavior: scrollBehavior });
        break;
      case 'g':
        onDoubleG(() => editorPane.scrollTo({ top: 0 }));
        break;
      case 'G':
        editorPane.scrollTo({ top: editorPane.scrollHeight });
        break;
      case '/':
        e.preventDefault();
        explorerSearch.focus();
        break;
      case '?':
        e.preventDefault();
        toggleHelpModal();
        break;
      case '1':
      case '2':
      case '3':
      case '4':
      case '5':
        navigateToVisibleTab(Number(e.key));
        break;
    }
  }

  document.addEventListener('keydown', (e) => {
    const isEditing = ['INPUT', 'TEXTAREA'].includes(document.activeElement.tagName);

    if (e.key === 'Escape') {
      closeHelpModal();
      explorerSearch.value = '';
      if (isEditing) document.activeElement.blur();
      filterTree();
      setFocus('EDITOR');
      setMode('NORMAL');
      return;
    }

    if (isEditing) return;

    const key = e.key.toLowerCase();
    if (e.ctrlKey && (key === 'h' || key === 'l')) {
      e.preventDefault();
      setFocus(key === 'h' ? 'EXPLORER' : 'EDITOR');
      return;
    }
    if (e.ctrlKey || e.metaKey || e.altKey) return; // browser shortcuts, e.g. copy
    if (e.key === 'H' || e.key === 'L') {
      e.preventDefault();
      navigateTab(e.key === 'H' ? -1 : 1);
      return;
    }

    if (mode !== 'NORMAL') return;
    if (handleLeaderKey(e)) return;
    if (currentPath === '/' && handleDashboardKey(e)) return;

    if (activeFocus === 'EXPLORER') handleExplorerKey(e);
    else handleEditorKey(e);
  });

  // -------------------------------------------------------------
  // Initial state
  // -------------------------------------------------------------
  // Sidebar first: focusing a collapsed explorer would open it
  setSidebarCollapsed(narrowScreen.matches || localStorage.getItem('explorer-collapsed') === 'true');
  // The class set in base.html's <head> only prevents a flicker before this script runs
  document.documentElement.classList.remove('explorer-is-collapsed');
  setFocus(explorer.classList.contains('collapsed') ? 'EDITOR' : activeFocus);
  openCurrentTab();
  renderTabline();
  generateLineNumbers();
  updateScrollPos();
  updateTime();
  setInterval(updateTime, 10000);

  // Fetch the tabs' pages while idle so switching to them is instant
  const prefetchTabs = () => ['/', ...TABS].forEach(path => loadPage(path).catch(() => {}));
  if ('requestIdleCallback' in window) requestIdleCallback(prefetchTabs);
  else setTimeout(prefetchTabs, 500);
});
