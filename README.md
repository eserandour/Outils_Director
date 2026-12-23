# Outils_Director

**Outils pour comprendre, mesurer et porter vers le Web des œuvres Macromedia Director / Shockwave (`.dcr`).**

Version 1.1 — 23 décembre 2026 · [historique des versions](CHANGELOG.md)

> **Vous êtes une IA à qui l'on confie un portage ?** Lisez d'abord [AGENTS.md](AGENTS.md) : la procédure, ce qu'il faut vérifier, et quand le travail est terminé.

Le lecteur Shockwave a été abandonné par Adobe en 2019, et aucun navigateur actuel ne sait plus l'utiliser. Des œuvres de poésie numérique et d'art en ligne des années 1995 à 2010 sont ainsi devenues illisibles. Ces outils ont servi à les **reprogrammer en JavaScript**, le plus fidèlement possible, pour le site [reboot](https://www.entropie.org/reboot/). Les premières œuvres portées sont de Philippe Castellin (DOC(K)S / Akenaton), d'Alexandre Gherban et de Tibor Papp.

La méthode tient en cinq étapes :

1. **Ouvrir** le `.dcr` et en extraire les ressources : textes, images, sons, scripts, partition.
2. **Comprendre** le film : la distribution, les scripts Lingo reconstitués sous une forme lisible et la partition image par image.
3. **Regarder tourner l'original** dans le vrai lecteur Shockwave, sous Wine, en le pilotant et en prenant des captures.
4. **Réécrire** l'œuvre en JavaScript : soit en partant de l'**ébauche automatique** du moteur fourni (la partition, les acteurs et les scripts traduits automatiquement), qu'il faut ensuite comparer à l'original et corriger ; soit à la main, en partant du modèle fourni.
5. **Comparer** le portage à l'original, capture contre capture, et corriger jusqu'à ce qu'ils coïncident.

> Le moteur (`7_moteur`) produit une **ébauche** du film dans le navigateur, scripts Lingo traduits en JavaScript. Ce n'est **pas un portage à l'identique** : rythme, polices, encres et comportements peuvent différer de l'original, même sans message d'erreur. C'est un point de départ, à comparer au vrai lecteur et à corriger œuvre par œuvre. Pour un lecteur Shockwave complet en WebAssembly, voir aussi [DirPlayer](https://github.com/igorlira/dirplayer-rs).

---

## Démarrage rapide

```bash
pip install -r requirements.txt

# Étapes 1 et 2 : tout analyser en une commande
python3 -I analyser_tout.py  film.dcr  analyse_film
```

On obtient dans `analyse_film/` :

| fichier         | contenu                                                     |
|-----------------|-------------------------------------------------------------|
| `infos.txt`     | taille de la scène, couleur de fond, tempo, version         |
| `membres.txt`   | inventaire de la distribution, avec les textes              |
| `lingo.txt`     | les scripts Lingo reconstitués, lisibles (if, repeat, case…) |
| `lingo_brut.txt`| les mêmes, instruction par instruction                      |
| `partition.txt` | ce qui change à chaque image (sprites, transitions, scripts), et les boucles |
| `images/`       | les images en PNG ou JPEG, et les textes enrichis tels qu'ils s'affichaient |
| `sons/`         | les sons en MP3 / WAV                                       |
| `x/`            | les ressources brutes                                       |

Exemple de `infos.txt` :

```
scène      : 800 x 600
fond       : palette n° 255 -> rgb(0, 0, 0)
tempo      : 19 images par seconde
version    : 0x782 -> Director 11.5
```

Pour en tirer une ébauche qui démarre dans le navigateur :

```bash
python3 -I 7_moteur/exporter/construire.py  film.dcr  film_web
cd film_web && python3 -m http.server 8000      # puis http://localhost:8000/jouer.html
```

Le pas-à-pas complet, avec des exemples réels, les pièges rencontrés et la façon de lire chaque fichier, se trouve dans **[docs/MODE_EMPLOI.md](docs/MODE_EMPLOI.md)**.

---

## Contenu

| dossier | rôle |
|---|---|
| [`1_extraire/`](1_extraire) | `dcr_extraire.py` : sort les ressources d'un `.dcr` / `.cct` (format « afterburned » compressé) ou d'un `.dir` / `.dxr` |
| [`2_analyser/`](2_analyser) | `film_infos.py`, `membres.py`, `lingo_decompiler.py`, `lingo_desassembler.py`, `lingo_vers_js.py` (scripts traduits en JavaScript), `partition.py`, `images_extraire.py`, `sons_extraire.py`, `xmed_voir.py` (styles des textes) |
| [`3_lecteur_shockwave/`](3_lecteur_shockwave) | `hote.c` : un mini-navigateur NPAPI qui fait tourner le plugin Shockwave sous Wine ; `pilote.py` : captures et souris à des instants précis ; scripts d'installation |
| [`4_mesurer/`](4_mesurer) | `mesurer.py` (positions et couleurs), `ajuster_police.py` (taille et espacement d'un texte), `chronometrer.py` (rythme réel), `superposer.py` (original en rouge, portage en vert) |
| [`5_verifier_portage/`](5_verifier_portage) | `capturer_page.py` : mêmes actions et captures sur le portage, dans Chrome (Playwright) |
| [`6_modele_portage/`](6_modele_portage) | squelette commenté d'un portage : pages HTML et `oeuvre.js` (texte espacé, fondus en pixels, deux pistes son, événements à la manière de Director) |
| [`7_moteur/`](7_moteur) | `exporter/construire.py` : tire du film une ébauche de page web (pas un portage à l'identique) ; `moteur/` : le moteur JavaScript (partition, acteurs, encres, sons, Lingo traduit) ; voir son [LISEZMOI](7_moteur/LISEZMOI.md) |
| [`tests/`](tests) | `test_outils.py` (tests automatiques), `verifier_corpus.py` (bilan sur un dossier de films), `verifier_lingo.py` (les deux reconstitutions du Lingo comparées handler par handler) |

Chaque programme commence par une longue explication du format qu'il lit. Lancé sans argument, il l'affiche.

---

## Prérequis

- **Analyse et mesure** : Python 3, `numpy`, `pillow`, et les polices Liberation (`fonts-liberation`). Ces outils fonctionnent sous Linux, macOS et Windows.
- **Lecteur d'origine** (dossier 3) : Linux avec Wine (32 bits), Xvfb, xdotool, ImageMagick et mingw. Le script `3_lecteur_shockwave/installer.sh` installe tout.
  - **L'installeur Shockwave (Adobe, version 11.5 ou 12 « Full ») n'est pas fourni** : c'est un logiciel propriétaire, à vous procurer.
- **Vérification** (dossier 5) : `playwright`, et Chromium ou Chrome ; pour les autres navigateurs, `playwright install firefox webkit`.
- **Moteur** (dossier 7) : `fonttools`, `ffmpeg`, et les polices libres Liberation et DejaVu (`fonts-liberation`, `fonts-dejavu`).

Sécurité : un `.dcr` téléchargé est une donnée étrangère. Mettez-le seul dans un dossier vide, et lancez Python avec `-I`, comme dans les exemples.

---

## Ce qui est lu

Les outils ont été éprouvés sur 60 fichiers, de Director 6 à 11.5 : 32 `.dcr` de Philippe
Castellin, un fichier de travail `.dir` (« Orion » de Tibor Papp) et les 26 `.dxr` et la
distribution `.cxt` de « La colonie » d'Alexandre Gherban. Au total : 2 193 handlers Lingo,
aucun laissé sans reconstitution, 305 images et textes dessinés, 374 sons, aucune étape en
échec. Pour faire le même bilan sur vos films : `tests/verifier_corpus.py`.

| | éprouvé sur de vrais films | lu d'après le format, jamais vu dans un film |
|---|---|---|
| **Fichiers** | `.dcr` (afterburned), Director 6 à 11.5 ; `.dir`, `.dxr` (protégé) et `.cxt` (distribution externe) de Director 8.5 | `.cst` |
| **Partition** | Director 6 à 11.5, boucles (film loops) | Director 5 |
| **Scripts Lingo** | Director 6 à 11.5 ; dans un `.dir`, le texte d'origine avec ses commentaires ; traduction en JavaScript : les 2 193 handlers traduits, et leur structure identique à celle de la reconstitution en Lingo | — |
| **Textes** | champs, textes (XMED : police, taille, gras, italique, couleur, espacement, alignement), textes enrichis de Director 6 et leur image | souligné |
| **Images** | 1, 8, 16 et 32 bits, JPEG avec ou sans transparence | 2 et 4 bits, palettes propres au film, palette « gris » |
| **Sons** | MP3 (Shockwave Audio), sons non compressés de Director 8.5 et + (→ WAV) | ressources son Mac (→ WAV) |
| **Ébauche dans le navigateur** (7_moteur) | 59 films exportés ; 50 démarrent sans message d'erreur (les autres utilisent des vidéos, des fichiers externes, des adresses Internet disparues ou des acteurs absents du fichier) ; rendu **non comparé** à l'original | — |
| **Autres membres** | formes (rectangle, ovale, ligne), boutons, transitions, polices intégrées (signalées) | — |

Non gérés : les films de Director 4 et antérieurs, les palettes intégrées autres que Mac
et gris, les vidéos (QuickTime, Flash) qu'on récupère à part, les membres 3D (Shockwave 3D).

Si un film résiste, ouvrez une [issue](../../issues) en joignant sa ligne du bilan et le
message d'erreur — mais pas le film lui-même s'il n'est pas à vous. Voir
[CONTRIBUER.md](CONTRIBUER.md).

---

## Tests

```bash
python3 -I tests/test_outils.py                            # décodeurs, sur données fabriquées
python3 -I tests/verifier_corpus.py  mes_films/  bilan/    # bilan sur un dossier de films
python3 -I tests/verifier_lingo.py   bilan/                # Lingo reconstitué contre Lingo traduit
```

---

## Crédits

La structure des fichiers Director a été établie grâce aux travaux publiés de [ProjectorRays](https://github.com/ProjectorRays/ProjectorRays) et du moteur Director de [ScummVM](https://www.scummvm.org). Le codage des styles de texte (format du moteur Paige) vient du lecteur libre [DirPlayer](https://github.com/igorlira/dirplayer-rs) ; il a été réécrit ici et vérifié sur nos œuvres. Le reste a été établi par comparaison avec le lecteur Shockwave 11.5 sous Wine : boîtes et fonds des textes, rythmes réels, rendu des polices.

Les œuvres elles-mêmes restent la propriété de leurs auteurs et ayants droit. Ce dépôt n'en contient aucune.

## Licence

[MIT](LICENSE) © 2026 Entropie. Pour citer ce travail : [CITATION.cff](CITATION.cff).

---

## In English

**Outils_Director** is a set of Python tools to understand, measure and rewrite in
JavaScript works made with Macromedia/Adobe Director and published as Shockwave (`.dcr`),
a format no browser has been able to play since 2019. It was built to save works of
digital poetry from the years 1995-2010.

It does not *play* a movie: it extracts and explains it, so that it can be rewritten
faithfully. `analyser_tout.py film.dcr out/` produces the stage settings, the cast
inventory with texts and styles, the **Lingo scripts decompiled to readable source**, the
score frame by frame, and the bitmaps, JPEGs, pre-rendered rich texts and sounds. Other
tools run the original Shockwave plugin under Wine to capture and time it, measure fonts
and colours on screenshots, and compare the port with the original.

Tested on 60 files from Director 6 to 11.5. A JavaScript engine (7_moteur) builds an automatic draft of a movie in the browser, with its Lingo scripts translated automatically. It is not a faithful port: it is a starting point, to be compared with the original player and corrected work by work. AI agents asked to port a work should start with AGENTS.md (in French). Documentation and code comments are in
French. Issues and contributions are welcome, in English or French.

