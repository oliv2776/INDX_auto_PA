/* INDX auto PA - light or dark theme, and the primary colour.
 * Three choices, kept in this browser: like Mainsail (its mode and primary
 * colour, read from Moonraker's database by app.js and remembered here so
 * the next page opens in the right colours), dark, or light. Loaded in
 * <head> so the page never flashes the wrong theme.
 * AGPL-3.0. */
(function () {
  'use strict';
  var KEY = 'iap.theme', MS_KEY = 'iap.mainsail';
  var DEFAULT = { mode: 'dark', primary: '#2196f3' };      // Mainsail's own defaults
  var SURFACE = { dark: '#1e1e1e', light: '#ffffff' };

  function load(k) { try { return window.localStorage.getItem(k); } catch (e) { return null; } }
  function save(k, v) { try { window.localStorage.setItem(k, v); } catch (e) { /* forgotten */ } }

  var pref = load(KEY);
  if (pref !== 'dark' && pref !== 'light') pref = 'mainsail';
  var ms = DEFAULT;
  try { ms = Object.assign({}, DEFAULT, JSON.parse(load(MS_KEY)) || {}); } catch (e) { /* defaults */ }

  // colour helpers: hex -> [r, g, b], WCAG contrast, mix toward black/white
  function rgb(hex) {
    var m = /^#?([0-9a-f]{6}|[0-9a-f]{3})$/i.exec(String(hex || '').trim());
    if (!m) return null;
    var s = m[1].length === 3 ? m[1].replace(/./g, '$&$&') : m[1];
    return [0, 2, 4].map(function (i) { return parseInt(s.substr(i, 2), 16); });
  }
  function hex(c) { return '#' + c.map(function (v) { return ('0' + Math.round(v).toString(16)).slice(-2); }).join(''); }
  function lum(c) {
    var l = c.map(function (v) { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); });
    return 0.2126 * l[0] + 0.7152 * l[1] + 0.0722 * l[2];
  }
  function contrast(a, b) { var x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); }
  function mix(c, to, t) { return c.map(function (v, i) { return v + (to[i] - v) * t; }); }
  // c moved toward black or white until it reaches ratio against bg
  function reach(c, bg, ratio, toward) {
    for (var t = 0; t <= 1.0001; t += 0.05) {
      var x = mix(c, toward, t);
      if (contrast(x, bg) >= ratio) return x;
    }
    return toward;
  }

  function mode() { return pref === 'mainsail' ? (ms.mode === 'light' ? 'light' : 'dark') : pref; }

  function apply() {
    var m = mode();
    var root = document.documentElement;
    root.setAttribute('data-theme', m);
    var p = rgb(ms.primary) || rgb(DEFAULT.primary);
    var white = [255, 255, 255], black = [0, 0, 0];
    var surface = rgb(SURFACE[m]);
    // filled buttons carry white text; links and accents sit on the surface
    var fill = reach(p, white, 4.5, black);
    var ink = reach(p, surface, 4.5, m === 'dark' ? white : black);
    root.style.setProperty('--primary', hex(p));
    root.style.setProperty('--primary-fill', hex(fill));
    root.style.setProperty('--primary-ink', hex(ink));
    root.style.setProperty('--primary-rgb', p.join(','));
  }

  function set(p) {
    if (p !== 'mainsail' && p !== 'dark' && p !== 'light') return;
    pref = p;
    save(KEY, p);
    apply();
    window.IapTheme.pref = p;
    window.IapTheme.mode = mode();
  }

  // uiSettings from Mainsail's database namespace (mode, primary)
  function mainsail(ui) {
    ui = ui || {};
    var next = { mode: ui.mode === 'light' ? 'light' : 'dark', primary: rgb(ui.primary) ? ui.primary : DEFAULT.primary };
    if (next.mode === ms.mode && next.primary === ms.primary) return false;
    ms = next;
    save(MS_KEY, JSON.stringify(ms));
    apply();
    window.IapTheme.mode = mode();
    window.IapTheme.ms = ms;
    return true;
  }

  apply();
  window.IapTheme = { pref: pref, mode: mode(), ms: ms, set: set, mainsail: mainsail, contrast: function (a, b) { return contrast(rgb(a), rgb(b)); } };
})();
