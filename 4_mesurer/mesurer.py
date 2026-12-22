#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
mesurer.py — Relève sur une capture où se trouve ce qui est dessiné : les lignes de texte
(ou d'objets), leur rectangle exact au pixel près, et leurs couleurs.

    python3 mesurer.py capture.png                       (toute l'image, fond noir)
    python3 mesurer.py capture.png --fond 255,255,255    (fond blanc)
    python3 mesurer.py capture.png --zone 100,200,700,400   (x0,y0,x1,y1 seulement)
    python3 mesurer.py capture.png --ecart 40           (écart avec le fond, défaut 40)

Exemple de sortie :
    lignes 277-293   x 382-436   couleur principale (187, 187, 187)   352 pixels
    lignes 306-328   x 401-556   couleur principale (187, 187, 187)  1098 pixels

COMMENT LIRE CES NOMBRES POUR UN PORTAGE
  - la ligne de base d'un texte (le « sol » des lettres) est le bas d'une lettre sans
    jambage (a, e, n...) ; si la ligne contient p, q, g, y, le bas mesuré est plus bas ;
  - le haut d'une lettre montante (l, d, t) ≈ ligne de base - 0,72 × taille de police (Arial) ;
  - la largeur totale permet de trouver la taille et l'espacement : voir ajuster_police.py ;
  - « couleur principale » = la couleur la plus fréquente ; un texte lissé (antialiasé)
    a des pixels intermédiaires plus sombres : la vraie couleur est la plus fréquente
    ou la plus vive.

PRINCIPE : on marque les pixels « différents du fond » ; on regroupe les rangées qui en
contiennent en BANDES (séparées par au moins --saut rangées vides) ; dans chaque bande,
on regroupe les colonnes en GROUPES séparés par au moins --trou colonnes vides (pour
séparer deux textes posés sur la même ligne).
"""
import sys, argparse
from collections import Counter

import numpy as np
from PIL import Image


def groupes(indices, saut):
    """[3,4,5,9,10] avec saut=2 -> [(3,5), (9,10)] : regroupe des entiers proches."""
    res = []
    if len(indices) == 0:
        return res
    debut = prec = indices[0]
    for i in indices[1:]:
        if i > prec + saut:
            res.append((debut, prec))
            debut = i
        prec = i
    res.append((debut, prec))
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('image')
    ap.add_argument('--fond', default='0,0,0', help='couleur du fond r,g,b')
    ap.add_argument('--zone', help='x0,y0,x1,y1')
    ap.add_argument('--ecart', type=int, default=40, help='écart minimal avec le fond')
    ap.add_argument('--saut', type=int, default=1, help='rangées vides qui séparent deux bandes')
    ap.add_argument('--trou', type=int, default=40, help='colonnes vides qui séparent deux groupes')
    a = ap.parse_args()

    im = np.array(Image.open(a.image).convert('RGB')).astype(int)
    x0 = y0 = 0
    if a.zone:
        x0, y0, x1, y1 = map(int, a.zone.split(','))
        im = im[y0:y1, x0:x1]
    fond = np.array(list(map(int, a.fond.split(','))))
    marque = np.abs(im - fond).max(2) > a.ecart          # True = « quelque chose est dessiné »

    for (ya, yb) in groupes(np.where(marque.any(1))[0], a.saut):
        bande = marque[ya:yb + 1]
        for (xa, xb) in groupes(np.where(bande.any(0))[0], a.trou):
            m = bande[:, xa:xb + 1]
            px = im[ya:yb + 1, xa:xb + 1][m]
            coul = Counter(map(tuple, px)).most_common(1)[0][0]
            print('lignes %3d-%-3d  x %3d-%-3d  couleur principale %-16s %5d pixels'
                  % (ya + y0, yb + y0, xa + x0, xb + x0, tuple(int(c) for c in coul), m.sum()))


if __name__ == '__main__':
    main()
