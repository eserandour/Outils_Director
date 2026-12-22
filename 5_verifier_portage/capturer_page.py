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

Installation :  pip install playwright   puis   playwright install chromium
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


async def principal(page_html, W, H, pref, actions):
    from playwright.async_api import async_playwright
    port = serveur(os.path.dirname(os.path.abspath(page_html)))
    url = 'http://127.0.0.1:%d/%s' % (port, os.path.basename(page_html))
    async with async_playwright() as p:
        opts = dict(args=['--autoplay-policy=no-user-gesture-required'])
        if os.environ.get('CHROME'):
            opts['executable_path'] = os.environ['CHROME']
        nav = await p.chromium.launch(**opts)
        pg = await nav.new_page(viewport={'width': W, 'height': H})
        erreurs = []
        pg.on('pageerror', lambda e: erreurs.append(str(e)))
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
        print('erreurs JavaScript :', erreurs or 'aucune')
        await nav.close()


def main():
    if len(sys.argv) < 6:
        print(__doc__); sys.exit(1)
    asyncio.run(principal(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], json.load(open(sys.argv[5]))))


if __name__ == '__main__':
    main()
