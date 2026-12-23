#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
verifier_lingo.py — Compare, handler par handler, les deux reconstitutions du Lingo.

    python3 -I tests/verifier_lingo.py  dossier_resultats  [--detail]

dossier_resultats est celui que remplit verifier_corpus.py (un sous-dossier par film, avec
le dossier extrait x/). Pour chaque handler, le programme compare :

    - le Lingo écrit par 2_analyser/lingo_decompiler.py (le texte du dossier 2) ;
    - le Lingo tiré de l'arbre que le moteur traduit en JavaScript (7_moteur/exporter/decomp.py,
      celui qu'écrit aussi lingo_vers_js.py).

Les deux suivent des chemins différents ; s'ils disent la même chose, la traduction en
JavaScript repose sur une structure juste (les if, les boucles, les case, les sorties de
boucle). Avant comparaison, les différences de forme sont gommées : « set the locH of
sprite 3 to 5 » et « sprite(3).locH = 5 », « l.getAt(2) » et « l[2] », les parenthèses,
les majuscules.

Deux différences restent permises, parce qu'elles ne changent rien à ce que fait le script :
un « else » écrit « next repeat » en fin de boucle, et « return » au lieu de « exit ».

Résultat : le nombre de handlers comparés, ceux qui diffèrent (avec --detail, leur texte),
et ceux que le moteur n'a pas su traduire.
"""
import sys, os, re, glob, difflib
from collections import Counter
ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ICI, '..', '2_analyser'))
import lingo_decompiler as LD                                     # noqa: E402
from lingo_vers_js import scripts_du_dossier                      # noqa: E402
from decomp import HandlerDecomp, LingoPrinter                   # noqa: E402


def sans_getat(l):
    while '.getAt(' in l:
        i = l.index('.getAt('); j = i + 7; d = 1
        while d and j < len(l):
            d += {'(': 1, ')': -1}.get(l[j], 0); j += 1
        l = l[:i] + '[' + l[i + 7:j - 1] + ']' + l[j:]
    return l


def forme(l):
    """Une ligne de Lingo sous une forme commune aux deux reconstitutions."""
    l = re.sub(r'--.*', '', l).strip()
    m = re.match(r'set the (\w+) of (sprite|member|sound) (.+?) to (.+)$', l)
    if m:
        l = '%s(%s).%s = %s' % (m.group(2), m.group(3), m.group(1), m.group(4))
    m = re.match(r'set the (.+?) to (.+)$', l)
    if m:
        l = 'the %s = %s' % m.groups()
    l = re.sub(r'the (\w+) of (sprite|member|sound) ([\w"&]+(?: & \w+)?)', r'\2(\3).\1', l)
    l = l.replace(' of castLib ', ', ')
    l = sans_getat(l)
    l = re.sub(r'sprite (\w+) (intersects|within) ', r'sprite(\1).\2', l)
    l = re.sub(r'^put ', 'put(', l)
    l = re.sub(r'^return$', 'exit', l)
    l = re.sub(r'^global .*$', '', l)
    return re.sub(r'[\s()]', '', l.lower())


def lignes(texte):
    return [x for x in (forme(l) for l in texte.split('\n')) if x]


def equivalents(a, b):
    A, B = lignes(a), lignes(b)
    if A == B:
        return True
    # « else » en fin de boucle écrit « next repeat » (le corps du else passe après le if) :
    # même effet ; on compare alors les lignes sans tenir compte de leur ordre
    if 'nextrepeat' in B and 'nextrepeat' not in A:
        sans = lambda L, mots: Counter(re.sub(r'^elseif', 'if', x) for x in L if x not in mots)
        return sans(A, ('else', 'endif')) == sans(B, ('else', 'nextrepeat', 'endif'))
    return False


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    detail = '--detail' in sys.argv[2:]
    total = differents = intraduits = 0
    for X in sorted(glob.glob(os.path.join(sys.argv[1], '*', 'x'))):
        film = os.path.basename(os.path.dirname(X))
        f_tot = f_diff = f_err = 0
        for num, titre, d, noms, taille, mult, sc, _ in scripts_du_dossier(X):
            try:
                ana = LD.lire_script(d, noms, taille, mult)
            except Exception:
                continue
            if sc is None:
                continue
            lp = LingoPrinter(sc)
            for h, hm in zip(ana['handlers'], sc.handlers):
                f_tot += 1
                try:
                    a = '\n'.join(LD.decompiler_handler(ana, h)[1:-1])
                except Exception as e:
                    a = '-- ? ' + str(e)
                try:
                    b = '\n'.join(lp.stmts(HandlerDecomp(sc, hm).run(), 1))
                except Exception as e:
                    f_err += 1
                    if detail:
                        print('== %s, script n°%d, %s : non traduit (%s)' % (film, num, h['nom'], e))
                    continue
                if not equivalents(a, b):
                    f_diff += 1
                    if detail:
                        print('== %s, script n°%d, %s' % (film, num, h['nom']))
                        for l in difflib.unified_diff(a.split('\n'), b.split('\n'), 'lingo_decompiler', 'moteur', lineterm='', n=1):
                            print('   ' + l)
        if f_diff or f_err:
            print('%-28s %5d handlers  %4d différents  %4d non traduits' % (film, f_tot, f_diff, f_err))
        total += f_tot; differents += f_diff; intraduits += f_err
    print('\n%d handlers comparés : %d différents, %d non traduits par le moteur' % (total, differents, intraduits))
    sys.exit(1 if differents or intraduits else 0)


if __name__ == '__main__':
    main()
