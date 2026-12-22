#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
xmed_voir.py — Affiche, de façon lisible, le contenu d'un membre texte (morceau XMED) :
son texte, ses polices et ses « styles » (taille, couleur, espacement des lettres...).

    python3 -I xmed_voir.py dossier_extrait/0591_XMED.bin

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
      (1 = la première) ; absent = police par défaut.
Exemple (crédit de « Si l'art... ») : « 2 0 A 2 1 0 BB00 0 FFFF 0 A0000 0 3 0 10000 »
    = italique, 10 points, gris BB, police n° 3 (Times New Roman), espacement 1.
Les styles sont numérotés dans l'ordre de la section 0006 ; la section 0004 dit lequel
s'applique à partir de quel caractère (« 0 7 » = style n° 7 dès le début).
Ces repères suffisent souvent ; pour le reste, comparez avec une capture du vrai lecteur
(outils du dossier 3 et 4).

Le programme affiche chaque section, puis la liste de ses « jetons » (les morceaux de
texte entre deux octets de contrôle).
"""
import sys, re

NOMS = {'0000': 'en-tête', '0001': 'paragraphes (réglages)', '0002': 'texte',
        '0004': 'changements de style (position, n° de style)', '0005': 'changements de paragraphe',
        '0006': 'styles (taille, couleur, espacement)', '0007': 'réglages de paragraphe',
        '0008': 'polices'}


def jetons(octets):
    """Coupe aux octets de contrôle ; \\x81 se lit « même valeur que précédemment »."""
    morceaux = re.split(rb'[\x00-\x08\x0a-\x1f\x80-\x8f\xc0-\xcf]', octets)
    return [m.decode('latin1') for m in morceaux if m]


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    d = open(sys.argv[1], 'rb').read()
    # on repère les en-têtes de section : 4 + 8 + 8 chiffres hexa
    sections = [(m.start(), m.group(1).decode(), int(m.group(2), 16), int(m.group(3), 16))
                for m in re.finditer(rb'(00[0-9A-F]{2})([0-9A-F]{8})([0-9A-F]{8})', d)]
    for pos, num, lg, nb in sections:
        contenu = d[pos + 20:pos + 20 + lg]
        print('-' * 70)
        print('section %s  %s  (%d octets, %d éléments)' % (num, NOMS.get(num, ''), lg, nb))
        if num == '0002':
            m = re.match(rb'([0-9A-F]+),', contenu)
            if m:
                brut = contenu[m.end():m.end() + int(m.group(1), 16)]
                try:
                    t = brut.decode('utf-8')
                except UnicodeDecodeError:
                    t = brut.decode('mac_roman')
                for ligne in t.split('\r'):
                    print('   | ' + ligne)
                continue
        if num == '0008':
            print('   polices :', [x.decode('latin1').strip() for x in re.findall(rb'40,.([A-Za-z][A-Za-z *]+)', contenu)])
            continue
        if num == '0006':
            # les styles se suivent ; chacun commence (dans nos fichiers) par la taille « X.Y.Z »
            print('   ' + ' '.join(jetons(contenu)))
            continue
        print('   ' + ' '.join(jetons(contenu))[:400])


if __name__ == '__main__':
    main()
