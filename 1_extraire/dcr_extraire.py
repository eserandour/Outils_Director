#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
dcr_extraire.py — Ouvre un film Director (.dcr, .dxr, .dir, .cct) et range chacune
de ses « ressources » dans un fichier séparé.

    python3 -I dcr_extraire.py film.dcr dossier_sortie

Résultat : dossier_sortie/0003_KEYx.bin, 0004_CASt.bin, 0591_XMED.bin, ...
Le nom de chaque fichier = numéro de la ressource (sur 4 chiffres) + son type (4 lettres).

----------------------------------------------------------------------------------
CE QU'IL FAUT SAVOIR SUR LE FORMAT (en résumé)
----------------------------------------------------------------------------------
Un film Director est un conteneur RIFF, comme un .wav ou un .avi : une suite de
« morceaux » (chunks), chacun repéré par un code de 4 lettres (FourCC) :
    CASt  = la fiche d'un membre de la distribution (cast member)
    STXT / XMED = le texte d'un membre texte (ancien / nouveau format)
    BITD  = une image bitmap          snd , ediM = un son
    Lscr  = un script Lingo compilé   Lnam = la table des noms utilisés par les scripts
    VWSC  = la partition (score)      DRCF = les réglages du film (taille de la scène, tempo...)
    KEYx  = la table « quel morceau appartient à quel membre »
    CASx  = la liste des membres d'une distribution (cast) dans l'ordre

Deux familles de fichiers :
  1. Les fichiers « normaux » (.dir non protégé, .dxr protégé) : RIFX + table des morceaux
     (imap -> mmap). Les morceaux sont lisibles directement.
  2. Les fichiers « afterburned » (.dcr = Shockwave, .cct) : tout est compressé avec zlib
     pour le Web. On y trouve, dans l'ordre :
        Fver  la version
        Fcdr  la table des compresseurs (zlib, sons...)
        ABMP  la carte des ressources (numéro, position, taille compressée/décompressée, type)
        FGEI  le début des données ; la ressource n°2 (ILS = « initial load segment »)
              regroupe les petites ressources chargées au démarrage.

