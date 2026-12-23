/* Moteur — objets image du Lingo (Director 8 et suivants) : image(), member.image, the stage.image,
   duplicate, copyPixels, setPixel, getPixel, fill, crop.
   Les pixels sont des tableaux RVBA calculés en JavaScript ; rien n'est jamais relu dans un canevas.

   Arrondis relevés sur la capture d'écran enregistrée dans l'œuvre (distribution « saisies ») :
   - #blendLevel : d = ⌊(d × (255 − b) + s × b) / 255⌋ (troncature : un fondu de 42 vers le blanc
     s'arrête à 249, d'où les traînées très pâles qui ne s'effacent jamais tout à fait) ;
   - #color (et #bgColor) en encre Copie : chaque composante va de la couleur d'avant-plan (source
     noire) à celle d'arrière-plan (source blanche) : d = av + (ar − av) × s / 255. */
'use strict';
(function (W) {
  const LOOP = W.LOOP;
  const { LRect, LPoint, LColor, PList, LList, Sym, S, VOID, num, intOf, warn, toRGB, truth } = LOOP;

  class LImage {
    constructor(w, h, depth, data, owner) {
      this.w = Math.max(0, w | 0); this.h = Math.max(0, h | 0);
      this.depth = depth || 32;
      this.owner = owner || null; // acteur bitmap dont c'est l'image (modifications répercutées)
      this.useAlpha = 0;
      if (data) this._data = data;
      else { this._data = new Uint8ClampedArray(this.w * this.h * 4); this._data.fill(255); }
    }
    get data() { return this._data; }
    get width() { return this.w; }
    get height() { return this.h; }
    touched() { if (this.owner) this.owner.imageChanged(this); }
    lingoRepr() { return `<image:${this.w}x${this.h}x${this.depth}>`; }
    copy() { return new LImage(this.w, this.h, this.depth, new Uint8ClampedArray(this.data)); }

    // --------------------------------------------------------- copyPixels
    // dest : rect (ou point = coin haut-gauche), srcRect : rect dans la source, props : liste de propriétés
    copyPixels(src, dest, srcRect, props) {
      if (!(src instanceof LImage)) { warn('copyPixels : source non image'); return; }
      const sd = src.data, sw = src.w, sh = src.h;
      let sr = srcRect instanceof LRect ? [num(srcRect.l), num(srcRect.t), num(srcRect.r), num(srcRect.b)] : [0, 0, sw, sh];
      sr = sr.map(v => Math.round(v));
      let dr;
      if (dest instanceof LRect) dr = [num(dest.l), num(dest.t), num(dest.r), num(dest.b)].map(v => Math.round(v));
      else if (dest instanceof LPoint) { const x = Math.round(num(dest.x)), y = Math.round(num(dest.y)); dr = [x, y, x + sr[2] - sr[0], y + sr[3] - sr[1]]; }
      else { warn('copyPixels : destination ' + LOOP.repr(dest)); return; }
      const o = { ink: 0, blend: 255, fg: null, bg: null };
      if (props instanceof PList) for (let i = 0; i < props.keys.length; i++) {
        const k = props.keys[i] instanceof Sym ? props.keys[i].key : String(props.keys[i]).toLowerCase(), v = props.vals[i];
        if (k === 'blendlevel') o.blend = Math.max(0, Math.min(255, intOf(v)));
        else if (k === 'blend') o.blend = Math.max(0, Math.min(255, Math.round(num(v) * 255 / 100)));
        else if (k === 'ink') o.ink = intOf(v);
        else if (k === 'color') o.fg = toRGB(v);
        else if (k === 'bgcolor') o.bg = toRGB(v);
      }
      const dw = dr[2] - dr[0], dh = dr[3] - dr[1], srw = sr[2] - sr[0], srh = sr[3] - sr[1];
      if (dw <= 0 || dh <= 0 || srw <= 0 || srh <= 0) return;
      // zone utile (dans l'image destination)
      const x0 = Math.max(0, dr[0]), y0 = Math.max(0, dr[1]), x1 = Math.min(this.w, dr[2]), y1 = Math.min(this.h, dr[3]);
      if (x1 <= x0 || y1 <= y0) return;
      this.beginWrite([x0, y0, x1, y1], o.blend < 255 || o.ink !== 0);
      const dd = this.data, W2 = this.w;
      let fg = o.fg || (o.bg ? [0, 0, 0] : null);
      const bg = o.bg || (o.fg ? [255, 255, 255] : null);
      // Teinte relevée : les brosses rgb(29, 0, 0) sur un gris 102 donnent (127, 102, 102) sur la capture
      // conservée dans l'œuvre comme sous VirtualBox, au lieu de 119 par la formule linéaire ; la couleur
      // d'avant-plan est donc renforcée du même rapport (42 / 29), faute de mieux connaître le calcul de Director.
      if (fg && LOOP.COLORIZE_GAIN) fg = fg.map(v => Math.min(255, Math.round(v * LOOP.COLORIZE_GAIN)));
      const colorize = !!(fg || bg);
      const b = o.blend, ib = 255 - b;
      const useA = src.useAlpha && src.depth === 32;
      // correspondance destination -> source (plus proche voisin quand les tailles diffèrent)
      const mapX = new Int32Array(x1 - x0);
      for (let x = x0; x < x1; x++) mapX[x - x0] = Math.min(sw - 1, Math.max(0, sr[0] + Math.floor((x - dr[0] + 0.5) * srw / dw)));
      const one = sw === 1 && sh === 1 && !colorize && !useA && o.ink === 0;
      if (one) { // image d'un pixel étirée (fondu uniforme)
        const r = sd[0], g = sd[1], bl = sd[2];
        for (let y = y0; y < y1; y++) {
          let p = (y * W2 + x0) * 4;
          if (b === 255) for (let x = x0; x < x1; x++, p += 4) { dd[p] = r; dd[p + 1] = g; dd[p + 2] = bl; dd[p + 3] = 255; }
          else { // troncature (Uint8ClampedArray arrondirait au plus proche)
            const rb = r * b, gb = g * b, bb = bl * b;
            for (let x = x0; x < x1; x++, p += 4) {
              dd[p] = ((dd[p] * ib + rb) / 255) | 0; dd[p + 1] = ((dd[p + 1] * ib + gb) / 255) | 0; dd[p + 2] = ((dd[p + 2] * ib + bb) / 255) | 0;
            }
          }
        }
        this.endWrite([x0, y0, x1, y1]);
        this.touched();
        return;
      }
      for (let y = y0; y < y1; y++) {
        const syy = Math.min(sh - 1, Math.max(0, sr[1] + Math.floor((y - dr[1] + 0.5) * srh / dh)));
        let p = (y * W2 + x0) * 4;
        for (let x = x0; x < x1; x++, p += 4) {
          const q = (syy * sw + mapX[x - x0]) * 4;
          let r = sd[q], g = sd[q + 1], bl = sd[q + 2];
          let a = useA ? sd[q + 3] : 255;
          if (colorize) {
            r = fg[0] + (bg[0] - fg[0]) * r / 255; g = fg[1] + (bg[1] - fg[1]) * g / 255; bl = fg[2] + (bg[2] - fg[2]) * bl / 255;
          }
          // encres : 36 fond transparent / 8 cache simplifié (le blanc de la source ne s'imprime pas)
          if ((o.ink === 36 || o.ink === 8 || o.ink === 1) && sd[q] === 255 && sd[q + 1] === 255 && sd[q + 2] === 255) continue;
          let k = b * a / 255;
          if (k >= 255) { dd[p] = Math.round(r); dd[p + 1] = Math.round(g); dd[p + 2] = Math.round(bl); dd[p + 3] = 255; continue; }
          if (k <= 0) continue;
          const ik = 255 - k;
          dd[p] = Math.floor((dd[p] * ik + r * k) / 255);
          dd[p + 1] = Math.floor((dd[p + 1] * ik + g * k) / 255);
          dd[p + 2] = Math.floor((dd[p + 2] * ik + bl * k) / 255);
        }
      }
      this.endWrite([x0, y0, x1, y1]);
      this.touched();
    }
    // hooks pour l'image de la scène
    beginWrite() {}
    endWrite() {}

    setPixel(x, y, c) {
      x = intOf(x); y = intOf(y);
      if (x < 0 || y < 0 || x >= this.w || y >= this.h) return 0;
      const rgb = toRGB(c), p = (y * this.w + x) * 4;
      this.beginWrite([x, y, x + 1, y + 1], false);
      const d = this.data;
      d[p] = rgb[0]; d[p + 1] = rgb[1]; d[p + 2] = rgb[2]; d[p + 3] = 255;
      this.endWrite([x, y, x + 1, y + 1]);
      this.touched();
      return 1;
    }
    getPixel(x, y) {
      x = intOf(x); y = intOf(y);
      if (x < 0 || y < 0 || x >= this.w || y >= this.h) return VOID;
      const d = this.data, p = (y * this.w + x) * 4;
      return new LColor(d[p], d[p + 1], d[p + 2]);
    }
    fill(r, c) {
      const rr = r instanceof LRect ? [num(r.l), num(r.t), num(r.r), num(r.b)].map(Math.round) : [0, 0, this.w, this.h];
      const x0 = Math.max(0, rr[0]), y0 = Math.max(0, rr[1]), x1 = Math.min(this.w, rr[2]), y1 = Math.min(this.h, rr[3]);
      if (x1 <= x0 || y1 <= y0) return;
      const rgb = toRGB(c instanceof PList ? c.vals[0] : c);
      this.beginWrite([x0, y0, x1, y1], false);
      const d = this.data;
      for (let y = y0; y < y1; y++) for (let x = x0, p = (y * this.w + x0) * 4; x < x1; x++, p += 4) { d[p] = rgb[0]; d[p + 1] = rgb[1]; d[p + 2] = rgb[2]; d[p + 3] = 255; }
      this.endWrite([x0, y0, x1, y1]);
      this.touched();
    }
    crop(r) {
      const rr = [num(r.l), num(r.t), num(r.r), num(r.b)].map(Math.round);
      const w = Math.max(0, rr[2] - rr[0]), h = Math.max(0, rr[3] - rr[1]);
      const out = new LImage(w, h, this.depth), s = this.data, d = out.data;
      for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
        const sx = x + rr[0], sy = y + rr[1];
        if (sx < 0 || sy < 0 || sx >= this.w || sy >= this.h) continue;
        const p = (sy * this.w + sx) * 4, q = (y * w + x) * 4;
        d[q] = s[p]; d[q + 1] = s[p + 1]; d[q + 2] = s[p + 2]; d[q + 3] = s[p + 3];
      }
      return out;
    }
    getProp(p) {
      switch (p) {
        case 'width': return this.w;
        case 'height': return this.h;
        case 'depth': return this.depth;
        case 'rect': return new LRect(0, 0, this.w, this.h);
        case 'usealpha': return this.useAlpha;
        case 'ilk': return S('image');
      }
      warn('propriété d\'image inconnue ' + p); return VOID;
    }
    setProp(p, v) {
      if (p === 'usealpha') { this.useAlpha = truth(v) ? 1 : 0; return; }
      warn('affectation d\'image ignorée ' + p);
    }
    call(name, a) {
      switch (name) {
        case 'duplicate': return this.copy();
        case 'copypixels': this.copyPixels(a[0], a[1], a[2], a[3]); return VOID;
        case 'setpixel': return this.setPixel(a[0] instanceof LPoint ? a[0].x : a[0], a[0] instanceof LPoint ? a[0].y : a[1], a[0] instanceof LPoint ? a[1] : a[2]);
        case 'getpixel': return a[0] instanceof LPoint ? this.getPixel(a[0].x, a[0].y) : this.getPixel(a[0], a[1]);
        case 'fill': return this.fill(a[0] instanceof LRect ? a[0] : new LRect(a[0], a[1], a[2], a[3]), a[0] instanceof LRect ? a[1] : a[4]), VOID;
        case 'crop': return this.crop(a[0]);
      }
      warn('méthode d\'image inconnue ' + name); return VOID;
    }
  }

  // L'image de la scène (the stage.image) : ses pixels sont ceux de l'écran au moment où on les lit
  // (sprites compris) ; y écrire dessine directement sur l'écran, comme dans Director.
  class StageImage extends LImage {
    constructor(P) { super(0, 0, 32, new Uint8ClampedArray(0)); this.P = P; this.w = 800; this.h = 600; this._buf = null; this._full = false; }
    get data() { return this._buf || (this._buf = this.P.stageRead()); }
    beginWrite(r, needOld) {
      // une copie opaque qui couvre toute la scène n'a pas besoin de relire l'écran
      if (!this._buf) this._buf = (!needOld && r[0] <= 0 && r[1] <= 0 && r[2] >= this.w && r[3] >= this.h) ? new Uint8ClampedArray(this.w * this.h * 4) : this.P.stageRead();
    }
    endWrite(r) { this.P.stageWrite(this._buf, r); this._buf = null; }
    copy() { const d = this.P.stageRead(); return new LImage(this.w, this.h, 32, d); }
    lingoRepr() { return '<image (the stage)>'; }
  }

  LOOP.LImage = LImage;
  LOOP.StageImage = StageImage;
})(window);
