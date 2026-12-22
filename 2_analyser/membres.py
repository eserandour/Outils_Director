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
Les numéros sont ceux de CASx (voir l'avertissement dans commun.py).
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from commun import distributions, table_keyx, fiche, lire, texte_xmed, polices_xmed, texte_stxt, TYPES, be


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    X = sys.argv[1]
    proprio = table_keyx(X)
    for n_dist, (fcasx, cases) in enumerate(distributions(X), 1):
        print('=' * 78)
        print('Distribution %d (%s) : %d cases' % (n_dist, os.path.basename(fcasx), len(cases)))
        print('=' * 78)
        for m, cast in enumerate(cases, 1):
            if not cast:
                continue                       # case vide
            f = fiche(X, cast)
            if f is None:
                continue
            t, nom, spec, _ = f
            morceaux = proprio.get(cast, {})
            ligne = '%4d  %-22s « %s »  [%s]' % (m, TYPES.get(t, 'type %d' % t), nom,
                                                ', '.join(sorted(k.strip() for k in morceaux)))
            details = []
            if 'XMED' in morceaux:
                x = lire(X, morceaux['XMED'], 'XMED')
                ligne += '  polices %s' % polices_xmed(x)
                tx = texte_xmed(x)
                if tx is not None:
                    details.append('texte : ' + repr(tx))
            if 'STXT' in morceaux:
                details.append('texte : ' + repr(texte_stxt(lire(X, morceaux['STXT'], 'STXT'))))
            if t == 1 and len(spec) >= 10:
                # image : le spec donne le rectangle (haut, gauche, bas, droite)
                haut, gauche, bas, droite = be('hhhh', spec, 2)
                details.append('image %d × %d' % (droite - gauche, bas - haut))
            if t == 11:
                details.append('script (voir lingo_desassembler.py)')
            print(ligne)
            for d in details:
                print('        ' + d)


if __name__ == '__main__':
    main()
