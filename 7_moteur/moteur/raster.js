/* Moteur — rendu logiciel.
   Toutes les images (scène, traînées, textes, formes vectorielles, bitmaps) sont des tableaux de
   pixels calculés ici, en JavaScript. Le canevas de la page ne sert qu'à afficher le résultat
   (putImageData) : aucun pixel n'est jamais relu dans un canevas. Le portage fonctionne ainsi
   avec la protection renforcée contre le pistage de Firefox (privacy.resistFingerprinting, mode
   strict, LibreWolf, CanvasBlocker…) et quand la page est ouverte comme fichier local.

   SoftCanvas / SoftCtx reproduisent la partie de l'API Canvas 2D dont le moteur se sert :
   transformations, opacité globale, chemins (lignes, courbes de Bézier) remplis (pair-impair ou
   non nul) ou tracés (joints et bouts ronds), dégradés linéaires et radiaux, images (lissage
   bilinéaire ou plus proche voisin), texte (contours des polices de la page, data/glyphes.js). */
'use strict';
(function (W) {
  const LOOP = W.LOOP;

  // ------------------------------------------------------------ matrices [a, b, c, d, e, f]
  const mul = (m, n) => [
    m[0] * n[0] + m[2] * n[1], m[1] * n[0] + m[3] * n[1],
    m[0] * n[2] + m[2] * n[3], m[1] * n[2] + m[3] * n[3],
    m[0] * n[4] + m[2] * n[5] + m[4], m[1] * n[4] + m[3] * n[5] + m[5]];
  function inv(m) {
    const det = m[0] * m[3] - m[1] * m[2];
    if (!det) return null;
    const id = 1 / det;
    return [m[3] * id, -m[1] * id, -m[2] * id, m[0] * id, (m[2] * m[5] - m[3] * m[4]) * id, (m[1] * m[4] - m[0] * m[5]) * id];
  }
  const ID = [1, 0, 0, 1, 0, 0];
  // matrice construite par les mêmes appels que ceux d'un contexte de dessin (sprite → scène)
  class Mat {
    constructor(m) { this.m = m ? m.slice() : ID.slice(); }
    translate(x, y) { this.m = mul(this.m, [1, 0, 0, 1, x, y]); }
    scale(x, y) { this.m = mul(this.m, [x, 0, 0, y, 0, 0]); }
    rotate(a) { const c = Math.cos(a), s = Math.sin(a); this.m = mul(this.m, [c, s, -s, c, 0, 0]); }
    transform(a, b, c, d, e, f) { this.m = mul(this.m, [a, b, c, d, e, f]); }
    apply(x, y) { const m = this.m; return [m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]]; }
    inverse() { const i = inv(this.m); return i ? new Mat(i) : null; }
  }

  // ------------------------------------------------------------ couleurs
  const COLS = new Map();
  function parseColor(c) {
    if (typeof c !== 'string') return [0, 0, 0, 1];
    let v = COLS.get(c);
    if (v) return v;
    let m;
    if ((m = /^rgba?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*(?:,\s*([\d.]+)\s*)?\)$/i.exec(c))) v = [+m[1], +m[2], +m[3], m[4] === undefined ? 1 : +m[4]];
    else if ((m = /^#([0-9a-f]{6})$/i.exec(c))) { const n = parseInt(m[1], 16); v = [n >> 16, (n >> 8) & 255, n & 255, 1]; }
    else if ((m = /^#([0-9a-f]{3})$/i.exec(c))) v = [...m[1]].map(h => parseInt(h + h, 16)).concat(1);
    else if (c === 'transparent') v = [0, 0, 0, 0];
    else if (c === 'white') v = [255, 255, 255, 1];
    else v = [0, 0, 0, 1];
    COLS.set(c, v);
    return v;
  }

  class Gradient {
    constructor(type, a) { this.type = type; this.a = a; this.stops = []; }
    addColorStop(o, c) { this.stops.push([o, parseColor(c)]); this.stops.sort((p, q) => p[0] - q[0]); }
    // couleur au paramètre t (0..1), composantes et opacité
    at(t) {
      const s = this.stops;
      if (!s.length) return [0, 0, 0, 0];
      if (t <= s[0][0]) return s[0][1];
      for (let i = 1; i < s.length; i++) {
        if (t <= s[i][0]) {
          const a = s[i - 1], b = s[i], u = (t - a[0]) / Math.max(1e-9, b[0] - a[0]);
          return [a[1][0] + (b[1][0] - a[1][0]) * u, a[1][1] + (b[1][1] - a[1][1]) * u, a[1][2] + (b[1][2] - a[1][2]) * u, a[1][3] + (b[1][3] - a[1][3]) * u];
        }
      }
      return s[s.length - 1][1];
    }
  }

  // ------------------------------------------------------------ tampons de pixels
  // Un SoftCanvas a, comme un canevas, une largeur, une hauteur et un contexte ; ses pixels (RVBA,
  // opacité non prémultipliée) sont dans .data. Changer la taille efface le contenu.
  class SoftCanvas {
    constructor(w, h) { this._w = 0; this._h = 0; this.data = new Uint8ClampedArray(0); this._ctx = null; this.resize(w || 0, h || 0); }
    resize(w, h) {
      this._w = Math.max(0, w | 0); this._h = Math.max(0, h | 0);
      this.data = new Uint8ClampedArray(this._w * this._h * 4);
      if (this._ctx) this._ctx._reset();
    }
    get width() { return this._w; }
    set width(v) { this.resize(v, this._h); }
    get height() { return this._h; }
    set height(v) { this.resize(this._w, v); }
    getContext() { return this._ctx || (this._ctx = new SoftCtx(this)); }
  }
  // image déjà décodée (bitmap d'un acteur)
  class SoftImage {
    constructor(w, h, data) { this.width = w; this.height = h; this.data = data || new Uint8ClampedArray(w * h * 4); }
  }

  // pixels d'un acteur bitmap : palette RVBA + indices compressés PackBits (outils/media.py)
  function b64(s) {
    const bin = atob(s), out = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
    return out;
  }
  function unpackbits(src, n) {
    const out = new Uint8Array(n);
    let p = 0, o = 0;
    while (p < src.length && o < n) {
      const c = src[p++];
      if (c < 128) { for (let k = 0; k <= c && o < n; k++) out[o++] = src[p++]; }
      else { const v = src[p++]; for (let k = 0; k < 257 - c && o < n; k++) out[o++] = v; }
    }
    return out;
  }
  function decodeBitmap(w, h, pix) {
    const img = new SoftImage(w, h);
    if (!pix) return img;
    const pal = b64(pix.pal), bpi = pix.bpi || 1;
    const idx = unpackbits(b64(pix.idx), w * h * bpi), d = img.data;
    for (let i = 0, o = 0; i < w * h; i++, o += 4) {
      const k = (bpi === 1 ? idx[i] : (idx[2 * i] << 8) | idx[2 * i + 1]) * 4;
      d[o] = pal[k]; d[o + 1] = pal[k + 1]; d[o + 2] = pal[k + 2]; d[o + 3] = pal[k + 3];
    }
    return img;
  }

  // ------------------------------------------------------------ glyphes
  // contours des polices (data/glyphes.js), aplatis une fois pour toutes en unités de la police
  const GLY = new Map();
  // « 'OD serif gras' » (voir membres.js, cssOf) -> clé « serif-gras » de data/glyphes.js ; si ce
  // style manque, on se rabat sur le style normal de la famille, puis sur sans-normal
  function glyphFontKey(css) {
    const m = /od\s+(\w+)\s+(\w+)/i.exec(String(css));
    const F = LOOP.glyphFonts || {};
    if (m) {
      const k = m[1].toLowerCase() + '-' + m[2].toLowerCase();
      if (F[k]) return k;
      if (F[m[1].toLowerCase() + '-normal']) return m[1].toLowerCase() + '-normal';
    }
    return 'sans-normal';
  }
  function flattenGlyph(str, tol) {
    const polys = [];
    let cur = null, x = 0, y = 0;
    const re = /([MLQCZ])([^MLQCZ]*)/g; let m;
    while ((m = re.exec(str))) {
      const v = m[2].trim() ? m[2].trim().split(/\s+/).map(Number) : [];
      switch (m[1]) {
        case 'M': cur = [v[0], v[1]]; polys.push(cur); x = v[0]; y = v[1]; break;
        case 'L': cur.push(v[0], v[1]); x = v[0]; y = v[1]; break;
        case 'Q': {
          const dd = Math.hypot(x - 2 * v[0] + v[2], y - 2 * v[1] + v[3]);
          const n = Math.max(1, Math.min(64, Math.ceil(Math.sqrt(dd / (4 * tol)))));
          for (let i = 1; i <= n; i++) {
            const t = i / n, u = 1 - t;
            cur.push(u * u * x + 2 * u * t * v[0] + t * t * v[2], u * u * y + 2 * u * t * v[1] + t * t * v[3]);
          }
          x = v[2]; y = v[3]; break;
        }
        case 'C': {
          const dd = Math.max(Math.hypot(x - 2 * v[0] + v[2], y - 2 * v[1] + v[3]), Math.hypot(v[0] - 2 * v[2] + v[4], v[1] - 2 * v[3] + v[5]));
          const n = Math.max(1, Math.min(64, Math.ceil(Math.sqrt(0.75 * dd / tol))));
          for (let i = 1; i <= n; i++) {
            const t = i / n, u = 1 - t;
            cur.push(u * u * u * x + 3 * u * u * t * v[0] + 3 * u * t * t * v[2] + t * t * t * v[4],
              u * u * u * y + 3 * u * u * t * v[1] + 3 * u * t * t * v[3] + t * t * t * v[5]);
          }
          x = v[4]; y = v[5]; break;
        }
        case 'Z': break;
      }
    }
    return polys;
  }
  function glyph(key, ch) {
    const k = key + '|' + ch;
    let g = GLY.get(k);
    if (g !== undefined) return g;
    const F = LOOP.glyphFonts || {};
    const cp = ch.codePointAt(0);
    let font = F[key], e = font && font.g[cp];
    // caractère absent de la police : comme le navigateur, on le prend dans une autre police
    if (!e) for (const o of Object.keys(F)) if (F[o].g[cp]) { font = F[o]; e = font.g[cp]; break; }
    g = e ? { upm: font.upm, adv: e[0], polys: flattenGlyph(e[1], font.upm / 2400) } : null;
    GLY.set(k, g);
    return g;
  }
  function parseFont(f) {
    const m = /^\s*([\d.]+)px\s+(.*)$/.exec(f || '');
    return m ? { size: +m[1], key: glyphFontKey(m[2]) } : { size: 10, key: 'sans-normal' };
  }
  // avance d'un caractère (en pixels, non arrondie), d'après les métriques de la police
  function advance(font, ch) {
    const f = typeof font === 'string' ? parseFont(font) : font;
    const g = glyph(f.key, ch);
    return g ? g.adv * f.size / g.upm : 0;
  }

  // ------------------------------------------------------------ remplissage (couverture)
  // Couverture anticrénelée d'un ensemble de polygones (coordonnées de la cible) : 16 sous-lignes
  // par rangée de pixels, abscisses exactes. Appelle row(y, x0, cov) pour chaque rangée touchée.
  const SUB = 16;
  let ACC = new Float32Array(64), DIF = new Float32Array(64);
  function fillPolys(polys, evenOdd, W, H, row) {
    const E = [];
    let ymin = Infinity, ymax = -Infinity, xmin = Infinity, xmax = -Infinity;
    for (const p of polys) {
      const n = p.length >> 1;
      if (n < 2) continue;
      for (let i = 0; i < n; i++) {
        const x0 = p[2 * i], y0 = p[2 * i + 1], j = (i + 1) % n, x1 = p[2 * j], y1 = p[2 * j + 1];
        if (x0 < xmin) xmin = x0; if (x0 > xmax) xmax = x0;
        if (y0 === y1 || !isFinite(x0) || !isFinite(y0) || !isFinite(x1) || !isFinite(y1)) continue;
        const dir = y1 > y0 ? 1 : -1;
        const ya = Math.min(y0, y1), yb = Math.max(y0, y1), xa = y1 > y0 ? x0 : x1;
        E.push([ya, yb, xa, (x1 - x0) / (y1 - y0), dir]);
        if (ya < ymin) ymin = ya; if (yb > ymax) ymax = yb;
      }
    }
    if (!E.length) return;
    const Y0 = Math.max(0, Math.floor(ymin)), Y1 = Math.min(H, Math.ceil(ymax));
    const X0 = Math.max(0, Math.floor(xmin)), X1 = Math.min(W, Math.ceil(xmax) + 1);
    const w = X1 - X0;
    if (Y1 <= Y0 || w <= 0) return;
    if (ACC.length < w + 2) { ACC = new Float32Array(w + 64); DIF = new Float32Array(w + 64); }
    E.sort((a, b) => a[0] - b[0]);
    let next = 0;
    let act = [];
    const xs = [];
    const inc = 1 / SUB;
    for (let y = Y0; y < Y1; y++) {
      while (next < E.length && E[next][0] < y + 1) act.push(E[next++]);
      act = act.filter(e => e[1] > y);
      if (!act.length) { if (next >= E.length) break; continue; }
      ACC.fill(0, 0, w + 2); DIF.fill(0, 0, w + 2);
      let any = false;
      for (let s = 0; s < SUB; s++) {
        const sy = y + (s + 0.5) / SUB;
        xs.length = 0;
        for (const e of act) if (e[0] <= sy && sy < e[1]) xs.push(e[2] + (sy - e[0]) * e[3], e[4]);
        if (!xs.length) continue;
        // tri des intersections (paires x, sens)
        const n = xs.length >> 1, idx = new Array(n);
        for (let i = 0; i < n; i++) idx[i] = i;
        idx.sort((a, b) => xs[2 * a] - xs[2 * b]);
        let wind = 0;
        for (let k = 0; k < n; k++) {
          const i = idx[k], was = evenOdd ? (wind & 1) : wind !== 0;
          wind += evenOdd ? 1 : xs[2 * i + 1];
          const now = evenOdd ? (wind & 1) : wind !== 0;
          if (!was && now) xs._start = xs[2 * i];
          else if (was && !now) {
            let xl = Math.max(xs._start, X0) - X0, xr = Math.min(xs[2 * i], X1) - X0;
            if (xr <= xl) continue;
            any = true;
            const il = Math.floor(xl), ir = Math.floor(xr);
            if (il === ir) ACC[il] += (xr - xl) * inc;
            else {
              ACC[il] += (il + 1 - xl) * inc;
              DIF[il + 1] += inc; DIF[ir] -= inc;
              if (ir < w) ACC[ir] += (xr - ir) * inc;
            }
          }
        }
      }
      if (!any) continue;
      let run = 0;
      for (let x = 0; x < w; x++) { run += DIF[x]; ACC[x] = Math.min(1, ACC[x] + run); }
      row(y, X0, ACC, w);
    }
  }

  // Rendu net (sans lissage) d'un glyphe, à la manière de GDI : un pixel est allumé si son centre
  // est dans le contour (règle non nulle) ; un trait plus fin qu'un pixel, qui ne couvre aucun
  // centre, allume quand même le pixel du milieu (« dropout control »), en lignes et en colonnes.
  // Les accents et les traits fins des petites tailles ne disparaissent donc jamais.
  function crossings(polys, axis, c) { // intersections de la droite (y = c, ou x = c) avec les contours
    const out = [];
    for (const p of polys) {
      const n = p.length >> 1;
      for (let i = 0; i < n; i++) {
        const j = (i + 1) % n;
        const a0 = p[2 * i + axis], a1 = p[2 * j + axis], b0 = p[2 * i + 1 - axis], b1 = p[2 * j + 1 - axis];
        if (a0 === a1) continue;
        if ((c >= a0 && c < a1) || (c >= a1 && c < a0)) out.push(b0 + (c - a0) * (b1 - b0) / (a1 - a0), a1 > a0 ? 1 : -1);
      }
    }
    const n = out.length >> 1, idx = [...Array(n).keys()].sort((x, y) => out[2 * x] - out[2 * y]);
    const spans = [];
    let w = 0, start = 0;
    for (const i of idx) {
      const was = w !== 0; w += out[2 * i + 1];
      if (!was && w !== 0) start = out[2 * i];
      else if (was && w === 0) spans.push(start, out[2 * i]);
    }
    return spans;
  }
  function fillPolysBW(polys, W, H, set, dropoutOnly) {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const p of polys) for (let i = 0; i < p.length; i += 2) {
      if (p[i] < x0) x0 = p[i]; if (p[i] > x1) x1 = p[i]; if (p[i + 1] < y0) y0 = p[i + 1]; if (p[i + 1] > y1) y1 = p[i + 1];
    }
    if (x0 === Infinity) return;
    const on = new Set();
    const put = (x, y) => { if (x >= 0 && y >= 0 && x < W && y < H) on.add(y * W + x); };
    for (let y = Math.floor(y0); y <= Math.ceil(y1); y++) {
      const sp = crossings(polys, 1, y + 0.5);
      for (let k = 0; k < sp.length; k += 2) {
        const a = Math.ceil(sp[k] - 0.5), b = Math.ceil(sp[k + 1] - 0.5);
        if (b > a) { if (!dropoutOnly) for (let x = a; x < b; x++) put(x, y); }
        else put(Math.floor((sp[k] + sp[k + 1]) / 2), y);
      }
    }
    for (let x = Math.floor(x0); x <= Math.ceil(x1); x++) {
      const sp = crossings(polys, 0, x + 0.5);
      for (let k = 0; k < sp.length; k += 2) {
        const a = Math.ceil(sp[k] - 0.5), b = Math.ceil(sp[k + 1] - 0.5);
        if (b <= a) put(x, Math.floor((sp[k] + sp[k + 1]) / 2));
      }
    }
    for (const k of on) set(k);
  }

  // couverture d'un trait (joints et bouts ronds) : distance au segment le plus proche.
  // hwOf(dx, dy) : demi-épaisseur sur la cible d'un segment de direction (dx, dy) — une échelle
  // différente en x et en y (sprite étiré) épaissit le trait selon sa direction, comme un canevas.
  let MASK = new Float32Array(1024);
  function strokePolys(polys, hwOf, hwMax, W, H, rows) {
    const hw = hwMax;
    let xmin = Infinity, ymin = Infinity, xmax = -Infinity, ymax = -Infinity;
    for (const p of polys) for (let i = 0; i < p.length; i += 2) {
      if (p[i] < xmin) xmin = p[i]; if (p[i] > xmax) xmax = p[i];
      if (p[i + 1] < ymin) ymin = p[i + 1]; if (p[i + 1] > ymax) ymax = p[i + 1];
    }
    const pad = hw + 1;
    const X0 = Math.max(0, Math.floor(xmin - pad)), X1 = Math.min(W, Math.ceil(xmax + pad));
    const Y0 = Math.max(0, Math.floor(ymin - pad)), Y1 = Math.min(H, Math.ceil(ymax + pad));
    const w = X1 - X0, h = Y1 - Y0;
    if (w <= 0 || h <= 0) return;
    if (MASK.length < w * h) MASK = new Float32Array(w * h);
    MASK.fill(0, 0, w * h);
    const seg = (ax, ay, bx, by) => {
      const sh = hwOf(bx - ax, by - ay);
      // trait plus fin qu'un pixel : intensité proportionnelle à son épaisseur
      const thin = sh < 0.5, k = thin ? 2 * sh : 1, r = thin ? 0.5 : sh;
      const sx0 = Math.max(X0, Math.floor(Math.min(ax, bx) - pad)), sx1 = Math.min(X1, Math.ceil(Math.max(ax, bx) + pad));
      const sy0 = Math.max(Y0, Math.floor(Math.min(ay, by) - pad)), sy1 = Math.min(Y1, Math.ceil(Math.max(ay, by) + pad));
      const dx = bx - ax, dy = by - ay, L2 = dx * dx + dy * dy;
      for (let y = sy0; y < sy1; y++) {
        const py = y + 0.5, o = (y - Y0) * w - X0;
        for (let x = sx0; x < sx1; x++) {
          const px = x + 0.5;
          let t = L2 ? ((px - ax) * dx + (py - ay) * dy) / L2 : 0;
          t = t < 0 ? 0 : t > 1 ? 1 : t;
          const ex = px - ax - t * dx, ey = py - ay - t * dy;
          const d = Math.sqrt(ex * ex + ey * ey);
          let c = r + 0.5 - d;
          if (c <= 0) continue;
          if (c > 1) c = 1;
          c *= k;
          if (c > MASK[o + x]) MASK[o + x] = c;
        }
      }
    };
    for (const p of polys) {
      const n = p.length >> 1;
      for (let i = 0; i + 1 < n; i++) seg(p[2 * i], p[2 * i + 1], p[2 * i + 2], p[2 * i + 3]);
      if (p.closed && n > 2) seg(p[2 * n - 2], p[2 * n - 1], p[0], p[1]);
    }
    const line = new Float32Array(w);
    for (let y = 0; y < h; y++) {
      let any = false;
      for (let x = 0; x < w; x++) { const v = MASK[y * w + x]; line[x] = v; if (v) any = true; }
      if (any) rows(Y0 + y, X0, line, w);
    }
  }

  // ------------------------------------------------------------ contexte de dessin logiciel
  class SoftCtx {
    constructor(canvas) { this.canvas = canvas; this._reset(); }
    _reset() {
      this.m = ID.slice();
      this.globalAlpha = 1;
      this.fillStyle = '#000'; this.strokeStyle = '#000';
      this.lineWidth = 1; this.lineJoin = 'round'; this.lineCap = 'round';
      this.font = '10px sans-serif'; this.textBaseline = 'alphabetic';
      this.imageSmoothingEnabled = true; this.imageSmoothingQuality = 'low';
      this.globalCompositeOperation = 'source-over';
      this._stack = []; this._path = [];
    }
    save() {
      this._stack.push([this.m.slice(), this.globalAlpha, this.fillStyle, this.strokeStyle, this.lineWidth, this.font,
        this.textBaseline, this.imageSmoothingEnabled, this.globalCompositeOperation]);
    }
    restore() {
      const s = this._stack.pop();
      if (!s) return;
      [this.m, this.globalAlpha, this.fillStyle, this.strokeStyle, this.lineWidth, this.font,
        this.textBaseline, this.imageSmoothingEnabled, this.globalCompositeOperation] = s;
    }
    setTransform(a, b, c, d, e, f) { this.m = [a, b, c, d, e, f]; }
    resetTransform() { this.m = ID.slice(); }
    getTransform() { return new Mat(this.m); }
    transform(a, b, c, d, e, f) { this.m = mul(this.m, [a, b, c, d, e, f]); }
    translate(x, y) { this.m = mul(this.m, [1, 0, 0, 1, x, y]); }
    scale(x, y) { this.m = mul(this.m, [x, 0, 0, y, 0, 0]); }
    rotate(a) { const c = Math.cos(a), s = Math.sin(a); this.m = mul(this.m, [c, s, -s, c, 0, 0]); }
    _pt(x, y) { const m = this.m; return [m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]]; }

    // ---- chemins (stockés en coordonnées de la cible)
    beginPath() { this._path = []; this._cur = null; }
    moveTo(x, y) { const p = this._pt(x, y); this._cur = [p[0], p[1]]; this._cur.closed = false; this._path.push(this._cur); }
    lineTo(x, y) {
      if (!this._cur) return this.moveTo(x, y);
      const p = this._pt(x, y); this._cur.push(p[0], p[1]);
    }
    bezierCurveTo(x1, y1, x2, y2, x, y) {
      if (!this._cur) this.moveTo(x1, y1);
      const c = this._cur, n0 = c.length;
      const p0 = [c[n0 - 2], c[n0 - 1]], p1 = this._pt(x1, y1), p2 = this._pt(x2, y2), p3 = this._pt(x, y);
      const dd = Math.max(Math.hypot(p0[0] - 2 * p1[0] + p2[0], p0[1] - 2 * p1[1] + p2[1]), Math.hypot(p1[0] - 2 * p2[0] + p3[0], p1[1] - 2 * p2[1] + p3[1]));
      const n = Math.max(1, Math.min(200, Math.ceil(Math.sqrt(0.75 * dd / 0.05))));
      for (let i = 1; i <= n; i++) {
        const t = i / n, u = 1 - t;
        c.push(u * u * u * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t * t * t * p3[0],
          u * u * u * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t * t * t * p3[1]);
      }
    }
    closePath() {
      if (!this._cur) return;
      this._cur.closed = true;
      const x = this._cur[0], y = this._cur[1];
      this._cur = [x, y]; this._cur.closed = false; this._path.push(this._cur);
    }
    rect(x, y, w, h) { this.moveTo(x, y); this.lineTo(x + w, y); this.lineTo(x + w, y + h); this.lineTo(x, y + h); this.closePath(); }

    // ---- peinture d'une rangée de couverture
    _painter(style) {
      const ga = Math.max(0, Math.min(1, this.globalAlpha));
      if (style instanceof Gradient) {
        const g = style, im = inv(this.m) || ID, a = g.a;
        let f;
        if (g.type === 'radial') {
          const r = Math.max(1e-6, a[5]);
          f = (x, y) => Math.min(1, Math.hypot(x - a[0], y - a[1]) / r);
        } else {
          const dx = a[2] - a[0], dy = a[3] - a[1], L = dx * dx + dy * dy || 1;
          f = (x, y) => { const t = ((x - a[0]) * dx + (y - a[1]) * dy) / L; return t < 0 ? 0 : t > 1 ? 1 : t; };
        }
        // table de 1024 couleurs le long du dégradé
        const N = 1024, lut = new Float32Array((N + 1) * 4);
        for (let i = 0; i <= N; i++) { const c = g.at(i / N); lut.set([c[0], c[1], c[2], c[3] * ga], i * 4); }
        const out = [0, 0, 0, 0];
        const p = (px, py) => {
          const ux = im[0] * px + im[2] * py + im[4], uy = im[1] * px + im[3] * py + im[5];
          const k = Math.round(f(ux, uy) * N) * 4;
          out[0] = lut[k]; out[1] = lut[k + 1]; out[2] = lut[k + 2]; out[3] = lut[k + 3];
          return out;
        };
        return p;
      }
      const c = parseColor(style), out = [c[0], c[1], c[2], c[3] * ga];
      const p = () => out; p.solid = out;
      return p;
    }
    _blendRow(y, x0, cov, n, paint) {
      const cv = this.canvas, W = cv.width, D = cv.data;
      let o = (y * W + x0) * 4;
      const sc = paint.solid;
      if (sc) { // couleur unie : boucle directe
        const r = sc[0], g = sc[1], b = sc[2], pa = sc[3];
        for (let i = 0; i < n; i++, o += 4) {
          const c = cov[i];
          if (c <= 0) continue;
          const a = c * pa;
          if (a >= 1 && pa >= 1) { D[o] = r; D[o + 1] = g; D[o + 2] = b; D[o + 3] = 255; continue; }
          blend(D, o, r, g, b, a);
        }
        return;
      }
      for (let i = 0; i < n; i++, o += 4) {
        const c = cov[i];
        if (c <= 0) continue;
        const p = paint(x0 + i + 0.5, y + 0.5), a = c * p[3];
        if (a <= 0) continue;
        blend(D, o, p[0], p[1], p[2], a);
      }
    }
    fill(rule) {
      const cv = this.canvas, paint = this._painter(this.fillStyle);
      const polys = this._path.filter(p => p.length >= 4);
      fillPolys(polys, rule === 'evenodd', cv.width, cv.height, (y, x0, cov, n) => this._blendRow(y, x0, cov, n, paint));
    }
    stroke() {
      const cv = this.canvas, m = this.m, paint = this._painter(this.strokeStyle);
      const det = Math.abs(m[0] * m[3] - m[1] * m[2]);
      const hu = Math.max(0, this.lineWidth) / 2;
      if (hu <= 0 || !det) return;
      const im = inv(m);
      // demi-épaisseur sur la cible : hu × |det| × |v_util| / |v_cible|
      const hwOf = (dx, dy) => {
        const L = Math.hypot(dx, dy);
        if (!L) return hu * Math.sqrt(det);
        const ux = im[0] * dx + im[2] * dy, uy = im[1] * dx + im[3] * dy;
        return hu * det * Math.hypot(ux, uy) / L;
      };
      // borne : plus grande dilatation de la matrice
      const s1 = Math.hypot(m[0], m[1]), s2 = Math.hypot(m[2], m[3]);
      const hwMax = hu * Math.max(s1, s2, Math.sqrt(det)) * 1.5;
      const polys = this._path.filter(p => p.length >= 4);
      strokePolys(polys, hwOf, hwMax, cv.width, cv.height, (y, x0, cov, n) => this._blendRow(y, x0, cov, n, paint));
    }
    fillRect(x, y, w, h) {
      const m = this.m;
      if (!m[1] && !m[2] && typeof this.fillStyle === 'string') {
        const X0 = m[0] * x + m[4], Y0 = m[3] * y + m[5], X1 = m[0] * (x + w) + m[4], Y1 = m[3] * (y + h) + m[5];
        const xa = Math.min(X0, X1), xb = Math.max(X0, X1), ya = Math.min(Y0, Y1), yb = Math.max(Y0, Y1);
        const c = parseColor(this.fillStyle), a = c[3] * Math.max(0, Math.min(1, this.globalAlpha));
        if (xa === Math.round(xa) && xb === Math.round(xb) && ya === Math.round(ya) && yb === Math.round(yb) && a >= 1) {
          const cv = this.canvas, W = cv.width;
          const x0 = Math.max(0, xa), x1 = Math.min(W, xb), y0 = Math.max(0, ya), y1 = Math.min(cv.height, yb);
          if (x1 <= x0 || y1 <= y0) return;
          const u32 = new Uint32Array(cv.data.buffer, cv.data.byteOffset, W * cv.height);
          const v = (255 << 24 | c[2] << 16 | c[1] << 8 | c[0]) >>> 0;
          for (let yy = y0; yy < y1; yy++) u32.fill(v, yy * W + x0, yy * W + x1);
          return;
        }
      }
      const save = this._path, cur = this._cur;
      this.beginPath(); this.rect(x, y, w, h); SoftCtx.prototype.fill.call(this, 'nonzero');
      this._path = save; this._cur = cur;
    }
    clearRect(x, y, w, h) {
      const cv = this.canvas, p0 = this._pt(x, y), p1 = this._pt(x + w, y + h);
      const x0 = Math.max(0, Math.round(Math.min(p0[0], p1[0]))), x1 = Math.min(cv.width, Math.round(Math.max(p0[0], p1[0])));
      const y0 = Math.max(0, Math.round(Math.min(p0[1], p1[1]))), y1 = Math.min(cv.height, Math.round(Math.max(p0[1], p1[1])));
      for (let yy = y0; yy < y1; yy++) cv.data.fill(0, (yy * cv.width + x0) * 4, (yy * cv.width + x1) * 4);
    }
    createLinearGradient(x0, y0, x1, y1) { return new Gradient('linear', [x0, y0, x1, y1]); }
    createRadialGradient(x0, y0, r0, x1, y1, r1) { return new Gradient('radial', [x1, y1, r0, x0, y0, r1]); }

    // ---- texte (contours de data/glyphes.js, sans crénage ni hinting)
    measureText(t) { const f = parseFont(this.font); let w = 0; for (const ch of String(t)) w += advance(f, ch); return { width: w }; }
    fillText(t, x, y) {
      const f = parseFont(this.font), cv = this.canvas, paint = this._painter(this.fillStyle);
      for (const ch of String(t)) {
        const g = glyph(f.key, ch);
        if (!g) continue;
        const k = f.size / g.upm, m = this.m;
        const polys = g.polys.map(p => {
          const q = new Array(p.length);
          for (let i = 0; i < p.length; i += 2) {
            const ux = x + p[i] * k, uy = y - p[i + 1] * k;
            q[i] = m[0] * ux + m[2] * uy + m[4]; q[i + 1] = m[1] * ux + m[3] * uy + m[5];
          }
          return q;
        });
        fillPolys(polys, false, cv.width, cv.height, (yy, x0, cov, n) => this._blendRow(yy, x0, cov, n, paint));
        // texte net des petites tailles (seuillé ensuite) : les traits plus fins qu'un pixel gardent
        // au moins un pixel plein, comme avec le « dropout control » de Windows
        if (this.textAliased) {
          const c = paint(0, 0);
          fillPolysBW(polys, cv.width, cv.height, i => { const o = i * 4; cv.data[o] = c[0]; cv.data[o + 1] = c[1]; cv.data[o + 2] = c[2]; cv.data[o + 3] = 255; }, true);
        }
        x += g.adv * k;
      }
    }

    // ---- images
    drawImage(img, dx, dy, dw, dh) {
      if (!img || !img.width || !img.height) return;
      const iw = img.width, ih = img.height, S = img.data;
      if (dw === undefined) { dw = iw; dh = ih; }
      if (!dw || !dh) return;
      const M = mul(this.m, [dw / iw, 0, 0, dh / ih, dx, dy]);
      const I = inv(M);
      if (!I) return;
      const cv = this.canvas, W = cv.width, H = cv.height, D = cv.data;
      const ga = Math.max(0, Math.min(1, this.globalAlpha));
      if (ga <= 0) return;
      const cs = [[0, 0], [iw, 0], [iw, ih], [0, ih]].map(([u, v]) => [M[0] * u + M[2] * v + M[4], M[1] * u + M[3] * v + M[5]]);
      const x0 = Math.max(0, Math.floor(Math.min(...cs.map(p => p[0])) - 1)), x1 = Math.min(W, Math.ceil(Math.max(...cs.map(p => p[0])) + 1));
      const y0 = Math.max(0, Math.floor(Math.min(...cs.map(p => p[1])) - 1)), y1 = Math.min(H, Math.ceil(Math.max(...cs.map(p => p[1])) + 1));
      if (x1 <= x0 || y1 <= y0) return;
      // copie exacte : échelle 1 sans rotation, position entière
      const exact = M[0] === 1 && M[1] === 0 && M[2] === 0 && M[3] === 1 && M[4] === Math.round(M[4]) && M[5] === Math.round(M[5]);
      const smooth = this.imageSmoothingEnabled && !exact;
      for (let y = y0; y < y1; y++) {
        const py = y + 0.5;
        let o = (y * W + x0) * 4;
        for (let x = x0; x < x1; x++, o += 4) {
          const px = x + 0.5;
          const u = I[0] * px + I[2] * py + I[4], v = I[1] * px + I[3] * py + I[5];
          let r, g, b, a;
          if (exact) {
            const k = ((y - M[5]) * iw + (x - M[4])) * 4;
            a = S[k + 3];
            if (!a) continue;
            r = S[k]; g = S[k + 1]; b = S[k + 2]; a /= 255;
          } else if (!smooth) {
            if (u < 0 || v < 0 || u >= iw || v >= ih) continue;
            const k = ((v | 0) * iw + (u | 0)) * 4;
            a = S[k + 3];
            if (!a) continue;
            r = S[k]; g = S[k + 1]; b = S[k + 2]; a /= 255;
          } else {
            // bilinéaire en couleurs prémultipliées, transparent hors de l'image
            const fu = u - 0.5, fv = v - 0.5;
            if (fu < -1 || fv < -1 || fu >= iw || fv >= ih) continue;
            const iu = Math.floor(fu), iv = Math.floor(fv), tu = fu - iu, tv = fv - iv;
            let sr = 0, sg = 0, sb = 0, sa = 0;
            for (let j = 0; j < 2; j++) {
              const yy = iv + j;
              if (yy < 0 || yy >= ih) continue;
              const wy = j ? tv : 1 - tv;
              for (let i = 0; i < 2; i++) {
                const xx = iu + i;
                if (xx < 0 || xx >= iw) continue;
                const wgt = wy * (i ? tu : 1 - tu);
                if (!wgt) continue;
                const k = (yy * iw + xx) * 4, al = S[k + 3] * wgt;
                sr += S[k] * al; sg += S[k + 1] * al; sb += S[k + 2] * al; sa += al;
              }
            }
            if (sa <= 0) continue;
            r = sr / sa; g = sg / sa; b = sb / sa; a = sa / 255;
          }
          a *= ga;
          if (a <= 0) continue;
          blend(D, o, r, g, b, a);
        }
      }
    }
  }

  // Contexte d'enregistrement : chaque opération de peinture (remplissage, trait, image, texte) est
  // calculée une fois dans son propre calque (cadre fixe, opacité 1). Le sprite immobile est ensuite
  // simplement recomposé, avec son opacité, comme si chaque opération était refaite (même résultat
  // qu'un dessin direct, opération par opération).
  class LayerCtx extends SoftCtx {
    constructor(frame) { // frame : [x, y, w, h] dans la cible ; tout est calculé dans le repère du cadre
      super({ width: frame[2], height: frame[3], data: null });
      this.frame = frame; this.layers = []; this._textLayer = null;
      this._off = [1, 0, 0, 1, -frame[0], -frame[1]];
      this.m = this._off.slice();
    }
    setTransform(a, b, c, d, e, f) { this.m = mul(this._off, [a, b, c, d, e, f]); }
    resetTransform() { this.m = this._off.slice(); }
    _op(fn, merge) {
      const F = this.frame;
      let L = merge && this._textLayer;
      if (!L) {
        L = { x: F[0], y: F[1], w: F[2], h: F[3], a: Math.max(0, Math.min(1, this.globalAlpha)), data: new Uint8ClampedArray(F[2] * F[3] * 4) };
        this.layers.push(L);
      }
      this._textLayer = merge ? L : null;
      const ga = this.globalAlpha;
      this.canvas = { width: L.w, height: L.h, data: L.data };
      this.globalAlpha = 1;
      try { fn(); } finally { this.globalAlpha = ga; }
    }
    fill(rule) { this._op(() => SoftCtx.prototype.fill.call(this, rule)); }
    stroke() { this._op(() => SoftCtx.prototype.stroke.call(this)); }
    fillRect(x, y, w, h) { this._op(() => SoftCtx.prototype.fillRect.call(this, x, y, w, h)); }
    drawImage(...a) { this._op(() => SoftCtx.prototype.drawImage.apply(this, a)); }
    fillText(t, x, y) { this._op(() => SoftCtx.prototype.fillText.call(this, t, x, y), true); }
  }
  // Réduit un calque au rectangle de ses pixels non transparents et note, rangée par rangée, les
  // plages de pixels non transparents (un texte clairsemé ne coûte que ses lettres).
  function trimLayer(L) {
    const w = L.w, h = L.h, S = L.data;
    const u32 = new Uint32Array(S.buffer, S.byteOffset, w * h);
    let x0 = w, x1 = -1, y0 = h, y1 = -1;
    for (let y = 0; y < h; y++) {
      const o = y * w;
      let l = 0; while (l < w && !(u32[o + l] >>> 24)) l++;
      if (l === w) continue;
      let r = w - 1; while (r > l && !(u32[o + r] >>> 24)) r--;
      if (l < x0) x0 = l; if (r > x1) x1 = r;
      if (y < y0) y0 = y; y1 = y;
    }
    if (x1 < 0) return null;
    const nw = x1 - x0 + 1, nh = y1 - y0 + 1;
    let out = L;
    if (nw !== w || nh !== h) {
      const D = new Uint8ClampedArray(nw * nh * 4);
      for (let y = 0; y < nh; y++) D.set(S.subarray(((y + y0) * w + x0) * 4, ((y + y0) * w + x0 + nw) * 4), y * nw * 4);
      out = { x: L.x + x0, y: L.y + y0, w: nw, h: nh, a: L.a, data: D };
    }
    // plages : [rangée, début, fin) ; pixels opaques et semi-transparents confondus
    const U = new Uint32Array(out.data.buffer, out.data.byteOffset, nw * nh), runs = [];
    for (let y = 0; y < nh; y++) {
      const o = y * nw;
      let x = 0;
      while (x < nw) {
        while (x < nw && !(U[o + x] >>> 24)) x++;
        if (x >= nw) break;
        const s = x;
        while (x < nw && (U[o + x] >>> 24)) x++;
        runs.push(y, s, x);
      }
    }
    out.runs = Int32Array.from(runs);
    out.u32 = U;
    return out;
  }
  // Recompose les calques enregistrés dans une cible, avec l'opacité du sprite. Sur la scène
  // (opaque), le mélange se fait sur les pixels entiers (rouge-bleu et vert en une opération).
  function playLayers(cv, layers, alpha) {
    const W = cv.width, H = cv.height, D = cv.data;
    const D32 = new Uint32Array(D.buffer, D.byteOffset, W * H);
    for (const L of layers) {
      const ga = L.a * alpha;
      if (ga <= 0) continue;
      const S = L.data, S32 = L.u32 || (L.u32 = new Uint32Array(S.buffer, S.byteOffset, L.w * L.h));
      const runs = L.runs, k255 = ga / 255, G = Math.round(ga * 256);
      for (let i = 0; i < runs.length; i += 3) {
        const y = L.y + runs[i];
        if (y < 0 || y >= H) continue;
        let xs = L.x + runs[i + 1], xe = L.x + runs[i + 2];
        if (xs < 0) xs = 0; if (xe > W) xe = W;
        let o = y * W + xs, k = runs[i] * L.w + (xs - L.x);
        for (let x = xs; x < xe; x++, o++, k++) {
          const sv = S32[k], sa = sv >>> 24;
          if (!sa) continue;
          const dv = D32[o];
          if ((dv >>> 24) === 255) { // cible opaque (la scène)
            if (sa === 255 && G >= 256) { D32[o] = sv; continue; }
            const A = sa === 255 ? G : ((sa * G + 127) / 255) | 0, B = 256 - A;
            const rb = (((sv & 0xff00ff) * A + (dv & 0xff00ff) * B + 0x800080) >>> 8) & 0xff00ff;
            const g = (((sv & 0xff00) * A + (dv & 0xff00) * B + 0x8000) >>> 8) & 0xff00;
            D32[o] = (0xff000000 | rb | g) >>> 0;
          } else blend(D, o << 2, S[k << 2], S[(k << 2) + 1], S[(k << 2) + 2], sa * k255);
        }
      }
    }
  }
  // calque des traînées posé sur la scène (opaque), limité au rectangle utile
  function compositeOver(dst, src, box) {
    const W = dst.width, D = dst.data, S = src.data;
    const D32 = new Uint32Array(D.buffer, D.byteOffset, W * dst.height), S32 = new Uint32Array(S.buffer, S.byteOffset, src.width * src.height);
    const x0 = Math.max(0, box[0]), y0 = Math.max(0, box[1]), x1 = Math.min(W, box[2], src.width), y1 = Math.min(dst.height, box[3], src.height);
    for (let y = y0; y < y1; y++) {
      let o = y * W + x0, k = y * src.width + x0;
      for (let x = x0; x < x1; x++, o++, k++) {
        const sv = S32[k], sa = sv >>> 24;
        if (!sa) continue;
        if (sa === 255) { D32[o] = sv; continue; }
        const a = sa / 255, o4 = o << 2, k4 = k << 2;
        D[o4] += (S[k4] - D[o4]) * a; D[o4 + 1] += (S[k4 + 1] - D[o4 + 1]) * a; D[o4 + 2] += (S[k4 + 2] - D[o4 + 2]) * a;
        D[o4 + 3] = 255;
      }
    }
  }

  // fond opaque : mélange simple ; fond transparent (calque des traînées) : composition « par-dessus »
  function blend(D, o, r, g, b, a) {
    if (a > 1) a = 1;
    const da = D[o + 3];
    if (da === 255) {
      D[o] += (r - D[o]) * a; D[o + 1] += (g - D[o + 1]) * a; D[o + 2] += (b - D[o + 2]) * a;
      return;
    }
    const d = da / 255, oa = a + d * (1 - a);
    if (oa <= 0) return;
    const kd = d * (1 - a) / oa, ks = a / oa;
    D[o] = r * ks + D[o] * kd; D[o + 1] = g * ks + D[o + 1] * kd; D[o + 2] = b * ks + D[o + 2] * kd;
    D[o + 3] = oa * 255;
  }

  // ------------------------------------------------------------ géométrie (survol de la souris)
  function pointInPolys(polys, x, y) { // règle pair-impair
    let inside = false;
    for (const p of polys) {
      const n = p.length >> 1;
      for (let i = 0, j = n - 1; i < n; j = i++) {
        const xi = p[2 * i], yi = p[2 * i + 1], xj = p[2 * j], yj = p[2 * j + 1];
        if (((yi > y) !== (yj > y)) && (x < (xj - xi) * (y - yi) / (yj - yi) + xi)) inside = !inside;
      }
    }
    return inside;
  }
  function nearPolys(polys, x, y, r) {
    for (const p of polys) {
      const n = p.length >> 1;
      const segs = p.closed ? n : n - 1;
      if (n === 1 && Math.hypot(x - p[0], y - p[1]) <= r) return true;
      for (let i = 0; i < segs; i++) {
        const j = (i + 1) % n, ax = p[2 * i], ay = p[2 * i + 1], bx = p[2 * j], by = p[2 * j + 1];
        const dx = bx - ax, dy = by - ay, L2 = dx * dx + dy * dy;
        let t = L2 ? ((x - ax) * dx + (y - ay) * dy) / L2 : 0;
        t = t < 0 ? 0 : t > 1 ? 1 : t;
        if (Math.hypot(x - ax - t * dx, y - ay - t * dy) <= r) return true;
      }
    }
    return false;
  }

  // Fabrique de tampons : le moteur crée ses images de travail par LOOP.gfx.canvas(w, h).
  LOOP.gfx = {
    kind: 'soft',
    canvas: (w, h) => new SoftCanvas(w, h),
    image: (w, h, data) => new SoftImage(w, h, data), // pixels → image utilisable par drawImage
    pixels: c => c, // tampon logiciel : ses pixels sont directement dans .data
  };
  Object.assign(LOOP, { SoftCanvas, SoftCtx, LayerCtx, playLayers, trimLayer, compositeOver, SoftImage, Mat, decodeBitmap, advanceOf: advance, glyphFontKey, pointInPolys, nearPolys, parseColor });
})(window);
