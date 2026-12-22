#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
xmed_voir.py — Affiche, de façon lisible, le contenu d'un membre texte (morceau XMED) :
son texte, ses polices et ses « styles » (taille, couleur, espacement des lettres...).

    python3 -I xmed_voir.py dossier_extrait/0591_XMED.bin
    python3 -I xmed_voir.py dossier_extrait/0591_XMED.bin --brut     (en plus : les sections brutes)

Exemple de sortie (crédit de « Si l'art... ») :
    boîte      : 313 × 11      fond du membre : (0, 0, 0)
    polices    : 1 Geneva, 2 Arial, 3 Times New Roman
    styles     :  n°  taille  police            style       couleur          espacement
                   7     10   Times New Roman   gras ital.  (187, 187, 187)       1
    texte      : [7]ph.castellin/Akenaton prod.        <- [7] : le style n° 7 commence ici
    paragraphe : centre

----------------------------------------------------------------------------------
CE QUE L'ON SAIT DU FORMAT XMED (texte des Director 7 et suivants)
----------------------------------------------------------------------------------
Director n'a jamais publié ce format. On sait aujourd'hui que c'est celui du moteur de
texte « Paige » (de la société DataPak), que Director utilisait pour ses textes : des
nombres écrits en hexadécimal, en clair, précédés de petits octets de contrôle. Le
codage est expliqué dans commun.py (classe LecteurPaige), et l'ordre des champs d'un
style dans la fonction styles_paige.

Le fichier est découpé en SECTIONS. Chacune commence par 20 caractères :
    4 chiffres hexa   le n° de la section
    8 chiffres hexa   sa longueur
    8 chiffres hexa   le nombre d'éléments qu'elle contient
Sections utiles :
    0000  l'en-tête : version du format, taille de la boîte, couleur de fond...
    0002  le texte : <longueur>,<texte>   (\\r = retour à la ligne)
    0004  les changements de style : couples (position dans le texte, n° de style)
    0005  les changements de paragraphe (alignement...)
    0006  la liste des styles : police, taille, couleur, espacement, gras, italique...
    0007  les réglages des paragraphes (alignement)
    0008  la table des polices (« Geneva », « Arial »...)

Dans un style, la police est un n° dans la table 0008. Geneva, la police du système,
figure presque toujours en tête de la table : c'est la police d'un style « vierge », pas
forcément celle du texte. La taille est celle en points (12 points s'affichent sur à peu
près 12 pixels de haut de corps). L'espacement est le nombre de pixels ajoutés entre les
lettres (charSpacing).

Ce que l'on a vérifié, en comparant avec ce que montrait le vrai lecteur :
    - polices : Tahoma (« Patience »), Arial (« Fondu au noir »), Times New Roman
      (« FIAT ! »), Times New Roman et Arial (« Si l'art... ») ;
    - tailles, couleurs, espacements et italiques des textes de « Si l'art... » ;
    - le gras du titre de « Si l'art... ».
Une police absente de la machine (Apple Chancery sur un PC, par exemple) est remplacée
par le lecteur : il faut alors regarder une capture pour savoir laquelle il prenait.

La taille de la boîte et la couleur de fond (section 0000) et l'alignement (section
0007 : 1 = centré, 3 = gauche) viennent, eux, de l'observation.

Pourquoi la couleur de fond compte : avec l'encre « copie », Director « colorise » le
texte avec les couleurs du sprite (noir -> couleur de premier plan, blanc -> couleur de
fond, autre couleur -> OU binaire avec la couleur de premier plan). Un même texte peut
donc s'afficher sur fond noir ou sur fond coloré selon le sprite.
"""
import sys, os, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from commun import analyser_xmed, sections_xmed, champs_xmed

NOMS = {'0000': 'en-tête', '0001': 'paragraphes (réglages)', '0002': 'texte',
        '0004': 'changements de style (position, n° de style)', '0005': 'changements de paragraphe',
        '0006': 'styles (taille, couleur, espacement)', '0007': 'réglages de paragraphe',
        '0008': 'polices'}


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    octets = open(sys.argv[1], 'rb').read()
    x = analyser_xmed(octets)
    print('boîte      : %d × %d      fond du membre : %s' % (x['boite'] + (x['fond'],)))
    print('polices    : ' + ', '.join('%d %s' % (i, p) for i, p in enumerate(x['polices'], 1)))
    utilises = sorted(set(n for _, n in x['runs']))
    print('styles     :  n°  taille  police            style       couleur          espacement   (seulement ceux utilisés)')
    for n in utilises:
        if n >= len(x['styles']):
            continue
        st = x['styles'][n]
        genre = ' '.join(m for m, oui in (('gras', st['gras']), ('ital.', st['italique']), ('soul.', st['souligne'])) if oui) or 'normal'
        print('              %2d  %5g   %-17s %-11s %-16s %6g' % (n, st['taille'], st['nom_police'][:17], genre, st['couleur'], st['espacement']))
    # le texte, avec la marque [n] là où commence le style n
    t, marques = x['texte'], dict(x['runs'])
    morceaux = []
    for i, c in enumerate(t):
        if i in marques:
            morceaux.append('[%d]' % marques[i])
        morceaux.append('\n             ' if c == '\r' else c)
    print('texte      : ' + ''.join(morceaux))
    alignements = [x['paras'][n] if n < len(x['paras']) else '?' for _, n in x['par_runs'][:-1] or x['par_runs']]
    print('paragraphe : ' + ', '.join(alignements))
    if '--brut' in sys.argv:
        for num, (b, nb) in sorted(sections_xmed(octets).items()):
            print('-' * 70)
            print('section %s  %s  (%d octets, %d éléments)' % (num, NOMS.get(num, ''), len(b), nb))
            print('   ' + ' '.join(champs_xmed(b))[:600])


if __name__ == '__main__':
    main()
