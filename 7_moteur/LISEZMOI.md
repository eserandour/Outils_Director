# 7_moteur — ébauche automatique d'un film Director dans le navigateur

Ce dossier tire d'un film Director une **ébauche** de page web : la partition, les acteurs,
les sons, et les scripts Lingo traduits automatiquement en JavaScript.

> **Ce n'est pas un portage.** La page produite est une **ébauche automatique** : elle démarre le film, mais ne le reproduit pas à l'identique. Rythme, polices, encres, textes, sons et comportements peuvent différer de l'original, même quand la console ne signale rien. Un portage fidèle demande ensuite une comparaison capture contre capture avec le vrai lecteur, et des corrections œuvre par œuvre, comme pour les portages publiés sur reboot.

```bash
python3 -I 7_moteur/exporter/construire.py  film.dcr  film_web
cd film_web && python3 -m http.server 8000
# puis ouvrir http://localhost:8000/jouer.html   (jouer.html?debug : n° de l'image)
```

C'est un **point de départ** pour un portage, pas un lecteur fidèle. Sur les films essayés, la
plupart démarrent sans erreur ; aucun n'a encore été vérifié comme identique à l'original
(voir « Ce qui reste à la main » et « Vérifier »).

## Contenu

| dossier | rôle |
|---|---|
| `exporter/construire.py` | le programme à lancer : lit le film et écrit le dossier de sortie |
| `exporter/rifx.py`, `afterburner.py` | lecture des fichiers `.dir` / `.dxr` / `.cst` / `.cxt` et `.dcr` / `.cct` |
| `exporter/lingo.py`, `decomp.py` | lecture des scripts compilés et **traduction en JavaScript** |
| `exporter/score.py`, `media.py`, `swfshape.py` | partition, pixels et sons, formes vectorielles |
| `exporter/polices.py` | dessins des lettres tirés de polices libres (Liberation, DejaVu) |
| `moteur/` | le moteur JavaScript (voir ci-dessous) |
| `modele/jouer.html` | la page produite ; à reprendre dans votre gabarit |

Les images, textes et sons sont décodés par les outils d'analyse (`2_analyser`) : ce que vous
lisez dans `membres.txt` est ce que le moteur affiche.

## Le moteur

| fichier | rôle |
|---|---|
| `lingo.js` | les valeurs du Lingo (listes, symboles, points, rectangles, couleurs) et ses opérations |
| `lecteur.js` | la tête de lecture : partition, sprites, comportements, messages (`prepareMovie`, `exitFrame`...), souris, clavier, minuteries, `go`, repères |
| `membres.js` | les acteurs : images, textes (mise en page, retours à la ligne), formes, sons |
| `raster.js` | le rendu : toute l'image est calculée en JavaScript, pixel par pixel, avec les encres de Director (copie, transparent, fond transparent, fondu...) et les traînées |
| `image.js` | les objets image du Lingo (`image()`, `the stage.image`, `copyPixels`...) |
| `son.js` | les canaux sonores (`sound(1).play`, `puppetSound`, `soundBusy`...) |
| `charge.js` | le chargement des films et des distributions externes |

Le moteur ne relit jamais les pixels d'un canevas : il fonctionne aussi dans les navigateurs qui
le bloquent (Firefox en protection renforcée).

Les scripts traduits appellent le moteur par un objet `L` (`L.go`, `L.sp` pour lire une propriété,
`L.call` pour un gestionnaire...). `lingo/<film>.ls`, à côté, donne le Lingo d'origine :
lisez les deux ensemble.

## Réglages possibles dans la page

| réglage | effet |
|---|---|
| `LOOP.MAX_FPS = 60` | cadence maximale (tempo 999 = « aussi vite que possible ») |
| `LOOP.escapeQuits = false` | Échap ne quitte pas l'œuvre |
| `LOOP.afficherPut = true` | montre les `put` du Lingo dans la console |
| `LOOP.retouches = { film: (sprite, image) => {...} }` | retouche un sprite quand il apparaît |
| `LOOP.ui.alert / openUrl / printImages` | ce que font `alert`, `gotoNetPage`, l'impression |

## Ce qui reste à la main

La console du navigateur (F12) dit ce que le moteur n'a pas su faire, une fois par sujet :

- `handler non traduit : xxx` — un handler que l'exporteur n'a pas su traduire (aucun sur nos films) ;
- `gestionnaire inconnu : xxx` — une fonction du Lingo ou d'un Xtra que le moteur ne connaît pas ;
- `the xxx non géré`, `propriété xxx sur ...` — une propriété non reprise ;
- `boucle infinie interrompue` — un script qui tient la main plus de 10 secondes.

Les cas les plus fréquents (minuteries `timeout`, `getNetText`, `delay`, `marker`, préférences,
réglages de l'écran sans objet sur le web) sont déjà pris en charge. Pour le reste, deux voies :
compléter le moteur (`lecteur.js`, table `BUILTIN` et fonctions `theGet` / `theSet`), ou
réécrire à la main le comportement de l'œuvre dans une page à part, avec le modèle
`6_modele_portage`.

Autres limites connues :

- **Polices** : les lettres sont dessinées avec des polices libres de mêmes largeurs que celles de
  Windows (Liberation, DejaVu). Les polices Mac sans équivalent (Chicago, Apple Chancery...) prennent
  la famille la plus proche.
- **Vidéos** (QuickTime, Flash) et **3D** : non jouées.
- **Réseau** : `getNetText` lit les adresses relatives à la page ; les sites d'origine ont souvent
  disparu.

## Vérifier

Comparez avec le vrai lecteur (dossiers 3 à 5) : mêmes captures, aux mêmes instants. Le moteur
a été d'abord écrit pour « La colonie » d'Alexandre Gherban et « Carte du tendre » de Philippe
Castellin, et réglé sur les vrais lecteurs (Wine, VirtualBox) ; il a ensuite été rendu générique et
essayé sur 59 films (voir le README). La traduction des scripts est vérifiée à part, handler
par handler, contre la reconstitution en Lingo du dossier 2 (`tests/verifier_lingo.py`). « Essayé » veut dire : exporté et démarré sans erreur, pas
comparé à l'original.
