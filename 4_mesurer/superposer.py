#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
superposer.py — Compare deux captures (l'original et le portage) en les superposant.

    python3 superposer.py original.png portage.png resultat.png [--zone x0,y0,x1,y1] [--zoom 2]

Dans resultat.png :
    ROUGE  = ce qui n'est que dans l'original
    VERT   = ce qui n'est que dans le portage
    JAUNE  = ce qui est dans les deux (rouge + vert) : c'est bon signe
Un texte bien placé apparaît jaune avec, au plus, un liseré rouge ou vert d'un pixel.
Le programme affiche aussi l'écart moyen entre les deux images (0 = identiques).

On utilise la luminosité maximale de chaque pixel : cela marche bien pour des textes ou
des formes claires sur fond sombre. Pour un fond clair, ajoutez --inverser.
"""
import argparse
import numpy as np
from PIL import Image


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('original'); ap.add_argument('portage'); ap.add_argument('resultat')
    ap.add_argument('--zone', help='x0,y0,x1,y1')
    ap.add_argument('--zoom', type=int, default=1)
    ap.add_argument('--inverser', action='store_true', help='pour un fond clair')
    a = ap.parse_args()
    A = Image.open(a.original).convert('RGB')
    B = Image.open(a.portage).convert('RGB')
    if B.size != A.size:
        B = B.resize(A.size)              # une capture de navigateur peut être à une autre échelle
    if a.zone:
        z = tuple(map(int, a.zone.split(',')))
        A, B = A.crop(z), B.crop(z)
    x = np.array(A).astype(int); y = np.array(B).astype(int)
    print('écart moyen par pixel : %.2f (sur 255)' % np.abs(x - y).mean())
    lx, ly = x.max(2), y.max(2)
    if a.inverser:
        lx, ly = 255 - x.min(2), 255 - y.min(2)
    o = np.stack([lx, ly, np.zeros_like(lx)], 2).astype(np.uint8)
    im = Image.fromarray(o)
    if a.zoom > 1:
        im = im.resize((im.width * a.zoom, im.height * a.zoom), Image.NEAREST)
    im.save(a.resultat)
    print('->', a.resultat)


if __name__ == '__main__':
    main()
