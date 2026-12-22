#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
partition.py — Décode la partition (score) : ce qui change à chaque image du film.

    python3 -I partition.py dossier_extrait [nombre_de_pistes]   > partition.txt

Pour chaque image où quelque chose change, une ligne :

    105 S=1:3 | Tr=1:17 | 5:1:71 copie@-2,5 802x675 fg(153, 204, 255) bg0 | 8:1:16 fond transparent@1,-1 ...
     |    |       |        |  | |    |       |          |
     |    |       |        |  | |    |       |          couleur de premier plan (RVB, ou n° de palette)
     |    |       |        |  | |    |       taille du sprite
     |    |       |        |  | |    position (gauche, haut) sur la scène
     |    |       |        |  | encre (ink)
     |    |       |        |  membre 71 ...
     |    |       |        |  ... de la distribution 1
     |    |       |        piste (channel) 5
     |    |       transition : membre 17 de la distribution 1
     |    script d'image (frame script) : membre 3 de la distribution 1
     n° de l'image

« -5 » veut dire « la piste 5 se vide ». Les comportements (behaviors) attachés à un sprite
sont listés entre crochets : [(1, 74, '')] = membre 74 de la distribution 1, sans paramètre.
Le programme écrit aussi frames.json (les octets bruts de chaque image, en hexadécimal) à
côté du dossier extrait, pour ceux qui veulent aller plus loin, et affiche les repères
(labels) : les noms donnés à certaines images (« go "TELE" »).

