#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
lingo_vers_js.py — Traduit en JavaScript les scripts Lingo d'un film.

    python3 -I lingo_vers_js.py dossier_extrait > lingo.js

Pour chaque script, le programme écrit le Lingo reconstitué en commentaire, puis sa
traduction en JavaScript, handler par handler. C'est la même traduction que celle du moteur
(7_moteur/exporter/decomp.py) : on peut s'en servir pour un portage écrit à la main, sans
passer par le moteur.

Le JavaScript produit appelle les fonctions du Lingo par un objet L (L.call, L.sp pour
changer une propriété, L.gp pour la lire, L.the, L.add, L.eq...) ; les globales sont dans G,
les propriétés du script dans ctx.p. Ces fonctions sont celles du moteur
(7_moteur/moteur/lingo.js et lecteur.js) : dans un portage à la main, on les reprend, ou on
remplace chaque appel par le code qui convient à l'œuvre.

    on exitFrame me                          "exitframe": function (ctx, args) {
      if the timer < 150 then                  let v_me = L.arg(args, 0);
        go(the frame)                          if (L.truth(L.lt(L.the("timer"), 150))) {
      end if                                     L.call("go", [L.the("frame")], ctx);
    end                                        }
                                             }

Un handler que la traduction n'a pas su rendre est marqué « TRADUCTION IMPOSSIBLE » ; dans
le moteur, il le signale aussi dans la console du navigateur à chaque appel.

La traduction est vérifiée contre lingo_decompiler.py, qui reconstitue les mêmes scripts par
un autre chemin : voir tests/verifier_lingo.py.
"""
import sys, os, glob
ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
sys.path.insert(0, os.path.join(ICI, '..', '7_moteur', 'exporter'))
from lingo_desassembler import lire_noms, lire_contexte, desassembler      # noqa: E402
from commun import scripts_des_membres                                     # noqa: E402
import rifx                                                                # noqa: E402
rifx.ENC[0] = 'utf-8'           # chaînes : UTF-8 si c'en est, sinon MacRoman (comme lingo_decompiler)
from lingo import Script                                                   # noqa: E402
from decomp import decompile_script                                        # noqa: E402


def taille_et_mult(lscrs, noms):
    """Taille des fiches de handler (46 ou 42) et multiplicateur des index (1 ou 8), choisis
    comme dans lingo_decompiler.py : ceux qui donnent le moins d'instructions incohérentes."""
    meilleur = None
    for taille in (46, 42):
        for mult in (1, 8):
            total = 0
            for d in lscrs.values():
                try:
                    total += desassembler(d, noms, taille, mult, [])
                except Exception:
                    total += 1000
            if meilleur is None or total < meilleur[0]:
                meilleur = (total, taille, mult)
    return meilleur[1], meilleur[2]


def scripts_du_dossier(X):
    """Pour chaque script du dossier extrait : (n° du script, titre, données Lscr, noms,
    taille, mult, script lu par le moteur). Le moteur choisit lui-même son multiplicateur,
    pour tout le contexte, comme dans le vrai export."""
    lctxs = sorted(glob.glob(os.path.join(X, '*_LctX.bin')) + glob.glob(os.path.join(X, '*_Lctx.bin')))
    try:
        proprietaires = scripts_des_membres(X)
    except Exception:
        proprietaires = {}
    for f in lctxs:
        n_ctx = int(os.path.basename(f)[:4])
        scripts, n_lnam = lire_contexte(open(f, 'rb').read())
        g = glob.glob(os.path.join(X, '%04d_Lnam.bin' % n_lnam)) or glob.glob(os.path.join(X, '*_Lnam.bin'))
        noms = lire_noms(open(g[0], 'rb').read())
        lscrs = {sid: open(os.path.join(X, '%04d_Lscr.bin' % sid), 'rb').read()
                 for sid in scripts if os.path.exists(os.path.join(X, '%04d_Lscr.bin' % sid))}
        taille, mult = taille_et_mult(lscrs, noms)
        lus = {}
        for sid, d in lscrs.items():
            try:
                lus[sid] = Script(d, noms)
            except Exception:
                lus[sid] = None
        valides = [s for s in lus.values() if s]
        m = next((m for m in (1, 8) if all(s.coherent_mult(m) for s in valides)), None)
        for s in valides:
            s.apply_mult(m if m else next((k for k in (1, 8) if s.coherent_mult(k)), 1))
        for sid in sorted(lscrs, key=lambda s: scripts[s]):
            qui = proprietaires.get((n_ctx, scripts[sid]))
            if qui:
                titre = 'membre %d de la distribution %d%s' % (qui[1], qui[0], ' « %s »' % qui[2] if qui[2] else '')
            else:
                titre = 'script orphelin (aucun membre ne le porte)'
            yield scripts[sid], titre, lscrs[sid], noms, taille, mult, lus[sid], qui


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    X = sys.argv[1]
    if not (glob.glob(os.path.join(X, '*_LctX.bin')) or glob.glob(os.path.join(X, '*_Lctx.bin'))):
        sys.exit('Aucun script (LctX) dans ' + X)
    print('// Scripts Lingo traduits en JavaScript par lingo_vers_js.py (Outils_Director).')
    print('// Fonctions L.* : celles du moteur (7_moteur/moteur/lingo.js, lecteur.js).\n')
    for num, titre, _, _, _, _, sc, qui in scripts_du_dossier(X):
        if sc is None:
            print('// script n°%d : illisible\n' % num); continue
        if not sc.handlers and not qui:
            continue
        print('// ' + '=' * 86)
        print('// script n°%d : %s' % (num, titre))
        print('// ' + '=' * 86)
        src, hjs = decompile_script(sc)
        for ligne in src.rstrip().split('\n'):
            print('// ' + ligne if ligne else '//')
        if sc.props:
            print('// propriétés (ctx.p) : ' + ', '.join(p.lower() for p in sc.props))
        if not hjs:
            print('// (aucun handler)')
        for code, err in hjs:
            if err:
                print('// TRADUCTION IMPOSSIBLE : ' + err)
            print(code)
        print()


if __name__ == '__main__':
    main()