Les nombres sont écrits en « big-endian » (fichiers faits sur Mac : RIFX) ou en
« little-endian » (fichiers faits sur PC : XFIR = RIFX à l'envers). On le détecte
grâce aux 4 premiers octets.

Les nombres de la carte ABMP sont des « varints » : chaque octet donne 7 bits du
nombre ; tant que le bit de poids fort (0x80) vaut 1, le nombre continue.

D'après la documentation du format établie par le projet ProjectorRays
(https://github.com/ProjectorRays/ProjectorRays) et par ScummVM.
"""
import sys, zlib, struct, os


class Lecteur:
    """Petit curseur qui avance dans un bloc d'octets."""

    def __init__(self, data, petit_boutiste=False, pos=0):
        self.d = data          # les octets
        self.p = pos           # la position courante
        self.le = petit_boutiste

    def u32(self):
        """Lit un entier non signé de 4 octets."""
        v = struct.unpack_from('<I' if self.le else '>I', self.d, self.p)[0]
        self.p += 4
        return v

    def fourcc(self):
        """Lit un code de 4 lettres (retourné si le fichier est en XFIR)."""
        s = self.d[self.p:self.p + 4]
        self.p += 4
        return (s[::-1] if self.le else s).decode('latin1')

    def varint(self):
        """Lit un « varint » : 7 bits utiles par octet, le bit 0x80 dit « la suite arrive »."""
        v = 0
        while True:
            b = self.d[self.p]
            self.p += 1
            v = (v << 7) | (b & 0x7f)
            if not b & 0x80:
                return v


def nom_fichier(num, tag):
    # « snd » se termine par une espace, « Lctx » / « LctX » diffèrent par la casse ;
    # « *» n'est pas permis dans un nom de fichier Windows : on le remplace par « x ».
    return "%04d_%s.bin" % (num, tag.strip().replace('*', 'x'))


def extraire_afterburned(data, le, sortie):
    """Fichiers .dcr / .cct (compressés pour Shockwave)."""
    L = Lecteur(data, le, 4)
    L.u32()                                  # taille totale du fichier
    codec = L.fourcc()                       # FGDM (film) ou FGDC (distribution externe)
    print('type :', codec)

    # --- Fver : la version de Director qui a produit le fichier
    assert L.fourcc() == 'Fver'
    n = L.varint(); debut = L.p
    version = L.varint()
    print('version du format :', hex(version))
    L.p = debut + n

    # --- Fcdr : table des compresseurs (on n'en a pas besoin : zlib partout)
    assert L.fourcc() == 'Fcdr'
    n = L.varint(); L.p += n

    # --- ABMP : la carte des ressources, elle-même compressée
    assert L.fourcc() == 'ABMP'
    n = L.varint(); fin = L.p + n
    L.varint()                               # inconnu
    L.varint()                               # taille décompressée
    carte = Lecteur(zlib.decompress(data[L.p:fin]))
    L.p = fin
    carte.varint(); carte.varint()           # deux champs inconnus
    nb = carte.varint()
    ressources = {}
    for _ in range(nb):
        num = carte.varint()                 # numéro de la ressource
        pos = carte.varint()                 # position, relative au début des données
        tc = carte.varint()                  # taille compressée
        td = carte.varint()                  # taille décompressée
        carte.varint()                       # type de compression
        tag = carte.d[carte.p:carte.p + 4]
        carte.p += 4
        tag = (tag[::-1] if le else tag).decode('latin1')
        if pos >= 2 ** 31:                   # -1 codé en non signé = « dans l'ILS »
            pos -= 2 ** 32
        ressources[num] = dict(tag=tag, pos=pos, tc=tc, td=td)

    # --- FGEI : ici commencent les données
    assert L.fourcc() == 'FGEI'
    L.varint()
    base = L.p

    # La ressource n°2 (ILS) contient, à la suite, plusieurs petites ressources :
    # [numéro en varint][données de la taille annoncée dans ABMP]...
    ils = Lecteur(zlib.decompress(data[base:base + ressources[2]['tc']]))
    dans_ils = {}
    while ils.p < len(ils.d):
        num = ils.varint()
        t = ressources[num]['tc']
        dans_ils[num] = ils.d[ils.p:ils.p + t]
        ils.p += t

    os.makedirs(sortie, exist_ok=True)
    for num, r in sorted(ressources.items()):
        if num in dans_ils:
            octets = dans_ils[num]
        elif r['pos'] >= 0:
            brut = data[base + r['pos']: base + r['pos'] + r['tc']]
            try:
                # compressée seulement si les deux tailles diffèrent
                octets = zlib.decompress(brut) if r['tc'] != r['td'] else brut
            except zlib.error:
                octets = brut                # certains sons sont stockés tels quels
        else:
            continue
        open(os.path.join(sortie, nom_fichier(num, r['tag'])), 'wb').write(octets)
        print('%5d %s  %8d octets%s' % (num, r['tag'], len(octets), '  (ILS)' if num in dans_ils else ''))


def extraire_normal(data, le, sortie):
    """Fichiers .dir / .dxr non compressés : RIFX -> imap -> mmap.
    (Écrit d'après la documentation du format ; nos œuvres étaient toutes en .dcr,
    cette partie a donc moins servi.)"""
    L = Lecteur(data, le, 12)
    assert L.fourcc() == 'imap'
    L.u32()                                  # taille du morceau imap
    L.u32()                                  # nombre de cartes (1)
    pos_mmap = L.u32()
    L.p = pos_mmap
    assert L.fourcc() == 'mmap'
    L.u32()
    t_entete = struct.unpack_from('<H' if le else '>H', data, L.p)[0]
    t_entree = struct.unpack_from('<H' if le else '>H', data, L.p + 2)[0]
    L.p += 4
    L.u32()                                  # nombre maximal d'entrées
    nb = L.u32()                             # nombre d'entrées utilisées
    L.p = pos_mmap + 8 + t_entete
    os.makedirs(sortie, exist_ok=True)
    for num in range(nb):
        e = Lecteur(data, le, L.p + num * t_entree)
        tag = e.fourcc(); taille = e.u32(); pos = e.u32()
        if tag in ('free', 'junk') or pos == 0:
            continue
        # à la position indiquée on retrouve [tag][taille][données]
        octets = data[pos + 8: pos + 8 + taille]
        open(os.path.join(sortie, nom_fichier(num, tag)), 'wb').write(octets)
        print('%5d %s  %8d octets' % (num, tag, taille))


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    data = open(sys.argv[1], 'rb').read()
    entete = data[0:4].decode('latin1')
    if entete not in ('RIFX', 'XFIR'):
        sys.exit("Ce n'est pas un fichier Director (en-tête %r)" % entete)
    le = entete == 'XFIR'                    # XFIR = fichier fait sur PC, petit-boutiste
    print('en-tête :', entete, '(petit-boutiste)' if le else '(gros-boutiste)')
    codec = Lecteur(data, le, 8).fourcc()
    if codec in ('FGDM', 'FGDC'):
        extraire_afterburned(data, le, sys.argv[2])
    else:
        print('type :', codec, '(fichier non compressé)')
        extraire_normal(data, le, sys.argv[2])


if __name__ == '__main__':
    main()
