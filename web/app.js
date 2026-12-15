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
    ['phase', tx('déphasage')]
  ];
  var MARKERS = [
    ['deviation', tx('force au-dessus de la courbe')],
    ['variance', tx('force instable (écart-type)')],
    ['heater', tx('chauffe saturée / buse qui refroidit')],
    ['collapse', tx("effondrement (l'extrudeur saute)")]
  ];
  var STATES = {
    homing: tx("Prise d'origine"), moving: tx('Déplacement au-dessus du plateau'), heating: tx('Chauffe'),
    sweep: tx('Balayage du pressure advance'), flow: tx('Paliers de débit'), analysis: tx('Analyse des mesures')
  };
  var COLORS = ['var(--s1)', 'var(--s2)', 'var(--s3)'];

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
  function ask(title, body, okLabel, danger) {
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
    return new Promise(function (resolve) {
      dlg.returnValue = '';
      dlg.onclose = function () { resolve(dlg.returnValue === 'ok'); };
      if (dlg.showModal) dlg.showModal(); else resolve(window.confirm(title));
    });
  }

  // ------------------------------------------------------------------ tabs
  function showTab(name) {
    ['measure', 'profiles', 'results', 'calib'].forEach(function (t) {
      $('tab-' + t).hidden = t !== name;
      $('tab-btn-' + t).setAttribute('aria-selected', t === name ? 'true' : 'false');
    });
    if (name === 'results') renderDetail();
    if (name === 'profiles') { renderProfiles(); loadGcodes(); }
    if (name === 'calib') loadCalib(false);
  }
  // FR/EN: French by default; the button switches the page and the console
  $('btn-lang').textContent = IapLang.lang === 'en' ? 'FR' : 'EN';
  $('btn-lang').title = IapLang.lang === 'en' ? 'Afficher en français' : 'Show in English';
  $('btn-lang').onclick = function () { IapLang.set(IapLang.lang === 'en' ? 'fr' : 'en', mr); };

  $('tab-btn-measure').onclick = function () { showTab('measure'); };
  $('tab-btn-results').onclick = function () { showTab('results'); };
  $('tab-btn-profiles').onclick = function () { showTab('profiles'); };
  $('tab-btn-calib').onclick = function () { showTab('calib'); };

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
    $('st-conn').className = 'pill on';
    subscribe();
  });
  mr.on('close', function () {
    $('st-conn').textContent = tx('déconnecté');
    $('st-conn').className = 'pill off';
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
    var can = klippyReady() && st.indx_auto_pa !== null && !printing() && !busy && !running;
    document.querySelectorAll('form button[type=submit]').forEach(function (b) { b.disabled = !can; });
    document.querySelectorAll('[data-needs-idle]').forEach(function (b) { b.disabled = !can; });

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
    updateChamber();
    renderWizardIfChanged();
    renderCheck();
    fillDefaults();
    refreshProfiles();
    updateEstimates();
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

  // ----------------------------------------------------------------- forms
  var defaultsShown = null;
  function fillDefaults() {
    var d = st.indx_auto_pa && st.indx_auto_pa.defaults;
    if (!d) return;
    var key = JSON.stringify(d);
    if (key === defaultsShown) return;
    defaultsShown = key;
    var pa = $('form-pa').elements, fl = $('form-flow').elements;
    function ph(input, v) { if (input && v != null) input.placeholder = String(v); }
    ph(pa.KSTART, d.kstart); ph(pa.KEND, d.kend); ph(pa.KSTEP, d.kstep); ph(pa.CYCLES, d.cycles);
    ph(pa.VFR, d.vfr); ph(pa.VFR_LOW, d.vfr_low);
    pa.APPLY.checked = d.apply !== false;
    ph(fl.MIN, d.flow_min); ph(fl.MAX, d.flow_max); ph(fl.STEP, d.flow_step);
    ph(fl.DWELL, d.flow_dwell); ph(fl.FAN, Math.round(d.flow_fan || 0));
    ph(fl.DERATE_PCT, Math.round(100 * (d.flow_derate || 0)));
  }

  function val(form, name) {
    var e = form.elements[name];
    if (!e) return null;
    var v = String(e.value || '').trim();
    return v === '' ? null : v;
  }
  function numOr(form, name, dflt) {
    var v = val(form, name);
    var n = v == null ? NaN : parseFloat(v);
    if (isFinite(n)) return n;
    var p = parseFloat(form.elements[name] && form.elements[name].placeholder);
    return isFinite(p) ? p : dflt;
  }
  var AREA = Math.PI * 0.875 * 0.875;

  function estimate(kind) {
    var d = (st.indx_auto_pa && st.indx_auto_pa.defaults) || {};
    if (kind === 'pa') {
      var f = $('form-pa');
      var k0 = numOr(f, 'KSTART', 0), k1 = numOr(f, 'KEND', 0.08), ks = numOr(f, 'KSTEP', 0.005);
      var cyc = numOr(f, 'CYCLES', 8), vfr = numOr(f, 'VFR', 19.24), vlow = numOr(f, 'VFR_LOW', 1.92);
      var ts = d.tslow || 1.0, tf = d.tfast || 0.25, wu = d.warmup || 4;
      if (!(k1 > k0 && ks > 0)) return null;
      var n = Math.floor((k1 - k0) / ks + 1e-9) + 1;
      var sec = n * (ts + cyc * (tf + ts)) + (wu - 1) * ts;
      var mm = (n * (vlow * ts + cyc * (vfr * tf + vlow * ts)) + (wu - 1) * vlow * ts) / AREA;
      return { n: n, sec: sec, mm: mm, what: n + tx(' valeurs de K') };
    }
    var g = $('form-flow');
    var q0 = numOr(g, 'MIN', 5), q1 = numOr(g, 'MAX', 35), qs = numOr(g, 'STEP', 1.5), dw = numOr(g, 'DWELL', 2);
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
  function updateEstimates() {
    document.querySelectorAll('[data-est]').forEach(function (s) { s.textContent = estText(estimate(s.getAttribute('data-est'))); });
  }
  ['form-pa', 'form-flow'].forEach(function (id) { $(id).addEventListener('input', updateEstimates); });

  // the measurement forms of the Measure tab
  var FORMS = {
    pa: { form: 'form-pa', cmd: 'INDX_AUTO_PA', want: 'pressure_advance',
      names: ['TEMP', 'KSTART', 'KEND', 'KSTEP', 'CYCLES', 'VFR', 'VFR_LOW', 'ESTIMATOR'] },
    flow: { form: 'form-flow', cmd: 'INDX_MAX_FLOW', want: 'max_flow',
      names: ['TEMP', 'MIN', 'MAX', 'STEP', 'DWELL', 'FAN'] },
    temps: { form: 'form-temps', cmd: 'INDX_FLOW_TEMPS', want: 'max_flow',
      names: ['TEMP', 'TEMPS', 'TARGET'] },
    retract: { form: 'form-retract', cmd: 'INDX_RETRACT_TEST', want: 'retract',
      names: ['TEMP', 'FLOW', 'SPEED', 'LENGTHS', 'HOLD', 'THRESHOLD'] }
  };
  var ASK_TITLE = {
    pa: tx('Lancer la mesure du pressure advance ?'), flow: tx('Lancer la mesure du débit max ?'),
    temps: tx('Lancer le test des températures ?'), retract: tx('Lancer la mesure de la rétraction ?')
  };
  var RUN_TITLE = { temps: tx('Test des températures'), retract: tx('Mesure de la rétraction') };

  function buildScript(kind) {
    var F = FORMS[kind];
    var f = $(F.form);
    var cmd = F.cmd;
    var names = F.names;
    var parts = [cmd];
    names.forEach(function (n) {
      var v = val(f, n);
      if (v != null) parts.push(n + '=' + v.replace(/\s+/g, ''));
    });
    var fil = val(f, 'FILAMENT');
    if (fil) parts.push('FILAMENT=' + fil.replace(/[^A-Za-z0-9_+.-]+/g, '_'));
    if (kind === 'pa' || kind === 'temps') parts.push('APPLY=' + (f.elements.APPLY.checked ? 1 : 0));
    if (kind === 'temps' && f.elements.PA.checked) parts.push('PA=1');
    if (!f.elements.SAVE_PROFILE.checked) parts.push('SAVE_PROFILE=0');
    if (kind === 'flow') {
      var dp = val(f, 'DERATE_PCT');
      if (dp != null && isFinite(parseFloat(dp))) parts.push('DERATE=' + (parseFloat(dp) / 100).toFixed(3));
    }
    return parts.join(' ');
  }

  function launch(kind) {
    var f = $(FORMS[kind].form);
    if (!f.reportValidity()) return;
    var e = kind === 'pa' || kind === 'flow' ? estimate(kind) : null;
    var script = buildScript(kind);
    ask(ASK_TITLE[kind], [
      tx("La tête prend l'origine si besoin, monte à Z 50 au centre du plateau, chauffe, puis extrude dans le vide") +
        (e ? ' (' + estText(e) + ').' : '.'),
      tx('Vérifie : un outil sur la tête, rien sous la buse, le filament chargé.') +
        (kind === 'flow' || kind === 'temps' ? tx(" Les derniers paliers peuvent faire sauter l'extrudeur : c'est voulu.") : ''),
      tx('Commande : ') + script
    ], tx('Lancer')).then(function (ok) {
      if (!ok) return;
      running = { kind: kind === 'temps' ? 'flow' : kind, title: RUN_TITLE[kind], started: Date.now() };
      $('run-log').innerHTML = '';
      logLine('> ' + script);
      updateStatus();
      mr.gcode(script).then(function () {
        logLine(tx('Terminé.'));
        running = null;
        updateStatus();
        return loadResults().then(function () {
          var want = FORMS[kind].want;
          var newest = results.filter(function (r) { return kindOf(r) === want; })[0];
          if (newest) {
            if (resFilter.kind && resFilter.kind !== want) resFilter.kind = '';
            if (resFilter.filament && resFilter.filament !== newest.filament) resFilter.filament = '';
            selected = newest.id; compare = {}; renderList(); showTab('results');
          }
        });
      }).catch(function (err) {
        logLine('!! ' + err.message, true);
        running = null;
        updateStatus();
      });
    });
  }
  ['pa', 'flow', 'temps', 'retract'].forEach(function (k) {
    $(FORMS[k].form).addEventListener('submit', function (e) { e.preventDefault(); launch(k); });
  });
  $('form-ratio').addEventListener('submit', function (e) {
    e.preventDefault();
    var raw = val(this, 'FILAMENT');
    var name = raw ? cleanName(raw) : loaded().material;
    if (!name) { toast(tx('Indique le filament.'), true); return; }
    flowTestPrepare(name);
  });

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
  function kindOf(r) { return r.kind === 'max_flow' || r.kind === 'retract' ? r.kind : 'pressure_advance'; }
  var KIND_BADGE = { pressure_advance: 'PA', max_flow: tx('Débit'), retract: tx('Rétr.') };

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
        return r && (!r.kind || r.kind === 'pressure_advance' || r.kind === 'max_flow' || r.kind === 'retract');
      }).sort(function (a, b) {
        return String(b.created || '').localeCompare(String(a.created || ''));
      });
      if (selected && !results.some(function (r) { return r.id === selected; })) selected = null;
      if (!selected && results.length) selected = (visibleResults()[0] || results[0]).id;
      Object.keys(compare).forEach(function (id) { if (!results.some(function (r) { return r.id === id; })) delete compare[id]; });
      $('res-count').textContent = results.length ? '(' + results.length + ')' : '';
      renderList();
      if (!$('tab-results').hidden) renderDetail();
    }).catch(function (e) {
      // folder missing: nothing measured yet
      results = [];
      $('res-count').textContent = '';
      renderList();
      if (!/not found|does not exist|404/i.test(e.message)) console.warn(e);
    });
  }

  function label(r) {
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
    var n = { '': results.length, pressure_advance: 0, max_flow: 0, retract: 0 };
    results.forEach(function (r) { n[kindOf(r)]++; });
    var chips = h('div', { 'class': 'seg', role: 'group', 'aria-label': tx('Type de mesure') },
      [['', tx('Tout')], ['pressure_advance', 'PA'], ['max_flow', tx('Débit')], ['retract', tx('Rétraction')]].filter(function (c) {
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
      var sameKind = selR && kindOf(selR) === kindOf(r);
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
    ask(tx('Supprimer cette mesure ?'), [label(r) + ', ' + dateOf(r) + tx('. Les fichiers json, csv, html et npz sont supprimés.')],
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
        tx('Lance une mesure dans l\'onglet Mesurer : les résultats apparaîtront ici.') }));
      return;
    }
    var others = results.filter(function (x) { return compare[x.id]; });
    if (kindOf(r) === 'max_flow') renderFlow(box, r, others);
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
  function renderPa(box, r, others) {
    var c = r.curves || {};
    var ks = c.ks || r.ks || [];
    var head = h('div', { 'class': 'card' });
    var applyBtn = h('button', { type: 'button', 'class': 'primary', 'data-needs-idle': '1',
      text: tx('Appliquer K ') + num(r.k_opt, 4),
      onclick: function () { applyK(r.k_opt); } });
    if (r.k_opt == null) applyBtn.disabled = true;
    var warnings = [];
    if (r.k_opt != null && ks.length) {
      var edge = 0.5 * (r.kstep || 0.005);
      if (r.k_opt <= ks[0] + edge) warnings.push(tx('K au bord bas de la plage : relance avec un K de départ plus petit.'));
      if (r.k_opt >= ks[ks.length - 1] - edge) warnings.push(tx('K au bord haut de la plage : relance avec un K max plus haut.'));
    }
    if (r.k_spread != null && r.k_spread > 3 * (r.kstep || 0.005)) warnings.push(tx('Les estimateurs ne sont pas d\'accord : regarde les courbes avant de faire confiance au résultat.'));
    head.appendChild(h('div', { 'class': 'detail-head' }, [
      h('div', {}, [
        h('div', { 'class': 'muted', text: 'Pressure advance · ' + seriesName(r) + (r.tool != null && r.tool >= 0 ? ' · T' + r.tool : '') }),
        h('div', { 'class': 'hero' }, [r.k_opt != null ? 'K ' + num(r.k_opt, 4) : tx('Pas de K fiable')]),
        h('div', { 'class': 'muted small', text: tx(r.k_opt_source || '') + (r.k_spread != null ? tx(' · écart ') + num(r.k_spread, 4) : '') })
      ]),
      h('div', { 'class': 'actions' }, [applyBtn, profileButton(r, 'K', r.k_opt), fileLink(r, 'html', tx('Rapport')), fileLink(r, 'csv', 'CSV'),
        h('button', { type: 'button', 'class': 'small danger', text: tx('Supprimer'), onclick: function () { deleteResult(r); } })])
    ]));
    if (warnings.length) {
      var wl = h('ul', { 'class': 'notes' });
      warnings.forEach(function (w) { wl.appendChild(h('li', {}, [h('span', { 'class': 'warn', text: w })])); });
      head.appendChild(wl);
    }
    // estimators
    var t = h('table', {}, [h('tr', {}, [h('th', { text: tx('Estimateur') }), h('th', { text: 'K' }), h('th', { text: '' })])]);
    ESTIMATORS.forEach(function (e) {
      var v = (r.estimates || {})[e[0]];
      var b = v != null ? h('button', { type: 'button', 'class': 'small', 'data-needs-idle': '1', text: tx('appliquer'),
        onclick: function () { applyK(v); } }) : null;
      t.appendChild(h('tr', {}, [h('td', { text: e[1] }), h('td', { text: num(v, 4) }), h('td', {}, [b])]));
    });
    head.appendChild(h('div', { 'class': 'table-wrap', style: 'margin-top:10px' }, [t]));
    head.appendChild(h('p', { 'class': 'muted small', style: 'margin-top:10px', text:
      tx('Signal ') + num(r.force_delta_g, 0) + tx(' g entre lent et rapide, bruit ') + num(r.noise_g, 1) + ' g, ' +
      num(r.sample_rate_hz, 0) + tx(' Hz · débits ') + num(r.vfr_low, 1) + ' / ' + num(r.vfr, 1) + ' mm³/s · ' +
      (r.cycles || '–') + tx(' cycles par K · smooth_time ') + num(r.smooth_time, 3) + tx(' s · délai capteur ') +
      num(1000 * (r.sensor_delay || 0), 1) + ' ms' }));
    var nl = notesList(r);
    if (nl) head.appendChild(nl);
    box.appendChild(head);

    var grid = h('div', { 'class': 'grid2' });
    box.appendChild(grid);
    var vl = r.k_opt != null ? [{ x: r.k_opt, label: 'K ' + num(r.k_opt, 4) }] : [];

    // median cycle with a K slider
    if (c.cycles && c.cycle_t_ms && c.cycle_t_ms.length) {
      var best = 0;
      if (r.k_opt != null) ks.forEach(function (k, i) { if (Math.abs(k - r.k_opt) < Math.abs(ks[best] - r.k_opt)) best = i; });
      if (cycleIndex == null || cycleIndex >= ks.length) cycleIndex = 0;
      var card = h('div', { 'class': 'card', style: 'grid-column: 1 / -1' });
      var host = h('div');
      var range = h('input', { type: 'range', min: 0, max: ks.length - 1, step: 1, value: cycleIndex,
        'aria-label': tx('K affiché') });
      var kLabel = h('span', { style: 'min-width:7em;color:var(--text)' });
      var allBox = h('input', { type: 'checkbox' });
      card.appendChild(host);
      card.appendChild(h('div', { 'class': 'slider-row' }, [tx('K affiché'), range, kLabel,
        h('label', { 'class': 'check', style: 'margin:0' }, [allBox, tx('tous les K')])]));
      card.appendChild(h('p', { 'class': 'muted small', style: 'margin:4px 0 0', text:
        tx("K trop bas : la force monte et redescend lentement. K trop haut : pic au départ, creux à l'arrêt. Le bon K suit le créneau.") }));
      grid.appendChild(card);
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

    // per K table
    if (ks.length) {
      var tb = h('table', {}, [h('tr', {}, ['K', 'cycles ok', tx('coût'), tx('aire desc.'), tx('K estimé'), tx('aire U1'), tx('déphasage ms')].map(function (x) { return h('th', { text: x }); }))]);
      ks.forEach(function (k, i) {
        var row = h('tr', { 'class': (r.k_opt != null && Math.abs(k - r.k_opt) < 0.5 * (r.kstep || 0.005)) ? 'best' : null }, [
          h('td', { text: num(k, 4) }),
          h('td', { text: (c.segments_ok || [])[i] + '/' + (c.segments_total || [])[i] }),
          h('td', { text: num((c.bd_cost || [])[i], 3) }), h('td', { text: num((c.fall_area || [])[i], 2) }),
          h('td', { text: num((c.k_estimate || [])[i], 4) }), h('td', { text: num((c.integral_area || [])[i], 2) }),
          h('td', { text: num((c.phase_lag_ms || [])[i], 1) })]);
        tb.appendChild(row);
      });
      var tc = h('div', { 'class': 'card', style: 'grid-column: 1 / -1' }, [h('div', { 'class': 'chart-title', text: tx('Par valeur de K') }), h('div', { 'class': 'table-wrap' }, [tb])]);
      grid.appendChild(tc);
    }
    updateStatus();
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

  function toast(text, err) {
    var t = h('div', { 'class': 'banner', text: text, style: 'position:fixed;right:16px;bottom:16px;z-index:20;' +
      (err ? 'background:var(--danger);color:#fff' : 'background:var(--ok);color:#fff') });
    document.body.appendChild(t);
    setTimeout(function () { t.remove(); }, 3500);
  }

  // ----------------------------------------------------------- flow detail
  // ------------------------------------------------------ retraction detail
  function renderRetract(box, r, others) {
    var cyc = r.cycles || [];
    var head = h('div', { 'class': 'card' });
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
    head.appendChild(h('div', { 'class': 'detail-head' }, [
      h('div', {}, [
        h('div', { 'class': 'muted', text: tx('Rétraction · ') + seriesName(r) + (r.tool != null && r.tool >= 0 ? ' · T' + r.tool : '') }),
        hero,
        h('div', { 'class': 'muted small', text: tx('extrusion à ') + num(r.flow, 1) + tx(' mm³/s, rétraction à ') + Math.round(r.speed || 0) +
          tx(' mm/s, pression restante sous ') + Math.round(r.threshold || 5) + tx(' % de la pression d\'extrusion') })
      ]),
      h('div', { 'class': 'actions' }, [put, fileLink(r, 'csv', 'CSV'),
        h('button', { type: 'button', 'class': 'small danger', text: tx('Supprimer'), onclick: function () { deleteResult(r); } })])
    ]));
    head.appendChild(h('p', { 'class': 'muted small', text: tx('Mesuré dans l\'air : un point de départ, à vérifier avec le test de rétraction d\'Orca (fils entre les tours).') }));
    var nl = notesList(r);
    if (nl) head.appendChild(nl);
    box.appendChild(head);
    var grid = h('div', { 'class': 'grid2' });
    box.appendChild(grid);
    var all = [r].concat(others);
    var vl = r.recommended != null ? [{ x: r.recommended, label: tx('conseillé') }] : [];
    chartCard(grid, { title: tx('Pression restante selon la rétraction'), xlabel: tx('rétraction (mm)'), ylabel: '%', yunit: ' %', xunit: ' mm',
      series: all.map(function (x, i) {
        var c = x.cycles || [];
        return { name: all.length > 1 ? seriesName(x) : tx('juste après l\'arrêt'), x: c.map(function (k) { return k.length; }),
          y: c.map(function (k) { return k.residual_pct; }), color: COLORS[i], style: 'both' };
      }).concat(all.length > 1 ? [] : [{ name: tx('fin de la pause'), x: cyc.map(function (k) { return k.length; }),
        y: cyc.map(function (k) { return k.residual_late_pct; }), color: COLORS[1], style: 'both', dash: true }]),
      vlines: vl, hline: r.threshold || 5 });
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
    box.appendChild(h('div', { 'class': 'card' }, [h('h2', { text: tx('Par longueur') }), h('div', { 'class': 'table-wrap' }, [tb])]));
  }

  function renderFlow(box, r, others) {
    var c = r.curves || {};
    var head = h('div', { 'class': 'card' });
    var hero = r.above_range
      ? h('div', { 'class': 'hero' }, ['> ' + num(r.max_flow, 1), h('span', { 'class': 'unit', text: 'mm³/s' })])
      : h('div', { 'class': 'hero' }, [num(r.max_flow, 1), h('span', { 'class': 'unit', text: tx('mm³/s conseillés') })]);
    head.appendChild(h('div', { 'class': 'detail-head' }, [
      h('div', {}, [
        h('div', { 'class': 'muted', text: tx('Débit max · ') + seriesName(r) + (r.tool != null && r.tool >= 0 ? ' · T' + r.tool : '') + (r.fan_pct ? tx(' · ventilateur ') + Math.round(r.fan_pct) + ' %' : '') }),
        hero,
        h('div', { 'class': 'muted small', text: r.above_range
          ? tx('Aucune limite atteinte : la hotend suit encore au dernier palier. Relance avec un débit maxi plus haut.')
          : (r.limit_flow != null ? tx('limite ') + num(r.limit_flow, 1) + ' mm³/s (' + tx(r.limit_source || '') + tx(') moins ') + Math.round(100 * (r.derate || 0)) + tx(' % de marge') : '') })
      ]),
      h('div', { 'class': 'actions' }, [profileButton(r, 'MAX_FLOW', r.above_range ? null : r.max_flow), fileLink(r, 'html', tx('Rapport')), fileLink(r, 'csv', 'CSV'),
        h('button', { type: 'button', 'class': 'small danger', text: tx('Supprimer'), onclick: function () { deleteResult(r); } })])
    ]));
    var t = h('table', {}, [h('tr', {}, [h('th', { text: tx('Signe de limite') }), h('th', { text: tx('débit') })])]);
    MARKERS.forEach(function (m) {
      var v = (r.markers || {})[m[0]];
      t.appendChild(h('tr', { 'class': (v != null && v === r.limit_flow) ? 'best' : null }, [h('td', { text: m[1] }), h('td', { text: v != null ? num(v, 1) + ' mm³/s' : '–' })]));
    });
    head.appendChild(h('div', { 'class': 'table-wrap', style: 'margin-top:10px' }, [t]));
    head.appendChild(h('p', { 'class': 'muted small', style: 'margin-top:10px', text: tx('À mettre en débit volumique max dans le profil filament du slicer. C\'est une limite de fusion mesurée dans l\'air : la qualité d\'impression peut demander moins.') }));
    var nl = notesList(r);
    if (nl) head.appendChild(nl);
    box.appendChild(head);

    var grid = h('div', { 'class': 'grid2' });
    box.appendChild(grid);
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
    var big = h('div', { style: 'grid-column: 1 / -1' });
    grid.appendChild(big);
    chartCard(big, { title: tx('Force de poussée selon le débit'), xlabel: tx('débit (mm³/s)'), ylabel: tx('force (g)'), yunit: ' g',
      series: fs, vlines: vl, height: 290 });
    var hasHeater = (c.temp_mean || []).some(function (v) { return v != null; });
    var stdBox = hasHeater ? grid : h('div', { style: 'grid-column: 1 / -1' });
    if (!hasHeater) grid.appendChild(stdBox);
    chartCard(stdBox, { title: tx('Instabilité de la force (écart-type par palier)'), xlabel: tx('débit (mm³/s)'), ylabel: 'g', yunit: ' g',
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
    if (c.capture_t) {
      var cap = h('div', { style: 'grid-column: 1 / -1' });
      grid.appendChild(cap);
      chartCard(cap, { title: tx('Capture complète (force recalée)'), xlabel: tx('temps (s)'), ylabel: tx('force (g)'), yunit: ' g', xunit: ' s',
        series: [{ name: null, x: c.capture_t, y: c.capture_force, color: COLORS[0], width: 1.2 }] });
    }
    var tb = h('table', {}, [h('tr', {}, [tx('débit mm³/s'), tx('filament mm/s'), tx('force g'), tx('écart-type g'), tx('courbe g'), '°C', tx('chauffe %')].map(function (x) { return h('th', { text: x }); }))]);
    (c.flow || []).forEach(function (q, i) {
      tb.appendChild(h('tr', { 'class': (r.limit_flow != null && Math.abs(q - r.limit_flow) < 1e-6) ? 'best' : null }, [
        h('td', { text: num(q, 1) }), h('td', { text: num((c.feed || [])[i], 2) }), h('td', { text: num((c.force_mean || [])[i], 0) }),
        h('td', { text: num((c.force_std || [])[i], 1) }), h('td', { text: num((c.fit || [])[i], 0) }),
        h('td', { text: num((c.temp_mean || [])[i], 1) }),
        h('td', { text: (c.power_mean || [])[i] != null ? num(100 * c.power_mean[i], 0) : '–' })]));
    });
    grid.appendChild(h('div', { 'class': 'card', style: 'grid-column: 1 / -1' }, [h('div', { 'class': 'chart-title', text: tx('Par palier') }), h('div', { 'class': 'table-wrap' }, [tb])]));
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
    if (!form.elements.TEMP) return hint;
    var t = autoTemp(name);
    var temp = form.elements.TEMP;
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
  function updateHints() {
    [['pa', 'form-pa'], ['flow', 'form-flow'], ['temps', 'form-temps'], ['retract', 'form-retract'], ['ratio', 'form-ratio']].forEach(function (x) {
      var el = document.querySelector('[data-hint="' + x[0] + '"]');
      if (el) el.textContent = filHint($(x[1]));
    });
  }
  ['form-pa', 'form-flow', 'form-temps', 'form-retract', 'form-ratio'].forEach(function (id) { $(id).addEventListener('input', updateHints); });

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
    $('prof-count').textContent = n ? '(' + n + ')' : '';
    updateHints();
    if (!$('tab-profiles').hidden) renderProfiles();
    renderWizardIfChanged();
    fillCheckProfiles();
    if (calData) renderCalib();
  }

  function measureWith(kind, name) {
    var f = $(kind === 'ratio' ? 'form-ratio' : FORMS[kind].form);
    f.elements.FILAMENT.value = name;
    if (f.elements.TEMP) f.elements.TEMP.value = '';
    showTab('measure');
    updateHints();
    updateEstimates();
    f.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  function renderProfiles() {
    var box = $('prof-list');
    box.innerHTML = '';
    var l = loaded();
    var pl = $('prof-loaded');
    pl.textContent = l.material
      ? tx('Chargé dans T') + l.tool + tx(' : ') + l.material + (l.temp ? ', ' + Math.round(l.temp) + ' °C' : '') +
        (l.name ? ' (' + l.name + ')' : '') + (profiles()[l.material] ? '' : tx(' : pas encore de profil.'))
      : (l.tool != null ? tx("L'INDX ne connaît pas de filament chargé dans T") + l.tool + '.' : '');
    var names = Object.keys(profiles()).sort();
    if (!names.length) {
      box.appendChild(h('div', { 'class': 'empty', text: tx("Aucun profil pour l'instant. Chaque mesure en crée ou en met un à jour, au nom du filament.") }));
      return;
    }
    var t = h('table', {}, [h('tr', {}, [tx('Filament'), tx('Buse'), tx('Temp.'), 'K', tx('Débit max'), tx('Rétraction'), 'Flow ratio', 'Note', ''].map(function (x) { return h('th', { text: x }); }))]);
    names.forEach(function (n) {
      var p = profiles()[n];
      var pa = p.pa || {}, fl = p.flow || {};
      var isLoaded = l.material && (l.material === n || l.material === p.material);
      var kCell = pa.k != null
        ? h('td', { title: (pa.source === 'manuel' ? tx('saisi à la main') : tx('mesuré')) + (pa.temp ? tx(' à ') + Math.round(pa.temp) + ' °C' : '') + (pa.date ? tx(', le ') + dateShort(pa.date) : '') },
            [h('b', { text: num(pa.k, 4) }), h('span', { 'class': 'muted', text: ' ' + dateShort(pa.date) + (pa.source === 'manuel' ? tx(' (main)') : '') })])
        : h('td', { text: '–' });
      var fCell = fl.max_flow != null
        ? h('td', { title: (fl.source === 'manuel' ? tx('saisi à la main') : tx('mesuré')) + (fl.temp ? tx(' à ') + Math.round(fl.temp) + ' °C' : '') },
            [h('b', { text: num(fl.max_flow, 1) }), h('span', { 'class': 'muted', text: ' mm³/s ' + dateShort(fl.date) })])
        : h('td', { text: '–' });
      var rr = p.retract || {}, tt = p.temps || {};
      var rCell = rr.length != null
        ? h('td', { title: tx('mesurée') + (rr.temp ? tx(' à ') + Math.round(rr.temp) + ' °C' : '') + (rr.speed ? ', ' + Math.round(rr.speed) + ' mm/s' : '') },
            [h('b', { text: num(rr.length, 2) }), h('span', { 'class': 'muted', text: ' mm ' + dateShort(rr.date) })])
        : h('td', { text: '–' });
      var useBtn = h('button', { type: 'button', 'class': 'small', 'data-needs-idle': '1', text: tx('Appliquer K'),
        onclick: function () { useProfile(n); } });
      if (pa.k == null) useBtn.disabled = true;
      t.appendChild(h('tr', {}, [
        h('td', {}, [h('b', { text: n }), p.material && p.material !== n ? h('span', { 'class': 'muted', text: ' ' + p.material }) : null,
          isLoaded ? h('span', { 'class': 'badge', style: 'margin-left:6px', text: tx('chargé') }) : null,
          p.brand && (p.brand.brand || p.brand.product) ? h('div', { 'class': 'muted small', title: brandSummary(p.brand), text: [p.brand.brand, p.brand.product].filter(Boolean).join(' ') }) : null]),
        h('td', { text: p.nozzle ? String(p.nozzle) : '–' }),
        p.temp ? h('td', { title: (tt.chosen ? tx('testée de ') + tt.rows.map(function (r) { return Math.round(r.temp); }).join(', ') + tx(' °C le ') + dateShort(tt.date) : '') +
                                 (p.brand && p.brand.temp_min != null ? tx(' fabricant ') + p.brand.temp_min + '-' + p.brand.temp_max + ' °C' : ''),
                          style: 'white-space:nowrap' },
            [Math.round(p.temp) + ' °C', rangeWarn(p, p.temp) ? h('span', { 'class': 'badge warn', style: 'margin-left:6px', title: rangeWarn(p, p.temp), text: tx('hors plage') }) : null])
          : h('td', { 'class': 'muted', text: '–' }),
        kCell, fCell, rCell,
        p.flow_ratio && p.flow_ratio.value != null
          ? h('td', { title: (p.flow_ratio.source === 'test' ? tx('test imprimé, bloc ') + p.flow_ratio.block : tx('saisi à la main')) + (p.flow_ratio.date ? tx(' le ') + dateShort(p.flow_ratio.date) : '') },
              [h('b', { text: num(p.flow_ratio.value, 3) }), h('span', { 'class': 'muted', text: ' ' + dateShort(p.flow_ratio.date) })])
          : h('td', { 'class': 'muted', text: '–', title: tx('Pas mesuré : le parcours guidé prépare le test imprimé, ou saisis le résultat du test d\'Orca avec Modifier') }),
        h('td', { 'class': 'muted', text: p.note || '' }),
        h('td', {}, [h('div', { 'class': 'actions', style: 'justify-content:flex-end' }, [
          useBtn,
          h('button', { type: 'button', 'class': 'small', text: tx('Parcours'), title: tx('Ouvrir le parcours guidé de ce filament'), onclick: function () { openWizard(n); } }),
          h('button', { type: 'button', 'class': 'small', text: tx('Mesurer PA'), onclick: function () { measureWith('pa', n); } }),
          h('button', { type: 'button', 'class': 'small', text: tx('Mesurer débit'), onclick: function () { measureWith('flow', n); } }),
          h('button', { type: 'button', 'class': 'small', text: 'Orca', title: tx('Réglages et profil filament pour OrcaSlicer'), onclick: function () { orcaProfile(n); } }),
          h('button', { type: 'button', 'class': 'small', text: tx('Modifier'), onclick: function () { editProfile(n); } }),
          h('button', { type: 'button', 'class': 'small danger', text: tx('Supprimer'), onclick: function () { deleteProfile(n); } })
        ])])
      ]));
    });
    box.appendChild(t);
    updateStatus();
  }

  function field(label, name, value, attrs) {
    var input = h('input', Object.assign({ name: name, value: value == null ? '' : value }, attrs || {}));
    return h('label', {}, [label, input]);
  }

  function editProfile(name, onSaved) {
    var p = name ? profiles()[name] : null;
    var picked = null;                         // a filament picked in the database
    var form = h('div', { 'class': 'fields', style: 'grid-template-columns:1fr 1fr' }, [
      name ? null : field(tx('Nom'), 'NAME', '', { maxlength: 40, list: 'fil-list', required: 'required' }),
      field(tx('Matériau INDX'), 'MATERIAL', p ? p.material : '', { maxlength: 40, list: 'fil-list' }),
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
    return JSON.stringify([p.temp || null, p.pa && p.pa.k, p.flow && p.flow.max_flow, p.retract && p.retract.length,
      p.flow_ratio && p.flow_ratio.value, p.brand && p.brand.orca, p.material || null]);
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
        : isLoaded ? tx('chargé dans T') + l.tool + (l.nozzle ? tx(', buse ') + num(l.nozzle, 2) + ' mm' : '')
        : skip.load ? tx('confirmé dans cette page')
        : l.material ? tx('l\'INDX indique ') + l.material + tx(' dans T') + l.tool : tx('l\'INDX ne sait pas ce qui est chargé') });

    var tt = p.temps || {};
    add({ id: 'temps', title: tx('Choisir la température'), optional: true,
      why: tx('INDX_FLOW_TEMPS mesure le débit max à plusieurs températures autour de celle du profil (dans la plage du fabricant) et garde la plus basse qui fond assez vite. Environ 1 min par température plus la chauffe. Il enregistre aussi le débit max.'),
      state: tt.chosen ? (nzOk(tt) ? 'ok' : 'redo') : 'opt',
      summary: tt.chosen ? Math.round(tt.chosen) + tx(' °C retenus (testé ') + (tt.rows || []).map(function (r) { return Math.round(r.temp); }).join(', ') + ' °C)'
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
    if (preview) steps.forEach(function (x, i) { if (i) { x.preview = true; x.summary = ''; if (x.state === 'ok') x.state = 'todo'; } });
    return steps;
  }
  function wizardCurrent(steps) {
    for (var i = 0; i < steps.length; i++) {
      if (steps[i].state !== 'ok' && steps[i].state !== 'skip') return i;
    }
    return -1;
  }

  var WIZ_STATE = { ok: tx('fait'), todo: tx('à faire'), redo: tx('à refaire'), opt: tx('pas fait'), skip: tx('passé') };
  var wizKey = null;
  function renderWizardIfChanged() {
    var key = JSON.stringify([wiz.open, wiz.name, wiz.name ? profiles()[wiz.name] : null, loaded(), !!(running || busyState()),
      klippyReady(), printing(), (st.print_stats || {}).filename, IapLang.lang]);
    if (key === wizKey) return;
    wizKey = key;
    renderWizard();
  }
  function openWizard(name) {
    wiz.open = true;
    wiz.name = name || null;
    wizSave();
    showTab('profiles');
    renderWizard();
    $('wizard').scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
  function closeWizard() {
    wiz.open = false;
    wizSave();
    renderWizard();
  }
  function wizardRun(step, name) {
    var l = loaded(), p = profiles()[name] || {};
    var other = l.material && l.material !== name && l.material !== p.material;
    var otherNz = l.nozzle && p.nozzle && Math.abs(l.nozzle - p.nozzle) > 0.01;
    ask(step.title + ' · ' + name, [
      step.why,
      otherNz ? h('p', { 'class': 'warn' }, [tx('Attention : l\'outil T') + l.tool + tx(' a une buse de ') + num(l.nozzle, 2) +
        tx(' mm, le profil ') + name + tx(' est pour ') + num(p.nozzle, 2) + tx(' mm. La mesure ne vaudra pas pour ce profil.')]) : null,
      other ? h('p', { 'class': 'warn' }, [tx('Attention : l\'INDX indique ') + l.material + tx(' dans T') + l.tool + tx('. La mesure extrude ce qui est vraiment dans l\'outil.')]) : null,
      tx('Vérifie : un outil sur la tête, le filament chargé, rien sous la buse. La mesure se suit en haut de la page ; l\'arrêt d\'urgence y est aussi.'),
      h('p', {}, [h('code', { text: step.cmd })])
    ], tx('Lancer')).then(function (ok) {
      if (!ok) return;
      running = { kind: step.id === 'flow' || step.id === 'temps' ? 'flow' : 'pa', title: step.title + ' · ' + name, started: Date.now() };
      $('run-log').innerHTML = '';
      logLine('> ' + step.cmd);
      updateStatus();
      mr.gcode(step.cmd).then(function () {
        logLine(tx('Terminé.'));
        toast(step.cmd + tx(' : terminé'));
      }).catch(function (err) {
        logLine('!! ' + err.message, true);
        toast(err.message, true);
      }).then(function () {
        running = null;
        updateStatus();
        loadResults();
      });
    });
  }
  function wizardDownload(name) {
    orcaProfile(name).then(function (ok) {
      if (!ok) return;
      var m = wizMem(name);
      m.sig = orcaSig(profiles()[name]);
      m.sigDate = new Date().toISOString();
      wizSave();
      wizKey = null;
      renderWizardIfChanged();
    });
  }
  function wizardSkip(name, id, on) {
    var m = wizMem(name);
    if (on) m.skip[id] = true; else delete m.skip[id];
    wizSave();
    wizKey = null;
    renderWizardIfChanged();
  }

  // ------------------------------------------------ flow ratio test print
  // INDX_FLOW_RATIO_TEST writes the test into the G-code folder (profile's
  // flow_test: file, blocks, start line...); the page prints it through
  // Moonraker and shows the bed to pick the smoothest block.
  function flowTestDiagram(test, selected, onPick) {
    var NS = 'http://www.w3.org/2000/svg';
    var bl = test.blocks || [];
    if (!bl.length) return h('div');
    var size = bl[0].size || 28, tab = 6;
    var x0 = Math.min.apply(null, bl.map(function (b) { return b.x; })) - tab - 8;
    var y0 = Math.min.apply(null, bl.map(function (b) { return b.y; })) - 14;
    var x1 = Math.max.apply(null, bl.map(function (b) { return b.x + size; })) + 8;
    var y1 = Math.max.apply(null, bl.map(function (b) { return b.y + size; })) + 8;
    var W = x1 - x0, H = y1 - y0;
    function el(tag, attrs, text) {
      var e = document.createElementNS(NS, tag);
      Object.keys(attrs).forEach(function (k) { e.setAttribute(k, attrs[k]); });
      if (text != null) e.textContent = text;
      return e;
    }
    var svg = el('svg', { viewBox: '0 0 ' + W + ' ' + H, 'class': 'ft-bed', role: 'group', 'aria-label': tx('Plateau vu de dessus') });
    function fy(y) { return y1 - y; }          // the front of the bed at the bottom
    bl.forEach(function (b, i) {
      var attrs = { 'class': 'ft-block' + (selected === b.n ? ' sel' : ''), 'data-n': String(b.n), role: onPick ? 'button' : 'img',
        'aria-label': tx('Bloc ') + b.n + tx(' : ') + num(b.ratio, 3) };
      if (onPick) attrs.tabindex = '0';
      var g = el('g', attrs);
      if (i === 0) g.appendChild(el('rect', { x: b.x - tab - x0, y: fy(b.y + tab), width: tab, height: tab, 'class': 'ft-tab' }));
      g.appendChild(el('rect', { x: b.x - x0, y: fy(b.y + size), width: size, height: size, rx: 1.5 }));
      g.appendChild(el('text', { x: b.x - x0 + size / 2, y: fy(b.y + size / 2) - 1, 'class': 'ft-n' }, String(b.n)));
      g.appendChild(el('text', { x: b.x - x0 + size / 2, y: fy(b.y + size / 2) + 7, 'class': 'ft-r' }, num(b.ratio, 3)));
      if (onPick) {
        g.addEventListener('click', function () { onPick(b); });
        g.addEventListener('keydown', function (ev) { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); onPick(b); } });
      }
      svg.appendChild(g);
    });
    svg.appendChild(el('text', { x: W / 2, y: H - 3, 'class': 'ft-front' }, tx('avant de l\'imprimante')));
    return h('div', { 'class': 'ft-wrap' }, [svg]);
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
        wizKey = null;
        renderWizardIfChanged();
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
      h('p', { 'class': 'small muted', text: tx('Le bloc 1 a une languette, devant à gauche. Chaque bloc fait 5 couches ; le dessus est celui à juger.') })];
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
    var test = ((profiles()[name] || {}).flow_test) || {};
    if (!test.blocks) return;
    var chosen = null;
    var info = h('p', { 'class': 'ft-choice', text: tx('Clique sur le bloc dont le dessus est le plus lisse.') });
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
      if (!ok || !chosen) return;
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
    return h('label', { 'class': 'wiz-nozzle small' }, [tx('Buse '), sel]);
  }

  function renderWizard() {
    var card = $('wizard');
    if (!card) return;
    card.hidden = !wiz.open;
    if (!wiz.open) return;
    var box = $('wiz-body');
    box.innerHTML = '';
    var sel = $('wiz-profile');
    sel.innerHTML = '';
    sel.appendChild(h('option', { value: '', text: tx('nouveau filament') }));
    Object.keys(profiles()).sort().forEach(function (n) { sel.appendChild(h('option', { value: n, text: n })); });
    var name = wiz.name && profiles()[wiz.name] ? wiz.name : (wiz.name || '');
    sel.value = profiles()[name] ? name : '';
    var p = name ? profiles()[name] : null;
    if (name && !p) {
      box.appendChild(h('p', { 'class': 'muted', text: tx('Profil ') + name + tx(' : en attente de l\'imprimante…') }));
      return;
    }
    var steps = wizardSteps(name, p, { loaded: loaded(), temp: name ? autoTemp(name) : null, mem: name ? wizMem(name) : { skip: {} },
      printing: printing() ? (st.print_stats || {}).filename : null });
    var cur = wizardCurrent(steps);
    var all = steps.length;
    var done = steps.filter(function (x) { return x.state === 'ok' || x.state === 'skip'; }).length;
    var busy = !!(running || busyState());
    $('wiz-progress').textContent = p ? done + tx(' étapes sur ') + all + (cur < 0 ? tx(' : profil prêt.') : '') : '';
    if (busy) {
      box.appendChild(h('div', { 'class': 'banner' }, [tx('Une mesure est en cours : la suite attend sa fin. Elle se suit en haut de la page.')]));
    }
    var ol = h('ol', { 'class': 'wiz-steps' });
    steps.forEach(function (x, i) {
      var open = i === cur;
      var acts = [];
      if (x.preview) open = false;
      function btn(label, fn, primary, needsIdle) {
        var b = h('button', { type: 'button', 'class': (primary ? 'primary ' : '') + (open ? '' : 'small'), text: label, onclick: fn });
        if (needsIdle) b.setAttribute('data-needs-idle', '1');
        acts.push(b);
        return b;
      }
      if (x.preview) {
        // nothing to do before the profile exists
      } else if (x.id === 'ident') {
        if (!p) btn(tx('Créer le profil'), function () { editProfile(null, function (nm) { wiz.name = nm; wizSave(); wizKey = null; renderWizardIfChanged(); }); }, true);
        else {
          acts.push(nozzlePicker(name, p));
          btn(tx('Modifier'), function () { editProfile(name); }, open && !!p.nozzle);
        }
      } else if (x.id === 'load') {
        if (x.state !== 'ok') btn(tx('C\'est chargé'), function () { wizardSkip(name, 'load', true); }, open);
        else if (wizMem(name).skip.load) btn(tx('Annuler'), function () { wizardSkip(name, 'load', false); });
      } else if (x.cmd) {
        if (open || x.state === 'ok' || x.state === 'redo') {
          btn(x.state === 'ok' ? tx('Refaire') : tx('Lancer'), function () { wizardRun(x, name); }, open, true);
        }
      } else if (x.id === 'final') {
        if (open || x.state !== 'ok') btn(tx('Télécharger le profil Orca'), function () { wizardDownload(name); }, open);
      } else if (x.id === 'ratio') {
        var t_ = x.flowTest || {};
        var fr_ = (p.flow_ratio || {});
        if (x.state === 'todo') {
          btn(tx('Choisir le meilleur bloc'), function () { flowTestPick(name); }, open);
          btn(tx('Imprimer le test'), function () { flowTestPrint(name); }, false, true);
          btn(tx('Préparer à nouveau'), function () { flowTestPrepare(name); }, false, true);
        } else {
          btn(x.state === 'ok' ? tx('Refaire le test') : tx('Préparer le test'), function () { flowTestPrepare(name); }, open && x.state !== 'ok', true);
          if (x.state === 'ok' && fr_.source === 'test' && (t_.step || 0) > 0.0055) {
            btn(tx('Affiner (pas de 0,005)'), function () { flowTestPrepare(name, { center: fr_.value, fine: true }); }, false, true);
          }
          btn(x.state === 'ok' ? tx('Changer à la main') : tx('Saisir à la main'), function () { editProfile(name); });
        }
      }
      if (!x.preview && x.id !== 'ident' && x.id !== 'final' && x.state !== 'ok') {
        if (x.state === 'skip') btn(tx('Reprendre'), function () { wizardSkip(name, x.id, false); });
        else if (open && x.id !== 'load') btn(tx('Passer'), function () { wizardSkip(name, x.id, true); });
      }
      var li = h('li', { 'class': 'wiz-step ' + x.state + (open ? ' current' : '') + (x.preview ? ' preview' : ''), 'data-step': x.id }, [
        h('div', { 'class': 'wiz-num', text: String(i + 1) }),
        h('div', { 'class': 'wiz-main' }, [
          h('div', { 'class': 'wiz-head' }, [
            h('b', { text: x.title }), x.optional ? h('span', { 'class': 'muted small', text: tx(' (facultatif)') }) : null,
            x.preview ? null : h('span', { 'class': 'state ' + ({ ok: 'ok', todo: 'todo', redo: 'todo', opt: 'none', skip: 'info' }[x.state]), text: WIZ_STATE[x.state] })]),
          x.summary ? h('div', { 'class': 'muted small', text: x.summary }) : null,
          open ? h('p', { 'class': 'small wiz-why', text: x.why }) : null,
          open && x.id === 'final' ? h('p', { 'class': 'small' }, [tx('G-code de démarrage d\'Orca, première ligne : '), h('code', { text: 'INDX_AUTO_PA_CHECK QUIET=1' })]) : null,
          acts.length ? h('div', { 'class': 'actions' }, acts) : null
        ])
      ]);
      ol.appendChild(li);
    });
    box.appendChild(ol);
    if (p && cur < 0) {
      box.appendChild(h('p', { 'class': 'small wiz-done', text: tx('Profil ') + name + tx(' prêt : Orca imprime avec tes mesures. Une étape peut être refaite à tout moment.') }));
    }
    if (!p) {
      box.appendChild(h('p', { 'class': 'muted small', text: tx('Ou choisis un profil existant dans la liste pour reprendre son parcours.') }));
    }
    updateIdleButtons();
  }
  function updateIdleButtons() {
    var can = klippyReady() && st.indx_auto_pa !== null && !printing() && !busyState() && !running;
    document.querySelectorAll('#wizard [data-needs-idle]').forEach(function (b) { b.disabled = !can; });
  }
  $('btn-wizard').onclick = function () { openWizard(null); };
  $('wiz-close').onclick = closeWizard;
  $('wiz-profile').onchange = function () { wiz.name = this.value || null; wizSave(); wizKey = null; renderWizardIfChanged(); };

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
  $('btn-new-profile').onclick = function () { editProfile(null); };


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
          (pa.source === 'manuel' ? tx('saisi à la main') : tx('mesuré')) + (pa.temp ? tx(' à ') + Math.round(pa.temp) + ' °C' : '') + (pa.date ? tx(' le ') + dateShort(pa.date) : ''));
      json.adaptive_pressure_advance = ['0'];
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
  function runCheck(file) {
    var prof = $('chk-profile').value;
    $('chk-result').innerHTML = '';
    $('chk-result').appendChild(h('p', { 'class': 'muted small', text: tx('Lecture de ') + file + '…' }));
    checkWanted = file;
    return mr.gcode('INDX_AUTO_PA_CHECK FILE="' + file.replace(/"/g, '') + '"' + (prof ? ' FILAMENT=' + prof : ''))
      .catch(function (e) { $('chk-result').innerHTML = ''; toast(e.message, true); });
  }
  var checkWanted = null, checkKey = null;
  function loadGcodes() {
    var box = $('chk-files');
    if (!mr.connected) return;
    mr.call('server.files.list', { root: 'gcodes' }).then(function (files) {
      files = (files || []).filter(function (f) { return /\.(gcode|g|gco)$/i.test(f.path); })
        .sort(function (a, b) { return b.modified - a.modified; }).slice(0, 8);
      box.innerHTML = '';
      if (!files.length) box.appendChild(h('p', { 'class': 'muted small', text: tx('Aucun G-code sur l\'imprimante.') }));
      files.forEach(function (f) {
        box.appendChild(h('div', { 'class': 'chk-file' }, [
          h('span', { 'class': 'name', title: f.path, text: f.path }),
          h('span', { 'class': 'muted small', text: new Date(f.modified * 1000).toLocaleString(IapLang.locale, { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) }),
          h('button', { type: 'button', 'class': 'small', text: tx('Comparer'), onclick: function () { runCheck(f.path); } })]));
      });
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
  function renderCheck() {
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
    if (!mr.connected || !klippyReady()) { renderCalib(); return Promise.resolve(); }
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
      return pre.then(function () {
        return mr.call('printer.objects.query', { objects: want });
      }).then(function (q) {
        calData = { objects: objects, status: q.status || {} };
        renderCalib();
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

  function renderCalib() {
    var box = $('cal-list');
    if (!box) return;
    box.innerHTML = '';
    if (!calData) {
      box.appendChild(h('div', { 'class': 'empty', text: klippyReady() ? tx('Lecture…') : tx('Klipper n’est pas prêt.') }));
      return;
    }
    var model = buildCalib({ objects: calData.objects, status: calData.status, autopa: st.indx_auto_pa || {} });
    var c = calCounts(model);
    $('cal-count').textContent = c.miss ? '(' + c.miss + tx(' à faire)') : '';
    $('cal-summary').textContent = c.ok + tx(' faites, ') + (c.miss ? c.miss + tx(' à faire ou à refaire.') : tx('rien à faire.'));
    if (model.pending) {
      box.appendChild(h('div', { 'class': 'banner' }, [
        tx('Des valeurs calibrées attendent SAVE_CONFIG : elles sont perdues au prochain redémarrage. '),
        h('button', { type: 'button', 'class': 'small', 'data-needs-idle': '1', text: 'SAVE_CONFIG',
          onclick: function () { runCalibCmd({ label: tx('Enregistrer la config'), cmd: 'SAVE_CONFIG', run: 'SAVE_CONFIG', restart: true }); } })
      ]));
    }
    model.groups.forEach(function (g) {
      box.appendChild(h('h3', { 'class': 'cal-group', text: g.title }));
      g.rows.forEach(function (r) {
        if (r.parts) {
          box.appendChild(h('div', { 'class': 'cal-row' }, [
            (function () {
              // an optional part (the temperature test) does not keep a row from done
              var done = r.parts.every(function (x) { return x.state === 'ok' || x.state === 'opt'; });
              var todo = r.parts.some(function (x) { return x.state === 'todo'; });
              var some = r.parts.some(function (x) { return x.state === 'ok'; });
              return h('span', { 'class': 'state ' + (done ? 'ok' : todo ? 'todo' : some ? 'info' : 'none'),
                text: done ? tx('fait') : todo ? tx('à faire') : some ? tx('en partie') : tx('pas mesuré') });
            })(),
            h('div', {}, [h('div', { 'class': 'what', text: r.label }),
              h('div', { 'class': 'detail', text: r.parts.map(function (x) { return x.what + ' ' + x.text; }).join(' · ') })]),
            h('div', { 'class': 'actions' }, r.parts.map(function (x) {
              var what = { pa: 'PA', flow: tx('débit'), retract: tx('rétraction'), temps: tx('températures'), flow_ratio: tx('flow ratio') }[x.kind];
              if (x.kind === 'flow_ratio') {
                return h('button', { type: 'button', 'class': 'small', 'data-needs-idle': '1', title: tx('Prépare le test de flow ratio à imprimer (INDX_FLOW_RATIO_TEST)'),
                  text: (x.state === 'ok' ? tx('Refaire ') : tx('Tester ')) + what, onclick: function () { flowTestPrepare(r.filament); } });
              }
              return h('button', { type: 'button', 'class': 'small', 'data-needs-idle': '1',
                text: (x.state === 'ok' ? tx('Refaire ') : (x.kind === 'temps' ? tx('Tester ') : tx('Mesurer '))) + what,
                title: x.kind === 'retract' ? 'INDX_RETRACT_TEST FILAMENT=' + r.filament
                  : x.kind === 'temps' ? 'INDX_FLOW_TEMPS FILAMENT=' + r.filament : '',
                onclick: function () { measureWith(x.kind, r.filament); } });
            }))
          ]));
          return;
        }
        var btn = r.cmd ? h('button', { type: 'button', 'class': 'small' + (r.state === 'ok' || r.state === 'opt' ? '' : ' primary'), 'data-needs-idle': '1',
          text: r.run || tx('Lancer'), title: r.cmd, onclick: function () { runCalibCmd(r); } }) : null;
        box.appendChild(h('div', { 'class': 'cal-row' }, [
          h('span', { 'class': 'state ' + r.state, text: STATE_LABEL[r.state] || r.state }),
          h('div', {}, [h('div', { 'class': 'what', text: r.label }), r.detail ? h('div', { 'class': 'detail', text: r.detail }) : null]),
          h('div', { 'class': 'actions' }, [btn])
        ]));
      });
    });
    if (!model.groups.length) box.appendChild(h('div', { 'class': 'empty', text: tx('Rien à afficher.') }));
    updateStatus();
  }
  $('btn-cal-refresh').onclick = function () { loadCalib(true); };

  // ------------------------------------------------------------------ start
  updateStatus();
  mr.connect();
  window.IAP = { state: st, reload: loadResults, buildCalib: buildCalib, buildOrca: buildOrca, ofdSearch: ofdSearch,
                  orcaParentFor: orcaParentFor, brandFromOfd: brandFromOfd, rangeWarn: rangeWarn,
                  wizardSteps: wizardSteps, wizardCurrent: wizardCurrent, orcaSig: orcaSig,
                  flowTestPick: flowTestPick };   // for debugging from the console
})();
