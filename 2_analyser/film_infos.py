#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
film_infos.py — Les réglages généraux du film : taille de la scène, couleur de fond,
tempo, version de Director.

    python3 -I film_infos.py dossier_extrait

Exemple :
    scène      : 800 x 600
    fond       : palette n° 255 -> rgb(0, 0, 0)
    tempo      : 19 images par seconde
    version    : 0x782 -> Director 11.5

Ces informations sont dans le morceau DRCF (« Director Config ») :
    octets 4-11   rectangle de la scène : haut, gauche, bas, droite
    octet 26      1 = la couleur de fond est en RVB (octets 18, 19, 27),
                  0 = c'est un n° de palette (octet 27)
    octets 36-37  version interne du fichier
    octets 54-55  tempo par défaut (images par seconde)

Attention : le tempo du DRCF n'est qu'une valeur par défaut. La piste « tempo » de la
partition peut le changer, et un script peut imposer « puppetTempo ». Surtout, le tempo
n'est qu'un maximum : un film qui attend (« if the timer < 150 then go the frame ») ou une
transition qui dure 2 s imposent leur propre rythme. Mesurez toujours sur le vrai lecteur.
"""
import sys, os, glob, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from commun import palette_systeme

# version interne -> version de Director (table établie par ProjectorRays)
VERSIONS = [(1951, '12'), (1922, '11.5'), (1921, '11'), (1851, '10'), (1700, '8.5'), (1410, '8'),
            (1224, '7'), (1218, '6'), (1201, '5'), (1117, '4.0.4'), (1115, '4'), (1029, '3.1'),
            (1028, '3'), (0, '2 ou plus ancien')]


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    f = glob.glob(os.path.join(sys.argv[1], '*_DRCF.bin'))
    if not f:
        sys.exit('Pas de DRCF dans ' + sys.argv[1])
    d = open(f[0], 'rb').read()
    haut, gauche, bas, droite = struct.unpack_from('>hhhh', d, 4)
    print('scène      : %d x %d' % (droite - gauche, bas - haut))
    if d[26] == 1:
        print('fond       : rgb(%d, %d, %d)' % (d[18], d[19], d[27]))
    else:
        c = palette_systeme()[d[27]]
        print('fond       : palette n° %d -> rgb%s (si le film utilise la palette système)' % (d[27], c))
    print('tempo      : %d images par seconde' % struct.unpack_from('>H', d, 54)[0])
    v = struct.unpack_from('>H', d, 36)[0]
    print('version    : 0x%x -> Director %s' % (v, next(n for seuil, n in VERSIONS if v >= seuil)))


if __name__ == '__main__':
    main()
