# -*- coding: utf-8 -*-
"""
polices.py — Les polices des textes, pour le moteur.

Le moteur ne demande pas au navigateur d'écrire les textes : il dessine lui-même chaque lettre,
pixel par pixel, comme le faisait Director (moteur/raster.js). Il lui faut donc le DESSIN des
lettres (leurs contours) et leurs largeurs. Ce programme les tire de polices libres installées
sur la machine, et les écrit dans data/glyphes.js.

Les polices des films (Arial, Geneva, Times, Courier, Verdana...) appartiennent à Apple ou à
Microsoft : on ne peut pas les distribuer. On prend à leur place des polices libres dessinées
aux MÊMES LARGEURS de lettres, pour que les lignes se coupent aux mêmes endroits :

    famille   remplace                                       police libre
    sans      Arial, Helvetica, Geneva, MS Sans Serif...      Liberation Sans
    serif     Times, Times New Roman, New York, Palatino...   Liberation Serif
    mono      Courier, Courier New, Monaco...                 Liberation Mono
    verdana   Verdana, Tahoma                                 DejaVu Sans

Les polices Mac sans équivalent (Chicago, Apple Chancery...) prennent la famille la plus proche.
Il faut les paquets fonts-liberation et fonts-dejavu (Linux), ou ces fichiers .ttf dans un des
dossiers listés dans DOSSIERS ; et le module fontTools (pip install fonttools).
"""
import json
import os

DOSSIERS = ['/usr/share/fonts/truetype/liberation', '/usr/share/fonts/truetype/liberation2',
            '/usr/share/fonts/truetype/dejavu', '/usr/share/fonts/liberation', '/usr/share/fonts/dejavu',
            '/Library/Fonts', os.path.expanduser('~/Library/Fonts'), 'C:/Windows/Fonts',
            os.path.join(os.path.dirname(os.path.abspath(__file__)), 'polices')]

FAMILLES = {
    'sans': {'normal': 'LiberationSans-Regular.ttf', 'gras': 'LiberationSans-Bold.ttf',
             'italique': 'LiberationSans-Italic.ttf', 'grasitalique': 'LiberationSans-BoldItalic.ttf'},
    'serif': {'normal': 'LiberationSerif-Regular.ttf', 'gras': 'LiberationSerif-Bold.ttf',
              'italique': 'LiberationSerif-Italic.ttf', 'grasitalique': 'LiberationSerif-BoldItalic.ttf'},
    'mono': {'normal': 'LiberationMono-Regular.ttf', 'gras': 'LiberationMono-Bold.ttf',
             'italique': 'LiberationMono-Italic.ttf', 'grasitalique': 'LiberationMono-BoldItalic.ttf'},
    'verdana': {'normal': 'DejaVuSans.ttf', 'gras': 'DejaVuSans-Bold.ttf',
                'italique': 'DejaVuSans-Oblique.ttf', 'grasitalique': 'DejaVuSans-BoldOblique.ttf'},
}

SERIF = ('times', 'new york', 'palatino', 'georgia', 'garamond', 'book antiqua', 'bookman', 'century',
         'ms serif', 'serif', 'apple chancery', 'zapf chancery', 'baskerville', 'didot', 'bodoni')
MONO = ('courier', 'monaco', 'lucida console', 'consolas', 'andale mono', 'terminal', 'mono')
VERDANA = ('verdana', 'tahoma')


def famille_de(nom):
    """Famille de remplacement d'une police, d'après son nom (« Times New Roman * » -> serif)."""
    n = (nom or '').lower().replace('*', '').strip()
    if any(n.startswith(s) for s in VERDANA):
        return 'verdana'
    if any(s in n for s in MONO):
        return 'mono'
    if any(s in n for s in SERIF):
        return 'serif'
    return 'sans'


def trouver(fichier):
    for d in DOSSIERS:
        p = os.path.join(d, fichier)
        if os.path.exists(p):
            return p
    return None


def contours(chemin):
    """{code: [avance, 'M x y L x y Q ... Z']} en unités de la police, y vers le haut."""
    from fontTools.ttLib import TTFont
    from fontTools.pens.basePen import BasePen

    class Stylo(BasePen):
        def __init__(self, gs):
            super().__init__(gs); self.out = []

        def n(self, *pts):
            return ' '.join(f"{round(v, 2):g}" for p in pts for v in p)

        def _moveTo(self, p): self.out.append('M' + self.n(p))
        def _lineTo(self, p): self.out.append('L' + self.n(p))
        def _qCurveToOne(self, a, b): self.out.append('Q' + self.n(a, b))
        def _curveToOne(self, a, b, c): self.out.append('C' + self.n(a, b, c))
        def _closePath(self): self.out.append('Z')
        def _endPath(self): pass

    t = TTFont(chemin)
    gs, cmap, hm = t.getGlyphSet(), t.getBestCmap(), t['hmtx']
    g = {}
    for cp, nom in sorted(cmap.items()):
        if cp > 0x2122 or (0x17f < cp < 0x2010):          # latin, ponctuation : de quoi écrire le français
            continue
        st = Stylo(gs)
        gs[nom].draw(st)
        g[cp] = [hm[nom][0], ''.join(st.out)]
    os2 = t['OS/2']
    upm = t['head'].unitsPerEm
    return dict(upm=upm, asc=os2.usWinAscent / upm, desc=os2.usWinDescent / upm, g=g)


def ecrire_glyphes(utilisees, sortie):
    """Écrit data/glyphes.js pour les (famille, style) utilisés (et toujours sans/normal)."""
    res = {}
    for fam, sty in sorted(set(utilisees) | {('sans', 'normal')}):
        f = trouver(FAMILLES[fam][sty])
        if not f:
            print('  police libre introuvable : %s (installer fonts-liberation / fonts-dejavu)' % FAMILLES[fam][sty])
            continue
        res['%s-%s' % (fam, sty)] = contours(f)
    js = ('/* dessins des lettres des polices utilisées par le film (7_moteur/exporter/polices.py) ;\n'
          '   polices libres Liberation (SIL Open Font License) et DejaVu (licence Bitstream Vera) */\n'
          'LOOP.glyphFonts = ' + json.dumps(res, separators=(',', ':')) + ';\n')
    open(sortie, 'w', encoding='utf-8').write(js)
    return list(res)
