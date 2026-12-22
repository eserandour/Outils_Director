// =====================================================================================
// oeuvre.js — MODÈLE de portage d'un film Director en JavaScript
// =====================================================================================
// Ce fichier rassemble les briques réutilisées d'un portage à l'autre. Il fonctionne tel
// quel : il affiche un texte gris qui apparaît par un fondu en pixels, et un « Q » cliquable
// qui ouvre une page web. Remplacez la partie « L'ŒUVRE » par la vôtre.
//
// PRINCIPES
//  - Un seul <canvas> à la taille d'origine de la scène (W × H). La page l'agrandit en CSS ;
//    les coordonnées de la souris sont ramenées à l'échelle d'origine (fonction coord).
//  - On dessine l'image « voulue » dans un canevas caché (cible), puis on l'affiche d'un
//    coup (montrer(0)) ou par une transition (montrer(durée, ...)), comme Director qui
//    applique la transition de la partition en passant d'une image à l'autre.
//  - Le temps se compte en millisecondes réelles (performance.now()), pas en images : on
//    reproduit les durées MESURÉES sur le vrai lecteur (4_mesurer/chronometrer.py).
//  - Les sons passent par Web Audio, avec deux « pistes » comme puppetSound 1 et 2 ;
//    le contexte audio doit être créé pendant un clic (règle des navigateurs).
//  - Comme Director, on ne traite les clics et survols qu'« entre deux images » : jamais
//    pendant une transition (S.bloque) ; ils attendent dans une file.
// =====================================================================================
(function () {
  "use strict";

  var W = 800, H = 600;                                     // taille de la scène (DRCF)
  var TIMES = '"Times New Roman", "Liberation Serif", Times, serif';
  var ARIAL = 'Arial, "Liberation Sans", Helvetica, sans-serif';
  var URL_RETOUR = "https://example.org/";                 // page ouverte par « Q » (à remplacer)

  var canvas, ctx, cible, cctx, opts;
  var S = { bloque: false, file: [], souris: null, survol: null };

  function maintenant() { return performance.now(); }
  function hasard(n) { return 1 + Math.floor(Math.random() * n); }   // random(n) de Lingo : 1..n
  function tick(n) { return n * 1000 / 60; }                         // 1 tick Director = 1/60 s

  // ------------------------------------------------------------------------------------
  // TEXTE avec espacement des lettres (charSpacing) — lettre par lettre, car
  // ctx.letterSpacing n'existe pas dans tous les navigateurs.
  // ------------------------------------------------------------------------------------
  function largeur(c, t, sp) {
    var w = 0;
    for (var i = 0; i < t.length; i++) w += c.measureText(t[i]).width + (i ? sp : 0);
    return w;
  }
  function espace(c, t, x, y, sp) {                // x, y = origine du texte, y = ligne de base
    if (!sp) { c.fillText(t, x, y); return; }
    for (var i = 0; i < t.length; i++) { c.fillText(t[i], x, y); x += c.measureText(t[i]).width + sp; }
  }
  function centre(c, t, cx, y, sp) { espace(c, t, cx - largeur(c, t, sp) / 2, y, sp); }
  // Place le bord gauche de l'ENCRE (ce que mesure mesurer.py) en x = encre.
  function aGauche(c, t, encre, y, sp) {
    var m = c.measureText(t[0]);
    espace(c, t, encre + (m.actualBoundingBoxLeft || 0), y, sp);
  }

  // ------------------------------------------------------------------------------------
  // SONS : deux pistes, comme puppetSound 1 / 2 ; occupe(n) = soundBusy(n)
  // ------------------------------------------------------------------------------------
  var audio = null, tampons = {}, pistes = { 1: null, 2: null };
  var SONS = [];                                    // ex. ["voix", "bruit"] -> sons/voix.mp3 ...
  function initAudio() {                            // à appeler PENDANT un clic
    if (audio) { if (audio.state === "suspended") audio.resume(); return; }
    var AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return;
    audio = new AC();
    SONS.forEach(function (nom) {
      fetch((opts.dossier || "sons/") + nom + ".mp3").then(function (r) { return r.arrayBuffer(); })
        .then(function (d) { return new Promise(function (ok, ko) { audio.decodeAudioData(d, ok, ko); }); })
        .then(function (b) { tampons[nom] = b; })
        .catch(function () { tampons[nom] = null; });
    });
  }
  function occupe(n) { var p = pistes[n]; return !!(p && !p.fini); }
  function arreter(n) {
    var p = pistes[n];
    if (p) { p.fini = true; if (p.src) { try { p.src.stop(); } catch (e) {} } }
    pistes[n] = null;
  }
  function jouer(n, nom, boucle) {
    arreter(n);
    if (!audio) return;
    var p = { fini: false, src: null };
    pistes[n] = p;
    (function lancer() {
      if (p.fini || pistes[n] !== p) return;
      if (!(nom in tampons)) { setTimeout(lancer, 50); return; }   // pas encore décodé
      var b = tampons[nom];
      if (!b) { p.fini = true; return; }
      var s = audio.createBufferSource();
      s.buffer = b; s.loop = !!boucle; s.connect(audio.destination);
      s.onended = function () { p.fini = true; };
      p.src = s; s.start();
    })();
  }

  // ------------------------------------------------------------------------------------
  // TRANSITIONS « dissolve » (fondu en pixels) : chaque bloc de bx × by pixels reçoit un
  // seuil au hasard ; à l'instant p (de 0 à 1), les blocs dont le seuil est < p montrent
  // déjà la nouvelle image. Mesurez la taille des blocs sur une capture du vrai lecteur.
  // ------------------------------------------------------------------------------------
  var trans = null;
  function seuils(bx, by) {
    var nx = Math.ceil(W / bx), r = new Float32Array(nx * Math.ceil(H / by)), t = new Float32Array(W * H);
    for (var i = 0; i < r.length; i++) r[i] = Math.random();
    for (var y = 0; y < H; y++)
      for (var x = 0; x < W; x++) t[y * W + x] = r[Math.floor(y / by) * nx + Math.floor(x / bx)];
    return t;
  }
  function montrer(duree, bx, by, fin) {           // affiche « cible »
    if (!duree) { trans = null; ctx.drawImage(cible, 0, 0); if (fin) fin(); return; }
    var de = ctx.getImageData(0, 0, W, H), vers = cctx.getImageData(0, 0, W, H);
    var sortie = ctx.createImageData(W, H);
    trans = { debut: maintenant(), duree: duree, seuil: seuils(bx || 1, by || 1), fin: fin, sortie: sortie,
              de: new Uint32Array(de.data.buffer), vers: new Uint32Array(vers.data.buffer),
              out: new Uint32Array(sortie.data.buffer) };
    S.bloque = true;
  }
  function avancerTransition() {
    var p = (maintenant() - trans.debut) / trans.duree;
    if (p >= 1) {
      var f = trans.fin; trans = null; ctx.drawImage(cible, 0, 0); S.bloque = false;
      if (f) f();
      return;
    }
    var o = trans.out, a = trans.de, b = trans.vers, s = trans.seuil;
    for (var i = 0, n = o.length; i < n; i++) o[i] = s[i] < p ? b[i] : a[i];
    ctx.putImageData(trans.sortie, 0, 0);
  }

  // ------------------------------------------------------------------------------------
  // L'ŒUVRE (à remplacer) : un état, une fonction qui le dessine, une fonction appelée à
  // chaque image, des zones cliquables.
  // ------------------------------------------------------------------------------------
  var E = { texte: false, debut: 0 };
  var Z_Q = [365, 525, 52, 13];                     // rectangle du sprite : x, y, largeur, hauteur

  function dessiner(c) {
    c.fillStyle = "#000"; c.fillRect(0, 0, W, H);   // couleur de fond de la scène
    if (E.texte) {
      c.font = "22px " + ARIAL; c.fillStyle = "rgb(187,187,187)";
      centre(c, "texte d'exemple", 400, 293, 0);
    }
    c.font = "10px " + ARIAL; c.fillStyle = "rgb(255,0,0)"; centre(c, "Q", 386, 535, 0);
  }
  function image() {                                // l'équivalent des exitFrame
    if (!E.texte && maintenant() - E.debut > 1000) {
      E.texte = true; dessiner(cctx); montrer(1800, 1, 1, null);   // fondu de 1,8 s
    }
  }
  function spriteSous(p) { return dans(p, Z_Q) ? "q" : null; }
  function entree(s) { canvas.style.cursor = s ? "crosshair" : "default"; }   // mouseEnter / mouseLeave
  function clic(s) {                                                         // mouseUp
    if (s === "q") window.open(opts.urlRetour || URL_RETOUR, "_blank");
  }

  // ------------------------------------------------------------------------------------
  // MÉCANIQUE commune
  // ------------------------------------------------------------------------------------
  function dans(p, r) { return p && p[0] >= r[0] && p[0] < r[0] + r[2] && p[1] >= r[1] && p[1] < r[1] + r[3]; }
  function coord(e) {                               // souris -> coordonnées de la scène d'origine
    var r = canvas.getBoundingClientRect();
    return [Math.floor((e.clientX - r.left) * W / r.width), Math.floor((e.clientY - r.top) * H / r.height)];
  }
  function frontiere() {                            // « entre deux images » : événements en attente
    var s = spriteSous(S.souris);
    if (s !== S.survol) { S.survol = s; entree(s); }
    var f = S.file; S.file = [];
    f.forEach(function (p) { clic(spriteSous(p)); });
  }
  function boucle() {
    requestAnimationFrame(boucle);
    if (trans) { avancerTransition(); return; }
    image();
    if (!S.bloque && !trans) frontiere();
  }
  function start(cv, o) {
    opts = o || {};
    canvas = cv; canvas.width = W; canvas.height = H;
    ctx = canvas.getContext("2d", { willReadFrequently: true });
    cible = document.createElement("canvas"); cible.width = W; cible.height = H;
    cctx = cible.getContext("2d", { willReadFrequently: true });
    canvas.addEventListener("mousemove", function (e) { S.souris = coord(e); });
    canvas.addEventListener("mouseleave", function () { S.souris = null; });
    canvas.addEventListener("mouseup", function (e) {
      S.souris = coord(e); initAudio(); S.file.push(S.souris);
      if (!S.bloque && !trans) frontiere();       // tout de suite si possible (le clic garde son « geste »)
    });
    dessiner(cctx); montrer(0);                     // la première image, avant tout clic
    if (opts.bouton) {                               // œuvre sonore : on attend le bouton
      opts.bouton.addEventListener("click", function () {
        opts.bouton.remove(); initAudio(); E.debut = maintenant(); requestAnimationFrame(boucle);
      });
    } else { E.debut = maintenant(); requestAnimationFrame(boucle); }
  }

  window.OEUVRE = { start: start };
})();
