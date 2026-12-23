#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
membres.py — Dresse l'inventaire de la distribution (cast) : pour chaque membre, son
numéro, son type, son nom, les morceaux qui lui appartiennent, et son texte s'il en a un.

    python3 -I membres.py dossier_extrait

Exemple de ligne produite :
    38  Xtra (texte, Flash...)  « SILART »  [Thum, XMED]  polices ['Geneva', 'Arial']
         texte : "si l'art "

Selon le type, le programme donne le texte (champs, textes, textes enrichis), la taille
des images, la forme et les couleurs des formes (rectangle, ovale...), le genre de bouton.

C'est le premier tableau à regarder : il dit de quoi le film est fait.
Les numéros sont ceux de Director : la numérotation de chaque distribution commence à
la valeur « minMember » lue dans le fichier (MCsL), pas toujours à 1.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from commun import distributions, table_keyx, fiche, lire, analyser_xmed, texte_stxt, TYPES, be


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    X = sys.argv[1]
    proprio = table_keyx(X)
    for d in distributions(X):
        print('=' * 78)
        print('Distribution %d « %s »%s : membres %d à %d' % (d.num, d.nom, ' (fichier externe %s)' % d.chemin if d.chemin else '',
                                                           d.min, d.min + len(d.cases) - 1))
        print('=' * 78)
        for m, cast in d.membres():
            f = fiche(X, cast)
            if f is None:
                continue
            t, nom, spec, _ = f
            morceaux = proprio.get(cast, {})
            ligne = '%4d  %-22s « %s »  [%s]' % (m, TYPES.get(t, 'type %d' % t), nom,
                                                ', '.join(sorted(k.strip() for k in morceaux)))
            details = []
            xmed = lire(X, morceaux['XMED'], 'XMED') if 'XMED' in morceaux else None
            if xmed and xmed[:4] == b'PFR1':
                # un membre « police » : la police elle-même, intégrée au film pour qu'il s'affiche
                # pareil partout (format PFR, « TrueDoc » de Bitstream) ; son nom est celui du membre
                details.append('police intégrée au film (format PFR / TrueDoc) : les textes qui citent « %s » l\'utilisent' % nom)
            elif 'XMED' in morceaux:
                x = analyser_xmed(xmed)
                ligne += '  polices %s' % x['polices']
                details.append('texte : ' + repr(x['texte']))
                if x['runs']:
                    # style et alignement du premier caractère visible
                    p0 = len(x['texte']) - len(x['texte'].lstrip())
                    ns = [n for pos, n in x['runs'] if pos <= p0][-1:] or [x['runs'][0][1]]
                    st = x['styles'][ns[0]] if ns[0] < len(x['styles']) else None
                    npar = [n for pos, n in x['par_runs'] if pos <= p0][-1:] or [0]
                    al = x['paras'][npar[0]] if npar[0] < len(x['paras']) else 'gauche'
                    if st:
                        genre = ''.join(m for m, oui in ((' gras', st['gras']), (' italique', st['italique']),
                                                         (' souligné', st['souligne'])) if oui)
                        details.append('début du texte : %s %g pt%s, couleur %s, espacement %g, alignement : %s (détail : xmed_voir.py)'
                                       % (st['nom_police'], st['taille'], genre, st['couleur'], st['espacement'], al))
            if 'STXT' in morceaux:
                details.append('texte : ' + repr(texte_stxt(lire(X, morceaux['STXT'], 'STXT'))))
            if 'RTE1' in morceaux:
                brut = lire(X, morceaux['RTE1'], 'RTE1') or b''
                details.append('texte : ' + repr(brut.decode('mac_roman')))
            if 'RTE2' in morceaux:
                details.append('texte déjà dessiné, lissé : images/d%d_m%03d_texte.png (images_extraire.py)' % (d.num, m))
            if t == 8 and len(spec) >= 17:
                forme = {1: 'rectangle', 2: 'rectangle arrondi', 3: 'ovale', 4: 'ligne'}.get(be('H', spec, 0)[0], '?')
                haut, gauche, bas, droite = be('hhhh', spec, 2)
                details.append('%s %d × %d, couleur %d, fond %d%s, trait %d px (n° de palette ;'
                               ' la partition peut les remplacer)' % (
                                   forme, droite - gauche, bas - haut, spec[12], spec[13],
                                   '' if forme == 'ligne' else (', plein' if spec[14] else ', vide'), spec[15]))
            if t == 7 and len(spec) >= 2:
                details.append({1: 'bouton poussoir', 2: 'case à cocher', 3: 'bouton radio'}.get(
                    be('H', spec, len(spec) - 2)[0], 'bouton'))
            if t == 2:
                details.append('petite partition (film loop) : voir la fin de partition.txt')
            if t == 4:
                details.append('palette de couleurs (morceau CLUT), utilisée par images_extraire.py')
            if t == 1 and len(spec) >= 10:
                haut, gauche, bas, droite = be('hhhh', spec, 2)
                details.append('image %d × %d' % (droite - gauche, bas - haut))
            if t == 11:
                details.append('script (voir lingo_decompiler.py)')
            print(ligne)
            for dd in details:
                print('        ' + dd)


if __name__ == '__main__':
    main()
