#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
analyser_tout.py — Fait toute l'analyse d'un film en une commande.

    python3 -I analyser_tout.py film.dcr dossier_resultat

Crée dans dossier_resultat :
    x/               les ressources brutes (1_extraire/dcr_extraire.py)
    infos.txt        taille de la scène, fond, tempo, version (film_infos.py)
    membres.txt      l'inventaire de la distribution, avec les textes (membres.py)
    lingo.txt        les scripts Lingo reconstitués, lisibles (lingo_decompiler.py)
    lingo_brut.txt   les mêmes, instruction par instruction (lingo_desassembler.py)
    lingo.js         les mêmes, traduits en JavaScript, comme dans le moteur (lingo_vers_js.py)
    partition.txt    la partition image par image, et les boucles (partition.py) + frames.json
    images/          les images en PNG ou JPEG, les textes enrichis dessinés (images_extraire.py)
    sons/            les sons en MP3 / WAV (sons_extraire.py)

Chaque étape est un programme indépendant que l'on peut relancer seul (voir le mode
d'emploi). Si une étape échoue, les autres continuent.
"""
import sys, os, subprocess

ICI = os.path.dirname(os.path.abspath(__file__))
A = os.path.join(ICI, '2_analyser')


def etape(titre, commande, fichier=None):
    print('--', titre)
    r = subprocess.run([sys.executable, '-I'] + commande, capture_output=True, text=True)
    if fichier:
        open(fichier, 'w', encoding='utf-8').write(r.stdout)
    if r.returncode:
        print('   !! échec :', (r.stderr.strip().splitlines() or ['?'])[-1])
    elif not fichier:
        print('   ', len(r.stdout.splitlines()), 'lignes')
    else:
        print('   ->', os.path.basename(fichier))


def main():
    if len(sys.argv) < 3:
        print(__doc__); sys.exit(1)
    film, R = sys.argv[1], sys.argv[2]
    X = os.path.join(R, 'x')
    os.makedirs(R, exist_ok=True)
    etape('extraction', [os.path.join(ICI, '1_extraire', 'dcr_extraire.py'), film, X], os.path.join(R, 'extraction.txt'))
    etape('réglages du film', [os.path.join(A, 'film_infos.py'), X], os.path.join(R, 'infos.txt'))
    etape('membres', [os.path.join(A, 'membres.py'), X], os.path.join(R, 'membres.txt'))
    etape('scripts Lingo', [os.path.join(A, 'lingo_decompiler.py'), X], os.path.join(R, 'lingo.txt'))
    etape('scripts Lingo (brut)', [os.path.join(A, 'lingo_desassembler.py'), X], os.path.join(R, 'lingo_brut.txt'))
    etape('scripts en JavaScript', [os.path.join(A, 'lingo_vers_js.py'), X], os.path.join(R, 'lingo.js'))
    etape('partition', [os.path.join(A, 'partition.py'), X], os.path.join(R, 'partition.txt'))
    etape('images', [os.path.join(A, 'images_extraire.py'), X, os.path.join(R, 'images')], os.path.join(R, 'images.txt'))
    etape('sons', [os.path.join(A, 'sons_extraire.py'), X, os.path.join(R, 'sons')], os.path.join(R, 'sons.txt'))
    print()
    print(open(os.path.join(R, 'infos.txt'), encoding='utf-8').read())


if __name__ == '__main__':
    main()
