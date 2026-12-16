/* greenEagle.Cloud theme toggle for the chat UI.
   Mirrors greeneagle-template/static/js/theme.js: light/dark via data-theme on
   <html>, persisted in localStorage under 'ge-theme'. Applied before first paint
   (this script is loaded in <head> with the persisted value applied immediately). */
(function () {
  'use strict';

  var doc = document;
  var root = doc.documentElement;
  var THEME_KEY = 'ge-theme';

  function getStoredTheme() {
    try {
      var t = localStorage.getItem(THEME_KEY);
      return t === 'light' || t === 'dark' ? t : null;
    } catch (e) {
      return null;
    }
  }

  function applyTheme(theme) {
    root.setAttribute('data-theme', theme);
  }

  /* Apply the stored theme as early as possible to avoid a flash of the wrong palette. */
  applyTheme(getStoredTheme() || root.getAttribute('data-theme') || 'light');

  function initToggle() {
    var btn = doc.getElementById('theme-toggle');
    if (!btn) return;
    var label = doc.getElementById('theme-toggle-label');

    function syncLabel() {
      var isDark = root.getAttribute('data-theme') === 'dark';
      btn.setAttribute('aria-pressed', isDark ? 'true' : 'false');
      btn.title = isDark ? 'Switch to light theme' : 'Switch to dark theme';
      if (label) label.textContent = isDark ? 'Dark' : 'Light';
    }

    syncLabel();
    btn.addEventListener('click', function () {
      var next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
      applyTheme(next);
      try {
        localStorage.setItem(THEME_KEY, next);
      } catch (e) { /* private mode */ }
      syncLabel();
    });
  }

  if (doc.readyState === 'loading') {
    doc.addEventListener('DOMContentLoaded', initToggle);
  } else {
    initToggle();
  }
})();
