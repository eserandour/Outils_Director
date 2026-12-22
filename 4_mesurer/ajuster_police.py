#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ajuster_police.py — Retrouve la taille de police et l'espacement des lettres d'un texte
mesuré sur une capture (avec mesurer.py).

    python3 ajuster_police.py "si l'art..." 125 12 --police sans-gras
    python3 ajuster_police.py "Philippe" 80 11 --police serif-italique

Arguments : le texte, sa largeur mesurée (x1 - x0), sa hauteur mesurée (y1 - y0).
Le programme essaie toutes les tailles de 6 à 40 et des espacements de 0 à 10 pixels,
calcule la largeur et la hauteur qu'aurait le texte, et affiche les 5 meilleurs accords.

Polices : sans, sans-gras, sans-italique, serif, serif-gras, serif-italique, mono
(les Liberation, aux mêmes dimensions qu'Arial, Times New Roman et Courier New).

POURQUOI C'EST UTILE
Le fichier XMED donne la taille « en points » et l'espacement prévus par l'auteur, mais le
rendu réel diffère souvent d'un pixel ou deux (arrondis du lecteur, police de
remplacement). Pour un portage fidèle à ce que l'on voyait, on vise ce qui est MESURÉ.
L'espacement (charSpacing de Director) s'ajoute entre chaque lettre : largeur totale =
largeur naturelle + espacement × (nombre de lettres - 1). Dans le portage JavaScript, on
dessine alors les lettres une à une (fonction « espace » des portages) ou avec
ctx.letterSpacing.
"""
import argparse
from PIL import ImageFont

L = '/usr/share/fonts/truetype/liberation/'
POLICES = {'sans': 'LiberationSans-Regular.ttf', 'sans-gras': 'LiberationSans-Bold.ttf',
           'sans-italique': 'LiberationSans-Italic.ttf', 'serif': 'LiberationSerif-Regular.ttf',
           'serif-gras': 'LiberationSerif-Bold.ttf', 'serif-italique': 'LiberationSerif-Italic.ttf',
           'mono': 'LiberationMono-Regular.ttf'}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('texte')
    ap.add_argument('largeur', type=float)
    ap.add_argument('hauteur', type=float)
    ap.add_argument('--police', default='sans', choices=sorted(POLICES))
    a = ap.parse_args()
    essais = []
    for taille in range(6, 41):
        f = ImageFont.truetype(L + POLICES[a.police], taille)
        haut = f.getbbox(a.texte, anchor='ls')
        h = haut[3] - haut[1]                       # hauteur de l'encre
        naturel = f.getlength(a.texte)
        for dixiemes in range(0, 101, 5):
            esp = dixiemes / 10
            w = naturel + esp * (len(a.texte) - 1)
            # une erreur de hauteur compte triple : elle trahit tout de suite la taille
            essais.append((abs(w - a.largeur) + 3 * abs(h - a.hauteur), taille, esp, w, h))
    essais.sort()
    print('écart  taille  espacement  largeur  hauteur')
    for e, t, s, w, h in essais[:5]:
        print('%5.1f  %4d px  %6.1f px  %7.1f  %5d' % (e, t, s, w, h))


if __name__ == '__main__':
    main()
