/* INDX auto PA - interface: launch the measurements, follow them, browse and
 * compare the results. Talks to Moonraker only (websocket + file manager).
 * AGPL-3.0. */
(function () {
  'use strict';

  var mr = new window.Moonraker();
  var Chart = window.IapChart;
  var fmt = Chart.fmt;

  var ESTIMATORS = [
    ['bd', tx('bd_pressure (coût composite)')],
    ['fall', tx('aire signée de descente')],
    ['segments', tx('estimation par segment')],
    ['integral', tx('aire intégrale U1')],
    ['phase', tx('déphasage')],
    ['exp', tx('réponse exponentielle')]
  ];
  var MARKERS = [
    ['deviation', tx('force au-dessus de la courbe')],
    ['variance', tx('force instable (écart-type)')],
    ['heater', tx('chauffe saturée / buse qui refroidit')],
    ['model', tx('écart au modèle de chauffe (Kalico)')],
    ['collapse', tx("effondrement (l'extrudeur saute)")]
  ];
  var STATES = {
    homing: tx("Prise d'origine"), moving: tx('Déplacement au-dessus du plateau'), heating: tx('Chauffe'),
    filament_heat: tx('Chaleur du filament (LOAD_FILAMENT)'),
    sweep: tx('Balayage du pressure advance'), flow: tx('Paliers de débit'), analysis: tx('Analyse des mesures')
  };
  var COLORS = ['var(--s1)', 'var(--s2)', 'var(--s3)', 'var(--s4)', 'var(--s5)', 'var(--s6)', 'var(--s7)', 'var(--s8)'];
  // the temperatures proposed after INDX_FLOW_TEMPS (= PROPOSAL_LABELS)
  var PROPOSALS = { flow: tx('Débit max'), balance: tx('Compromis'), quality: tx('Qualité') };

  var st = { indx_auto_pa: null, extruder: {}, print_stats: {}, webhooks: {} };
  var results = [];            // summaries, newest first
  var cache = {};              // file name -> {modified, data}
  var selected = null;         // result id
  var compare = {};            // result id -> true
  var running = null;          // {kind, started}
  var charts = [];
  var cycleIndex = null;

  function $(id) { return document.getElementById(id); }
  function h(tag, attrs, kids) {
    var e = document.createElement(tag);
    if (attrs) for (var k in attrs) {
      if (k === 'text') e.textContent = attrs[k];
      else if (k === 'html') e.innerHTML = attrs[k];
      else if (k.slice(0, 2) === 'on') e.addEventListener(k.slice(2), attrs[k]);
      else if (attrs[k] != null && attrs[k] !== false) e.setAttribute(k, attrs[k]);
    }
    (kids || []).forEach(function (c) { if (c != null) e.appendChild(typeof c === 'string' ? document.createTextNode(c) : c); });
    return e;
  }
  function num(v, d) { return (typeof v === 'number' && isFinite(v)) ? v.toFixed(d) : '–'; }
  function resultsPath() {
    var a = st.indx_auto_pa;
    return (a && a.results_path) || 'indx_auto_pa';
  }

  // ---------------------------------------------------------------- dialog
  function ask(title, body, okLabel, danger, cancelLabel) {
    var dlg = $('dlg');
    $('dlg-title').textContent = title;
    var b = $('dlg-body');
    b.innerHTML = '';
    (Array.isArray(body) ? body : [body]).forEach(function (p) {
      if (p) b.appendChild(typeof p === 'string' ? h('p', { text: p }) : p);
    });
    var ok = $('dlg-ok');
    ok.textContent = okLabel || 'OK';
    ok.className = danger ? 'danger' : 'primary';
    var cancel = dlg.querySelector('button[value=cancel]');
    if (cancel) cancel.textContent = cancelLabel || tx('Annuler');
    return new Promise(function (resolve) {
      dlg.returnValue = '';
      dlg.onclose = function () { resolve(dlg.returnValue === 'ok'); };
      if (dlg.showModal) dlg.showModal(); else resolve(window.confirm(title));
    });
  }

  // ----------------------------------------------------------------- pages
  // #home, #filaments[/NAME[/results|/orca]], #results, #printer, #orca,
  // #settings: the address keeps the page, so the browser's back works
  var PAGES = ['home', 'filaments', 'results', 'printer', 'orca', 'settings'];
  var page = 'home';
  var route = { name: null, sub: 'calib' };
  function go(p, name, sub) {
    var hash = '#' + p + (name ? '/' + encodeURIComponent(name) + (sub && sub !== 'calib' ? '/' + sub : '') : '');
    if (location.hash === hash) showPage(); else location.hash = hash;
  }
  function showPage() {
    var parts = String(location.hash || '').replace(/^#\/?/, '').split('/');
    var p = PAGES.indexOf(parts[0]) >= 0 ? parts[0] : 'home';
    page = p;
    if (p === 'filaments') {
      var n = parts[1] ? decodeURIComponent(parts[1]) : null;
      route.name = n || (wiz.name && profiles()[wiz.name] ? wiz.name : null);
      route.sub = parts[2] === 'results' || parts[2] === 'orca' ? parts[2] : 'calib';
      if (route.name && route.name !== wiz.name) { wiz.name = route.name; wizSave(); }
      $('fil-layout').classList.toggle('has-sel', !!parts[1]);
    }
    PAGES.forEach(function (x) {
      $('page-' + x).hidden = x !== p;
      if (x === p) $('nav-' + x).setAttribute('aria-current', 'page'); else $('nav-' + x).removeAttribute('aria-current');
    });
    renderPage(true);
    window.scrollTo(0, 0);
  }
  // draw the page shown; "entering" also fetches what it needs
  function renderPage(entering) {
    if (page === 'home') renderHome();
    else if (page === 'filaments') { filKey = null; renderFilaments(); if (entering) loadGcodes(); }
    else if (page === 'results') { renderList(); renderDetail(); }
    else if (page === 'printer') { renderCalib(); if (entering) loadCalib(false); }
    else if (page === 'orca') { renderCheck(true); if (entering) { loadGcodes(); loadFtGcode(); } }
    else if (page === 'settings') renderSettings();
  }
  window.addEventListener('hashchange', showPage);

  // FR/EN: French by default; the button switches the page and the console
  $('btn-lang').textContent = IapLang.lang === 'en' ? 'FR' : 'EN';
  $('btn-lang').title = IapLang.lang === 'en' ? 'Afficher en français' : 'Show in English';
  $('btn-lang').onclick = function () { IapLang.set(IapLang.lang === 'en' ? 'fr' : 'en', mr); };

  // light / dark: the app bar button picks one; Réglages also offers
  // "like Mainsail" (its mode and primary colour, from Moonraker's database)
  $('btn-theme').onclick = function () {
    IapTheme.set(IapTheme.mode === 'dark' ? 'light' : 'dark');
    if (page === 'settings') renderSettings();
  };
  function loadMainsail() {
    return mr.call('server.database.get_item', { namespace: 'mainsail', key: 'uiSettings' }).then(function (res) {
      IapTheme.mainsail((res && res.value) || {});
    }, function () { IapTheme.mainsail({}); }).then(function () { if (page === 'settings') renderSettings(); });
  }

  // ------------------------------------------------------- printer status
  function subscribe() {
    var objects = {
      indx_auto_pa: null,
      indx_chamber_soak: null,
      extruder: ['temperature', 'target'],
      print_stats: ['state', 'filename'],
      webhooks: ['state', 'state_message']
    };
    return mr.call('printer.objects.subscribe', { objects: objects }).then(function (res) {
      merge(res.status || {});
      if (!res.status || !res.status.indx_auto_pa) st.indx_auto_pa = null;
      updateStatus();
      loadResults();
      loadCalib(false);
      loadGcodes();
      if (page === 'orca') loadFtGcode();
    }).catch(function (e) {
      st.webhooks = { state: 'error', state_message: e.message };
      updateStatus();
    });
  }
  function merge(status) {
    for (var k in status) {
      if (k === 'indx_auto_pa' && st.indx_auto_pa === null) st.indx_auto_pa = {};
      st[k] = Object.assign(st[k] || {}, status[k]);
    }
  }

  mr.on('open', function () {
    $('st-conn').textContent = 'Moonraker';
    $('st-conn').className = 'chip on';
    subscribe();
    loadMainsail();
    loadFtView();
  });
  mr.on('close', function () {
    $('st-conn').textContent = tx('déconnecté');
    $('st-conn').className = 'chip off';
    updateStatus();
  });
  mr.on('notify_klippy_ready', function () { subscribe(); });
  mr.on('notify_klippy_shutdown', function () { st.webhooks = { state: 'shutdown' }; updateStatus(); });
  mr.on('notify_klippy_disconnected', function () { st.webhooks = { state: 'disconnected' }; updateStatus(); });
  mr.on('notify_status_update', function (p) { merge(p[0] || {}); updateStatus(); });
  mr.on('notify_gcode_response', function (p) {
    if (running || busyState()) logLine(String(p[0] || ''));
  });
  var listTimer = null;
  mr.on('notify_filelist_changed', function (p) {
    var item = (p[0] && p[0].item) || {};
    if ((item.root === 'config') && String(item.path || '').indexOf(resultsPath()) === 0) {
      clearTimeout(listTimer);
      listTimer = setTimeout(loadResults, 600);
    }
  });

  function busyState() {
    var a = st.indx_auto_pa && st.indx_auto_pa.activity;
    return a && a.state && a.state !== 'idle' ? a : null;
  }
  function klippyReady() { return mr.connected && st.webhooks && st.webhooks.state === 'ready'; }
  function printing() { var s = st.print_stats && st.print_stats.state; return s === 'printing' || s === 'paused'; }

  function updateStatus() {
    if (st.indx_auto_pa && st.indx_auto_pa.language) IapLang.follow(st.indx_auto_pa.language, mr);
    if (mr.connected) {
      var ws = st.webhooks && st.webhooks.state;
      $('st-conn').textContent = ws === 'ready' ? tx('Klipper prêt') : 'Klipper' + (ws ? tx(' : ') + ws : '…');
      $('st-conn').className = 'chip on' + (ws === 'ready' ? '' : ' warn');
    }
    var ex = st.extruder || {};
    $('st-temp').textContent = (typeof ex.temperature === 'number' ? ex.temperature.toFixed(0) : '–') +
      ' °C' + (ex.target ? ' / ' + ex.target.toFixed(0) : '');

    var banner = '';
    if (!mr.connected) banner = tx('Pas de connexion à Moonraker : nouvelle tentative…');
    else if (st.webhooks.state && st.webhooks.state !== 'ready') banner = tx('Klipper n\'est pas prêt (') + st.webhooks.state + ')' + (st.webhooks.state_message ? tx(' : ') + st.webhooks.state_message : '');
    else if (st.indx_auto_pa === null) banner = tx('Klipper ne connaît pas [indx_auto_pa] : ajoute [include indx_auto_pa.cfg] dans printer.cfg puis redémarre Klipper.');
    else if (printing()) banner = tx('Impression en cours : les mesures attendront la fin.');
    $('banner').hidden = !banner;
    $('banner').textContent = banner;

    var busy = busyState();
    updateIdleButtons();

    // run panel
    var show = !!(running || busy);
    $('run').hidden = !show;
    if (show) {
      var a = busy || {};
      $('run-title').textContent = running ? (running.title || (running.kind === 'flow' ? tx('Mesure du débit max') : tx('Mesure du pressure advance'))) : tx('Mesure en cours');
      var label = STATES[a.state] || (running ? tx('Envoi de la commande…') : a.state);
      var bar = $('run-bar');
      if ((a.state === 'sweep' || a.state === 'flow') && a.eta_s > 0 && typeof a.elapsed_s === 'number') {
        var pct = Math.min(100, 100 * a.elapsed_s / a.eta_s);
        bar.className = '';
        bar.style.width = pct.toFixed(1) + '%';
        label += ' · ' + Math.round(a.elapsed_s) + tx(' s sur ~') + Math.round(a.eta_s) + ' s';
      } else {
        bar.className = 'indet';
        bar.style.width = '';
      }
      $('run-state').textContent = label;
    }
    updateLive(show);
    updateChamber();
    refreshProfiles();
    renderCheck();
    if (page === 'filaments') renderFilamentsIfChanged();
    if (page === 'home') renderHomeIfChanged();
    if (page === 'settings') {
      var ck = JSON.stringify(st.indx_auto_pa && st.indx_auto_pa.calibration);
      if (ck !== calibKey) { calibKey = ck; renderCalibCard(); }
    }
  }
  var calibKey = null;
  // the load cell while a measurement runs (Kalico streams it, about 40 Hz)
  var liveChart = null, liveSeq = null;
  function updateLive(show) {
    var lv = st.indx_auto_pa && st.indx_auto_pa.live;
    var box = $('run-live');
    var on = !!(show && lv && lv.t && lv.t.length > 5);
    box.hidden = !on;
    if (!on || lv.seq === liveSeq) return;
    liveSeq = lv.seq;
    var opts = { title: tx('Force en direct'), xlabel: tx('temps (s)'), ylabel: tx('force (g)'), yunit: ' g', xunit: ' s',
      series: [{ name: null, x: lv.t, y: lv.f, color: COLORS[0], width: 1.4 }], height: 180 };
    if (liveChart) liveChart.update(opts); else liveChart = new Chart(box, opts);
  }
  function canRun() {
    return klippyReady() && st.indx_auto_pa !== null && !printing() && !busyState() && !running;
  }
  function updateIdleButtons() {
    var can = canRun();
    document.querySelectorAll('[data-needs-idle]').forEach(function (b) { b.disabled = !can; });
  }

  // ------------------------------------------------------ chamber soak
  // [indx_chamber_soak]: the chamber temperature in the band, and while
  // INDX_CHAMBER_SOAK waits, its progress and a skip button. A typed
  // command would wait for the print start: skipping writes the file the
  // wait watches (config/indx_auto_pa/chamber_skip).
  function updateChamber() {
    var c = st.indx_chamber_soak;
    var pill = $('st-chamber');
    var t = c && (c.active ? c.temperature : c.temperature_now);
    pill.hidden = !(c && typeof t === 'number');
    if (!pill.hidden) pill.textContent = tx('Enceinte ') + t.toFixed(0) + ' °C' + (c.active ? ' / ' + Math.round(c.target) : '');
    var box = $('chamber-wait');
    box.hidden = !(c && c.active);
    if (box.hidden) return;
    var bits = [Math.round(c.target) + tx(' °C pour ') + (c.material || tx('ce filament')),
      tx('maintenant ') + (typeof c.temperature === 'number' ? c.temperature.toFixed(1) : '–') + ' °C'];
    if (typeof c.rate === 'number') bits.push((c.rate >= 0 ? '+' : '') + c.rate.toFixed(1) + ' °C/min');
    if (typeof c.eta_min === 'number') bits.push(tx('encore ~') + Math.round(c.eta_min) + ' min');
    if (typeof c.elapsed_min === 'number') bits.push(Math.round(c.elapsed_min) + tx(' min écoulées') + (c.timeout_min ? tx(' sur ') + Math.round(c.timeout_min) + tx(' au plus') : ''));
    $('chamber-text').textContent = bits.join(' · ');
  }
  $('btn-chamber-skip').onclick = function () {
    var b = $('btn-chamber-skip');
    b.disabled = true;
    mr.upload('indx_auto_pa', 'chamber_skip', 'skip').then(function () {
      toast(tx("Attente de l'enceinte passée : l'impression continue"));
    }).catch(function (e) { toast(e.message, true); })
      .then(function () { setTimeout(function () { b.disabled = false; }, 3000); });
  };

  // ------------------------------------------------------ measurement forms
  // The fields of each measurement, built here: inline in a filament's step,
  // or in the free measurement dialog of Mesures. [name, label, attributes]
  var AREA = Math.PI * 0.875 * 0.875;
  function num_(a) { return Object.assign({ type: 'number' }, a); }
  var TEMP_F = ['TEMP', tx('Température (°C)'), num_({ min: 150, max: 350, step: 1 })];
  var KINDS = {
    temps: { cmd: 'INDX_FLOW_TEMPS', want: 'flow_temps', title: tx('Températures'),
      fields: [['TEMP', tx('Température centrale (°C)'), num_({ min: 150, max: 350, step: 1 })],
        ['TEMPS', tx('Températures (°C)'), { placeholder: '240,245,250', pattern: '^\\s*\\d{3}(\\s*,\\s*\\d{3})*\\s*$', title: tx('ex. 240,245,250') }],
        ['TARGET', tx('Débit voulu (mm³/s)'), num_({ min: 1, max: 80, step: 0.5 })]],
      checks: [['PA', tx('Mesurer ensuite le K à la température choisie'), false]] },
    flow: { cmd: 'INDX_MAX_FLOW', want: 'max_flow', title: tx('Débit max'),
      fields: [TEMP_F, ['MIN', tx('Débit mini (mm³/s)'), num_({ min: 0.5, max: 100, step: 0.5 })],
        ['MAX', tx('Débit maxi (mm³/s)'), num_({ min: 5, max: 100, step: 0.5 })],
        ['STEP', tx('Pas (mm³/s)'), num_({ min: 0.25, max: 10, step: 0.25 })],
        ['FAN', tx('Ventilateur (%)'), num_({ min: 0, max: 100, step: 5 })]],
      adv: [['DWELL', tx("Durée d'un palier (s)"), num_({ min: 0.5, max: 20, step: 0.5 })],
        ['DERATE_PCT', tx('Marge (%)'), num_({ min: 0, max: 50, step: 1 })]] },
    pa: { cmd: 'INDX_AUTO_PA', want: 'pressure_advance', title: tx('Pressure advance'),
      fields: [TEMP_F, ['KSTART', tx('K de départ'), num_({ min: 0, max: 2, step: 0.001 })],
        ['KEND', tx('K max'), num_({ min: 0.01, max: 2, step: 0.001 })],
        ['KSTEP', tx('Pas de K'), num_({ min: 0.001, max: 0.1, step: 0.001 })],
        ['CYCLES', tx('Cycles par K'), num_({ min: 4, max: 40, step: 1 })]],
      adv: [['VFR', tx('Débit rapide (mm³/s)'), num_({ min: 1, max: 60, step: 0.01 })],
        ['VFR_LOW', tx('Débit lent (mm³/s)'), num_({ min: 0.2, max: 20, step: 0.01 })],
        ['ESTIMATOR', tx('Estimateur'), { select: [['', tx('par défaut')], ['median', tx('médiane des estimateurs')], ['bd', 'bd_pressure'],
          ['fall', tx('aire de descente')], ['segments', tx('estimation par segment')], ['integral', tx('aire intégrale U1')], ['phase', tx('déphasage')],
          ['exp', tx('réponse exponentielle')]] }],
        ['MODE', tx('Recherche du K'), { select: [['', tx('par défaut')], ['SECANT', tx('resserrée (moins de K)')], ['GRID', tx('toute la plage')]] }]],
      checks: [['APPLY', tx('Appliquer le K trouvé'), true]] },
    retract: { cmd: 'INDX_RETRACT_TEST', want: 'retract', title: tx('Rétraction'),
      fields: [TEMP_F, ['FLOW', tx('Débit (mm³/s)'), num_({ min: 1, max: 40, step: 0.5, placeholder: '10' })],
        ['SPEED', tx('Vitesse de rétraction (mm/s)'), num_({ min: 5, max: 120, step: 1, placeholder: '35' })]],
      adv: [['LENGTHS', tx('Longueurs (mm)'), { placeholder: '0,0.2,0.4,0.6,0.8,1.0,1.2,1.6,2.0', pattern: '^\\s*[0-9.]+(\\s*,\\s*[0-9.]+)*\\s*$' }],
        ['HOLD', tx('Pause (s)'), num_({ min: 0.5, max: 5, step: 0.1, placeholder: '1' })],
        ['THRESHOLD', tx('Seuil (%)'), num_({ min: 1, max: 50, step: 1, placeholder: '5' })]] }
  };
  var ASK_TITLE = {
    pa: tx('Lancer la mesure du pressure advance ?'), flow: tx('Lancer la mesure du débit max ?'),
    temps: tx('Lancer le test des températures ?'), retract: tx('Lancer la mesure de la rétraction ?')
  };
  // the printer's defaults ([indx_auto_pa]) as placeholders
  function defaultPh(name) {
    var d = (st.indx_auto_pa && st.indx_auto_pa.defaults) || {};
    var m = { KSTART: d.kstart, KEND: d.kend, KSTEP: d.kstep, CYCLES: d.cycles, VFR: d.vfr, VFR_LOW: d.vfr_low,
      MIN: d.flow_min, MAX: d.flow_max, STEP: d.flow_step, DWELL: d.flow_dwell,
      FAN: d.flow_fan != null ? Math.round(d.flow_fan) : null, DERATE_PCT: d.flow_derate != null ? Math.round(100 * d.flow_derate) : null };
    return m[name] != null ? String(m[name]) : null;
  }

  function fe(box, name) { return box.querySelector('[name="' + name + '"]'); }
  function val(box, name) {
    var e = fe(box, name);
    if (!e) return null;
    var v = String(e.value || '').trim();
    return v === '' ? null : v;
  }
  function numOr(box, name, dflt) {
    var v = val(box, name);
    var n = v == null ? NaN : parseFloat(v);
    if (isFinite(n)) return n;
    var p = parseFloat(fe(box, name) && fe(box, name).placeholder);
    return isFinite(p) ? p : dflt;
  }

  // typed values, kept while the page redraws: "kind|filament" -> {field: value}
  var memo = {};
  // opts: {name: the profile (fixed), free: filament typed in the form, temp}
  function measureForm(kind, opts) {
    opts = opts || {};
    var K = KINDS[kind];
    var key = kind + '|' + (opts.name || '');
    var m = memo[key] || (memo[key] = {});
    var d = (st.indx_auto_pa && st.indx_auto_pa.defaults) || {};
    var box = h('div', { 'class': 'mform', 'data-kind': kind });
    function input(f) {
      var a = f[2] || {}, el;
      if (a.select) {
        el = h('select', { name: f[0] }, a.select.map(function (o) { return h('option', { value: o[0], text: o[1] }); }));
      } else {
        el = h('input', Object.assign({ name: f[0], type: 'text', autocomplete: 'off' }, a));
        var ph = defaultPh(f[0]);
        if (ph != null) el.placeholder = ph;
      }
      if (m[f[0]] != null) el.value = m[f[0]];
      else if (f[0] === 'TEMP' && opts.temp) el.value = String(Math.round(opts.temp));
      return h('label', {}, [f[1], el]);
    }
    if (opts.free) {
      box.appendChild(h('div', { 'class': 'fields' }, [h('label', {}, [tx('Filament'),
        h('input', { name: 'FILAMENT', type: 'text', maxlength: 40, list: 'fil-list', autocomplete: 'off', value: m.FILAMENT || opts.filament || '' })])]));
    }
    box.appendChild(h('div', { 'class': 'fields' }, K.fields.map(input)));
    if (K.adv) box.appendChild(h('details', {}, [h('summary', { text: tx('Avancé') }), h('div', { 'class': 'fields' }, K.adv.map(input))]));
    var hint = opts.free ? h('p', { 'class': 'hint', 'data-hint': kind }) : null;
    if (hint) box.appendChild(hint);
    (K.checks || []).concat(opts.free ? [['SAVE_PROFILE', tx('Enregistrer dans le profil du filament'), true]] : []).forEach(function (c) {
      var on = m[c[0]] != null ? m[c[0]] : (c[0] === 'APPLY' && kind === 'pa' ? d.apply !== false : c[2]);
      box.appendChild(h('label', { 'class': 'check' }, [h('input', { type: 'checkbox', name: c[0], checked: on ? 'checked' : null }), ' ' + c[1]]));
    });
    var est = h('span', { 'class': 'estimate' });
    var go = opts.free ? null : h('button', { type: 'button', 'class': 'primary step-form-go', 'data-needs-idle': '1',
      text: tx('Lancer la mesure'), onclick: function () { launch(box, opts); } });
    if (go) go.disabled = !canRun();
    box.appendChild(h('div', { 'class': 'form-foot' }, [est, go]));
    function refresh() {
      est.textContent = estText(estimate(kind, box));
      if (hint) hint.textContent = filHint(box);
    }
    function keep(e) {
      var t = e.target;
      if (t && t.name) m[t.name] = t.type === 'checkbox' ? t.checked : t.value;
      refresh();
    }
    box.addEventListener('input', keep);
    box.addEventListener('change', keep);
    refresh();
    return box;
  }

  function estimate(kind, box) {
    var d = (st.indx_auto_pa && st.indx_auto_pa.defaults) || {};
    if (kind === 'pa') {
      var k0 = numOr(box, 'KSTART', 0), k1 = numOr(box, 'KEND', 0.08), ks = numOr(box, 'KSTEP', 0.005);
      var cyc = numOr(box, 'CYCLES', 8), vfr = numOr(box, 'VFR', 19.24), vlow = numOr(box, 'VFR_LOW', 1.92);
      var ts = d.tslow || 1.0, tf = d.tfast || 0.25, wu = d.warmup || 4;
      if (!(k1 > k0 && ks > 0)) return null;
      var n = Math.floor((k1 - k0) / ks + 1e-9) + 1;
      var mode = (val(box, 'MODE') || d.mode || 'secant').toLowerCase();
      var lead = 1;
      var m = n;
      if (mode === 'secant') {
        // a search measures about 3 + log2(n) of the n values, each after 2 slow legs
        m = Math.min(n, 3 + Math.ceil(Math.log(Math.max(2, n)) / Math.LN2));
        lead = 2;
      }
      var sec = m * (lead * ts + cyc * (tf + ts)) + (wu - lead) * ts;
      var mm = (m * (lead * vlow * ts + cyc * (vfr * tf + vlow * ts)) + (wu - lead) * vlow * ts) / AREA;
      return { n: m, sec: sec, mm: mm, what: (m < n ? tx('environ ') + m + tx(' valeurs de K sur ') + n : n + tx(' valeurs de K')) };
    }
    if (kind !== 'flow') return null;
    var q0 = numOr(box, 'MIN', 5), q1 = numOr(box, 'MAX', 35), qs = numOr(box, 'STEP', 1.5), dw = numOr(box, 'DWELL', 2);
    if (!(q1 > q0 && qs > 0)) return null;
    var levels = [];
    for (var q = q0; q <= q1 + 1e-9; q += qs) levels.push(q);
    var wu2 = d.flow_warmup != null ? d.flow_warmup : 3;
    var mm2 = levels.reduce(function (s, x) { return s + x * dw; }, 0) / AREA + q0 * wu2 / AREA;
    return { n: levels.length, sec: levels.length * dw + wu2 + 2, mm: mm2, what: levels.length + tx(' paliers') };
  }
  function estText(e) {
    if (!e) return '';
    var t = e.sec >= 90 ? Math.round(e.sec / 60) + ' min' : Math.round(e.sec) + ' s';
    return e.what + ' · ~' + t + ' · ~' + Math.round(e.mm) + tx(' mm de filament');
  }

  function buildScript(box, opts) {
    var kind = box.getAttribute('data-kind'), K = KINDS[kind];
    var parts = [K.cmd];
    var fil = opts && opts.name ? opts.name : val(box, 'FILAMENT');
    if (fil) parts.push('FILAMENT=' + fil.replace(/[^A-Za-z0-9_+.-]+/g, '_'));
    K.fields.concat(K.adv || []).forEach(function (f) {
      if (f[0] === 'DERATE_PCT') return;
      var v = val(box, f[0]);
      if (v != null) parts.push(f[0] + '=' + v.replace(/\s+/g, ''));
    });
    if (kind === 'pa') parts.push('APPLY=' + (fe(box, 'APPLY').checked ? 1 : 0));
    // the temperature is chosen in the page at the end (chooseTemp), then the K
    if (kind === 'temps') parts.push('APPLY=0');
    var sp = fe(box, 'SAVE_PROFILE');
    if (sp && !sp.checked) parts.push('SAVE_PROFILE=0');
    if (kind === 'flow') {
      var dp = val(box, 'DERATE_PCT');
      if (dp != null && isFinite(parseFloat(dp))) parts.push('DERATE=' + (parseFloat(dp) / 100).toFixed(3));
    }
    return parts.join(' ');
  }

  // what may be wrong on the head for a measurement of profile name
  function headWarnings(name) {
    var l = loaded(), p = profiles()[name] || {};
    var out = [];
    if (l.nozzle && p.nozzle && Math.abs(l.nozzle - p.nozzle) > 0.01) {
      out.push(tx('Attention : l\'outil T') + l.tool + tx(' a une buse de ') + num(l.nozzle, 2) +
        tx(' mm, le profil ') + name + tx(' est pour ') + num(p.nozzle, 2) + tx(' mm. La mesure ne vaudra pas pour ce profil.'));
    }
    if (l.material && l.material !== name && l.material !== p.material) {
      out.push(tx('Attention : l\'INDX indique ') + l.material + tx(' dans T') + l.tool + tx('. La mesure extrude ce qui est vraiment dans l\'outil.'));
    }
    return out;
  }

  // The filament's heat capacity, for Kalico's INDX heater model: a load
  // sets INDX's preset; not measured, the model can expect the nozzle much
  // hotter than it is at high flow, and INDX's heat watch stops the print
  // (or the max flow test). l.heat is missing without the INDX Suite.
  function heatState(name) {
    var l = loaded(), p = profiles()[name] || {};
    if (!l.heat || !l.material || (l.material !== name && l.material !== p.material)) return null;
    return { measured: l.heat === 'measured', dhc: l.dhc, kept: p.heat && p.heat.dhc ? p.heat : null,
      other: !!(l.heat === 'measured' && p.heat && p.heat.dhc && l.dhc && Math.abs(p.heat.dhc - l.dhc) > 0.02), tool: l.tool };
  }
  function heatWarning(name) {
    var s = heatState(name);
    if (!s || s.measured) return null;
    return s.kept
      ? tx('La chaleur prise par ce filament a été mesurée, mais un chargement a remis le préréglage de l\'INDX dans T') + s.tool + tx('. Remets la valeur mesurée, sinon le débit trouvé peut être celui du modèle de chauffe, pas celui de la fusion.')
      : tx('La chaleur prise par ce filament n\'est pas mesurée pour T') + s.tool + tx(' (préréglage de l\'INDX). Le débit trouvé peut être la limite du modèle de chauffe de Kalico, pas celle de la fusion, et une impression rapide peut se mettre en pause.');
  }
  function heatBox(name, always) {
    var s = heatState(name);
    if (!s || (s.measured && !always)) return null;
    var w = heatWarning(name);
    var acts = [];
    if (s.kept && (!s.measured || s.other)) {
      acts.push(h('button', { type: 'button', 'class': 'small', 'data-needs-idle': '1', 'data-heat': 'restore', text: tx('Remettre la valeur mesurée') + ' (' + num(s.kept.dhc, 2) + ')',
        onclick: function () {
          mr.gcode('INDX_FILAMENT_HEAT RESTORE=1 FILAMENT=' + name)
            .then(function () { toast(tx('Valeur mesurée remise dans T') + s.tool); })
            .catch(function (e) { toast(e.message, true); });
        } }));
    }
    acts.push(h('button', { type: 'button', 'class': 'small', 'data-needs-idle': '1', 'data-heat': 'measure',
      text: s.measured ? tx('Mesurer à nouveau') : tx('Mesurer la chaleur du filament'), onclick: function () { measureHeat(name); } }));
    return h('div', { 'class': 'sub-block heat-box' }, [
      h('div', { 'class': 'sub-title', text: tx('Chaleur prise par le filament') }),
      w ? h('div', { 'class': 'warn-box', text: w })
        : h('p', { 'class': 'small', text: num(s.dhc, 2) + ' J/cm³/K' + tx(' mesurés pour T') + s.tool + (s.kept && s.kept.preset ? tx(' (préréglage de l\'INDX : ') + num(s.kept.preset, 2) + ')' : '') }),
      h('div', { 'class': 'actions' }, acts)]);
  }
  function measureHeat(name) {
    var p = profiles()[name] || {}, t = p.temp || (autoTemp(name) || [])[0];
    var script = 'INDX_FILAMENT_HEAT FILAMENT=' + name + (t ? ' TEMP=' + Math.round(t) : '');
    ask(tx('Mesurer la chaleur du filament') + ' · ' + name, [
      tx('L\'INDX déplace la tête à son endroit de chargement, chauffe, extrude 5 à 17 cm de filament et mesure la chaleur qu\'il emporte. La valeur sert au modèle de chauffe de Kalico pour cet outil et reste dans le profil.'),
      tx('Le filament peut rester chargé. Vérifie que rien n\'est sous la buse. La chauffe est coupée à la fin.'),
      h('p', {}, [tx('Commande : '), h('code', { text: script })])], tx('Lancer')).then(function (ok) {
      if (!ok) return;
      runMeasure(script, 'heat', tx('Chaleur du filament') + ' · ' + name).then(function (done) {
        if (done) toast(tx('Chaleur du filament mesurée. Refais le débit max s\'il a été mesuré avant.'));
      });
    });
  }

  function launch(box, opts) {
    opts = opts || {};
    var bad = Array.prototype.filter.call(box.querySelectorAll('input, select'), function (i) { return !i.checkValidity(); })[0];
    if (bad) {
      if (bad.isConnected) bad.reportValidity();
      else toast(tx('Valeur invalide : ') + bad.name, true);
      return;
    }
    var kind = box.getAttribute('data-kind'), K = KINDS[kind];
    var e = estimate(kind, box);
    var script = buildScript(box, opts);
    var name = opts.name || null;
    var wantPa = kind === 'temps' && !!(fe(box, 'PA') && fe(box, 'PA').checked);
    ask(ASK_TITLE[kind] + (name ? ' · ' + name : ''), [
      tx("La tête prend l'origine si besoin, monte à Z 50 au centre du plateau, chauffe, puis extrude dans le vide") +
        (e ? ' (' + estText(e) + ').' : '.')
    ].concat((name ? headWarnings(name).concat((kind === 'flow' || kind === 'temps') && heatWarning(name) ? [heatWarning(name)] : []) : []).map(function (w) { return h('p', { 'class': 'warn', text: w }); })).concat([
      tx('Vérifie : un outil sur la tête, rien sous la buse, le filament chargé.') +
        (kind === 'flow' || kind === 'temps' ? tx(" Les derniers paliers peuvent faire sauter l'extrudeur : c'est voulu.") : ''),
      kind === 'temps' ? h('p', { text: tx('Chaque température fait une mesure de débit max complète, de la plus froide à la plus chaude. La page te demande quelle température garder une fois la dernière mesurée.') }) : null,
      h('p', {}, [tx('Commande : '), h('code', { text: script })])
    ]), tx('Lancer')).then(function (ok) {
      if (!ok) return;
      // kept in this browser: the choice opens even if the page is reloaded
      // or loses Moonraker before the end (checkPendingTemps)
      if (kind === 'temps') pendingTemps({ known: results.filter(function (r) { return kindOf(r) === 'flow_temps'; }).map(function (r) { return r.id; }), pa: wantPa });
      runMeasure(script, kind === 'temps' ? 'flow' : kind, K.title + (name ? ' · ' + name : '')).then(function (done) {
        if (kind === 'temps') { if (done) checkPendingTemps(!name, true); return; }
        if (!done) return;
        var newest = results.filter(function (r) { return kindOf(r) === K.want; })[0];
        if (!newest) return;
        if (!name) showResult(newest.id);
        else toast(K.title + ' · ' + name + tx(' : terminé'), false, { label: tx('Voir la mesure'), fn: function () { showResult(newest.id); } });
      });
    });
  }

  // run one measurement command with the run card; true once it ended well
  // and the results are reloaded
  function runMeasure(script, runKind, title) {
    running = { kind: runKind, title: title, started: Date.now() };
    $('run-log').innerHTML = '';
    logLine('> ' + script);
    updateStatus();
    window.scrollTo({ top: 0, behavior: 'smooth' });
    return mr.gcode(script).then(function () {
      logLine(tx('Terminé.'));
      // still running while the results reload: what follows the run is the
      // caller's (checkPendingTemps leaves it alone meanwhile)
      return loadResults().then(function () {
        running = null;
        updateStatus();
        return true;
      });
    }).catch(function (err) {
      logLine('!! ' + err.message, true);
      running = null;
      updateStatus();
      toast(err.message, true);
      return false;
    });
  }

  // a temperature series started from this browser, waiting for its choice
  var PENDING_KEY = 'iap.pendingTemps';
  function pendingTemps(v) {
    try {
      if (v === undefined) return JSON.parse(window.localStorage.getItem(PENDING_KEY)) || null;
      if (v === null) window.localStorage.removeItem(PENDING_KEY);
      else window.localStorage.setItem(PENDING_KEY, JSON.stringify(v));
    } catch (e) { /* no storage: only the run's own end asks */ }
    return null;
  }
  // series answered "Plus tard" in this browser: not asked again by itself
  var LATER_KEY = 'iap.tempsLater';
  function laterTemps(id) {
    var l = [];
    try { l = JSON.parse(window.localStorage.getItem(LATER_KEY)) || []; } catch (e) { l = []; }
    if (id) {
      l = l.filter(function (x) { return x !== id; }).concat([id]).slice(-20);
      try { window.localStorage.setItem(LATER_KEY, JSON.stringify(l)); } catch (e) { /* forgotten */ }
    }
    return l;
  }
  // the printer idle, ask now: a new series since a launch from this
  // browser, else the newest series whose profile still waits for its choice
  // (launched from another page or device, or the page away at its end)
  // ended: called at the end of the run itself (the status may still say busy)
  function checkPendingTemps(show, ended) {
    if (running || $('dlg').open) return;
    var act = (st.indx_auto_pa && st.indx_auto_pa.activity) || {};
    if (!ended && act.state && act.state !== 'idle') return;
    var series = results.filter(function (x) { return kindOf(x) === 'flow_temps'; });
    var pend = pendingTemps();
    if (pend) {
      var r = series.filter(function (x) { return (pend.known || []).indexOf(x.id) < 0; })[0];
      if (r) {
        pendingTemps(null);
        if (show) showResult(r.id);
        chooseTemp(r, pend.pa);
        return;
      }
    }
    var later = laterTemps();
    var w = series.filter(function (x) {
      var p = profiles()[cleanName(x.profile)];
      return x.applied == null && p && p.temps && p.temps.result === x.id && p.temps.applied === false &&
        later.indexOf(x.id) < 0 && !askedTemps[x.id];
    })[0];
    if (w) chooseTemp(w, false);
  }

  // series asked in this page already: the status or the file can lag
  // behind the answer, which must not ask again
  var askedTemps = {};
  // the end of a temperature series: the user picks one of its proposals,
  // which goes into the profile (INDX_FLOW_TEMPS_USE); then the K, if asked
  function chooseTemp(r, wantPa) {
    // every temperature measured is a choice; the proposals mark theirs
    var props = groupProposals(r.proposals).filter(function (g) { return g.temp != null; });
    var groups = (r.rows || []).filter(function (x) { return !x.error && x.max_flow != null; }).map(function (x) {
      var g = props.filter(function (p) { return Math.abs(p.temp - x.temp) < 0.5; })[0];
      return { temp: x.temp, max_flow: x.max_flow, external: x.external, above_range: x.above_range,
        keys: g ? g.keys : [], whys: g ? g.whys : [tx('limite : ') + tx(x.source || '–')] };
    }).sort(function (a, b) { return a.temp - b.temp; });
    if (!groups.length) { toast(tx('Aucune température mesurée dans cette série.'), true); return; }
    askedTemps[r.id] = true;
    var name = cleanName(r.profile);
    var pick = groups.filter(function (g) { return g.keys.indexOf('balance') >= 0; })[0] || groups[0];
    var list = h('div', { 'class': 'choose-temp' });
    groups.forEach(function (g) {
      var radio = h('input', { type: 'radio', name: 'choose-temp', value: String(g.temp), checked: g === pick ? 'checked' : null });
      list.appendChild(h('label', { 'class': 'choose-row' }, [radio, h('div', {}, [
        h('div', {}, [h('b', { text: Math.round(g.temp) + ' °C' }), g.keys.length ? ' · ' + g.keys.map(function (k) { return PROPOSALS[k] || k; }).join(' · ') : '']),
        h('div', { 'class': 'small', text: (g.above_range ? '> ' : '') + num(g.max_flow, 1) + tx(' mm³/s, parois extérieures ') +
          (g.external != null ? num(g.external, 1) : '–') + ' mm³/s' }),
        h('div', { 'class': 'muted small', text: g.whys.map(function (w) { return tx(w); }).join(' ; ') })])]));
    });
    var body = [tx('Le test ne voit que la fusion. Plus froid : détails plus nets, moins de coulures et de fils. Plus chaud : meilleure adhésion entre couches (important pour l\'ABS et l\'ASA), que ce test ne mesure pas.'), list];
    if (!name) body.push(h('p', { 'class': 'muted small', text: tx('Sans profil de filament : la température sert seulement à la mesure du K.') }));
    ask(tx('Choisir la température') + (r.filament ? ' · ' + r.filament : ''), body,
      wantPa ? tx('Utiliser et mesurer le K') : tx('Utiliser cette température'), false, tx('Plus tard')).then(function (ok) {
      if (!ok) {
        laterTemps(r.id);
        toast(tx('Température à choisir plus tard, depuis la série.'), false, { label: tx('Voir la série'), fn: function () { showResult(r.id); } });
        return;
      }
      var sel = list.querySelector('input:checked');
      var t = sel ? Math.round(parseFloat(sel.value)) : Math.round(pick.temp);
      var step = name ? mr.gcode('INDX_FLOW_TEMPS_USE ID=' + r.id + ' TEMP=' + t) : Promise.resolve();
      step.then(function () {
        delete cache[r._file];
        if (name) toast(tx('Profil ') + name + ' : ' + t + ' °C');
        if (!wantPa) return loadResults();
        var script = 'INDX_AUTO_PA' + (r.filament ? ' FILAMENT=' + r.filament : '') + ' TEMP=' + t;
        return runMeasure(script, 'pa', tx('Mesure du pressure advance') + (r.filament ? ' · ' + r.filament : '')).then(function (done) {
          if (!done) return;
          var pa = results.filter(function (x) { return kindOf(x) === 'pressure_advance'; })[0];
          if (pa) toast(tx('K mesuré à ') + t + ' °C', false, { label: tx('Voir la mesure'), fn: function () { showResult(pa.id); } });
        });
      }).catch(function (e) { toast(e.message, true); });
    });
  }

  // Mesures: a measurement outside a filament's steps (any name, a test)
  var FREE_KINDS = [['temps', tx('Températures')], ['flow', tx('Débit max')], ['pa', 'PA'], ['retract', tx('Rétraction')], ['ratio', tx('Flow ratio')]];
  function freeMeasure(kind) {
    kind = kind || 'pa';
    var holder = h('div');
    var seg = h('div', { 'class': 'seg', role: 'group', 'aria-label': tx('Type de mesure') });
    function draw() {
      seg.innerHTML = '';
      FREE_KINDS.forEach(function (k) {
        seg.appendChild(h('button', { type: 'button', 'class': 'seg-btn', 'data-kind': k[0], 'aria-pressed': k[0] === kind ? 'true' : 'false',
          text: k[1], onclick: function () { kind = k[0]; draw(); } }));
      });
      holder.innerHTML = '';
      if (kind === 'ratio') {
        var box = h('div', { 'class': 'mform', 'data-kind': 'ratio' }, [
          h('p', { 'class': 'small', text: tx("Les blocs du test de flow ratio d'Orca, préparés avec tes réglages Orca et tes mesures, à imprimer ; tu choisis ensuite le bloc le plus lisse.") }),
          h('div', { 'class': 'fields' }, [h('label', {}, [tx('Filament'), h('input', { name: 'FILAMENT', type: 'text', maxlength: 40, list: 'fil-list', autocomplete: 'off' })])]),
          h('p', { 'class': 'hint', 'data-hint': 'ratio' })]);
        var upd = function () { box.querySelector('[data-hint]').textContent = filHint(box); };
        box.addEventListener('input', upd);
        upd();
        holder.appendChild(box);
      } else {
        holder.appendChild(measureForm(kind, { free: true }));
      }
    }
    draw();
    $('dlg').classList.add('wide');
    ask(tx('Mesure libre'), [
      h('p', { 'class': 'small muted', text: tx("Pour essayer un réglage ou un filament sans profil. Avant de lancer : un outil sur la tête, rien sur le plateau sous la buse, le filament chargé. La tête prend l'origine si besoin, monte à Z 50 au centre du plateau puis extrude dans le vide.") }),
      seg, holder], tx('Continuer')).then(function (ok) {
      $('dlg').classList.remove('wide');
      if (!ok) return;
      var box = holder.firstChild;
      if (kind === 'ratio') {
        var raw = val(box, 'FILAMENT');
        var name = raw ? cleanName(raw) : loaded().material;
        if (!name) { toast(tx('Indique le filament.'), true); return; }
        flowTestPrepare(name);
        return;
      }
      launch(box, { free: true });
    });
  }
  $('btn-free').onclick = function () { freeMeasure(); };

  $('btn-estop').onclick = function () {
    ask(tx("Arrêt d'urgence ?"), [tx("Klipper s'arrête immédiatement (M112) : moteurs et chauffes coupés. Il faudra un FIRMWARE_RESTART ensuite.")],
      tx("Arrêt d'urgence"), true).then(function (ok) {
      if (ok) mr.call('printer.emergency_stop').catch(function () {});
    });
  };

  function logLine(text, err) {
    var log = $('run-log');
    var line = h('div', { text: text });
    if (err || /^!!/.test(text)) line.className = 'err';
    log.appendChild(line);
    while (log.childNodes.length > 400) log.removeChild(log.firstChild);
    log.scrollTop = log.scrollHeight;
  }

  // --------------------------------------------------------------- results
  function kindOf(r) { return r.kind === 'max_flow' || r.kind === 'retract' || r.kind === 'flow_temps' ? r.kind : 'pressure_advance'; }
  var KIND_BADGE = { pressure_advance: 'PA', max_flow: tx('Débit'), retract: tx('Rétr.'), flow_temps: '°C' };

  function loadResults() {
    if (!mr.connected) return Promise.resolve();
    var path = 'config/' + resultsPath();
    return mr.call('server.files.get_directory', { path: path, extended: false }).then(function (res) {
      var files = (res.files || []).filter(function (f) {
        // measurements only: <filament>_<temp>C_<date>-<time>.json
        return /_\d{8}-\d{6}\.json$/.test(f.filename);
      });
      return Promise.all(files.map(function (f) {
        var c = cache[f.filename];
        if (c && c.modified === f.modified) return c.data;
        return mr.getJson(resultsPath() + '/' + f.filename).then(function (data) {
          data._file = f.filename;
          cache[f.filename] = { modified: f.modified, data: data };
          return data;
        }).catch(function () { return null; });
      }));
    }).then(function (list) {
      // PA, max flow and retraction measurements
      results = (list || []).filter(function (r) {
        return r && (!r.kind || r.kind === 'pressure_advance' || r.kind === 'max_flow' || r.kind === 'retract' || r.kind === 'flow_temps');
      }).sort(function (a, b) {
        return String(b.created || '').localeCompare(String(a.created || ''));
      });
      if (selected && !results.some(function (r) { return r.id === selected; })) selected = null;
      if (!selected && results.length) selected = (visibleResults()[0] || results[0]).id;
      Object.keys(compare).forEach(function (id) { if (!results.some(function (r) { return r.id === id; })) delete compare[id]; });
      $('res-count').textContent = results.length ? String(results.length) : '';
      if (page === 'results') { renderList(); renderDetail(); }
      else if (page === 'home') renderHome();
      else if (page === 'filaments') { filKey = null; renderFilaments(); }
      setTimeout(function () { checkPendingTemps(false); }, 0);
    }).catch(function (e) {
      // folder missing: nothing measured yet
      results = [];
      $('res-count').textContent = '';
      if (page === 'results') renderList();
      if (!/not found|does not exist|404/i.test(e.message)) console.warn(e);
    });
  }

  function label(r) {
    if (kindOf(r) === 'flow_temps') {
      var ts = (r.temps || []).map(function (t) { return Math.round(t); });
      return (r.filament || tx('sans nom')) + ' ' + (ts.length ? ts[0] + '–' + ts[ts.length - 1] : '?') + ' °C';
    }
    return (r.filament || tx('sans nom')) + ' ' + Math.round(r.temp || 0) + ' °C';
  }
  function dateOf(r) {
    var c = String(r.created || '');
    var m = c.match(/^(\d{4})-(\d\d)-(\d\d) (\d\d):(\d\d)/);
    return m ? m[3] + '/' + m[2] + ' ' + m[4] + ':' + m[5] : c;
  }
  function mainValue(r) {
    if (kindOf(r) === 'retract') return r.recommended != null ? (r.above_range ? '> ' : '') + num(r.recommended, 2) + ' mm' : '–';
    if (kindOf(r) === 'max_flow') return r.above_range ? '> ' + num(r.max_flow, 1) : num(r.max_flow, 1) + ' mm³/s';
    if (kindOf(r) === 'flow_temps') {
      var tk = r.applied != null ? r.applied : r.chosen;
      return tk != null ? Math.round(tk) + ' °C' : '–';
    }
    return r.k_opt != null ? 'K ' + num(r.k_opt, 4) : tx('pas de K');
  }

  // the list's filters, kept in this browser: kind (all, PA, max flow) and
  // filament
  var RES_KEY = 'iap.resfilter';
  var resFilter = (function () {
    try { return JSON.parse(window.localStorage.getItem(RES_KEY)) || {}; } catch (e) { return {}; }
  })();
  function visibleResults() {
    return results.filter(function (r) {
      return (!resFilter.kind || kindOf(r) === resFilter.kind) && (!resFilter.filament || r.filament === resFilter.filament);
    });
  }
  function setResFilter(key, value) {
    resFilter[key] = value || '';
    try { window.localStorage.setItem(RES_KEY, JSON.stringify(resFilter)); } catch (e) { /* forgotten */ }
    var vis = visibleResults();
    if (vis.length && !vis.some(function (r) { return r.id === selected; })) {
      selected = vis[0].id;
      compare = {};
    }
    renderList();
    renderDetail();
  }
  function filterBar() {
    var n = { '': results.length, pressure_advance: 0, max_flow: 0, retract: 0, flow_temps: 0 };
    results.forEach(function (r) { n[kindOf(r)]++; });
    var chips = h('div', { 'class': 'seg', role: 'group', 'aria-label': tx('Type de mesure') },
      [['', tx('Tout')], ['pressure_advance', 'PA'], ['max_flow', tx('Débit')], ['flow_temps', tx('Températures')], ['retract', tx('Rétraction')]].filter(function (c) {
        return !c[0] || n[c[0]] || resFilter.kind === c[0];
      }).map(function (c) {
        return h('button', { type: 'button', 'class': 'seg-btn', 'data-kind': c[0] || 'all',
          'aria-pressed': (resFilter.kind || '') === c[0] ? 'true' : 'false',
          text: c[1] + ' ' + n[c[0]], onclick: function () { setResFilter('kind', c[0]); } });
      }));
    var fils = [];
    results.forEach(function (r) { if (r.filament && fils.indexOf(r.filament) < 0) fils.push(r.filament); });
    fils.sort();
    if (resFilter.filament && fils.indexOf(resFilter.filament) < 0) resFilter.filament = '';
    var sel = null;
    if (fils.length > 1) {
      sel = h('select', { 'class': 'res-fil', 'aria-label': tx('Filament'),
        onchange: function () { setResFilter('filament', this.value); } },
        [h('option', { value: '', text: tx('tous les filaments') })].concat(fils.map(function (f) {
          return h('option', { value: f, text: f, selected: resFilter.filament === f ? 'selected' : null });
        })));
    }
    return h('div', { 'class': 'res-filter' }, [chips, sel]);
  }

  function renderList() {
    var list = $('res-list');
    list.innerHTML = '';
    if (!results.length) {
      list.appendChild(h('div', { 'class': 'empty', text: tx('Aucune mesure enregistrée pour l\'instant.') }));
      return;
    }
    list.appendChild(filterBar());
    var vis = visibleResults();
    if (!vis.length) {
      list.appendChild(h('div', { 'class': 'empty', text: tx('Aucune mesure de ce type pour ce filament.') }));
      return;
    }
    var selR = results.filter(function (r) { return r.id === selected; })[0];
    vis.forEach(function (r) {
      var isSel = r.id === selected;
      var sameKind = selR && kindOf(selR) === kindOf(r) && kindOf(r) !== 'flow_temps';
      var cmp = null;
      if (!isSel && sameKind) {
        var nCmp = Object.keys(compare).length;
        var box = h('input', { type: 'checkbox', checked: compare[r.id] ? 'checked' : null,
          disabled: (!compare[r.id] && nCmp >= 2) ? 'disabled' : null,
          'aria-label': tx('Comparer avec ') + label(r) });
        box.addEventListener('click', function (ev) { ev.stopPropagation(); });
        box.addEventListener('change', function () {
          if (box.checked) compare[r.id] = true; else delete compare[r.id];
          renderList(); renderDetail();
        });
        cmp = h('label', { 'class': 'cmp' }, [box, tx('comparer')]);
      }
      var item = h('div', { 'class': 'res-item', role: 'button', tabindex: '0', 'aria-current': isSel ? 'true' : 'false',
        onclick: function () { selectResult(r.id); },
        onkeydown: function (ev) { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); selectResult(r.id); } } }, [
        h('div', { 'class': 'name' }, [h('span', { 'class': 'badge', text: KIND_BADGE[kindOf(r)] }), label(r)]),
        h('div', { 'class': 'val', text: mainValue(r) }),
        h('div', { 'class': 'meta' }, [
          h('span', { text: dateOf(r) + (r.tool != null && r.tool >= 0 ? ' · T' + r.tool : '') }), cmp
        ])
      ]);
      list.appendChild(item);
    });
  }

  // open Mesures on one measurement, its filters widened if they hide it
  function showResult(id) {
    var r = results.filter(function (x) { return x.id === id; })[0];
    if (!r) return;
    if (resFilter.kind && resFilter.kind !== kindOf(r)) resFilter.kind = '';
    if (resFilter.filament && resFilter.filament !== r.filament) resFilter.filament = '';
    selected = id;
    compare = {};
    cycleIndex = null;
    go('results');
  }
  function selectResult(id) {
    if (selected !== id) {
      var a = results.filter(function (r) { return r.id === selected; })[0];
      var b = results.filter(function (r) { return r.id === id; })[0];
      if (!a || !b || kindOf(a) !== kindOf(b)) compare = {};
      delete compare[id];
      selected = id;
      cycleIndex = null;
    }
    renderList();
    renderDetail();
  }

  function destroyCharts() { charts.forEach(function (c) { if (c.ro) c.ro.disconnect(); }); charts = []; }
  function chartCard(parent, opts) {
    var card = h('div', { 'class': 'card' });
    var host = h('div');
    card.appendChild(host);
    parent.appendChild(card);
    var c = new Chart(host, opts);
    charts.push(c);
    return c;
  }

  function fileLink(r, ext, text) {
    return h('a', { 'class': 'button small', href: mr.fileUrl(resultsPath() + '/' + r.id + '.' + ext),
      download: r.id + '.' + ext, text: text });
  }

  function deleteResult(r) {
    ask(tx('Supprimer cette mesure ?'), [label(r) + ', ' + dateOf(r) + (kindOf(r) === 'flow_temps'
      ? tx('. Le rapport de la série est supprimé ; les mesures de chaque température restent.')
      : tx('. Les fichiers json, csv, html et npz sont supprimés.'))],
      tx('Supprimer'), true).then(function (ok) {
      if (!ok) return;
      Promise.all(['json', 'csv', 'html', 'npz'].map(function (ext) {
        return mr.call('server.files.delete_file', { path: 'config/' + resultsPath() + '/' + r.id + '.' + ext }).catch(function () {});
      })).then(function () {
        delete cache[r._file];
        if (selected === r.id) selected = null;
        loadResults();
      });
    });
  }

  function renderDetail() {
    var box = $('res-detail');
    destroyCharts();
    box.innerHTML = '';
    var r = visibleResults().filter(function (x) { return x.id === selected; })[0];
    if (!r) {
      box.appendChild(h('div', { 'class': 'card empty', text: results.length ? tx('Choisis une mesure à gauche.') :
        tx('Les mesures se lancent depuis la page d\'un filament, ou avec Mesure libre : elles apparaîtront ici.') }));
      return;
    }
    var others = results.filter(function (x) { return compare[x.id]; });
    if (kindOf(r) === 'max_flow') renderFlow(box, r, others);
    else if (kindOf(r) === 'flow_temps') renderTemps(box, r);
    else if (kindOf(r) === 'retract') renderRetract(box, r, others);
    else renderPa(box, r, others);
  }

  function notesList(r) {
    var ul = h('ul', { 'class': 'notes' });
    (r.notes || []).forEach(function (n) { ul.appendChild(h('li', { text: tx(n) })); });
    return (r.notes || []).length ? ul : null;
  }

  function seriesName(r) { return label(r) + ' · ' + dateOf(r); }

  // ------------------------------------------------------------- PA detail
  // Each detail: the result and its main chart, then "Détails techniques"
  // (every estimator, chart and table), folded.
  function detailCard(box, title) {
    var card = h('section', { 'class': 'card' }, [h('div', { 'class': 'card-head' }, [h('h2', { text: title })])]);
    var body = h('div', { 'class': 'card-body' });
    card.appendChild(body);
    box.appendChild(card);
    return { card: card, body: body };
  }
  function techBox(card) {
    var body = h('div', { 'class': 'card-body' });
    card.appendChild(h('details', { 'class': 'tech' }, [h('summary', { text: tx('Détails techniques') }), body]));
    return body;
  }
  function delBtn(r) {
    return h('button', { type: 'button', 'class': 'small danger', text: tx('Supprimer'), onclick: function () { deleteResult(r); } });
  }
  // the estimators that agree with the K kept (within 1.5 steps)
  function agreeing(r) {
    var tol = 1.5 * (r.kstep || 0.005), n = 0, all = 0;
    var kk = r.k_measured != null ? r.k_measured : r.k_opt;   // before the calibration
    ESTIMATORS.forEach(function (e) {
      var v = (r.estimates || {})[e[0]];
      if (v == null) return;
      all++;
      if (kk != null && Math.abs(v - kk) <= tol) n++;
    });
    return { n: n, all: all };
  }

  function renderPa(box, r, others) {
    var c = r.curves || {};
    var ks = c.ks || r.ks || [];
    var applyBtn = h('button', { type: 'button', 'class': 'primary', 'data-needs-idle': '1',
      text: tx('Appliquer K ') + num(r.k_opt, 4),
      onclick: function () { applyK(r.k_opt); } });
    if (r.k_opt == null) applyBtn.disabled = true;
    var warnings = [];
    var kraw = r.k_measured != null ? r.k_measured : r.k_opt;
    var range = r.k_range || [ks[0], ks[ks.length - 1]];
    if (kraw != null && ks.length) {
      var edge = 0.5 * (r.kstep || 0.005);
      if (kraw <= range[0] + edge) warnings.push(tx('K au bord bas de la plage : relance avec un K de départ plus petit.'));
      if (kraw >= range[1] - edge) warnings.push(tx('K au bord haut de la plage : relance avec un K max plus haut.'));
    }
    if (r.k_spread != null && r.k_spread > 3 * (r.kstep || 0.005)) warnings.push(tx('Les estimateurs ne sont pas d\'accord : regarde les courbes avant de faire confiance au résultat.'));
    var ag = agreeing(r);
    var good = r.k_opt != null && !warnings.length && ag.n >= 3;
    var dc = detailCard(box, 'Pressure advance · ' + seriesName(r) + (r.tool != null && r.tool >= 0 ? ' · T' + r.tool : ''));
    var body = dc.body;
    body.appendChild(h('div', { 'class': 'detail-head' }, [
      h('div', {}, [
        h('div', { 'class': 'hero' }, [r.k_opt != null ? 'K ' + num(r.k_opt, 4) : tx('Pas de K fiable'),
          r.k_opt != null ? h('span', { 'class': 'chip ' + (good ? 'ok' : 'todo'),
            text: (good ? tx('fiable') : tx('à vérifier')) + ' · ' + ag.n + '/' + ag.all + tx(' méthodes d\'accord') }) : null]),
        h('div', { 'class': 'muted small', text: tx(r.k_opt_source || '') + (r.k_spread != null ? tx(' · écart ') + num(r.k_spread, 4) : '') }),
        r.exp_ci ? h('div', { 'class': 'muted small', text: tx('Intervalle à 90 % (réponse exponentielle) : ') + num(r.exp_ci[0], 4) + ' – ' + num(r.exp_ci[1], 4) }) : null,
        r.search ? h('div', { 'class': 'muted small', text: tx('Recherche : ') + r.search.measured + tx(' valeurs de K mesurées sur ') + r.search.grid +
          (r.search.fallback ? tx(' (pas de changement de signe : toute la plage)') : '') }) : null
      ]),
      h('div', { 'class': 'actions' }, [applyBtn, profileButton(r, 'K', r.k_opt), fileLink(r, 'html', tx('Rapport')), fileLink(r, 'csv', 'CSV'),
        h('button', { type: 'button', 'class': 'small', 'data-needs-idle': '1', text: tx('Réanalyser'), title: 'INDX_AUTO_PA_REANALYSE ID=' + r.id,
          onclick: function () { reanalyse(r.id); } }), delBtn(r)])
    ]));
    if (warnings.length) {
      var wl = h('ul', { 'class': 'notes' });
      warnings.forEach(function (w) { wl.appendChild(h('li', {}, [h('span', { 'class': 'warn', text: w })])); });
      body.appendChild(wl);
    }

    // median cycle with a K slider: the chart to look at
    if (c.cycles && c.cycle_t_ms && c.cycle_t_ms.length) {
      var best = 0;
      if (r.k_opt != null) ks.forEach(function (k, i) { if (Math.abs(k - r.k_opt) < Math.abs(ks[best] - r.k_opt)) best = i; });
      if (cycleIndex == null || cycleIndex >= ks.length) cycleIndex = best;
      var host = h('div', { style: 'margin-top:14px' });
      var range = h('input', { type: 'range', min: 0, max: ks.length - 1, step: 1, value: cycleIndex,
        'aria-label': tx('K affiché') });
      var kLabel = h('span', { style: 'min-width:7em;color:var(--text)' });
      var allBox = h('input', { type: 'checkbox' });
      body.appendChild(host);
      body.appendChild(h('div', { 'class': 'slider-row' }, [tx('K affiché'), range, kLabel,
        h('label', { 'class': 'check', style: 'margin:0' }, [allBox, tx('tous les K')])]));
      body.appendChild(h('p', { 'class': 'muted small', style: 'margin:4px 0 0', text:
        tx("K trop bas : la force monte et redescend lentement. K trop haut : pic au départ, creux à l'arrêt. Le bon K suit le créneau.") }));
      var ch = null;
      var drawCycle = function () {
        var i = +range.value;
        cycleIndex = i;
        kLabel.textContent = 'K = ' + num(ks[i], 4);
        var s = [];
        if (allBox.checked) ks.forEach(function (k, j) {
          if (c.cycles[j]) s.push({ name: null, x: c.cycle_t_ms, y: c.cycles[j], color: 'var(--s-faint)', width: 1, opacity: 0.6, noTip: true });
        });
        if (c.cycles[i]) s.push({ name: 'K ' + num(ks[i], 4), x: c.cycle_t_ms, y: c.cycles[i], color: COLORS[0] });
        if (c.cycles[best] && best !== i) s.push({ name: tx('K recommandé ') + num(ks[best], 4), x: c.cycle_t_ms, y: c.cycles[best], color: COLORS[1], dash: true });
        var opts = { title: tx('Cycle médian (force recalée sur le débit lent)'), xlabel: tx('temps depuis le passage au débit rapide (ms)'),
          ylabel: tx('force (g)'), yunit: ' g', xunit: ' ms', series: s, height: 280,
          vlines: [{ x: 0 }, { x: 1000 * (r.tfast || 0.25) }] };
        if (ch) ch.update(opts); else ch = new Chart(host, opts);
      };
      range.addEventListener('input', drawCycle);
      allBox.addEventListener('change', drawCycle);
      drawCycle();
      charts.push(ch);
    }

    // technical details
    var tech = techBox(dc.card);
    var t = h('table', {}, [h('tr', {}, [h('th', { text: tx('Estimateur') }), h('th', { text: 'K' }), h('th', { text: '' })])]);
    ESTIMATORS.forEach(function (e) {
      var v = (r.estimates || {})[e[0]];
      var b = v != null ? h('button', { type: 'button', 'class': 'small', 'data-needs-idle': '1', text: tx('appliquer'),
        onclick: function () { applyK(v); } }) : null;
      var ci = e[0] === 'exp' && r.exp_ci ? ' (' + num(r.exp_ci[0], 4) + ' – ' + num(r.exp_ci[1], 4) + ')' : '';
      t.appendChild(h('tr', {}, [h('td', { text: e[1] }), h('td', { text: num(v, 4) + ci }), h('td', {}, [b])]));
    });
    tech.appendChild(h('div', { 'class': 'table-wrap' }, [t]));
    tech.appendChild(h('p', { 'class': 'muted small', style: 'margin-top:10px', text:
      tx('Signal ') + num(r.force_delta_g, 0) + tx(' g entre lent et rapide, bruit ') + num(r.noise_g, 1) + ' g, ' +
      num(r.sample_rate_hz, 0) + tx(' Hz · débits ') + num(r.vfr_low, 1) + ' / ' + num(r.vfr, 1) + ' mm³/s · ' +
      (r.cycles || '–') + tx(' cycles par K · smooth_time ') + num(r.smooth_time, 3) + tx(' s · délai capteur ') +
      num(1000 * (r.sensor_delay || 0), 1) + ' ms' }));
    var nl = notesList(r);
    if (nl) tech.appendChild(nl);
    var grid = h('div', { 'class': 'grid2' });
    tech.appendChild(grid);
    var vl = r.k_opt != null ? [{ x: r.k_opt, label: 'K ' + num(r.k_opt, 4) }] : [];
    function cmpSeries(key, style) {
      var all = [r].concat(others);
      return all.map(function (x, i) {
        var cc = x.curves || {};
        return { name: all.length > 1 ? seriesName(x) : null, x: cc.ks || [], y: cc[key] || [], color: COLORS[i], style: style || 'both' };
      });
    }
    function kOpts(o) {
      o.xtip = function (v) { return v.toFixed(4); };
      return o;
    }
    chartCard(grid, kOpts({ title: tx('Coût composite bd_pressure (plus bas = mieux)'), xlabel: 'K', ylabel: tx('coût'), series: cmpSeries('bd_cost'), vlines: vl }));
    chartCard(grid, kOpts({ title: tx('Aire signée de descente (zéro = bon K)'), xlabel: 'K', ylabel: 'g·s', series: cmpSeries('fall_area'), vlines: vl, hline: 0 }));
    var kest = cmpSeries('k_estimate');
    kest.push({ name: tx('K réglé'), x: ks, y: ks, color: 'var(--s-faint)', style: 'line', dash: true, noTip: true });
    chartCard(grid, kOpts({ title: tx('Estimation par segment (croise K réglé au bon K)'), xlabel: tx('K réglé'), ylabel: tx('K estimé'), series: kest, vlines: vl,
      yfmt: function (v) { return v.toFixed(3); } }));
    chartCard(grid, kOpts({ title: tx('Aire intégrale U1 (zéro = bon K)'), xlabel: 'K', ylabel: 'g·s', series: cmpSeries('integral_area'), vlines: vl, hline: 0 }));
    chartCard(grid, kOpts({ title: tx('Déphasage force / commande (zéro = bon K)'), xlabel: 'K', ylabel: 'ms', yunit: ' ms', series: cmpSeries('phase_lag_ms'), vlines: vl, hline: 0 }));
    if ((c.exp_k || []).some(function (v) { return v != null; })) {
      chartCard(grid, kOpts({ title: tx('Réponse exponentielle (constante de temps par K réglé)'), xlabel: tx('K réglé'), ylabel: tx('K estimé'),
        series: cmpSeries('exp_k'), vlines: vl, hline: r.estimates && r.estimates.exp,
        yfmt: function (v) { return v.toFixed(3); } }));
    }
    if (ks.length) {
      var tb = h('table', {}, [h('tr', {}, ['K', 'cycles ok', tx('coût'), tx('aire desc.'), tx('K estimé'), tx('aire U1'), tx('déphasage ms')].map(function (x) { return h('th', { text: x }); }))]);
      ks.forEach(function (k, i) {
        tb.appendChild(h('tr', { 'class': (r.k_opt != null && Math.abs(k - r.k_opt) < 0.5 * (r.kstep || 0.005)) ? 'best' : null }, [
          h('td', { text: num(k, 4) }),
          h('td', { text: (c.segments_ok || [])[i] + '/' + (c.segments_total || [])[i] }),
          h('td', { text: num((c.bd_cost || [])[i], 3) }), h('td', { text: num((c.fall_area || [])[i], 2) }),
          h('td', { text: num((c.k_estimate || [])[i], 4) }), h('td', { text: num((c.integral_area || [])[i], 2) }),
          h('td', { text: num((c.phase_lag_ms || [])[i], 1) })]));
      });
      grid.appendChild(h('div', { 'class': 'card', style: 'grid-column: 1 / -1' }, [h('div', { 'class': 'chart-title', text: tx('Par valeur de K') }), h('div', { 'class': 'table-wrap' }, [tb])]));
    }
    updateIdleButtons();
  }

  // the analysis again, on the saved capture (new estimators, calibration)
  function reanalyse(id) {
    ask(tx('Réanalyser cette mesure ?'), [tx('L\'analyse est refaite sur la capture enregistrée, sans rien extruder : estimateurs actuels et recalage s\'il est activé. Le K du profil ne change pas.')],
      tx('Réanalyser')).then(function (ok) {
      if (!ok) return;
      mr.gcode('INDX_AUTO_PA_REANALYSE ID=' + id).then(function () {
        toast(tx('Mesure réanalysée'));
        return loadResults();
      }).catch(function (e) { toast(e.message, true); });
    });
  }

  function applyK(k) {
    if (k == null) return;
    ask(tx('Appliquer K = ') + num(k, 4) + tx(' ?'), ['SET_PRESSURE_ADVANCE ADVANCE=' + num(k, 4) + tx('. Avec l\'INDX Suite, il sert aux prochaines impressions, jusqu\'à ce que le slicer en envoie un autre : mets-le aussi dans le profil filament.')],
      tx('Appliquer')).then(function (ok) {
      if (!ok) return;
      mr.gcode('INDX_AUTO_PA_APPLY K=' + num(k, 4)).then(function () {
        toast('K ' + num(k, 4) + tx(' appliqué'));
      }).catch(function (e) { toast(e.message, true); });
    });
  }

  // a message at the bottom of the page, with an optional action
  function toast(text, err, action) {
    var old = document.querySelector('.toast');
    if (old) old.remove();
    var t = h('div', { 'class': 'toast' + (err ? ' err' : ''), role: 'status' }, [h('span', { text: text }),
      action ? h('button', { type: 'button', 'class': 'small text', text: action.label, onclick: function () { t.remove(); action.fn(); } }) : null]);
    document.body.appendChild(t);
    setTimeout(function () { t.remove(); }, action ? 9000 : 4000);
  }

  // ------------------------------------------------------ retraction detail
  function renderRetract(box, r, others) {
    var cyc = r.cycles || [];
    var hero = r.recommended != null
      ? h('div', { 'class': 'hero' }, [(r.above_range ? '> ' : '') + num(r.recommended, 2), h('span', { 'class': 'unit', text: tx('mm conseillés') })])
      : h('div', { 'class': 'hero' }, [tx('Pas de résultat')]);
    var name = cleanName(r.profile || r.filament);
    var put = name && r.recommended != null && !r.above_range ? h('button', { type: 'button', 'class': 'small', 'data-needs-idle': '1',
      text: tx('Mettre dans le profil ') + name, onclick: function () {
        ask(tx('Mettre ') + num(r.recommended, 2) + ' mm' + tx(' dans le profil ') + name + tx(' ?'),
          [tx('Remplace la valeur du profil par celle de cette mesure.')], tx('Enregistrer')).then(function (ok) {
          if (!ok) return;
          mr.gcode('INDX_AUTO_PA_PROFILE NAME=' + name + ' RETRACT=' + num(r.recommended, 2) +
            (r.speed ? ' RETRACT_SPEED=' + Math.round(r.speed) : '')).then(function () { toast(tx('Profil ') + name + tx(' enregistré')); })
            .catch(function (e) { toast(e.message, true); });
        });
      } }) : null;
    var dc = detailCard(box, tx('Rétraction · ') + seriesName(r) + (r.tool != null && r.tool >= 0 ? ' · T' + r.tool : ''));
    var body = dc.body;
    body.appendChild(h('div', { 'class': 'detail-head' }, [
      h('div', {}, [hero,
        h('div', { 'class': 'muted small', text: tx('extrusion à ') + num(r.flow, 1) + tx(' mm³/s, rétraction à ') + Math.round(r.speed || 0) +
          tx(' mm/s, pression restante sous ') + Math.round(r.threshold || 5) + tx(' % de la pression d\'extrusion') })
      ]),
      h('div', { 'class': 'actions' }, [put, fileLink(r, 'csv', 'CSV'), delBtn(r)])
    ]));
    body.appendChild(h('p', { 'class': 'muted small', style: 'margin-top:8px', text: tx('Mesuré dans l\'air : un point de départ, à vérifier avec le test de rétraction d\'Orca (fils entre les tours).') }));
    var all = [r].concat(others);
    var vl = r.recommended != null ? [{ x: r.recommended, label: tx('conseillé') }] : [];
    var main = h('div');
    body.appendChild(main);
    charts.push(new Chart(main, { title: tx('Pression restante selon la rétraction'), xlabel: tx('rétraction (mm)'), ylabel: '%', yunit: ' %', xunit: ' mm',
      series: all.map(function (x, i) {
        var c = x.cycles || [];
        return { name: all.length > 1 ? seriesName(x) : tx('juste après l\'arrêt'), x: c.map(function (k) { return k.length; }),
          y: c.map(function (k) { return k.residual_pct; }), color: COLORS[i], style: 'both' };
      }).concat(all.length > 1 ? [] : [{ name: tx('fin de la pause'), x: cyc.map(function (k) { return k.length; }),
        y: cyc.map(function (k) { return k.residual_late_pct; }), color: COLORS[1], style: 'both', dash: true }]),
      vlines: vl, hline: r.threshold || 5 }));
    var tech = techBox(dc.card);
    var nl = notesList(r);
    if (nl) tech.appendChild(nl);
    var grid = h('div', { 'class': 'grid2' });
    tech.appendChild(grid);
    chartCard(grid, { title: tx('Reprise après la rétraction'), xlabel: tx('rétraction (mm)'), ylabel: 'ms', yunit: ' ms', xunit: ' mm',
      series: all.map(function (x, i) {
        var c = x.cycles || [];
        return { name: all.length > 1 ? seriesName(x) : null, x: c.map(function (k) { return k.length; }),
          y: c.map(function (k) { return k.rise_ms; }), color: COLORS[i], style: 'both' };
      }), vlines: vl });
    var tb = h('table', {}, [h('tr', {}, [tx('rétraction mm'), tx('pression juste après %'), tx('fin de la pause %'), tx('reprise ms')].map(function (x) { return h('th', { text: x }); }))]);
    cyc.forEach(function (k) {
      tb.appendChild(h('tr', { 'class': (r.recommended != null && Math.abs(k.length - r.recommended) < 1e-6) ? 'best' : null }, [
        h('td', { text: num(k.length, 2) }), h('td', { text: num(k.residual_pct, 0) }),
        h('td', { text: num(k.residual_late_pct, 0) }), h('td', { text: num(k.rise_ms, 0) })]));
    });
    grid.appendChild(h('div', { 'class': 'card' }, [h('div', { 'class': 'chart-title', text: tx('Par longueur') }), h('div', { 'class': 'table-wrap' }, [tb])]));
    updateIdleButtons();
  }

  // ------------------------------------------------------------ flow detail
  function renderFlow(box, r, others) {
    var c = r.curves || {};
    var hero = r.above_range
      ? h('div', { 'class': 'hero' }, ['> ' + num(r.max_flow, 1), h('span', { 'class': 'unit', text: 'mm³/s' })])
      : h('div', { 'class': 'hero' }, [num(r.max_flow, 1), h('span', { 'class': 'unit', text: tx('mm³/s conseillés') })]);
    var dc = detailCard(box, tx('Débit max · ') + seriesName(r) + (r.tool != null && r.tool >= 0 ? ' · T' + r.tool : '') + (r.fan_pct ? tx(' · ventilateur ') + Math.round(r.fan_pct) + ' %' : ''));
    var body = dc.body;
    body.appendChild(h('div', { 'class': 'detail-head' }, [
      h('div', {}, [hero,
        h('div', { 'class': 'muted small', text: r.above_range
          ? tx('Aucune limite atteinte : la hotend suit encore au dernier palier. Relance avec un débit maxi plus haut.')
          : (r.limit_flow != null ? tx('limite ') + num(r.limit_flow, 1) + ' mm³/s (' + tx(r.limit_source || '') + tx(') moins ') + Math.round(100 * (r.derate || 0)) + tx(' % de marge') : '') }),
        r.external != null && !r.above_range ? h('div', { 'class': 'muted small', text: tx('Parois extérieures : ') + num(r.external, 1) +
          tx(' mm³/s (premiers signes à ') + num(r.early_flow, 1) + ' mm³/s)' }) : null
      ]),
      h('div', { 'class': 'actions' }, [profileButton(r, 'MAX_FLOW', r.above_range ? null : r.max_flow), fileLink(r, 'html', tx('Rapport')), fileLink(r, 'csv', 'CSV'), delBtn(r)])
    ]));
    body.appendChild(h('p', { 'class': 'muted small', style: 'margin-top:8px', text: tx('À mettre en débit volumique max dans le profil filament du slicer. C\'est une limite de fusion mesurée dans l\'air : la qualité d\'impression peut demander moins.') }));
    var vl = [];
    if (r.limit_flow != null) vl.push({ x: r.limit_flow, label: tx('limite') });
    if (r.max_flow != null && !r.above_range) vl.push({ x: r.max_flow, label: tx('conseillé') });
    var all = [r].concat(others);
    var fs = [];
    all.forEach(function (x, i) {
      var cc = x.curves || {};
      fs.push({ name: all.length > 1 ? seriesName(x) : tx('force moyenne'), x: cc.flow || [], y: cc.force_mean || [], color: COLORS[i], style: 'dots' });
    });
    if (c.fit) fs.push({ name: tx('courbe des bas débits'), x: c.flow, y: c.fit, color: 'var(--s-faint)', style: 'line', dash: true });
    var main = h('div');
    body.appendChild(main);
    charts.push(new Chart(main, { title: tx('Force de poussée selon le débit'), xlabel: tx('débit (mm³/s)'), ylabel: tx('force (g)'), yunit: ' g',
      series: fs, vlines: vl, height: 290 }));

    var tech = techBox(dc.card);
    var t = h('table', {}, [h('tr', {}, [h('th', { text: tx('Signe de limite') }), h('th', { text: tx('débit') })])]);
    MARKERS.forEach(function (m) {
      var v = (r.markers || {})[m[0]];
      t.appendChild(h('tr', { 'class': (v != null && v === r.limit_flow) ? 'best' : null }, [h('td', { text: m[1] }), h('td', { text: v != null ? num(v, 1) + ' mm³/s' : '–' })]));
    });
    tech.appendChild(h('div', { 'class': 'table-wrap' }, [t]));
    var nl = notesList(r);
    if (nl) tech.appendChild(nl);
    var grid = h('div', { 'class': 'grid2' });
    tech.appendChild(grid);
    var hasHeater = (c.temp_mean || []).some(function (v) { return v != null; });
    chartCard(grid, { title: tx('Instabilité de la force (écart-type par palier)'), xlabel: tx('débit (mm³/s)'), ylabel: 'g', yunit: ' g',
      series: all.map(function (x, i) { return { name: all.length > 1 ? seriesName(x) : null, x: (x.curves || {}).flow || [], y: (x.curves || {}).force_std || [], color: COLORS[i], style: 'both' }; }),
      vlines: vl, yzero: true });
    if (hasHeater) {
      chartCard(grid, { title: tx('Température de buse pendant chaque palier'), xlabel: tx('débit (mm³/s)'), ylabel: '°C', yunit: ' °C',
        series: all.map(function (x, i) { return { name: all.length > 1 ? seriesName(x) : null, x: (x.curves || {}).flow || [], y: (x.curves || {}).temp_mean || [], color: COLORS[i], style: 'both' }; }),
        vlines: vl, hline: r.temp });
      chartCard(grid, { title: tx('Puissance de chauffe'), xlabel: tx('débit (mm³/s)'), ylabel: '%', yunit: ' %',
        series: all.map(function (x, i) { var cc = x.curves || {}; return { name: all.length > 1 ? seriesName(x) : null, x: cc.flow || [], y: (cc.power_mean || []).map(function (v) { return v == null ? null : 100 * v; }), color: COLORS[i], style: 'both' }; }),
        vlines: vl, hline: 100 });
    }
    if ((c.model_gap || []).some(function (v) { return v != null; })) {
      chartCard(grid, { title: tx('Écart au modèle de chauffe de Kalico (maxi par palier)'), xlabel: tx('débit (mm³/s)'), ylabel: '°C', yunit: ' °C',
        series: all.map(function (x, i) { var cc = x.curves || {}; return { name: all.length > 1 ? seriesName(x) : null, x: cc.flow || [], y: cc.model_gap || [], color: COLORS[i], style: 'both' }; }),
        vlines: vl, hline: r.model_limit ? r.model_limit - 10 : null, yzero: true });
    }
    if (c.capture_t) {
      var cap = h('div', { style: 'grid-column: 1 / -1' });
      grid.appendChild(cap);
      chartCard(cap, { title: tx('Capture complète (force recalée)'), xlabel: tx('temps (s)'), ylabel: tx('force (g)'), yunit: ' g', xunit: ' s',
        series: [{ name: null, x: c.capture_t, y: c.capture_force, color: COLORS[0], width: 1.2 }] });
    }
    var tb = h('table', {}, [h('tr', {}, [tx('débit mm³/s'), tx('filament mm/s'), tx('force g'), tx('écart-type g'), tx('courbe g'), '°C', tx('chauffe %'), tx('écart modèle °C')].map(function (x) { return h('th', { text: x }); }))]);
    (c.flow || []).forEach(function (q, i) {
      tb.appendChild(h('tr', { 'class': (r.limit_flow != null && Math.abs(q - r.limit_flow) < 1e-6) ? 'best' : null }, [
        h('td', { text: num(q, 1) }), h('td', { text: num((c.feed || [])[i], 2) }), h('td', { text: num((c.force_mean || [])[i], 0) }),
        h('td', { text: num((c.force_std || [])[i], 1) }), h('td', { text: num((c.fit || [])[i], 0) }),
        h('td', { text: num((c.temp_mean || [])[i], 1) }),
        h('td', { text: (c.power_mean || [])[i] != null ? num(100 * c.power_mean[i], 0) : '–' }),
        h('td', { text: (c.model_gap || [])[i] != null ? num(c.model_gap[i], 0) : '–' })]));
    });
    grid.appendChild(h('div', { 'class': 'card', style: 'grid-column: 1 / -1' }, [h('div', { 'class': 'chart-title', text: tx('Par palier') }), h('div', { 'class': 'table-wrap' }, [tb])]));
    updateIdleButtons();
  }

  // ----------------------------------------------- temperature series detail
  // the proposals with the same temperature together (= report.group_proposals)
  function groupProposals(props) {
    var out = [];
    (props || []).forEach(function (p) {
      var g = p.temp != null ? out.filter(function (x) { return x.temp != null && Math.abs(x.temp - p.temp) < 0.5; })[0] : null;
      if (g) { g.keys.push(p.key); g.whys.push(p.why); }
      else out.push(Object.assign({}, p, { keys: [p.key], whys: [p.why] }));
    });
    return out;
  }
  function useTemp(r, t) {
    var name = cleanName(r.profile);
    ask(tx('Mettre ') + Math.round(t) + tx(' °C dans le profil ') + name + tx(' ?'),
      [tx('La température du profil et le débit max mesuré à cette température sont remplacés. Le K se mesure ensuite à cette température.')], tx('Enregistrer'))
      .then(function (ok) {
        if (!ok) return;
        mr.gcode('INDX_FLOW_TEMPS_USE ID=' + r.id + ' TEMP=' + Math.round(t))
          .then(function () { toast(tx('Profil ') + name + ' : ' + Math.round(t) + ' °C'); delete cache[r._file]; loadResults(); })
          .catch(function (e) { toast(e.message, true); });
      });
  }
  function renderTemps(box, r) {
    var rows = r.rows || [];
    var ok = rows.filter(function (x) { return !x.error && x.levels; });
    var name = cleanName(r.profile);
    var prof = name ? profiles()[name] : null;
    var inProfile = prof && prof.temp != null ? prof.temp : r.applied;
    var dc = detailCard(box, tx('Températures · ') + (r.filament || tx('sans nom')) + ' · ' + dateOf(r) + (r.tool != null && r.tool >= 0 ? ' · T' + r.tool : ''));
    var body = dc.body;
    body.appendChild(h('div', { 'class': 'detail-head' }, [
      h('div', {}, [h('div', { 'class': 'muted small', text: rows.map(function (x) { return Math.round(x.temp); }).join(', ') + ' °C' +
        (r.target ? tx(' · débit visé ') + num(r.target, 1) + ' mm³/s' : '') })]),
      h('div', { 'class': 'actions' }, [fileLink(r, 'html', tx('Rapport')), fileLink(r, 'csv', 'CSV'), delBtn(r)])
    ]));
    var grid = h('div', { 'class': 'proposals' });
    groupProposals(r.proposals).forEach(function (p) {
      var on = p.temp != null && inProfile != null && Math.abs(p.temp - inProfile) < 0.5;
      var btn = null;
      if (p.temp != null && name && !on) {
        btn = h('button', { type: 'button', 'class': 'small', 'data-needs-idle': '1', text: tx('Mettre dans le profil'),
          onclick: function () { useTemp(r, p.temp); } });
      }
      grid.appendChild(h('div', { 'class': 'proposal' + (on ? ' on' : '') }, [
        h('div', { 'class': 'p-title', text: p.keys.map(function (k) { return PROPOSALS[k] || k; }).join(' · ') }),
        p.temp != null ? h('div', { 'class': 'p-temp', text: Math.round(p.temp) + ' °C' }) : null,
        p.temp != null ? h('div', { 'class': 'small', text: (p.above_range ? '> ' : '') + num(p.max_flow, 1) + tx(' mm³/s, parois extérieures ') +
          (p.external != null ? num(p.external, 1) : '–') + ' mm³/s' }) : null,
        h('div', { 'class': 'muted small', text: p.whys.map(function (w) { return tx(w); }).join(' ; ') }),
        on ? h('span', { 'class': 'chip ok', text: tx('dans le profil') }) : null,
        btn ? h('div', { 'class': 'actions' }, [btn]) : null
      ]));
    });
    body.appendChild(grid);
    body.appendChild(h('p', { 'class': 'muted small', style: 'margin-top:8px', text: tx('Le test ne voit que la fusion. Plus froid : détails plus nets, moins de coulures et de fils. Plus chaud : meilleure adhésion entre couches (important pour l\'ABS et l\'ASA), que ce test ne mesure pas.') }));

    function used(x, key, scale) {
      var lv = x.levels, xs = [], ys = [];
      (lv.flow || []).forEach(function (q, i) {
        var v = (lv[key] || [])[i];
        if ((lv.used || [])[i] !== false && v != null) { xs.push(q); ys.push(scale ? v * scale : v); }
      });
      return { x: xs, y: ys };
    }
    function ser(key, scale) {
      return ok.map(function (x, i) { var u = used(x, key, scale); return { name: Math.round(x.temp) + ' °C', x: u.x, y: u.y, color: COLORS[i % COLORS.length], style: 'both' }; });
    }
    var main = h('div');
    body.appendChild(main);
    charts.push(new Chart(main, { title: tx('Force de poussée selon le débit'), xlabel: tx('débit (mm³/s)'), ylabel: tx('force (g)'), yunit: ' g',
      series: ser('force_mean'), height: 290 }));
    var cut = ok.filter(function (x) { return x.cut_flow != null; });
    body.appendChild(h('p', { 'class': 'muted small', text: tx('Plus la courbe est basse, plus le plastique coule facilement. Elle décroche vers le haut quand la hotend ne fond plus assez vite.') +
      (cut.length ? tx(' Les paliers à partir d\'une coupure de chauffe sont retirés.') : '') }));

    var t = h('table', {}, [h('tr', {}, ['°C', tx('conseillé'), tx('limite'), tx('signe'), tx('parois ext.'), tx('arrêt'), ''].map(function (x) { return h('th', { text: x }); }))]);
    rows.forEach(function (x) {
      if (x.error) {
        t.appendChild(h('tr', {}, [h('td', { text: Math.round(x.temp) }), h('td', { colspan: '6' }, [h('span', { 'class': 'warn', text: tx('non mesuré : ') + x.error })])]));
        return;
      }
      var have = x.result && results.some(function (y) { return y.id === x.result; });
      t.appendChild(h('tr', { 'class': inProfile != null && Math.abs(x.temp - inProfile) < 0.5 ? 'best' : null }, [
        h('td', { text: Math.round(x.temp) }),
        h('td', { text: x.max_flow != null ? (x.above_range ? '> ' : '') + num(x.max_flow, 1) : '–' }),
        h('td', { text: x.limit != null ? num(x.limit, 1) : '–' }),
        h('td', { text: tx(x.source || '') }),
        h('td', { text: x.external != null ? num(x.external, 1) : '–' }),
        h('td', {}, [x.cut_flow != null ? h('span', { 'class': 'warn', text: tx('coupure à ') + num(x.cut_flow, 1) }) : null]),
        h('td', {}, [have ? h('button', { type: 'button', 'class': 'small text', text: tx('voir'), onclick: function () { showResult(x.result); } }) : null,
          name && x.max_flow != null && !(inProfile != null && Math.abs(x.temp - inProfile) < 0.5)
            ? h('button', { type: 'button', 'class': 'small text', 'data-needs-idle': '1', text: tx('prendre'), title: tx('Mettre dans le profil'), onclick: function () { useTemp(r, x.temp); } }) : null])]));
    });
    body.appendChild(h('div', { 'class': 'table-wrap', style: 'margin-top:8px' }, [t]));

    var tech = techBox(dc.card);
    var g2 = h('div', { 'class': 'grid2' });
    tech.appendChild(g2);
    var temps = ok.map(function (x) { return x.temp; });
    chartCard(g2, { title: tx('Débit conseillé selon la température'), xlabel: '°C', ylabel: 'mm³/s', yunit: ' mm³/s', xunit: ' °C',
      series: [{ name: tx('débit max conseillé'), x: temps, y: ok.map(function (x) { return x.max_flow; }), color: COLORS[0], style: 'both' },
        { name: tx('parois extérieures'), x: temps, y: ok.map(function (x) { return x.external; }), color: COLORS[1], style: 'both' }]
        .concat(cut.length ? [{ name: tx('coupure de chauffe'), x: cut.map(function (x) { return x.temp; }), y: cut.map(function (x) { return x.cut_flow; }), color: COLORS[2], style: 'dots' }] : []) });
    chartCard(g2, { title: tx('Instabilité de la force (écart-type par palier)'), xlabel: tx('débit (mm³/s)'), ylabel: 'g', yunit: ' g', series: ser('force_std'), yzero: true });
    if (ok.some(function (x) { return (x.levels.power_mean || []).some(function (v) { return v != null; }); })) {
      chartCard(g2, { title: tx('Puissance de chauffe'), xlabel: tx('débit (mm³/s)'), ylabel: '%', yunit: ' %', series: ser('power_mean', 100), hline: 100 });
      chartCard(g2, { title: tx('Écart de la buse à sa consigne'), xlabel: tx('débit (mm³/s)'), ylabel: '°C', yunit: ' °C',
        series: ok.map(function (x, i) { var u = used(x, 'temp_mean'); return { name: Math.round(x.temp) + ' °C', x: u.x, y: u.y.map(function (v) { return v - x.temp; }), color: COLORS[i % COLORS.length], style: 'both' }; }),
        hline: 0 });
    }
    if (ok.some(function (x) { return (x.levels.model_gap || []).some(function (v) { return v != null; }); })) {
      chartCard(g2, { title: tx('Écart au modèle de chauffe de Kalico (maxi par palier)'), xlabel: tx('débit (mm³/s)'), ylabel: '°C', yunit: ' °C',
        series: ser('model_gap'), yzero: true });
    }
    rows.forEach(function (x) {
      if (!(x.notes || []).length) return;
      var ul = h('ul', { 'class': 'notes' });
      x.notes.forEach(function (n) { ul.appendChild(h('li', { text: tx(n) })); });
      tech.appendChild(h('div', { 'class': 'sub-block' }, [h('div', { 'class': 'sub-title', text: tx('Notes à ') + Math.round(x.temp) + ' °C' }), ul]));
    });
    updateIdleButtons();
  }

  // -------------------------------------------------------------- profiles
  function profiles() { return (st.indx_auto_pa && st.indx_auto_pa.profiles) || {}; }
  function loaded() { return (st.indx_auto_pa && st.indx_auto_pa.loaded) || {}; }
  function presets() { return (st.indx_auto_pa && st.indx_auto_pa.presets) || {}; }
  function cleanName(v) {
    var n = String(v || '').trim().replace(/\s+/g, '_').toUpperCase();
    return /^[A-Z0-9_+.\-]{1,40}$/.test(n) ? n : null;
  }
  function dateShort(c) {
    var m = String(c || '').match(/^(\d{4})-(\d\d)-(\d\d)/);
    return m ? m[3] + '/' + m[2] + '/' + m[1].slice(2) : '';
  }

  // the temperature a measurement of this filament heats to when TEMP= is empty
  function autoTemp(name) {
    var p = name ? profiles()[name] : null;
    var mat = (p && p.material) || name;
    var l = loaded();
    if (p && p.temp) return [p.temp, tx('profil')];
    if (l.temp && l.material && l.material === mat) return [l.temp, tx('chargé dans T') + l.tool];
    if (mat && presets()[mat]) return [presets()[mat], tx('préréglage INDX')];
    return null;
  }

  function filHint(form) {
    var raw = val(form, 'FILAMENT');
    var name = raw ? cleanName(raw) : (loaded().material || null);
    var l = loaded();
    var hint = '';
    if (raw && !name) hint = tx('Nom invalide : un mot, lettres, chiffres, _ - + .');
    else if (!raw && name) hint = tx('Sans filament indiqué : celui chargé dans T') + l.tool + ', ' + name + '.';
    else if (!raw) hint = tx("Indique le filament : l'INDX ne connaît pas de filament chargé.");
    var p = name ? profiles()[name] : null;
    if (name && p) {
      var bits = [];
      if (p.pa && p.pa.k != null) bits.push('K ' + num(p.pa.k, 4));
      if (p.flow && p.flow.max_flow != null) bits.push(tx('débit max ') + num(p.flow.max_flow, 1) + ' mm³/s');
      hint += (hint ? ' ' : '') + tx('Profil ') + name + (bits.length ? tx(' : ') + bits.join(', ') : '') + '.';
    } else if (name) {
      hint += (hint ? ' ' : '') + tx('Pas encore de profil ') + name + tx(' : la mesure le crée.');
    }
    if (!fe(form, 'TEMP')) return hint;
    var t = autoTemp(name);
    var temp = fe(form, 'TEMP');
    temp.placeholder = t ? String(Math.round(t[0])) : '';
    var tgt = st.extruder && st.extruder.target;
    if (val(form, 'TEMP')) {
      // given: nothing to add
    } else if (tgt > 0) {
      temp.placeholder = String(Math.round(tgt));
      hint += tx(' Température : celle de la buse, ') + Math.round(tgt) + ' °C.';
    } else {
      hint += t ? tx(' Température : ') + Math.round(t[0]) + ' °C (' + t[1] + ').'
                : tx(' Indique la température.');
    }
    return hint;
  }
  var profilesKey = null;
  function refreshProfiles() {
    var key = JSON.stringify([profiles(), loaded(), presets()]);
    if (key === profilesKey) return;
    profilesKey = key;
    var names = {};
    Object.keys(profiles()).forEach(function (n) { names[n] = tx('profil'); });
    Object.keys(presets()).forEach(function (n) { if (!names[n]) names[n] = tx('préréglage INDX'); });
    var dl = $('fil-list');
    dl.innerHTML = '';
    Object.keys(names).sort().forEach(function (n) { dl.appendChild(h('option', { value: n, label: names[n] })); });
    var n = Object.keys(profiles()).length;
    $('prof-count').textContent = n ? String(n) : '';
    fillCheckProfiles();
    if (calData && page === 'printer') renderCalib();
  }

  function field(label, name, value, attrs) {
    var input = h('input', Object.assign({ name: name, value: value == null ? '' : value }, attrs || {}));
    return h('label', {}, [label, input]);
  }

  function editProfile(name, onSaved, prefill) {
    var p = name ? profiles()[name] : null;
    prefill = prefill || {};
    var picked = null;                         // a filament picked in the database
    var form = h('div', { 'class': 'fields', style: 'grid-template-columns:1fr 1fr' }, [
      name ? null : field(tx('Nom'), 'NAME', prefill.NAME || '', { maxlength: 40, list: 'fil-list', required: 'required' }),
      field(tx('Matériau INDX'), 'MATERIAL', p ? p.material : (prefill.MATERIAL || ''), { maxlength: 40, list: 'fil-list' }),
      field(tx('Température (°C)'), 'TEMP', p && p.temp ? p.temp : '', { type: 'number', min: 150, max: 350, step: 1 }),
      field(tx('Buse (mm)'), 'NOZZLE', p ? (p.nozzle || '') : (loaded().nozzle || 0.4), { type: 'number', min: 0.1, max: 2, step: 0.05 }),
      field('K', 'K', p && p.pa ? p.pa.k : '', { type: 'number', min: 0, max: 2, step: 0.0005 }),
      field(tx('Débit max (mm³/s)'), 'MAX_FLOW', p && p.flow ? p.flow.max_flow : '', { type: 'number', min: 0, max: 200, step: 0.1 }),
      field(tx('Flow ratio (test d\'Orca)'), 'FLOW_RATIO', p && p.flow_ratio ? p.flow_ratio.value : '', { type: 'number', min: 0.5, max: 1.5, step: 0.001 }),
      field('Note', 'NOTE', p ? p.note : '', { maxlength: 60 })
    ]);
    function input(n) { return form.querySelector('[name=' + n + ']'); }

    // brand: search the Open Filament Database
    var q = h('input', { name: 'BRAND_Q', type: 'search', placeholder: tx('ex. sunlu pla+, amazon basics petg'), autocomplete: 'off' });
    var list = h('div', { 'class': 'brand-results', role: 'listbox' });
    var info = h('p', { 'class': 'small muted brand-pick', text: p && p.brand ? brandSummary(p.brand) : tx('Aucune marque : le profil Orca hérite du profil générique du matériau.') });
    var drop = p && p.brand ? h('label', { 'class': 'check small' }, [h('input', { type: 'checkbox', name: 'BRAND_CLEAR' }), tx(' Retirer la marque de ce profil')]) : null;
    var timer = null;
    q.addEventListener('keydown', function (ev) { if (ev.key === 'Enter') ev.preventDefault(); });
    q.addEventListener('input', function () {
      clearTimeout(timer);
      timer = setTimeout(function () {
        list.innerHTML = '';
        if (q.value.trim().length < 2) return;
        list.appendChild(h('div', { 'class': 'muted small', text: tx('Recherche…') }));
        ofdIndex().then(function (idx) {
          var hits = ofdSearch(idx, q.value);
          list.innerHTML = '';
          if (!hits.length) list.appendChild(h('div', { 'class': 'muted small', text: tx('Rien dans la base pour « ') + q.value + tx(' ».') }));
          hits.forEach(function (e) {
            list.appendChild(h('button', { type: 'button', 'class': 'brand-hit', role: 'option', onclick: function () { pick(e); } },
              [h('b', { text: e.brand }), ' ' + e.filament + ' ', h('span', { 'class': 'muted', text: e.material })]));
          });
        }).catch(function (err) {
          list.innerHTML = '';
          list.appendChild(h('div', { 'class': 'small warn', text: tx('Open Filament Database injoignable depuis ce navigateur (') + err.message + ').' }));
        });
      }, 250);
    });
    function pick(e) {
      list.innerHTML = '';
      info.textContent = tx('Lecture de ') + e.brand + ' ' + e.filament + '…';
      Promise.all([ofdPreset(e.path).catch(function () { return null; }),
                   ofdFilament(e.path).catch(function () { return null; }), orcaLibrary()])
        .then(function (got) {
          picked = brandFromOfd(e, got[0], got[1], got[2]);
          q.value = e.brand + ' ' + e.filament;
          info.textContent = brandSummary(picked);
          var mat = cleanName(picked.material);
          if (mat && !String(input('MATERIAL').value || '').trim()) input('MATERIAL').value = mat;
          if (mat && p && p.material !== mat) input('MATERIAL').value = mat;
          if (!name && !String(input('NAME').value || '').trim()) input('NAME').value = cleanName(e.brand + '_' + e.filament) || '';
          if (picked.temp && !String(input('TEMP').value || '').trim()) input('TEMP').value = picked.temp;
          if (drop) drop.querySelector('input').checked = false;
        });
    }
    var brandBox = h('div', { 'class': 'brand-box' }, [
      h('label', {}, [tx('Marque et filament (Open Filament Database)'), q]), list, info, drop]);
    var hint = h('p', { 'class': 'muted small', text: tx('Un K ou un débit max changé ici est noté « saisi à la main ». Vider un champ ne l\'efface pas : utilise Supprimer. La marque donne la plage de température du fabricant et le profil parent pour Orca ; tes mesures restent prioritaires.') });
    ask(name ? tx('Profil ') + name : tx('Nouveau profil'), [brandBox, form, hint], tx('Enregistrer')).then(function (ok) {
      if (!ok) return;
      function v(n) { var e = input(n) || brandBox.querySelector('[name=' + n + ']'); return e ? String(e.value || '').trim() : ''; }
      var nm = name || cleanName(v('NAME'));
      if (!nm) { toast(tx('Nom de profil invalide : un mot, lettres, chiffres, _ - + .'), true); return; }
      var parts = ['INDX_AUTO_PA_PROFILE', 'NAME=' + nm];
      var mat = cleanName(v('MATERIAL'));
      if (mat && (!p || mat !== p.material)) parts.push('MATERIAL=' + mat);
      [['TEMP', p && p.temp], ['NOZZLE', p && p.nozzle], ['K', p && p.pa && p.pa.k], ['MAX_FLOW', p && p.flow && p.flow.max_flow], ['FLOW_RATIO', p && p.flow_ratio && p.flow_ratio.value]].forEach(function (x) {
        var s_ = v(x[0]);
        if (s_ !== '' && isFinite(parseFloat(s_)) && parseFloat(s_) !== x[1]) parts.push(x[0] + '=' + parseFloat(s_));
      });
      var note = v('NOTE').replace(/["\;#]/g, '');
      if (note !== ((p && p.note) || '') ) parts.push('NOTE="' + note + '"');
      if (drop && drop.querySelector('input').checked) parts.push('CLEAR=BRAND');
      else if (picked) parts = parts.concat(brandParams(picked));
      mr.gcode(parts.join(' ')).then(function () {
        toast(tx('Profil ') + nm + tx(' enregistré'));
        if (onSaved) onSaved(nm);
      }).catch(function (e) { toast(e.message, true); });
    });
  }

  // INDX_AUTO_PA_PROFILE parameters for a brand (quotes, # and ; removed:
  // G-code would cut the line there)
  function brandParams(b) {
    function txt(v) { return '"' + String(v == null ? '' : v).replace(/["#;*]/g, '').slice(0, 80) + '"'; }
    var out = ['BRAND=' + txt(b.brand), 'PRODUCT=' + txt(b.product), 'OFD=' + txt(b.ofd), 'ORCA=' + txt(b.orca)];
    [['TEMP_MIN', b.temp_min], ['TEMP_MAX', b.temp_max], ['BED_MIN', b.bed_min], ['BED_MAX', b.bed_max], ['DENSITY', b.density]].forEach(function (x) {
      out.push(x[0] + '=' + (x[1] != null ? x[1] : '""'));
    });
    return out;
  }

  function deleteProfile(name) {
    ask(tx('Supprimer le profil ') + name + tx(' ?'), [tx('Son K et son débit max sont oubliés. Les mesures enregistrées restent dans Résultats.')], tx('Supprimer'), true)
      .then(function (ok) {
        if (!ok) return;
        mr.gcode('INDX_AUTO_PA_PROFILE NAME=' + name + ' DELETE=1').then(function () { toast(tx('Profil ') + name + tx(' supprimé')); })
          .catch(function (e) { toast(e.message, true); });
      });
  }

  function useProfile(name) {
    var p = profiles()[name];
    ask(tx('Appliquer le K du profil ') + name + tx(' ?'), ['SET_PRESSURE_ADVANCE ADVANCE=' + num(p.pa.k, 4) + tx('. Le slicer le remplace par le sien à chaque impression, sauf si tu appelles INDX_AUTO_PA_USE après lui.')], tx('Appliquer'))
      .then(function (ok) {
        if (!ok) return;
        mr.gcode('INDX_AUTO_PA_USE NAME=' + name).then(function () { toast('K ' + num(p.pa.k, 4) + tx(' appliqué')); })
          .catch(function (e) { toast(e.message, true); });
      });
  }

  // ---------------------------------------------- guided path (new filament)
  // Optional: the steps for a filament, in the order that makes the
  // measurements agree (temperature, then the flow and K at it, then the
  // retraction, then Orca). Each step's state comes from the profile; only
  // what the printer cannot know (filament confirmed loaded, steps skipped,
  // Orca profile downloaded) is kept in this browser.
  var WIZ_KEY = 'iap.wizard';
  var wiz = (function () {
    try { return JSON.parse(window.localStorage.getItem(WIZ_KEY)) || {}; } catch (e) { return {}; }
  })();
  if (!wiz.data) wiz.data = {};
  function wizSave() {
    try { window.localStorage.setItem(WIZ_KEY, JSON.stringify(wiz)); } catch (e) { /* the page forgets it */ }
  }
  function wizMem(name) {
    if (!wiz.data[name]) wiz.data[name] = { skip: {} };
    if (!wiz.data[name].skip) wiz.data[name].skip = {};
    return wiz.data[name];
  }
  // what the Orca profile is made of: a change means downloading it again
  function orcaSig(p) {
    p = p || {};
    var sig = [p.temp || null, p.pa && p.pa.k, p.flow && p.flow.max_flow, p.retract && p.retract.length,
      p.flow_ratio && p.flow_ratio.value, p.brand && p.brand.orca, p.material || null];
    // a PA model changes the Orca profile too (added at the end: older
    // signatures stay valid for profiles without one)
    if (p.pa_model && (p.pa_model.points || []).length) sig.push(p.pa_model.points.map(function (q) { return q.k; }));
    return JSON.stringify(sig);
  }
  function near(a, b) { return a == null || b == null || Math.abs(a - b) <= 2.5; }

  // [{id, title, why, state: ok|todo|redo|opt|skip, summary, optional, cmd}]
  // ctx: {loaded, temp: [t, source] | null, mem: {skip, sig, sigDate}}
  function wizardSteps(name, p, ctx) {
    ctx = ctx || {};
    var mem = ctx.mem || { skip: {} };
    var skip = mem.skip || {};
    var l = ctx.loaded || {};
    var steps = [];
    function add(o) {
      if (o.state !== 'ok' && skip[o.id] && o.id !== 'ident') o.state = 'skip';
      steps.push(o);
    }
    var t = ctx.temp || null;
    var pt = p ? (p.temp || (t ? t[0] : null)) : null;

    var nz = p ? p.nozzle : null;
    add({ id: 'ident', title: tx('Identifier le filament'),
      why: tx('Un nom (un mot), le matériau de l\'INDX, la buse et, si tu la trouves, la marque : elle donne la plage de température du fabricant et le profil parent d\'Orca. Il faut aussi une température de départ. Un profil vaut pour une buse : pour le même filament sur une autre buse, crée un autre profil (par exemple ABS_06).'),
      state: !p ? 'todo' : (pt && nz ? 'ok' : 'todo'),
      summary: !p ? tx('pas encore de profil')
        : !pt ? tx('pas de température : donne-la avec Modifier')
        : !nz ? tx('choisis la buse')
        : [p.material && p.material !== name ? p.material : null, tx('buse ') + num(nz, 2) + ' mm', Math.round(pt) + ' °C' + (p.temp ? '' : ' (' + t[1] + ')'),
           p.brand && (p.brand.brand || p.brand.product) ? [p.brand.brand, p.brand.product].filter(Boolean).join(' ') : tx('sans marque')]
          .filter(Boolean).join(' · ') });
    // no profile yet: the rest of the path, as a preview
    var preview = !p;
    if (preview) p = {};
    // the profile temperature, given: a nozzle already hot would set another
    var tp = pt ? ' TEMP=' + Math.round(pt) : '';
    // a measurement made with another nozzle than the profile's is to redo
    function nzOk(rec) { return !rec.nozzle || !p.nozzle || Math.abs(rec.nozzle - p.nozzle) <= 0.01; }
    function nzText(rec) { return nzOk(rec) ? '' : tx(' · buse ') + num(rec.nozzle, 2) + tx(' (profil ') + num(p.nozzle, 2) + ')'; }

    var isLoaded = !!(l.material && (l.material === name || l.material === p.material));
    var otherNozzle = !!(l.nozzle && p.nozzle && Math.abs(l.nozzle - p.nozzle) > 0.01);
    add({ id: 'load', title: tx('Charger le filament'),
      why: tx('Les mesures extrudent ce qui est dans l\'outil sur la tête : charge ce filament avec la macro de chargement de l\'INDX, sur un outil qui a la buse du profil, rien sous la buse.'),
      state: (isLoaded && !otherNozzle) || skip.load ? 'ok' : 'todo',
      summary: otherNozzle && !skip.load ? tx('l\'outil T') + l.tool + tx(' a une buse de ') + num(l.nozzle, 2) + tx(' mm, le profil est pour ') + num(p.nozzle, 2) + ' mm'
        : isLoaded ? tx('chargé dans T') + l.tool + (l.nozzle ? tx(', buse ') + num(l.nozzle, 2) + ' mm' : '') +
          (heatState(name) && !heatState(name).measured ? tx(' · chaleur du filament pas mesurée') : '')
        : skip.load ? tx('confirmé dans cette page')
        : l.material ? tx('l\'INDX indique ') + l.material + tx(' dans T') + l.tool : tx('l\'INDX ne sait pas ce qui est chargé') });

    var tt = p.temps || {};
    var toChoose = tt.chosen && tt.applied === false;
    add({ id: 'temps', title: tx('Choisir la température'), optional: true,
      why: tx('INDX_FLOW_TEMPS mesure le débit max à plusieurs températures autour de celle du profil (dans la plage du fabricant). À la fin, la page propose trois températures (débit max, compromis, qualité) et tu choisis celle qui va dans le profil, avec son débit max. Environ 1 min par température plus la chauffe.'),
      state: toChoose ? 'todo' : tt.chosen ? (nzOk(tt) ? 'ok' : 'redo') : 'opt',
      summary: toChoose ? tx('série mesurée (') + (tt.rows || []).map(function (r) { return Math.round(r.temp); }).join(', ') + tx(' °C) : température à choisir')
        : tt.chosen ? Math.round(tt.chosen) + tx(' °C retenus (testé ') + (tt.rows || []).map(function (r) { return Math.round(r.temp); }).join(', ') + ' °C)'
        : tx('température du profil : ') + (pt ? Math.round(pt) + ' °C' : '–'),
      cmd: 'INDX_FLOW_TEMPS FILAMENT=' + name + tp });

    var fl = p.flow || {};
    add({ id: 'flow', title: tx('Débit max'),
      why: tx('La limite de fusion de la hotend à la température du profil. La vitesse volumétrique max d\'Orca en découle (70 % de la limite). Environ 1 min.'),
      state: fl.max_flow == null ? 'todo' : near(fl.temp, p.temp) && nzOk(fl) ? 'ok' : 'redo',
      summary: fl.max_flow == null ? tx('pas mesuré')
        : num(fl.max_flow, 1) + ' mm³/s' + (fl.temp ? tx(' à ') + Math.round(fl.temp) + ' °C' : '') +
          (near(fl.temp, p.temp) ? '' : tx(' : le profil est à ') + Math.round(p.temp) + ' °C') + nzText(fl),
      cmd: 'INDX_MAX_FLOW FILAMENT=' + name + tp });

    var pa = p.pa || {};
    add({ id: 'pa', title: tx('Pressure advance'),
      why: tx('Le K dépend de la température : il se mesure une fois celle-ci choisie. Environ 3 min, extrusion dans le vide.'),
      state: pa.k == null ? 'todo' : near(pa.temp, p.temp) && nzOk(pa) ? 'ok' : 'redo',
      summary: pa.k == null ? tx('pas mesuré')
        : 'K ' + num(pa.k, 4) + (pa.temp ? tx(' à ') + Math.round(pa.temp) + ' °C' : '') +
          (near(pa.temp, p.temp) ? '' : tx(' : le profil est à ') + Math.round(p.temp) + ' °C') + nzText(pa),
      cmd: 'INDX_AUTO_PA FILAMENT=' + name + tp });

    var rt = p.retract || {};
    add({ id: 'retract', title: tx('Rétraction'), optional: true,
      why: tx('Après le pressure advance, qui réduit la rétraction nécessaire. Environ 40 s et une dizaine de centimètres de filament. Un point de départ, à vérifier avec le test de rétraction d\'Orca.'),
      state: rt.length == null ? 'opt' : nzOk(rt) ? 'ok' : 'redo',
      summary: rt.length == null ? tx('pas mesurée') : num(rt.length, 2) + ' mm' + (rt.speed ? tx(' à ') + Math.round(rt.speed) + ' mm/s' : '') + nzText(rt),
      cmd: 'INDX_RETRACT_TEST FILAMENT=' + name + tp });

    var sig = orcaSig(p);
    var fr = p.flow_ratio || {};
    var ftst = p.flow_test || {};
    var waiting = ftst.file && !ftst.picked && fr.value == null;
    add({ id: 'ratio', title: tx('Flow ratio (test imprimé)'), optional: true, flowTest: ftst,
      why: tx('La cellule de charge voit une pression, pas le volume déposé : il faut imprimer. L\'outil prépare les blocs du test de flow ratio d\'Orca, avec les largeurs de ligne, les vitesses et le G-code de démarrage de ton dernier fichier Orca, et tes mesures (température, K, débit max, rétraction). Imprime-le, puis clique sur le bloc dont le dessus est le plus lisse : ni sillons entre les lignes, ni bourrelets. Il vient après le K et la rétraction parce que le test les utilise (débuts et fins de lignes, déplacements entre les blocs) ; le flow ratio, lui, ne change pas ces mesures faites dans l\'air.'),
      state: fr.value != null ? 'ok' : waiting ? 'todo' : 'opt',
      summary: fr.value != null
        ? num(fr.value, 3) + (fr.source === 'test' ? tx(' (bloc ') + fr.block + tx(' du test)') : tx(' (saisi)'))
        : waiting ? tx('test prêt : ') + ftst.blocks.length + tx(' blocs de ') + num(ftst.ratios[0], 3) + tx(' à ') +
            num(ftst.ratios[ftst.ratios.length - 1], 3) + tx(', environ ') + Math.max(1, Math.round(ftst.time_s / 60)) + ' min' +
            (ctx.printing === ftst.file ? tx(' · impression en cours') : '')
        : tx('pas de test préparé') });

    add({ id: 'final', title: tx('Profil Orca final'),
      why: tx('Télécharge à nouveau le profil, qui reprend maintenant toutes les mesures, et importe-le dans Orca à la place du premier (même nom). Dans Orca, mets INDX_AUTO_PA_CHECK QUIET=1 en première ligne du G-code de démarrage de l\'imprimante : chaque impression dont les réglages ne suivent pas les mesures sera signalée.'),
      state: mem.sig === sig ? 'ok' : mem.sig ? 'redo' : 'todo',
      summary: mem.sig === sig ? tx('à jour (téléchargé le ') + dateShort(mem.sigDate) + ')'
        : mem.sig ? tx('les mesures ont changé depuis le dernier téléchargement') : tx('pas encore téléchargé') });

    // a G-code sliced with the profile, compared with the measurements
    var lc = ctx.check || null;
    var mine = !!(lc && lc.file && !lc.error && lc.profile === name);
    add({ id: 'check', title: tx('Vérifier une impression'), optional: true,
      why: tx('Tranche une pièce dans Orca avec le profil importé et envoie-la à l\'imprimante, puis compare-la ici : l\'outil lit les réglages qu\'Orca a écrits à la fin du fichier et les compare à tes mesures.'),
      state: !mine ? 'opt' : lc.differences ? 'redo' : 'ok',
      label: mine && lc.differences ? tx('à corriger') : null,
      summary: !mine ? tx('pas encore vérifié')
        : lc.differences ? lc.differences + tx(' réglage(s) à corriger · ') + lc.file
        : tx('Orca suit les mesures · ') + lc.file });
    if (preview) steps.forEach(function (x, i) { if (i) { x.preview = true; x.summary = ''; if (x.state === 'ok') x.state = 'todo'; } });
    return steps;
  }
  // the first step not done; the print check, optional and last, does not
  // keep a profile from being ready
  function wizardCurrent(steps) {
    for (var i = 0; i < steps.length; i++) {
      if (steps[i].id === 'check' && steps[i].state === 'opt') continue;
      if (steps[i].state !== 'ok' && steps[i].state !== 'skip') return i;
    }
    return -1;
  }

  var WIZ_STATE = { ok: tx('fait'), todo: tx('à faire'), redo: tx('à refaire'), opt: tx('pas fait'), skip: tx('passé') };
  var WIZ_CLS = { ok: 'ok', todo: 'todo', redo: 'todo', opt: 'none', skip: 'info' };

  // ------------------------------------------------------------ filaments
  // The page of a filament: its header, then Calibration (the steps above,
  // each with its form), Mesures (its values and measurements) and Orca.
  function filCtx(name) {
    return { loaded: loaded(), temp: name ? autoTemp(name) : null, mem: name ? wizMem(name) : { skip: {} },
      printing: printing() ? (st.print_stats || {}).filename : null,
      check: st.indx_auto_pa ? st.indx_auto_pa.last_check : null };
  }
  function stepsOf(name) { return wizardSteps(name, profiles()[name] || null, filCtx(name)); }
  // the numbered steps (after "ident"), done or skipped
  function progressOf(steps) {
    var s = steps.slice(1);
    return { done: s.filter(function (x) { return x.state === 'ok' || x.state === 'skip'; }).length, all: s.length };
  }
  // the first step to do, loading aside (it is only a reminder)
  function firstTodo(steps) {
    return steps.filter(function (x) { return !x.preview && x.id !== 'load' && (x.state === 'todo' || x.state === 'redo'); })[0] || null;
  }
  // is profile n the filament on the head?
  function onHead(n) {
    var l = loaded(), p = profiles()[n] || {};
    if (!l.material) return false;
    if (l.material !== n && l.material !== p.material) return false;
    return !(l.nozzle && p.nozzle && Math.abs(l.nozzle - p.nozzle) > 0.01);
  }
  // the profile of the filament on the head: same name, else same material
  function headProfile() {
    var l = loaded();
    if (!l.material) return null;
    if (profiles()[l.material]) return l.material;
    return Object.keys(profiles()).sort().filter(onHead)[0] || null;
  }

  var filKey = null;
  var stepOpen = {};                 // name -> {id: opened step, cur: current step then}
  function renderFilamentsIfChanged() {
    var key = JSON.stringify([route, profiles(), loaded(), !!(running || busyState()), klippyReady(), printing(),
      (st.print_stats || {}).filename, st.indx_auto_pa && st.indx_auto_pa.last_check, IapLang.lang,
      results.length, gcodeFiles.length, stepOpen, calData ? calData.v : 0]);
    if (key === filKey) return;
    filKey = key;
    renderFilaments();
  }
  function wizardDownload(name) {
    orcaProfile(name).then(function (ok) {
      if (!ok) return;
      var m = wizMem(name);
      m.sig = orcaSig(profiles()[name]);
      m.sigDate = new Date().toISOString();
      wizSave();
      filKey = null;
      renderFilamentsIfChanged();
    });
  }
  function wizardSkip(name, id, on) {
    var m = wizMem(name);
    if (on) m.skip[id] = true; else delete m.skip[id];
    wizSave();
    filKey = null;
    renderFilamentsIfChanged();
  }

  // ------------------------------------------------ flow ratio test print
  // INDX_FLOW_RATIO_TEST writes the test into the G-code folder (profile's
  // flow_test: file, blocks, start line...); the page prints it through
  // Moonraker and shows the bed to pick the smoothest block.
  // how the bed is drawn: the G-code puts block 1 at the lowest X and Y;
  // where that is seen from the front depends on the printer. Kept in
  // Moonraker's database (namespace indx_auto_pa, key ft_view) and here.
  var FTV_KEY = 'iap.ftView';
  var ftView = (function () {
    try { return JSON.parse(window.localStorage.getItem(FTV_KEY)) || { fx: false, fy: false }; } catch (e) { return { fx: false, fy: false }; }
  })();
  function setFtView(v, save) {
    ftView = { fx: !!v.fx, fy: !!v.fy };
    try { window.localStorage.setItem(FTV_KEY, JSON.stringify(ftView)); } catch (e) { /* this page only */ }
    if (save) mr.call('server.database.post_item', { namespace: 'indx_auto_pa', key: 'ft_view', value: ftView }).catch(function () {});
  }
  function loadFtView() {
    return mr.call('server.database.get_item', { namespace: 'indx_auto_pa', key: 'ft_view' }).then(function (res) {
      if (res && res.value && typeof res.value === 'object') setFtView(res.value, false);
    }, function () { /* never set */ });
  }

  function flowTestDiagram(test, selected, onPick) {
    var NS = 'http://www.w3.org/2000/svg';
    var bl = test.blocks || [];
    if (!bl.length) return h('div');
    var size = bl[0].size || 28, tab = 6, pad = 8;
    var xmin = Math.min.apply(null, bl.map(function (b) { return b.x; })) - tab;
    var xmax = Math.max.apply(null, bl.map(function (b) { return b.x + size; }));
    var ymin = Math.min.apply(null, bl.map(function (b) { return b.y; }));
    var ymax = Math.max.apply(null, bl.map(function (b) { return b.y + size; }));
    var W = xmax - xmin + 2 * pad, H = ymax - ymin + pad + 16;
    function el(tag, attrs, text) {
      var e = document.createElementNS(NS, tag);
      Object.keys(attrs).forEach(function (k) { e.setAttribute(k, attrs[k]); });
      if (text != null) e.textContent = text;
      return e;
    }
    // a rectangle of the bed (G-code mm) to the drawing, the front at the bottom
    function sx(x, w) { return pad + (ftView.fx ? xmax - (x + w) : x - xmin); }
    function sy(y, hh) { return pad + (ftView.fy ? y - ymin : ymax - (y + hh)); }
    var svg = el('svg', { viewBox: '0 0 ' + W + ' ' + H, 'class': 'ft-bed', role: 'group', 'aria-label': tx('Plateau vu de dessus') });
    bl.forEach(function (b, i) {
      var attrs = { 'class': 'ft-block' + (selected === b.n ? ' sel' : ''), 'data-n': String(b.n), role: onPick ? 'button' : 'img',
        'aria-label': tx('Bloc ') + b.n + tx(' : ') + num(b.ratio, 3) };
      if (onPick) attrs.tabindex = '0';
      var g = el('g', attrs);
      if (i === 0) g.appendChild(el('rect', { x: sx(b.x - tab, tab), y: sy(b.y, tab), width: tab, height: tab, 'class': 'ft-tab' }));
      var bx = sx(b.x, size), by = sy(b.y, size);
      g.appendChild(el('rect', { x: bx, y: by, width: size, height: size, rx: 1.5 }));
      g.appendChild(el('text', { x: bx + size / 2, y: by + size / 2 - 1, 'class': 'ft-n' }, String(b.n)));
      g.appendChild(el('text', { x: bx + size / 2, y: by + size / 2 + 7, 'class': 'ft-r' }, num(b.ratio, 3)));
      if (onPick) {
        g.addEventListener('click', function () { onPick(b); });
        g.addEventListener('keydown', function (ev) { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); onPick(b); } });
      }
      svg.appendChild(g);
    });
    svg.appendChild(el('text', { x: W / 2, y: H - 3, 'class': 'ft-front' }, tx('avant de l\'imprimante')));
    var wrap = h('div', { 'class': 'ft-wrap' }, [svg]);
    function flip(k) {
      return function () {
        var v = { fx: ftView.fx, fy: ftView.fy };
        v[k] = !v[k];
        setFtView(v, true);
        wrap.replaceWith(flowTestDiagram(test, selected, onPick));
      };
    }
    wrap.appendChild(h('div', { 'class': 'ft-orient' }, [
      h('span', { 'class': 'small muted', text: tx('Le petit carré gris est la languette, collée au bloc 1. Si le plan ne ressemble pas à ton plateau vu de l\'avant :') }),
      h('button', { type: 'button', 'class': 'small text', 'data-flip': 'fy', text: tx('inverser avant / arrière'), onclick: flip('fy') }),
      h('button', { type: 'button', 'class': 'small text', 'data-flip': 'fx', text: tx('inverser gauche / droite'), onclick: flip('fx') })]));
    return wrap;
  }

  function waitFor(test, ms) {
    var t0 = Date.now();
    return new Promise(function (resolve) {
      (function poll() {
        var v = test();
        if (v || Date.now() - t0 > ms) resolve(v); else setTimeout(poll, 200);
      })();
    });
  }

  // what the test will start and end with: asked to the printer
  // (INDX_FLOW_RATIO_TEST INFO=1 -> flow_info), shown and editable; a
  // change is saved as config/<results>/orca_start.gcode / orca_end.gcode,
  // which come before the newest Orca G-code
  var SRC_TXT = { option: tx('option flow_test_start de [indx_auto_pa]'), pasted: tx('collé dans cette page') };
  function srcText(src) { return src ? (SRC_TXT[src] || tx('fichier Orca ') + src) : tx('rien trouvé'); }
  function flowTestPrepare(name, opt) {
    opt = opt || {};
    var nonce = String(Date.now());
    mr.gcode('INDX_FLOW_RATIO_TEST FILAMENT=' + name + ' INFO=1 NONCE=' + nonce).then(function () {
      return waitFor(function () { var f = st.indx_auto_pa && st.indx_auto_pa.flow_info; return f && f.nonce === nonce ? f : null; }, 5000);
    }).then(function (info) { flowTestDialog(name, opt, info || {}); })
      .catch(function (e) { toast(e.message, true); });
  }
  function flowTestDialog(name, opt, info) {
    var p = profiles()[name] || {};
    var fr = (p.flow_ratio || {}).value;
    var t = autoTemp(name);
    var mode = h('select', { name: 'FT_MODE' }, [
      h('option', { value: 'normal', text: tx('normal : ±0,05 par 0,01 (11 blocs)') }),
      h('option', { value: 'fine', text: tx('fin : ±0,02 par 0,005 (9 blocs)'), selected: opt.fine ? 'selected' : null })]);
    var center = h('input', { name: 'FT_CENTER', type: 'number', min: 0.5, max: 1.5, step: 0.001,
      value: opt.center != null ? opt.center : '', placeholder: fr != null ? num(fr, 3) : tx('auto') });
    var isOpt = info.start_source === 'option';
    var startTa = h('textarea', { name: 'FT_START', rows: 3, spellcheck: 'false', 'class': 'gcode' });
    var endTa = h('textarea', { name: 'FT_END', rows: 2, spellcheck: 'false', 'class': 'gcode' });
    startTa.value = info.start || '';
    endTa.value = info.end || '';
    if (isOpt) { startTa.readOnly = true; endTa.readOnly = true; }
    var reset = info.pasted && !isOpt ? h('label', { 'class': 'check small' }, [h('input', { type: 'checkbox', name: 'FT_RESET' }),
      tx(' Oublier ce qui a été collé et reprendre le dernier G-code d\'Orca')]) : null;
    var gbox = h('details', { 'class': 'ft-gcode', open: (!info.start || info.pasted) ? 'open' : null }, [
      h('summary', { text: tx('G-code de démarrage et de fin') }),
      h('p', { 'class': 'small muted', text: isOpt
        ? tx('Ils viennent des options flow_test_start et flow_test_end de [indx_auto_pa], qui passent devant.')
        : tx('Copie-les depuis Orca : Réglages de l\'imprimante, G-code machine, « G-code de démarrage » et « G-code de fin », tels quels, avec leurs variables. Ce que tu colles ici est gardé et passe devant le dernier G-code d\'Orca.') }),
      h('label', {}, [tx('Démarrage (') + srcText(info.start_source) + ')', startTa]),
      h('label', {}, [tx('Fin (') + srcText(info.end_source) + ')', endTa]),
      reset]);
    var body = [
      tx('Le test est écrit dans le dossier des G-code de l\'imprimante. Rien ne bouge avant de l\'imprimer.'),
      h('div', { 'class': 'fields', style: 'grid-template-columns:1fr 1fr' }, [
        h('label', {}, [tx('Test'), mode]),
        h('label', {}, [tx('Flow ratio au centre'), center])]),
      h('p', { 'class': 'small muted', text: tx('Au centre, par défaut : le flow ratio du profil, sinon celui du dernier fichier Orca de ce matériau, sinon 1. Buse : ') +
        (t ? Math.round(t[0]) + ' °C' : '–') + tx('. Le plateau suit le fichier Orca, sinon le matériau.') }),
      gbox];
    $('dlg').classList.add('wide');
    ask(tx('Préparer le test de flow ratio · ') + name, body, tx('Préparer')).then(function (ok) {
      $('dlg').classList.remove('wide');
      if (!ok) return;
      var saving = Promise.resolve();
      if (!isOpt) {
        var resetOn = reset && reset.querySelector('input').checked;
        var sNew = resetOn ? '' : startTa.value.trim(), eNew = resetOn ? '' : endTa.value.trim();
        var changed = resetOn || sNew !== String(info.start || '').trim() || eNew !== String(info.end || '').trim();
        if (changed) {
          if (!resetOn && !sNew) { toast(tx('Le G-code de démarrage est vide.'), true); return; }
          saving = Promise.all([mr.upload(resultsPath(), 'orca_start.gcode', sNew), mr.upload(resultsPath(), 'orca_end.gcode', eNew)]);
        }
      }
      var fine = mode.value === 'fine';
      var cmd = 'INDX_FLOW_RATIO_TEST FILAMENT=' + name + (t ? ' TEMP=' + Math.round(t[0]) : '') +
        (fine ? ' STEP=0.005 COUNT=9' : '') +
        (String(center.value).trim() !== '' && isFinite(parseFloat(center.value)) ? ' CENTER=' + parseFloat(center.value).toFixed(3) : '');
      var before = (p.flow_test || {}).date;
      saving.then(function () { return mr.gcode(cmd); }).then(function () {
        return waitFor(function () { var x = (profiles()[name] || {}).flow_test; return x && x.date !== before ? x : null; }, 5000);
      }).then(function (test) {
        if (!test) return;
        filKey = null;
        renderFilamentsIfChanged();
        flowTestReady(name, test);
      }).catch(function (e) { toast(e.message, true); });
    });
  }

  function flowTestSummary(test) {
    return [
      h('p', {}, [h('b', { text: test.file }), ' · ' + test.blocks.length + tx(' blocs, environ ') + Math.max(1, Math.round(test.time_s / 60)) +
        tx(' min, ') + (test.filament_mm / 1000).toFixed(1) + tx(' m de filament')]),
      h('p', { 'class': 'small' }, [tx('Buse ') + Math.round(test.temp) + tx(' °C, plateau ') + Math.round(test.bed) + ' °C' +
        (test.from ? tx(', réglages Orca de ') + test.from : tx(', réglages par défaut (pas de fichier Orca)'))]),
      h('p', { 'class': 'small' }, [tx('Démarrage (') + srcText(test.start_source) + ') : ', h('code', { text: test.start })]),
      flowTestDiagram(test, null, null),
      h('p', { 'class': 'small muted', text: tx('Le bloc 1 a une languette (à X et Y les plus petits). Chaque bloc fait 5 couches ; le dessus est celui à juger.') })];
  }

  function flowTestReady(name, test) {
    ask(tx('Test prêt · ') + name, flowTestSummary(test).concat([tx('Plateau propre et vide ? L\'impression commence par ton G-code de démarrage.')]),
      tx('Imprimer maintenant')).then(function (ok) { if (ok) startFlowTest(test); });
  }

  function flowTestPrint(name) {
    var test = ((profiles()[name] || {}).flow_test) || {};
    if (!test.file) return;
    ask(tx('Imprimer le test · ') + name, flowTestSummary(test).concat([tx('Plateau propre et vide ? L\'impression commence par ton G-code de démarrage.')]),
      tx('Imprimer')).then(function (ok) { if (ok) startFlowTest(test); });
  }

  function startFlowTest(test) {
    mr.call('printer.print.start', { filename: test.file }).then(function () {
      toast(tx('Impression lancée : ') + test.file + tx('. Suis-la dans Mainsail ; reviens ici pour choisir le bloc.'));
    }).catch(function (e) { toast(e.message, true); });
  }

  function flowTestPick(name) {
    var prof = profiles()[name] || {};
    var test = prof.flow_test || {};
    if (!test.blocks) return;
    // the block picked before, if any: shown selected, changed by a click
    var was = test.picked || (prof.flow_ratio && prof.flow_ratio.source === 'test' ? prof.flow_ratio.block : null);
    var chosen = was ? test.blocks.filter(function (b) { return b.n === was; })[0] || null : null;
    var info = h('p', { 'class': 'ft-choice', text: chosen
      ? tx('Bloc ') + chosen.n + tx(' choisi (flow ratio ') + num(chosen.ratio, 3) + tx(') : clique sur un autre bloc pour changer.')
      : tx('Clique sur le bloc dont le dessus est le plus lisse.') });
    var holder = h('div');
    function draw() {
      holder.innerHTML = '';
      holder.appendChild(flowTestDiagram(test, chosen && chosen.n, function (b) {
        chosen = b;
        info.textContent = tx('Bloc ') + b.n + tx(' : flow ratio ') + num(b.ratio, 3) +
          (b.n === 1 || b.n === test.blocks.length ? tx('. C\'est un bloc du bord : le meilleur peut être au-delà, refais le test centré sur cette valeur.') : '.');
        $('dlg-ok').disabled = false;
        draw();
      }));
    }
    draw();
    var help = h('ul', { 'class': 'small' }, [
      h('li', { text: tx('Trop peu de flow : sillons ou jours entre les lignes du dessus.') }),
      h('li', { text: tx('Trop de flow : bourrelets, surface rugueuse, matière qui déborde sur les bords.') }),
      h('li', { text: tx('Entre deux blocs aussi bons : prends le plus bas.') })]);
    $('dlg').classList.add('wide');
    var p = ask(tx('Choisir le meilleur bloc · ') + name, [info, holder, help], tx('Enregistrer'));
    $('dlg-ok').disabled = true;
    p.then(function (ok) {
      $('dlg').classList.remove('wide');
      $('dlg-ok').disabled = false;
      if (!ok || !chosen || chosen.n === was) return;
      mr.gcode('INDX_FLOW_RATIO_TEST FILAMENT=' + name + ' PICK=' + chosen.n).then(function () {
        toast(tx('Profil ') + name + tx(' : flow ratio ') + num(chosen.ratio, 3));
      }).catch(function (e) { toast(e.message, true); });
    });
  }

  var NOZZLES = [0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.2];
  function nozzlePicker(name, p) {
    var cur = p.nozzle ? Number(p.nozzle) : null;
    var list = NOZZLES.slice();
    if (cur && list.every(function (v) { return Math.abs(v - cur) > 0.001; })) { list.push(cur); list.sort(function (a, b) { return a - b; }); }
    var sel = h('select', { name: 'WIZ_NOZZLE', 'aria-label': tx('Buse du profil') },
      [h('option', { value: '', text: tx('buse ?'), disabled: 'disabled', selected: cur ? null : 'selected' })].concat(list.map(function (v) {
        return h('option', { value: String(v), text: num(v, 2) + ' mm', selected: cur && Math.abs(v - cur) < 0.001 ? 'selected' : null });
      })));
    sel.onchange = function () {
      mr.gcode('INDX_AUTO_PA_PROFILE NAME=' + name + ' NOZZLE=' + sel.value)
        .then(function () { toast(tx('Profil ') + name + tx(' : buse ') + sel.value + ' mm'); })
        .catch(function (e) { toast(e.message, true); });
    };
    return h('label', { 'class': 'inline small nozzle-pick' }, [tx('Buse'), sel]);
  }

  var CHECK_SVG = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>';
  function card(title, kids, headExtra) {
    return h('section', { 'class': 'card' }, [h('div', { 'class': 'card-head' }, [h('h2', { text: title })].concat(headExtra || []))].concat(kids || []));
  }

  function renderFilaments() {
    renderFilNav();
    var box = $('fil-detail');
    box.innerHTML = '';
    var name = route.name;
    var p = name ? profiles()[name] : null;
    $('fil-layout').classList.toggle('has-sel', !!(name && /^#filaments\//.test(location.hash)));
    if (name && !p && st.indx_auto_pa && wiz.waiting === name) {
      box.appendChild(card(name, [h('div', { 'class': 'card-body muted', text: tx('Profil ') + name + tx(' : en attente de l\'imprimante…') })]));
      return;
    }
    if (!p) { box.appendChild(newFilamentCard()); updateIdleButtons(); return; }
    box.appendChild(filHeader(name, p));
    var pane = h('div', { 'class': 'fil-pane' });
    box.appendChild(pane);
    if (route.sub === 'results') filResults(pane, name, p);
    else if (route.sub === 'orca') filOrca(pane, name, p);
    else pane.appendChild(filSteps(name, p));
    updateIdleButtons();
  }

  function renderFilNav() {
    var nav = $('fil-nav');
    nav.innerHTML = '';
    var q = norm($('fil-search').value);
    var l = loaded();
    var names = Object.keys(profiles()).sort(function (a, b) { return (onHead(b) - onHead(a)) || (a < b ? -1 : 1); });
    if (!names.length) {
      nav.appendChild(h('div', { 'class': 'empty small', text: tx('Aucun profil pour l\'instant : « + Nouveau » en crée un, et chaque mesure en crée un au nom du filament.') }));
    }
    var head = headProfile();
    if (l.material && !head) {
      nav.appendChild(h('a', { 'class': 'fil-item', href: '#filaments', onclick: function (e) { e.preventDefault(); createProfile(l.material); } }, [
        h('div', { 'class': 'top' }, [h('b', { text: l.material }), h('span', { 'class': 'chip ok', text: tx('sur T') + l.tool })]),
        h('div', { 'class': 'sub', text: tx('pas encore de profil : clique pour le créer') })]));
    }
    names.forEach(function (n) {
      var p = profiles()[n];
      var brand = p.brand ? [p.brand.brand, p.brand.product].filter(Boolean).join(' ') : '';
      if (q && norm(n + ' ' + (p.material || '') + ' ' + brand).indexOf(q) < 0) return;
      var pr = progressOf(stepsOf(n));
      nav.appendChild(h('a', { 'class': 'fil-item', href: '#filaments/' + encodeURIComponent(n), 'data-name': n,
        'aria-current': n === route.name ? 'true' : 'false' }, [
        h('div', { 'class': 'top' }, [h('b', { text: n }), onHead(n) ? h('span', { 'class': 'chip ok', text: tx('sur T') + l.tool }) : null,
          h('span', { 'class': 'n', text: pr.done + '/' + pr.all })]),
        h('div', { 'class': 'sub', text: [p.material && p.material !== n ? p.material : null, p.nozzle ? num(p.nozzle, 2) + ' mm' : null,
          p.temp ? Math.round(p.temp) + ' °C' : null, brand || null].filter(Boolean).join(' · ') }),
        h('div', { 'class': 'bar' + (pr.done === pr.all ? ' done' : '') }, [h('div', { style: 'width:' + Math.round(100 * pr.done / pr.all) + '%' })])]));
    });
  }
  $('fil-search').addEventListener('input', renderFilNav);

  function createProfile(prefill) {
    editProfile(null, function (nm) {
      wiz.waiting = nm;
      go('filaments', nm);
    }, prefill ? { NAME: prefill, MATERIAL: prefill } : null);
  }
  $('btn-new-profile').onclick = function () { createProfile(null); };

  function newFilamentCard() {
    var steps = wizardSteps('', null, { mem: { skip: {} } });
    var l = loaded();
    var ol = h('ol', { 'class': 'stepper' });
    steps.slice(1).forEach(function (x, i) {
      ol.appendChild(h('li', { 'class': 'step preview' }, [h('div', { 'class': 'step-head', style: 'cursor:default' }, [
        h('span', { 'class': 'step-num', text: String(i + 1) }), h('div', {}, [h('div', { 'class': 'step-title' }, [x.title, x.optional ? h('span', { 'class': 'opt', text: tx('facultatif') }) : null])])])]));
    });
    var names = Object.keys(profiles());
    return card(tx('Nouveau filament'), [
      h('div', { 'class': 'card-body' }, [
        h('p', { text: tx('Un profil par filament et par buse : un nom (un mot), le matériau de l\'INDX, la buse et, si tu la trouves, la marque (Open Filament Database) pour la plage de température du fabricant et le profil parent d\'Orca. Les mesures suivent ensuite dans cet ordre ; chacune peut être refaite ou passée.') }),
        h('div', { 'class': 'actions' }, [
          h('button', { type: 'button', 'class': 'primary', text: tx('Créer le profil'), onclick: function () { createProfile(null); } }),
          l.material && !profiles()[l.material] ? h('button', { type: 'button', text: tx('Créer ') + l.material + tx(' (sur T') + l.tool + ')', onclick: function () { createProfile(l.material); } }) : null]),
        names.length ? h('p', { 'class': 'muted small', style: 'margin-top:10px', text: tx('Ou choisis un profil dans la liste pour reprendre ses étapes.') }) : null]),
      ol]);
  }

  function filHeader(name, p) {
    var l = loaded();
    var steps = stepsOf(name), pr = progressOf(steps);
    var ident = steps[0];
    var nRes = results.filter(function (r) { return cleanName(r.profile || r.filament) === name; }).length;
    var rw = p.temp ? rangeWarn(p, p.temp) : null;
    var brand = p.brand && (p.brand.brand || p.brand.product) ? [p.brand.brand, p.brand.product].filter(Boolean).join(' ') : null;
    var facts = h('div', { 'class': 'fil-facts' }, [
      p.material ? h('span', { 'class': 'chip', text: p.material }) : null,
      nozzlePicker(name, p),
      p.temp ? h('span', { 'class': 'chip' + (rw ? ' warn' : ''), title: rw || '', text: Math.round(p.temp) + ' °C' + (rw ? tx(' · hors plage') : '') })
        : h('span', { 'class': 'chip warn', text: tx('pas de température') }),
      brand ? h('span', { 'class': 'chip', title: brandSummary(p.brand), text: brand }) : h('span', { 'class': 'chip', text: tx('sans marque') }),
      onHead(name) ? h('span', { 'class': 'chip ok', text: tx('sur T') + l.tool }) : null,
      p.note ? h('span', { 'class': 'muted small', text: p.note }) : null]);
    var acts = h('div', { 'class': 'actions' }, [
      p.pa && p.pa.k != null ? h('button', { type: 'button', 'class': 'small', 'data-needs-idle': '1', title: 'INDX_AUTO_PA_USE NAME=' + name,
        text: tx('Appliquer K ') + num(p.pa.k, 4), onclick: function () { useProfile(name); } }) : null,
      h('button', { type: 'button', 'class': 'small', text: tx('Modifier'), onclick: function () { editProfile(name); } }),
      h('button', { type: 'button', 'class': 'small danger', text: tx('Supprimer'), onclick: function () { deleteProfile(name); } })]);
    function tab(id, label) {
      return h('button', { type: 'button', 'class': 'tab', role: 'tab', 'data-tab': id, 'aria-selected': route.sub === id ? 'true' : 'false',
        text: label, onclick: function () { go('filaments', name, id); } });
    }
    var c = h('section', { 'class': 'card fil-card' }, [
      h('div', { 'class': 'fil-head' }, [
        h('a', { 'class': 'button small text back', href: '#filaments', text: '‹ ' + tx('Filaments') }),
        h('div', { 'class': 'grow' }, [h('h1', { text: name }), facts]), acts]),
      ident.state !== 'ok' ? h('div', { 'class': 'card-body', style: 'padding-top:0' }, [h('div', { 'class': 'warn-box', text: ident.summary + tx(' : un profil vaut pour une buse et une température.') })]) : null,
      h('div', { 'class': 'tabs', role: 'tablist' }, [
        tab('calib', tx('Calibration') + ' ' + pr.done + '/' + pr.all), tab('results', tx('Mesures') + (nRes ? ' (' + nRes + ')' : '')), tab('orca', 'Orca')])]);
    return c;
  }

  function filSteps(name, p) {
    var steps = stepsOf(name);
    var cur = wizardCurrent(steps);
    var curId = cur >= 0 ? steps[cur].id : null;
    var so = stepOpen[name];
    var openId = so && so.cur === curId ? so.id : (curId === 'ident' ? null : curId);
    var pr = progressOf(steps);
    var busy = !!(running || busyState());
    var c = card(tx('Calibration'), [], [h('span', { 'class': 'chip' + (pr.done === pr.all ? ' ok' : ' primary'), text: pr.done + '/' + pr.all }),
      h('div', { 'class': 'grow' }), h('span', { 'class': 'muted small cal-hint', text: tx('chaque étape peut être refaite ou passée') })]);
    if (busy) c.appendChild(h('div', { 'class': 'card-body tight' }, [h('div', { 'class': 'banner info', style: 'margin:0', text: tx('Une mesure est en cours : la suite attend sa fin. Elle se suit en haut de la page.') })]));
    var ol = h('ol', { 'class': 'stepper' });
    steps.slice(1).forEach(function (x, i) {
      ol.appendChild(stepItem(name, p, x, i + 1, x.id === curId, x.id === openId, curId));
    });
    c.appendChild(ol);
    if (cur < 0) c.appendChild(h('div', { 'class': 'card-body' }, [h('p', { 'class': 'wiz-done', style: 'margin:0', text: tx('Profil ') + name + tx(' prêt : Orca imprime avec tes mesures. Une étape peut être refaite à tout moment.') })]));
    c.appendChild(h('details', { 'class': 'why-note' }, [h('summary', { text: tx('Pourquoi cet ordre') }),
      h('p', { style: 'margin:8px 0 0', text: tx('La température d\'abord : le débit max et le K en dépendent. Le K avant la rétraction, qui en a moins besoin avec un bon K. Ces mesures se font dans l\'air, à la cellule de charge. Le flow ratio vient ensuite parce que son test s\'imprime : il utilise le K et la rétraction (débuts et fins de lignes), alors que lui ne change rien aux mesures faites dans l\'air. Puis le profil Orca, qui reprend tout, et une impression vérifiée.') })]));
    return c;
  }

  function toggleStep(name, id, isOpen, curId) {
    stepOpen[name] = { id: isOpen ? null : id, cur: curId };
    renderFilamentsIfChanged();
    var el = document.querySelector('.step[data-step="' + id + '"]');
    if (el && !isOpen && el.getBoundingClientRect().top < 60) el.scrollIntoView({ block: 'start' });
  }

  function stepItem(name, p, x, n, isCur, isOpen, curId) {
    var numEl = h('span', { 'class': 'step-num' });
    if (x.state === 'ok') numEl.innerHTML = CHECK_SVG; else numEl.textContent = String(n);
    var li = h('li', { 'class': 'step ' + x.state + (isCur ? ' current' : '') + (isOpen ? ' open' : ''), 'data-step': x.id }, [
      h('button', { type: 'button', 'class': 'step-head', 'aria-expanded': isOpen ? 'true' : 'false',
        onclick: function () { toggleStep(name, x.id, isOpen, curId); } }, [
        numEl,
        h('div', {}, [h('div', { 'class': 'step-title' }, [x.title, x.optional ? h('span', { 'class': 'opt', text: tx('facultatif') }) : null]),
          x.summary ? h('div', { 'class': 'step-sum', text: x.summary }) : null]),
        h('div', { 'class': 'step-right' }, [h('span', { 'class': 'state ' + WIZ_CLS[x.state], text: x.label || WIZ_STATE[x.state] })])])]);
    if (isOpen) li.appendChild(stepBody(name, p, x));
    return li;
  }

  function stepBody(name, p, x) {
    var body = h('div', { 'class': 'step-body' }, [h('p', { 'class': 'step-why', text: x.why })]);
    var acts = [];
    function btn(label, fn, primary, needsIdle) {
      var b = h('button', { type: 'button', 'class': primary ? 'primary' : 'small', text: label, onclick: fn });
      if (needsIdle) b.setAttribute('data-needs-idle', '1');
      acts.push(b);
      return b;
    }
    if (x.id === 'load') {
      if (x.state !== 'ok') btn(tx('C\'est chargé'), function () { wizardSkip(name, 'load', true); }, true);
      else if (wizMem(name).skip.load) btn(tx('Annuler'), function () { wizardSkip(name, 'load', false); });
      var hl = heatBox(name, true);
      if (hl) body.appendChild(hl);
    } else if (KINDS[x.id]) {
      headWarnings(name).forEach(function (w) { body.appendChild(h('div', { 'class': 'warn-box', text: w })); });
      var t = autoTemp(name);
      body.appendChild(measureForm(x.id, { name: name, temp: p.temp || (t ? t[0] : null) }));
      if (x.id === 'flow' || x.id === 'temps') { var hb = heatBox(name, false); if (hb) body.insertBefore(hb, body.lastChild); }
      if (x.id === 'pa') { body.appendChild(knownKBox(name, p)); body.appendChild(paModelBox(name, p)); }
      var ts = x.id === 'temps' && p.temps && p.temps.result;
      var tser = ts ? results.filter(function (r) { return r.id === ts; })[0] : null;
      if (tser) {
        if (p.temps.applied === false) btn(tx('Choisir la température'), function () { chooseTemp(tser, false); }, true);
        btn(tx('Voir la série et ses propositions'), function () { showResult(ts); });
      }
      if (x.id === 'flow' && p.flow && p.flow.external != null) {
        body.appendChild(h('p', { 'class': 'small', style: 'margin-top:10px', text: outerWallText(p) }));
      }
    } else if (x.id === 'ratio') {
      var t_ = x.flowTest || {};
      var fr_ = p.flow_ratio || {};
      if (x.state === 'todo') {
        btn(tx('Choisir le meilleur bloc'), function () { flowTestPick(name); }, true);
        btn(tx('Imprimer le test'), function () { flowTestPrint(name); }, false, true);
        btn(tx('Préparer à nouveau'), function () { flowTestPrepare(name); }, false, true);
      } else {
        // a block picked from this test: picked again (another block) at will
        if (x.state === 'ok' && fr_.source === 'test' && (t_.blocks || []).length) {
          btn(tx('Changer de bloc'), function () { flowTestPick(name); });
        }
        btn(x.state === 'ok' ? tx('Refaire le test') : tx('Préparer le test'), function () { flowTestPrepare(name); }, x.state !== 'ok', true);
        if (x.state === 'ok' && fr_.source === 'test' && (t_.step || 0) > 0.0055) {
          btn(tx('Affiner (pas de 0,005)'), function () { flowTestPrepare(name, { center: fr_.value, fine: true }); }, false, true);
        }
        btn(x.state === 'ok' ? tx('Changer à la main') : tx('Saisir à la main'), function () { editProfile(name); });
      }
    } else if (x.id === 'final') {
      body.appendChild(h('p', { 'class': 'small' }, [tx('G-code de démarrage d\'Orca, première ligne : '), h('code', { text: 'INDX_AUTO_PA_CHECK QUIET=1' })]));
      btn(tx('Télécharger le profil Orca'), function () { wizardDownload(name); }, x.state !== 'ok');
      btn(tx('Voir les réglages'), function () { go('filaments', name, 'orca'); });
    } else if (x.id === 'check') {
      body.appendChild(checkPicker(name));
    }
    if (['final', 'load'].indexOf(x.id) < 0 && x.state !== 'ok') {
      if (x.state === 'skip') btn(tx('Reprendre'), function () { wizardSkip(name, x.id, false); });
      else btn(tx('Passer'), function () { wizardSkip(name, x.id, true); });
    }
    if (acts.length) body.appendChild(h('div', { 'class': 'actions', style: 'margin-top:10px' }, acts));
    return body;
  }

  // the K validated on a print: the profile's K, and a pair for the calibration
  function knownKBox(name, p) {
    var kk = p.known_k || {};
    var inp = h('input', { type: 'number', name: 'KNOWN_K', min: 0.001, max: 2, step: 0.001, value: kk.value != null ? kk.value : '',
      placeholder: p.pa && p.pa.k != null ? num(p.pa.k, 4) : '0.040', 'aria-label': tx('K validé à l\'impression') });
    var info = kk.value != null
      ? tx('Validé : ') + num(kk.value, 4) + (kk.measured ? tx(', mesuré ') + num(kk.measured, 4) + ' (' + (kk.measured >= kk.value ? '+' : '') +
          Math.round(100 * (kk.measured - kk.value) / kk.value) + ' %)' : tx(', sans mesure à comparer')) + (kk.date ? tx(', le ') + dateShort(kk.date) : '')
      : tx('Si un test imprimé (pressure advance d\'Orca) ou une pièce donne un meilleur K, saisis-le : il devient le K du profil, et l\'écart avec la mesure sert à recaler les prochaines (Réglages, Recalage du K).');
    return h('div', { 'class': 'sub-block' }, [
      h('div', { 'class': 'sub-title', text: tx('K validé à l\'impression') }),
      h('p', { 'class': 'small muted', text: info }),
      h('div', { 'class': 'actions' }, [inp,
        h('button', { type: 'button', 'class': 'small', text: tx('Enregistrer'), onclick: function () {
          var v = parseFloat(inp.value);
          if (!(v > 0 && v < 2)) { inp.reportValidity(); toast(tx('Donne un K entre 0 et 2.'), true); return; }
          mr.gcode('INDX_AUTO_PA_PROFILE NAME=' + name + ' KNOWN_K=' + v.toFixed(4))
            .then(function () { toast(tx('K validé enregistré')); }).catch(function (e) { toast(e.message, true); });
        } }),
        kk.value != null ? h('button', { type: 'button', 'class': 'small text', text: tx('Effacer'), onclick: function () {
          mr.gcode('INDX_AUTO_PA_PROFILE NAME=' + name + ' CLEAR=KNOWN_K').catch(function (e) { toast(e.message, true); });
        } }) : null])]);
  }

  // Orca's adaptive pressure advance: K measured at several fast flows
  function paModelBox(name, p) {
    var pm = p.pa_model || {};
    var pts = pm.points || [];
    var kids = [h('div', { 'class': 'sub-title', text: tx('PA selon le débit (adaptatif d\'Orca)') })];
    if (pts.length) {
      kids.push(h('p', { 'class': 'small', text: pts.map(function (q) { return num(q.flow, 1) + ' mm³/s : K ' + num(q.k, 4); }).join(' · ') +
        tx(' · accélération ') + Math.round(pm.accel || 0) + (pm.date ? tx(', le ') + dateShort(pm.date) : '') }));
      if (pts.length >= 2 && pts[pts.length - 1].k > pts[0].k * 1.1) {
        kids.push(h('div', { 'class': 'warn-box', text: tx('Le K monte avec le débit, l\'inverse de ce qu\'Orca attend : vérifie l\'extrudeur avant d\'activer le mode adaptatif.') }));
      }
    } else {
      kids.push(h('p', { 'class': 'small muted', text: tx('Le K baisse en général quand le débit monte. Mesuré à 3 ou 4 débits, il remplit le pressure advance adaptatif du profil Orca, qui choisit le K selon le débit de chaque trait.') }));
    }
    kids.push(h('div', { 'class': 'actions' }, [
      h('button', { type: 'button', 'class': 'small', 'data-needs-idle': '1', text: pts.length ? tx('Remesurer') : tx('Mesurer à plusieurs débits'),
        onclick: function () { runPaModel(name, p); } }),
      pts.length ? h('button', { type: 'button', 'class': 'small text', text: tx('Effacer'), onclick: function () {
        mr.gcode('INDX_AUTO_PA_PROFILE NAME=' + name + ' CLEAR=PA_MODEL').catch(function (e) { toast(e.message, true); });
      } }) : null]));
    return h('div', { 'class': 'sub-block' }, kids);
  }
  function runPaModel(name, p) {
    var top = p.flow && p.flow.max_flow ? p.flow.max_flow : 20;
    var dflt = [0.25, 0.5, 0.75, 1].map(function (x) { return Math.round(top * x * 10) / 10; }).join(',');
    var inp = h('input', { type: 'text', name: 'FLOWS', value: dflt, pattern: '^\\s*[0-9.]+(\\s*,\\s*[0-9.]+){1,5}\\s*$' });
    var temp = p.temp ? Math.round(p.temp) : null;
    ask(tx('K à plusieurs débits · ') + name, [
      tx('Une recherche du K par débit rapide, dans l\'air, environ 1 min 30 et 150 à 250 mm de filament chacune. Le K du profil ne change pas ; les points vont dans le profil Orca (pressure advance adaptatif).'),
      h('label', {}, [tx('Débits (mm³/s, de 2 à 6, séparés par des virgules)'), inp]),
      tx('Vérifie : un outil sur la tête, rien sous la buse, le filament chargé.')
    ].concat(headWarnings(name).map(function (w) { return h('p', { 'class': 'warn', text: w }); })), tx('Lancer')).then(function (ok) {
      if (!ok) return;
      var script = 'INDX_PA_MODEL FILAMENT=' + name + (temp ? ' TEMP=' + temp : '') + ' FLOWS=' + inp.value.replace(/\s+/g, '');
      running = { kind: 'pa', title: tx('PA selon le débit · ') + name, started: Date.now() };
      $('run-log').innerHTML = '';
      logLine('> ' + script);
      updateStatus();
      window.scrollTo({ top: 0, behavior: 'smooth' });
      mr.gcode(script).then(function () {
        logLine(tx('Terminé.'));
        running = null;
        updateStatus();
        toast(tx('PA selon le débit · ') + name + tx(' : terminé'));
        return loadResults();
      }).catch(function (err) {
        logLine('!! ' + err.message, true);
        running = null;
        updateStatus();
        toast(err.message, true);
      });
    });
  }
  // the outer walls: Orca's "Max external volumetric speed" (recent versions)
  function outerWallText(p) {
    var q = p.flow.external, nz = p.nozzle || 0.4, lh = 0.2;
    var speed = q / ((nz - lh * (1 - Math.PI / 4)) * lh);
    return tx('Parois extérieures : ') + num(q, 1) + tx(' mm³/s conseillés (premiers signes de limite, avant la perte de brillance). Dans les versions récentes d\'Orca : Max external volumetric speed ; sinon, une vitesse de paroi extérieure d\'au plus ') +
      Math.round(speed) + tx(' mm/s en ') + num(lh, 1) + ' × ' + num(nz, 2) + ' mm.';
  }

  // compare a G-code of the printer with profile name
  function checkPicker(name) {
    var files = gcodeFiles.slice(0, 8);
    if (!files.length) return h('p', { 'class': 'muted small', text: tx('Aucun G-code sur l\'imprimante : envoie une pièce tranchée avec ce profil depuis Orca.') });
    var sel = h('select', { name: 'CHECK_FILE', 'aria-label': tx('G-code à comparer') }, files.map(function (f) {
      return h('option', { value: f.path, text: f.path });
    }));
    var lc = st.indx_auto_pa && st.indx_auto_pa.last_check;
    return h('div', {}, [
      h('div', { 'class': 'actions' }, [sel,
        h('button', { type: 'button', 'class': 'primary', text: tx('Comparer'), onclick: function () { runCheck(sel.value, name); } }),
        lc && lc.profile === name ? h('a', { 'class': 'button small text', href: '#orca', text: tx('Voir le détail') }) : null])]);
  }

  // Mesures tab of a filament: the profile's values, its measurements
  function filResults(pane, name, p) {
    var pa = p.pa || {}, fl = p.flow || {}, rr = p.retract || {}, tt = p.temps || {}, fr = p.flow_ratio || {};
    function src(x, manual) { return x.source === 'manuel' ? tx('saisi à la main') : (manual || tx('mesuré')); }
    var rows = [
      [tx('Température'), p.temp ? Math.round(p.temp) + ' °C' + (tt.chosen ? tx(' · testée de ') + (tt.rows || []).map(function (r) { return Math.round(r.temp); }).join(', ') + tx(' °C le ') + dateShort(tt.date) : '') : '–'],
      [tx('Buse'), p.nozzle ? num(p.nozzle, 2) + ' mm' : '–'],
      ['K', pa.k != null ? num(pa.k, 4) + ' · ' + (pa.source === 'impression' ? tx('validé à l\'impression') : src(pa)) + (pa.temp ? tx(' à ') + Math.round(pa.temp) + ' °C' : '') + (pa.date ? tx(', le ') + dateShort(pa.date) : '') : '–'],
      [tx('K selon le débit'), p.pa_model && (p.pa_model.points || []).length ? p.pa_model.points.map(function (q) { return num(q.flow, 1) + ' mm³/s : ' + num(q.k, 4); }).join(' · ') : '–'],
      [tx('Débit max'), fl.max_flow != null ? num(fl.max_flow, 1) + ' mm³/s · ' + src(fl) + (fl.temp ? tx(' à ') + Math.round(fl.temp) + ' °C' : '') + (fl.date ? tx(', le ') + dateShort(fl.date) : '') : '–'],
      [tx('Parois extérieures'), fl.external != null ? num(fl.external, 1) + ' mm³/s' : '–'],
      [tx('Rétraction'), rr.length != null ? num(rr.length, 2) + ' mm' + (rr.speed ? tx(' à ') + Math.round(rr.speed) + ' mm/s' : '') + ' · ' + src(rr, tx('mesurée')) + (rr.date ? tx(', le ') + dateShort(rr.date) : '') : '–'],
      ['Flow ratio', fr.value != null ? num(fr.value, 3) + ' · ' + (fr.source === 'test' ? tx('test imprimé, bloc ') + fr.block : tx('saisi à la main')) + (fr.date ? tx(', le ') + dateShort(fr.date) : '') : '–'],
      [tx('Marque'), p.brand ? brandSummary(p.brand) : tx('aucune')]
    ];
    if (p.note) rows.push([tx('Note'), p.note]);
    var dl = h('dl', { 'class': 'kv' });
    rows.forEach(function (r) { dl.appendChild(h('dt', { text: r[0] })); dl.appendChild(h('dd', { text: r[1] })); });
    pane.appendChild(card(tx('Valeurs du profil'), [h('div', { 'class': 'card-body' }, [dl])],
      [h('div', { 'class': 'grow' }), h('button', { type: 'button', 'class': 'small', text: tx('Modifier'), onclick: function () { editProfile(name); } })]));
    var mine = results.filter(function (r) { return cleanName(r.profile || r.filament) === name; });
    var list = h('div', { 'class': 'card-body flush' });
    if (!mine.length) list.appendChild(h('div', { 'class': 'empty', text: tx('Aucune mesure enregistrée pour ce filament.') }));
    mine.forEach(function (r) { list.appendChild(resultRow(r)); });
    var c2 = card(tx('Mesures de ce filament'), [list]);
    c2.style.marginTop = '16px';
    pane.appendChild(c2);
  }
  function resultRow(r) {
    return h('div', { 'class': 'row link', role: 'button', tabindex: '0', onclick: function () { showResult(r.id); },
      onkeydown: function (ev) { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); showResult(r.id); } } }, [
      h('span', { 'class': 'badge', text: KIND_BADGE[kindOf(r)] }),
      h('div', { 'class': 'grow' }, [h('div', { 'class': 'what', text: label(r) }), h('div', { 'class': 'detail', text: dateOf(r) + (r.tool != null && r.tool >= 0 ? ' · T' + r.tool : '') })]),
      h('b', { text: mainValue(r) })]);
  }

  // Orca tab of a filament: the profile Orca gets, and a check
  function filOrca(pane, name, p) {
    var ctx = orcaCtx();
    ctx.lib = orcaLibCache;
    var o = buildOrca(p, ctx);
    var t = h('table', { 'class': 'orca-rows' }, [h('tr', {}, [tx('Onglet'), tx('Réglage'), tx('Valeur'), tx('D\'où vient la valeur')].map(function (x) { return h('th', { text: x }); }))]);
    o.rows.forEach(function (r) {
      t.appendChild(h('tr', {}, [h('td', { text: tx(r.group) }), h('td', { title: r.key }, [r.label, h('div', { 'class': 'muted small' }, [h('code', { text: r.key })])]),
        h('td', {}, [h('b', { text: String(r.value) })]), h('td', { 'class': 'muted small', text: r.from || '' })]));
    });
    var mem = wizMem(name), sig = orcaSig(p);
    var stateTxt = mem.sig === sig ? tx('à jour (téléchargé le ') + dateShort(mem.sigDate) + ')' : mem.sig ? tx('les mesures ont changé depuis le dernier téléchargement') : tx('pas encore téléchargé');
    pane.appendChild(card(tx('Profil filament Orca'), [h('div', { 'class': 'card-body' }, [
      h('p', { 'class': 'small', text: tx('Profil « ') + o.name + tx(' », parent ') + o.parent.name + tx('. Télécharge-le puis, dans Orca : Fichier, Importer, Importer des configurations.') }),
      h('div', { 'class': 'table-wrap' }, [t]),
      o.notes.length ? h('ul', { 'class': 'small orca-notes' }, o.notes.map(function (x) { return h('li', { text: x }); })) : null])],
      [h('span', { 'class': 'chip' + (mem.sig === sig ? ' ok' : ' todo'), text: stateTxt }), h('div', { 'class': 'grow' }),
        h('button', { type: 'button', 'class': 'primary small', text: tx('Télécharger le .json'), onclick: function () { wizardDownload(name); } })]));
    var lc = st.indx_auto_pa && st.indx_auto_pa.last_check;
    var c2 = card(tx('Vérifier une impression'), [h('div', { 'class': 'card-body' }, [
      h('p', { 'class': 'small muted', text: tx('Compare un G-code tranché avec ce profil à tes mesures : Orca écrit ses réglages à la fin du fichier.') }),
      checkPicker(name),
      lc && lc.profile === name && !lc.error ? h('p', { 'class': 'small ' + (lc.differences ? 'warn' : ''), style: 'margin-top:10px', text: lc.file + tx(' : ') +
        (lc.differences ? lc.differences + tx(' réglage(s) à corriger dans Orca') : tx('Orca imprime avec tes mesures.')) }) : null])]);
    c2.style.marginTop = '16px';
    pane.appendChild(c2);
    if (!orcaLibCache) orcaLibrary().then(function (lib) { orcaLibCache = lib; if (page === 'filaments' && route.sub === 'orca') renderFilaments(); });
  }
  var orcaLibCache = null;

  // ------------------------------------------------------------------ home
  var homeKey = null;
  function renderHomeIfChanged() {
    var key = JSON.stringify([profiles(), loaded(), results.length ? results[0].id : null, results.length,
      st.indx_auto_pa && st.indx_auto_pa.last_check, calData ? calData.v : 0, IapLang.lang, klippyReady(), !!(running || busyState()),
      gcodeFiles.length ? gcodeFiles[0].path : null]);
    if (key === homeKey) return;
    homeKey = key;
    renderHome();
  }
  function renderHome() {
    homeLoaded();
    homeTodo();
    homeResults();
    homeOrca();
    updateIdleButtons();
  }
  function ring(done, all) {
    var NS = 'http://www.w3.org/2000/svg', R = 34, C = 2 * Math.PI * R;
    var svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('viewBox', '0 0 84 84');
    svg.setAttribute('class', 'ring');
    svg.setAttribute('role', 'img');
    svg.setAttribute('aria-label', done + tx(' étapes sur ') + all);
    svg.innerHTML = '<circle class="bg" cx="42" cy="42" r="' + R + '"/><circle class="fg" cx="42" cy="42" r="' + R +
      '" stroke-dasharray="' + (C * done / all).toFixed(1) + ' ' + C.toFixed(1) + '"/><text x="42" y="42">' + done + '/' + all + '</text>';
    return svg;
  }
  function homeLoaded() {
    var box = $('home-loaded');
    box.innerHTML = '';
    var l = loaded();
    if (!l.material) {
      box.appendChild(h('p', { 'class': 'muted', text: l.tool != null ? tx("L'INDX ne connaît pas de filament chargé dans T") + l.tool + '.' : tx("L'INDX n'indique pas de filament chargé.") }));
      box.appendChild(h('a', { 'class': 'button', href: '#filaments', text: tx('Filaments') }));
      return;
    }
    var bits = ['T' + l.tool, l.nozzle ? tx('buse ') + num(l.nozzle, 2) + ' mm' : null, l.temp ? Math.round(l.temp) + ' °C' : null, l.name || null].filter(Boolean).join(' · ');
    var name = headProfile();
    if (!name) {
      box.appendChild(h('div', { 'class': 'loaded-name', text: l.material }));
      box.appendChild(h('div', { 'class': 'muted small', text: bits }));
      box.appendChild(h('p', { 'class': 'next-step', text: tx('Pas encore de profil pour ce filament : ses mesures commencent par là.') }));
      box.appendChild(h('button', { type: 'button', 'class': 'primary', text: tx('Créer le profil'), onclick: function () { createProfile(l.material); } }));
      return;
    }
    var p = profiles()[name];
    var steps = stepsOf(name), pr = progressOf(steps), cur = wizardCurrent(steps);
    var pa = p.pa || {}, fl = p.flow || {}, rr = p.retract || {}, fr = p.flow_ratio || {};
    var vals = [pa.k != null ? 'K ' + num(pa.k, 4) : null, fl.max_flow != null ? num(fl.max_flow, 1) + ' mm³/s' : null,
      rr.length != null ? tx('rétraction ') + num(rr.length, 2) + ' mm' : null, fr.value != null ? 'flow ratio ' + num(fr.value, 3) : null].filter(Boolean);
    box.appendChild(h('div', { 'class': 'loaded-box' }, [ring(pr.done, pr.all), h('div', { 'class': 'grow' }, [
      h('div', { 'class': 'loaded-name', text: name }),
      h('div', { 'class': 'muted small', text: bits }),
      h('p', { 'class': 'next-step' }, cur < 0 ? [h('span', { 'class': 'wiz-done', text: tx('Profil prêt.') })]
        : [tx('Prochaine étape : '), h('b', { text: steps[cur].id === 'ident' ? tx('compléter le profil') : steps[cur].title })]),
      vals.length ? h('div', { 'class': 'small', text: vals.join(' · ') }) : null])]));
    box.appendChild(h('div', { 'class': 'actions', style: 'margin-top:12px' }, [
      h('a', { 'class': 'button primary', href: '#filaments/' + encodeURIComponent(name), text: cur < 0 ? tx('Ouvrir le filament') : tx('Continuer la calibration') }),
      pa.k != null ? h('button', { type: 'button', 'data-needs-idle': '1', text: tx('Appliquer K'), onclick: function () { useProfile(name); } }) : null]));
  }
  function homeTodo() {
    var box = $('home-todo');
    box.innerHTML = '';
    var rows = [];
    if (calData) {
      var model = buildCalib({ objects: calData.objects, status: calData.status, autopa: st.indx_auto_pa || {} });
      if (model.pending) rows.push({ what: 'SAVE_CONFIG', detail: tx('des valeurs calibrées attendent SAVE_CONFIG'), state: 'todo', where: 'printer' });
      model.groups.filter(function (g) { return !g.filaments; }).forEach(function (g) {
        g.rows.forEach(function (r) {
          if (r.state === 'todo' || r.state === 'redo' || r.state === 'stop') rows.push({ what: r.label, detail: g.title, state: r.state, where: 'printer' });
        });
      });
    }
    var head = headProfile();
    Object.keys(profiles()).sort(function (a, b) { return ((b === head) - (a === head)) || (a < b ? -1 : 1); }).forEach(function (n) {
      var x = firstTodo(stepsOf(n));
      if (x) rows.push({ what: n + ' · ' + x.title, detail: x.summary, state: x.state, where: 'filament', name: n });
    });
    var nb = rows.length;
    $('home-todo-count').textContent = nb ? String(nb) : '';
    $('home-todo-count').className = 'chip' + (nb ? ' todo' : '');
    if (!nb) { box.appendChild(h('div', { 'class': 'empty', text: calData ? tx('Rien à faire : tout est calibré.') : tx('Lecture…') })); return; }
    rows.slice(0, 7).forEach(function (r) {
      box.appendChild(h('div', { 'class': 'row' }, [
        h('span', { 'class': 'state ' + (r.state === 'stop' ? 'stop' : 'todo'), text: r.state === 'redo' ? tx('à refaire') : r.state === 'stop' ? tx('bloqué') : tx('à faire') }),
        h('div', { 'class': 'grow' }, [h('div', { 'class': 'what', text: r.what }), r.detail ? h('div', { 'class': 'detail', text: r.detail }) : null]),
        h('a', { 'class': 'button small', href: r.where === 'printer' ? '#printer' : '#filaments/' + encodeURIComponent(r.name), text: tx('Ouvrir') })]));
    });
    if (nb > 7) box.appendChild(h('div', { 'class': 'row muted small', text: '+ ' + (nb - 7) + tx(' autres') }));
  }
  function homeResults() {
    var box = $('home-results');
    box.innerHTML = '';
    if (!results.length) { box.appendChild(h('div', { 'class': 'empty', text: tx('Aucune mesure enregistrée pour l\'instant.') })); return; }
    results.slice(0, 5).forEach(function (r) { box.appendChild(resultRow(r)); });
  }
  function homeOrca() {
    var box = $('home-orca');
    box.innerHTML = '';
    var c = st.indx_auto_pa && st.indx_auto_pa.last_check;
    if (c && c.file && !c.error) {
      box.appendChild(h('p', {}, [h('b', { text: c.file }), h('br'), c.profile ? tx('Comparé au profil ') + c.profile : tx('Pas de profil Auto PA pour ce filament.')]));
      if (c.profile) box.appendChild(h('span', { 'class': 'chip ' + (c.differences ? 'todo' : 'ok'), text: c.differences ? c.differences + tx(' réglage(s) à corriger dans Orca') : tx('Orca imprime avec tes mesures.') }));
      return;
    }
    box.appendChild(h('p', { 'class': 'muted', text: tx('Compare le dernier G-code envoyé par Orca à tes mesures : l\'outil lit les réglages qu\'Orca écrit à la fin du fichier.') }));
    if (gcodeFiles.length) {
      box.appendChild(h('button', { type: 'button', text: tx('Comparer ') + gcodeFiles[0].path, onclick: function () { runCheck(gcodeFiles[0].path); go('orca'); } }));
    }
  }

  // ------------------------------------------------------------- settings
  function renderSettings() {
    function seg(box, items, cur, fn, attr) {
      box.innerHTML = '';
      items.forEach(function (x) {
        var b = h('button', { type: 'button', 'class': 'seg-btn', 'aria-pressed': x[0] === cur ? 'true' : 'false', text: x[1], onclick: function () { fn(x[0]); } });
        b.setAttribute(attr, x[0]);
        box.appendChild(b);
      });
    }
    seg($('set-lang'), [['fr', 'Français'], ['en', 'English']], IapLang.lang, function (l) { if (l !== IapLang.lang) IapLang.set(l, mr); }, 'data-lang');
    seg($('set-theme'), [['mainsail', tx('Comme Mainsail')], ['dark', tx('Sombre')], ['light', tx('Clair')]], IapTheme.pref,
      function (t) { IapTheme.set(t); renderSettings(); }, 'data-theme');
    var ms = IapTheme.ms || {};
    $('set-theme-hint').textContent = (IapTheme.pref === 'mainsail'
      ? tx('Le mode et la couleur principale choisis dans Mainsail : ') + (ms.mode === 'light' ? tx('clair') : tx('sombre'))
      : tx('La couleur principale reste celle de Mainsail')) + ', ' + (ms.primary || '#2196f3') + '.';
    var d = (st.indx_auto_pa && st.indx_auto_pa.defaults) || {};
    var rows = [['Pressure advance', null, 1], [tx('K de départ'), d.kstart], [tx('K max'), d.kend], [tx('Pas de K'), d.kstep], [tx('Cycles par K'), d.cycles],
      [tx('Recherche du K'), d.mode == null ? null : (d.mode === 'grid' ? tx('toute la plage') : tx('resserrée (moins de K)'))],
      [tx('Débit rapide (mm³/s)'), d.vfr], [tx('Débit lent (mm³/s)'), d.vfr_low], [tx('Appliquer le K trouvé'), d.apply == null ? null : (d.apply !== false ? tx('oui') : tx('non'))],
      [tx('Débit max'), null, 1], [tx('Débit mini (mm³/s)'), d.flow_min], [tx('Débit maxi (mm³/s)'), d.flow_max], [tx('Pas (mm³/s)'), d.flow_step],
      [tx("Durée d'un palier (s)"), d.flow_dwell], [tx('Ventilateur (%)'), d.flow_fan != null ? Math.round(d.flow_fan) : null],
      [tx('Marge (%)'), d.flow_derate != null ? Math.round(100 * d.flow_derate) : null]];
    var t = h('table', {});
    rows.forEach(function (r) {
      t.appendChild(r[2] ? h('tr', {}, [h('th', { colspan: '2', style: 'text-align:left;padding-top:10px', text: r[0] })])
        : h('tr', {}, [h('td', { text: r[0] }), h('td', { text: r[1] == null ? '–' : String(r[1]) })]));
    });
    renderCalibCard();
    var box = $('set-defaults');
    box.innerHTML = '';
    box.appendChild(h('p', { 'class': 'small muted', text: tx('Les valeurs par défaut des mesures, quand un champ reste vide. À changer dans [indx_auto_pa] (indx_auto_pa.cfg), puis redémarrer Klipper.') }));
    box.appendChild(h('div', { 'class': 'table-wrap' }, [t]));
    box.appendChild(h('p', { 'class': 'small muted', style: 'margin-top:10px' }, [tx('Mesures et profils enregistrés dans '), h('code', { text: 'config/' + resultsPath() })]));
  }

  // the measured K calibrated on K validated by printing
  function renderCalibCard() {
    var box = $('set-calib');
    if (!box) return;
    box.innerHTML = '';
    var c = (st.indx_auto_pa && st.indx_auto_pa.calibration) || { n: 0 };
    box.appendChild(h('p', { 'class': 'small muted', text: tx('Chaque K validé à l\'impression (étape Pressure advance d\'un filament) est comparé à la mesure faite juste avant. Activé, le recalage corrige les prochaines mesures d\'après ces écarts : avec un seul K validé, un facteur ; à partir de deux, les estimateurs qui suivent le mieux tes impressions comptent le plus.') }));
    var on = !!c.enabled;
    var seg = h('div', { 'class': 'seg', id: 'set-calib-on', role: 'group', 'aria-label': tx('Recalage') });
    [[1, tx('Activé')], [0, tx('Désactivé')]].forEach(function (x) {
      seg.appendChild(h('button', { type: 'button', 'class': 'seg-btn', 'data-on': String(x[0]), 'aria-pressed': (!!x[0] === on) ? 'true' : 'false', text: x[1],
        onclick: function () {
          if (!!x[0] === on) return;
          mr.gcode('INDX_AUTO_PA_CALIBRATE ENABLE=' + x[0]).catch(function (e) { toast(e.message, true); });
        } }));
    });
    box.appendChild(h('div', { 'class': 'set-row' }, [h('div', {}, [h('b', { text: tx('Recalage des mesures') }),
      h('div', { 'class': 'muted small', text: c.n ? c.n + tx(' K validé(s) ; écart médian ') + Math.round(100 * (c.err_before || 0)) + tx(' % avant, ') +
        Math.round(100 * (c.err_after || 0)) + tx(' % après recalage') : tx('aucun K validé pour l\'instant') })]), seg]));
    if (c.n) {
      var t = h('table', {}, [h('tr', {}, [tx('Profil'), tx('validé'), tx('mesuré'), tx('recalé')].map(function (x) { return h('th', { text: x }); }))]);
      (c.pairs || []).forEach(function (r) {
        t.appendChild(h('tr', {}, [h('td', { text: r.name }), h('td', { text: num(r.known, 4) }), h('td', { text: num(r.measured, 4) }), h('td', { text: num(r.calibrated, 4) })]));
      });
      box.appendChild(h('div', { 'class': 'table-wrap' }, [t]));
      box.appendChild(h('p', { 'class': 'small muted', style: 'margin-top:8px', text: c.mode === 'weighted'
        ? tx('Poids des estimateurs : ') + Object.keys(c.weights || {}).sort(function (a, b) { return c.weights[b] - c.weights[a]; }).map(function (e) {
            return e + ' ×' + num(c.scales[e], 2) + ' (' + Math.round(100 * c.errors[e]) + ' %)'; }).join(', ')
        : tx('Facteur appliqué au K mesuré : ×') + num(c.scale, 2) }));
    }
    box.appendChild(h('div', { 'class': 'actions', style: 'margin-top:10px' }, [
      h('button', { type: 'button', 'class': 'small', 'data-needs-idle': '1', id: 'btn-reanalyse-all', text: tx('Réanalyser toutes les mesures'),
        onclick: function () {
          ask(tx('Réanalyser toutes les mesures de pressure advance ?'), [tx('Les captures enregistrées sont analysées à nouveau, sans rien extruder, avec les estimateurs actuels et le recalage s\'il est activé. Le K des profils qui viennent de ces mesures est mis à jour (pas un K saisi ou validé à la main).')], tx('Réanalyser'))
            .then(function (ok) {
              if (!ok) return;
              mr.gcode('INDX_AUTO_PA_REANALYSE ALL=1 PROFILES=1').then(function () { toast(tx('Mesures réanalysées')); return loadResults(); })
                .catch(function (e) { toast(e.message, true); });
            });
        } })]));
    updateIdleButtons();
  }

  // ----------------------------------------- flow ratio test start / end
  // Orca page: what the printed flow ratio test starts and ends with, as
  // INDX_FLOW_RATIO_TEST INFO=1 reports it; pasted text is kept in
  // config/<results>/orca_start.gcode and orca_end.gcode
  function loadFtGcode() {
    var box = $('ft-gcode-box');
    if (!klippyReady() || st.indx_auto_pa === null) { box.innerHTML = ''; box.appendChild(h('p', { 'class': 'muted small', text: tx('Klipper n’est pas prêt.') })); return; }
    var name = headProfile() || Object.keys(profiles()).sort()[0] || loaded().material || 'PLA';
    var nonce = String(Date.now());
    mr.gcode('INDX_FLOW_RATIO_TEST FILAMENT=' + name + ' INFO=1 NONCE=' + nonce).then(function () {
      return waitFor(function () { var f = st.indx_auto_pa && st.indx_auto_pa.flow_info; return f && f.nonce === nonce ? f : null; }, 5000);
    }).then(function (info) { renderFtGcode(info || {}); })
      .catch(function (e) { box.innerHTML = ''; box.appendChild(h('p', { 'class': 'small warn', text: e.message })); });
  }
  function renderFtGcode(info) {
    var box = $('ft-gcode-box');
    box.innerHTML = '';
    var isOpt = info.start_source === 'option';
    var startTa = h('textarea', { id: 'ft-start', name: 'FT_START', rows: 4, spellcheck: 'false', 'class': 'gcode' });
    var endTa = h('textarea', { id: 'ft-end', name: 'FT_END', rows: 2, spellcheck: 'false', 'class': 'gcode' });
    startTa.value = info.start || '';
    endTa.value = info.end || '';
    if (isOpt) { startTa.readOnly = true; endTa.readOnly = true; }
    box.appendChild(h('p', { 'class': 'small muted', text: isOpt
      ? tx('Ils viennent des options flow_test_start et flow_test_end de [indx_auto_pa], qui passent devant.')
      : tx('Le test imprimé commence et finit comme tes impressions. Copie-les depuis Orca : Réglages de l\'imprimante, G-code machine, « G-code de démarrage » et « G-code de fin », tels quels, avec leurs variables. Ce que tu colles ici est gardé et passe devant le dernier G-code d\'Orca.') }));
    box.appendChild(h('label', {}, [tx('Démarrage (') + srcText(info.start_source) + ')', startTa]));
    box.appendChild(h('label', { style: 'margin-top:8px' }, [tx('Fin (') + srcText(info.end_source) + ')', endTa]));
    if (isOpt) return;
    function save(s, e, msg) {
      Promise.all([mr.upload(resultsPath(), 'orca_start.gcode', s), mr.upload(resultsPath(), 'orca_end.gcode', e)])
        .then(function () { toast(msg); loadFtGcode(); }).catch(function (err) { toast(err.message, true); });
    }
    box.appendChild(h('div', { 'class': 'actions', style: 'margin-top:10px' }, [
      h('button', { type: 'button', 'class': 'primary', id: 'btn-ft-save', text: tx('Enregistrer'), onclick: function () {
        if (!startTa.value.trim()) { toast(tx('Le G-code de démarrage est vide.'), true); return; }
        save(startTa.value.trim(), endTa.value.trim(), tx('G-code du test enregistré'));
      } }),
      info.pasted ? h('button', { type: 'button', id: 'btn-ft-reset', text: tx('Reprendre le dernier G-code d\'Orca'),
        onclick: function () { save('', '', tx('Le test reprend le dernier G-code d\'Orca')); } }) : null]));
  }

  // "save into the profile" on a saved measurement
  function profileButton(r, what, value) {
    var name = cleanName(r.profile || r.filament);
    if (!name || value == null) return null;
    var label = what === 'K' ? 'K ' + num(value, 4) : num(value, 1) + ' mm³/s';
    return h('button', { type: 'button', 'class': 'small', 'data-needs-idle': '1', text: tx('Mettre dans le profil ') + name,
      onclick: function () {
        ask(tx('Mettre ') + label + tx(' dans le profil ') + name + tx(' ?'), [tx('Remplace la valeur du profil par celle de cette mesure.')], tx('Enregistrer'))
          .then(function (ok) {
            if (!ok) return;
            mr.gcode('INDX_AUTO_PA_PROFILE NAME=' + name + ' ' + what + '=' + (what === 'K' ? num(value, 5) : num(value, 2)) +
                     (r.temp ? ' TEMP=' + Math.round(r.temp) : ''))
              .then(function () { toast(tx('Profil ') + name + tx(' : ') + label); })
              .catch(function (e) { toast(e.message, true); });
          });
      } });
  }


  // ------------------------------------------------------------ Orca export
  // A filament profile for OrcaSlicer from an Auto PA profile: what was
  // measured (temperature, K, max flow, retraction) and the part fan of the
  // material family, converted to what the slicer must send for the fan's
  // min_power (Kalico) or off_below (Klipper). buildOrca() is pure: data in,
  // {name, file, json, rows, notes} out. Orca cannot be reached from here:
  // the file is imported in Orca (File, Import, Import Configs).
  var ORCA_VERSION = '2.3.0.0';
  // real fan power wanted (0-1), per material family. short: layers shorter
  // than layer_time seconds; always: keep the fan on at min between layers.
  var ORCA_FAMILIES = {
    PLA:  { type: 'PLA',  inherits: 'Generic PLA @System',  min: 0.60, max: 1.00, layer_time: 100, overhang: 1.00, iface: 1.00, first_off: 1, always: 1 },
    PETG: { type: 'PETG', inherits: 'Generic PETG @System', min: 0.25, max: 0.45, layer_time: 30,  overhang: 0.80, iface: 0.80, first_off: 1, always: 1 },
    TPU:  { type: 'TPU',  inherits: 'Generic TPU @System',  min: 0.30, max: 0.60, layer_time: 100, overhang: 0.80, iface: 0.60, first_off: 1, always: 1 },
    // enclosure materials: no fan on normal layers (layer adhesion), some on
    // short layers, overhangs, bridges and support interfaces only
    ABS:  { type: 'ABS',  inherits: 'Generic ABS @System',  min: 0.30, max: 0.30, layer_time: 15,  overhang: 0.50, iface: 0.60, first_off: 3, always: 0, hot: 1 },
    ASA:  { type: 'ASA',  inherits: 'Generic ASA @System',  min: 0.30, max: 0.30, layer_time: 15,  overhang: 0.50, iface: 0.60, first_off: 3, always: 0, hot: 1 },
    PC:   { type: 'PC',   inherits: 'Generic PC @System',   min: 0.20, max: 0.20, layer_time: 15,  overhang: 0.40, iface: 0.50, first_off: 3, always: 0, hot: 1 },
    PA:   { type: 'PA',   inherits: 'Generic PA @System',   min: 0.20, max: 0.20, layer_time: 15,  overhang: 0.40, iface: 0.50, first_off: 3, always: 0, hot: 1 }
  };
  function orcaFamily(material) {
    var m = String(material || '').toUpperCase();
    if (/^(PETG|PET|PCTG|COPE)/.test(m)) return 'PETG';
    if (/^PLA/.test(m)) return 'PLA';
    if (/^(TPU|TPE|FLEX)/.test(m)) return 'TPU';
    if (/^(ASA)/.test(m)) return 'ASA';
    if (/^(ABS|HIPS)/.test(m)) return 'ABS';
    if (/^PC/.test(m)) return 'PC';
    if (/^(PA|NYLON)/.test(m)) return 'PA';
    return null;
  }
  // how the printer turns the slicer's fan value into power. Kalico scales a
  // non-zero value between min_power and max_power; Klipper multiplies by
  // max_power and switches off below off_below.
  function fanModel(fanCfg) {
    var f = fanCfg || {};
    var max = parseFloat(f.max_power);
    max = isFinite(max) && max > 0 ? max : 1.0;
    // Kalico reads min_power (null when not set; off_below then counts as it)
    if ('min_power' in f) {
      var mn = parseFloat(f.min_power != null ? f.min_power : f.off_below);
      return { kind: 'kalico', min: isFinite(mn) ? mn : 0, max: max, known: true };
    }
    var off = parseFloat(f.off_below);
    return { kind: 'klipper', off: isFinite(off) ? off : 0, max: max, known: fanCfg != null };
  }
  function realFan(pct, fm) {          // slicer % -> real power 0-1
    var v = pct / 100;
    if (v <= 0) return 0;
    if (fm.kind === 'kalico') return Math.min(fm.max, v * (fm.max - fm.min) + fm.min);
    return v < fm.off ? 0 : Math.min(fm.max, v * fm.max);
  }
  function slicerFan(real, fm) {       // real power 0-1 -> slicer % (integer)
    if (!(real > 0)) return 0;
    var v = fm.kind === 'kalico' ? (real - fm.min) / (fm.max - fm.min || 1) : real / fm.max;
    if (fm.kind === 'klipper') v = Math.max(v, fm.off);
    return Math.max(1, Math.min(100, Math.round(100 * v + 1e-6)));
  }
  function orcaFileName(name) { return name.replace(/[^A-Za-z0-9 ._-]/g, '_') + '.json'; }

  function buildOrca(p, ctx) {
    ctx = ctx || {};
    var fam = orcaFamily(p.material || p.name);
    var F = fam ? ORCA_FAMILIES[fam] : null;
    var fm = fanModel(ctx.fan);
    var base = ctx.base || null;            // the user's own Orca preset, to correct
    var name = base && base.name ? String(base.name)
      : p.name + ' INDX Auto PA' + (p.nozzle && Math.abs(p.nozzle - 0.4) > 1e-6 ? ' ' + p.nozzle : '');
    var br = p.brand || {}, preset = ctx.preset || null;
    var lib = (ctx.lib && ctx.lib.names) || null;
    // the parent: the brand's own Orca profile, else the one the Open
    // Filament Database picked (a refined generic), else the family's generic
    var parents = orcaParents(p, ctx);
    var parent = (ctx.parent && parents.filter(function (x) { return x.name === ctx.parent; })[0]) || parents[0];
    // a user preset, as Orca writes its own: no type, setting_id,
    // instantiation or compatible_printers (those mark a system profile and
    // the import is refused)
    var rows = [], notes = [], json = {
      name: name, from: 'User', inherits: parent.name, is_custom_defined: '0',
      filament_settings_id: [name], version: ORCA_VERSION,
      filament_extruder_variant: ['Direct Drive Standard']
    };
    function set(group, label, keys, value, from) {
      keys = Array.isArray(keys) ? keys : [keys];
      var before = base && base[keys[0]] != null ? (Array.isArray(base[keys[0]]) ? base[keys[0]][0] : base[keys[0]]) : null;
      keys.forEach(function (k) { json[k] = [String(value)]; });
      rows.push({ group: group, label: label, key: keys.join(', '), value: value, from: from, before: before });
    }
    if (base) {
      // start from the user's preset: every setting kept, the measured ones
      // and the fan corrected below; same name, so the import replaces it
      Object.keys(base).forEach(function (k) {
        if (['type', 'instantiation', 'compatible_printers', 'setting_id', 'filament_id'].indexOf(k) < 0) json[k] = base[k];
      });
      json.name = name; json.from = 'User'; json.is_custom_defined = '0';
      json.filament_settings_id = [name]; json.inherits = parent.name;
      notes.unshift(tx('Ton profil Orca « ') + name + tx(' » corrigé : même nom, l\'import le remplace (Orca demande confirmation). Ses autres réglages ne changent pas.'));
    }
    // the manufacturer's values from the Open Filament Database first: what
    // was measured here goes over them
    var who = [br.brand, br.product].filter(Boolean).join(' ');
    if (preset && !base) {
      Object.keys(preset).forEach(function (k) {
        if (OFD_ENVELOPE.indexOf(k) < 0) json[k] = preset[k];
      });
      if (preset.filament_vendor) rows.push({ group: tx('Filament'), label: tx('Marque'), key: 'filament_vendor', value: preset.filament_vendor[0], from: tx('Open Filament Database') });
      if (preset.filament_density) rows.push({ group: tx('Filament'), label: tx('Densité (g/cm³)'), key: 'filament_density', value: preset.filament_density[0], from: tx('fabricant (Open Filament Database)') });
      if (preset.hot_plate_temp) rows.push({ group: tx('Filament'), label: tx('Plateau (°C)'), key: 'hot_plate_temp, textured_plate_temp, eng_plate_temp', value: preset.hot_plate_temp[0], from: tx('fabricant') + (br.bed_min != null ? ', ' + br.bed_min + '-' + br.bed_max + ' °C' : '') });
      if (preset.chamber_temperature) rows.push({ group: tx('Filament'), label: tx('Enceinte (°C)'), key: 'chamber_temperature', value: preset.chamber_temperature[0], from: tx('fabricant') });
    } else if (br.brand && !base) {
      json.filament_vendor = [br.brand];
      if (br.density) set(tx('Filament'), tx('Densité (g/cm³)'), 'filament_density', br.density, tx('fabricant (enregistrée dans le profil)'));
      if (ctx.presetError) notes.push(tx('Open Filament Database injoignable (') + ctx.presetError + tx(') : seules la marque et la densité enregistrées sont reprises.'));
    }
    if (!json.filament_type) json.filament_type = [F ? F.type : (cleanName(p.material) || 'PLA')];
    if (!F) notes.push(tx('Matériau ') + (p.material || p.name) + tx(' non reconnu : le ventilateur n\'est pas réglé. Vérifie le profil parent dans Orca.'));

    // temperature
    var pa = p.pa || {}, fl = p.flow || {}, rt = p.retract || {}, tt = p.temps || {};
    var temp = p.temp || pa.temp || fl.temp;
    if (temp) {
      temp = Math.round(temp);
      var warn = rangeWarn(p, temp);
      set(tx('Filament'), tx('Température de buse (et première couche)'), ['nozzle_temperature', 'nozzle_temperature_initial_layer'], temp,
          (tt.chosen ? tx('choisie par INDX_FLOW_TEMPS (') + (tt.rows || []).map(function (r) { return Math.round(r.temp); }).join(', ') + ' °C)' : tx('température du profil')) +
          (br.temp_min != null && br.temp_max != null ? (warn ? tx(' ; HORS de la plage du fabricant ') : tx(' ; fabricant ')) + br.temp_min + '-' + br.temp_max + ' °C' : ''));
      json.nozzle_temperature_range_low = [String(br.temp_min != null ? Math.min(br.temp_min, temp) : temp - 15)];
      json.nozzle_temperature_range_high = [String(br.temp_max != null ? Math.max(br.temp_max, temp) : temp + 15)];
      if (warn) notes.push(tx('Attention : ') + warn + tx('. La mesure dit que ça fond bien, mais le fabricant ne garantit plus rien (couleur, odeur, tenue). Vérifie sur une pièce.'));
    } else if (preset && preset.nozzle_temperature) {
      notes.push(tx('Pas de température mesurée : celle du fabricant (') + preset.nozzle_temperature[0] + tx(' °C) est reprise. Lance INDX_FLOW_TEMPS pour la choisir sur ta buse.'));
    } else {
      notes.push(tx('Pas de température dans le profil : Orca garde celle du profil parent.'));
    }
    // pressure advance
    if (pa.k != null) {
      set(tx('Filament'), tx('Pressure advance (activé)'), 'enable_pressure_advance', 1, '');
      set(tx('Filament'), 'Pressure advance K', 'pressure_advance', +pa.k.toFixed(4),
          (pa.source === 'manuel' ? tx('saisi à la main') : pa.source === 'impression' ? tx('validé à l\'impression') : tx('mesuré')) + (pa.temp ? tx(' à ') + Math.round(pa.temp) + ' °C' : '') + (pa.date ? tx(' le ') + dateShort(pa.date) : ''));
      var pts = (p.pa_model && p.pa_model.points || []).filter(function (q) { return q.k != null; });
      if (pts.length >= 2) {
        var acc = Math.round(p.pa_model.accel || 1000);
        json.adaptive_pressure_advance = ['1'];
        json.adaptive_pressure_advance_model = [pts.map(function (q) { return (+q.k).toFixed(4) + ',' + (+q.flow).toFixed(2) + ',' + acc; }).join('\n')];
        rows.push({ group: tx('Filament'), label: tx('Pressure advance adaptatif'), key: 'adaptive_pressure_advance, adaptive_pressure_advance_model',
          value: pts.map(function (q) { return num(q.k, 4) + ' @ ' + num(q.flow, 1); }).join(' · '),
          from: tx('mesuré à ') + pts.length + tx(' débits') + (p.pa_model.date ? tx(' le ') + dateShort(p.pa_model.date) : '') });
        notes.push(tx('Pressure advance adaptatif : mesuré dans l\'air, à une seule accélération (') + acc + tx(') ; Orca reprend le K selon le débit et le garde pour toutes les accélérations. Le K ci-dessus reste la valeur de secours (changements d\'outil).'));
      } else {
        json.adaptive_pressure_advance = ['0'];
      }
      if (pa.temp && temp && Math.abs(pa.temp - temp) > 2) {
        notes.push(tx('K mesuré à ') + Math.round(pa.temp) + tx(' °C, profil à ') + temp + tx(' °C : le K change avec la température, remesure-le à ') + temp + tx(' °C (bouton Mesurer PA).'));
      }
    } else {
      notes.push(tx('Pas de K mesuré : le pressure advance reste celui du profil parent. Lance Mesurer PA.'));
    }
    // max volumetric speed: 70 % of the melt limit, a margin for walls
    // printed at a steady flow (the plastic leaves cooler near the limit)
    if (fl.max_flow != null) {
      var mv, from;
      if (fl.limit) {
        mv = Math.min(fl.max_flow, 0.7 * fl.limit);
        from = tx('70 % de la limite de fusion ') + num(fl.limit, 1) + ' mm³/s' + (fl.temp ? tx(' mesurée à ') + Math.round(fl.temp) + ' °C' : '');
      } else if (fl.source === 'manuel') {
        mv = fl.max_flow; from = tx('saisi à la main');
      } else {
        mv = 0.82 * fl.max_flow; from = tx('82 % du débit max conseillé ') + num(fl.max_flow, 1) + ' mm³/s';
      }
      set(tx('Filament'), tx('Vitesse volumétrique max (mm³/s)'), 'filament_max_volumetric_speed', Math.round(mv), from);
      if (fl.external != null && fl.external < mv) notes.push(outerWallText(p));
      if (fl.temp && temp && fl.temp < temp - 2) notes.push(tx('Débit max mesuré à ') + Math.round(fl.temp) + tx(' °C, plus froid que le profil : la marge est plus grande à ') + temp + ' °C.');
      if (fl.temp && temp && fl.temp > temp + 2) notes.push(tx('Débit max mesuré à ') + Math.round(fl.temp) + tx(' °C, plus chaud que le profil : remesure-le à ') + temp + tx(' °C, la limite y est plus basse.'));
    } else {
      notes.push(tx('Pas de débit max mesuré : Orca garde celui du profil parent. Lance Mesurer débit.'));
    }
    // retraction (filament overrides)
    if (rt.length != null) {
      set('Remplacements', tx('Longueur de rétraction (mm)'), 'filament_retraction_length', +rt.length.toFixed(2),
          'INDX_RETRACT_TEST' + (rt.temp ? tx(' à ') + Math.round(rt.temp) + ' °C' : ''));
      if (rt.speed) {
        set('Remplacements', tx('Vitesse de rétraction et de réinsertion (mm/s)'), ['filament_retraction_speed', 'filament_deretraction_speed'], Math.round(rt.speed), tx('vitesse du test'));
      }
    }
    // part fan
    var why = null;
    if (F) {
      why = fm.kind === 'kalico'
        ? (fm.min > 0 ? 'min_power ' + fm.min + tx(' : réel = ') + fm.min + ' + ' + (fm.max - fm.min).toFixed(2) + ' × Orca' : tx('sans min_power'))
        : (fm.off > 0 ? 'off_below ' + fm.off : tx('sans off_below'));
      function fan(label, key, real) {
        var v = slicerFan(real, fm);
        set('Refroidissement', label, key, v, real > 0 ? Math.round(100 * realFan(v, fm)) + tx(' % réels') : tx('éteint'));
      }
      fan(tx('Ventilateur min'), 'fan_min_speed', F.min);
      fan(tx('Ventilateur max'), 'fan_max_speed', F.max);
      set('Refroidissement', tx('Ventilateur actif sous ce temps de couche (s)'), 'fan_cooling_layer_time', F.layer_time,
          F.hot ? tx('seulement les couches courtes') : '');
      set('Refroidissement', tx('Garder le ventilateur allumé'), 'reduce_fan_stop_start_freq', F.always,
          F.always ? '' : tx('non : il soufflerait au minimum sur toutes les parois'));
      set('Refroidissement', tx('Pas de ventilateur pour les premières couches'), 'close_fan_the_first_x_layers', F.first_off, '');
      fan(tx('Ventilateur des surplombs et ponts'), 'overhang_fan_speed', F.overhang);
      fan(tx('Ventilateur des interfaces de support'), 'support_material_interface_fan_speed', F.iface);
      if (!fm.known) notes.push(tx('Section [fan] introuvable dans la config de Klipper (onglet Calibrations pas encore chargé ?) : ventilateur calculé sans min_power.'));
      if (F.hot) notes.push(F.type + tx(' : l\'adhésion entre couches demande une enceinte chaude (45 °C et plus). Fais-la attendre par l\'imprimante avec une sonde d\'enceinte (INDX_CHAMBER_SOAK) et garde les portes fermées.'));
    }
    var fr = p.flow_ratio || {};
    if (fr.value != null) {
      set(tx('Filament'), 'Flow ratio', 'filament_flow_ratio', +Number(fr.value).toFixed(4), tx('test d\'Orca, saisi') + (fr.date ? tx(' le ') + dateShort(fr.date) : ''));
    } else {
      notes.push(tx('Flow ratio pas renseigné : fais le test de débit d\'Orca (Calibration, Flow rate) et saisis le résultat avec Modifier.'));
    }
    json.filament_notes = [tx('Profil généré par INDX Auto PA le ') + new Date().toISOString().slice(0, 10) + tx(' depuis le profil ') + p.name + '. ' +
      rows.filter(function (r) { return r.from; }).map(function (r) { return r.label + ' ' + r.value + tx(' : ') + r.from; }).join(tx(' ; ')) + '.'];
    if (parent.why) notes.unshift(tx('Profil parent : ') + parent.name + ' (' + parent.why + ').');
    return { name: name, file: orcaFileName(name), json: json, rows: rows, notes: notes, family: fam,
             fan: F ? why : null, parent: parent, parents: parents };
  }

  // keys of an Open Filament Database preset that are its own, not settings
  var OFD_ENVELOPE = ['name', 'from', 'inherits', 'is_custom_defined', 'filament_settings_id', 'version',
    'filament_notes', 'type', 'instantiation', 'compatible_printers', 'setting_id', 'filament_id'];

  // the parents an export can inherit from, best first
  function orcaParents(p, ctx) {
    var br = p.brand || {}, preset = ctx.preset || null;
    var lib = (ctx.lib && ctx.lib.names) || null;
    var fam = orcaFamily(p.material || p.name);
    var F = fam ? ORCA_FAMILIES[fam] : null;
    var out = [];
    if (ctx.base && ctx.base.inherits) out.push({ name: String(ctx.base.inherits), kind: 'base', why: tx('celui de ton profil Orca') });
    if (br.orca && (!lib || lib.indexOf(br.orca) >= 0) && !out.some(function (x) { return x.name === br.orca; })) {
      out.push({ name: br.orca, kind: 'brand', why: tx('le profil de la marque dans Orca') + (ctx.lib && ctx.lib.orcaslicer ? ' ' + ctx.lib.orcaslicer.replace(/^v/, '') : '') + tx(' ; si l\'import échoue, mets Orca à jour ou choisis le parent générique') });
    }
    if (preset && preset.inherits && !out.some(function (x) { return x.name === preset.inherits; })) out.push({ name: preset.inherits, kind: 'ofd', why: tx('choisi par l\'Open Filament Database pour ce filament') });
    var gen = F ? F.inherits : 'Generic PLA @System';
    if (!out.some(function (x) { return x.name === gen; })) out.push({ name: gen, kind: 'generic', why: '' });
    return out;
  }

  // a sentence when temp is outside the manufacturer's range, else null
  function rangeWarn(p, temp) {
    var b = (p && p.brand) || {};
    if (temp == null || (b.temp_min == null && b.temp_max == null)) return null;
    var who = [b.brand, b.product].filter(Boolean).join(' ') || tx('le fabricant');
    var rng = (b.temp_min != null ? Math.round(b.temp_min) : '?') + '-' + (b.temp_max != null ? Math.round(b.temp_max) : '?') + ' °C';
    if (b.temp_min != null && temp < b.temp_min - 0.5) return Math.round(temp) + tx(' °C est sous la plage de ') + who + ' (' + rng + ')';
    if (b.temp_max != null && temp > b.temp_max + 0.5) return Math.round(temp) + tx(' °C est au-dessus de la plage de ') + who + ' (' + rng + ')';
    return null;
  }

  // ------------------------------------------- Open Filament Database
  // The browser reads it (the printer needs no network): the index of its
  // OrcaSlicer presets to search, then for the filament picked, its preset
  // and its API record (the manufacturer's ranges). ?ofd=<url> in the page
  // address points at another copy (tests, a mirror).
  var OFD_BASE = (function () {
    var m = /[?&]ofd=([^&]+)/.exec(location.search);
    return (m ? decodeURIComponent(m[1]) : 'https://api.openfilamentdatabase.org/').replace(/\/?$/, '/');
  })();
  var ofdIdx = null, orcaLib = null;
  function getJson(url) {
    return fetch(url, { cache: 'no-cache' }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    });
  }
  function ofdIndex() {
    if (!ofdIdx) ofdIdx = getJson(OFD_BASE + 'orcaslicer/index.json').catch(function (e) { ofdIdx = null; throw e; });
    return ofdIdx;
  }
  function orcaLibrary() {
    if (!orcaLib) orcaLib = getJson('orca_library.json').catch(function () { return { names: [] }; });
    return orcaLib;
  }
  function ofdPreset(path) { return getJson(OFD_BASE + 'orcaslicer/' + path); }
  function ofdFilament(path) { return getJson(OFD_BASE + 'api/v1/' + path.replace(/\.json$/, '/index.json')); }
  function norm(v) {
    return String(v || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '')
      .replace(/\+/g, tx(' plus ')).replace(/[^a-z0-9]+/g, ' ').trim();
  }
  // index entries matching every word of q, the best 12
  function ofdSearch(index, q) {
    var words = norm(q).split(' ').filter(Boolean);
    if (!words.length) return [];
    var hits = [];
    ((index && index.profiles) || []).forEach(function (e) {
      var brand = norm(e.brand), text = brand + ' ' + norm(e.filament) + ' ' + norm(e.material);
      var pad = ' ' + text + ' ';
      if (!words.every(function (w) { return text.indexOf(w) >= 0; })) return;
      var score = 0;
      words.forEach(function (w) {
        if (pad.indexOf(' ' + w + ' ') >= 0) score += 2;          // whole word
        if (brand.indexOf(w) === 0) score += 3;                   // the brand
      });
      score -= text.length / 200;                                 // shorter first
      hits.push({ e: e, score: score });
    });
    hits.sort(function (a, b) { return b.score - a.score; });
    return hits.slice(0, 12).map(function (x) { return x.e; });
  }
  // the brand's own profile in Orca's library, if there is one
  function orcaParentFor(entry, fil, lib) {
    var names = (lib && lib.names) || [];
    var byNorm = {};
    names.forEach(function (n) { byNorm[norm(n.replace(/ @System$/, ''))] = n; });
    var ss = (fil && fil.slicer_settings && fil.slicer_settings.orcaslicer) || {};
    var cands = [ss.profile_name, entry.brand + ' ' + entry.filament, entry.brand + ' ' + entry.material + ' ' + entry.filament];
    for (var i = 0; i < cands.length; i++) {
      if (cands[i] && byNorm[norm(cands[i])]) return byNorm[norm(cands[i])];
    }
    return null;
  }
  function numOrNull(v) { v = parseFloat(v); return isFinite(v) ? v : null; }
  // what the profile keeps of a filament picked in the database
  function brandFromOfd(entry, preset, fil, lib) {
    fil = fil || {}; preset = preset || {};
    var first = function (k) { return preset[k] ? numOrNull(preset[k][0]) : null; };
    return {
      brand: entry.brand, product: entry.filament, material: entry.material,
      temp_min: numOrNull(fil.min_print_temperature), temp_max: numOrNull(fil.max_print_temperature),
      bed_min: numOrNull(fil.min_bed_temperature), bed_max: numOrNull(fil.max_bed_temperature),
      density: numOrNull(fil.density) != null ? numOrNull(fil.density) : first('filament_density'),
      ofd: entry.path, orca: orcaParentFor(entry, fil, lib) || '',
      temp: first('nozzle_temperature')
    };
  }
  function brandSummary(b) {
    if (!b) return '';
    var bits = [[b.brand, b.product].filter(Boolean).join(' ')];
    if (b.temp_min != null || b.temp_max != null) bits.push(tx('buse ') + (b.temp_min != null ? b.temp_min : '?') + '-' + (b.temp_max != null ? b.temp_max : '?') + ' °C');
    if (b.bed_min != null || b.bed_max != null) bits.push(tx('plateau ') + (b.bed_min != null ? b.bed_min : '?') + '-' + (b.bed_max != null ? b.bed_max : '?') + ' °C');
    if (b.density) bits.push(tx('densité ') + b.density);
    bits.push(b.orca ? tx('profil Orca de la marque : ') + b.orca : tx('pas de profil de la marque dans Orca'));
    return bits.join(' · ');
  }

  function orcaCtx() {
    var cfg = calData && calData.status && calData.status.configfile && calData.status.configfile.settings;
    return { fan: cfg ? (cfg.fan || null) : null };
  }
  function downloadJson(file, obj) {
    var blob = new Blob([JSON.stringify(obj, null, 4)], { type: 'application/json' });
    var a = h('a', { href: URL.createObjectURL(blob), download: file });
    document.body.appendChild(a);
    a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
  }
  function orcaProfile(n, base) {
    var p = profiles()[n];
    var br = p.brand || {};
    return Promise.all([
      br.ofd && !base ? ofdPreset(br.ofd).catch(function (e) { return { __error: e.message }; }) : null,
      orcaLibrary()
    ]).then(function (got) {
      var ctx = orcaCtx();
      if (got[0] && got[0].__error) ctx.presetError = got[0].__error;
      else ctx.preset = got[0];
      ctx.lib = got[1];
      ctx.base = base || null;
      var box = h('div');
      var o = null;
      function render() {
        o = buildOrca(p, ctx);
        box.innerHTML = '';
        var heads = [tx('Onglet'), tx('Réglage')].concat(base ? [tx('Avant')] : []).concat([tx('Valeur'), tx('D\'où vient la valeur')]);
        var t = h('table', { 'class': 'orca-rows' }, [h('tr', {}, heads.map(function (x) { return h('th', { text: x }); }))]);
        o.rows.forEach(function (r) {
          var changed = base && r.before != null && String(r.before) !== String(r.value);
          t.appendChild(h('tr', {}, [h('td', { text: tx(r.group) }), h('td', { title: r.key }, [r.label, h('div', { 'class': 'muted small' }, [h('code', { text: r.key })])]),
            base ? h('td', { 'class': changed ? 'before' : 'muted', text: r.before == null ? '–' : String(r.before) }) : null,
            h('td', {}, [h('b', { text: String(r.value) })]), h('td', { 'class': 'muted small', text: r.from || '' })]));
        });
        var sel = h('select', { name: 'PARENT', onchange: function () { ctx.parent = sel.value; render(); } },
          o.parents.map(function (x) { return h('option', { value: x.name, selected: x.name === o.parent.name ? 'selected' : null, text: x.name + ({ base: tx(' (ton profil)'), brand: tx(' (marque)'), ofd: tx(' (Open Filament Database)') }[x.kind] || tx(' (générique)')) }); }));
        [h('p', { 'class': 'small', text: tx('Profil filament « ') + o.name + tx(' »') + (br.brand ? ', ' + [br.brand, br.product].filter(Boolean).join(' ') : '') + tx('. Télécharge-le puis, dans Orca : Fichier, Importer, Importer des configurations. Ou recopie ces réglages à la main dans ton profil.') }),
         o.parents.length > 1 ? h('label', { 'class': 'small orca-parent' }, [tx('Profil parent '), sel]) : h('p', { 'class': 'small', text: tx('Profil parent : ') + o.parent.name }),
         o.fan ? h('p', { 'class': 'small muted', text: tx('Ventilateur de pièce ([fan] de Klipper) : ') + o.fan + tx('. Les valeurs Orca ci-dessous donnent les % réels indiqués.') }) : null,
         h('div', { 'class': 'table-wrap' }, [t]),
         o.notes.length ? h('ul', { 'class': 'small orca-notes' }, o.notes.map(function (x) { return h('li', { text: x }); })) : null,
         br.ofd ? h('p', { 'class': 'small muted' }, [tx('Données du fabricant : '), h('a', { href: 'https://openfilamentdatabase.org', target: '_blank', rel: 'noopener', text: tx('Open Filament Database') }), ' (MIT).']) : null
        ].forEach(function (x) { if (x) box.appendChild(x); });
      }
      render();
      $('dlg').classList.add('wide');
      return ask(base ? tx('Corriger « ') + base.name + tx(' »') : tx('Profil Orca : ') + n, [box], tx('Télécharger le .json')).then(function (ok) {
        $('dlg').classList.remove('wide');
        if (ok) { downloadJson(o.file, o.json); toast(o.file + tx(' téléchargé')); }
        return !!ok;
      });
    }).catch(function (e) { toast(e.message, true); return false; });
  }


  // ---------------------------------------------------- Orca settings check
  // INDX_AUTO_PA_CHECK reads a file's slicer settings (a G-code here, or an
  // Orca preset dropped in the page, uploaded to config/indx_auto_pa/orca/)
  // and compares them with the profile; the result comes back in
  // last_check. Dropped presets stay in memory for "Corriger".
  var dropped = {};                  // file name in orca/ -> preset object
  function orcaSafeName(n) { return String(n).replace(/[^A-Za-z0-9 ._+-]/g, '_').slice(0, 80); }
  function runCheck(file, profile) {
    var prof = profile || $('chk-profile').value;
    if (profile) $('chk-profile').value = profile;
    $('chk-result').innerHTML = '';
    $('chk-result').appendChild(h('p', { 'class': 'muted small', text: tx('Lecture de ') + file + '…' }));
    checkWanted = file;
    return mr.gcode('INDX_AUTO_PA_CHECK FILE="' + file.replace(/"/g, '') + '"' + (prof ? ' FILAMENT=' + prof : ''))
      .catch(function (e) { $('chk-result').innerHTML = ''; toast(e.message, true); });
  }
  var checkWanted = null, checkKey = null;
  // the newest G-codes of the printer (not the flow ratio tests written here)
  var gcodeFiles = [];
  function loadGcodes() {
    var box = $('chk-files');
    if (!mr.connected) return;
    mr.call('server.files.list', { root: 'gcodes' }).then(function (files) {
      files = (files || []).filter(function (f) { return /\.(gcode|g|gco)$/i.test(f.path) && !/(^|\/)indx_flow_ratio_/.test(f.path); })
        .sort(function (a, b) { return b.modified - a.modified; }).slice(0, 8);
      gcodeFiles = files;
      box.innerHTML = '';
      if (!files.length) box.appendChild(h('p', { 'class': 'muted small', text: tx('Aucun G-code sur l\'imprimante.') }));
      files.forEach(function (f) {
        box.appendChild(h('div', { 'class': 'chk-file' }, [
          h('span', { 'class': 'name', title: f.path, text: f.path }),
          h('span', { 'class': 'muted small', text: new Date(f.modified * 1000).toLocaleString(IapLang.locale, { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) }),
          h('button', { type: 'button', 'class': 'small', text: tx('Comparer'), onclick: function () { runCheck(f.path); } })]));
      });
      if (page === 'filaments') renderFilamentsIfChanged();
      else if (page === 'home') renderHomeIfChanged();
    }).catch(function (e) { box.innerHTML = ''; box.appendChild(h('p', { 'class': 'small warn', text: e.message })); });
  }
  function addPresets(fileList) {
    Array.prototype.forEach.call(fileList || [], function (file) {
      file.text().then(function (text) {
        var obj;
        try { obj = JSON.parse(text); } catch (e) { throw new Error(file.name + tx(' : pas du JSON')); }
        if (!obj || typeof obj !== 'object' || Array.isArray(obj) || (!obj.name && !obj.filament_settings_id)) throw new Error(file.name + tx(' : pas un profil filament Orca'));
        if (!obj.name) obj.name = [].concat(obj.filament_settings_id)[0];
        var safe = orcaSafeName(obj.name) + '.json';
        dropped[safe] = obj;
        return mr.upload(resultsPath() + '/orca', safe, text).then(function () {
          renderDropped();
          return runCheck('orca/' + safe);
        });
      }).catch(function (e) { toast(e.message, true); });
    });
  }
  function renderDropped() {
    var box = $('chk-presets');
    box.innerHTML = '';
    Object.keys(dropped).sort().forEach(function (safe) {
      box.appendChild(h('div', { 'class': 'chk-file' }, [
        h('span', { 'class': 'name', text: dropped[safe].name }),
        h('span', { 'class': 'muted small', text: [].concat(dropped[safe].inherits || [])[0] || '' }),
        h('button', { type: 'button', 'class': 'small', text: tx('Comparer'), onclick: function () { runCheck('orca/' + safe); } })]));
    });
  }
  var STATE_TXT = { ok: 'ok', low: tx('marge'), diff: tx('à changer'), high: tx('à changer'), range: tx('attention') };
  function renderCheck(force) {
    if (force) checkKey = null;
    var c = st.indx_auto_pa && st.indx_auto_pa.last_check;
    var key = JSON.stringify(c || null);
    if (key === checkKey) return;
    checkKey = key;
    var box = $('chk-result');
    box.innerHTML = '';
    if (!c || !c.file) return;
    if (c.error) { box.appendChild(h('p', { 'class': 'small warn', text: c.error })); return; }
    var head = h('p', { 'class': 'small' }, [
      h('b', { text: c.file }), tx(' : '), c.orca_profile ? tx('profil filament Orca « ') + c.orca_profile + tx(' »') : tx('profil Orca inconnu'),
      c.slicer ? ' (' + c.slicer + ')' : '', c.printer_profile ? tx(', imprimante « ') + c.printer_profile + tx(' »') : '',
      h('br'), c.profile ? tx('Comparé au profil Auto PA ') + c.profile + ' (' + c.why + ').' : tx('Pas de profil Auto PA pour ce filament (') + (c.filament_type || tx('type inconnu')) + tx(') : choisis-en un dans la liste ou mesure-le.')]);
    box.appendChild(head);
    if (!c.profile) return;
    if (!c.rows || !c.rows.length) { box.appendChild(h('p', { 'class': 'muted small', text: tx('Rien de mesuré à comparer dans ce profil.') })); return; }
    var t = h('table', { 'class': 'orca-rows' }, [h('tr', {}, [tx('Réglage'), 'Orca', tx('Mesuré'), tx('État'), tx('À faire dans Orca')].map(function (x) { return h('th', { text: x }); }))]);
    c.rows.forEach(function (r) {
      var u = r.unit ? ' ' + r.unit : '';
      t.appendChild(h('tr', {}, [h('td', { text: r.label }), h('td', { text: r.orca + u }), h('td', {}, [h('b', { text: r.measured + u })]),
        h('td', {}, [h('span', { 'class': 'chk-state ' + r.state, text: STATE_TXT[r.state] || r.state })]),
        h('td', { 'class': 'small', text: r.advice || '' })]));
    });
    box.appendChild(h('div', { 'class': 'table-wrap' }, [t]));
    var safe = c.kind === 'preset' ? c.file : null;
    var actions = [];
    if (safe && dropped[safe] && profiles()[c.profile]) {
      actions.push(h('button', { type: 'button', 'class': 'primary', text: tx('Corriger « ') + dropped[safe].name + tx(' »'),
        onclick: function () { orcaProfile(c.profile, dropped[safe]); } }));
    }
    if (profiles()[c.profile]) {
      actions.push(h('button', { type: 'button', text: tx('Profil Orca ') + c.profile + ' INDX Auto PA',
        onclick: function () { orcaProfile(c.profile); } }));
    }
    box.appendChild(h('p', { 'class': 'small ' + (c.differences ? 'warn' : 'muted'), text: c.differences
      ? c.differences + tx(' réglage') + (c.differences > 1 ? 's' : '') + tx(' à corriger dans Orca') + (safe && dropped[safe] ? tx(' : « Corriger » télécharge ton profil avec les valeurs mesurées.') : tx(' : corrige ton profil Orca à la main, ou importe le profil Auto PA.'))
      : tx('Orca imprime avec tes mesures.') }));
    if (actions.length) box.appendChild(h('div', { 'class': 'actions' }, actions));
  }
  function fillCheckProfiles() {
    var sel = $('chk-profile'), cur = sel.value;
    var names = Object.keys(profiles()).sort();
    var key = names.join('|');
    if (sel.getAttribute('data-k') === key) return;
    sel.setAttribute('data-k', key);
    sel.innerHTML = '';
    sel.appendChild(h('option', { value: '', text: tx('automatique') }));
    names.forEach(function (n) { sel.appendChild(h('option', { value: n, text: n, selected: n === cur ? 'selected' : null })); });
  }
  (function () {
    var drop = $('chk-drop');
    $('chk-input').addEventListener('change', function () { addPresets(this.files); this.value = ''; });
    ['dragenter', 'dragover'].forEach(function (ev) { drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.add('over'); }); });
    ['dragleave', 'drop'].forEach(function (ev) { drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.remove('over'); }); });
    drop.addEventListener('drop', function (e) { addPresets(e.dataTransfer && e.dataTransfer.files); });
    $('btn-chk-refresh').onclick = loadGcodes;
  })();

  // ----------------------------------------------------------- calibrations
  // What is calibrated and what is missing, from Klipper's config (configfile
  // settings), INDX Suite's setup state (_INDX_STATE, refreshed by INDX_STATUS
  // QUIET=1) and the Auto PA profiles. buildCalib() is pure: data in, rows out.
  var STATE_LABEL = { ok: tx('fait'), todo: tx('à faire'), redo: tx('à refaire'), stop: tx('bloqué'), info: 'info', opt: tx('facultatif'), none: tx('pas mesuré') };
  var calData = null;

  function calibPairs(text) {
    var out = [];
    String(text || '').split(',').forEach(function (p) {
      var a = p.trim().split(':');
      if (a.length === 2 && isFinite(parseFloat(a[0]))) out.push(parseFloat(a[0]));
    });
    return out;
  }

  // the stepper drivers, the motion limits and the vibrations: what is set,
  // and the existing tools that tune or measure them when installed
  // (klipper_tmc_autotune, klipper_auto_speed or Ellis' TEST_SPEED,
  // Shake&Tune); none is installed from here
  var TOOL_LINKS = {
    autotune: 'https://github.com/andrewmcgr/klipper_tmc_autotune',
    auto_speed: 'https://github.com/Anonoei/klipper_auto_speed',
    test_speed: 'https://ellis3dp.com/Print-Tuning-Guide/articles/determining_max_speeds_accels.html',
    shaketune: 'https://github.com/Frix-x/klippain-shaketune'
  };
  function motionTools(objs, q, cfg) {
    var rows = [];
    var tmcs = Object.keys(objs).filter(function (o) { return /^tmc\d+ /.test(o); }).sort(function (a, b) {
      var ea = / extruder/.test(a), eb = / extruder/.test(b);     // the axes first
      return ea !== eb ? (ea ? 1 : -1) : (a < b ? -1 : a > b ? 1 : 0);
    });
    if (tmcs.length) {
      var at = {};
      Object.keys(objs).forEach(function (o) { if (o.indexOf('autotune_tmc ') === 0) at[o.slice(13)] = cfg[o] || {}; });
      var kinds = [];
      var list = tmcs.map(function (o) {
        var kind = o.split(' ')[0].toUpperCase(), name = o.split(' ').slice(1).join(' ');
        if (kinds.indexOf(kind) < 0) kinds.push(kind);
        var sx = q[o] || {}, c = cfg[o] || {};
        var cur = sx.run_current != null ? sx.run_current : c.run_current;
        var stealth = parseFloat(c.stealthchop_threshold) > 0;
        return name + (cur != null ? ' ' + num(parseFloat(cur), 2) + ' A' : '') + (stealth ? ' stealthChop' : '');
      });
      var xy = ['stepper_x', 'stepper_y'].filter(function (n) { return tmcs.some(function (o) { return o.split(' ')[1] === n; }); });
      var tuned = xy.length && xy.every(function (n) { return at[n]; });
      var atl = Object.keys(at).sort().map(function (n) { return n + (at[n].motor ? ' (' + at[n].motor + (at[n].tuning_goal ? ', ' + at[n].tuning_goal : '') + ')' : ''); });
      rows.push(tuned
        ? { label: tx('Drivers des moteurs'), state: 'ok', detail: kinds.join(', ') + tx(' réglés par klipper_tmc_autotune : ') + atl.join(' · ') +
            tx('. Après un changement de réglage, refais la correction de phase X/Y.') }
        : { label: tx('Drivers des moteurs'), state: 'opt', link: TOOL_LINKS.autotune,
            detail: kinds.join(', ') + ' : ' + list.join(' · ') + tx('. Réglage de Kalico (courant de la config, spreadCycle sauf stealthChop indiqué). klipper_tmc_autotune (TMC2209, TMC2240, TMC5160) règle le chopper d\'après le moteur ; il s\'installe à part et chauffe davantage les drivers. Refais la correction de phase X/Y après.') });
      var temps = tmcs.filter(function (o) { return typeof (q[o] || {}).temperature === 'number'; });
      if (temps.length) {
        var hot = temps.filter(function (o) { return q[o].temperature >= 100; });
        rows.push({ label: tx('Température des drivers'), state: hot.length ? 'todo' : 'info',
          detail: temps.map(function (o) { return o.split(' ').slice(1).join(' ') + ' ' + Math.round(q[o].temperature) + ' °C'; }).join(' · ') +
            (hot.length ? tx(' : chauds, vérifie leur ventilation (trop chauds, ils se coupent et Kalico s\'arrête)') : '') });
      }
    }
    var th = q.toolhead || {};
    var pc = cfg.printer || {};
    var mv = th.max_velocity != null ? th.max_velocity : pc.max_velocity, ma = th.max_accel != null ? th.max_accel : pc.max_accel;
    if (mv != null || ma != null) {
      var lim = 'max_velocity ' + (mv != null ? Math.round(mv) + ' mm/s' : '?') + ', max_accel ' + (ma != null ? Math.round(ma) + ' mm/s²' : '?');
      if (objs.auto_speed) {
        rows.push({ label: tx('Vitesse et accélération max'), state: 'opt', cmd: 'AUTO_SPEED', run: tx('Mesurer'),
          detail: lim + tx('. AUTO_SPEED (klipper_auto_speed) cherche le maximum sans pas perdus : prise d\'origine, mouvements de plus en plus rapides, prise d\'origine, et compare. Résultat et valeur conseillée dans la console. Plateau dégagé, imprimante chaude si elle est fermée.') });
      } else if (objs['gcode_macro TEST_SPEED']) {
        rows.push({ label: tx('Vitesse et accélération max'), state: 'opt', cmd: 'TEST_SPEED', run: tx('Tester'),
          detail: lim + tx('. TEST_SPEED (guide d\'Ellis) vérifie ces valeurs : compare dans la console les positions moteur avant et après ; un écart de plus de quelques micro-pas veut dire des pas perdus.') });
      } else {
        rows.push({ label: tx('Vitesse et accélération max'), state: 'opt', link: TOOL_LINKS.auto_speed,
          detail: lim + tx('. Pour les mesurer : klipper_auto_speed (AUTO_SPEED, automatique) ou la macro TEST_SPEED du guide d\'Ellis, à installer à part. L\'input shaper limite aussi l\'accélération utile (voir la sortie de SHAPER_CALIBRATE).') });
      }
    }
    if (objs.shaketune) {
      rows.push({ label: tx('Vibrations selon la vitesse'), state: 'opt', cmd: 'CREATE_VIBRATIONS_PROFILE', run: tx('Mesurer'),
        detail: tx('Shake&Tune : vibrations selon la direction et la vitesse de la tête, pour repérer les vitesses à éviter. Graphique dans le dossier de Shake&Tune.') });
    } else if (cfg.resonance_tester) {
      rows.push({ label: tx('Vibrations selon la vitesse'), state: 'opt', link: TOOL_LINKS.shaketune,
        detail: tx('Shake&Tune (Klippain) trace les vibrations selon la direction et la vitesse de la tête avec l\'accéléromètre : les vitesses à éviter. À installer à part.') });
    }
    return rows;
  }

  function buildCalib(d) {
    var groups = [];
    var objs = {};
    (d.objects || []).forEach(function (o) { objs[o] = true; });
    var q = d.status || {};
    var cfg = (q.configfile && q.configfile.settings) || {};
    var svv = (q.save_variables && q.save_variables.variables) || {};

    // INDX Suite setup
    var ist = q['gcode_macro _INDX_STATE'];
    if (ist) {
      var rows = [];
      var gl = ist.groups || [];
      if (!gl.length) {
        rows.push({ label: tx('Setup INDX'), state: 'todo', detail: tx("État pas encore lu : INDX_STATUS le calcule (ne bouge rien)."), cmd: 'INDX_STATUS', run: tx('Lire') });
      }
      gl.forEach(function (g) {
        var stt = { ok: 'ok', todo: 'todo', redo: 'redo', stop: 'stop', 'new': 'todo' }[g[1]] || 'info';
        // INDX's optional step (the bed soak) is not missing when not done
        if (stt === 'todo' && (g[0] === 'soak' || /\(optional\)/i.test(g[2] || ''))) stt = 'opt';
        var r = { label: g[2] || g[0], state: stt, detail: '' };
        if (stt !== 'ok' && ist.next_group === g[0] && ist.next_cmd) {
          r.detail = ist.next_group_text || ist.next_text || '';
          r.cmd = 'INDX_SETUP';
          r.run = tx('Reprendre le setup');
        }
        rows.push(r);
      });
      if (ist.unsaved) rows.push({ label: tx('Valeurs mesurées non enregistrées'), state: 'todo', detail: String(ist.unsaved), cmd: 'SAVE_CONFIG', run: 'SAVE_CONFIG', restart: true });
      groups.push({ title: tx('Setup INDX') + (ist.total ? ' (' + (ist.done || 0) + tx(' étapes sur ') + ist.total + ')' : ''), rows: rows });
    }

    // eddy scanners
    Object.keys(cfg).filter(function (k) { return k.indexOf('probe_eddy_current ') === 0; }).forEach(function (sec) {
      var chip = sec.split(' ')[1];
      var s = cfg[sec] || {};
      var rows = [];
      var drive = parseFloat(s.reg_drive_current);
      rows.push(drive > 0
        ? { label: tx('Courant de la bobine'), state: 'ok', detail: 'reg_drive_current ' + drive }
        : { label: tx('Courant de la bobine'), state: 'todo', detail: tx('pas calibré : le scanner ne lit rien. Après G28, puis SAVE_CONFIG.'),
            cmd: 'LDC_CALIBRATE_DRIVE_CURRENT CHIP=' + chip, run: tx('Calibrer') });
      var zs = calibPairs(s.calibrate);
      rows.push(zs.length > 2
        ? { label: tx('Calibration de hauteur'), state: 'ok', detail: zs.length + tx(' points de ') + num(Math.min.apply(null, zs), 2) + tx(' à ') + num(Math.max.apply(null, zs), 2) + ' mm' }
        : { label: tx('Calibration de hauteur'), state: 'todo', detail: tx('buse froide, plateau à sa température d’impression. Puis SAVE_CONFIG.'),
            cmd: objs.indx_eddy_check ? 'INDX_EDDY_CHECK CHIP=' + chip + ' SAVE=1' : 'PROBE_EDDY_CURRENT_CALIBRATE CHIP=' + chip, run: tx('Calibrer') });
      var tw = q['axis_twist_compensation ' + chip];
      if (tw || cfg.axis_twist_compensation) {
        var done = tw && tw.mesh_matrix && tw.mesh_matrix.length;
        rows.push(done
          ? { label: tx('Carte de torsion'), state: 'ok', detail: tx('mesurée contre ') + (tw.reference_probe || tx('la cellule de charge')) }
          : { label: tx('Carte de torsion'), state: 'todo', detail: tx('sans elle, pas de maillage au scanner. Puis SAVE_CONFIG.'),
              cmd: objs['gcode_macro INDX_CAL_SCANNER_TWIST'] ? 'INDX_CAL_SCANNER_TWIST CONFIRM=1' : 'AXIS_TWIST_COMPENSATION_CALIBRATE PROBE=' + chip, run: tx('Mesurer') });
      }
      if (objs['gcode_macro INDX_PRINT_SETUP']) {
        var mesh = (svv.indx_print && svv.indx_print.mesh) || 'adaptive';
        rows.push(mesh === 'scanner'
          ? { label: tx("Maillage en début d'impression"), state: 'ok', detail: tx('au scanner') }
          : { label: tx("Maillage en début d'impression"), state: 'opt', detail: tx('à la cellule de charge (') + mesh + tx(') : le scanner n’est pas utilisé'),
              cmd: 'INDX_PRINT_SETUP MESH=scanner', run: tx('Utiliser le scanner') });
      }
      groups.push({ title: chip === 'scanner' ? 'Scanner' : 'Scanner ' + chip, rows: rows });
    });

    // motion
    var mrows = [];
    var ish = cfg.input_shaper;
    if (ish && parseFloat(ish.shaper_freq_x) > 0 && parseFloat(ish.shaper_freq_y) > 0) {
      mrows.push({ label: 'Input shaper', state: 'ok', detail: 'X ' + (ish.shaper_type_x || ish.shaper_type || '') + ' ' + num(parseFloat(ish.shaper_freq_x), 1) + ' Hz · Y ' + (ish.shaper_type_y || ish.shaper_type || '') + ' ' + num(parseFloat(ish.shaper_freq_y), 1) + ' Hz' });
    } else {
      var rt = cfg.resonance_tester !== undefined || objs.resonance_tester;
      mrows.push({ label: 'Input shaper', state: 'todo', detail: rt ? tx('mesuré avec l’accéléromètre, après G28. Puis SAVE_CONFIG.') : tx('pas de [resonance_tester] dans la config'),
        cmd: rt ? 'SHAPER_CALIBRATE' : null, run: tx('Mesurer') });
    }
    // klipper-phase-correction (tetsu97): its own status object
    var pc = q.phase_correction;
    if (pc) {
      var act = pc.active || {};
      var motors = Object.keys(act);
      var on = motors.filter(function (m) { return act[m]; });
      var when = pc.saved == null ? '' : (typeof pc.saved === 'number' ? new Date(pc.saved * 1000).toLocaleDateString() : String(pc.saved));
      var pcr = { label: tx('Correction de phase (X/Y)') };
      if (pc.broken) { pcr.state = 'stop'; pcr.detail = tx('désactivée : ') + pc.broken; }
      else if (pc.calibrating || (pc.progress && pc.progress.mode)) { pcr.state = 'info'; pcr.detail = tx('mesure en cours'); }
      else if (!pc.saved) {
        pcr.state = 'todo'; pcr.detail = tx('pas de profil') + (pc.profile_error ? ' (' + pc.profile_error + ')' : '') + tx('. Environ 15 min, plateau dégagé, accéléromètre branché.');
        pcr.cmd = 'PHASE_CORRECTION_CALIBRATE'; pcr.run = tx('Calibrer');
      } else if (pc.profile_ok === false) {
        var probs = pc.profile_problems || {};
        pcr.state = 'redo'; pcr.detail = tx('le réglage des pilotes a changé depuis la calibration : ') +
          Object.keys(probs).map(function (m) { return m + ' (' + [].concat(probs[m]).join(', ') + ')'; }).join(', ');
        pcr.cmd = 'PHASE_CORRECTION_CALIBRATE'; pcr.run = tx('Recalibrer');
      } else if (!pc.enabled) {
        pcr.state = 'todo'; pcr.detail = tx('profil du ') + when + tx(', mais pas activée. auto_enable: True dans [phase_correction] l’active au démarrage.');
        pcr.cmd = 'PHASE_CORRECTION_ENABLE'; pcr.run = tx('Activer');
      } else if (motors.length && on.length < motors.length) {
        // the plugin attaches a motor at its next step generation: right after
        // ENABLE or a restart, with X/Y at rest, it is not attached yet
        var off = motors.filter(function (m) { return !act[m]; });
        var stuck = pc.stuck || {}, rev = [].concat(pc.reversed || []);
        var bad = off.filter(function (m) { return stuck[m] || rev.indexOf(m) >= 0; });
        if (bad.length) {
          pcr.state = 'redo'; pcr.detail = tx('pas appliquée à ') + bad.map(function (m) {
            return m + (stuck[m] ? ' (' + stuck[m] + ')' : tx(' (compteur du pilote à l’envers)')); }).join(', ');
          pcr.cmd = 'PHASE_CORRECTION_STATUS'; pcr.run = tx('Détails');
        } else {
          pcr.state = 'ok'; pcr.detail = tx('activée') + (when ? tx(', profil du ') + when : '') + tx(' : s’applique dès le prochain mouvement de X/Y');
        }
      } else {
        pcr.state = 'ok'; pcr.detail = tx('active sur ') + (on.join(', ') || tx('les moteurs')) + (when ? tx(', profil du ') + when : '');
      }
      mrows.push(pcr);
    }
    if (cfg.skew_correction !== undefined || objs.skew_correction) {
      var sk = Object.keys(cfg).filter(function (k) { return k.indexOf('skew_correction ') === 0; }).map(function (k) { return k.slice(16); });
      mrows.push(sk.length
        ? { label: tx("Correction d'équerrage"), state: 'ok', detail: tx('profils : ') + sk.join(', ') }
        : { label: tx("Correction d'équerrage"), state: 'opt', detail: tx('aucun profil (pièce de test à imprimer et mesurer)') });
    }
    var bm = q.bed_mesh;
    if (bm) {
      var pn = Object.keys(bm.profiles || {});
      mrows.push({ label: tx('Maillages enregistrés'), state: pn.length ? 'info' : 'opt', detail: pn.length ? pn.sort().join(', ') : tx("aucun (le début d'impression en fait un)") });
    }
    motionTools(objs, q, cfg).forEach(function (r) { mrows.push(r); });
    if (mrows.length) groups.push({ title: tx('Mouvement'), rows: mrows });

    // filaments (Auto PA)
    var a = d.autopa || {};
    var prof = a.profiles || {}, pres = a.presets || {}, ld = a.loaded || {};
    var names = {};
    Object.keys(prof).forEach(function (n) { names[n] = 1; });
    Object.keys(pres).forEach(function (n) { names[n] = 1; });
    if (ld.material) names[ld.material] = 1;
    var frows = [];
    Object.keys(names).sort(function (x, y) {
      var lx = x === ld.material ? 0 : (prof[x] ? 1 : 2), ly = y === ld.material ? 0 : (prof[y] ? 1 : 2);
      return lx - ly || (x < y ? -1 : 1);
    }).forEach(function (n) {
      var p = prof[n] || {};
      var isLoaded = n === ld.material;
      var miss = isLoaded ? 'todo' : 'none';
      var k = p.pa && p.pa.k != null, f = p.flow && p.flow.max_flow != null;
      var rl = p.retract && p.retract.length != null, tc = p.temps && p.temps.chosen != null;
      var fr = p.flow_ratio && p.flow_ratio.value != null;
      frows.push({ label: n + (isLoaded ? tx(' (chargé)') : ''), filament: n,
        parts: [
          { what: 'K', state: k ? 'ok' : miss, text: k ? num(p.pa.k, 4) + (p.pa.date ? ' · ' + dateShort(p.pa.date) : '') : tx('pas mesuré'), kind: 'pa' },
          { what: tx('Débit max'), state: f ? 'ok' : miss, text: f ? num(p.flow.max_flow, 1) + ' mm³/s' : tx('pas mesuré'), kind: 'flow' },
          { what: tx('Rétraction'), state: rl ? 'ok' : miss, text: rl ? num(p.retract.length, 2) + ' mm' : tx('pas mesurée'), kind: 'retract' },
          { what: tx('Température'), state: tc ? 'ok' : 'opt', text: tc ? Math.round(p.temps.chosen) + tx(' °C retenus') : tx('pas testée'), kind: 'temps' },
          { what: 'Flow ratio', state: fr ? 'ok' : miss, text: fr ? num(p.flow_ratio.value, 3) : tx('pas fait (test imprimé)'), kind: 'flow_ratio' }
        ] });
    });
    if (frows.length) groups.push({ title: 'Filaments (Auto PA)', rows: frows, filaments: true });

    var pend = q.configfile && q.configfile.save_config_pending;
    return { groups: groups, pending: !!pend };
  }

  function calCounts(model) {
    var ok = 0, miss = 0;
    model.groups.forEach(function (g) {
      g.rows.forEach(function (r) {
        (r.parts || [r]).forEach(function (x) {
          if (x.state === 'ok') ok++;
          else if (x.state === 'todo' || x.state === 'redo' || x.state === 'stop') miss++;
        });
      });
    });
    return { ok: ok, miss: miss };
  }

  function loadCalib(refreshIndx) {
    if (!mr.connected || !klippyReady()) { if (page === 'printer') renderCalib(); return Promise.resolve(); }
    var pre = Promise.resolve();
    return mr.call('printer.objects.list').then(function (res) {
      var objects = res.objects || [];
      var has = {};
      objects.forEach(function (o) { has[o] = true; });
      if (refreshIndx && has['gcode_macro INDX_STATUS'] && !printing() && !busyState()) {
        pre = mr.gcode('INDX_STATUS QUIET=1').catch(function () {});
      }
      var want = { configfile: ['settings', 'save_config_pending', 'save_config_pending_items'] };
      ['gcode_macro _INDX_STATE', 'bed_mesh', 'save_variables'].forEach(function (o) { if (has[o]) want[o] = null; });
      if (has.phase_correction) want.phase_correction = ['enabled', 'active', 'saved', 'profile_ok', 'profile_problems', 'profile_error', 'broken', 'calibrating', 'progress', 'stuck', 'reversed'];
      objects.forEach(function (o) { if (o.indexOf('axis_twist_compensation ') === 0) want[o] = null; });
      // the motion limits and the stepper drivers (current, TMC2240/5160 temperature)
      if (has.toolhead) want.toolhead = ['max_velocity', 'max_accel', 'minimum_cruise_ratio', 'square_corner_velocity'];
      objects.forEach(function (o) { if (/^tmc\d+ /.test(o)) want[o] = ['run_current', 'hold_current', 'temperature']; });
      return pre.then(function () {
        return mr.call('printer.objects.query', { objects: want });
      }).then(function (q) {
        calData = { objects: objects, status: q.status || {}, v: Date.now() };
        if (page === 'printer') renderCalib();
        else if (page === 'home') renderHomeIfChanged();
        else if (page === 'filaments') renderFilamentsIfChanged();
      });
    }).catch(function (e) { toast(e.message, true); });
  }

  function runCalibCmd(r) {
    var body = [h('p', {}, [h('code', { text: r.cmd })]),
      r.restart ? tx('Klipper enregistre la config et redémarre.') : tx("La commande part vers Klipper : elle peut faire bouger ou chauffer l'imprimante. Suis-la dans la console de Mainsail. Les plus longues demandent des réponses dans Mainsail.")];
    ask(r.label, body, r.run || tx('Lancer'), !!r.restart).then(function (ok) {
      if (!ok) return;
      mr.gcode(r.cmd).then(function () { toast(r.cmd + tx(' : terminé')); loadCalib(true); })
        .catch(function (e) { toast(e.message, true); });
    });
  }

  // Imprimante: one card per group (INDX setup, scanner, motion, enclosure
  // and fans); the filaments have their own page
  var GROUP_ICON = {
    indx: '<path d="M4 6h16v12H4zM8 10h8M8 14h5"/>',
    scanner: '<circle cx="12" cy="12" r="3"/><path d="M5 12a7 7 0 0 1 14 0M2 12a10 10 0 0 1 20 0"/>',
    motion: '<path d="M4 12h16M14 6l6 6-6 6"/>',
    env: '<path d="M12 3v12M8 7h8M7 19a5 5 0 0 0 10 0"/>'
  };
  function envGroup() {
    var cfg = (calData.status.configfile && calData.status.configfile.settings) || {};
    var rows = [];
    var c = st.indx_chamber_soak;
    if (c) {
      var t = c.active ? c.temperature : c.temperature_now;
      rows.push({ label: tx('Enceinte'), state: 'info', detail: (typeof t === 'number' ? t.toFixed(0) + ' °C' : '–') +
        (c.sensor ? ' · ' + c.sensor : '') + (c.active ? tx(' · attente en cours') : tx(' · le début d\'impression attend la température du matériau')) });
    } else {
      rows.push({ label: tx('Enceinte'), state: 'opt', detail: tx('pas de [indx_chamber_soak] : l\'impression n\'attend pas que l\'enceinte chauffe') });
    }
    if (cfg.fan) {
      var fm = fanModel(cfg.fan);
      rows.push({ label: tx('Ventilateur de pièce'), state: 'info', detail: fm.kind === 'kalico'
        ? 'min_power ' + fm.min + ', max_power ' + fm.max + tx(' : les profils Orca exportés en tiennent compte')
        : 'off_below ' + fm.off + ', max_power ' + fm.max });
    }
    var hs = cfg.indx_heatsink_speed;
    if (hs) {
      rows.push({ label: tx('Ventilateur du radiateur'), state: 'info', detail: [hs.speed != null ? tx('vitesse ') + Math.round(100 * parseFloat(hs.speed)) + ' %' : null,
        hs.board_temp != null ? 'board_temp ' + hs.board_temp + ' °C' : null].filter(Boolean).join(' · ') || '[indx_heatsink_speed]' });
    }
    return { title: tx('Enceinte et ventilateurs'), rows: rows, icon: 'env' };
  }
  function calRow(r) {
    var btn = r.cmd ? h('button', { type: 'button', 'class': 'small' + (r.state === 'ok' || r.state === 'opt' || r.state === 'info' ? '' : ' primary'), 'data-needs-idle': '1',
      text: r.run || tx('Lancer'), title: r.cmd, onclick: function () { runCalibCmd(r); } }) : null;
    return h('div', { 'class': 'cal-row' }, [
      h('span', { 'class': 'state ' + r.state, text: STATE_LABEL[r.state] || r.state }),
      h('div', {}, [h('div', { 'class': 'what', text: r.label }), r.detail ? h('div', { 'class': 'detail', text: r.detail }) : null]),
      h('div', { 'class': 'actions' }, [btn, r.link ? h('a', { 'class': 'button small text', href: r.link, target: '_blank', rel: 'noopener', text: tx('Voir l\'outil') }) : null])]);
  }
  function renderCalib() {
    var box = $('cal-list');
    if (!box) return;
    box.innerHTML = '';
    $('cal-pending').innerHTML = '';
    if (!calData) {
      box.appendChild(h('div', { 'class': 'card empty', text: klippyReady() ? tx('Lecture…') : tx('Klipper n’est pas prêt.') }));
      return;
    }
    var model = buildCalib({ objects: calData.objects, status: calData.status, autopa: st.indx_auto_pa || {} });
    var groups = model.groups.filter(function (g) { return !g.filaments; });
    var c = calCounts({ groups: groups });
    $('cal-count').textContent = c.miss ? String(c.miss) : '';
    $('cal-summary').textContent = c.ok + tx(' faites, ') + (c.miss ? c.miss + tx(' à faire ou à refaire.') : tx('rien à faire.'));
    if (model.pending) {
      $('cal-pending').appendChild(h('div', { 'class': 'banner' }, [
        tx('Des valeurs calibrées attendent SAVE_CONFIG : elles sont perdues au prochain redémarrage. '),
        h('button', { type: 'button', 'class': 'small', 'data-needs-idle': '1', text: 'SAVE_CONFIG',
          onclick: function () { runCalibCmd({ label: tx('Enregistrer la config'), cmd: 'SAVE_CONFIG', run: 'SAVE_CONFIG', restart: true }); } })
      ]));
    }
    groups.concat([envGroup()]).forEach(function (g) {
      var cc = calCounts({ groups: [g] });
      var icon = g.icon || (/INDX/.test(g.title) ? 'indx' : /^Scanner/.test(g.title) ? 'scanner' : 'motion');
      var svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      svg.setAttribute('viewBox', '0 0 24 24');
      svg.setAttribute('class', 'head-icon');
      svg.innerHTML = GROUP_ICON[icon];
      box.appendChild(h('section', { 'class': 'card cal-card' }, [
        h('div', { 'class': 'card-head' }, [svg, h('h2', { text: g.title }), h('div', { 'class': 'grow' }),
          cc.miss ? h('span', { 'class': 'chip todo', text: cc.miss + tx(' à faire') }) : (cc.ok ? h('span', { 'class': 'chip ok', text: tx('fait') }) : null)]),
        h('div', { 'class': 'card-body flush' }, g.rows.map(calRow))]));
    });
    updateIdleButtons();
  }
  $('btn-cal-refresh').onclick = function () { loadCalib(true); };

  // ------------------------------------------------------------------ start
  showPage();
  updateStatus();
  mr.connect();
  window.IAP = { go: go, state: st, reload: loadResults, buildCalib: buildCalib, buildOrca: buildOrca, ofdSearch: ofdSearch,
                  orcaParentFor: orcaParentFor, brandFromOfd: brandFromOfd, rangeWarn: rangeWarn,
                  wizardSteps: wizardSteps, wizardCurrent: wizardCurrent, orcaSig: orcaSig,
                  flowTestPick: flowTestPick, chooseTemp: chooseTemp,
                  results: function () { return results; }, flowTestDiagram: flowTestDiagram,
                  gcode: function (script) { return mr.gcode(script); } };   // for debugging from the console
})();
