/* Moteur Director — lecteur Director : films, partition, sprites, comportements,
   messages (prepareMovie … exitFrame), souris / clavier, rendu de la scène.
   Étendu pour Carte du tendre (Director 11.5) : objets image, « the stage.image » (dessin direct
   sur l'écran, rafraîchi par zones comme dans Director), keyUp, objets _mouse / _key / _movie,
   script().new(), call(), xtra PrintOMatic, gotoNetPage. */
'use strict';
(function (W) {
  const LOOP = W.LOOP;
  const { LFloat, Sym, LList, PList, LPoint, LRect, LColor, S, F, VOID, num, intOf, isNum, isFloat, arith, eqb,
    cmp, truth, str, repr, dup, warn, listMethod, listGetAt, listSetAt, count, parseLiteral, CastLib, css, toRGB } = LOOP;

  // Position de la scène sur l'écran, renvoyée par « the stage.rect ».
  // Director donnait la position de la fenêtre-scène sur le moniteur ; on prend l'origine (0, 0).
  const STAGE_ORIGIN = [0, 0];

  const MOVIES = {};     // nom en minuscules -> {data, factories}
  const EXTCASTS = {};   // distributions externes partagées (fig, btmp, polices) — persistantes
  const EXTDATA = {};

  LOOP.register = function (data, factories) {
    // couleurs de styles relevées sur l'original (index.htm : LOOP.couleursRelevees[film][acteur][style])
    const cr = LOOP.couleursRelevees && LOOP.couleursRelevees[data.name];
    if (cr) for (const c of data.castLibs) for (const m of Object.values(c.members || {})) {
      const r = cr[m.name];
      if (r && m.styles) for (const k of Object.keys(r)) if (m.styles[k]) m.styles[k].color = r[k].slice();
    }
    MOVIES[data.name.toLowerCase()] = { data, factories };
  };
  LOOP.isRegistered = name => !!MOVIES[String(name).toLowerCase()];
  LOOP.registerCast = function (data) { EXTDATA[data.name.toLowerCase()] = data; };

  // ------------------------------------------------------------ références
  class MemberRef {
    constructor(cast, num) { this.cast = cast; this.num = num; this.isRef = true; }
    get m() { return this.cast ? this.cast.get(this.num) : null; }
    same(o) { return o instanceof MemberRef && o.cast === this.cast && o.num === this.num; }
    lingoRepr() { return `(member ${this.num} of castLib ${this.cast ? this.cast.index : 0})`; }
    get isEmptyRef() { return !this.cast; }
  }
  class SpriteRef {
    constructor(n) { this.n = n; this.isRef = true; }
    same(o) { return o instanceof SpriteRef && o.n === this.n; }
    lingoRepr() { return `(sprite ${this.n})`; }
  }
  class Instance {
    constructor(sc, key) {
      this.sc = sc; this.key = key; this.p = {};
      for (const k of sc.props) this.p[k] = VOID;
    }
    has(h) { return !!this.sc.handlers[h]; }
    lingoRepr() { return `<offspring "${this.key}">`; }
  }
  const STAGE = { isStage: true, lingoRepr: () => '(the stage)' };
  // script("nom") : référence à un script parent (new() crée une instance)
  class ScriptRef {
    constructor(sc, key) { this.sc = sc; this.key = key; this.isRef = true; }
    same(o) { return o instanceof ScriptRef && o.sc === this.sc; }
    lingoRepr() { return `(script "${this.key}")`; }
  }
  // objets de premier niveau de la syntaxe pointée (Director 10+)
  class TopObj { constructor(name) { this.name = name; this.isTop = true; } lingoRepr() { return this.name; } }
  const TOPS = { _mouse: new TopObj('_mouse'), _key: new TopObj('_key'), _movie: new TopObj('_movie'),
    _system: new TopObj('_system'), _player: new TopObj('_player'), _sound: new TopObj('_sound') };
  // Xtras : seul PrintOMatic Lite est utilisé (impression du poème figé, touche P)
  class XtraRef { constructor(name) { this.name = String(name); } lingoRepr() { return `<Xtra "${this.name}">`; } }
  class PrintJob {
    constructor() { this.docName = ''; this.landscape = 0; this.items = []; }
    lingoRepr() { return '<Xtra child "PrintOMatic_Lite">'; }
    xcall(name, a) {
      switch (name) {
        case 'setdocumentname': this.docName = str(a[0]); return VOID;
        case 'setlandscapemode': this.landscape = truth(a[0]) ? 1 : 0; return VOID;
        case 'append': { const m = P.resolveMember(a[0]); if (m && m.image) this.items.push(m.image.copy()); return VOID; }
        case 'dojobsetup': return 1;   // la boîte d'impression du navigateur s'ouvre avec print
        case 'print': {
          // une alerte encore ouverte (dialogue de la version 2007) passe d'abord : alert est bloquant dans Director
          const items = this.items.slice(), go = () => { if (LOOP.ui && LOOP.ui.printImages) LOOP.ui.printImages(items, this.landscape, this.docName); };
          if (P.paused && P.alertWait) P.alertWait.then(go); else go();
          return VOID;
        }
        case 'reset': this.items = []; return VOID;
      }
      return VOID;
    }
  }
  let STAGE_IMG = null;
  const EMPTY_REF = new MemberRef(null, 0);

  // ------------------------------------------------------------ sprite
  class Sprite {
    constructor(n) { this.n = n; this.visible = 1; this.clear(); }
    clear() {
      // « visible » appartient à la piste, pas au sprite : Director la garde quand un nouveau sprite
      // arrive sur la piste (un script de prepareMovie peut cacher une piste avant que son sprite
      // n'apparaisse). Elle est remise à 1 au changement de film (startMovie).
      const vis = this.visible;
      this.active = false; this.span = 0; this.ref = null; this.x = 0; this.y = 0; this.w = 0; this.h = 0;
      this.ink = 0; this.blend = 100; this.trails = 0; this.rot = 0; this.skew = 0; this.flipH = 0; this.flipV = 0;
      this.locZ = null; this.fore = null; this.back = null; this.visible = vis === undefined ? 1 : vis; this.stretch = false;
      this.beh = []; this.puppet = {}; this.puppetCh = false; this.editable = false;
    }
    get member() { return this.ref ? this.ref.m : null; }
    get width() {
      const m = this.member;
      if (m && m.type === 'text') return m.width;
      if (!this.stretch && m) return m.width;
      return this.w;
    }
    get height() {
      const m = this.member;
      if (m && m.type === 'text') return m.height;
      if (!this.stretch && m) return m.height;
      return this.h;
    }
    scale() {
      const m = this.member;
      if (!m || m.type === 'text' || !m.width || !m.height) return [1, 1];
      return [this.width / m.width, this.height / m.height];
    }
    reg() {
      const m = this.member;
      if (!m) return [0, 0];
      if (m.type === 'text') return [m.regX, m.regY];
      const [sx, sy] = this.scale();
      return [m.regX * sx, m.regY * sy];
    }
    baseRect() {
      const [rx, ry] = this.reg();
      const l = Math.round(this.x - rx), t = Math.round(this.y - ry);
      return [l, t, l + Math.round(this.width), t + Math.round(this.height)];
    }
    quad() { // coins après rotation / inclinaison / retournement autour du point d'alignement
      const r = this.baseRect();
      const rot = num(this.rot), sk = num(this.skew);
      if (!rot && !sk && !this.flipH && !this.flipV) return null;
      const a = rot * Math.PI / 180, ca = Math.cos(a), sa = Math.sin(a), t = Math.tan(sk * Math.PI / 180);
      return [[r[0], r[1]], [r[2], r[1]], [r[2], r[3]], [r[0], r[3]]].map(([x, y]) => {
        let dx = x - this.x, dy = y - this.y;
        if (this.flipH) dx = -dx;
        if (this.flipV) dy = -dy;
        dx = dx + t * dy;
        return [this.x + dx * ca - dy * sa, this.y + dx * sa + dy * ca];
      });
    }
    rect() {
      const q = this.quad();
      if (!q) return this.baseRect();
      const xs = q.map(p => p[0]), ys = q.map(p => p[1]);
      return [Math.floor(Math.min(...xs)), Math.floor(Math.min(...ys)), Math.ceil(Math.max(...xs)), Math.ceil(Math.max(...ys))];
    }
    containsRect(px, py) {
      if (!this.active || !this.visible || !this.member) return false;
      const r = this.rect();
      return px >= r[0] && px < r[2] && py >= r[1] && py < r[3];
    }
    contains(px, py) {
      if (!this.active || !this.visible || !this.member) return false;
      const m = this.member;
      // forme vectorielle non opaque : seule la forme elle-même (trait, remplissage) capte la souris
      // forme vectorielle non opaque : seule la forme (trait, remplissage) capte la souris
      if (m.type === 'vectorShape' && this.ink !== 0) return vectorHit(this, m, px, py);
      // encre cache sur une image : seule l'image (sans le blanc extérieur) capte la souris
      if (this.ink === 8 && m.type === 'bitmap') return pixelHit(this, m, px, py);
      const q = this.quad();
      if (!q) { const r = this.baseRect(); return px >= r[0] && px < r[2] && py >= r[1] && py < r[3]; }
      let inside = false;
      for (let i = 0, j = 3; i < 4; j = i++) {
        const [xi, yi] = q[i], [xj, yj] = q[j];
        if (((yi > py) !== (yj > py)) && (px < (xj - xi) * (py - yi) / (yj - yi) + xi)) inside = !inside;
      }
      return inside;
    }
  }

  // Survol au pixel près : les pixels de l'acteur sont calculés par le moteur (tampon logiciel),
  // la position de la souris est ramenée dans les coordonnées de l'acteur par la matrice du sprite.
  const hitCache = new WeakMap();
  function spriteMat(s) { const M = new LOOP.Mat(); spriteTransform(M, s); return M; }
  function pixelHit(s, m, px, py) {
    const inv = spriteMat(s).inverse();
    if (!inv) return false;
    const [lx, ly] = inv.apply(px, py);
    const w = Math.max(1, Math.ceil(m.width)), h = Math.max(1, Math.ceil(m.height));
    if (lx < -2 || ly < -2 || lx > w + 2 || ly > h + 2) return false;
    let c = hitCache.get(m);
    if (!c || c.v !== m.version || c.ink !== s.ink || c.w !== w || c.h !== h) {
      let d;
      if (m.type === 'text') {
        const cv = new LOOP.SoftCanvas(w, h), g = LOOP.gfx;
        LOOP.gfx = SOFT_GFX;
        try { m.draw(cv.getContext('2d'), 36, 1, null); } finally { LOOP.gfx = g; }
        d = cv.data;
      } else {
        const src = m.variantPixels(s.ink), iw = m.width, ih = m.height;
        if (iw === w && ih === h) d = src;
        else { const cv = new LOOP.SoftCanvas(w, h); cv.getContext('2d').drawImage(new LOOP.SoftImage(iw, ih, src), 0, 0, w, h); d = cv.data; }
      }
      c = { v: m.version, ink: s.ink, w, h, d };
      hitCache.set(m, c);
    }
    const cx = Math.floor(lx), cy = Math.floor(ly);
    for (let dy = -2; dy <= 2; dy++) for (let dx = -2; dx <= 2; dx++) { // tolérance de 2 pixels
      const X = cx + dx, Y = cy + dy;
      if (X >= 0 && Y >= 0 && X < w && Y < h && c.d[(Y * w + X) * 4 + 3] > 40) return true;
    }
    return false;
  }
  // forme vectorielle : contour aplati dans les coordonnées de l'acteur, test pair-impair et distance au trait
  const pathCache = new WeakMap();
  function vectorHit(s, m, px, py) {
    const inv = spriteMat(s).inverse();
    if (!inv) return false;
    const [lx, ly] = inv.apply(px, py);
    let pc = pathCache.get(m);
    if (!pc || pc.v !== m.version) {
      const g = new LOOP.SoftCanvas(0, 0).getContext('2d');
      m.path(g);
      pc = { v: m.version, polys: g._path.filter(q => q.length >= 4) };
      pathCache.set(m, pc);
    }
    if (m.closed && m.fillMode !== 'none' && LOOP.pointInPolys(pc.polys, lx, ly)) return true;
    const [sx, sy] = s.scale();
    const lw = Math.max(num(m.strokeWidth), 3 / Math.max(0.01, Math.min(Math.abs(sx), Math.abs(sy))));
    return LOOP.nearPolys(pc.polys, lx, ly, lw / 2);
  }

  // ------------------------------------------------------------ lecteur
  const P = LOOP.player = {
    movie: null, frame: 1, tempo: 30, sprites: [], frameInst: null, frameSpan: 0, movieInsts: [],
    pendingGo: null, inExit: false, timer0: 0, keyCode: 0, key: '', mouseX: 0, mouseY: 0, mouseDown: false,
    stageColor: [0, 0, 0], exitLock: 0, cursorNum: 0, running: false, rollTop: 0, downSprite: 0,
    lastClick: 0, G: {}, onQuit: null, phase: '',
    playStack: [], focus: 0, passFlag: false, paused: false, waiting: false,
  };
  // nom de film tel qu'écrit dans le Lingo -> clé (sans chemin, sans extension, sans point final)
  function canon(name) {
    let s = String(name).trim().split(/[\\/:]/).pop();
    s = s.replace(/\.+$/, '').replace(/\.(dxr|dir|dcr)$/i, '');
    return s.toLowerCase();
  }
  function knownMovie(name) {
    const k = canon(name);
    return MOVIES[k] || (LOOP.manifest && LOOP.manifest.some(f => f.toLowerCase() === k)) ? k : null;
  }
  for (let i = 0; i <= 1000; i++) P.sprites[i] = new Sprite(i);

  function extCast(name) {
    const k = name.toLowerCase();
    if (!EXTCASTS[k]) EXTCASTS[k] = new CastLib(EXTDATA[k] ? EXTDATA[k].name : name, 0, EXTDATA[k] || { members: {} });
    return EXTCASTS[k];
  }

  function castLib(x) {
    const libs = P.movie.libs;
    if (x instanceof CastLib) return x;
    if (isNum(x)) return libs[intOf(x) - 1] || null;
    const k = str(x).toLowerCase();
    return libs.find(c => c.name.toLowerCase() === k) || null;
  }

  // acteurs et sprites lus dans les paramètres des comportements (lingo.js, parseLiteral)
  LOOP.literalMember = (n, lib) => memberRef(n, lib) || VOID;
  LOOP.literalSprite = n => new SpriteRef(n);
  function memberRef(a, b) {
    if (a instanceof MemberRef) return a;
    if (a instanceof LOOP.Member) return new MemberRef(a.cast, a.num);
    if (a === VOID) return null;
    const libs = P.movie.libs;
    if (b !== VOID && b !== undefined) {
      const c = castLib(b);
      if (!c) { warn('distribution inconnue ' + str(b)); return null; }
      if (isNum(a)) return new MemberRef(c, intOf(a));
      const m = c.find(str(a));
      if (!m) { warn('acteur inconnu ' + str(a) + ' / ' + c.name); return new MemberRef(c, -1); }
      return new MemberRef(c, m.num);
    }
    if (isNum(a)) {
      const n = intOf(a);
      if (n > 65535) { const c = libs[(n >> 16)]; return new MemberRef(c || libs[0], n & 0xffff); }
      return new MemberRef(libs[0], n);
    }
    const name = str(a);
    for (const c of libs) { const m = c.find(name); if (m) return new MemberRef(c, m.num); }
    warn('acteur inconnu ' + name);
    return null;
  }
  P.resolveMember = function (v) {
    if (v instanceof MemberRef) return v.m;
    if (v instanceof LOOP.Member) return v;
    const r = memberRef(v, VOID);
    return r ? r.m : null;
  };

  // ------------------------------------------------------------ scripts
  function scriptFor(cl, mn) {
    return P.movie.scripts[cl + ':' + mn] || null;
  }
  function newInstance(sc, key, spriteNum, init) {
    const inst = new Instance(sc, key);
    inst.p.spritenum = spriteNum;
    const gpdl = sc.handlers.getpropertydescriptionlist;
    if (gpdl) {
      // valeurs par défaut des paramètres du comportement ; ce gestionnaire, écrit pour
      // l'éditeur de Director, n'est pas fait pour tourner dans le film : on tait ses erreurs
      LOOP._silence = true;
      try {
        const pl = gpdl(inst, [inst]);
        if (pl instanceof PList) for (let i = 0; i < pl.keys.length; i++) {
          const d = pl.vals[i];
          if (d instanceof PList) { const j = d.find(S('default')); if (j >= 0) inst.p[pl.keys[i].key] = dup(d.vals[j]); }
        }
      } catch (e) { }
      LOOP._silence = false;
    }
    if (init) {
      const v = parseLiteral(init);
      if (v instanceof PList) for (let i = 0; i < v.keys.length; i++) {
        const k = v.keys[i]; inst.p[(k.key || str(k)).toLowerCase()] = v.vals[i];
      }
    }
    return inst;
  }
  // renvoie vrai si le gestionnaire existe et n'a pas transmis l'événement (pass)
  function run(inst, h, args) {
    const fn = inst && inst.sc.handlers[h];
    if (!fn) return false;
    const saved = P.passFlag; P.passFlag = false;
    try { fn(inst, args); } catch (e) { console.error('[moteur] erreur dans ' + inst.key + ' ' + h, e); }
    const passed = P.passFlag; P.passFlag = saved;
    return !passed;
  }
  function runMovie(h, args) {
    for (const mi of P.movieInsts) if (mi.sc.handlers[h]) return run(mi, h, args || []);
    return false;
  }
  function spriteEvent(h, args) { // tous les comportements de tous les sprites
    for (let n = 1; n < P.sprites.length; n++) {
      const s = P.sprites[n];
      if (!s.active) continue;
      for (const b of s.beh.slice()) run(b, h, [b].concat(args || []));
    }
  }
  function frameEvent(h, args) {
    spriteEvent(h, args);
    if (P.frameInst && run(P.frameInst, h, [P.frameInst].concat(args || []))) return;
    runMovie(h, args);
  }

  // ------------------------------------------------------------ partition
  function scoreFrame(f) { return P.movie.data.frames[f - 1] || { sprites: {} }; }

  function applyScore(s, d, begin) {
    const set = (k, v) => { if (begin || !s.puppet[k]) s[k] = v; };
    if (begin || !s.puppet.member) s.ref = new MemberRef(P.movie.libs[d.cl - 1], d.mn);
    set('x', d.x); set('y', d.y); set('w', d.w); set('h', d.h);
    set('ink', d.ink); set('trails', d.trails);
    set('blend', d.blend ? Math.round(100 - d.blend * 100 / 255) : 100);
    set('rot', d.rot); set('skew', d.skew);
    // couleur d'avant-plan fixée dans la partition (titres des interfaces)
    set('fore', d.foreRGB && (d.foreRGB[0] || d.foreRGB[1] || d.foreRGB[2]) ? d.foreRGB.slice() : null);
    if (begin) s.stretch = !!d.stretch;
  }

  function updateSprites(f) {
    const fr = scoreFrame(f);
    const sp = fr.sprites || {};
    // fin des sprites qui quittent la partition
    const ending = [];
    for (let n = 1; n < P.sprites.length; n++) {
      const s = P.sprites[n], d = sp[n];
      if (s.puppetCh) continue;
      if (s.active && (!d || d.span !== s.span)) ending.push(s);
    }
    const frameEnd = P.frameInst && (!fr.script || fr.script.span !== P.frameSpan);
    for (const s of ending) for (const b of s.beh) run(b, 'endsprite', [b]);
    if (frameEnd) run(P.frameInst, 'endsprite', [P.frameInst]);
    for (const s of ending) s.clear();
    if (frameEnd) { P.frameInst = null; P.frameSpan = 0; }
    // nouveaux sprites
    const begins = [];
    for (const k of Object.keys(sp)) {
      const n = +k, d = sp[k], s = P.sprites[n];
      if (!s || s.puppetCh) continue;
      if (!s.active) {
        s.clear(); s.active = true; s.span = d.span;
        applyScore(s, d, true);
        for (const b of d.beh || []) {
          const sc = scriptFor(b.cl, b.mn);
          if (sc) s.beh.push(newInstance(sc, `${P.movie.data.name}:${b.cl}:${b.mn}`, n, b.init));
        }
        begins.push(s);
      } else applyScore(s, d, false);
    }
    let frameBegin = false;
    if (fr.script && !P.frameInst) {
      const sc = scriptFor(fr.script.cl, fr.script.mn);
      if (sc) { P.frameInst = newInstance(sc, `${P.movie.data.name}:frame:${fr.script.mn}`, 0, fr.script.init); P.frameSpan = fr.script.span; frameBegin = true; }
    }
    // le canal script (canal 0) reçoit beginSprite avant les sprites, dans l'ordre des canaux
    if (frameBegin) run(P.frameInst, 'beginsprite', [P.frameInst]);
    for (const s of begins) for (const b of s.beh.slice()) run(b, 'beginsprite', [b]);
    // film QuickTime (musique) : démarre / s'arrête avec son sprite
    if (LOOP.qt) LOOP.qt.sync(P.sprites);
    // retouches propres à l'œuvre, demandées par l'éditeur (index.htm : LOOP.retouches)
    const rt = LOOP.retouches && LOOP.retouches[P.movie.data.name];
    if (rt) for (const s of begins) try { rt(s, P.frame); } catch (e) { console.error(e); }
  }

  function endAllSprites() {
    for (let n = 1; n < P.sprites.length; n++) {
      const s = P.sprites[n];
      if (s.active) for (const b of s.beh) run(b, 'endsprite', [b]);
    }
    if (P.frameInst) run(P.frameInst, 'endsprite', [P.frameInst]);
    for (const s of P.sprites) s.clear();
    P.frameInst = null; P.frameSpan = 0;
  }

  // ------------------------------------------------------------ films
  function loadMovie(name) {
    const M = MOVIES[canon(name)];
    if (!M) { warn('film absent : ' + name); return false; }
    const d = M.data;
    const libs = [];
    d.castLibs.forEach((c, i) => {
      let lib;
      if (c.ext) lib = extCast(c.ext);
      else lib = new CastLib(c.name, i + 1, c);
      lib.index = i + 1; lib.name = c.name;
      libs.push(lib);
    });
    const movie = { data: d, libs, scripts: {}, labels: {} };
    movie.labelNames = {};
    for (const k of Object.keys(d.labels || {})) { movie.labels[k.toLowerCase()] = d.labels[k]; movie.labelNames[k.toLowerCase()] = k; }
    P.movie = movie;
    for (const k of Object.keys(M.factories)) {
      movie.scripts[k] = M.factories[k](LAPI, P.G, S, F);
    }
    // scripts d'acteurs
    P.movieInsts = [];
    d.castLibs.forEach((c, i) => {
      if (!c.members) return;
      for (const num of Object.keys(c.members)) {
        const md = c.members[num];
        if (md.type === 'script' && md.kind === 'movie') {
          const sc = movie.scripts[(i + 1) + ':' + num];
          if (sc) P.movieInsts.push(new Instance(sc, d.name + ':movie:' + num));
        }
      }
    });
    P.tempo = d.stage.tempo || 30;
    if (!P.started) { P.stageColor = d.stage.color.slice(); P.started = true; }
    return true;
  }

  function resetStageMode() {
    P.stageMode = false;
    for (const rs of RSS) { rs.screenC = null; rs.scrShown = null; rs.img = null; }
  }
  P.resetStageMode = resetStageMode;
  function startMovie(name, frame) {
    TIMEOUTS.clear();                     // les minuteries ne survivent pas au changement de film
    for (const sp of P.sprites) sp.visible = 1;
    if (!loadMovie(name)) return false;
    resetStageMode();
    clearTrails(); // la scène est repeinte au chargement d'un film
    for (const rs of RSS) { rs.recs = new WeakMap(); rs.snap = null; rs.prevKeys = null; }
    P.frame = 1;
    P.phase = 'prepareMovie';
    runMovie('preparemovie', []);
    P.frame = resolveFrame(frame) || 1;
    P.phase = 'frame';
    updateSprites(P.frame);
    frameEvent('prepareframe', []);
    runMovie('startmovie', []);
    render();
    frameEvent('enterframe', []);
    return true;
  }

  function resolveFrame(f) {
    if (f === VOID || f === undefined) return null;
    if (isNum(f)) return Math.max(1, intOf(f));
    const k = str(f).toLowerCase();
    if (P.movie.labels[k] !== undefined) return P.movie.labels[k];
    warn('repère inconnu ' + str(f));
    return null;
  }

  function go(frame, movie) {
    if (movie !== VOID && movie !== undefined) {
      const name = knownMovie(str(movie));
      if (!name) { warn('film absent : ' + str(movie)); return; }
      P.pendingGo = { movie: name, frame };
      return;
    }
    const f = resolveFrame(frame);
    if (f === null) return;
    // un « go to the frame » ne remplace pas un saut déjà demandé ailleurs
    if (P.pendingGo && f === P.frame) return;
    P.pendingGo = { frame: f };
  }

  // ------------------------------------------------------------ minuteries (timeout)
  // timeout("nom").new(période en ms, #gestionnaire, cible) appelle le gestionnaire de la cible
  // (ou des scripts d'animation) toutes les « période » ms, jusqu'à .forget() (Director 8 et +).
  class Timeout {
    constructor(name) { this.name = name; this.period = 0; this.handler = null; this.target = VOID; this.next = 0; this.alive = false; }
    lingoRepr() { return 'timeout("' + this.name + '")'; }
  }
  const TIMEOUTS = new Map();
  function timeoutTick() {
    const now = performance.now();
    for (const t of [...TIMEOUTS.values()]) {
      if (!t.alive || now < t.next) continue;
      t.next = now + Math.max(1, t.period);
      const h = t.handler, o = t.target;
      if (o instanceof Instance && o.sc.handlers[h]) o.sc.handlers[h](o, [o, t]);
      else call(h, [t]);
    }
  }

  // une étape de lecture : exitFrame du cadre courant puis entrée dans le suivant
  function step() {
    timeoutTick();
    P.steps = (P.steps || 0) + 1;
    P.phase = 'exit';
    frameEvent('exitframe', []);
    if (!P.running) return; // halt / quit : la lecture s'arrête sur l'image en cours
    const g = P.pendingGo; P.pendingGo = null;
    if (g && g.movie) {
      endAllSprites();
      runMovie('stopmovie', []);
      P.phase = '';
      if (LOOP.ensureMovie && !(LOOP.isReady && LOOP.isReady(g.movie))) {
        P.waiting = true;
        LOOP.ensureMovie(g.movie).then(() => { P.waiting = false; last = 0; startMovie(g.movie, g.frame); })
          .catch(e => { console.error(e); P.waiting = false; });
        return;
      }
      startMovie(g.movie, g.frame);
      return;
    }
    let nf = g ? g.frame : P.frame + 1;
    const nframes = P.movie.data.frames.length;
    if (nf > nframes) nf = g ? nframes : 1;
    P.frame = nf;
    P.phase = 'frame';
    updateSprites(nf);
    frameEvent('prepareframe', []);
    render();
    frameEvent('enterframe', []);
    rollCheck();
  }

  // ------------------------------------------------------------ boucle
  let last = 0, acc = 0, raf = 0;
  function loop(t) {
    raf = requestAnimationFrame(loop);
    if (!P.running) return;
    if (P.paused || P.waiting) { last = t; acc = 0; return; }
    if (P.delayUntil && performance.now() < P.delayUntil) { last = t; acc = 0; return; }   // « delay »
    const dt = Math.min(250, t - (last || t));
    last = t;
    acc += dt;
    const period = 1000 / Math.max(1, Math.min(P.tempo, LOOP.MAX_FPS || 60));
    if (acc >= period - 1) {
      acc = Math.min(acc - period, period);
      const t0 = performance.now();
      try { step(); } catch (e) { console.error(e); }
      if (LOOP.frameTimes) LOOP.frameTimes.push(performance.now() - t0); // mesure (essais)
    }
  }

  // ------------------------------------------------------------ rendu
  // La scène est un tampon de pixels calculé par le moteur (moteur/raster.js) ; le canevas de la
  // page ne reçoit que l'image finie (putImageData). Les variables ci-dessous désignent l'état de
  // rendu courant (RS) : celui de la page, ou un second état pour les essais de comparaison.
  const SOFT_GFX = LOOP.gfx;
  let canvas, g2, trailC, trailG, scratch, scratchG, R = 1, RS = null;
  const SW = 800, SH = 600;
  const RSS = [];
  function makeRS(display, gfx) {
    gfx = gfx || SOFT_GFX;
    const rs = { display, gfx, R: 1, st: new WeakMap(), recs: new WeakMap(), img: null };
    rs.stage = gfx.direct ? display : gfx.canvas(SW, SH);
    rs.g2 = rs.stage.getContext('2d');
    rs.trailC = gfx.canvas(SW, SH); rs.trailG = rs.trailC.getContext('2d');
    rs.scratch = gfx.canvas(SW, SH); rs.scratchG = rs.scratch.getContext('2d');
    RSS.push(rs);
    return rs;
  }
  function useRS(rs) {
    RS = rs; LOOP.gfx = rs.gfx;
    canvas = rs.stage; g2 = rs.g2; trailC = rs.trailC; trailG = rs.trailG; scratch = rs.scratch; scratchG = rs.scratchG; R = rs.R;
  }
  // état de rendu propre à un sprite (traînées, effacement) pour l'état de rendu courant
  function rst(s) { let o = RS.st.get(s); if (!o) RS.st.set(s, o = {}); return o; }
  function setupCanvas(c) {
    const rs = makeRS(c);
    LOOP.measureCtx = new LOOP.SoftCanvas(0, 0).getContext('2d');
    useRS(rs);
    resize();
  }
  P.addRenderState = (display, gfx) => makeRS(display, gfx); // essais : second rendu du même état
  function resize() {
    const disp = RS.display;
    const box = disp.getBoundingClientRect ? disp.getBoundingClientRect() : { width: SW };
    // résolution interne : jusqu'à 2 fois la scène (le calcul est fait en JavaScript)
    const r = Math.min(2, Math.max(1, (box.width / SW) * (W.devicePixelRatio || 1)));
    // Résolution interne = taille réelle du canevas à l'écran (pixels de l'appareil), largeur multiple de 4
    // (hauteur entière en 4/3) : le navigateur n'a plus à rééchantillonner l'image, et la peinture (image de
    // la scène, 800 × 600) est agrandie au plus proche voisin, sans flou, comme les lettres MOI / TOI de
    // Director. (Auparavant : résolution arrondie au quart, puis lissage par le navigateur.)
    const nr = Math.max(4, Math.round(SW * r / 4) * 4) / SW;
    if (nr !== RS.R || RS.stage.width !== Math.round(SW * nr)) {
      RS.R = R = nr;
      if (disp !== RS.stage) { disp.width = Math.round(SW * R); disp.height = Math.round(SH * R); }
      RS.stage.width = Math.round(SW * R); RS.stage.height = Math.round(SH * R);
      const old = trailC.width ? trailC : null;
      let keep = null;
      if (old) { keep = RS.gfx.canvas(old.width, old.height); keep.getContext('2d').drawImage(old, 0, 0); }
      trailC.width = Math.round(SW * R); trailC.height = Math.round(SH * R);
      if (keep) { trailG.setTransform(1, 0, 0, 1, 0, 0); trailG.drawImage(keep, 0, 0, trailC.width, trailC.height); if (RS.trailBox) RS.trailBox = [0, 0, trailC.width, trailC.height]; }
      scratch.width = Math.round(SW * R); scratch.height = Math.round(SH * R);
      RS.img = null;
    }
  }
  function clearTrails() {
    for (const rs of RSS) {
      rs.trailBox = null;
      rs.trailG.setTransform(1, 0, 0, 1, 0, 0);
      rs.trailG.clearRect(0, 0, rs.trailC.width, rs.trailC.height);
      rs.st = new WeakMap();
    }
  }

  function spriteTransform(ctx, s) {
    const [sx, sy] = s.scale();
    const m = s.member;
    ctx.translate(s.x, s.y);
    if (s.rot) ctx.rotate(num(s.rot) * Math.PI / 180);
    if (s.skew) ctx.transform(1, 0, Math.tan(num(s.skew) * Math.PI / 180), 1, 0, 0);
    if (s.flipH || s.flipV) ctx.scale(s.flipH ? -1 : 1, s.flipV ? -1 : 1);
    ctx.scale(sx, sy);
    if (m) ctx.translate(-m.regX, -m.regY);
  }
  // encres valides de Director : 0-9 et 32-41 ; une autre valeur (voiles : ink = 26) agit comme Copie
  const inkOf = i => ((i >= 0 && i <= 9) || (i >= 32 && i <= 41) ? i : 0);
  function drawSprite(ctx, s0) {
    const s = s0.ink === inkOf(s0.ink) ? s0 : Object.assign(Object.create(Object.getPrototypeOf(s0)), s0, { ink: 0 });
    const m = s.member;
    if (!m || !s.visible) return;
    let alpha = Math.max(0, Math.min(100, num(s.blend))) / 100;
    // filigrane (texte à blend ≤ 10) : Windows le trace en traits d'un pixel, le navigateur en traits
    // lissés plus larges ; l'opacité est réduite (× 0,6) pour retrouver la discrétion de VirtualBox
    if (alpha <= 0.1 && m && m.type === 'text' && s.ink === 36) alpha *= 0.6;
    if (alpha <= 0) return;
    if (m.type === 'bitmap' && s.ink === 2) return drawReverse(ctx, s, alpha);
    // rendu logiciel : les opérations de dessin du sprite sont enregistrées en calques, recalculés
    // seulement quand le sprite change (position, acteur, couleur…), puis recomposés avec l'opacité
    if (LOOP.gfx.kind === 'soft' && ctx.canvas && ctx.canvas.data) {
      const key = layerKey(s);
      let rec = RS.recs.get(s0);
      // sprite qui change à chaque image (forme animée) : dessiné directement, sans calque ;
      // dès qu'il reste identique, il est enregistré en calques
      let direct = false;
      if (rec && rec.key !== key && rec.when >= RS.frameNo - 1) {
        rec = { key, layers: null, when: RS.frameNo }; RS.recs.set(s0, rec); direct = true;
      }
      if (!direct && (!rec || rec.key !== key || !rec.layers)) {
        const when = rec && rec.key === key ? rec.when : RS.frameNo;
        // cadre du calque : étendue du dessin de l'acteur (un texte sans retour à la ligne peut
        // déborder de sa boîte), portée sur la scène par la matrice du sprite
        let bx0 = 0, bx1 = m.width, by1 = m.height;
        if (m.type === 'text') {
          let mw = 0; for (const l of m.layout().lines) mw = Math.max(mw, l.w);
          bx0 = Math.min(0, m.boxW - mw); bx1 = Math.max(m.boxW, mw);
        }
        const M = new LOOP.Mat([R, 0, 0, R, 0, 0]); spriteTransform(M, s);
        const cs = [[bx0 - 4, -4], [bx1 + 4, -4], [bx1 + 4, by1 + 4], [bx0 - 4, by1 + 4]].map(([x, y]) => M.apply(x, y));
        const fx = Math.floor(Math.min(...cs.map(c => c[0]))) - 2, fy = Math.floor(Math.min(...cs.map(c => c[1]))) - 2;
        const fw = Math.max(1, Math.ceil(Math.max(...cs.map(c => c[0]))) + 2 - fx), fh = Math.max(1, Math.ceil(Math.max(...cs.map(c => c[1]))) + 2 - fy);
        // cadre limité à la scène (avec une marge) : les formes géantes ne coûtent que leur partie visible
        const cx0 = Math.max(fx, -8), cy0 = Math.max(fy, -8);
        const cx1 = Math.min(fx + fw, SW * R + 8), cy1 = Math.min(fy + fh, SH * R + 8);
        const L = new LOOP.LayerCtx([cx0, cy0, Math.max(1, cx1 - cx0), Math.max(1, cy1 - cy0)]);
        L.setTransform(R, 0, 0, R, 0, 0);
        spriteTransform(L, s);
        if (m.type === 'bitmap') {
          let img = m.img;
          if (s.ink === 1 || s.ink === 36 || s.ink === 8) img = m.variant(s.ink);
          if (img) { L.imageSmoothingEnabled = true; L.drawImage(img, 0, 0, m.width, m.height); }
        } else if (m.type === 'vectorShape' || m.type === 'text' || m.type === 'shape') {
          m.draw(L, s.ink, 1, s.fore);
        }
        rec = { key, layers: L.layers.map(LOOP.trimLayer).filter(Boolean), when };
        RS.recs.set(s0, rec);
      }
      if (direct) {
        directDraw(ctx, s, m, alpha);
        if (ctx === trailG) { const r = s.rect(); const b = [Math.floor(r[0] * R) - 8, Math.floor(r[1] * R) - 8, Math.ceil(r[2] * R) + 8, Math.ceil(r[3] * R) + 8]; const o = RS.trailBox; RS.trailBox = o ? [Math.min(o[0], b[0]), Math.min(o[1], b[1]), Math.max(o[2], b[2]), Math.max(o[3], b[3])] : b; }
        return;
      }
      LOOP.playLayers(ctx.canvas, rec.layers, alpha);
      // rectangle utile du calque des traînées
      if (ctx === trailG) for (const l of rec.layers) {
        const b = RS.trailBox;
        RS.trailBox = b ? [Math.min(b[0], l.x), Math.min(b[1], l.y), Math.max(b[2], l.x + l.w), Math.max(b[3], l.y + l.h)] : [l.x, l.y, l.x + l.w, l.y + l.h];
      }
      return;
    }
    directDraw(ctx, s, m, alpha);
  }
  function directDraw(ctx, s, m, alpha) {
    ctx.save();
    ctx.setTransform(R, 0, 0, R, 0, 0);
    ctx.globalAlpha = alpha;
    spriteTransform(ctx, s);
    if (m.type === 'bitmap') {
      let img = m.img;
      if (s.ink === 1 || s.ink === 36 || s.ink === 8) img = m.variant(s.ink);
      if (img) { ctx.imageSmoothingEnabled = true; ctx.drawImage(img, 0, 0, m.width, m.height); }
    } else if (m.type === 'vectorShape' || m.type === 'text' || m.type === 'shape') {
      m.draw(ctx, s.ink, alpha, s.fore);
    }
    ctx.restore();
  }
  // encre « Reverse » (2) : destination ^= ~source, le blanc de la source est neutre
  function drawReverse(ctx, s, alpha) {
    const r = s.rect();
    const pad = 2;
    const tgt = ctx.canvas;
    let x0 = Math.floor((r[0] - pad) * R), y0 = Math.floor((r[1] - pad) * R);
    let x1 = Math.ceil((r[2] + pad) * R), y1 = Math.ceil((r[3] + pad) * R);
    if (s.rot) { const c = Math.max(r[2] - r[0], r[3] - r[1]) * R; x0 -= c; y0 -= c; x1 += c; y1 += c; }
    x0 = Math.max(0, x0); y0 = Math.max(0, y0); x1 = Math.min(tgt.width, x1); y1 = Math.min(tgt.height, y1);
    const w = x1 - x0, h = y1 - y0;
    if (w <= 0 || h <= 0) return;
    scratchG.setTransform(1, 0, 0, 1, 0, 0);
    scratchG.clearRect(x0, y0, w, h);
    scratchG.save();
    scratchG.setTransform(R, 0, 0, R, 0, 0);
    spriteTransform(scratchG, s);
    scratchG.imageSmoothingEnabled = true;
    scratchG.drawImage(s.member.img || s.member.variant(0), 0, 0, s.member.width, s.member.height);
    scratchG.restore();
    const gfx = LOOP.gfx, sp = gfx.pixels(scratch), dp = gfx.pixels(tgt);
    const src = sp.data, dst = dp.data, SWp = sp.width, DWp = dp.width;
    for (let y = y0; y < y1; y++) {
      for (let x = x0; x < x1; x++) {
        const i = (y * SWp + x) * 4, o = (y * DWp + x) * 4;
        const a = src[i + 3] / 255 * alpha;
        if (a <= 0) continue;
        for (let k = 0; k < 3; k++) {
          const v = dst[o + k] ^ (255 - src[i + k]);
          dst[o + k] = Math.round(dst[o + k] * (1 - a) + v * a);
        }
      }
    }
    if (gfx.commit) gfx.commit(tgt, dp);
  }
  function ordered() {
    const list = [];
    for (let n = 1; n < P.sprites.length; n++) if (P.sprites[n].active) list.push(P.sprites[n]);
    list.sort((a, b) => ((a.locZ ?? a.n) - (b.locZ ?? b.n)) || (a.n - b.n));
    return list;
  }
  // Un sprite à traînées ne s'imprime que s'il a changé depuis sa dernière impression : comme dans
  // Director, un sprite immobile n'est pas redessiné (sinon un blend de 3 % noircit en quelques
  // secondes, jungle_filtre).
  function trailSig(s) {
    const m = s.member;
    return [m ? m.cast && m.cast.index : 0, m ? m.num : 0, m ? m.version : 0, s.x, s.y, s.w, s.h, s.stretch, s.rot, s.skew,
      s.flipH, s.flipV, s.ink, s.blend, s.visible, s.fore ? s.fore.join(',') : ''].join('|');
  }
  // clé du calque d'un sprite : tout ce qui change son dessin, sauf l'opacité (blend)
  function layerKey(s) {
    const m = s.member;
    return [m.cast && m.cast.index, m.num, m.version, s.x, s.y, s.w, s.h, s.stretch, s.rot, s.skew,
      s.flipH, s.flipV, s.ink, s.fore ? s.fore.join(',') : '', R].join('|');
  }
  function trailDraw(s) {
    const sig = trailSig(s), o = rst(s);
    if (o.trailSig === sig) return;
    o.trailSig = sig;
    drawSprite(trailG, s);
  }
  // rendu de l'image : pour la page, puis pour les états de rendu d'essai éventuels
  function render() {
    if (!RSS.length || P.ended) return;
    for (const rs of RSS) { useRS(rs); renderRS(); }
    useRS(RSS[0]);
  }
  function renderRS() {
    resize();
    RS.frameNo = (RS.frameNo || 0) + 1;
    if (P.stageMode) return renderScreen();
    // Texte presque transparent (blend ≤ 10, encre fond transparent) : sous VirtualBox il n'apparaît
    // que sur le fond noir, jamais à travers les formes (texte d'explication du lanceur) ; il est
    // donc dessiné avant les autres sprites.
    const faint = s => s.blend <= 10 && s.ink === 36 && s.member && s.member.type === 'text';
    const list0 = ordered();
    const list = list0.filter(faint).concat(list0.filter(s => !faint(s)));
    // Effacement façon Director : quand un sprite change, sa position précédente est repeinte
    // (traînées comprises) sauf s'il avait ses traînées allumées à l'image précédente ; c'est l'état
    // de l'image précédente qui compte, pas celui qu'un script vient de fixer. Dans gen1x8, les points
    // n'allument leurs traînées qu'une image sur cinq : seuls quelques pas laissent une trace, d'où les
    // points épars des enregistrements Windows (et non des taches pleines).
    for (const s of list) {
      const sig = trailSig(s), r = s.rect(), st = rst(s);
      if (st.eraseSig != null && st.eraseSig !== sig && st.eraseRect && !st.prevTrails) {
        const o = st.eraseRect, l = o[0] - 1, tp = o[1] - 1, rr = o[2] + 1, b = o[3] + 1;
        trailG.setTransform(1, 0, 0, 1, 0, 0);
        trailG.clearRect(Math.floor(l * R), Math.floor(tp * R), Math.ceil((rr - l) * R), Math.ceil((b - tp) * R));
        for (const q of list) if (q.trails && q !== s) { const qr = q.rect(); if (qr[0] < rr && qr[2] > l && qr[1] < b && qr[3] > tp) rst(q).trailSig = null; }
      }
      st.eraseSig = sig; st.eraseRect = r; st.prevTrails = s.trails;
    }
    for (const s of list) if (s.trails) trailDraw(s);
    // Les traînées s'impriment sur la scène au niveau du premier sprite à traînées :
    // un fond fixe placé dessous (fond_blanc de jungle_filtre) ne les efface pas.
    const firstT = list.findIndex(s => s.trails);
    const cut = firstT < 0 ? list.length : firstT;
    const pre = list.slice(0, cut).filter(s => !s.trails);
    let from = 0;
    const paintStage = () => {
      g2.setTransform(1, 0, 0, 1, 0, 0);
      g2.globalAlpha = 1;
      g2.fillStyle = css(P.stageColor);
      g2.fillRect(0, 0, canvas.width, canvas.height);
    };
    if (RS.gfx.kind === 'soft') {
      // Fond inchangé : la scène telle qu'elle était après les sprites du dessous restés identiques
      // depuis l'image précédente est conservée, et seuls les sprites suivants sont recomposés.
      const base = css(P.stageColor) + '|' + R + '|' + canvas.width;
      const keys = pre.map(s => (s.member && s.visible ? s.blend + '|' + layerKey(s) : '-'));
      const prev = RS.prevKeys;
      let p = 0;
      if (prev && prev.base === base) while (p < keys.length && p < prev.keys.length && keys[p] === prev.keys[p]) p++;
      RS.prevKeys = { base, keys };
      const sn = RS.snap;
      if (sn && sn.base === base && sn.n <= p && sn.data.length === canvas.data.length && sn.keys.every((k, i) => k === keys[i])) {
        canvas.data.set(sn.data); from = sn.n;
      } else { paintStage(); RS.snap = null; }
      for (let i = from; i < p; i++) drawSprite(g2, pre[i]);
      if (p > 0 && (!RS.snap || RS.snap.n !== p)) {
        const keep = RS.snap && RS.snap.data.length === canvas.data.length ? RS.snap.data : new Uint8ClampedArray(canvas.data.length);
        keep.set(canvas.data);
        RS.snap = { base, n: p, keys: keys.slice(0, p), data: keep };
      }
      from = p;
    } else paintStage();
    for (let i = from; i < pre.length; i++) drawSprite(g2, pre[i]);
    g2.setTransform(1, 0, 0, 1, 0, 0); g2.globalAlpha = 1; g2.globalCompositeOperation = 'source-over';
    if (RS.gfx.kind === 'soft') { if (RS.trailBox) LOOP.compositeOver(canvas, trailC, RS.trailBox); }
    else g2.drawImage(trailC, 0, 0);
    for (let i = cut; i < list.length; i++) if (!list[i].trails) drawSprite(g2, list[i]);
    const fs = focusSprite();
    if (fs && fs.visible && (performance.now() % 1000) < 550) {
      const m = fs.member, c = m.caretPos();
      g2.save(); g2.setTransform(R, 0, 0, R, 0, 0);
      g2.translate(fs.x, fs.y); g2.translate(-m.regX, -m.regY);
      const st = m.styleAt(m.text.length - 1);
      g2.fillStyle = css(st.color); g2.fillRect(Math.round(c.x) + 1, c.y + 1, 1, Math.max(1, c.h - 2));
      g2.restore();
    }
    // calques des sprites disparus : libérés
    if (RS.frameNo % 30 === 0) for (const s of P.sprites) if (!s.active && RS.recs.has(s)) RS.recs.delete(s);
    // affichage : l'image calculée est posée telle quelle sur le canevas de la page
    if (RS.display !== RS.stage) {
      if (!RS.img || RS.img.width !== RS.stage.width || RS.img.data !== RS.stage.data) {
        RS.img = new ImageData(RS.stage.data, RS.stage.width, RS.stage.height);
        RS.dctx = RS.display.getContext('2d');
      }
      RS.dctx.putImageData(RS.img, 0, 0);
    }
  }
  // ------------------------------------------------------------ scène peinte (the stage.image)
  // Dès qu'un script dessine sur l'image de la scène, l'écran devient, comme dans Director, une image
  // persistante (RS.screenC) : à chaque image, seules les zones des sprites qui ont changé (ancienne et
  // nouvelle place) sont recomposées à partir de la couleur de scène et des sprites ; un sprite à
  // traînées est simplement redessiné à sa nouvelle place ; un sprite resté identique n'est pas
  // redessiné et reste donc recouvert par ce que le script a peint par-dessus.
  function screenOf(rs) {
    const W2 = rs.stage.width, H2 = rs.stage.height;
    if (!rs.screenC || rs.screenC.width !== W2 || rs.screenC.height !== H2) {
      const old = rs.screenC ? downsample(rs.screenC, rs.screenR) : null;
      rs.screenC = new LOOP.SoftCanvas(W2, H2); rs.screenR = rs.R; rs.screenG = rs.screenC.getContext('2d');
      if (old) upscale(rs.screenC, rs.R, old, [0, 0, SW, SH]);
      else rs.screenC.data.set(rs.stage.data);
    }
    return rs.screenC;
  }
  // écran (résolution interne) -> image logique 800 × 600
  function downsample(cv, r) {
    const out = new Uint8ClampedArray(SW * SH * 4), o32 = new Uint32Array(out.buffer), s32 = new Uint32Array(cv.data.buffer);
    const W2 = cv.width, H2 = cv.height;
    const xs = new Int32Array(SW);
    for (let x = 0; x < SW; x++) xs[x] = Math.min(W2 - 1, Math.floor((x + 0.5) * r));
    for (let y = 0; y < SH; y++) {
      const row = Math.min(H2 - 1, Math.floor((y + 0.5) * r)) * W2, o = y * SW;
      for (let x = 0; x < SW; x++) o32[o + x] = s32[row + xs[x]];
    }
    return out;
  }
  // image logique -> écran, dans le rectangle logique rc
  function upscale(cv, r, src, rc) {
    const W2 = cv.width, H2 = cv.height, d32 = new Uint32Array(cv.data.buffer), s32 = new Uint32Array(src.buffer);
    const X0 = Math.max(0, Math.floor(rc[0] * r)), Y0 = Math.max(0, Math.floor(rc[1] * r));
    const X1 = Math.min(W2, Math.ceil(rc[2] * r)), Y1 = Math.min(H2, Math.ceil(rc[3] * r));
    const xs = new Int32Array(Math.max(0, X1 - X0));
    for (let X = X0; X < X1; X++) xs[X - X0] = Math.min(SW - 1, Math.floor(X / r));
    for (let Y = Y0; Y < Y1; Y++) {
      const srow = Math.min(SH - 1, Math.floor(Y / r)) * SW, drow = Y * W2;
      for (let X = X0; X < X1; X++) d32[drow + X] = s32[srow + xs[X - X0]];
    }
  }
  function enterStageMode() {
    P.stageMode = true;
    for (const rs of RSS) {
      useRS(rs);
      screenOf(rs);
      rs.scrShown = ordered();
      for (const s of rs.scrShown) { const st = rst(s); st.scrSig = trailSig(s); st.scrRect = s.visible && s.member ? s.rect() : null; st.scrTrails = s.trails; }
    }
    useRS(RSS[0]);
  }
  P.stageRead = function () {
    if (!RSS.length) { const d = new Uint8ClampedArray(SW * SH * 4); d.fill(255); return d; }
    const rs = RSS[0];
    return P.stageMode ? downsample(screenOf(rs), rs.screenR) : downsample(rs.stage, rs.R);
  };
  P.stageWrite = function (buf, rc) {
    if (!RSS.length) return;
    if (!P.stageMode) enterStageMode();
    for (const rs of RSS) upscale(screenOf(rs), rs.screenR, buf, rc);
  };
  function renderScreen() {
    const scr = screenOf(RS);
    const list = ordered();
    const dirty = [], trailList = [], seen = new Set(list);
    for (const s of list) {
      const st = rst(s), sig = trailSig(s);
      const r = s.visible && s.member ? s.rect() : null;
      if (st.scrSig === undefined) { if (r) dirty.push(r); }
      else if (st.scrSig !== sig) {
        if (s.trails && st.scrTrails) { if (r) trailList.push(s); }
        else { if (st.scrRect) dirty.push(st.scrRect); if (r) dirty.push(r); }
      }
      st.scrSig = sig; st.scrRect = r; st.scrTrails = s.trails;
    }
    for (const s of RS.scrShown || []) if (!seen.has(s)) {
      const st = rst(s);
      if (st.scrRect) dirty.push(st.scrRect);
      st.scrSig = undefined; st.scrRect = null;
    }
    RS.scrShown = list;
    if (dirty.length) {
      // composition complète (couleur de scène + sprites) puis recopie des seules zones à refaire
      g2.setTransform(1, 0, 0, 1, 0, 0); g2.globalAlpha = 1;
      g2.fillStyle = css(P.stageColor); g2.fillRect(0, 0, canvas.width, canvas.height);
      RS.snap = null; RS.prevKeys = null;
      for (const s of list) drawSprite(g2, s);
      const W2 = scr.width, H2 = scr.height, s32 = new Uint32Array(canvas.data.buffer), d32 = new Uint32Array(scr.data.buffer);
      for (const r of dirty) {
        const m = 3; // marge : lissage des bords, débordement des lettres italiques
        const X0 = Math.max(0, Math.floor((r[0] - m) * R)), Y0 = Math.max(0, Math.floor((r[1] - m) * R));
        const X1 = Math.min(W2, Math.ceil((r[2] + m) * R)), Y1 = Math.min(H2, Math.ceil((r[3] + m) * R));
        for (let Y = Y0; Y < Y1; Y++) { const o = Y * W2; d32.set(s32.subarray(o + X0, o + X1), o + X0); }
      }
    }
    // option d'essai (index.htm) : redessiner aussi, à chaque image, les sprites restés identiques
    if (LOOP.redessinerSpritesFixes) for (const s of list) if (!s.trails && s.visible && s.member && !trailList.includes(s)) trailList.push(s);
    for (const s of trailList) drawSprite(RS.screenG, s);
    if (RS.display !== RS.stage) {
      if (!RS.img || RS.img.width !== scr.width || RS.img.data !== scr.data) {
        RS.img = new ImageData(scr.data, scr.width, scr.height);
        RS.dctx = RS.display.getContext('2d');
      }
      RS.dctx.putImageData(RS.img, 0, 0);
    }
  }

  function updateStage() { // l'image finale est tracée à chaque image ; ici on fixe les traînées
    if (!RSS.length) return;
    for (const rs of RSS) { useRS(rs); for (const s of ordered()) if (s.trails) trailDraw(s); }
    useRS(RSS[0]);
  }

  // ------------------------------------------------------------ curseurs
  // Curseurs Director : 258 (croix « select »), 284 et 280 redessinés d'après l'enregistrement
  // de l'œuvre sous Windows ; les autres sont approchés par les curseurs du navigateur.
  const CUR_IMG = {};
  function drawCursor(n) {
    const rects = [];
    const box = (x, y, w, h, col) => rects.push(`<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${col}"/>`);
    if (n === 258) { // croix creuse blanche cernée de noir
      box(8, 1, 5, 19, '#000'); box(1, 8, 19, 5, '#000');
      box(9, 2, 3, 17, '#fff'); box(2, 9, 17, 3, '#fff');
      box(10, 3, 1, 15, '#000'); box(3, 10, 15, 1, '#000');
      box(9, 9, 3, 3, '#000');
    } else if (n === 284) { // deux barres et flèches verticales
      box(2, 8, 17, 1, '#fff'); box(2, 12, 17, 1, '#fff');
      box(10, 2, 1, 5, '#fff'); box(10, 14, 1, 5, '#fff');
      box(9, 3, 3, 1, '#fff'); box(9, 17, 3, 1, '#fff');
    } else if (n === 257) { box(5, 5, 11, 11, '#000'); box(6, 6, 9, 9, '#fff'); }
    else return null;
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="21" height="21" shape-rendering="crispEdges">${rects.join('')}</svg>`;
    return ['data:image/svg+xml,' + encodeURIComponent(svg), 10, 10];
  }
  const CURSORS = { 0: 'default', '-1': 'default', 1: 'text', 2: 'crosshair', 3: 'crosshair', 4: 'wait', 200: 'none',
    254: 'help', 256: 'crosshair', 259: 'crosshair', 260: 'grab', 272: 'crosshair',
    273: 'pointer', 274: 'crosshair', 277: 'ns-resize', 278: 'ew-resize', 279: 'nwse-resize', 280: 'pointer',
    281: 'no-drop', 282: 'copy', 283: 'default', 285: 'move', 286: 'ew-resize', 287: 'ns-resize',
    288: 'nesw-resize', 289: 'nwse-resize', 292: 'zoom-in', 293: 'zoom-out' };
  function setCursor(n) {
    P.cursorNum = n;
    if (!RS) return;
    if (CUR_IMG[n] === undefined) {
      const d = drawCursor(n);
      CUR_IMG[n] = d ? `url("${d[0]}") ${d[1]} ${d[2]}, default` : null;
    }
    RSS[0].display.style.cursor = CUR_IMG[n] || CURSORS[n] || 'default';
  }

  // ------------------------------------------------------------ souris / clavier
  // Seuls les sprites « opaques à la souris » (dotés d'un gestionnaire souris, ou éditables)
  // reçoivent les événements ; les autres laissent passer le clic vers ce qui est dessous.
  const MOUSE_H = ['mousedown', 'mouseup', 'mouseenter', 'mouseleave', 'mousewithin', 'mouseupoutside', 'rightmousedown', 'rightmouseup'];
  function mouseOpaque(s) {
    if (s.editable) return true;
    if (s.beh.some(b => MOUSE_H.some(h => b.sc.handlers[h]))) return true;
    const m = s.member;
    const ms = m && m.cast && P.movie.scripts['m' + m.cast.index + ':' + m.num];
    return !!(ms && MOUSE_H.some(h => ms.handlers[h]));
  }
  P.topSpriteAt = (x, y) => topSpriteAt(x, y);
  function topSpriteAt(x, y) {
    const list = ordered();
    for (let i = list.length - 1; i >= 0; i--) {
      const s = list[i];
      if (mouseOpaque(s) && s.contains(x, y)) return s;
    }
    return null;
  }
  // « the rollover » : dans Director, c'est le sprite le plus haut sous la souris, qu'il ait ou non
  // un gestionnaire souris (a_chant : la figure du chanteur ne réagit que par « the rollover »).
  function topAnySpriteAt(x, y) {
    const list = ordered();
    for (let i = list.length - 1; i >= 0; i--) if (list[i].contains(x, y)) return list[i];
    return null;
  }
  function spriteMessage(s, h, args) {
    let handled = false, any = false;
    if (s) {
      for (const b of s.beh.slice()) {
        if (!b.sc.handlers[h]) continue;
        any = true;
        if (run(b, h, [b].concat(args || []))) handled = true;
      }
      if (!any) {
        const m = s.member;
        const ms = m && m.cast && P.movie.scripts['m' + m.cast.index + ':' + m.num];
        if (ms && ms.handlers[h]) { any = true; const inst = new Instance(ms, 'member'); if (run(inst, h, [inst])) handled = true; }
      }
    }
    if (!handled) {
      if (P.frameInst && P.frameInst.sc.handlers[h]) { if (run(P.frameInst, h, [P.frameInst])) return true; }
      if (P.movieInsts.some(mi => mi.sc.handlers[h])) return runMovie(h, []);
      return false;
    }
    return true;
  }
  function rollCheck() {
    if (!P.running) return;
    const s = topSpriteAt(P.mouseX, P.mouseY);
    const n = s ? s.n : 0;
    if (n !== P.rollTop) {
      const old = P.sprites[P.rollTop];
      P.rollTop = n;
      if (old && old.active) for (const b of old.beh.slice()) run(b, 'mouseleave', [b]);
      if (s) for (const b of s.beh.slice()) run(b, 'mouseenter', [b]);
    } else if (s) for (const b of s.beh.slice()) run(b, 'mousewithin', [b]);
  }
  function stagePos(e) {
    const b = RSS[0].display.getBoundingClientRect();
    P.mouseX = Math.floor((e.clientX - b.left) * SW / b.width);
    P.mouseY = Math.floor((e.clientY - b.top) * SH / b.height);
  }
  // codes de touche Macintosh, utilisés par Director (Échap = 53)
  const MACKEY = { KeyA: 0, KeyS: 1, KeyD: 2, KeyF: 3, KeyH: 4, KeyG: 5, KeyZ: 6, KeyX: 7, KeyC: 8, KeyV: 9, KeyB: 11,
    KeyQ: 12, KeyW: 13, KeyE: 14, KeyR: 15, KeyY: 16, KeyT: 17, Digit1: 18, Digit2: 19, Digit3: 20, Digit4: 21,
    Digit6: 22, Digit5: 23, Equal: 24, Digit9: 25, Digit7: 26, Minus: 27, Digit8: 28, Digit0: 29, BracketRight: 30,
    KeyO: 31, KeyU: 32, BracketLeft: 33, KeyI: 34, KeyP: 35, Enter: 36, KeyL: 37, KeyJ: 38, Quote: 39, KeyK: 40,
    Semicolon: 41, Backslash: 42, Comma: 43, Slash: 44, KeyN: 45, KeyM: 46, Period: 47, Tab: 48, Space: 49,
    Backquote: 50, Backspace: 51, Escape: 53, ArrowLeft: 123, ArrowRight: 124, ArrowDown: 125, ArrowUp: 126,
    Delete: 117, Home: 115, End: 119, PageUp: 116, PageDown: 121, NumpadEnter: 76 };
  function bindInput(el) {
    el.addEventListener('mousemove', e => { stagePos(e); rollCheck(); });
    el.addEventListener('mousedown', e => {
      if (!P.running || P.paused || P.waiting) return;
      stagePos(e); P.mouseDown = true;
      const s = topSpriteAt(P.mouseX, P.mouseY);
      P.downSprite = s ? s.n : 0;
      if (s && s.editable) P.focus = s.n;
      spriteMessage(s, 'mousedown');
      e.preventDefault();
    });
    W.addEventListener('mouseup', e => {
      if (!P.running || !P.mouseDown || P.paused || P.waiting) { P.mouseDown = false; return; }
      if (RSS.length) stagePos(e);
      P.mouseDown = false;
      const s = P.sprites[P.downSprite];
      P.lastClick = performance.now();
      if (P.downSprite && s && s.active) {
        if (s.containsRect(P.mouseX, P.mouseY)) spriteMessage(s, 'mouseup');
        else for (const b of s.beh.slice()) run(b, 'mouseupoutside', [b]);
      } else spriteMessage(null, 'mouseup');
      P.downSprite = 0;
    });
    // tactile
    el.addEventListener('touchstart', e => {
      const t = e.changedTouches[0]; stagePos(t); rollCheck();
      el.dispatchEvent(new MouseEvent('mousedown', { clientX: t.clientX, clientY: t.clientY }));
      e.preventDefault();
    }, { passive: false });
    el.addEventListener('touchmove', e => { const t = e.changedTouches[0]; stagePos(t); rollCheck(); e.preventDefault(); }, { passive: false });
    el.addEventListener('touchend', e => {
      const t = e.changedTouches[0];
      W.dispatchEvent(new MouseEvent('mouseup', { clientX: t.clientX, clientY: t.clientY }));
      e.preventDefault();
    }, { passive: false });
    // touches du navigateur (F1-F12 : plein écran F11, rechargement F5…) : jamais interceptées
    const browserKey = e => /^F\d{1,2}$/.test(e.key);
    W.addEventListener('keydown', e => {
      if (!P.running || P.paused || P.waiting) return;
      if (e.ctrlKey || e.metaKey || e.altKey || browserKey(e)) return;
      if (e.target && /^(INPUT|TEXTAREA|BUTTON)$/.test(e.target.tagName)) return;
      P.keyCode = MACKEY[e.code] !== undefined ? MACKEY[e.code] : 0;
      P.key = e.key.length === 1 ? e.key : (e.key === 'Enter' ? '\r' : e.key === 'Escape' ? '\x1b' : e.key === 'Tab' ? '\t' : e.key === 'Backspace' ? '\b' : '');
      e.preventDefault();
      // champ éditable ayant le focus : ses comportements d'abord, puis le cadre, puis l'animation
      const fs = focusSprite();
      let handled = false;
      if (fs) handled = spriteMessage(fs, 'keydown');
      else handled = spriteMessage(null, 'keydown');
      if (handled) return;
      if (fs) { typeInto(fs, e.key); return; }
      if (e.code === 'Escape' && !P.exitLock && LOOP.escapeQuits) quit();
    });
    W.addEventListener('keyup', e => {
      if (!P.running || P.paused || P.waiting) return;
      if (e.ctrlKey || e.metaKey || e.altKey || browserKey(e)) return;
      if (e.target && /^(INPUT|TEXTAREA|BUTTON)$/.test(e.target.tagName)) return;
      P.keyCode = MACKEY[e.code] !== undefined ? MACKEY[e.code] : 0;
      P.key = e.key.length === 1 ? e.key : (e.key === 'Enter' ? '\r' : e.key === 'Escape' ? '\x1b' : e.key === 'Tab' ? '\t' : e.key === 'Backspace' ? '\b' : '');
      e.preventDefault();
      const fs = focusSprite();
      spriteMessage(fs || null, 'keyup');
    });
    W.addEventListener('resize', () => { if (RS) render(); });
  }

  function focusSprite() {
    let s = P.sprites[P.focus];
    if (s && s.active && s.editable && s.member && s.member.type === 'text') return s;
    s = null;
    for (let n = 1; n < P.sprites.length; n++) { const t = P.sprites[n]; if (t.active && t.editable && t.member && t.member.type === 'text') { s = t; break; } }
    P.focus = s ? s.n : 0;
    return s;
  }
  function typeInto(s, key) {
    const m = s.member;
    if (key === 'Backspace') { if (m.text.length) m.replaceRange(m.text.length - 1, m.text.length, ''); }
    else if (key === 'Enter') m.replaceRange(m.text.length, m.text.length, '\r');
    else if (key.length === 1) m.replaceRange(m.text.length, m.text.length, key);
    render();
  }

  function quit() {
    P.running = false; P.ended = true; // l'écran de fin n'est plus redessiné (même au redimensionnement)
    LOOP.audio.stopAll();
    if (P.onQuit) P.onQuit();
  }

  // ------------------------------------------------------------ propriétés de sprite
  function spriteGet(s, p) {
    switch (p) {
      case 'member': return s.active && s.ref ? s.ref : EMPTY_REF;
      case 'membernum': case 'castnum': return s.ref ? s.ref.num : 0;
      case 'castlibnum': return s.ref && s.ref.cast ? s.ref.cast.index : 0;
      case 'loc': return new LPoint(s.x, s.y);
      case 'loch': return s.x;
      case 'locv': return s.y;
      case 'width': return Math.round(s.width);
      case 'height': return Math.round(s.height);
      case 'rect': { const r = s.rect(); return new LRect(r[0], r[1], r[2], r[3]); }
      case 'left': return s.rect()[0];
      case 'top': return s.rect()[1];
      case 'right': return s.rect()[2];
      case 'bottom': return s.rect()[3];
      case 'ink': return s.ink;
      case 'blend': return s.blend;
      case 'trails': return s.trails;
      case 'rotation': return F(num(s.rot));
      case 'skew': return F(num(s.skew));
      case 'fliph': return s.flipH;
      case 'flipv': return s.flipV;
      case 'locz': return s.locZ ?? s.n;
      case 'color': case 'forecolor': return s.fore ? new LColor(...s.fore) : new LColor(0, 0, 0);
      case 'bgcolor': case 'backcolor': return s.back ? new LColor(...s.back) : new LColor(255, 255, 255);
      case 'visible': return s.visible;
      case 'spritenum': return s.n;
      case 'scriptinstancelist': return new LList(s.beh.slice());
      case 'type': return s.active ? 16 : 0;
      case 'puppet': return s.puppetCh ? 1 : 0;
      case 'editable': return s.editable ? 1 : 0;
      case 'stretch': return s.stretch ? 1 : 0;
      case 'name': return '';
      // relevé sur l'enregistrement de l'œuvre (micromx) : sprite(n).sound renvoie le canal sonore n
      case 'sound': return LOOP.audio.channel(s.n);
      case 'movierate': return F(s.movieRate === undefined ? 1 : s.movieRate);
    }
    // propriété d'un comportement attaché au sprite (sprite(n).maPropriete)
    for (const b of s.beh) if (p in b.p) return b.p[p];
    warn('propriété de sprite inconnue ' + p);
    return VOID;
  }
  function spriteSet(s, p, v) {
    const pup = k => { s.puppet[k] = 1; };
    switch (p) {
      case 'membernum': case 'castnum': {
        const lib = s.ref && s.ref.cast ? s.ref.cast.index : 1;
        const r = memberRef(intOf(v), lib); if (r) { s.ref = r; pup('member'); if (!s.active && s.puppetCh) s.active = true; }
        return;
      }
      case 'member': {
        let r = v instanceof MemberRef ? v : memberRef(v, VOID);
        if (!r) return;
        s.ref = r; pup('member');
        if (!s.active && s.puppetCh) s.active = true;
        return;
      }
      case 'loc': { if (v instanceof LPoint) { s.x = intOf(v.x); s.y = intOf(v.y); pup('x'); pup('y'); } return; }
      case 'loch': s.x = intOf(v); pup('x'); return;
      case 'locv': s.y = intOf(v); pup('y'); return;
      case 'width': {
        const m = s.member;
        if (m && m.type === 'text') { m.setProp('width', v); return; }
        if (!s.stretch) { s.h = Math.round(s.height); }
        // largeur négative (jungle_filtre : rateShift × 20) : Director dessine la forme quand même
        s.w = Math.abs(intOf(v)); s.stretch = true; pup('w'); pup('h'); return;
      }
      case 'height': {
        const m = s.member;
        if (m && m.type === 'text') return;
        if (!s.stretch) { s.w = Math.round(s.width); }
        s.h = Math.abs(intOf(v)); s.stretch = true; pup('w'); pup('h'); return;
      }
      case 'rect': if (v instanceof LRect) {
        const [rx, ry] = [s.member ? s.member.regX : 0, s.member ? s.member.regY : 0];
        s.w = intOf(arith(v.r, v.l, '-')); s.h = intOf(arith(v.b, v.t, '-')); s.stretch = true;
        const [sx, sy] = s.scale();
        s.x = intOf(v.l) + Math.round(rx * sx); s.y = intOf(v.t) + Math.round(ry * sy);
        pup('x'); pup('y'); pup('w'); pup('h');
      } return;
      case 'ink': s.ink = intOf(v); pup('ink'); return;
      case 'blend': s.blend = Math.max(0, Math.min(100, intOf(v))); pup('blend'); return;
      case 'trails': s.trails = truth(v) ? 1 : 0; pup('trails'); return;
      case 'rotation': s.rot = num(v); pup('rot'); return;
      case 'skew': s.skew = num(v); pup('skew'); return;
      case 'fliph': s.flipH = truth(v) ? 1 : 0; return;
      case 'flipv': s.flipV = truth(v) ? 1 : 0; return;
      case 'locz': s.locZ = intOf(v); return;
      case 'color': case 'forecolor': s.fore = toRGB(v); pup('fore'); return;
      case 'bgcolor': case 'backcolor': s.back = toRGB(v); return;
      case 'visible': s.visible = truth(v) ? 1 : 0; return;
      case 'puppet':
        if (truth(v)) {
          s.puppetCh = true;
          if (!s.active) { s.active = true; s.span = -1; s.beh = []; s.stretch = false; s.ref = null; }
        } else s.puppetCh = false;
        return;
      case 'editable': s.editable = truth(v); if (s.editable && !P.focus) P.focus = s.n; return;
      case 'moveablesprite': case 'stretch': return;
      case 'movierate': s.movieRate = num(v); if (LOOP.qt) LOOP.qt.rate(s, num(v)); return;
      case 'movietime': if (LOOP.qt) LOOP.qt.time(s, num(v)); return;
    }
    for (const b of s.beh) if (p in b.p) { b.p[p] = v; return; }
    warn('affectation de sprite ignorée ' + p);
  }

  // ------------------------------------------------------------ API pour les scripts (objet L)
  // ---- réseau : getNetText, preloadNetThing... (les adresses sont relatives à la page)
  const NET = new Map(); let netN = 0, netDernier = 0;
  function netOp(url, texte) {
    const id = ++netN; netDernier = id;
    const op = { done: false, err: 'OK', text: '' };
    NET.set(id, op);
    if (texte) fetch(String(url)).then(r => { if (!r.ok) throw new Error(r.status); return r.text(); })
      .then(t => { op.text = t.replace(/\r?\n/g, '\r'); op.done = true; })
      .catch(() => { op.err = 'erreur'; op.done = true; });
    else op.done = true;
    return id;
  }
  const netDe = a => NET.get(a.length && a[0] !== VOID ? intOf(a[0]) : netDernier) || { done: true, err: 'OK', text: '' };

  const BUILTIN = {
    getnettext(a) { return netOp(str(a[0]), true); },
    getstreamstatus(a) {
      return new PList([S('URL'), S('state'), S('bytesSoFar'), S('bytesTotal'), S('error')], [str(a[0]), 'Complete', 0, 0, 'OK']);
    },
    externalparamcount() { return 0; },
    externalparamvalue() { return VOID; },
    externalparamname() { return VOID; },
    gotonetmovie(a) { const n = str(a[0]).replace(/^.*[\/\\]/, '').replace(/\.\w+$/, ''); go(1, n); return VOID; },
    // préférences (setPref / getPref) : gardées dans le navigateur
    setpref(a) { try { W.localStorage.setItem('pref:' + str(a[0]), str(a[1])); } catch (e) { } return VOID; },
    getpref(a) { try { const v = W.localStorage.getItem('pref:' + str(a[0])); return v === null ? VOID : v; } catch (e) { return VOID; } },
    preloadnetthing(a) { return netOp(str(a[0]), false); },
    netdone(a) { return netDe(a).done ? 1 : 0; },
    neterror(a) { return netDe(a).err; },
    nettextresult(a) { return netDe(a).text; },
    netabort() { return VOID; },
    // chargement : tout est déjà en mémoire
    preload() { return VOID; }, preloadmember() { return VOID; }, unload() { return VOID; }, unloadmember() { return VOID; },
    frameready() { return 1; }, mediaready() { return 1; },
    // « delay n » : la tête de lecture reste n ticks (1/60 s) sur l'image
    delay(a) { P.delayUntil = performance.now() + intOf(a[0]) * 1000 / 60; return VOID; },
    // marker(n) : n° de l'image du n-ième repère après (n > 0) ou avant (n < 0) l'image courante
    marker(a) {
      const fs = [...new Set(Object.values(P.movie.labels))].sort((x, y) => x - y), n = intOf(a[0]);
      const avant = fs.filter(f => f <= P.frame), apres = fs.filter(f => f > P.frame);
      if (n === 0) return avant.length ? avant[avant.length - 1] : 0;
      if (n > 0) return apres[n - 1] || (fs.length ? fs[fs.length - 1] : 0);
      return avant[avant.length - 1 + n] || (fs.length ? fs[0] : 0);
    },
    timeout(a) {
      const n = LOOP.str(a[0]);
      return TIMEOUTS.get(n) || new Timeout(n);
    },
    random(a) {
      if (a.length >= 2) { const lo = intOf(a[0]), hi = intOf(a[1]); return lo + Math.floor(Math.random() * (hi - lo + 1)); }
      const n = intOf(a[0]); return n >= 1 ? 1 + Math.floor(Math.random() * n) : 1;
    },
    sprite(a) { const v = a[0]; if (v instanceof SpriteRef) return v; return new SpriteRef(intOf(v)); },
    sound(a) { return LOOP.audio.channel(a[0]); },
    rgb(a) {
      if (typeof a[0] === 'string') { const h = a[0].replace('#', ''); return new LColor(parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)); }
      const c = x => Math.max(0, Math.min(255, intOf(x)));
      return new LColor(c(a[0]), c(a[1]), c(a[2]));
    },
    point(a) { return new LPoint(a[0] === VOID ? 0 : a[0], a[1] === VOID ? 0 : a[1]); },
    rect(a) {
      if (a.length === 2 && a[0] instanceof LPoint) return new LRect(a[0].x, a[0].y, a[1].x, a[1].y);
      return new LRect(a[0], a[1], a[2], a[3]);
    },
    member(a) { return memberRef(a[0], a[1]) || VOID; },
    castlib(a) { return castLib(a[0]) || VOID; },
    count(a) { return count(a[0]); },
    cursor(a) { setCursor(intOf(a[0])); return VOID; },
    go(a) { go(a[0], a[1]); return VOID; },
    updatestage() { updateStage(); return VOID; },
    add(a) { LOOP.listAdd(a[0], a[1]); return VOID; },
    addat(a) { LOOP.listAddAt(a[0], a[1], a[2]); return VOID; },
    append(a) { if (a[0] instanceof LList) a[0].items.push(a[1]); else if (a[0] instanceof PrintJob) a[0].xcall('append', a.slice(1)); return VOID; },
    deleteat(a) { listMethod(a[0], 'deleteat', [a[1]]); return VOID; },
    deleteone(a) { listMethod(a[0], 'deleteone', [a[1]]); return VOID; },
    getat(a) { return listGetAt(a[0], a[1]); },
    setat(a) { listSetAt(a[0], a[1], a[2]); return VOID; },
    getprop(a) { return listMethod(a[0], 'getprop', [a[1]]); },
    getaprop(a) { return listMethod(a[0], 'getaprop', [a[1]]); },
    setaprop(a) { listMethod(a[0], 'setaprop', [a[1], a[2]]); return VOID; },
    sort(a) { listMethod(a[0], 'sort', []); return VOID; },
    getlast(a) { return listMethod(a[0], 'getlast', []); },
    getpos(a) { return listMethod(a[0], 'getpos', [a[1]]); },
    max(a) { if (a.length === 1 && (a[0] instanceof LList)) return listMethod(a[0], 'max', []); return a.reduce((m, x) => cmp(x, m) > 0 ? x : m); },
    min(a) { if (a.length === 1 && (a[0] instanceof LList)) return listMethod(a[0], 'min', []); return a.reduce((m, x) => cmp(x, m) < 0 ? x : m); },
    pi() { return F(Math.PI); },
    cos(a) { return F(Math.cos(num(a[0]))); },
    sin(a) { return F(Math.sin(num(a[0]))); },
    tan(a) { return F(Math.tan(num(a[0]))); },
    atan(a) { return F(a.length > 1 ? Math.atan2(num(a[0]), num(a[1])) : Math.atan(num(a[0]))); },
    sqrt(a) { return F(Math.sqrt(num(a[0]))); },
    power(a) { return F(Math.pow(num(a[0]), num(a[1]))); },
    abs(a) { return isFloat(a[0]) ? F(Math.abs(a[0].v)) : Math.abs(num(a[0])); },
    float(a) { const v = typeof a[0] === 'string' ? LOOP.toNumber(a[0]) : a[0]; return F(num(v)); },
    integer(a) { return intOf(typeof a[0] === 'string' ? LOOP.toNumber(a[0]) : a[0]); },
    string(a) { return str(a[0]); },
    symbol(a) { return a[0] instanceof Sym ? a[0] : S(str(a[0])); },
    value(a) { return typeof a[0] === 'string' ? parseLiteral(a[0]) : a[0]; },
    voidp(a) { return a[0] === VOID ? 1 : 0; },
    listp(a) { return a[0] instanceof LList || a[0] instanceof PList ? 1 : 0; },
    stringp(a) { return typeof a[0] === 'string' ? 1 : 0; },
    integerp(a) { return typeof a[0] === 'number' ? 1 : 0; },
    floatp(a) { return a[0] instanceof LFloat ? 1 : 0; },
    symbolp(a) { return a[0] instanceof Sym ? 1 : 0; },
    objectp(a) { return a[0] && typeof a[0] === 'object' && !(a[0] instanceof Sym) ? 1 : 0; },
    list(a) { return new LList(a.slice()); },
    duplicate(a) { return dup(a[0]); },
    nothing() { return VOID; },
    puppettempo(a) { P.tempo = Math.max(1, intOf(a[0])); return VOID; },
    puppetsound(a) {
      if (a.length >= 2) LOOP.audio.puppetSound(a[0], a[1]);
      else LOOP.audio.puppetSound(1, a[0]);
      return VOID;
    },
    soundbusy(a) { return LOOP.audio.channel(a[0]).busy() ? 1 : 0; },
    stop(a) { if (a[0] instanceof LOOP.audio.Channel) a[0].call('stop', []); return VOID; },
    intersects(a) {
      const s1 = spriteOf(a[0]), s2 = spriteOf(a[1]);
      if (!s1 || !s2 || !s1.active || !s2.active) return 0;
      const r1 = s1.rect(), r2 = s2.rect();
      return (r1[0] < r2[2] && r2[0] < r1[2] && r1[1] < r2[3] && r2[1] < r1[3]) ? 1 : 0;
    },
    inside(a) { const p = a[0], r = a[1]; return (num(p.x) >= num(r.l) && num(p.x) < num(r.r) && num(p.y) >= num(r.t) && num(p.y) < num(r.b)) ? 1 : 0; },
    rollover(a) {
      if (!a.length) { const s = topAnySpriteAt(P.mouseX, P.mouseY); return s ? s.n : 0; }
      const s = spriteOf(a[0]); return s && s.contains(P.mouseX, P.mouseY) ? 1 : 0;
    },
    // sendSprite : si le sprite (ou le canal 0) n'a pas de gestionnaire, le message passe au script
    // d'acteur, au script d'image puis aux scripts d'animation (biol : sendSprite(0, #faireActionPrincipale)).
    sendsprite(a) {
      const s = spriteOf(a[0]);
      const h = a[1] instanceof Sym ? a[1].key : str(a[1]).toLowerCase();
      const rest = a.slice(2);
      let r = VOID, any = false;
      const call = (inst, fn) => { any = true; try { r = fn(inst, [inst].concat(rest)); } catch (e) { console.error(e); } };
      if (s && s.active) {
        for (const b of s.beh.slice()) { const fn = b.sc.handlers[h]; if (fn) call(b, fn); }
        if (any) return r;
        const m = s.member;
        const ms = m && m.cast && P.movie.scripts['m' + m.cast.index + ':' + m.num];
        if (ms && ms.handlers[h]) { const inst = new Instance(ms, 'member'); call(inst, ms.handlers[h]); return r; }
      }
      if (P.frameInst && P.frameInst.sc.handlers[h]) { call(P.frameInst, P.frameInst.sc.handlers[h]); return r; }
      const mi = P.movieInsts.find(x => x.sc.handlers[h]);
      if (mi) call(mi, mi.sc.handlers[h]);
      return r;
    },
    sendallsprites(a) {
      const h = a[0] instanceof Sym ? a[0].key : str(a[0]).toLowerCase();
      for (let n = 1; n < P.sprites.length; n++) {
        const s = P.sprites[n]; if (!s.active) continue;
        for (const b of s.beh.slice()) { const fn = b.sc.handlers[h]; if (fn) { try { fn(b, [b].concat(a.slice(1))); } catch (e) { console.error(e); } } }
      }
      return VOID;
    },
    starttimer() { P.timer0 = performance.now(); return VOID; },
    clearglobals() { for (const k of Object.keys(P.G)) delete P.G[k]; return VOID; },
    quit() { quit(); return VOID; },
    halt() { quit(); return VOID; },
    new(a) {
      if (a[0] instanceof XtraRef) return new PrintJob();
      if (a[0] instanceof ScriptRef) return newScriptInstance(a[0], a.slice(1));
      // new(#bitmap, castLib(n)) : premier emplacement libre de la distribution
      if (a[0] instanceof Sym && a[1] instanceof CastLib) a[1] = new MemberRef(a[1], a[1].firstFree());
      if (a[0] instanceof Sym && a[1] instanceof MemberRef) {
        const t = a[0].key, r = a[1];
        const kind = t === 'vectorshape' ? 'vector' : t === 'text' ? 'text' : t === 'bitmap' ? 'bitmap' : t;
        const d = kind === 'vector' ? { type: 'vector', name: '', vertexList: [], strokeWidth: 1, strokeColor: [0, 0, 0], fillMode: 'solid', closed: 0 } : { type: kind, name: '' };
        r.cast.members.set(r.num, LOOP.makeMember(r.cast, r.num, d));
        return r;
      }
      warn('new() non géré'); return VOID;
    },
    beep() { return VOID; },
    // objets image
    image(a) { return new LOOP.LImage(intOf(a[0]), intOf(a[1]), intOf(a[2]) || 32); },
    script(a) {
      const v = a[0];
      if (v instanceof ScriptRef) return v;
      const r = v instanceof MemberRef ? v : memberRef(v, a[1]);
      const sc = r && r.cast && P.movie.scripts[r.cast.index + ':' + r.num];
      if (!sc) { warn('script inconnu ' + str(v)); return VOID; }
      return new ScriptRef(sc, (r.m && r.m.name) || str(v));
    },
    // call(#gestionnaire, liste d'objets ou objet, arguments…)
    call(a) {
      const h = a[0] instanceof Sym ? a[0].key : str(a[0]).toLowerCase();
      const tgt = a[1], rest = a.slice(2);
      const list = tgt instanceof LList ? tgt.items.slice() : [tgt];
      let r = VOID;
      for (const o of list) {
        if (o instanceof Instance) { const fn = o.sc.handlers[h]; if (fn) r = fn(o, [o].concat(rest)); }
        else if (o instanceof SpriteRef) { const sp0 = P.sprites[o.n]; if (sp0) for (const b of sp0.beh) { const fn = b.sc.handlers[h]; if (fn) r = fn(b, [b].concat(rest)); } }
      }
      return r;
    },
    xtra(a) { return new XtraRef(a[0]); },
    register() { return VOID; },
    gotonetpage(a) { if (LOOP.ui && LOOP.ui.openUrl) LOOP.ui.openUrl(str(a[0])); else W.open(str(a[0]), '_blank'); return VOID; },
    pass() { P.passFlag = true; return VOID; },
    void() { return VOID; },
    alert(a) {
      const msg = str(a[0]);
      P.paused = true;
      const done = () => { P.paused = false; last = 0; };
      if (LOOP.ui && LOOP.ui.alert) P.alertWait = LOOP.ui.alert(msg).then(done); else { W.alert(msg); done(); }
      return VOID;
    },
    play(a) { // play frame / play movie … puis « play done » pour revenir
      if (!a.length || a[0] === VOID) {
        const r = P.playStack.pop();
        if (r) go(r.frame, r.movie); else quit();
        return VOID;
      }
      if (a[0] instanceof MemberRef) return VOID;
      P.playStack.push({ movie: P.movie.data.name, frame: P.frame });
      go(a[0], a[1]);
      return VOID;
    },
    puppetsprite(a) { const s = spriteOf(a[0]); if (s) spriteSet(s, 'puppet', a[1]); return VOID; },
    dontpassevent() { return VOID; },
    // « put » écrit dans la fenêtre Message de Director. Certains films l'appellent des milliers
    // de fois par seconde (boucle d'attente) : on n'en montre que les 100 premiers, et seulement
    // si la page le demande (LOOP.afficherPut = true).
    put(a) { if (LOOP.afficherPut && (LOOP._nPut = (LOOP._nPut || 0) + 1) <= 100) console.log('[put]', a.map(repr).join(' ')); return VOID; },
    field(a) { const r = memberRef(a[0], a[1]); return r && r.m ? r.m.getProp('text') : ''; },
    chars(a) { return str(a[0]).slice(intOf(a[1]) - 1, intOf(a[2])); },
    length(a) { return str(a[0]).length; },
    offset(a) {
      if (a[0] instanceof LRect) return rectMethod(a[0], 'offset', a.slice(1));
      return str(a[1]).toLowerCase().indexOf(str(a[0]).toLowerCase()) + 1;
    },
    inflate(a) { return rectMethod(a[0], 'inflate', a.slice(1)); },
    intersect(a) { return rectMethod(a[0], 'intersect', a.slice(1)); },
    union(a) { return rectMethod(a[0], 'union', a.slice(1)); },
  };
  function newScriptInstance(ref, args) {
    const inst = new Instance(ref.sc, ref.key);
    const fn = ref.sc.handlers['new'];
    if (fn) { const r = fn(inst, [inst].concat(args)); return r === VOID ? inst : r; }
    return inst;
  }
  // méthodes des rectangles (offset, inflate, intersect, union)
  function rectMethod(r, name, a) {
    if (!(r instanceof LRect)) return LOOP.NOT_HANDLED;
    switch (name) {
      case 'offset': return new LRect(arith(r.l, a[0], '+'), arith(r.t, a[1], '+'), arith(r.r, a[0], '+'), arith(r.b, a[1], '+'));
      case 'inflate': return new LRect(arith(r.l, a[0], '-'), arith(r.t, a[1], '-'), arith(r.r, a[0], '+'), arith(r.b, a[1], '+'));
      case 'intersect': { const o = a[0]; const l = Math.max(num(r.l), num(o.l)), t = Math.max(num(r.t), num(o.t)), rr = Math.min(num(r.r), num(o.r)), b = Math.min(num(r.b), num(o.b)); return rr > l && b > t ? new LRect(l, t, rr, b) : new LRect(0, 0, 0, 0); }
      case 'union': { const o = a[0]; return new LRect(Math.min(num(r.l), num(o.l)), Math.min(num(r.t), num(o.t)), Math.max(num(r.r), num(o.r)), Math.max(num(r.b), num(o.b))); }
    }
    return LOOP.NOT_HANDLED;
  }
  function spriteOf(v) {
    if (v instanceof SpriteRef) return P.sprites[v.n] || null;
    if (isNum(v)) return P.sprites[intOf(v)] || null;
    return null;
  }

  function theGet(name) {
    switch (name) {
      case 'frame': return P.frame;
      case 'keycode': return P.keyCode;
      case 'key': return P.key;
      case 'mouseh': return P.mouseX;
      case 'mousev': return P.mouseY;
      case 'mouseloc': return new LPoint(P.mouseX, P.mouseY);
      case 'mousedown': return P.mouseDown ? 1 : 0;
      case 'mouseup': return P.mouseDown ? 0 : 1;
      case 'stage': return STAGE;
      case 'timer': return Math.floor((performance.now() - P.timer0) * 60 / 1000);
      case 'ticks': return Math.floor(performance.now() * 60 / 1000);
      case 'milliseconds': return Math.floor(performance.now());
      case 'exitlock': return P.exitLock;
      case 'soundlevel': return LOOP.audio.getLevel();
      case 'floatprecision': return LOOP.getFloatPrecision();
      case 'number of castmembers': return P.movie.libs[0] ? P.movie.libs[0].count() : 0;
      case 'number of castlibs': return P.movie.libs.length;
      case 'stagecolor': return 255;
      case 'platform': return 'Windows,32';
      case 'moviename': return P.movie.data.name + '.dxr';
      case 'colordepth': return 32;
      case 'frametempo': return P.tempo;
      case 'lastclick': return Math.floor((performance.now() - P.lastClick) * 60 / 1000);
      case 'rollover': return BUILTIN.rollover([]);
      case 'clickon': return P.downSprite;
      case 'actorlist': return P.actorList || (P.actorList = new LList());
      case 'randomseed': return 0;
      case 'mousemember': { const s = topSpriteAt(P.mouseX, P.mouseY); return s && s.ref ? s.ref : VOID; }
      case 'maxinteger': return 2147483647;
      case 'lastchannel': return P.sprites.length - 1;
      case 'keyboardfocussprite': return P.focus || 0;
      case 'selection': return '';
      // réglages de l'époque sans objet dans une page web : valeurs neutres
      case 'centerstage': return 1;
      case 'idleloadmode': case 'idleloadperiod': case 'idlehandlerperiod': return 0;
      case 'number of xtras': return 0;
      case 'runmode': return 'Plugin';
      case 'desktoprectlist': return new LList([new LRect(0, 0, W.screen ? W.screen.width : 1024, W.screen ? W.screen.height : 768)]);
      case 'labellist': return Object.keys(P.movie.labels).sort((a, b) => P.movie.labels[a] - P.movie.labels[b]).map(k => P.movie.labelNames[k] || k).join('\r') + '\r';
      case 'currentspritenum': return P.currentSprite || 0;
      case 'framelabel': { let best = 0, nom = 0; for (const k of Object.keys(P.movie.labels)) { const f = P.movie.labels[k]; if (f <= P.frame && f >= best) { best = f; nom = P.movie.labelNames[k] || k; } } return nom; }
      case 'productversion': return '11.5';
      case 'itemdelimiter': return LOOP.itemDelimiter || ',';
    }
    warn('the ' + name + ' non géré');
    return VOID;
  }
  function theSet(name, v) {
    switch (name) {
      case 'exitlock': P.exitLock = truth(v) ? 1 : 0; return;
      case 'soundlevel': LOOP.audio.setLevel(v); return;
      case 'floatprecision': LOOP.setFloatPrecision(intOf(v)); return;
      case 'stagecolor': stageSetColor(macPalette(intOf(v))); return;
      case 'keyboardfocussprite': P.focus = intOf(v); return;
      case 'randomseed': return;
      case 'keyboardfocussprite': return;
      case 'itemdelimiter': LOOP.itemDelimiter = str(v).charAt(0) || ','; return;
      // sans objet dans une page web : ignorés sans message
      case 'centerstage': case 'colordepth': case 'idleloadmode': case 'idleloadperiod': case 'idlehandlerperiod':
      case 'idleloadtag': case 'updatemovieenabled': case 'traceload': case 'tracescript': case 'fixstagesize':
      case 'switchcolordepth': case 'emulatemultibuttonmouse': case 'cursor': case 'palettemapping':
        return;
    }
    warn('the ' + name + ' = … non géré');
  }

  // palette système Macintosh (8 bits), utilisée par « the stageColor = n »
  function macPalette(i) {
    i = Math.max(0, Math.min(255, i));
    if (i < 215) return new LColor((5 - Math.floor(i / 36)) * 51, (5 - Math.floor(i / 6) % 6) * 51, (5 - i % 6) * 51);
    if (i === 255) return new LColor(0, 0, 0);
    const ramp = [238, 221, 187, 170, 136, 119, 85, 68, 34, 17];
    const k = i - 215, v = ramp[k % 10];
    if (k < 10) return new LColor(v, 0, 0);
    if (k < 20) return new LColor(0, v, 0);
    if (k < 30) return new LColor(0, 0, v);
    return new LColor(v, v, v);
  }
  function stageSetColor(v) {
    // fixer la couleur de scène, même inchangée, redessine toute la scène et efface les traînées
    // (essayeur_semantiq : une seule lettre filante à la fois dans l'enregistrement)
    P.stageColor = toRGB(v);
    clearTrails();
  }

  function gp(o, p) {
    if (o instanceof SpriteRef) return spriteGet(P.sprites[o.n] || new Sprite(o.n), p);
    if (o instanceof MemberRef) {
      const m = o.m;
      if (!m) { // emplacement vide de la distribution
        if (p === 'name' || p === 'text') return '';
        if (p === 'type') return S('empty');
        if (p === 'width' || p === 'height' || p === 'number') return 0;
        return VOID;
      }
      return m.getProp(p);
    }
    if (o instanceof LOOP.Member) return o.getProp(p);
    if (o instanceof LOOP.ChunkRef) return o.getProp(p);
    if (o instanceof LPoint) {
      if (p === 'loch' || p === 'x') return o.x; if (p === 'locv' || p === 'y') return o.y;
      if (p === 'count') return 2;
    }
    if (o instanceof LRect) {
      switch (p) {
        case 'width': return arith(o.r, o.l, '-'); case 'height': return arith(o.b, o.t, '-');
        case 'left': return o.l; case 'top': return o.t; case 'right': return o.r; case 'bottom': return o.b;
      }
    }
    if (o instanceof LColor) { if (p === 'red') return o.r; if (p === 'green') return o.g; if (p === 'blue') return o.b; }
    if (o instanceof Instance) {
      if (p in o.p) return o.p[p]; if (p === 'spritenum') return 0;
      if (p === 'string') return '<offspring "' + (o.key || '') + '">';
      warn('propriété d\'instance absente ' + p); return VOID;
    }
    if (o instanceof Timeout) {
      if (p === 'name') return o.name; if (p === 'period') return o.period; if (p === 'target') return o.target;
      if (p === 'timeouthandler') return S(o.handler || ''); if (p === 'persistent') return 0;
    }
    if (o instanceof LOOP.LImage) return o.getProp(p);
    if (o instanceof TopObj) {
      if (o.name === '_mouse') {
        switch (p) {
          case 'mouseh': return P.mouseX; case 'mousev': return P.mouseY;
          case 'mouseloc': return new LPoint(P.mouseX, P.mouseY);
          case 'mousedown': return P.mouseDown ? 1 : 0; case 'mouseup': return P.mouseDown ? 0 : 1;
          case 'clickloc': return new LPoint(P.mouseX, P.mouseY);
          case 'mousemember': return theGet('mousemember');
        }
      }
      if (o.name === '_key') { if (p === 'key') return P.key; if (p === 'keycode') return P.keyCode; }
      if (o.name === '_movie') return theGet(p);
      if (o.name === '_system' && p === 'milliseconds') return theGet('milliseconds');
      warn('propriété ' + o.name + '.' + p); return VOID;
    }
    if (o === STAGE) {
      if (p === 'image') return STAGE_IMG || (STAGE_IMG = new LOOP.StageImage(P));
      if (p === 'bgcolor' || p === 'color') return new LColor(...P.stageColor);
      if (p === 'rect' || p === 'sourcerect') return new LRect(STAGE_ORIGIN[0], STAGE_ORIGIN[1], STAGE_ORIGIN[0] + SW, STAGE_ORIGIN[1] + SH);
      if (p === 'drawrect') return new LRect(0, 0, SW, SH);
    }
    if (o instanceof LOOP.audio.Channel) return o.getProp(p);
    if (typeof o === 'string') {
      if (p === 'length') return o.length;
      if (p === 'marker') { const f = P.movie.labels[o.toLowerCase()]; return f === undefined ? 0 : f; }  // "repère".marker
    }
    if (o instanceof LList) { if (p === 'count') return o.items.length; }
    if (o instanceof PList) { if (p === 'count') return o.keys.length; const i = o.find(S(p)); if (i >= 0) return o.vals[i]; }
    if (o instanceof CastLib) { if (p === 'name') return o.name; if (p === 'number') return o.index; }
    warn('propriété ' + p + ' sur ' + repr(o));
    return VOID;
  }
  function sp(o, p, v) {
    if (o instanceof SpriteRef) { const s = P.sprites[o.n]; if (s) spriteSet(s, p, v); return; }
    if (o instanceof MemberRef) { const m = o.m; if (m) m.setProp(p, v); else warn('acteur vide'); return; }
    if (o instanceof LPoint) { if (p === 'loch') o.x = v; else if (p === 'locv') o.y = v; return; }
    if (o instanceof LRect) { const f = { left: 'l', top: 't', right: 'r', bottom: 'b' }[p]; if (f) o[f] = v; return; }
    if (o instanceof Instance) { o.p[p] = v; return; }
    if (o === STAGE) { if (p === 'bgcolor' || p === 'color') stageSetColor(v); return; }
    if (o instanceof LOOP.LImage) { o.setProp(p, v); return; }
    if (o instanceof TopObj) { if (o.name === '_movie') { try { theSet(p, v); } catch (e) { } } return; }
    if (o instanceof LOOP.audio.Channel) { o.setProp(p, v); return; }
    if (o instanceof LOOP.ChunkRef) { o.setProp(p, v); return; }
    if (o instanceof PList) { listSetAt(o, S(p), v); return; }
    warn('affectation ' + p + ' sur ' + repr(o));
  }

  function mcall(o, name, args, ctx) {
    // _movie.getNetText(...), _player.getPref(...) : les fonctions globales, écrites en méthode
    if (o instanceof TopObj && BUILTIN[name]) return BUILTIN[name](args, ctx);
    if (o instanceof Timeout) {
      if (name === 'new') {
        // deux écritures : timeout("nom").new(période, #gestionnaire, cible)
        //             et timeout().new("nom", période, #gestionnaire, cible)
        if (typeof args[0] === 'string' && args.length >= 3) { o = TIMEOUTS.get(args[0]) || new Timeout(args[0]); args = args.slice(1); }
        o.period = intOf(args[0]); o.handler = args[1] instanceof Sym ? args[1].key : String(args[1]).toLowerCase();
        o.target = args.length > 2 ? args[2] : VOID; o.alive = true; o.next = performance.now() + o.period;
        TIMEOUTS.set(o.name, o); return o;
      }
      if (name === 'forget') { o.alive = false; TIMEOUTS.delete(o.name); return VOID; }
      warn('méthode de timeout ' + name); return VOID;
    }
    if (o instanceof LOOP.LImage) return o.call(name, args);
    if (o instanceof LRect) { const r = rectMethod(o, name, args); if (r !== LOOP.NOT_HANDLED) return r; }
    if (o instanceof ScriptRef) {
      if (name === 'new') return newScriptInstance(o, args);
      const fn = o.sc.handlers[name]; if (fn) return fn(o, [o].concat(args));
      warn('gestionnaire absent ' + name); return VOID;
    }
    if (o instanceof CastLib) {
      if (name === 'count') return o.count();
      warn('méthode de distribution ' + name); return VOID;
    }
    if (o instanceof PrintJob) return o.xcall(name, args);
    if (o instanceof MemberRef && name === 'erase') { if (o.cast) { o.cast.members.delete(o.num); } return VOID; }
    if (o instanceof LList || o instanceof PList || o instanceof LPoint || o instanceof LRect) {
      const r = listMethod(o, name, args);
      if (r !== LOOP.NOT_HANDLED) return r;
    }
    if (o instanceof Instance) {
      const fn = o.sc.handlers[name];
      if (fn) return fn(o, [o].concat(args));
      warn('gestionnaire absent ' + name + ' dans ' + o.key);
      return VOID;
    }
    if (o instanceof LOOP.audio.Channel) return o.call(name, args);
    if (o instanceof MemberRef) { const m = o.m; return m ? m.call(name, args) : VOID; }
    if (o instanceof SpriteRef) {
      const s = P.sprites[o.n];
      if (name === 'intersects') return BUILTIN.intersects([o, args[0]]);
      if (s) for (const b of s.beh) { const fn = b.sc.handlers[name]; if (fn) return fn(b, [b].concat(args)); }
      warn('méthode de sprite ' + name); return VOID;
    }
    if (typeof o === 'string') {
      if (name === 'getat') return o.charAt(intOf(args[0]) - 1);
      if ((name === 'getprop' || name === 'getpropref') && args[0] instanceof Sym) return LOOP.stringChunk(o, args[0].key, args[1], args[2]);
      if (name === 'count' && args[0] instanceof Sym) { const b = LOOP.chunkBounds(o, args[0].key, 1); return b ? b.n : 0; }
      if (name === 'length') return o.length;
    }
    if (o instanceof LOOP.ChunkRef) return o.call(name, args);
    warn('appel ' + name + ' sur ' + repr(o));
    return VOID;
  }

  function call(name, args, ctx) {
    const b = BUILTIN[name];
    if (b) return b(args, ctx);
    // gestionnaires des scripts d'animation
    for (const mi of P.movieInsts) { const fn = mi.sc.handlers[name]; if (fn) return fn(ctx || mi, args); }
    const o = args[0];
    if (o instanceof Instance && o.sc.handlers[name]) return o.sc.handlers[name](o, args);
    if (o instanceof LOOP.audio.Channel) return o.call(name, args.slice(1));
    if (o instanceof LList || o instanceof PList) { const r = listMethod(o, name, args.slice(1)); if (r !== LOOP.NOT_HANDLED) return r; }
    if (o instanceof MemberRef && o.m) return o.m.call(name, args.slice(1));
    if (o instanceof PrintJob) return o.xcall(name, args.slice(1));
    if (o instanceof LOOP.LImage) return o.call(name, args.slice(1));
    warn('gestionnaire inconnu : ' + name);
    return VOID;
  }

  let guardN = 0, guardT0 = 0;
  const LAPI = {
    VOID, F, S,
    // handler que l'exporteur n'a pas su traduire : signalé à chaque fois qu'on l'appelle
    untranslated: (h, why) => warn('handler non traduit : ' + h + ' (' + why + ') — voir lingo/*.ls'),
    arg: (a, k) => (k < a.length ? a[k] : VOID),
    add: (a, b) => arith(a, b, '+'), sub: (a, b) => arith(a, b, '-'), mul: (a, b) => arith(a, b, '*'),
    div: (a, b) => arith(a, b, '/'), mod: (a, b) => arith(a, b, 'mod'),
    neg: a => (a instanceof LFloat ? F(-a.v) : typeof a === 'number' ? -a : arith(0, a, '-')),
    not: a => (truth(a) ? 0 : 1),
    eq: (a, b) => (eqb(a, b) ? 1 : 0), ne: (a, b) => (eqb(a, b) ? 0 : 1), eqb,
    lt: (a, b) => (cmp(a, b) < 0 ? 1 : 0), le: (a, b) => (cmp(a, b) <= 0 ? 1 : 0),
    gt: (a, b) => (cmp(a, b) > 0 ? 1 : 0), ge: (a, b) => (cmp(a, b) >= 0 ? 1 : 0),
    and: (a, b) => (truth(a) && truth(b) ? 1 : 0), or: (a, b) => (truth(a) || truth(b) ? 1 : 0),
    cat: (a, b) => str(a) + str(b), cat2: (a, b) => str(a) + ' ' + str(b),
    contains: (a, b) => (str(a).toLowerCase().includes(str(b).toLowerCase()) ? 1 : 0),
    starts: (a, b) => (str(a).toLowerCase().startsWith(str(b).toLowerCase()) ? 1 : 0),
    truth, int: intOf, num,
    list: items => new LList(items),
    plist: it => { const k = [], v = []; for (let i = 0; i < it.length; i += 2) { k.push(it[i]); v.push(it[i + 1]); } return new PList(k, v); },
    the: n => theGet(n.toLowerCase()), setThe: (n, v) => theSet(n.toLowerCase(), v),
    gp, sp, mcall, call,
    local: (SC, name, args, ctx) => { const fn = SC.handlers[name]; if (!fn) { warn('local absent ' + name); return VOID; } return fn(ctx, args); },
    sprite: n => BUILTIN.sprite([n]), member: (a, b) => memberRef(a, b), sound: n => LOOP.audio.channel(n),
    numChunks: (t, s) => {
      s = str(s);
      if (t === 'char') return s.length;
      if (t === 'word') return s.split(/\s+/).filter(Boolean).length;
      if (t === 'line') return s.split('\r').length;
      if (t === 'item') return s.split(',').length;
      return 0;
    },
    numCastMembers: c => { const l = castLib(c); return l ? l.count() : 0; },
    chunk: (spec, s) => {
      s = str(s);
      const [ch, wd, it, ln] = spec;
      let r = s;
      const pick = (arr, f, l, sep) => { f = intOf(f); l = l ? intOf(l) : f; return arr.slice(f - 1, l).join(sep); };
      if (ln && ln[0]) r = pick(r.split('\r'), ln[0], ln[1], '\r');
      if (it && it[0]) r = pick(r.split(','), it[0], it[1], ',');
      if (wd && wd[0]) r = pick(r.split(/\s+/).filter(Boolean), wd[0], wd[1], ' ');
      if (ch && ch[0]) { const f = intOf(ch[0]), l = ch[1] ? intOf(ch[1]) : f; r = r.slice(f - 1, l); }
      return r;
    },
    iter: l => (l instanceof LList ? l.items.slice() : l instanceof PList ? l.vals.slice() : []),
    intersects: (a, b) => BUILTIN.intersects([a, b]),
    within: (a, b) => BUILTIN.intersects([a, b]),
    field: x => BUILTIN.field([x]),
    setField: (x, v) => { const r = memberRef(x, VOID); if (r && r.m) r.m.setProp('text', v); },
    top: n => TOPS[String(n).toLowerCase()] || VOID,
    // garde-fou des boucles « repeat » : une boucle d'attente (repeat while the timer < t) est
    // permise, comme dans Director, mais un même enchaînement de scripts ne peut pas tenir la page
    // plus de 10 secondes (le compteur repart à zéro dès que les scripts rendent la main).
    guard: () => {
      if (guardN++ === 0) { guardT0 = performance.now(); queueMicrotask(() => { guardN = 0; }); }
      else if ((guardN & 0xffff) === 0 && performance.now() - guardT0 > 10000) { guardN = 0; throw new Error('boucle infinie interrompue'); }
    },
  };
  LOOP.L = LAPI;

  // ------------------------------------------------------------ démarrage
  P.start = function (cv, first) {
    setupCanvas(cv);
    bindInput(cv);
    P.timer0 = performance.now();
    P.running = true;
    startMovie(first || 'lance_s', 1);
    last = 0; acc = 0;
    if (!raf) raf = requestAnimationFrame(loop);
  };
  P.restart = function (first) {
    LOOP.audio.stopAll();
    resetStageMode();
    for (const s of P.sprites) s.clear();
    P.frameInst = null; P.pendingGo = null; P.playStack = []; P.focus = 0; P.paused = false; P.waiting = false;
    for (const k of Object.keys(P.G)) delete P.G[k];
    for (const k of Object.keys(EXTCASTS)) delete EXTCASTS[k];
    clearTrails();
    P.started = false; P.running = true; P.ended = false; P.timer0 = performance.now();
    setCursor(0);
    startMovie(first || 'lance_s', 1);
  };
  P.movies = MOVIES;
  P.canon = canon;
  P.extData = EXTDATA;
  P.render = render;
  P.go = go;
  P.debug = { gp, sp, call, mcall, theGet, MemberRef, SpriteRef, Instance };
})(window);
