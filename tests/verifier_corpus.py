#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
verifier_corpus.py — Passe tous les films d'un dossier à l'analyse complète et dresse le
bilan : ce qui est lu, ce qui ne l'est pas encore.

    python3 -I tests/verifier_corpus.py  dossier_des_films  dossier_resultats

Cherche les .dcr, .dir, .dxr, .cct, .cst et .cxt dans dossier_des_films (sous-dossiers
compris), lance analyser_tout.py sur chacun (un sous-dossier de résultats par film), puis
affiche un tableau :

    film                    version  membres  handlers  Lingo ?  images  non lues   sons  échecs
    total.dcr                     6      128        35        0      68         0      0       0

    version   version de Director qui a enregistré le film
    membres   nombre de membres trouvés dans les distributions
    handlers  nombre de handlers Lingo reconstitués (« on ... end »)
    Lingo ?   lignes que le décompilateur n'a pas su reconstituer (« -- ? »)
    images    images et textes dessinés enregistrés en PNG
    non lues  images dont le format n'est pas géré
    sons      sons enregistrés (MP3 ou WAV)
    échecs    étapes de l'analyse qui ont planté (le détail est dans bilan.txt)

À quoi ça sert : après une modification des outils, relancer ce programme sur les mêmes
films et comparer les bilans ; ou bien, avec un nouveau lot d'œuvres, voir d'un coup d'œil
ce qu'il faudra regarder de plus près. Si un film résiste, ouvrez une « issue » sur GitHub
en joignant sa ligne du bilan et le message d'erreur (mais pas le film lui-même, s'il
n'est pas à vous).
"""
import os, re, subprocess, sys

ICI = os.path.dirname(os.path.abspath(__file__))
OUTIL = os.path.join(ICI, '..', 'analyser_tout.py')
EXTENSIONS = ('.dcr', '.dir', '.dxr', '.cct', '.cst', '.cxt')


def compter(chemin, motif):
    if not os.path.exists(chemin):
        return 0
    return len(re.findall(motif, open(chemin, encoding='utf-8', errors='replace').read(), re.M))


def main():
    if len(sys.argv) < 3:
        print(__doc__); sys.exit(1)
    source, R = sys.argv[1], sys.argv[2]
    films = sorted(os.path.join(d, f) for d, _, fs in os.walk(source) for f in fs
                   if f.lower().endswith(EXTENSIONS))
    if not films:
        sys.exit('Aucun film Director dans ' + source)
    os.makedirs(R, exist_ok=True)
    lignes, details = [], []
    noms = set()
    for film in films:
        nom = os.path.basename(film)
        dossier = os.path.splitext(nom)[0]
        while dossier in noms:                      # deux films du même nom
            dossier += '_bis'
        noms.add(dossier)
        D = os.path.join(R, dossier)
        r = subprocess.run([sys.executable, '-I', OUTIL, film, D], capture_output=True, text=True)
        echecs = [l.strip() for l in r.stdout.splitlines() if 'échec' in l]
        if r.returncode:
            echecs.append('analyser_tout : ' + (r.stderr.strip().splitlines() or ['?'])[-1])
        infos = os.path.join(D, 'infos.txt')
        version = '?'
        if os.path.exists(infos):
            m = re.search(r'Director ([\d.]+)', open(infos, encoding='utf-8').read())
            version = m.group(1) if m else '?'
        lignes.append((nom, version,
                       compter(os.path.join(D, 'membres.txt'), r'^\s*\d+  '),
                       compter(os.path.join(D, 'lingo.txt'), r'^on '),
                       compter(os.path.join(D, 'lingo.txt'), r'-- \?'),
                       compter(os.path.join(D, 'images.txt'), r'^[^\n]*-> '),
                       compter(os.path.join(D, 'images.txt'), r'non gérée'),
                       compter(os.path.join(D, 'sons.txt'), r'^d\d+ m'),
                       len(echecs)))
        if echecs:
            details.append('%s\n  %s' % (film, '\n  '.join(echecs)))
        print('.', end='', flush=True)
    print()
    tete = '%-28s %7s %8s %9s %8s %7s %9s %6s %7s' % ('film', 'version', 'membres', 'handlers',
                                                      'Lingo ?', 'images', 'non lues', 'sons', 'échecs')
    forme = '%-28s %7s %8d %9d %8d %7d %9d %6d %7d'
    texte = [tete] + [forme % l for l in lignes]
    total = [sum(l[k] for l in lignes) for k in range(2, 9)]
    texte.append(forme % (('TOTAL (%d films)' % len(lignes), '') + tuple(total)))
    if details:
        texte += ['', 'Détail des échecs :'] + details
    print('\n'.join(texte))
    open(os.path.join(R, 'bilan.txt'), 'w', encoding='utf-8').write('\n'.join(texte) + '\n')


if __name__ == '__main__':
    main()
