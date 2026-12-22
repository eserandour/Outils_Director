#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
membres.py — Dresse l'inventaire de la distribution (cast) : pour chaque membre, son
numéro, son type, son nom, les morceaux qui lui appartiennent, et son texte s'il en a un.

    python3 -I membres.py dossier_extrait

Exemple de ligne produite :
    38  Xtra (texte, Flash...)  « SILART »  [Thum, XMED]  polices ['Geneva', 'Arial']
         texte : "si l'art "

C'est le premier tableau à regarder : il dit de quoi le film est fait.
Les numéros sont ceux de Director : la numérotation de chaque distribution commence à
la valeur « minMember » lue dans le fichier (MCsL), pas toujours à 1.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from commun import distributions, table_keyx, fiche, lire, analyser_xmed, texte_stxt, TYPES, be


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    X = sys.argv[1]
    proprio = table_keyx(X)
    for d in distributions(X):
        print('=' * 78)
        print('Distribution %d « %s »%s : membres %d à %d' % (d.num, d.nom, ' (fichier externe %s)' % d.chemin if d.chemin else '',
                                                           d.min, d.min + len(d.cases) - 1))
        print('=' * 78)
        for m, cast in d.membres():
            f = fiche(X, cast)
            if f is None:
                continue
            t, nom, spec, _ = f
            morceaux = proprio.get(cast, {})
            ligne = '%4d  %-22s « %s »  [%s]' % (m, TYPES.get(t, 'type %d' % t), nom,
                                                ', '.join(sorted(k.strip() for k in morceaux)))
            details = []
            if 'XMED' in morceaux:
                x = analyser_xmed(lire(X, morceaux['XMED'], 'XMED'))
                ligne += '  polices %s' % x['polices']
                details.append('texte : ' + repr(x['texte']))
                if x['runs']:
                    # style et alignement du premier caractère visible
                    p0 = len(x['texte']) - len(x['texte'].lstrip())
                    ns = [n for pos, n in x['runs'] if pos <= p0][-1:] or [x['runs'][0][1]]
                    st = x['styles'][ns[0]] if ns[0] < len(x['styles']) else None
                    npar = [n for pos, n in x['par_runs'] if pos <= p0][-1:] or [0]
                    al = x['paras'][npar[0]] if npar[0] < len(x['paras']) else 'gauche'
                    if st:
                        pol = x['polices'][st['police'] - 1] if 0 < st['police'] <= len(x['polices']) else '?'
                        details.append('début du texte : %s %d pt, couleur %s, espacement %g, alignement : %s (détail : xmed_voir.py)'
                                       % (pol, st['taille'], st['couleur'], st['espacement'], al))
            if 'STXT' in morceaux:
                details.append('texte : ' + repr(texte_stxt(lire(X, morceaux['STXT'], 'STXT'))))
            if t == 1 and len(spec) >= 10:
                haut, gauche, bas, droite = be('hhhh', spec, 2)
                details.append('image %d × %d' % (droite - gauche, bas - haut))
            if t == 11:
                details.append('script (voir lingo_decompiler.py)')
            print(ligne)
            for dd in details:
                print('        ' + dd)


if __name__ == '__main__':
    main()
