#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
images_extraire.py — Enregistre en PNG toutes les images bitmap (BITD) de la distribution.

    python3 -I images_extraire.py dossier_extrait dossier_images

Produit dossier_images/d1_m005_nom.png (distribution 1, membre 5) et affiche pour chaque
image sa taille et son « point d'alignement » (registration point : le point de l'image
qui se place sur les coordonnées du sprite ; voir plus bas).

----------------------------------------------------------------------------------
COMMENT UNE IMAGE EST STOCKÉE
----------------------------------------------------------------------------------
Le « spec » de la fiche CASt donne :
    octets 0-1    largeur d'une ligne en octets (« pitch », le bit 0x8000 est un drapeau)
    octets 2-9    rectangle : haut, gauche, bas, droite
    octets 18-21  point d'alignement : vertical, horizontal (dans le même repère)
    octet 23      profondeur : 1, 2, 4, 8, 16 ou 32 bits par pixel
    octets 24-27  la palette utilisée (négatif = palette système)

Le morceau BITD contient les pixels, ligne par ligne, généralement compressés en
« PackBits » (le RLE des Mac) : un octet c < 128 veut dire « copier les c+1 octets
suivants », un octet c >= 128 veut dire « répéter l'octet suivant 257-c fois ».
Si la taille est déjà égale à pitch × hauteur, l'image n'est pas compressée.

En 32 bits, chaque ligne est rangée par plans : d'abord tous les A (transparence) de la
ligne, puis tous les R, tous les G, tous les B.
En 8 bits, chaque octet est un numéro de couleur dans la palette (système Mac par défaut ;
si le film utilise sa propre palette — membre de type « palette » — les couleurs seront
fausses : il faut alors lire ce membre, morceau CLUT).

Limites : 8 et 32 bits sont gérés (c'est ce que nos œuvres utilisaient) ; 1 bit est géré
en noir et blanc ; 16 bits et 2/4 bits ne le sont pas.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from commun import distributions, table_keyx, fiche, lire, palette_systeme, be

try:
    import numpy as np
    from PIL import Image
except ImportError:
    sys.exit('Il faut numpy et Pillow :  pip install numpy pillow')


def packbits(d, taille):
    """Décompresse le RLE PackBits jusqu'à obtenir « taille » octets."""
    o = bytearray(); i = 0
    while i < len(d) and len(o) < taille:
        c = d[i]; i += 1
        if c < 128:
            o += d[i:i + c + 1]; i += c + 1
        else:
            o += bytes([d[i]]) * (257 - c); i += 1
    return bytes(o)


def decoder(spec, brut):
    pitch = be('H', spec, 0)[0] & 0x7fff
    haut, gauche, bas, droite = be('hhhh', spec, 2)
    regv, regh = be('hh', spec, 18)
    bpp = spec[23] if len(spec) > 23 else 1
    w, h = droite - gauche, bas - haut
    if bpp == 32 and pitch < w * 4:
        pitch = w * 4
    u = brut if len(brut) == pitch * h else packbits(brut, pitch * h)
    u = u.ljust(pitch * h, b'\0')
    if bpp == 8:
        pal = np.array(palette_systeme(), np.uint8)
        A = np.frombuffer(u, np.uint8).reshape(h, pitch)[:, :w]
        im = Image.fromarray(pal[A])
    elif bpp == 32:
        A = np.frombuffer(u[:w * h * 4], np.uint8).reshape(h, 4, w)       # plans A, R, G, B
        im = Image.fromarray(np.stack([A[:, 1], A[:, 2], A[:, 3], A[:, 0]], 2), 'RGBA')
        if (A[:, 0] == 0).all() or (A[:, 0] == 255).all():
            im = im.convert('RGB')                                          # pas de vraie transparence
    elif bpp == 1:
        bits = np.unpackbits(np.frombuffer(u, np.uint8)).reshape(h, pitch * 8)[:, :w]
        im = Image.fromarray(((1 - bits) * 255).astype(np.uint8))           # 1 = noir
    else:
        return None, (w, h, bpp, 0, 0)
    return im, (w, h, bpp, regh - gauche, regv - haut)


def main():
    if len(sys.argv) < 3:
        print(__doc__); sys.exit(1)
    X, S = sys.argv[1], sys.argv[2]
    os.makedirs(S, exist_ok=True)
    proprio = table_keyx(X)
    for nd, (_, cases) in enumerate(distributions(X), 1):
        for m, cast in enumerate(cases, 1):
            if not cast or 'BITD' not in proprio.get(cast, {}):
                continue
            t, nom, spec, _ = fiche(X, cast)
            im, (w, h, bpp, rx, ry) = decoder(spec, lire(X, proprio[cast]['BITD'], 'BITD'))
            propre = ''.join(c if c.isalnum() else '_' for c in nom)[:30]
            if im is None:
                print('d%d m%03d %-20s %d×%d %d bits : profondeur non gérée' % (nd, m, nom, w, h, bpp))
                continue
            f = os.path.join(S, 'd%d_m%03d_%s.png' % (nd, m, propre))
            im.save(f)
            print('d%d m%03d %-20s %4d×%-4d %2d bits  alignement (%d, %d)  -> %s'
                  % (nd, m, nom, w, h, bpp, rx, ry, os.path.basename(f)))


if __name__ == '__main__':
    main()
