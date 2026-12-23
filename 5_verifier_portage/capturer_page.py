#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
capturer_page.py — Fait la même chose que pilote.py, mais avec le PORTAGE dans un
navigateur (Chrome ou Chromium piloté par Playwright) : mêmes actions datées, mêmes
captures. On peut ensuite comparer les deux séries avec 4_mesurer/superposer.py.

    python3 capturer_page.py  dossier_du_portage/autonome.html  800 600  prefixe  script.json

script.json : le même format que pour pilote.py
    [["cap", 1], ["cap", 4.5], ["clic", 5, 190, 278], ["cap", 8]]
Captures : /tmp/<prefixe>_<temps>.png, à la taille de la scène (le canevas remplit la
fenêtre de autonome.html).

Le programme démarre un petit serveur web local (les navigateurs refusent de charger des
sons avec fetch() depuis un fichier ouvert directement), ouvre la page, et autorise le son
sans clic (option --autoplay-policy). Les erreurs JavaScript de la page sont affichées à la
fin : c'est une vérification utile en soi.

Options :
    --navigateur chromium|firefox|webkit   (chromium par défaut)
        webkit est le moteur de Safari : proche de Safari, mais ce n'est pas Safari ; le
        rendu dans le vrai Safari reste à regarder sur un Mac ou un iPhone.
    --racine dossier
        sert ce dossier au lieu de celui de la page : pour essayer la page dans une copie du
        site, avec sa feuille de style et ses scripts (chemins comme ../../../css/style.css).
        La page est alors donnée par son chemin, et doit se trouver dans ce dossier.

    python3 capturer_page.py  site/reboot/oeuvres/castellin/sans_titre/index.htm  1280 900 \
            page script.json  --navigateur firefox  --racine site/

Les erreurs JavaScript et les messages d'erreur de la console sont affichés à la fin.

Installation :  pip install playwright   puis   playwright install chromium firefox webkit
(ou réglez la variable CHROME vers un Chrome déjà installé, ex. /usr/bin/google-chrome)
"""
import sys, os, json, time, asyncio, threading, functools, http.server, socketserver


def serveur(dossier):
    """Sert le dossier du portage sur http://localhost:<port>/ dans un fil séparé."""
    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=dossier)
    http.server.SimpleHTTPRequestHandler.log_message = lambda *a: None   # silence
    s = socketserver.TCPServer(('127.0.0.1', 0), h)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s.server_address[1]


async def principal(page_html, W, H, pref, actions, navigateur='chromium', racine=None):
    from playwright.async_api import async_playwright
    page_html = os.path.abspath(page_html)
    racine = os.path.abspath(racine) if racine else os.path.dirname(page_html)
    port = serveur(racine)
    chemin = os.path.relpath(page_html, racine).replace(os.sep, '/')
    url = 'http://127.0.0.1:%d/%s' % (port, chemin)
    async with async_playwright() as p:
        if navigateur == 'firefox':
            # le son sans clic, comme --autoplay-policy pour Chromium
            nav = await p.firefox.launch(firefox_user_prefs={'media.autoplay.default': 0,
                                                             'media.autoplay.blocking_policy': 0})
        elif navigateur == 'webkit':
            nav = await p.webkit.launch()
        else:
            opts = dict(args=['--autoplay-policy=no-user-gesture-required'])
            if os.environ.get('CHROME'):
                opts['executable_path'] = os.environ['CHROME']
            nav = await p.chromium.launch(**opts)
        pg = await nav.new_page(viewport={'width': W, 'height': H})
        erreurs = []
        pg.on('pageerror', lambda e: erreurs.append(str(e)))
        pg.on('console', lambda m: erreurs.append('console : ' + m.text) if m.type == 'error' else None)
        await pg.goto(url)
        t0 = time.time()
        for a in sorted(actions, key=lambda a: a[1]):
            attente = t0 + a[1] - time.time()
            if attente > 0:
                await asyncio.sleep(attente)
            if a[0] == 'cap':
                await pg.screenshot(path='/tmp/%s_%s.png' % (pref, a[1]))
            elif a[0] == 'move':
                await pg.mouse.move(a[2], a[3])
            elif a[0] == 'clic':
                await pg.mouse.move(a[2], a[3]); await pg.mouse.down(); await pg.mouse.up()
            elif a[0] == 'down':
                await pg.mouse.down()
            elif a[0] == 'up':
                await pg.mouse.up()
        print('navigateur :', navigateur)
        print('erreurs JavaScript :', erreurs or 'aucune')
        await nav.close()


def main():
    args, options = [], {}
    it = iter(sys.argv[1:])
    for x in it:
        if x in ('--navigateur', '--racine'):
            options[x[2:]] = next(it, None)
        else:
            args.append(x)
    if len(args) < 5 or options.get('navigateur', 'chromium') not in ('chromium', 'firefox', 'webkit'):
        print(__doc__); sys.exit(1)
    asyncio.run(principal(args[0], int(args[1]), int(args[2]), args[3], json.load(open(args[4])),
                          options.get('navigateur', 'chromium'), options.get('racine')))


if __name__ == '__main__':
    main()
