/* Moteur Director — acteurs (membres de distribution) et leur rendu. */
'use strict';
(function (W) {
  const LOOP = W.LOOP;
  const { LList, PList, LPoint, LRect, LColor, S, F, num, intOf, warn, isNum, VOID } = LOOP;

  // ------------------------------------------------------------ polices
  // Le moteur dessine les lettres lui-même (raster.js), d'après leurs contours, fournis par
  // data/glyphes.js : une entrée par « famille-style » (sans-normal, serif-gras...). Les polices
  // des films (propriété d'Apple ou de Microsoft) y sont remplacées par des polices libres de
  // mêmes largeurs : Liberation Sans pour Arial / Helvetica / Geneva, Liberation Serif pour Times,
  // Liberation Mono pour Courier, DejaVu Sans pour Verdana / Tahoma (voir exporter/polices.py).
  // Hauteurs (ascendante, descendante) en fraction du corps : celles des polices de Windows.
  const METRIQUES = {
    sans: { asc: 0.905, desc: 0.212 }, serif: { asc: 0.891, desc: 0.216 },
    mono: { asc: 0.833, desc: 0.300 }, verdana: { asc: 1.005, desc: 0.210 },
  };
  const SERIF = ['times', 'new york', 'palatino', 'georgia', 'garamond', 'book antiqua', 'bookman', 'century',
    'ms serif', 'serif', 'apple chancery', 'zapf chancery', 'baskerville', 'didot', 'bodoni'];
  const MONO = ['courier', 'monaco', 'lucida console', 'consolas', 'andale mono', 'terminal', 'mono'];
  function familleDe(nom) {
    const n = String(nom || '').toLowerCase().replace('*', '').trim();
    if (n.startsWith('verdana') || n.startsWith('tahoma')) return 'verdana';
    if (MONO.some(s => n.includes(s))) return 'mono';
    if (SERIF.some(s => n.includes(s))) return 'serif';
    return 'sans';
  }
  // nom « CSS » d'un style, que raster.js sait relire : 'OD serif grasitalique'
  const cssOf = st => {
    const sty = (st.bold ? 'gras' : '') + (st.italic ? 'italique' : '') || 'normal';
    return `'OD ${familleDe(st.font)} ${sty}'`;
  };
  function fontInfo(name) {
    const f = familleDe(name);
    return Object.assign({ famille: f }, METRIQUES[f]);
  }
  // largeur de texte façon GDI : somme des avances entières de chaque caractère (sans crénage),
  // lues dans les métriques des polices de la page (data/glyphes.js)
  const ADV = new Map();
  function measureInt(ctx, t, st) {
    const font = `${st.size}px ${cssOf(st)}`;
    let w = 0;
    for (const ch of t) {
      const k = font + '|' + ch;
      let a = ADV.get(k);
      if (a === undefined) { a = Math.round(LOOP.advanceOf(font, ch)); ADV.set(k, a); }
      w += a + (st.spacing || 0);            // espacement des lettres (charSpacing) du style
    }
    return w;
  }
  LOOP.clearAdvances = () => ADV.clear();
  // hauteur de ligne façon GDI : ascendante arrondie au-dessus, descendante arrondie, SANS interligne
  // externe (lineGap) : c'est ce que donnent les hauteurs enregistrées des acteurs texte de La colonie
  // (58 sur 67 exactes sans interligne, 14 avec ; « titref » : 7 lignes × 27 = 189 en Times 24).
  function lineMetrics(fi, size, st) {
    // ascendante / descendante enregistrées par Director pour ce style (Director 11)
    if (st && st.asc > 0 && st.size === st.size0) return { asc: st.asc, desc: st.desc || 0 };
    return { asc: Math.ceil(fi.asc * size - 1e-6), desc: Math.round(fi.desc * size) };
  }
  LOOP.fontInfo = fontInfo;

  const css = c => `rgb(${c[0]},${c[1]},${c[2]})`;
  // Couleur de premier plan du sprite (sprite.color) : relevé sur l'enregistrement de l'œuvre,
  // les formes vectorielles sont multipliées par elle, les textes en prennent la teinte
  // modulée par leur luminosité.
  const tintMul = (c, t) => [Math.round(c[0] * t[0] / 255), Math.round(c[1] * t[1] / 255), Math.round(c[2] * t[2] / 255)];
  // texte : couleur d'avant-plan du sprite combinée en « éclaircir » avec celle des caractères
  // (relevé sous Windows : rouge + orangé → orangé pour les titres des interfaces ; lanceur :
  // rouge + gris clair → blanc, magenta + gris sombre → magenta, rouge + gris sombre → rouge)
  const tintText = (c, t) => LOOP.TEXT_TINT_ADD
    // Director 11 (relevé sous VirtualBox, version 2007) : texte rouge (170, 0, 0) + avant-plan gris 119
    // -> (255, 119, 119) : addition des composantes, plafonnée à 255
    ? [Math.min(255, c[0] + t[0]), Math.min(255, c[1] + t[1]), Math.min(255, c[2] + t[2])]
    : [Math.max(c[0], t[0]), Math.max(c[1], t[1]), Math.max(c[2], t[2])];
  const toRGB = v => (v instanceof LColor ? [v.r, v.g, v.b] : Array.isArray(v) ? v : [0, 0, 0]);

  // ------------------------------------------------------------ base
  class Member {
    constructor(cast, num, d) {
      this.cast = cast; this.num = num; this.name = (d && d.name) || ''; this.version = 0;
      this.script = null; // script d'acteur
      this.xtra = (d && d.xtra) || null; // acteur Xtra (quickTimeMedia…)
    }
    get type() { return 'empty'; }
    get width() { return 0; }
    get height() { return 0; }
    get regX() { return 0; }
    get regY() { return 0; }
    changed() { this.version++; }
    getProp(p) {
      switch (p) {
        case 'name': return this.name;
        case 'number': return this.num + (this.cast.index - 1) * 65536;
        case 'membernum': return this.num;
        case 'castlibnum': return this.cast.index;
        case 'type': return S(this.type);
        case 'width': return this.width;
        case 'height': return this.height;
        case 'rect': return new LRect(0, 0, this.width, this.height);
        case 'regpoint': return new LPoint(this.regX, this.regY);
        case 'state': return 3;                 // tout est chargé
        case 'mediaready': return 1;
        case 'filename': return '';
      }
      warn(`propriété d'acteur inconnue ${p} (${this.type})`);
      return VOID;
    }
    setProp(p, v) {
      if (p === 'name') { this.name = LOOP.str(v); return; }
      warn(`affectation ignorée : member.${p} (${this.type})`);
    }
    call(m, args) {
      if (m === 'preload' || m === 'unload' || m === 'erase' || m === 'preloadbuffer') return VOID;
      warn(`méthode d'acteur inconnue ${m}`); return VOID;
    }
  }

  // ------------------------------------------------------------ bitmap
  class BitmapMember extends Member {
    constructor(cast, num, d) {
      super(cast, num, d);
      this.d = Object.assign({ w: 0, h: 0, regX: 0, regY: 0 }, d);
      // pixels livrés comme données par la conversion (palette + indices compressés)
      this.raw = LOOP.decodeBitmap(this.d.w, this.d.h, d.pix);
      this._imgs = {};
      this._image = null;
    }
    changed() { super.changed(); this._imgs = {}; this._var = null; this._vpx = null; }
    // member.image : l'image de l'acteur (la modifier modifie l'acteur)
    get image() {
      if (!this._image || this._image.data !== this.raw.data) this._image = new LOOP.LImage(this.d.w, this.d.h, 32, this.raw.data, this);
      return this._image;
    }
    imageChanged() { this.changed(); }
    // member.image = img : copie des pixels ; si la taille change, le point d'alignement passe au centre
    setImage(img) {
      const w = img.width, h = img.height, data = new Uint8ClampedArray(img.data);
      if (w !== this.d.w || h !== this.d.h) { this.d.regX = Math.floor(w / 2); this.d.regY = Math.floor(h / 2); }
      this.d.w = w; this.d.h = h;
      this.raw = new LOOP.SoftImage(w, h, data);
      this._image = null;
      this.changed();
    }
    getProp(p) {
      if (p === 'image') return this.image;
      if (p === 'depth') return 32;
      return super.getProp(p);
    }
    setProp(p, v) {
      if (p === 'image') { if (v instanceof LOOP.LImage) this.setImage(v); else warn('member.image = ' + LOOP.repr(v)); return; }
      if (p === 'regpoint') { if (v instanceof LPoint) { this.d.regX = intOf(v.x); this.d.regY = intOf(v.y); this.changed(); } return; }
      super.setProp(p, v);
    }
    // image utilisable par le contexte de dessin courant (logiciel, ou canevas pour les essais)
    get img() { const k = LOOP.gfx.kind; return this._imgs[k] || (this._imgs[k] = LOOP.gfx.image(this.d.w, this.d.h, this.raw.data)); }
    get type() { return 'bitmap'; }
    get width() { return this.d.w; }
    get height() { return this.d.h; }
    get regX() { return this.d.regX; }
    get regY() { return this.d.regY; }
    pixels() { return this.raw; } // pixels d'origine (RVBA)
    variant(ink) { // image préparée selon l'encre : 1/36 fond transparent, 8 cache
      const k = LOOP.gfx.kind + ink;
      this._var = this._var || {};
      if (this._var[k]) return this._var[k];
      const d = this.variantPixels(ink);
      return (this._var[k] = LOOP.gfx.image(this.d.w, this.d.h, d));
    }
    variantPixels(ink) {
      this._vpx = this._vpx || {};
      if (this._vpx[ink]) return this._vpx[ink];
      const src = this.raw, w = src.width, h = src.height;
      const d = new Uint8ClampedArray(src.data);
      const white = i => d[i] === 255 && d[i + 1] === 255 && d[i + 2] === 255;
      if (ink === 36 || ink === 1) {
        for (let i = 0; i < d.length; i += 4) if (white(i)) d[i + 3] = 0;
      } else if (ink === 8) {
        // cache : blanc relié au bord rendu transparent
        const seen = new Uint8Array(w * h), st = [];
        for (let x = 0; x < w; x++) { st.push(x, (h - 1) * w + x); }
        for (let y = 0; y < h; y++) { st.push(y * w, y * w + w - 1); }
        while (st.length) {
          const k = st.pop();
          if (seen[k]) continue; seen[k] = 1;
          if (!white(k * 4)) continue;
          d[k * 4 + 3] = 0;
          const x = k % w, y = (k / w) | 0;
          if (x > 0) st.push(k - 1); if (x < w - 1) st.push(k + 1);
          if (y > 0) st.push(k - w); if (y < h - 1) st.push(k + w);
        }
      }
      return (this._vpx[ink] = d);
    }
  }

  // ------------------------------------------------------------ texte (Xtra Texte)
  // alignement du paragraphe : 1er champ de l'enregistrement de paragraphe de l'Xtra Texte
  // (0 gauche, 1 centré, 2 droite, 3 justifié) — vérifié sous VirtualBox : explication du lanceur
  // justifiée, « (comme une jungle filtrée) » centré, « la colonie » à gauche.
  const ALIGN = { 0: 'left', 1: 'center', 2: 'right', 3: 'justify' };
  // découpage Lingo : char / word / item / line -> [début, fin) dans la chaîne
  function chunkBounds(text, type, first, last) {
    const spans = [];
    if (type === 'char') { for (let i = 0; i < text.length; i++) spans.push([i, i + 1]); }
    else if (type === 'line' || type === 'item') {
      const sep = type === 'line' ? '\r' : (LOOP.itemDelimiter || ',');
      let p = 0;
      for (;;) { const q = text.indexOf(sep, p); if (q < 0) { spans.push([p, text.length]); break; } spans.push([p, q]); p = q + 1; }
    } else if (type === 'word') {
      const re = /[^\s]+/g; let m;
      while ((m = re.exec(text))) spans.push([m.index, m.index + m[0].length]);
    }
    if (!spans.length) return null;
    first = intOf(first); last = last === VOID || last === undefined || last === 0 ? first : intOf(last);
    if (first < 1 || first > spans.length) return null;
    last = Math.min(Math.max(last, first), spans.length);
    return { start: spans[first - 1][0], end: spans[last - 1][1], first, last, n: spans.length, sepEnd: last < spans.length ? spans[last][0] : text.length, sepStart: first > 1 ? spans[first - 2][1] : 0 };
  }
  LOOP.chunkBounds = chunkBounds;
  const CHUNK_TYPES = { char: 1, word: 1, item: 1, line: 1 };

  // référence à un morceau de texte d'un acteur (member.getPropRef(#char, n)…)
  class ChunkRef {
    constructor(m, type, first, last) { this.m = m; this.type = type; this.first = first; this.last = last; }
    bounds() { return chunkBounds(this.m.text, this.type, this.first, this.last); }
    get text() { const b = this.bounds(); return b ? this.m.text.slice(b.start, b.end) : ''; }
    getProp(p) {
      const b = this.bounds();
      switch (p) {
        case 'text': return this.text;
        case 'color': case 'forecolor': { const st = this.m.styleAt(b ? b.start : 0); return new LColor(...st.color); }
        case 'fontsize': return this.m.styleAt(b ? b.start : 0).size;
        case 'font': return this.m.styleAt(b ? b.start : 0).font;
        case 'length': return this.text.length;
      }
      warn('propriété de morceau ' + p); return VOID;
    }
    setProp(p, v) {
      const b = this.bounds(); if (!b) return;
      switch (p) {
        case 'color': case 'forecolor': this.m.styleRange(b.start, b.end, { color: toRGB(v) }); return;
        case 'fontsize': this.m.styleRange(b.start, b.end, { size: Math.max(1, intOf(v)) }); return;
        case 'font': this.m.styleRange(b.start, b.end, { font: LOOP.str(v) }); return;
        case 'text': this.m.replaceRange(b.start, b.end, LOOP.str(v)); return;
      }
      warn('affectation de morceau ' + p);
    }
    call(name, args) {
      if (name === 'delete') { this.m.deleteChunk(this.type, this.first, this.last); return VOID; }
      if ((name === 'getprop' || name === 'getpropref') && args[0] && CHUNK_TYPES[args[0].key]) {
        return LOOP.stringChunk(this.text, args[0].key, args[1], args[2]);
      }
      if (name === 'count') return chunkBounds(this.text, args[0] && args[0].key, 1) ? chunkBounds(this.text, args[0].key, 1).n : 0;
      warn('méthode de morceau ' + name); return VOID;
    }
    lingoRepr() { return '"' + this.text + '"'; }
  }
  LOOP.ChunkRef = ChunkRef;
  LOOP.stringChunk = function (text, type, a, b) {
    const r = chunkBounds(LOOP.str(text), type, a, b);
    return r ? LOOP.str(text).slice(r.start, r.end) : '';
  };

  class TextMember extends Member {
    constructor(cast, num, d) {
      super(cast, num, d);
      d = d || {};
      this.text = (d.text || '').replace(/\n/g, '\r');
      this.boxW = d.width || 100;
      this.boxH = d.height || 20;
      const st = d.styles || [], runs = d.runs || [[0, 0]];
      const sty = [];
      for (let i = 0; i < runs.length; i++) {
        const s = st[runs[i][1]] || st[st.length - 1] || { font: 'Arial', size: 12, color: [0, 0, 0] };
        sty.push({ start: runs[i][0], st: { font: s.font, size: s.size, color: s.color.slice(), asc: s.asc, desc: s.desc, size0: s.size, bold: !!s.bold, italic: !!s.italic, spacing: s.spacing || 0 } });
      }
      if (!sty.length) sty.push({ start: 0, st: { font: 'Arial', size: 12, color: [0, 0, 0] } });
      // un style par caractère (+ style par défaut pour le texte vide / la saisie)
      this.base = sty[0].st;
      this.cs = [];
      for (let i = 0; i < this.text.length; i++) {
        // deux séquences au même endroit : la première vaut (et_org_sons : « A » bleu, pas noir)
        let s = sty[0].st, s0 = -1; for (const r of sty) if (r.start <= i && r.start > s0) { s = r.st; s0 = r.start; }
        this.cs.push(s);
      }
      if (this.text.length) this.base = this.cs[this.cs.length - 1];
      const pal = d.pstyles || [], pr = d.pruns || [[0, 0]];
      this.align = ALIGN[pal[(pr[0] || [0, 0])[1]]] || 'left';
      // alignement par paragraphe (explication du lanceur : titre à gauche, puis texte justifié)
      this.palign = pr.map(r => [r[0], ALIGN[pal[r[1]]] || 'left']);
      // couleur de fond de l'acteur : composantes 16 bits aux champs 30-32 de l'en-tête de l'Xtra Texte
      // (voiles : 30,10 — la valeur que les scripts lui donnent)
      // Une seule composante non nulle se lit comme un gris (et_org_sons : 221 → cases gris clair,
      // el_seul et fig_danse : 255 → liseré clair autour du texte rouge, comme dans les enregistrements).
      const s0 = d.s0;
      let bg = d.bg ? d.bg.slice() : s0 && s0.length > 32 ? [s0[30] >> 8 & 255, s0[31] >> 8 & 255, s0[32] >> 8 & 255] : [255, 255, 255];
      if (bg[0] && !bg[1] && !bg[2]) bg = [bg[0], bg[0], bg[0]];
      this.bgColor = bg;
      // retour à la ligne automatique : bit 0x10000 de l'en-tête (absent des liens des interfaces,
      // qui restent sur une ligne quand leur taille grossit au survol, comme dans les enregistrements)
      this.wrap = d.wrap !== undefined ? !!d.wrap : s0 && s0.length > 2 ? !!(s0[2] & 0x10000) : true;
      this._layout = null;
      this.center = !!d.center; this.rX = d.regX || 0; this.rY = d.regY || 0;
    }
    get type() { return 'text'; }
    get width() { return this.boxW; }
    get height() { return this.layout().h; }
    get regX() { return this.center ? Math.floor(this.boxW / 2) : this.rX; }
    get regY() { return this.center ? Math.floor(this.height / 2) : this.rY; }
    changed() { super.changed(); this._layout = null; }
    get runs() { return [{ start: 0, font: this.base.font, size: this.base.size, color: this.base.color }]; }
    styleAt(i) { return this.cs[i] || this.cs[i - 1] || this.cs[this.cs.length - 1] || this.base; }
    allStyle(f) { // propriété appliquée à tout le texte
      const nb = Object.assign({}, this.cs[0] || this.base, f);
      this.base = Object.assign({}, this.base, f);
      const cache = new Map();
      this.cs = this.cs.map(s => { let n = cache.get(s); if (!n) { n = Object.assign({}, s, f); cache.set(s, n); } return n; });
      if (!this.cs.length) this.base = nb;
      this.changed();
    }
    styleRange(a, b, f) {
      const cache = new Map();
      for (let i = a; i < b && i < this.cs.length; i++) {
        const s = this.cs[i]; let n = cache.get(s);
        if (!n) { n = Object.assign({}, s, f); cache.set(s, n); }
        this.cs[i] = n;
      }
      this.changed();
    }
    replaceRange(a, b, str) {
      str = String(str).replace(/\n/g, '\r');
      const s = this.styleAt(a > 0 && a >= this.cs.length ? a - 1 : a) || this.base;
      this.text = this.text.slice(0, a) + str + this.text.slice(b);
      this.cs.splice(a, b - a, ...Array.from(str, () => s));
      if (this.cs.length) this.base = this.cs[this.cs.length - 1];
      this.changed();
    }
    setText(t) {
      t = LOOP.str(t).replace(/\n/g, '\r');
      const s = this.cs[0] || this.base;
      this.text = t; this.cs = Array.from(t, () => s); this.base = s;
      this.changed();
    }
    deleteChunk(type, first, last) {
      const b = chunkBounds(this.text, type, first, last);
      if (!b) return;
      let a = b.start, e = b.end;
      if (type === 'line' || type === 'item' || type === 'word') { // supprime aussi un séparateur
        if (b.sepEnd > e && b.last < b.n) e = b.sepEnd;
        else if (b.first > 1) a = b.sepStart;
      }
      this.replaceRange(a, e, '');
    }
    layout() {
      if (this._layout) return this._layout;
      const ctx = LOOP.measureCtx;
      const W = this.wrap ? this.boxW : Infinity, txt = this.text;
      const lines = [];
      let y = 0;
      const paras = txt.split('\r');
      let pos = 0;
      for (const para of paras) {
        const toks = [];
        const re = /(\s+|[^\s]+)/g; let m;
        while ((m = re.exec(para))) toks.push({ t: m[0], i: pos + m.index });
        let line = { frags: [], w: 0, asc: 0, desc: 0, i0: pos };
        const push = () => { lines.push(line); line = { frags: [], w: 0, asc: 0, desc: 0 }; };
        // fragments de style homogène
        const addRaw = (t, i) => {
          let k = 0;
          while (k < t.length) {
            const st = this.styleAt(i + k);
            let e = k + 1;
            while (e < t.length && this.styleAt(i + e) === st) e++;
            const piece = t.slice(k, e), fi = fontInfo(st.font);
            const w = measureInt(ctx, piece, st);
            line.frags.push({ t: piece, x: line.w, st, w, i: i + k });
            line.w += w;
            const lm = lineMetrics(fi, st.size, st);
            line.asc = Math.max(line.asc, lm.asc); line.desc = Math.max(line.desc, lm.desc);
            k = e;
          }
        };
        const widthOf = (t, i) => { let w = 0; for (let k = 0; k < t.length; k++) w += measureInt(ctx, t[k], this.styleAt(i + k)); return w; };
        for (const tk of toks) {
          if (/^\s+$/.test(tk.t)) { addRaw(tk.t, tk.i); continue; }
          const w = widthOf(tk.t, tk.i);
          if (line.w + w > W && line.frags.length) {
            while (line.frags.length && /^\s+$/.test(line.frags[line.frags.length - 1].t)) { const f = line.frags.pop(); line.w -= f.w; }
            if (line.frags.length) { line.wrap = true; push(); }
          }
          if (w > W) {
            for (let k = 0; k < tk.t.length; k++) {
              const cw = measureInt(ctx, tk.t[k], this.styleAt(tk.i + k));
              if (line.w + cw > W && line.frags.length) { line.wrap = true; push(); }
              addRaw(tk.t[k], tk.i + k);
            }
          } else addRaw(tk.t, tk.i);
        }
        if (!line.frags.length) { const st = this.styleAt(pos), lm = lineMetrics(fontInfo(st.font), st.size, st); line.asc = lm.asc; line.desc = lm.desc; }
        push();
        pos += para.length + 1;
      }
      for (const l of lines) { l.y = y; y += l.asc + l.desc; }
      this._layout = { lines, h: Math.max(y, 1) };
      return this._layout;
    }
    caretPos() { // fin du texte
      const L = this.layout(), l = L.lines[L.lines.length - 1];
      let ox = 0;
      if (this.align === 'center') ox = (this.boxW - l.w) / 2; else if (this.align === 'right') ox = this.boxW - l.w;
      return { x: ox + l.w, y: l.y, h: l.asc + l.desc };
    }
    draw(ctx, ink, alpha, tint) {
      const L = this.layout();
      // Encre « fond transparent » : texte lissé directement sur la scène. (Le liseré clair vu dans
      // les vidéos venait de la compression ; il est absent des captures d'écran sous VirtualBox.)
      if (ink === 0) { ctx.fillStyle = css(this.bgColor); ctx.fillRect(0, 0, this.boxW, L.h); }
      // Xtra Texte : pas de lissage sous le seuil antiAliasThreshold (14 points par défaut) ; les petits
      // mots d'« écriture de la mémoire » sont nets, pixel par pixel, sous VirtualBox.
      // couleur d'avant-plan du sprite : en « fond transparent » (36) elle éclaircit le texte ; dans les
      // autres encres elle le remplace
      // Encre 1 (transparent), mesuré sur les flèches des commentaires sous VirtualBox : chaque composante
      // vaut avant-plan × (255 − texte)/255 — texte orange + vert → vert (8,156,0) ; + rouge → presque noir,
      // la flèche survolée disparaît.
      this._replaceTint = ink === 1 ? 'inv' : ink !== 36;
      // Director 8.5 : pas de lissage sous 14 points ; la version 2007 (Director 11) lisse aussi les petits
      // textes (relevé sous VirtualBox : texte « à propos » en Arial 12 lissé) — seuil réglable dans index.htm
      if (this.maxSize() < (LOOP.TEXT_AA_MIN ?? 14)) return this.drawAliased(ctx, L, tint);
      this.drawGlyphs(ctx, L, tint);
    }
    // member.image d'un texte : le texte dessiné sur son fond, à la taille de la boîte
    image() {
      const L = this.layout(), w = Math.max(1, Math.ceil(this.boxW)), h = Math.max(1, Math.ceil(L.h));
      const cv = new LOOP.SoftCanvas(w, h), ctx = cv.getContext();
      try { this.draw(ctx, 0, 1, null); } catch (e) { warn('image du texte ' + this.name + ' : ' + e.message); }
      return new LOOP.LImage(w, h, 32, cv.data);
    }
    maxSize() {
      let m = this.base ? this.base.size : 12;
      for (const s of this.cs) if (s.size > m) m = s.size;
      return m;
    }
    drawAliased(ctx, L, tint) {
      const w = Math.max(1, Math.ceil(this.boxW)), h = Math.max(1, Math.ceil(L.h));
      const key = LOOP.gfx.kind + '|' + this.version + '|' + (tint ? tint.join(',') : '') + '|' + this._replaceTint + '|' + w + 'x' + h;
      if (!this._alias || this._alias.key !== key) {
        const c = (this._alias && this._alias.kind === LOOP.gfx.kind && this._alias.c) || LOOP.gfx.canvas(w, h);
        c.width = w; c.height = h;
        const g = c.getContext('2d');
        g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, w, h);
        g.textAliased = true; // rendu logiciel : glyphes tracés nets, pixel par pixel
        this.drawGlyphs(g, L, tint);
        const px = LOOP.gfx.pixels(c), d = px.data;
        const cut = LOOP.gfx.aliasCut || 110;
        for (let i = 3; i < d.length; i += 4) d[i] = d[i] >= cut ? 255 : 0;
        if (LOOP.gfx.commit) LOOP.gfx.commit(c, px);
        this._alias = { key, c, kind: LOOP.gfx.kind };
      }
      const sm = ctx.imageSmoothingEnabled;
      ctx.imageSmoothingEnabled = false;
      ctx.drawImage(this._alias.c, 0, 0);
      ctx.imageSmoothingEnabled = sm;
    }
    // rectangle couvert par l'encre des caractères (coordonnées de l'acteur)
    inkBox() {
      if (this._ink && this._ink.v === this.version) return this._ink.b;
      const L = this.layout(), k = 4;
      const w = Math.max(1, Math.ceil(this.boxW)), h = Math.max(1, Math.ceil(L.h));
      const c = new LOOP.SoftCanvas(w * k, h * k);
      const g = c.getContext('2d'); g.scale(k, k); this.drawGlyphs(g, L, null);
      const d = c.data;
      let x0 = 1e9, y0 = 1e9, x1 = -1, y1 = -1;
      for (let y = 0; y < c.height; y++) for (let x = 0; x < c.width; x++) if (d[(y * c.width + x) * 4 + 3] > 40) { if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; }
      const b = x1 < 0 ? null : [x0 / k, y0 / k, (x1 + 1) / k, (y1 + 1) / k];
      this._ink = { v: this.version, b };
      return b;
    }
    alignAt(i) {
      if (!this.palign) return this.align;
      let a = this.align;
      for (const [s, al] of this.palign) if (s <= i) a = al;
      return a;
    }
    drawGlyphs(ctx, L, tint) {
      ctx.textBaseline = 'alphabetic';
      for (const l of L.lines) {
        let ox = 0;
        const lw = l.w - (l.frags.length && /^\s+$/.test(l.frags[l.frags.length - 1].t) ? l.frags[l.frags.length - 1].w : 0);
        const al = this.alignAt(l.frags.length ? l.frags[0].i : 0);
        if (al === 'center') ox = (this.boxW - lw) / 2;
        else if (al === 'right') ox = this.boxW - lw;
        // justifié : l'espace restant est réparti entre les mots, sauf sur la dernière ligne du paragraphe
        let gap = 0, nsp = 0;
        if (al === 'justify' && l.wrap) {
          for (let k = 0; k < l.frags.length - 1; k++) if (/^\s+$/.test(l.frags[k].t)) nsp++;
          if (nsp) gap = (this.boxW - lw) / nsp;
        }
        let extra = 0;
        for (const f of l.frags) {
          if (/^\s+$/.test(f.t)) { if (gap) extra += gap; continue; }
          ctx.font = `${f.st.size}px ${cssOf(f.st)}`;
          ctx.fillStyle = css(tint ? (this._replaceTint === 'inv' ? tint.slice(0, 3).map((v, k) => Math.round(v * (255 - f.st.color[k]) / 255)) : this._replaceTint ? tint.slice(0, 3) : tintText(f.st.color, tint)) : f.st.color);
          let x = ox + f.x + extra;
          for (const ch of f.t) { ctx.fillText(ch, x, l.y + l.asc); x += measureInt(ctx, ch, f.st); }
        }
      }
    }
    getProp(p) {
      const r0 = this.cs[0] || this.base;
      switch (p) {
        case 'text': return this.text;
        case 'color': case 'forecolor': return new LColor(...r0.color);
        case 'bgcolor': case 'backgroundcolor': case 'backcolor': return new LColor(...this.bgColor);
        case 'font': case 'textfont': return r0.font;
        case 'fontsize': case 'textsize': return r0.size;
        case 'textstyle': return r0.bold && r0.italic ? 'bold,italic' : r0.bold ? 'bold' : r0.italic ? 'italic' : 'plain';
        case 'fontstyle': return new LList([S('plain')]);
        case 'alignment': return S(this.align);
        case 'length': return this.text.length;
        case 'boxtype': return S('adjust');
        case 'centerregpoint': return this.center ? 1 : 0;
        case 'editable': return 0;
        case 'image': return this.image();
      }
      return super.getProp(p);
    }
    setProp(p, v) {
      switch (p) {
        case 'text': this.setText(v); return;
        case 'color': case 'forecolor': this.allStyle({ color: toRGB(v) }); return;
        case 'bgcolor': case 'backgroundcolor': case 'backcolor': this.bgColor = toRGB(v); this.changed(); return;
        case 'font': case 'textfont': this.allStyle({ font: LOOP.str(v) }); return;
        case 'fontsize': case 'textsize': this.allStyle({ size: Math.max(1, intOf(v)) }); return;
        case 'textstyle': {                   // « bold », « italic », « bold,italic », « plain »
          const t = (v instanceof LList ? v.items.map(x => LOOP.str(x)).join(',') : LOOP.str(v)).toLowerCase();
          this.allStyle({ bold: t.includes('bold'), italic: t.includes('italic') }); return;
        }
        case 'alignment': this.align = (v && v.key) || LOOP.str(v).toLowerCase(); this.palign = null; this.changed(); return;
        case 'centerregpoint': this.center = LOOP.truth(v); return;
        case 'regpoint': if (v instanceof LPoint) { this.center = false; this.rX = intOf(v.x); this.rY = intOf(v.y); } return;
        case 'wordwrap': this.wrap = LOOP.truth(v); this.changed(); return;
        case 'fontstyle': case 'antialias': case 'boxtype': case 'editable': return;
        case 'width': this.boxW = intOf(v); this.changed(); return;
      }
      super.setProp(p, v);
    }
    call(m, args) {
      switch (m) {
        case 'setcontentsafter': this.replaceRange(this.text.length, this.text.length, LOOP.str(args[0])); return VOID;
        case 'setcontentsbefore': this.replaceRange(0, 0, LOOP.str(args[0])); return VOID;
        case 'getpropref':
          if (args[0] && CHUNK_TYPES[args[0].key]) return new ChunkRef(this, args[0].key, args[1], args[2]);
          break;
        case 'getprop':
          if (args[0] && CHUNK_TYPES[args[0].key]) return LOOP.stringChunk(this.text, args[0].key, args[1], args[2]);
          break;
        case 'setprop':
          if (args[0] && CHUNK_TYPES[args[0].key]) {
            const b = chunkBounds(this.text, args[0].key, args[1], args.length > 3 ? args[2] : VOID);
            const v = LOOP.str(args[args.length - 1]);
            if (b) this.replaceRange(b.start, b.end, v);
            else if (args[0].key === 'line' || args[0].key === 'item') { // ajoute des lignes vides jusqu'au rang demandé
              const sep = args[0].key === 'line' ? '\r' : ',';
              const n = this.text === '' ? 0 : this.text.split(sep).length;
              const k = intOf(args[1]);
              let add = ''; for (let i = n; i < k - 1; i++) add += sep;
              this.replaceRange(this.text.length, this.text.length, (this.text === '' ? add.slice(1) : add) + (this.text === '' && k <= 1 ? '' : sep) + v);
            }
            return VOID;
          }
          break;
        case 'count':
          if (args[0] && CHUNK_TYPES[args[0].key]) { const b = chunkBounds(this.text, args[0].key, 1); return b ? b.n : 0; }
          break;
      }
      return super.call(m, args);
    }
  }

  // ------------------------------------------------------------ forme vectorielle
  function ptOf(v) {
    if (v instanceof LPoint) return [num(v.x), num(v.y)];
    if (v instanceof LList) return [num(v.items[0]), num(v.items[1])];
    if (Array.isArray(v)) return [v[0], v[1]];
    return null;
  }
  class VectorMember extends Member {
    constructor(cast, num, d) {
      super(cast, num, d);
      d = d || {};
      this.closed = d.closed !== undefined ? d.closed : 0;
      this.strokeWidth = d.strokeWidth !== undefined ? d.strokeWidth : 1;
      this.fillMode = d.fillMode || 'none';
      this.gradientType = d.gradientType || 'linear';
      this.fillScale = d.fillScale !== undefined ? d.fillScale : 100;
      this.fillDirection = d.fillDirection || 0;
      this.fillOffset = d.fillOffset || [0, 0];
      this.fillCycles = d.fillCycles || 1;
      this.strokeColor = d.strokeColor || [0, 0, 0];
      this.fillColor = d.fillColor || [255, 255, 255];
      this.endColor = d.endColor || [0, 0, 0];
      this.backgroundColor = d.backgroundColor || [255, 255, 255];
      this.verts = (d.vertexList || []).map(v => v.newCurve ? { nc: true } :
        { v: v.vertex.slice(), h1: v.handle1 ? v.handle1.slice() : null, h2: v.handle2 ? v.handle2.slice() : null });
      this._geo = null;
    }
    get type() { return 'vectorShape'; }
    changed() { super.changed(); this._geo = null; }
    curves() {
      const out = []; let cur = [];
      for (const v of this.verts) { if (v.nc) { if (cur.length) out.push(cur); cur = []; } else cur.push(v); }
      if (cur.length) out.push(cur);
      return out;
    }
    segs(curve) {
      const n = curve.length, out = [];
      const last = this.closed ? n : n - 1;
      for (let i = 0; i < last; i++) {
        const a = curve[i], b = curve[(i + 1) % n];
        const p0 = a.v, p3 = b.v;
        const p1 = a.h1 ? [p0[0] + a.h1[0], p0[1] + a.h1[1]] : p0;
        const p2 = b.h2 ? [p3[0] + b.h2[0], p3[1] + b.h2[1]] : p3;
        out.push([p0, p1, p2, p3, !!(a.h1 || b.h2)]);
      }
      return out;
    }
    geo() {
      if (this._geo) return this._geo;
      let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
      const add = (x, y) => { if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; };
      for (const c of this.curves()) {
        for (const v of c) add(v.v[0], v.v[1]);
        for (const s of this.segs(c)) {
          if (!s[4]) continue;
          for (let k = 0; k < 2; k++) { // extrema de la cubique
            const p0 = s[0][k], p1 = s[1][k], p2 = s[2][k], p3 = s[3][k];
            const a = -p0 + 3 * p1 - 3 * p2 + p3, b = 2 * (p0 - 2 * p1 + p2), c2 = p1 - p0;
            const ts = [];
            if (Math.abs(a) < 1e-9) { if (Math.abs(b) > 1e-9) ts.push(-c2 / b); }
            else { const disc = b * b - 4 * a * c2; if (disc >= 0) { const r = Math.sqrt(disc); ts.push((-b + r) / (2 * a), (-b - r) / (2 * a)); } }
            for (const t of ts) if (t > 0 && t < 1) {
              const mt = 1 - t;
              const P = j => mt * mt * mt * s[0][j] + 3 * mt * mt * t * s[1][j] + 3 * mt * t * t * s[2][j] + t * t * t * s[3][j];
              add(P(0), P(1));
            }
          }
        }
      }
      if (x0 === Infinity) { x0 = y0 = x1 = y1 = 0; }
      const sw = num(this.strokeWidth);
      const w = Math.ceil(x1 - x0 + 2 * sw), h = Math.ceil(y1 - y0 + 2 * sw);
      this._geo = { x0, y0, x1, y1, sw, w: Math.max(w, 1), h: Math.max(h, 1), rx: Math.floor(Math.max(w, 1) / 2), ry: Math.floor(Math.max(h, 1) / 2) };
      return this._geo;
    }
    get width() { return this.geo().w; }
    get height() { return this.geo().h; }
    get regX() { return this.geo().rx; }
    get regY() { return this.geo().ry; }
    path(ctx) {
      const g = this.geo(), ox = g.sw - g.x0, oy = g.sw - g.y0;
      ctx.beginPath();
      for (const c of this.curves()) {
        ctx.moveTo(c[0].v[0] + ox, c[0].v[1] + oy);
        for (const s of this.segs(c)) {
          if (s[4]) ctx.bezierCurveTo(s[1][0] + ox, s[1][1] + oy, s[2][0] + ox, s[2][1] + oy, s[3][0] + ox, s[3][1] + oy);
          else ctx.lineTo(s[3][0] + ox, s[3][1] + oy);
        }
        if (this.closed) ctx.closePath();
      }
    }
    draw(ctx, ink, alpha, tint) {
      const g = this.geo();
      const col = c => (tint ? tintMul(c, tint) : c);
      // pas de fond rectangulaire en encre Copie : les formes vectorielles sont lissées sur la scène
      // (inf_story : le « cache » noir ne montre aucun bord blanc dans l'enregistrement)
      if (!this.verts.length) return;
      this.path(ctx);
      if (this.closed && this.fillMode !== 'none') {
        if (this.fillMode === 'solid') ctx.fillStyle = css(col(this.fillColor));
        else ctx.fillStyle = this.gradient(ctx, g, col);
        ctx.fill('evenodd');
      }
      const sw = num(this.strokeWidth);
      if (sw > 0) {
        ctx.lineWidth = sw; ctx.lineJoin = 'round'; ctx.lineCap = 'round';
        ctx.strokeStyle = css(col(this.strokeColor));
        ctx.stroke();
      }
    }
    gradient(ctx, g, col) {
      const bw = g.x1 - g.x0, bh = g.y1 - g.y0;
      const cx = g.sw + bw / 2 + num(this.fillOffset[0]), cy = g.sw + bh / 2 + num(this.fillOffset[1]);
      const sc = num(this.fillScale) / 100;
      const ang = num(this.fillDirection) * Math.PI / 180;
      let gr;
      if (this.gradientType === 'radial') {
        const r = Math.max(Math.max(bw, bh) / 2 * sc, 0.5);
        gr = ctx.createRadialGradient(cx, cy, 0, cx, cy, r);
      } else {
        const half = Math.max(bw / 2 * sc, 0.5);
        const dx = Math.cos(ang) * half, dy = Math.sin(ang) * half;
        gr = ctx.createLinearGradient(cx - dx, cy - dy, cx + dx, cy + dy);
      }
      gr.addColorStop(0, css(col(this.fillColor)));
      gr.addColorStop(1, css(col(this.endColor)));
      return gr;
    }
    hitTest(x, y) { // coordonnées acteur
      return x >= 0 && y >= 0 && x <= this.width && y <= this.height;
    }
    vertexListValue() {
      return new LList(this.verts.map(v => {
        if (v.nc) return new LList([S('newCurve')]);
        const k = [S('vertex')], vals = [new LPoint(v.v[0], v.v[1])];
        if (v.h1) { k.push(S('handle1')); vals.push(new LPoint(v.h1[0], v.h1[1])); }
        if (v.h2) { k.push(S('handle2')); vals.push(new LPoint(v.h2[0], v.h2[1])); }
        return new PList(k, vals);
      }));
    }
    setVertexList(l) {
      const out = [];
      if (!(l instanceof LList)) { warn('vertexList invalide'); return; }
      for (const it of l.items) {
        if (it instanceof LList) { // [#newCurve]
          if (it.items.length && it.items[0] && it.items[0].key === 'newcurve') out.push({ nc: true });
          continue;
        }
        if (!(it instanceof PList)) continue;
        const g = k => { const p = it.find(S(k)); return p < 0 ? null : ptOf(it.vals[p]); };
        if (it.find(S('newCurve')) >= 0) { out.push({ nc: true }); continue; }
        const v = g('vertex');
        if (!v) continue;
        out.push({ v, h1: g('handle1'), h2: g('handle2') });
      }
      this.verts = out; this.changed();
    }
    getProp(p) {
      switch (p) {
        case 'vertexlist': return this.vertexListValue();
        case 'closed': return this.closed ? 1 : 0;
        case 'strokewidth': return typeof this.strokeWidth === 'number' && !Number.isInteger(this.strokeWidth) ? F(this.strokeWidth) : this.strokeWidth;
        case 'fillmode': return S(this.fillMode);
        case 'gradienttype': return S(this.gradientType);
        case 'fillscale': return F(num(this.fillScale));
        case 'filldirection': return F(num(this.fillDirection));
        case 'filloffset': return new LPoint(this.fillOffset[0], this.fillOffset[1]);
        case 'fillcycles': return this.fillCycles;
        case 'strokecolor': return new LColor(...this.strokeColor);
        case 'fillcolor': return new LColor(...this.fillColor);
        case 'endcolor': return new LColor(...this.endColor);
        case 'backgroundcolor': case 'bgcolor': return new LColor(...this.backgroundColor);
        case 'centerregpoint': return 1;
        case 'antialias': return 1;
      }
      return super.getProp(p);
    }
    setProp(p, v) {
      switch (p) {
        case 'vertexlist': this.setVertexList(v); return;
        case 'closed': this.closed = LOOP.truth(v) ? 1 : 0; this.changed(); return;
        case 'strokewidth': this.strokeWidth = Math.max(0, Math.min(100, num(v))); this.changed(); return;
        case 'fillmode': this.fillMode = (v && v.key) || 'none'; this.changed(); return;
        case 'gradienttype': this.gradientType = (v && v.key) || 'linear'; this.changed(); return;
        case 'fillscale': this.fillScale = num(v); this.changed(); return;
        case 'filldirection': this.fillDirection = num(v); this.changed(); return;
        case 'filloffset': this.fillOffset = ptOf(v) || [0, 0]; this.changed(); return;
        case 'fillcycles': this.fillCycles = intOf(v); this.changed(); return;
        case 'strokecolor': this.strokeColor = toRGB(v); this.changed(); return;
        case 'fillcolor': this.fillColor = toRGB(v); this.changed(); return;
        case 'endcolor': this.endColor = toRGB(v); this.changed(); return;
        case 'backgroundcolor': case 'bgcolor': this.backgroundColor = toRGB(v); this.changed(); return;
        case 'centerregpoint': case 'antialias': case 'scalemode': return;
      }
      super.setProp(p, v);
    }
    call(m, args) {
      switch (m) {
        case 'addvertex': {
          const i = intOf(args[0]);
          const v = { v: ptOf(args[1]) || [0, 0], h1: args[2] !== VOID ? ptOf(args[2]) : null, h2: args[3] !== VOID ? ptOf(args[3]) : null };
          const k = Math.max(0, Math.min(this.verts.length, i - 1));
          this.verts.splice(k, 0, v); this.changed(); return VOID;
        }
        case 'deletevertex': {
          const i = intOf(args[0]);
          if (i >= 1 && i <= this.verts.length) { this.verts.splice(i - 1, 1); this.changed(); }
          return VOID;
        }
        case 'getprop': case 'getaprop': {
          const p = args[0] && args[0].key;
          if (args.length > 1 && p === 'vertexlist') return LOOP.listGetAt(this.vertexListValue(), args[1]);
          const v = this.getProp(p);
          return args.length > 1 ? LOOP.listGetAt(v, args[1]) : v;
        }
        case 'movevertexhandle': {
          const i = intOf(args[0]), v = this.verts[i - 1], hn = intOf(args[1]);
          if (v && !v.nc) {
            const k = hn === 2 ? 'h2' : 'h1';
            const h = v[k] || [0, 0];
            v[k] = [h[0] + num(args[2]), h[1] + num(args[3])]; this.changed();
          }
          return VOID;
        }
        case 'movevertex': {
          const i = intOf(args[0]); const v = this.verts[i - 1];
          if (v && !v.nc) { v.v = [v.v[0] + num(args[1]), v.v[1] + num(args[2])]; this.changed(); }
          return VOID;
        }
      }
      return super.call(m, args);
    }
  }

  // ------------------------------------------------------------ son
  class SoundMember extends Member {
    constructor(cast, num, d) { super(cast, num, d); this.d = d; }
    get type() { return 'sound'; }
    get buffer() { return LOOP.sounds[this.d.src] || null; }
    getProp(p) {
      if (p === 'duration') return Math.round(this.d.dur * 1000);
      if (p === 'samplerate') return this.d.rate;
      if (p === 'channelcount') return this.d.ch;
      return super.getProp(p);
    }
  }

  // forme (rectangle, ovale…) : dessinée dans la couleur d'avant-plan du sprite ; point d'alignement en haut à gauche
  class ShapeMember extends Member {
    constructor(cast, num, d) { super(cast, num, d); this.d = d; }
    get type() { return 'shape'; }
    get width() { return this.d.w; }
    get height() { return this.d.h; }
    draw(ctx, ink, alpha, tint) {
      const c = tint || [0, 0, 0], w = this.d.w, h = this.d.h;
      ctx.fillStyle = css(c);
      if (this.d.shapeType === 'oval') {
        const k = 0.5523, rx = w / 2, ry = h / 2;
        ctx.beginPath(); ctx.moveTo(w, ry);
        ctx.bezierCurveTo(w, ry + k * ry, rx + k * rx, h, rx, h); ctx.bezierCurveTo(rx - k * rx, h, 0, ry + k * ry, 0, ry);
        ctx.bezierCurveTo(0, ry - k * ry, rx - k * rx, 0, rx, 0); ctx.bezierCurveTo(rx + k * rx, 0, w, ry - k * ry, w, ry); ctx.closePath();
        if (this.d.filled) ctx.fill(); else { ctx.lineWidth = this.d.lineSize || 1; ctx.strokeStyle = css(c); ctx.stroke(); }
        return;
      }
      if (this.d.filled) ctx.fillRect(0, 0, w, h);
      else { const t = this.d.lineSize || 1; ctx.fillRect(0, 0, w, t); ctx.fillRect(0, h - t, w, t); ctx.fillRect(0, 0, t, h); ctx.fillRect(w - t, 0, t, h); }
    }
  }

  class ScriptMember extends Member {
    constructor(cast, num, d) { super(cast, num, d); this.kind = d.kind; }
    get type() { return 'script'; }
  }
  class FontMember extends Member { get type() { return 'font'; } }

  function makeMember(cast, num, d) {
    switch (d.type) {
      case 'bitmap': return new BitmapMember(cast, num, d);
      case 'text': return new TextMember(cast, num, d);
      case 'vector': return new VectorMember(cast, num, d);
      case 'sound': return new SoundMember(cast, num, d);
      case 'script': return new ScriptMember(cast, num, d);
      case 'font': return new FontMember(cast, num, d);
      case 'shape': return new ShapeMember(cast, num, d);
    }
    return new Member(cast, num, d);
  }

  // ------------------------------------------------------------ distributions
  class CastLib {
    constructor(name, index, data) {
      this.name = name; this.index = index; this.members = new Map(); this.data = data;
      if (data && data.members) for (const k of Object.keys(data.members)) {
        this.members.set(+k, makeMember(this, +k, data.members[k]));
      }
    }
    get(num) { return this.members.get(num) || null; }
    find(name) {
      const k = String(name).toLowerCase();
      for (const m of this.members.values()) if (m.name && m.name.toLowerCase() === k) return m;
      return null;
    }
    count() { let n = 0; for (const k of this.members.keys()) n = Math.max(n, k); return n; }
    firstFree() { let n = 1; while (this.members.has(n)) n++; return n; }
  }

  Object.assign(LOOP, { Member, BitmapMember, TextMember, VectorMember, SoundMember, ScriptMember, ShapeMember, CastLib, makeMember, css, toRGB });
})(window);
