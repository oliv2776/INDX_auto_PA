/* INDX auto PA - small SVG line/dot charts with a crosshair tooltip and a
 * legend that hides series. No dependency (the printer may be offline).
 * AGPL-3.0. */
(function () {
  'use strict';
  var NS = 'http://www.w3.org/2000/svg';

  function el(tag, attrs, parent) {
    var e = document.createElementNS(NS, tag);
    for (var k in attrs) if (attrs[k] != null) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }

  function finite(v) { return typeof v === 'number' && isFinite(v); }

  function niceStep(range, n) {
    var raw = range / Math.max(1, n);
    var p = Math.pow(10, Math.floor(Math.log10(raw)));
    var m = raw / p;
    return (m < 1.5 ? 1 : m < 3.5 ? 2 : m < 7.5 ? 5 : 10) * p;
  }

  function ticks(lo, hi, n) {
    var step = niceStep(hi - lo, n);
    var out = [];
    for (var v = Math.ceil(lo / step) * step; v <= hi + step * 1e-6; v += step) out.push(+v.toPrecision(12));
    return out;
  }

  function fmtAuto(v) {
    var a = Math.abs(v);
    if (a === 0) return '0';
    if (a >= 1000) return v.toFixed(0);
    if (a >= 10) return v.toFixed(1).replace(/\.0$/, '');
    if (a >= 0.1) return v.toFixed(2).replace(/\.?0+$/, '');
    if (a >= 0.001) return v.toFixed(4).replace(/\.?0+$/, '');
    return v.toExponential(1);
  }

  function nearestIndex(xs, x) {
    var best = -1, bd = Infinity;
    for (var i = 0; i < xs.length; i++) {
      if (!finite(xs[i])) continue;
      var d = Math.abs(xs[i] - x);
      if (d < bd) { bd = d; best = i; }
    }
    return best;
  }

  function Chart(host, opts) {
    this.host = host;
    this.opts = opts;
    this.hidden = {};
    host.classList.add('chart');
    host.innerHTML = '';
    this.head = document.createElement('div');
    this.head.className = 'chart-head';
    host.appendChild(this.head);
    this.box = document.createElement('div');
    this.box.className = 'chart-box';
    host.appendChild(this.box);
    this.tip = document.createElement('div');
    this.tip.className = 'chart-tip';
    this.tip.hidden = true;
    this.box.appendChild(this.tip);
    var self = this;
    if (window.ResizeObserver) {
      this.ro = new ResizeObserver(function () { self.draw(); });
      this.ro.observe(this.box);
    }
    this.drawHead();
    this.draw();
  }

  Chart.prototype.drawHead = function () {
    var o = this.opts, self = this;
    this.head.innerHTML = '';
    var t = document.createElement('div');
    t.className = 'chart-title';
    t.textContent = o.title || '';
    this.head.appendChild(t);
    var named = (o.series || []).filter(function (s) { return s.name; });
    if (named.length >= 2) {
      var lg = document.createElement('div');
      lg.className = 'chart-legend';
      named.forEach(function (s) {
        var b = document.createElement('button');
        b.type = 'button';
        b.className = 'legend-item';
        b.setAttribute('aria-pressed', self.hidden[s.name] ? 'false' : 'true');
        b.title = tx('Afficher ou masquer');
        var sw = document.createElement('span');
        sw.className = 'swatch' + (s.style === 'dots' ? ' dot' : '') + (s.dash ? ' dash' : '');
        sw.style.background = s.color;
        b.appendChild(sw);
        b.appendChild(document.createTextNode(s.name));
        b.onclick = function () {
          self.hidden[s.name] = !self.hidden[s.name];
          b.setAttribute('aria-pressed', self.hidden[s.name] ? 'false' : 'true');
          self.draw();
        };
        lg.appendChild(b);
      });
      this.head.appendChild(lg);
    }
  };

  Chart.prototype.draw = function () {
    var o = this.opts, self = this;
    var W = Math.max(280, this.box.clientWidth || 600);
    var H = o.height || 240;
    var M = { l: 54, r: 14, t: (o.vlines && o.vlines.length) ? 30 : 12, b: 38 };
    var pw = W - M.l - M.r, ph = H - M.t - M.b;
    var vis = (o.series || []).filter(function (s) { return !self.hidden[s.name]; });
    var xs = [], ys = [];
    vis.forEach(function (s) {
      for (var i = 0; i < s.x.length; i++) {
        if (finite(s.x[i]) && finite(s.y[i])) { xs.push(s.x[i]); ys.push(s.y[i]); }
      }
    });
    (o.vlines || []).forEach(function (v) { if (finite(v.x)) xs.push(v.x); });
    if (finite(o.hline)) ys.push(o.hline);
    var old = this.box.querySelector('svg');
    if (old) old.remove();
    var svg = el('svg', { width: W, height: H, viewBox: '0 0 ' + W + ' ' + H, role: 'img',
      'aria-label': (o.title || '') + (o.ylabel ? ', ' + o.ylabel : '') + (o.xlabel ? tx(' selon ') + o.xlabel : '') });
    this.box.insertBefore(svg, this.tip);
    if (!xs.length) {
      el('text', { x: W / 2, y: H / 2, 'text-anchor': 'middle', 'class': 'axis-label' }, svg).textContent = tx('pas de données');
      return;
    }
    var x0 = Math.min.apply(null, xs), x1 = Math.max.apply(null, xs);
    var y0 = Math.min.apply(null, ys), y1 = Math.max.apply(null, ys);
    if (o.yzero && y0 > 0) y0 = 0;
    if (x1 - x0 < 1e-12) { x0 -= 1; x1 += 1; }
    if (y1 - y0 < 1e-12) { var pad0 = Math.abs(y1) * 0.1 || 1; y0 -= pad0; y1 += pad0; }
    var py_ = (y1 - y0) * 0.06; y0 -= (o.yzero && y0 === 0) ? 0 : py_; y1 += py_;
    var px_ = (x1 - x0) * 0.02; x0 -= px_; x1 += px_;
    function X(v) { return M.l + (v - x0) / (x1 - x0) * pw; }
    function Y(v) { return M.t + (1 - (v - y0) / (y1 - y0)) * ph; }
    var xf = o.xfmt || fmtAuto, yf = o.yfmt || fmtAuto, xt = o.xtip || xf;

    var grid = el('g', { 'class': 'grid' }, svg);
    ticks(y0, y1, 5).forEach(function (v) {
      el('line', { x1: M.l, x2: W - M.r, y1: Y(v), y2: Y(v) }, grid);
      el('text', { x: M.l - 6, y: Y(v) + 4, 'text-anchor': 'end', 'class': 'tick' }, svg).textContent = yf(v);
    });
    ticks(x0, x1, Math.max(3, Math.floor(pw / 90))).forEach(function (v) {
      el('text', { x: X(v), y: H - M.b + 16, 'text-anchor': 'middle', 'class': 'tick' }, svg).textContent = xf(v);
    });
    el('line', { x1: M.l, x2: W - M.r, y1: M.t + ph, y2: M.t + ph, 'class': 'axis' }, svg);
    if (o.xlabel) el('text', { x: M.l + pw / 2, y: H - 4, 'text-anchor': 'middle', 'class': 'axis-label' }, svg).textContent = o.xlabel;
    if (o.ylabel) el('text', { x: 12, y: M.t + ph / 2, 'text-anchor': 'middle', 'class': 'axis-label',
      transform: 'rotate(-90 12 ' + (M.t + ph / 2) + ')' }, svg).textContent = o.ylabel;
    if (finite(o.hline) && o.hline >= y0 && o.hline <= y1) {
      el('line', { x1: M.l, x2: W - M.r, y1: Y(o.hline), y2: Y(o.hline), 'class': 'ref' }, svg);
    }
    (o.vlines || []).forEach(function (v, i) {
      if (!finite(v.x) || v.x < x0 || v.x > x1) return;
      el('line', { x1: X(v.x), x2: X(v.x), y1: v.label ? M.t - 4 : M.t, y2: M.t + ph, 'class': 'marker' }, svg);
      if (v.label) el('text', { x: X(v.x), y: M.t - 8 - 12 * (i % 2), 'text-anchor': 'middle', 'class': 'marker-label' }, svg).textContent = v.label;
    });

    var plot = el('g', {}, svg);
    vis.forEach(function (s) {
      var st = 'stroke:' + s.color + ';stroke-width:' + (s.width || 2) + (s.opacity ? ';opacity:' + s.opacity : '');
      if (s.style !== 'dots') {
        var seg = [];
        var flush = function () {
          if (seg.length > 1) el('polyline', { points: seg.join(' '), fill: 'none', style: st,
            'stroke-dasharray': s.dash ? '6 4' : null, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }, plot);
          seg = [];
        };
        for (var i = 0; i < s.x.length; i++) {
          if (finite(s.x[i]) && finite(s.y[i])) seg.push(X(s.x[i]).toFixed(1) + ',' + Y(s.y[i]).toFixed(1));
          else flush();
        }
        flush();
      }
      if (s.style === 'dots' || s.style === 'both') {
        for (var j = 0; j < s.x.length; j++) {
          if (!finite(s.x[j]) || !finite(s.y[j])) continue;
          el('circle', { cx: X(s.x[j]), cy: Y(s.y[j]), r: 4, 'class': 'pt',
            style: 'fill:' + s.color + (s.opacity ? ';opacity:' + s.opacity : '') }, plot);
        }
      }
    });

    // hover: crosshair and the nearest point of every visible series
    var cross = el('line', { y1: M.t, y2: M.t + ph, 'class': 'cross', visibility: 'hidden' }, svg);
    var dots = el('g', {}, svg);
    var hit = el('rect', { x: M.l, y: M.t, width: pw, height: ph, fill: 'transparent' }, svg);
    var tip = this.tip;
    function move(ev) {
      var r = svg.getBoundingClientRect();
      var mx = (ev.touches ? ev.touches[0].clientX : ev.clientX) - r.left;
      var xv = x0 + (mx - M.l) / pw * (x1 - x0);
      var rows = [], snapX = null;
      dots.innerHTML = '';
      vis.forEach(function (s) {
        if (s.noTip) return;
        var i = nearestIndex(s.x, xv);
        if (i < 0 || !finite(s.y[i])) return;
        if (snapX == null || Math.abs(s.x[i] - xv) < Math.abs(snapX - xv)) snapX = s.x[i];
        rows.push([s, s.x[i], s.y[i]]);
        el('circle', { cx: X(s.x[i]), cy: Y(s.y[i]), r: 5, 'class': 'hover-pt', style: 'fill:' + s.color }, dots);
      });
      if (!rows.length) { leave(); return; }
      cross.setAttribute('x1', X(snapX)); cross.setAttribute('x2', X(snapX));
      cross.setAttribute('visibility', 'visible');
      var html = '<div class="tip-x">' + (o.xlabel ? o.xlabel.replace(/ \(.*\)$/, '') + ' ' : '') + xt(snapX) + (o.xunit || '') + '</div>';
      rows.forEach(function (r_) {
        html += '<div><span class="swatch" style="background:' + r_[0].color + '"></span>' +
          (r_[0].name ? r_[0].name + tx(' : ') : '') + '<b>' + yf(r_[2]) + (o.yunit || '') + '</b>' +
          (Math.abs(r_[1] - snapX) > 1e-9 ? ' <span class="muted">(' + xt(r_[1]) + ')</span>' : '') + '</div>';
      });
      tip.innerHTML = html;
      tip.hidden = false;
      var tx = X(snapX) + 12;
      if (tx + tip.offsetWidth > W) tx = X(snapX) - 12 - tip.offsetWidth;
      tip.style.left = Math.max(0, tx) + 'px';
      tip.style.top = (M.t + 4) + 'px';
    }
    function leave() { cross.setAttribute('visibility', 'hidden'); dots.innerHTML = ''; tip.hidden = true; }
    hit.addEventListener('mousemove', move);
    hit.addEventListener('touchmove', move, { passive: true });
    hit.addEventListener('mouseleave', leave);
  };

  Chart.prototype.update = function (opts) {
    this.opts = opts;
    this.drawHead();
    this.draw();
  };

  window.IapChart = Chart;
  window.IapChart.fmt = fmtAuto;
})();
