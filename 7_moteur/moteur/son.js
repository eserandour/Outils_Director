/* Moteur Director — canaux sonores Director (sound(1..8)) sur Web Audio :
   play / queue / setPlayList / stop, volume 0-255, pan -100..100, rateShift (demi-tons),
   loopCount + loopStartTime / loopEndTime (ms), soundBusy, the soundLevel (0-7). */
'use strict';
(function (W) {
  const LOOP = W.LOOP;
  const { LList, PList, S, num, intOf, warn, VOID } = LOOP;

  let AC = null, master = null, soundLevel = 7;
  function ctx() {
    if (!AC) {
      AC = new (W.AudioContext || W.webkitAudioContext)();
      master = AC.createGain(); master.connect(AC.destination);
      setLevel(soundLevel);
    }
    return AC;
  }
  function setLevel(n) {
    soundLevel = Math.max(0, Math.min(7, intOf(n)));
    if (master) master.gain.value = soundLevel / 7;
  }

  function memberOf(v) { // acteur son depuis une référence ou une liste de propriétés
    const P = LOOP.player;
    if (v instanceof PList) {
      const g = k => { const i = v.find(S(k)); return i < 0 ? VOID : v.vals[i]; };
      return {
        m: P.resolveMember(g('member')), rate: num(g('rateShift') || 0),
        loopCount: g('loopCount') === VOID ? 1 : intOf(g('loopCount')),
        loopStart: g('loopStartTime') === VOID ? VOID : num(g('loopStartTime')),
        loopEnd: g('loopEndTime') === VOID ? VOID : num(g('loopEndTime')),
        start: g('startTime') === VOID ? 0 : num(g('startTime')),
        end: g('endTime') === VOID ? VOID : num(g('endTime')),
      };
    }
    return { m: P.resolveMember(v), rate: 0, loopCount: 1, start: 0 };
  }

  class Channel {
    constructor(n) {
      this.n = n; this.queue = []; this.cur = null; this.vol = 255; this.pan = 0;
      this.gain = null; this.panner = null; this.nodes = []; this.endTimer = null; this.puppet = null;
    }
    out() {
      if (!this.gain) {
        const a = ctx();
        this.gain = a.createGain();
        this.panner = a.createStereoPanner ? a.createStereoPanner() : null;
        if (this.panner) { this.gain.connect(this.panner); this.panner.connect(master); }
        else this.gain.connect(master);
        this.applyVol(); this.applyPan();
      }
      return this.gain;
    }
    applyVol() { if (this.gain) this.gain.gain.value = Math.max(0, Math.min(255, this.vol)) / 255; }
    applyPan() { if (this.panner) this.panner.pan.value = Math.max(-100, Math.min(100, this.pan)) / 100; }
    busy() { return !!this.cur; }
    stopNodes() {
      for (const n of this.nodes) { try { n.onended = null; n.stop(); } catch (e) { /* */ } }
      this.nodes = [];
      if (this.endTimer) { clearTimeout(this.endTimer); this.endTimer = null; }
    }
    stop() { this.stopNodes(); this.cur = null; }
    startEntry(e) {
      LOOP.audioStarts = (LOOP.audioStarts || 0) + 1;
      this.stopNodes();
      this.cur = e;
      const buf = e.m && e.m.buffer;
      if (!buf) { warn('son introuvable ' + (e.m ? e.m.name : '?')); this.cur = null; return this.next(); }
      const a = ctx(), out = this.out();
      const rate = Math.pow(2, e.rate / 12);
      const dur = buf.duration;
      const t0 = a.currentTime + 0.01;
      const s0 = Math.min(dur, (e.start || 0) / 1000);
      const sEnd = e.end !== VOID && e.end !== undefined ? Math.min(dur, e.end / 1000) : dur;
      const segs = []; // [offset, durée] en temps du tampon
      const lc = e.loopCount;
      if (e.loopStart !== VOID && e.loopStart !== undefined && e.loopEnd !== VOID && e.loopEnd !== undefined && lc !== 1) {
        const ls = Math.max(s0, Math.min(sEnd, e.loopStart / 1000)), le = Math.max(ls, Math.min(sEnd, e.loopEnd / 1000));
        if (le - ls > 0.002) {
          segs.push([s0, le - s0]);
          const reps = lc <= 0 ? 1000 : lc - 1;
          for (let k = 0; k < reps; k++) segs.push([ls, le - ls]);
          segs.push([le, sEnd - le]);
        } else segs.push([s0, sEnd - s0]);
      } else if (lc !== 1 && lc > 1) {
        for (let k = 0; k < lc; k++) segs.push([s0, sEnd - s0]);
      } else if (lc <= 0) {
        for (let k = 0; k < 1000; k++) segs.push([s0, sEnd - s0]);
      } else segs.push([s0, sEnd - s0]);
      // loopCount 0 : boucle sans fin, confiée à la boucle native de Web Audio
      if (lc <= 0) {
        const hasPts = e.loopStart !== VOID && e.loopStart !== undefined && e.loopEnd !== VOID && e.loopEnd !== undefined;
        let ls = s0, le = sEnd;
        if (hasPts) { ls = Math.max(s0, Math.min(sEnd, e.loopStart / 1000)); le = Math.max(ls, Math.min(sEnd, e.loopEnd / 1000)); }
        if (le - ls > 0.002) {
          const src = a.createBufferSource();
          src.buffer = buf; src.playbackRate.value = rate; src.loop = true;
          src.loopStart = ls; src.loopEnd = le;
          src.connect(out); src.start(t0, s0);
          this.nodes.push(src);
          this.loopInfo = { t0, rate, first: le - s0, loop: le - ls, reps: Infinity };
          return;
        }
      }
      let t = t0;
      for (const [off, d] of segs) {
        if (d <= 0) continue;
        const src = a.createBufferSource();
        src.buffer = buf; src.playbackRate.value = rate;
        src.connect(out);
        src.start(t, off, d);
        this.nodes.push(src);
        t += d / rate;
        if (t - t0 > 3600) break;
      }
      this.loopInfo = { t0, rate, first: segs.length ? segs[0][1] : 0, loop: segs.length > 1 ? segs[1][1] : 0, reps: Math.max(0, segs.length - 2) };
      const total = (t - t0) * 1000;
      this.endTimer = setTimeout(() => { this.endTimer = null; this.nodes = []; this.cur = null; this.next(); }, Math.max(0, total) + 10);
    }
    next() {
      if (this.cur) return;
      const e = this.queue.shift();
      if (e) this.startEntry(e);
    }
    // ---- API Lingo
    call(m, args) {
      switch (m) {
        case 'play':
          if (args.length && args[0] !== VOID) { this.startEntry(memberOf(args[0])); }
          else if (!this.cur) this.next();
          return VOID;
        case 'queue': this.queue.push(memberOf(args[0])); return VOID;
        case 'setplaylist': {
          this.queue = [];
          const l = args[0];
          if (l instanceof LList) for (const it of l.items) this.queue.push(memberOf(it));
          return VOID;
        }
        case 'getplaylist': return new LList([]);
        case 'stop': this.queue = []; this.stop(); return VOID;
        case 'pause': return VOID;
        case 'rewind': if (this.cur) this.startEntry(this.cur); return VOID;
        case 'breakloop': return VOID;
        case 'isbusy': return this.busy() ? 1 : 0;
      }
      warn('méthode son inconnue ' + m); return VOID;
    }
    getProp(p) {
      switch (p) {
        case 'volume': return this.vol;
        case 'pan': return this.pan;
        case 'rateshift': return this.cur ? this.cur.rate : 0;
        case 'member': return this.cur && this.cur.m ? this.cur.m : VOID;
        case 'status': return this.cur ? 3 : 0;
        case 'loopcount': return this.cur ? this.cur.loopCount : 0;
        case 'loopsremaining': {
          const li = this.loopInfo;
          if (!this.cur || !li || !li.loop || li.reps === Infinity) return 0;
          const el = (ctx().currentTime - li.t0) * li.rate - li.first;
          if (el < 0) return li.reps;
          return Math.max(0, li.reps - Math.floor(el / li.loop) - 1);
        }
        case 'elapsedtime': case 'currenttime': return 0;
      }
      warn('propriété son inconnue ' + p); return VOID;
    }
    setProp(p, v) {
      switch (p) {
        case 'volume': this.vol = intOf(v); this.applyVol(); return;
        case 'pan': this.pan = intOf(v); this.applyPan(); return;
      }
      warn('affectation son ignorée ' + p);
    }
    lingoRepr() { return '<Object sound ' + this.n + '>'; }
  }

  const channels = [];
  for (let i = 1; i <= 8; i++) channels[i] = new Channel(i);
  function channel(n) {
    n = intOf(n);
    if (!channels[n]) channels[n] = new Channel(n);
    return channels[n];
  }
  function stopAll() { for (const c of channels) if (c) { c.queue = []; c.stop(); } }
  function puppetSound(ch, m) {
    const c = channel(ch);
    if (m === 0 || m === VOID || (typeof m === 'number' && m === 0)) { c.queue = []; c.stop(); return; }
    c.startEntry(memberOf(m));
  }

  async function decodeAll(list) { // [{src, b64}]
    const a = ctx();
    await Promise.all(list.map(async it => {
      if (LOOP.sounds[it.src]) return;
      const bin = atob(it.b64), u = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
      try {
        LOOP.sounds[it.src] = await new Promise((res, rej) => a.decodeAudioData(u.buffer, res, rej));
      } catch (e) { warn('décodage impossible ' + it.src); }
    }));
  }

  LOOP.sounds = LOOP.sounds || {};
  const stopAll2 = () => { stopAll(); if (LOOP.qt) LOOP.qt.stop(); };
  LOOP.audio = { ctx, channel, stopAll: stopAll2, puppetSound, setLevel, getLevel: () => soundLevel, decodeAll, Channel, master: () => { ctx(); return master; } };
})(window);
