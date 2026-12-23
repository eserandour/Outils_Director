/* Moteur Director — noyau Lingo : valeurs, opérateurs, listes, conversions.
   Les scripts décompilés (data/*.js) appellent ces fonctions via l'objet L. */
'use strict';
(function (W) {
  const LOOP = W.LOOP = W.LOOP || {};

  // ---------------------------------------------------------------- valeurs
  class LFloat { constructor(v) { this.v = v; } }
  class Sym {
    constructor(name) { this.name = name; this.key = name.toLowerCase(); }
  }
  const SYMS = new Map();
  function S(name) {
    const k = String(name).toLowerCase();
    let s = SYMS.get(k);
    if (!s) { s = new Sym(name); SYMS.set(k, s); }
    return s;
  }
  function F(v) { return new LFloat(v); }

  class LList {
    constructor(items) { this.items = items || []; this.sorted = false; }
  }
  class PList {
    constructor(keys, vals) { this.keys = keys || []; this.vals = vals || []; this.sorted = false; }
    find(k) {
      for (let i = 0; i < this.keys.length; i++) if (keyEq(this.keys[i], k)) return i;
      return -1;
    }
  }
  class LPoint { constructor(x, y) { this.x = x; this.y = y; } }
  class LRect { constructor(l, t, r, b) { this.l = l; this.t = t; this.r = r; this.b = b; } }
  class LColor { constructor(r, g, b) { this.r = r; this.g = g; this.b = b; } }

  const VOID = undefined;

  function isNum(x) { return typeof x === 'number' || x instanceof LFloat; }
  function isFloat(x) { return x instanceof LFloat; }
  function num(x) {
    if (typeof x === 'number') return x;
    if (x instanceof LFloat) return x.v;
    if (x === VOID || x === null) return 0;
    if (typeof x === 'string') { const n = parseFloat(x); return isNaN(n) ? 0 : n; }
    if (typeof x === 'boolean') return x ? 1 : 0;
    return 0;
  }
  // nombre Lingo depuis une chaîne (entier si possible)
  function toNumber(x) {
    if (typeof x === 'string') {
      const t = x.trim();
      if (/^[-+]?\d+$/.test(t)) return parseInt(t, 10);
      const f = parseFloat(t);
      return isNaN(f) ? VOID : F(f);
    }
    return x;
  }
  function mk(v, flt) { return flt ? F(v) : v; }
  function intOf(v) { // conversion Lingo integer() : arrondi
    const n = num(v);
    return n >= 0 ? Math.floor(n + 0.5) : -Math.floor(-n + 0.5);
  }

  // ---------------------------------------------------------------- arithmétique
  function arith(a, b, op) {
    if (a instanceof LList || b instanceof LList) return listArith(a, b, op);
    if (a instanceof LPoint || b instanceof LPoint || a instanceof LRect || b instanceof LRect)
      return geoArith(a, b, op);
    if (a instanceof LColor || b instanceof LColor) return colorArith(a, b, op);
    if (typeof a === 'string') a = toNumber(a);
    if (typeof b === 'string') b = toNumber(b);
    const flt = isFloat(a) || isFloat(b);
    const x = num(a), y = num(b);
    switch (op) {
      case '+': return mk(x + y, flt);
      case '-': return mk(x - y, flt);
      case '*': return mk(x * y, flt);
      case '/':
        if (flt) return F(y === 0 ? (x === 0 ? 0 : x / 0) : x / y);
        if (y === 0) { warn('division par zéro'); return 0; }
        return Math.trunc(x / y);
      case 'mod':
        if (y === 0) { warn('mod zéro'); return 0; }
        return mk(flt ? x % y : Math.trunc(x) % Math.trunc(y), false);
    }
    return 0;
  }
  function listArith(a, b, op) {
    if (a instanceof LList && b instanceof LList) {
      const n = Math.min(a.items.length, b.items.length), out = [];
      for (let i = 0; i < n; i++) out.push(arith(a.items[i], b.items[i], op));
      return new LList(out);
    }
    if (a instanceof LList) return new LList(a.items.map(v => arith(v, b, op)));
    return new LList(b.items.map(v => arith(a, v, op)));
  }
  function geoParts(v) {
    if (v instanceof LPoint) return [v.x, v.y];
    if (v instanceof LRect) return [v.l, v.t, v.r, v.b];
    if (v instanceof LList) return v.items.slice();
    return null;
  }
  function geoArith(a, b, op) {
    const pa = geoParts(a), pb = geoParts(b);
    let res;
    if (pa && pb) {
      const n = Math.min(pa.length, pb.length);
      res = [];
      for (let i = 0; i < n; i++) res.push(arith(pa[i], pb[i], op));
    } else if (pa) res = pa.map(v => arith(v, b, op));
    else res = pb.map(v => arith(a, v, op));
    if (res.length === 2) return new LPoint(res[0], res[1]);
    if (res.length === 4) return new LRect(res[0], res[1], res[2], res[3]);
    return new LList(res);
  }
  function colorArith(a, b, op) {
    const ca = a instanceof LColor ? a : null, cb = b instanceof LColor ? b : null;
    const f = (x, y) => Math.max(0, Math.min(255, Math.round(num(arith(x, y, op)))));
    if (ca && cb) return new LColor(f(ca.r, cb.r), f(ca.g, cb.g), f(ca.b, cb.b));
    if (ca) return new LColor(f(ca.r, b), f(ca.g, b), f(ca.b, b));
    return new LColor(f(a, cb.r), f(a, cb.g), f(a, cb.b));
  }

  // ---------------------------------------------------------------- comparaisons
  function keyEq(a, b) {
    if (a instanceof Sym && b instanceof Sym) return a === b;
    return eqb(a, b);
  }
  function eqb(a, b) {
    if (a === b) return true;
    if (a === VOID || b === VOID) return false;
    if (isNum(a) && isNum(b)) return num(a) === num(b);
    if (typeof a === 'string' && typeof b === 'string') return a.toLowerCase() === b.toLowerCase();
    if (typeof a === 'string' && isNum(b)) { const n = toNumber(a); return n !== VOID && num(n) === num(b); }
    if (isNum(a) && typeof b === 'string') return eqb(b, a);
    if (a instanceof Sym && typeof b === 'string') return a.key === b.toLowerCase();
    if (typeof a === 'string' && b instanceof Sym) return b.key === a.toLowerCase();
    if (a instanceof LList && b instanceof LList) {
      if (a.items.length !== b.items.length) return false;
      for (let i = 0; i < a.items.length; i++) if (!eqb(a.items[i], b.items[i])) return false;
      return true;
    }
    if (a instanceof PList && b instanceof PList) {
      if (a.keys.length !== b.keys.length) return false;
      for (let i = 0; i < a.keys.length; i++)
        if (!keyEq(a.keys[i], b.keys[i]) || !eqb(a.vals[i], b.vals[i])) return false;
      return true;
    }
    if (a instanceof LPoint && b instanceof LPoint) return eqb(a.x, b.x) && eqb(a.y, b.y);
    if (a instanceof LRect && b instanceof LRect)
      return eqb(a.l, b.l) && eqb(a.t, b.t) && eqb(a.r, b.r) && eqb(a.b, b.b);
    if (a instanceof LColor && b instanceof LColor) return a.r === b.r && a.g === b.g && a.b === b.b;
    if (a && b && a.isRef && b.isRef) return a.same(b);
    return false;
  }
  function cmp(a, b) {
    if (typeof a === 'string' && typeof b === 'string') {
      const x = a.toLowerCase(), y = b.toLowerCase();
      return x < y ? -1 : x > y ? 1 : 0;
    }
    const x = num(typeof a === 'string' ? toNumber(a) : a), y = num(typeof b === 'string' ? toNumber(b) : b);
    return x < y ? -1 : x > y ? 1 : 0;
  }
  function truth(v) {
    if (v === VOID || v === null) return false;
    if (typeof v === 'number') return v !== 0;
    if (v instanceof LFloat) return v.v !== 0;
    if (typeof v === 'boolean') return v;
    if (typeof v === 'string') { const n = toNumber(v); return n !== VOID && num(n) !== 0; }
    return true;
  }

  // ---------------------------------------------------------------- chaînes
  let floatPrecision = 4;
  function fmtFloat(v) {
    if (!isFinite(v)) return v > 0 ? 'INF' : (v < 0 ? '-INF' : 'NAN');
    return floatPrecision > 0 ? v.toFixed(floatPrecision) : String(Math.round(v));
  }
  function str(v) { // string() Lingo
    if (v === VOID || v === null) return '';
    if (typeof v === 'string') return v;
    if (typeof v === 'number') return String(v);
    if (v instanceof LFloat) return fmtFloat(v.v);
    if (v instanceof Sym) return v.name;
    return repr(v);
  }
  function repr(v) { // représentation dans une liste
    if (v === VOID || v === null) return '<Void>';
    if (typeof v === 'string') return '"' + v + '"';
    if (typeof v === 'number') return String(v);
    if (v instanceof LFloat) return fmtFloat(v.v);
    if (v instanceof Sym) return '#' + v.name;
    if (v instanceof LList) return '[' + v.items.map(repr).join(', ') + ']';
    if (v instanceof PList) {
      if (!v.keys.length) return '[:]';
      return '[' + v.keys.map((k, i) => repr(k) + ': ' + repr(v.vals[i])).join(', ') + ']';
    }
    if (v instanceof LPoint) return 'point(' + repr(v.x) + ', ' + repr(v.y) + ')';
    if (v instanceof LRect) return 'rect(' + [v.l, v.t, v.r, v.b].map(repr).join(', ') + ')';
    if (v instanceof LColor) return 'rgb( ' + v.r + ', ' + v.g + ', ' + v.b + ' )';
    if (v && v.lingoRepr) return v.lingoRepr();
    return String(v);
  }

  // ---------------------------------------------------------------- copies
  function dup(v) {
    if (v instanceof LList) { const l = new LList(v.items.map(dup)); l.sorted = v.sorted; return l; }
    if (v instanceof PList) { const l = new PList(v.keys.slice(), v.vals.map(dup)); l.sorted = v.sorted; return l; }
    if (v instanceof LPoint) return new LPoint(v.x, v.y);
    if (v instanceof LRect) return new LRect(v.l, v.t, v.r, v.b);
    if (v instanceof LColor) return new LColor(v.r, v.g, v.b);
    return v;
  }

  // ---------------------------------------------------------------- listes
  function listAdd(l, v) {
    if (l instanceof LList) {
      if (l.sorted) {
        let i = 0;
        while (i < l.items.length && cmp(l.items[i], v) <= 0) i++;
        l.items.splice(i, 0, v);
      } else l.items.push(v);
    }
    return VOID;
  }
  function listAddAt(l, pos, v) {
    pos = intOf(pos);
    if (l instanceof LList) {
      while (l.items.length < pos - 1) l.items.push(0);
      l.items.splice(pos - 1, 0, v);
    }
  }
  function listGetAt(l, i) {
    if (l instanceof LList) {
      const k = intOf(i);
      if (k < 1 || k > l.items.length) { warn('index hors limites ' + k + ' / ' + l.items.length); return VOID; }
      return l.items[k - 1];
    }
    if (l instanceof PList) {
      if (isNum(i)) {
        const k = intOf(i);
        if (k < 1 || k > l.vals.length) { warn('index hors limites'); return VOID; }
        return l.vals[k - 1];
      }
      const p = l.find(i);
      return p < 0 ? VOID : l.vals[p];
    }
    if (l instanceof LPoint) { const k = intOf(i); return k === 1 ? l.x : k === 2 ? l.y : VOID; }
    if (l instanceof LRect) { const k = intOf(i); return [l.l, l.t, l.r, l.b][k - 1]; }
    if (typeof l === 'string') return l.charAt(intOf(i) - 1);
    warn('getAt sur une non-liste'); return VOID;
  }
  function listSetAt(l, i, v) {
    if (l instanceof LList) {
      const k = intOf(i);
      while (l.items.length < k) l.items.push(0);
      l.items[k - 1] = v;
      return;
    }
    if (l instanceof PList) {
      if (isNum(i)) { const k = intOf(i); if (k >= 1 && k <= l.vals.length) l.vals[k - 1] = v; return; }
      const p = l.find(i);
      if (p < 0) { l.keys.push(i); l.vals.push(v); } else l.vals[p] = v;
      return;
    }
    if (l instanceof LPoint) { const k = intOf(i); if (k === 1) l.x = v; else l.y = v; return; }
    if (l instanceof LRect) { const k = intOf(i); const f = ['l', 't', 'r', 'b'][k - 1]; if (f) l[f] = v; }
  }
  function count(v) {
    if (v instanceof LList) return v.items.length;
    if (v instanceof PList) return v.keys.length;
    if (v instanceof LPoint) return 2;
    if (v instanceof LRect) return 4;
    if (typeof v === 'string') return v.length;
    return 0;
  }
  function listMethod(l, name, args) {
    const a = args;
    switch (name) {
      case 'getat': return listGetAt(l, a[0]);
      case 'setat': listSetAt(l, a[0], a[1]); return VOID;
      case 'count': return count(l);
      case 'add': listAdd(l, a[0]); return VOID;
      case 'append': if (l instanceof LList) l.items.push(a[0]); return VOID;
      case 'addat': listAddAt(l, a[0], a[1]); return VOID;
      case 'deleteat':
        if (l instanceof LList) { const k = intOf(a[0]); if (k >= 1 && k <= l.items.length) l.items.splice(k - 1, 1); }
        else if (l instanceof PList) { const k = intOf(a[0]); if (k >= 1 && k <= l.keys.length) { l.keys.splice(k - 1, 1); l.vals.splice(k - 1, 1); } }
        return VOID;
      case 'deleteone': {
        if (l instanceof LList) { const k = l.items.findIndex(x => eqb(x, a[0])); if (k >= 0) l.items.splice(k, 1); }
        return VOID;
      }
      case 'getlast': return l instanceof LList ? l.items[l.items.length - 1] : (l instanceof PList ? l.vals[l.vals.length - 1] : VOID);
      case 'getone': case 'getpos': {
        if (l instanceof LList) { const k = l.items.findIndex(x => eqb(x, a[0])); return k + 1; }
        if (l instanceof PList) { const k = l.vals.findIndex(x => eqb(x, a[0])); return k < 0 ? 0 : (name === 'getone' ? l.keys[k] : k + 1); }
        return 0;
      }
      case 'sort':
        if (l instanceof LList) { l.items.sort(cmp); l.sorted = true; }
        else if (l instanceof PList) {
          const idx = l.keys.map((k, i) => i).sort((x, y) => cmp(str(l.keys[x]), str(l.keys[y])));
          l.keys = idx.map(i => l.keys[i]); l.vals = idx.map(i => l.vals[i]); l.sorted = true;
        }
        return VOID;
      case 'getprop': case 'getaprop': {
        if (l instanceof PList) { const p = l.find(a[0]); if (p < 0) { if (name === 'getprop') warn('propriété absente ' + repr(a[0])); return VOID; } return l.vals[p]; }
        if (l instanceof LList) return listGetAt(l, a[0]);
        return VOID;
      }
      case 'setprop': case 'setaprop': case 'addprop':
        if (l instanceof PList) {
          if (name === 'addprop') { l.keys.push(a[0]); l.vals.push(a[1]); }
          else listSetAt(l, a[0], a[1]);
        }
        return VOID;
      case 'getpropat': return l instanceof PList ? l.keys[intOf(a[0]) - 1] : VOID;
      case 'deleteprop':
        if (l instanceof PList) { const p = l.find(a[0]); if (p >= 0) { l.keys.splice(p, 1); l.vals.splice(p, 1); } }
        return VOID;
      // findPos sur une liste simple : Director rend la position de la valeur, comme getPos
      case 'findpos': if (l instanceof PList) return l.find(a[0]) + 1 || VOID;
        if (l instanceof LList) { for (let i = 0; i < l.items.length; i++) if (eqb(l.items[i], a[0])) return i + 1; return 0; }
        return VOID;
      case 'duplicate': return dup(l);
      case 'max': return (l.items || l.vals).reduce((m, x) => (m === VOID || cmp(x, m) > 0 ? x : m), VOID);
      case 'min': return (l.items || l.vals).reduce((m, x) => (m === VOID || cmp(x, m) < 0 ? x : m), VOID);
    }
    return LOOP.NOT_HANDLED;
  }

  // ---------------------------------------------------------------- analyse de littéraux (listes d'initialisation de la partition)
  function parseLiteral(s) {
    let p = 0;
    const ws = () => { while (p < s.length && /\s/.test(s[p])) p++; };
    function val() {
      ws();
      const c = s[p];
      if (c === '[') {
        p++; ws();
        if (s[p] === ':') { p++; ws(); p++; return new PList(); }
        if (s[p] === ']') { p++; return new LList(); }
        const first = val(); ws();
        if (s[p] === ':') {
          const keys = [], vals = [];
          p++; keys.push(first); vals.push(val()); ws();
          while (s[p] === ',') { p++; keys.push(val()); ws(); p++; vals.push(val()); ws(); }
          p++; return new PList(keys, vals);
        }
        const items = [first];
        while (s[p] === ',') { p++; items.push(val()); ws(); }
        p++; return new LList(items);
      }
      if (c === '"') {
        const e = s.indexOf('"', p + 1);
        const r = s.slice(p + 1, e); p = e + 1; return r;
      }
      if (c === '#') {
        p++; const m = /^[A-Za-z_0-9À-ɏ]*/.exec(s.slice(p))[0]; p += m.length; return S(m);
      }
      // acteur ou sprite écrits en clair : « (member 27 of castLib 1) », « member 3 », « (sprite 4) »
      const ref = /^\(?\s*(member|sprite)\s+(\d+)(?:\s+of\s+castlib\s+(\d+))?\s*\)?/i.exec(s.slice(p));
      if (ref) {
        p += ref[0].length;
        if (ref[1].toLowerCase() === 'sprite') return LOOP.literalSprite ? LOOP.literalSprite(+ref[2]) : VOID;
        return LOOP.literalMember ? LOOP.literalMember(+ref[2], ref[3] ? +ref[3] : 1) : VOID;
      }
      if (c === '(') { p++; const v = val(); ws(); if (s[p] === ')') p++; return v; }
      const m = /^[-+]?\d+(\.\d+)?(e[-+]?\d+)?/i.exec(s.slice(p));
      if (m) { p += m[0].length; return m[1] || m[2] ? F(parseFloat(m[0])) : parseInt(m[0], 10); }
      const w = /^[A-Za-z_]+/.exec(s.slice(p));
      if (w) {
        p += w[0].length;
        const k = w[0].toLowerCase();
        if (k === 'void') return VOID;
        if (k === 'true') return 1;
        if (k === 'false') return 0;
        if (k === 'empty') return '';
        ws();
        if (s[p] === '(') { // rgb(...), point(...), rect(...)
          p++; const args = []; ws();
          while (s[p] !== ')') { args.push(val()); ws(); if (s[p] === ',') p++; ws(); }
          p++;
          if (k === 'rgb') return new LColor(num(args[0]), num(args[1]), num(args[2]));
          if (k === 'point') return new LPoint(args[0], args[1]);
          if (k === 'rect') return new LRect(args[0], args[1], args[2], args[3]);
          return VOID;
        }
        return S(w[0]);
      }
      p++;
      return VOID;
    }
    try { return val(); } catch (e) { warn('littéral illisible ' + s); return VOID; }
  }

  // ---------------------------------------------------------------- journal
  const seen = new Set();
  function warn(msg) {
    if (LOOP._silence) return;
    if (seen.has(msg)) return;
    seen.add(msg);
    if (seen.size < 300) console.warn('[moteur]', msg);
  }

  Object.assign(LOOP, {
    LFloat, Sym, LList, PList, LPoint, LRect, LColor, VOID, S, F,
    isNum, isFloat, num, intOf, toNumber, arith, eqb, cmp, truth, str, repr, dup,
    listAdd, listAddAt, listGetAt, listSetAt, listMethod, count, parseLiteral, warn,
    setFloatPrecision(n) { floatPrecision = n; }, getFloatPrecision() { return floatPrecision; },
    NOT_HANDLED: { notHandled: true },
  });
})(window);
