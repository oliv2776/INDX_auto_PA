/* INDX auto PA - Moonraker websocket client (JSON-RPC 2.0)
 * The page is served by Moonraker (or through the nginx of Mainsail or
 * Fluidd, which passes /websocket and /server/ on), so Moonraker is the
 * page's own origin. AGPL-3.0. */
(function () {
  'use strict';

  function Moonraker() {
    this.ws = null;
    this.nextId = 1;
    this.pending = {};
    this.handlers = {};
    this.connected = false;
    this.retry = 0;
  }

  Moonraker.prototype.wsUrl = function () {
    var proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
    return proto + '//' + location.host + '/websocket';
  };

  Moonraker.prototype.on = function (event, fn) {
    (this.handlers[event] = this.handlers[event] || []).push(fn);
  };

  Moonraker.prototype.emit = function (event, arg) {
    (this.handlers[event] || []).forEach(function (fn) {
      try { fn(arg); } catch (e) { console.error(e); }
    });
  };

  Moonraker.prototype.connect = function () {
    var self = this;
    var ws;
    try { ws = new WebSocket(this.wsUrl()); } catch (e) { this._later(); return; }
    this.ws = ws;
    ws.onopen = function () {
      self.connected = true;
      self.retry = 0;
      self.call('server.connection.identify', {
        client_name: 'INDX auto PA', version: '0.3.0', type: 'web', url: 'https://github.com/oliv2776/INDX_auto_PA'
      }).catch(function () { /* older Moonraker */ });
      self.emit('open');
    };
    ws.onmessage = function (ev) {
      var msg;
      try { msg = JSON.parse(ev.data); } catch (e) { return; }
      if (msg.id != null && self.pending[msg.id]) {
        var p = self.pending[msg.id];
        delete self.pending[msg.id];
        if (msg.error) p.reject(new Error(msg.error.message || String(msg.error.code)));
        else p.resolve(msg.result);
      } else if (msg.method) {
        self.emit(msg.method, msg.params || []);
      }
    };
    ws.onclose = function () {
      var was = self.connected;
      self.connected = false;
      Object.keys(self.pending).forEach(function (id) {
        self.pending[id].reject(new Error('connexion à Moonraker perdue'));
      });
      self.pending = {};
      if (was) self.emit('close');
      self._later();
    };
  };

  Moonraker.prototype._later = function () {
    var self = this;
    this.retry = Math.min(this.retry + 1, 6);
    setTimeout(function () { self.connect(); }, 500 * this.retry);
  };

  Moonraker.prototype.call = function (method, params) {
    var self = this;
    return new Promise(function (resolve, reject) {
      if (!self.ws || self.ws.readyState !== 1) {
        reject(new Error('pas connecté à Moonraker'));
        return;
      }
      var id = self.nextId++;
      self.pending[id] = { resolve: resolve, reject: reject };
      self.ws.send(JSON.stringify({ jsonrpc: '2.0', method: method, params: params || {}, id: id }));
    });
  };

  Moonraker.prototype.gcode = function (script) {
    return this.call('printer.gcode.script', { script: script });
  };

  /* config/<path> through the file manager */
  Moonraker.prototype.fileUrl = function (path) {
    return '/server/files/config/' + path.split('/').map(encodeURIComponent).join('/');
  };

  Moonraker.prototype.getJson = function (path) {
    return fetch(this.fileUrl(path), { cache: 'no-store' }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    });
  };

  /* writes config/<path>/<name> through the file manager */
  Moonraker.prototype.upload = function (path, name, text) {
    var fd = new FormData();
    fd.append('root', 'config');
    fd.append('path', path);
    fd.append('file', new Blob([text || ''], { type: 'text/plain' }), name);
    return fetch('/server/files/upload', { method: 'POST', body: fd }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    });
  };

  window.Moonraker = Moonraker;
})();
