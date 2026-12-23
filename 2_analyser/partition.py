#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
partition.py — Décode la partition (score) : ce qui change à chaque image du film.

    python3 -I partition.py dossier_extrait [nombre_de_pistes]   > partition.txt

Les « boucles » (film loops : de petites partitions rangées dans un membre, morceau SCVW)
sont décodées à la suite, de la même façon, chacune sous le nom de son membre.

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
COMMENT LA PARTITION EST STOCKÉE (morceau VWSC, Director 5 et suivants)
----------------------------------------------------------------------------------
Le morceau commence par une table de « entrées ». L'entrée n° 1 est la partition elle-même ;
les suivantes décrivent les comportements attachés aux sprites.
La partition est une suite d'images ; chaque image n'enregistre que ce qui a CHANGÉ par
rapport à la précédente : une liste de (longueur, position, octets à recopier). On
reconstruit donc chaque image en partant de la précédente (c'est le « tampon » buf).

Director 7 et suivants — une image = une suite de fiches de 48 octets :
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

Director 5 et 6 — les fiches font 24 octets au lieu de 48 (on le lit dans l'en-tête) ;
l'ordre est le même : 6 pistes spéciales (script, tempo, transition, son 2, son 1,
palette), puis les sprites, dont les 24 premiers octets ont la même disposition. Seules
les couleurs RVB (octets 24-27) n'existent pas : les couleurs sont des n° de palette.
Dans ces versions, le nombre d'images de l'en-tête peut valoir 0 : on lit alors les images
jusqu'à la fin de l'entrée.
Vérifié sur un film Director 6 (« Au surf ! ») : les membres, positions, transitions et
repères concordent avec l'inventaire et avec le film.
"""
import sys, os, json, struct, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from commun import table_keyx, distributions

ENCRES = {0: 'copie', 1: 'transparent', 2: 'inverse', 3: 'fantôme', 4: 'non copie', 5: 'non transparent',
          6: 'non inverse', 7: 'non fantôme', 8: 'cache (matte)', 9: 'masque', 32: 'fondu (blend)',
          33: 'addition limitée', 34: 'addition', 35: 'soustraction limitée', 36: 'fond transparent',
          37: 'plus clair', 38: 'soustraction', 39: 'plus sombre', 40: 'éclaircir', 41: 'assombrir'}


def decoder(d, nb_pistes=150):
    """Décode un morceau VWSC ou SCVW. Renvoie (lignes, images brutes, résumé)."""
    def be(fmt, o, b=None):
        return struct.unpack_from('>' + fmt, d if b is None else b, o)

    # --- la table des entrées
    n = be('I', 12)[0]
    pos = [be('I', 24 + 4 * i)[0] for i in range(n + 1)]
    base = 24 + 4 * (n + 1)
    entree = lambda i: d[base + pos[i]:base + pos[i + 1]] if i + 1 < len(pos) else b''

    # --- l'entrée 1 : la partition
    _, debut, nb_images, _, taille_fiche, nb_fiches, _ = be('IIIHHHH', base)
    fin = base + pos[1] if len(pos) > 1 and pos[1] else len(d)
    ancien = taille_fiche < 48                   # Director 5 / 6 : fiches de 24 octets
    buf = bytearray(nb_fiches * taille_fiche)
    p = base + debut
    images = []
    while (len(images) < nb_images) if nb_images else (p + 2 <= fin):
        taille = be('H', p)[0]
        if taille < 2:
            break
        q = p + 2
        while q < p + taille:                  # (longueur, position, octets)
            lg, off = be('HH', q); q += 4
            buf[off:off + lg] = d[q:q + lg]; q += lg
        images.append(bytes(buf))
        p += taille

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
    T = taille_fiche                           # 48 octets (D7 et +) ou 24 (D5, D6)
    for num, b in enumerate(images, 1):
        cur = {}
        for nom, k in (('S', 0), ('Tr', 2)):  # pistes spéciales n° 0 et 2
            lib, mem = be('HH', k * T, b)
            if mem:
                cur[nom] = '%s=%d:%d' % (nom, lib, mem)
        for nom, k in (('tempo', 1), ('son2', 3), ('son1', 4), ('palette', 5)):
            o = k * T
            if nom != 'tempo' and not be('H', o + 2, b)[0]:
                continue                       # son ou palette sans membre
            if any(b[o:o + min(T, 24)]):
                cur[nom] = '%s:%s' % (nom, b[o:o + min(T, 24)].hex())
        for ch in range(1, nb_pistes + 1):
            o = 6 * T + T * (ch - 1)
            r = b[o:o + T]
            if len(r) < T:
                break
            lib, mem = be('hH', 4, r)        # distribution -1 : celle du film (boucles)
            if not mem:
                continue
            y, x, h, w = be('hhhh', 12, r)
            drap = r[20] if T >= 48 else 0     # couleurs RVB : Director 7 et +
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
    resume = '%d images, %d fiches de %d octets par image%s' % (
        len(images), nb_fiches, taille_fiche, ' (format Director 5/6)' if ancien else '')
    return sortie, images, resume


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    X = sys.argv[1]
    nb_pistes = int(sys.argv[2]) if len(sys.argv) > 2 else 150
    f = glob.glob(os.path.join(X, '*_VWSC.bin'))
    if not f:
        # une distribution externe (.cst, .cxt) n'a pas de partition : ce n'est pas une erreur
        print('Pas de partition (VWSC) : ce fichier est sans doute une distribution externe (.cst, .cxt).')
        return
    sortie, images, resume = decoder(open(f[0], 'rb').read(), nb_pistes)
    json.dump([im.hex() for im in images], open(os.path.join(os.path.dirname(X.rstrip('/')) or '.', 'frames.json'), 'w'))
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
    print(resume, file=sys.stderr)

    # --- les boucles (film loops) : morceaux SCVW, rangés dans un membre
    try:
        proprio = table_keyx(X)
        quel = {}
        for dist in distributions(X):
            for m, cast in dist.membres():
                if 'SCVW' in proprio.get(cast, {}):
                    quel[proprio[cast]['SCVW']] = (dist.num, m)
    except Exception:
        quel = {}
    for g in sorted(glob.glob(os.path.join(X, '*_SCVW.bin'))):
        num = int(os.path.basename(g).split('_')[0])
        lib, m = quel.get(num, (0, 0))
        try:
            s, _, r = decoder(open(g, 'rb').read(), nb_pistes)
        except Exception as e:
            print('\n=== boucle (morceau %d) : illisible (%s)' % (num, e)); continue
        print('\n=== boucle : membre %d de la distribution %d (morceau %d) — %s' % (m, lib, num, r))
        print('\n'.join(s))


if __name__ == '__main__':
    main()
