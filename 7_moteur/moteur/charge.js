/* Moteur — chargement à la demande des films (data/<film>.js) et de leurs médias.
   LOOP.manifest : liste des films ; LOOP.extCasts : distributions externes. */
'use strict';
(function (W) {
  const LOOP = W.LOOP;
  let BASE = '';
  const scripts = {}, ready = {}, extDone = {};

  function script(src) {
    if (scripts[src]) return scripts[src];
    scripts[src] = new Promise((res, rej) => {
      const s = document.createElement('script');
      s.src = src + (LOOP.version ? '?v=' + LOOP.version : '');
      s.onload = res; s.onerror = () => rej(new Error('chargement impossible : ' + src));
      document.head.appendChild(s);
    });
    return scripts[src];
  }
  function fileOf(name) {
    const k = String(name).toLowerCase();
    return (LOOP.manifest || []).find(f => f.toLowerCase() === k) || name;
  }

  // médias : seuls les sons sont décodés ici (les pixels des images sont des données du film)
  async function decodeMedia(list) {
    const snds = list.filter(m => m.kind === 'snd' && !LOOP.sounds[m.src]);
    for (let i = 0; i < snds.length; i += 6) await LOOP.audio.decodeAll(snds.slice(i, i + 6));
  }

  LOOP.setBase = b => { BASE = b; };
  LOOP.isReady = name => !!ready[String(name).toLowerCase()];

  // distributions externes (polices…) : une seule fois
  async function ensureExt() {
    for (const c of LOOP.extCasts || []) {
      if (extDone[c]) continue;
      await script(BASE + 'data/cast_' + c + '.js');
      const d = LOOP.player.extData[c.toLowerCase()];
      if (d && d.media) await decodeMedia(d.media);
      extDone[c] = true;
    }
  }

  const pending = {};
  LOOP.ensureMovie = function (name) {
    const k = String(name).toLowerCase();
    if (ready[k]) return Promise.resolve();
    if (pending[k]) return pending[k];
    pending[k] = (async () => {
      await ensureExt();
      await script(BASE + 'data/' + fileOf(name) + '.js');
      const M = LOOP.player.movies[k];
      if (M && M.data.media) await decodeMedia(M.data.media);
      ready[k] = true;
    })();
    return pending[k];
  };

  // préchargement des autres films, un par un, en arrière-plan
  LOOP.preloadAll = async function () {
    for (const f of LOOP.manifest || []) {
      try { await LOOP.ensureMovie(f); } catch (e) { console.error(e); }
      await new Promise(r => setTimeout(r, 50));
    }
  };

  // polices : contours et métriques dans data/glyphes.js, chargé avec la page (rien à attendre)
  LOOP.loadFonts = async function () {
    if (LOOP.clearAdvances) LOOP.clearAdvances();
  };
})(window);
