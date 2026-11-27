'use strict';
// Appearance (Settings > Appearance): light, dark, or as the Mac is set ("system").
// The pages' dark colours sit in "@media (prefers-color-scheme: dark)" rules. This turns those rules
// on for Dark and off for Light, whatever the Mac says, and leaves them alone for Use system.
// It runs in the head of every page, after the styles, so a page is never drawn the wrong way first.
(function () {
  const KEY = 'coolscan.appearance', MODES = ['system', 'light', 'dark'];
  const DARK = /\(\s*prefers-color-scheme\s*:\s*dark\s*\)/gi;
  const own = new Map();   // a dark rule -> its media text as written
  let mode = 'system';
  try { const m = localStorage.getItem(KEY); if (MODES.includes(m)) mode = m; } catch (e) { /* private window: system */ }

  function walk(rules) {
    for (const r of rules) {
      if (r.media && typeof r.media.mediaText === 'string') {
        if (!own.has(r)) { DARK.lastIndex = 0; if (DARK.test(r.media.mediaText)) own.set(r, r.media.mediaText); }
        if (own.has(r)) {
          const text = own.get(r);
          const want = mode === 'dark' ? text.replace(DARK, '(min-width:0px)') : mode === 'light' ? text.replace(DARK, '(max-width:0px)') : text;
          if (r.media.mediaText !== want) r.media.mediaText = want;
        }
      }
      if (r.cssRules) walk(r.cssRules);
    }
  }
  function apply() {
    for (const sheet of document.styleSheets) { try { walk(sheet.cssRules); } catch (e) { /* a sheet from elsewhere: left alone */ } }
    const el = document.documentElement;
    el.style.colorScheme = mode === 'system' ? '' : mode;   // the boxes, menus and scroll bars the Mac draws
    el.dataset.appearance = mode;
    // the Mac app's own window (title bar) follows too; in a browser this does nothing
    try { window.webkit.messageHandlers.appearance.postMessage(mode); } catch (e) { /* not in the Mac app */ }
  }
  function set(m, keep) {
    if (!MODES.includes(m)) m = 'system';
    const changed = m !== mode; mode = m;
    if (keep !== false) { try { localStorage.setItem(KEY, m); } catch (e) { /* not kept in this browser */ } }
    if (changed) apply();
  }
  window.CoolscanAppearance = {get: () => mode, set, apply};

  // App icon (Settings > Appearance): the Mac app is told which of its two icons to wear. where() says where
  // the page is: 'app' (a Coolscan.app that can change its icon), 'old' (one built before it could), 'browser'.
  const handlers = () => { try { return window.webkit.messageHandlers; } catch (e) { return null; } };
  window.CoolscanAppIcon = {
    where: () => { const h = handlers(); return !h || !h.appearance ? 'browser' : h.appicon ? 'app' : 'old'; },
    set: name => { try { handlers().appicon.postMessage(name === 'classic' ? 'classic' : 'strip'); } catch (e) { /* not in the Mac app */ } },
  };

  apply();
  document.addEventListener('DOMContentLoaded', apply);
  window.addEventListener('load', apply);
  // changed in another window or in the Settings window shown inside this page
  window.addEventListener('storage', ev => { if (ev.key === KEY) set(ev.newValue || 'system', false); });
  // the app's saved setting is the one that counts (this browser's copy only avoids a flash at the start)
  fetch('/api/state').then(r => r.json()).then(s => {
    if (s && s.settings && s.settings.appearance) set(s.settings.appearance);
    if (s && s.settings && s.settings.app_icon) window.CoolscanAppIcon.set(s.settings.app_icon);
  }).catch(() => {});
})();