----------------------------------------------------------------------------------
COMMENT LA PARTITION EST STOCKÉE (morceau VWSC, Director 7 et suivants ;
les films Director 6 et antérieurs ont une autre structure, non gérée ici)
----------------------------------------------------------------------------------
Le morceau commence par une table de « entrées ». L'entrée n° 1 est la partition elle-même ;
les suivantes décrivent les comportements attachés aux sprites.
La partition est une suite d'images ; chaque image n'enregistre que ce qui a CHANGÉ par
rapport à la précédente : une liste de (longueur, position, octets à recopier). On
reconstruit donc chaque image en partant de la précédente (c'est le « tampon » buf).

Une image = une suite de fiches de 48 octets :
    fiches 0 à 5 : les pistes spéciales
        0  script d'image (n° de distribution, n° de membre)
        1  tempo        2  transition (distribution, membre)
        3  son 2        4  son 1         5  palette
    fiches 6 et suivantes : les pistes de sprites 1, 2, 3...
Une fiche de sprite :
    octet 1       encre (6 bits du bas)
    octets 2, 3   couleurs de premier plan / de fond (n° de palette)
    octets 4-7    distribution, membre
    octets 8-11   n° de l'entrée qui liste les comportements (0 = aucun)
    octets 12-19  haut, gauche, hauteur, largeur
    octet 20      drapeaux : 0x10 = couleur de premier plan en RVB, 0x20 = fond en RVB
                  (le R est alors l'octet 2 ou 3, le V et le B les octets 24/26 ou 25/27)
    octet 21      « blend » : opacité = (255 - valeur) / 255
"""
import sys, os, json, struct, glob

ENCRES = {0: 'copie', 1: 'transparent', 2: 'inverse', 3: 'fantôme', 4: 'non copie', 5: 'non transparent',
          6: 'non inverse', 7: 'non fantôme', 8: 'cache (matte)', 9: 'masque', 32: 'fondu (blend)',
          33: 'addition limitée', 34: 'addition', 35: 'soustraction limitée', 36: 'fond transparent',
          37: 'plus clair', 38: 'soustraction', 39: 'plus sombre', 40: 'éclaircir', 41: 'assombrir'}


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    X = sys.argv[1]
    nb_pistes = int(sys.argv[2]) if len(sys.argv) > 2 else 150
    f = glob.glob(os.path.join(X, '*_VWSC.bin'))
    if not f:
        sys.exit('Pas de partition (VWSC) dans ' + X)
    d = open(f[0], 'rb').read()

    def be(fmt, o, b=None):
        return struct.unpack_from('>' + fmt, d if b is None else b, o)

    # --- la table des entrées
    n = be('I', 12)[0]
    pos = [be('I', 24 + 4 * i)[0] for i in range(n + 1)]
    base = 24 + 4 * (n + 1)
    entree = lambda i: d[base + pos[i]:base + pos[i + 1]]

    # --- l'entrée 1 : la partition
    _, debut, nb_images, _, taille_fiche, nb_fiches, _ = be('IIIHHHH', base)
    buf = bytearray(nb_fiches * taille_fiche)
    p = base + debut
    images = []
    for _ in range(nb_images):
        taille = be('H', p)[0]
        q = p + 2
        while q < p + taille:                  # (longueur, position, octets)
            lg, off = be('HH', q); q += 4
            buf[off:off + lg] = d[q:q + lg]; q += lg
        images.append(bytes(buf))
        p += taille
    json.dump([im.hex() for im in images], open(os.path.join(os.path.dirname(X.rstrip('/')) or '.', 'frames.json'), 'w'))

    def comportements(idx):
        if not idx:
            return ''
        e = entree(idx + 1)
        liste = []
        for k in range(0, len(e) - 7, 8):
            lib, mem, ip = be('HHI', k, e)
            liste.append((lib, mem, entree(ip).decode('latin1')[:100] if ip else ''))
        return ' ' + str(liste) if liste else ''

    sortie, avant = [], {}
    for num, b in enumerate(images, 1):
        cur = {}
        lib, mem = be('HH', 0, b)
        if mem:
            cur['S'] = 'S=%d:%d' % (lib, mem)
        lib, mem = be('HH', 96, b)
        if mem:
            cur['Tr'] = 'Tr=%d:%d' % (lib, mem)
        for o, nom in ((48, 'tempo'), (144, 'son2'), (192, 'son1'), (240, 'palette')):
            if any(b[o:o + 24]):
                cur[nom] = '%s:%s' % (nom, b[o:o + 24].hex())
        for ch in range(1, nb_pistes + 1):
            o = 288 + 48 * (ch - 1)
            r = b[o:o + 48]
            if len(r) < 48:
                break
            lib, mem = be('HH', 4, r)
            if not mem:
                continue
            y, x, h, w = be('hhhh', 12, r)
            drap = r[20]
            fg = (r[2], r[24], r[26]) if drap & 0x10 else r[2]
            bg = (r[3], r[25], r[27]) if drap & 0x20 else r[3]
            encre = ENCRES.get(r[1] & 0x3f, 'encre %d' % (r[1] & 0x3f))
            opac = '' if r[21] == 0 else ' opacité %d%%' % round(100 * (255 - r[21]) / 255)
            cur[ch] = '%d:%d:%d %s@%d,%d %dx%d fg%s bg%s%s%s' % (
                ch, lib, mem, encre, x, y, w, h, fg, bg, opac, comportements(be('I', 8, r)[0]))
        diff = [v for k, v in cur.items() if avant.get(k) != v] + ['-%s' % k for k in avant if k not in cur]
        if diff:
            sortie.append('%d %s' % (num, ' | '.join(diff)))
        avant = cur
    print('\n'.join(sortie))

    # --- les repères (VWLB) : n° d'image + nom
    lb = glob.glob(os.path.join(X, '*_VWLB.bin'))
    if lb:
        v = open(lb[0], 'rb').read()
        nl = struct.unpack_from('>H', v, 0)[0]
        of = [struct.unpack_from('>HH', v, 2 + 4 * i) for i in range(nl + 1)]
        b0 = 2 + 4 * (nl + 1)
        reperes = [(of[i][0], v[b0 + of[i][1]:b0 + of[i + 1][1]].decode('mac_roman')) for i in range(nl)]
        print('\nrepères :', reperes)
    print('%d images, %d fiches de %d octets par image' % (nb_images, nb_fiches, taille_fiche), file=sys.stderr)


if __name__ == '__main__':
    main()
