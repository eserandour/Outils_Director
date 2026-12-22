#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
chronometrer.py — Mesure le RYTHME d'un film à partir d'une série de captures
rapprochées : pour chaque capture, le nombre de pixels allumés.

    python3 chronometrer.py "/tmp/vq_*.png"  [--zone x0,y0,x1,y1] [--seuil 40]

Exemple (un vers qui apparaît par fondu, reste, puis s'efface) :
    1.4      11  #
    1.6      18  #
    ...
    3.2     352  ##########################
    ...
    5.0     352  ##########################
    5.2       0
    -> fondu d'environ 1,8 s, maintien d'environ 2 s, cycle de 3,8 s

Comment obtenir les captures : avec pilote.py, une action « cap » toutes les 0,2 s :
    python3 -c "import json; json.dump([['cap', round(1 + i*0.2, 1)] for i in range(100)], open('/tmp/s.json','w'))"
Le temps est lu dans le nom de fichier (prefixe_<temps>.png).

POURQUOI : le tempo et les durées écrites dans le fichier ne sont que des intentions. Les
attentes (« the timer »), les transitions et la vitesse du lecteur donnent le rythme réel,
qu'il faut mesurer pour le reproduire.
"""
import sys, glob, re, argparse
import numpy as np
from PIL import Image


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('motif', help='ex. "/tmp/vq_*.png" (avec les guillemets)')
    ap.add_argument('--zone', help='x0,y0,x1,y1')
    ap.add_argument('--seuil', type=int, default=40)
    a = ap.parse_args()
    serie = []
    for f in glob.glob(a.motif):
        m = re.search(r'_(\d+(?:\.\d+)?)\.png$', f)
        if m:
            serie.append((float(m.group(1)), f))
    serie.sort()
    valeurs = []
    for t, f in serie:
        im = np.array(Image.open(f).convert('L'))
        if a.zone:
            x0, y0, x1, y1 = map(int, a.zone.split(','))
            im = im[y0:y1, x0:x1]
        valeurs.append((t, int((im > a.seuil).sum())))
    mx = max(v for _, v in valeurs) or 1
    for t, v in valeurs:
        print('%6.1f %8d  %s' % (t, v, '#' * round(40 * v / mx)))


if __name__ == '__main__':
    main()
