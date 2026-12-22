#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
pilote.py — Lance un film dans le vrai lecteur Shockwave (sous Wine, dans un écran
virtuel Xvfb), puis prend des captures et bouge / clique la souris à des instants précis.
C'est notre « témoin » : ce que le portage doit reproduire.

    python3 pilote.py  'C:\\films\\oeuvre\\film.dcr'  largeur  hauteur  prefixe  script.json

script.json est une liste d'actions datées (en secondes, comptées à partir du moment où le
film est considéré comme chargé) :
    ["cap", 3.5]              capture -> /tmp/<prefixe>_3.5.png
    ["move", 4, 400, 300]     déplace la souris en (400, 300)
    ["clic", 5, 190, 278]     déplace puis clique
    ["down", 6]  ["up", 6.1]  enfonce / relâche le bouton
Exemple :  [["move", 0.5, 790, 10], ["cap", 2], ["cap", 4], ["clic", 4.5, 190, 278], ["cap", 6]]

« Chargé » : le programme fait une capture toutes les 0,1 s et attend que certains pixels
aient une couleur donnée (variable d'environnement CONDS, liste de [x, y, r, g, b]) ;
au bout de 40 s, ou si CONDS n'est jamais satisfait, il part de l'instant présent.
    CONDS='[[400,300,0,0,0]]'  python3 pilote.py ...      (le centre est devenu noir)

Variables d'environnement (valeurs par défaut entre parenthèses) :
    WINEPREFIX  le « disque C: » de Wine où Shockwave est installé  (./pfx à côté de ce fichier)
    HOTE        le programme hote.exe                              (./hote.exe)
    DISPLAY     l'écran virtuel Xvfb                               (:77)
Les films doivent être copiés DANS le Wine, par exemple dans pfx/drive_c/films/oeuvre/
(c'est-à-dire C:\\films\\oeuvre\\ pour Windows), avec tous les fichiers qu'ils appellent.

Outils nécessaires : wine, Xvfb, xdotool, ImageMagick (import), Pillow.
"""
import subprocess, sys, time, json, os

ICI = os.path.dirname(os.path.abspath(__file__))


def main():
    if len(sys.argv) < 6:
        print(__doc__); sys.exit(1)
    chemin, W, H, pref, scr = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5]
    actions = json.load(open(scr))
    env = dict(os.environ, XDG_RUNTIME_DIR=os.environ.get('XDG_RUNTIME_DIR', '/tmp'),
               WINEPREFIX=os.environ.get('WINEPREFIX', os.path.join(ICI, 'pfx')),
               WINEARCH='win32', DISPLAY=os.environ.get('DISPLAY', ':77'), WINEDEBUG='-all')
    hote = os.environ.get('HOTE', os.path.join(ICI, 'hote.exe'))
    from PIL import Image

    def capture(fichier):
        # « import » (ImageMagick) photographie l'écran virtuel ; on garde le coin W×H
        subprocess.run(['import', '-display', env['DISPLAY'], '-window', 'root',
                        '-crop', '%dx%d+0+0' % (W, H), fichier], stderr=subprocess.DEVNULL)

    subprocess.run(['wineserver', '-k'], env=env, stderr=subprocess.DEVNULL)   # repartir propre
    time.sleep(1)
    duree = max(a[1] for a in actions) + 60
    journal = open(os.path.join(ICI, 'run.log'), 'w')
    p = subprocess.Popen(['timeout', str(int(duree)), 'wine', hote, chemin, str(W), str(H)],
                         env=env, stdout=journal, stderr=subprocess.STDOUT)

    # --- attendre que le film soit chargé
    conds = json.loads(os.environ.get('CONDS', '[[300,300,0,0,0]]'))
    t0 = None
    for i in range(400):
        time.sleep(0.1)
        capture('/tmp/_pilote.png')
        try:
            im = Image.open('/tmp/_pilote.png').convert('RGB')
        except Exception:
            continue
        if all(all(abs(a - b) < 12 for a, b in zip(im.getpixel((c[0], c[1])), c[2:])) for c in conds):
            t0 = time.time()
            break
    if t0 is None:
        t0 = time.time()
    print('chargé après', i / 10, 's', flush=True)

    # --- dérouler les actions à l'heure
    for a in sorted(actions, key=lambda a: a[1]):
        attente = t0 + a[1] - time.time()
        if attente > 0:
            time.sleep(attente)
        if a[0] == 'cap':
            capture('/tmp/%s_%s.png' % (pref, a[1]))
        elif a[0] == 'move':
            subprocess.run(['xdotool', 'mousemove', str(a[2]), str(a[3])], env=env)
        elif a[0] == 'clic':
            subprocess.run(['xdotool', 'mousemove', str(a[2]), str(a[3]), 'click', '1'], env=env)
        elif a[0] == 'down':
            subprocess.run(['xdotool', 'mousedown', '1'], env=env)
        elif a[0] == 'up':
            subprocess.run(['xdotool', 'mouseup', '1'], env=env)
    p.terminate()
    subprocess.run(['wineserver', '-k'], env=env, stderr=subprocess.DEVNULL)


if __name__ == '__main__':
    main()
