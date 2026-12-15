/* INDX auto PA - page language. French is written in the code; tx() gives
 * the English of web/i18n_en.js when the page is in English. The choice is
 * kept in the browser (localStorage) and, through INDX_AUTO_PA_LANGUAGE,
 * on the printer for the console messages. French by default.
 * AGPL-3.0. */
(function () {
  'use strict';
  var EN = window.IAP_EN || {};
  var KEY = 'iap.lang';
  var lang = 'fr', chosen = false;
  try {
    var v = window.localStorage.getItem(KEY);
    if (v === 'fr' || v === 'en') { lang = v; chosen = true; }
  } catch (e) { /* no storage: French */ }

  function tx(s) {
    if (lang !== 'en' || typeof s !== 'string') return s;
    if (Object.prototype.hasOwnProperty.call(EN, s)) return punct(EN[s]);
    // the same text with spaces around it
    var m = /^(\s*)([\s\S]*?)(\s*)$/.exec(s);
    if (m[2] && Object.prototype.hasOwnProperty.call(EN, m[2])) return punct(m[1] + EN[m[2]] + m[3]);
    return punct(s);
  }

  // French typography left in pieces of text: no space before : ; ! ?, and
  // English quotes
  function punct(s) {
    return s.replace(/[ \u00a0\u202f]([:;!?])(?=\s|$)/g, '$1')
      .replace(/«/g, '\u201c').replace(/»/g, '\u201d')
      .replace(/\u201c[ \u00a0\u202f]+/g, '\u201c').replace(/[ \u00a0\u202f]+\u201d/g, '\u201d');
  }

  // the static text of index.html: text nodes and a few attributes
  function translateStatic(root) {
    if (lang !== 'en') return;
    var walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, null);
    var nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    nodes.forEach(function (n) {
      if (/^\s*$/.test(n.nodeValue)) return;
      var p = n.parentNode && n.parentNode.nodeName;
      if (p === 'SCRIPT' || p === 'STYLE' || p === 'CODE') return;
      var out = tx(n.nodeValue);
      if (out !== n.nodeValue) n.nodeValue = out;
    });
    Array.prototype.forEach.call(root.querySelectorAll('[title],[placeholder],[aria-label],option[label]'), function (el) {
      ['title', 'placeholder', 'aria-label', 'label'].forEach(function (a) {
        var v = el.getAttribute(a);
        if (v) el.setAttribute(a, tx(v));
      });
    });
  }

  function set(l, mr) {
    if (l !== 'fr' && l !== 'en') return;
    try { window.localStorage.setItem(KEY, l); } catch (e) { /* the page forgets it */ }
    var done = function () { window.location.reload(); };
    // the console messages follow (needs [indx_auto_pa]; ignored otherwise)
    if (mr && mr.connected) mr.gcode('INDX_AUTO_PA_LANGUAGE LANG=' + l).then(done, done);
    else done();
  }

  // no choice made in this browser: follow the printer's language once;
  // a choice made here: the printer's messages follow it (once per page)
  var synced = false;
  function follow(printerLang, mr) {
    if (printerLang !== 'fr' && printerLang !== 'en') return;
    if (chosen) {
      if (!synced && printerLang !== lang && mr && mr.connected) {
        synced = true;
        mr.gcode('INDX_AUTO_PA_LANGUAGE LANG=' + lang).then(null, function () { /* old plugin */ });
      }
      return;
    }
    chosen = true;
    if (printerLang === lang) return;
    try { window.localStorage.setItem(KEY, printerLang); } catch (e) { return; }
    window.location.reload();
  }

  document.documentElement.lang = lang;
  window.tx = tx;
  window.IapLang = {
    lang: lang, chosen: chosen, set: set, follow: follow, translateStatic: translateStatic,
    locale: lang === 'en' ? 'en-GB' : 'fr-FR'
  };
  translateStatic(document.body);
})();
