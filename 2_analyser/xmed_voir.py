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
    styles     :  n°  taille  police            couleur          espacement
                   6    10    3 Times New Roman (187, 187, 187)       6
                   7    10    3 Times New Roman (187, 187, 187)       1
    texte      : [7]ph.castellin/Akenaton prod.        <- [7] : le style n° 7 commence ici
    paragraphe : centre

----------------------------------------------------------------------------------
CE QUE L'ON SAIT DU FORMAT XMED (texte des Director 7 et suivants)
----------------------------------------------------------------------------------
Le format n'a jamais été publié. Ce qui suit vient de l'observation de nos fichiers,
en comparant avec ce que montrait le vrai lecteur. C'est un format « texte » : les
nombres sont écrits en hexadécimal, en clair, séparés par de petits octets de contrôle
(\\x01, \\x02, \\x03, \\x81, \\x82...).

Il est découpé en SECTIONS. Chacune commence par 20 caractères :
    4 chiffres hexa   le n° de la section
    8 chiffres hexa   sa longueur
    8 chiffres hexa   le nombre d'éléments qu'elle contient
Sections utiles :
    0002  le texte : <longueur>,<texte>   (\\r = retour à la ligne)
    0004  les changements de style : couples (position dans le texte, n° de style)
    0005  les changements de paragraphe (alignement...)
    0006  la liste des styles
    0008  la table des polices (« 40,Geneva », « 40,Arial »...)

Dans un style (section 0006), on a reconnu :
    - la taille en points, en hexa : C = 12, 18 = 24, 96 = 150 ; elle apparaît deux fois,
      la seconde suivie de 0000 (« C0000 ») ;
    - la couleur des lettres, sous la forme « BB00 » (gris 0xBB) ou « FF00 CC00 0 »
      (rouge FF, vert CC, bleu 0) : chaque composante est écrite sur 16 bits ;
    - l'espacement des lettres (charSpacing) en 16.16 : « 60000 » = 6 pixels,
      « 10000 » = 1 pixel, « -10000 » = -1 ;
    - un premier nombre qui contient le style : 1 = normal, 2 = italique (vérifié sur nos
      textes ; gras et souligné non vérifiés) ;
    - parfois, juste avant l'espacement, le n° de la police dans la section 0008
      (1 = la première) ; absent = police par défaut, affichée « ? ».
      ATTENTION : c'est le cas le plus fréquent, et cette police par défaut n'est PAS
      forcément la première de la table (Geneva y figure presque toujours, comme police
      du système). Sur « Patience », « Fondu au noir » et « FIAT ! », le vrai lecteur
      affiche Tahoma, Arial, Times : une autre police de la table. Où Director range ce
      choix n'a pas été trouvé ; il faut le vérifier sur une capture (4_mesurer).
Exemple (crédit de « Si l'art... ») : « 2 0 A 2 1 0 BB00 0 FFFF 0 A0000 0 3 0 10000 »
    = italique, 10 points, gris BB, police n° 3 (Times New Roman), espacement 1.
Les styles sont numérotés dans l'ordre de la section 0006 ; la section 0004 dit lequel
s'applique à partir de quel caractère (« 0 7 » = style n° 7 dès le début).
Ces repères suffisent souvent ; pour le reste, comparez avec une capture du vrai lecteur
(outils du dossier 3 et 4).

Le décodage lui-même est dans commun.py (fonction analyser_xmed) : les styles sont des
enregistrements de longueur fixe (77 champs) ; les champs utiles sont la taille (n° 3), la
couleur (n° 9 à 11), la police (n° 20) et l'espacement (n° 23). La section 0000 donne la
taille de la boîte (champs 28 et 29) et la couleur de fond du membre (champs 30 à 32) ;
la section 0007, l'alignement de chaque paragraphe (1 = centré, 3 = gauche).
Pas encore trouvés : le gras, l'italique, le soulignement.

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
    print('styles     :  n°  taille  police            couleur          espacement   (seulement ceux utilisés)')
    for n in utilises:
        if n >= len(x['styles']):
            continue
        st = x['styles'][n]
        pol = x['polices'][st['police'] - 1] if 0 < st['police'] <= len(x['polices']) else '?'
        print('              %2d  %5d   %s %-15s %-16s %6g' % (n, st['taille'], st['police'] or '?', pol[:15], st['couleur'], st['espacement']))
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
