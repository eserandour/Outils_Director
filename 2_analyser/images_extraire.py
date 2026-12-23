#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
images_extraire.py — Enregistre en PNG toutes les images bitmap (BITD) de la distribution.

    python3 -I images_extraire.py dossier_extrait dossier_images

Produit dossier_images/d1_m005_nom.png (distribution 1, membre 5) et affiche pour chaque
image sa taille et son « point d'alignement » (registration point : le point de l'image
qui se place sur les coordonnées du sprite ; voir plus bas).

Enregistre aussi d1_m054_texte.png pour chaque « texte enrichi » (Rich Text, Director 5
et 6) : Director y gardait le texte déjà dessiné, lissé, tel qu'il s'affiche. C'est
l'image exacte à reproduire (voir plus bas, morceau RTE2).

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

En 16 bits, même principe par plans : d'abord tous les octets de poids fort de la ligne,
puis tous les octets de poids faible. Chaque pixel vaut alors 0RRRRRVVVVVBBBBB (5 bits par
composante). Vérifié sur le curseur en étoile de « Scintille ».
En 4 et 2 bits, les pixels sont des n° de palette tassés dans les octets (2 ou 4 par
octet, le premier dans les bits de poids fort). Palettes par défaut : les 16 couleurs et
les 4 gris du Mac (non vérifié sur un film réel : aucune de nos œuvres n'en contient).

LA PALETTE (octets 24-27 du spec, en 8 bits et moins) :
    octets 24-25  distribution de la palette, octets 26-27  n° de la palette
    n° négatif = palette intégrée : -1 Système Mac (par défaut), -3 niveaux de gris ;
                 les autres (-2 arc-en-ciel, -4 pastels, -101 Système Windows...) ne sont
                 pas fournis ici : le programme le signale et prend la palette Mac.
    n° positif = un membre « palette » du film, dont le morceau CLUT contient les couleurs :
                 6 octets par couleur, R, V, B sur 16 bits (on garde l'octet de poids fort).
                 (Lu d'après la structure connue du format, non vérifié sur nos œuvres.)

LES IMAGES JPEG (morceau ediM, Director 8 et suivants) :
    Quand l'auteur a importé une photo en gardant sa compression, Director range le
    fichier JPEG d'origine tel quel dans un morceau ediM (le même nom de morceau sert aussi
    aux sons MP3). Le programme le recopie en .jpg, sans perte. Si l'image a une
    transparence, elle est dans un morceau ALFA : un octet d'opacité par pixel, compressé
    en PackBits ; le programme fabrique alors en plus un .png avec cette transparence.

LE TEXTE ENRICHI DESSINÉ (morceau RTE2) :
    octets 0-1 largeur, 2-3 hauteur, 4-5 profondeur (4 : 16 niveaux de transparence) ;
    puis les lignes, de haut en bas. Dans une ligne :
        00 n      n pixels transparents (00 00 = fin de la ligne)
        0F n      n pixels pleins
        1F r v b  la couleur change (texte de plusieurs couleurs)
        01 à 0E   un pixel à moitié transparent (opacité valeur/15 : le lissage)
    RTE1 contient le texte brut (MacRoman), RTE0 les styles (même codage que XMED).
    Ce format a été établi sur les 48 textes enrichis d'« Au surf ! » : toutes les images
    se décodent exactement à la taille annoncée.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from commun import distributions, table_keyx, fiche, lire, palette_systeme, be

# les 16 couleurs du Mac (palette 4 bits), de l'index 0 (blanc) à 15 (noir)
PALETTE_MAC16 = [(255, 255, 255), (252, 243, 5), (255, 100, 2), (221, 8, 6), (242, 8, 132),
                 (70, 0, 165), (0, 0, 212), (2, 171, 234), (31, 183, 20), (0, 100, 17),
                 (86, 44, 5), (144, 113, 58), (192, 192, 192), (128, 128, 128), (64, 64, 64),
                 (0, 0, 0)]
PALETTE_GRIS4 = [(255, 255, 255), (170, 170, 170), (85, 85, 85), (0, 0, 0)]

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


def palette_de(X, spec, bpp, proprio, membres):
    """Choisit la palette d'une image en 2, 4 ou 8 bits. Renvoie (liste RVB, remarque)."""
    lib, num = be('hh', spec, 24) if len(spec) >= 28 else (0, -1)
    if num > 0:
        cast = membres.get((lib if lib > 0 else 1, num))
        clut = lire(X, proprio.get(cast, {}).get('CLUT', -1), 'CLUT') if cast else None
        if clut:
            p = [(clut[i], clut[i + 2], clut[i + 4]) for i in range(0, len(clut) - 5, 6)]
            return p + [(0, 0, 0)] * (256 - len(p)), 'palette du membre %d' % num
        remarque = 'palette du membre %d introuvable, palette Mac à la place' % num
    elif num == -3:
        n = 1 << bpp
        return [(255 - 255 * i // (n - 1),) * 3 for i in range(n)], 'niveaux de gris'
    elif num in (-1, 0):
        remarque = ''
    else:
        remarque = 'palette intégrée %d non fournie, palette Mac à la place' % num
    if bpp == 4:
        return PALETTE_MAC16, remarque
    if bpp == 2:
        return PALETTE_GRIS4, remarque
    return palette_systeme(), remarque


def decoder(spec, brut, palette=None):
    pitch = be('H', spec, 0)[0] & 0x7fff
    haut, gauche, bas, droite = be('hhhh', spec, 2)
    regv, regh = be('hh', spec, 18)
    bpp = spec[23] if len(spec) > 23 else 1
    w, h = droite - gauche, bas - haut
    if bpp == 32 and pitch < w * 4:
        pitch = w * 4
    u = brut if len(brut) == pitch * h else packbits(brut, pitch * h)
    u = u.ljust(pitch * h, b'\0')
    if bpp in (2, 4, 8):
        pal = np.array(palette or palette_systeme(), np.uint8)
        A = np.frombuffer(u, np.uint8).reshape(h, pitch)
        if bpp < 8:                                                         # dé-tasser
            par = 8 // bpp
            A = np.stack([(A >> (8 - bpp * (k + 1))) & ((1 << bpp) - 1) for k in range(par)], 2).reshape(h, pitch * par)
        im = Image.fromarray(pal[np.minimum(A[:, :w], len(pal) - 1)])
    elif bpp == 16:
        A = np.frombuffer(u[:w * h * 2], np.uint8).reshape(h, 2, w)        # plans fort, faible
        v = (A[:, 0].astype(np.uint16) << 8) | A[:, 1]
        rvb = [((v >> s) & 31) * 255 // 31 for s in (10, 5, 0)]
        im = Image.fromarray(np.stack(rvb, 2).astype(np.uint8))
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


def texte_dessine(brut):
    """Décode un morceau RTE2 (texte enrichi déjà dessiné) en image RVBA."""
    w, h = be('HH', brut, 0)
    px = np.zeros((h, w, 4), np.uint8)
    coul = (0, 0, 0); x = y = 0; i = 6
    def poser(a, n):
        nonlocal x
        if y < h and a:
            px[y, x:min(x + n, w)] = coul + (a * 17,)
        x += n
    while i < len(brut) and y < h:
        v = brut[i]; i += 1
        if v == 0x1F:                              # changement de couleur
            coul = tuple(brut[i:i + 3]); i += 3
        elif v in (0x00, 0x0F):                    # plage de n pixels
            n = brut[i]; i += 1
            if v == 0 and n == 0:
                y += 1; x = 0                      # fin de ligne
            else:
                poser(v, n)
        else:
            poser(v & 15, 1)                       # un pixel lissé
    return Image.fromarray(px, 'RGBA')


def main():
    if len(sys.argv) < 3:
        print(__doc__); sys.exit(1)
    X, S = sys.argv[1], sys.argv[2]
    os.makedirs(S, exist_ok=True)
    proprio = table_keyx(X)
    dists = distributions(X)
    membres = {(d.num, m): cast for d in dists for m, cast in d.membres()}
    for dist in dists:
        nd = dist.num
        for m, cast in dist.membres():
            morceaux = proprio.get(cast, {})
            if 'RTE2' in morceaux:
                t, nom, spec, _ = fiche(X, cast)
                im = texte_dessine(lire(X, morceaux['RTE2'], 'RTE2'))
                f = os.path.join(S, 'd%d_m%03d_texte.png' % (nd, m))
                im.save(f)
                print('d%d m%03d %-20s %4d×%-4d texte enrichi dessiné     -> %s'
                      % (nd, m, nom, im.width, im.height, os.path.basename(f)))
                continue
            # photo gardée en JPEG : morceau ediM ; un BITD peut être annoncé sans être dans le fichier
            sans_pixels = 'BITD' not in morceaux or lire(X, morceaux['BITD'], 'BITD') is None
            jpeg = lire(X, morceaux['ediM'], 'ediM') if 'ediM' in morceaux and sans_pixels else None
            if jpeg and jpeg[:2] == b'\xff\xd8':
                t, nom, spec, _ = fiche(X, cast)
                if t != 1:
                    continue
                propre = ''.join(c if c.isalnum() else '_' for c in nom)[:30]
                f = os.path.join(S, 'd%d_m%03d_%s.jpg' % (nd, m, propre))
                open(f, 'wb').write(jpeg)                  # le JPEG tel quel, sans perte
                im = Image.open(f)
                w, h = im.size
                rx = ry = 0
                if len(spec) >= 22:
                    haut, gauche = be('hh', spec, 2)
                    regv, regh = be('hh', spec, 18)
                    rx, ry = regh - gauche, regv - haut
                remarque = 'JPEG'
                if 'ALFA' in morceaux:                     # + transparence : un PNG en plus
                    a = lire(X, morceaux['ALFA'], 'ALFA')
                    a = a if len(a) == w * h else packbits(a, w * h)
                    if len(a) == w * h:
                        rgba = im.convert('RGB').copy()
                        rgba.putalpha(Image.frombytes('L', (w, h), a))
                        rgba.save(f[:-4] + '.png')
                        remarque = 'JPEG + transparence -> %s' % os.path.basename(f[:-4] + '.png')
                print('d%d m%03d %-20s %4d×%-4d  JPEG   alignement (%d, %d)  -> %s  (%s)'
                      % (nd, m, nom, w, h, rx, ry, os.path.basename(f), remarque))
                continue
            if 'BITD' not in morceaux:
                continue
            t, nom, spec, _ = fiche(X, cast)
            bpp = spec[23] if len(spec) > 23 else 1
            pal, remarque = palette_de(X, spec, bpp, proprio, membres) if bpp <= 8 else (None, '')
            brut = lire(X, morceaux['BITD'], 'BITD')
            if brut is None:
                print('d%d m%03d %-20s pixels absents du fichier (morceau %d)' % (nd, m, nom, morceaux['BITD']))
                continue
            im, (w, h, bpp, rx, ry) = decoder(spec, brut, pal)
            propre = ''.join(c if c.isalnum() else '_' for c in nom)[:30]
            if im is None:
                print('d%d m%03d %-20s %d×%d %d bits : profondeur non gérée' % (nd, m, nom, w, h, bpp))
                continue
            f = os.path.join(S, 'd%d_m%03d_%s.png' % (nd, m, propre))
            im.save(f)
            print('d%d m%03d %-20s %4d×%-4d %2d bits  alignement (%d, %d)  -> %s%s'
                  % (nd, m, nom, w, h, bpp, rx, ry, os.path.basename(f), '  (%s)' % remarque if remarque else ''))


if __name__ == '__main__':
    main()
