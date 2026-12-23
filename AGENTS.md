# AGENTS.md — Porter une œuvre Director avec ces outils

Ce fichier s'adresse à l'IA (ou à la personne) qui doit **porter une œuvre Macromedia
Director** (`.dcr`, `.dir`, `.dxr`) **en une page web en JavaScript**, avec ce dépôt.
Lisez-le en entier avant de commencer : il dit dans quel ordre travailler, ce qu'il faut
vérifier, et quand le travail est terminé. Le détail de chaque outil est dans
[docs/MODE_EMPLOI.md](docs/MODE_EMPLOI.md).

*In English: this file tells an AI agent how to port a Director/Shockwave work to a web page
with these tools. The whole procedure below is in French, like the rest of the repository.*

---

## Le principe

**Porter, c'est reproduire ce que l'on voit et entend dans le vrai lecteur Shockwave.** Pas ce
que le fichier annonce, pas ce qu'on imagine : ce qui se **mesure** sur l'original. Les
scripts, la partition et les membres disent ce que l'œuvre fait ; le vrai lecteur dit comment
cela apparaît à l'écran (rythme, polices, couleurs).

Trois règles d'honnêteté, sans exception :

1. **Ne jamais présenter un résultat non vérifié comme fidèle.** Ce qui n'a pas été comparé à
   l'original est écrit comme tel dans `LISEZMOI_PORTAGE.md` (voir « Livrer »).
2. **L'ébauche du moteur (`7_moteur`) n'est pas un portage.** Elle démarre le film, elle ne le
   reproduit pas à l'identique. Elle sert à comprendre l'œuvre, ou de point de départ.
3. **Quand on ne sait pas, on le dit** et on demande, plutôt que d'inventer (une date, un
   titre, une police, un son manquant).

---

## Ce qu'on vous donne, ce qu'il faut demander

Vous devez avoir :

- **l'œuvre** : le fichier Director, et **tous les fichiers qu'il appelle** (distributions
  `.cst` / `.cxt`, sons `.swa`, vidéos, autres films). `membres.txt`, `lingo.txt` et la console
  du moteur disent ce qui manque ;
- **le modèle de page** : une page du site où l'œuvre sera publiée. Le portage reprend son
  gabarit (en-tête, styles, crédits, pied de page) ;
- **la feuille de style et les scripts du site** que la page modèle appelle (par exemple
  `css/style.css`, le script du plein écran), avec leurs chemins : sans eux, on ne peut pas
  essayer la page telle qu'elle sera en ligne ;
- **les crédits** : auteur, titre, année, publication d'origine, droits (accord des ayants
  droit, ou démarche suivie).

Utile, à demander si cela manque :

- **l'installeur Shockwave** (Adobe, version 11.5 ou 12 « Full »), pour faire tourner
  l'original sous Wine. Il n'est **pas** dans ce dépôt (logiciel propriétaire) : **ne le
  publiez jamais, ne le mettez jamais dans le dépôt ni dans le portage** ;
- à défaut, **des captures ou une vidéo de l'original**, faites par la personne qui vous
  confie l'œuvre ;
- ce que la personne sait de l'œuvre : sur quel ordinateur l'auteur travaillait (Mac ou PC),
  ce qui doit se passer quand on clique, la version de référence s'il y en a plusieurs.

Demandez **une fois**, au début, tout ce qui manque ; puis avancez avec ce que vous avez, en
notant ce qui n'a pas pu être fait.

---

## Sécurité

- Un fichier Director reçu est une **donnée étrangère** : mettez-le seul dans un dossier vide,
  à part de vos scripts, et lancez Python avec **`-I`** (comme dans toutes les commandes
  ci-dessous).
- **Les œuvres ne vont jamais dans ce dépôt** : elles appartiennent à leurs auteurs.

---

## La procédure

### 0. Vérifier l'environnement (2 minutes)

```bash
pip install -r requirements.txt        # (--break-system-packages si l'environnement l'exige)
python3 -I tests/test_outils.py        # doit finir par « OK »
```

Le moteur (étape 2) demande aussi `ffmpeg` et les polices Liberation et DejaVu ; le vrai
lecteur (étape 3) demande Wine 32 bits, Xvfb, xdotool et ImageMagick
(`3_lecteur_shockwave/installer.sh` installe tout).

### 1. Analyser l'œuvre

```bash
python3 -I analyser_tout.py  oeuvre/film.dcr  analyse/
```

Lisez, dans cet ordre :

| fichier | ce qu'il vous apprend |
|---|---|
| `infos.txt` | taille de la scène, couleur du fond, tempo, version de Director, **Mac ou PC** (RIFX = enregistré sur Mac, XFIR = sur PC) |
| `membres.txt` | tous les membres : images, textes **avec leurs polices, tailles, couleurs, espacements**, sons, scripts |
| `lingo.txt` | les scripts, lisibles ; c'est le cœur de l'œuvre |
| `partition.txt` | image par image : quels membres, où, avec quelle encre ; scripts d'image, transitions, repères |
| `images/`, `sons/` | les médias, prêts à servir |
| `lingo.js` | les mêmes scripts traduits en JavaScript (utile pour un portage à la main aussi) |

Écrivez ensuite, pour vous, **une description de l'œuvre en quelques lignes** : ce qu'on voit,
dans quel ordre, ce qui réagit à la souris ou au clavier, ce qui est tiré au hasard, ce qui
boucle, les sons. Notez aussi ce qui manque (fichiers externes, adresses Internet disparues).

### 2. Tirer l'ébauche du moteur

```bash
python3 -I 7_moteur/exporter/construire.py  oeuvre/film.dcr  ebauche/
cd ebauche && python3 -m http.server 8000      # puis http://localhost:8000/jouer.html
```

Ouvrez la console du navigateur (F12) : le moteur y écrit ce qu'il ne sait pas faire
(`gestionnaire inconnu`, `the xxx non géré`, `acteur inconnu`, `handler non traduit`).
L'ébauche montre l'œuvre en mouvement ; elle aide à comprendre la partition et les scripts.
**Elle n'est pas le portage.**

### 3. Regarder tourner l'original, et le mesurer

C'est l'étape qui fait la différence entre une ébauche et un portage. Avec l'installeur
Shockwave :

```bash
3_lecteur_shockwave/installer.sh  Shockwave_Installer_Full.exe
# puis copier l'œuvre dans 3_lecteur_shockwave/pfx/drive_c/films/oeuvre/
python3 3_lecteur_shockwave/pilote.py 'C:\films\oeuvre\film.dcr' 800 600 orig script.json
```

`script.json` dit quand capturer, déplacer la souris, cliquer (voir l'en-tête de `pilote.py`).
Puis mesurez, avec les outils du dossier 4 :

- **le rythme réel** (`chronometrer.py`) : captures toutes les 0,2 s ;
- **les positions et les couleurs** (`mesurer.py`) ;
- **la taille et l'espacement d'un texte** (`ajuster_police.py`).

Sans installeur ni captures fournies : continuez, mais **tout ce qui dépend de l'original est
« non vérifié »** et sera écrit ainsi dans `LISEZMOI_PORTAGE.md`.

### 4. Écrire le portage

**Méthode par défaut : écrire le portage à la main**, à partir de `6_modele_portage/`
(`oeuvre.js` : texte espacé, fondus en pixels, deux pistes son, événements traités entre deux
images comme dans Director), en s'aidant de `lingo.txt` et de `lingo.js`. C'est ainsi qu'ont
été faits les portages publiés : le code est court, lisible et réglé finement sur l'original.

Pour une œuvre très riche en scripts, on peut partir de l'ébauche du moteur ; alors **les
corrections propres à l'œuvre vont dans un fichier à part** (`oeuvre_corrections.js`, chargé
après le moteur), jamais dans le code du moteur lui-même, pour qu'une mise à jour du moteur ne
les efface pas. Dites lequel des deux chemins vous avez pris, et pourquoi.

Dans tous les cas :

- **reproduire ce qui est mesuré** (étape 3), pas ce que le fichier annonce ;
- la scène garde **sa taille d'origine** ; c'est la page qui l'agrandit ou la réduit ;
- **le hasard reste du hasard** (`random(n)` de Lingo : 1 à n) ;
- les **bizarreries de l'auteur se gardent** quand elles changent ce qu'on voit : un
  `repeat with i = 1 to i = 20` ne tourne pas, une couleur « fausse » reste fausse ;
- un son ne peut partir qu'après un geste de la personne (règle des navigateurs) : un bouton
  « Démarrer », ou un premier clic qui fait partie de l'œuvre.

### 5. Mettre le portage dans la page modèle

Reprenez le gabarit de la page modèle tel quel (styles, en-tête, menus, pied de page) ;
remplacez seulement l'œuvre, le titre, les crédits et la note sur les droits. Si le modèle a
des classes de mise en page qui dépendent de la largeur, choisissez celle qui correspond à
**la largeur de la scène** de cette œuvre, pas celle de la page modèle.

Crédits : auteur, titre, date et lien de la publication d'origine, qui a reprogrammé l'œuvre ;
note sur les droits. Titres et dates : ceux de la publication d'origine.

**Essayer la page dans le site.** Reconstituez une copie minimale du site, avec la feuille de
style et les scripts fournis, aux mêmes chemins relatifs que la page modèle, et placez-y le
portage. `capturer_page.py --racine` sert cette copie et signale les fichiers introuvables
(erreurs 404 dans la console). Sans la feuille de style, dites que la page n'a pas été essayée
dans le site.

**Les polices fournies.** Une police jointe au portage doit être **libre** (licence OFL, GUST,
Apache…) : mettez son fichier de licence à côté d'elle, dans l'archive. Jamais une police
commerciale ou propre à un système (Apple Chancery, Geneva, Arial…) : celles-là s'appellent par
leur nom dans le CSS ou le canevas, avec une police libre voisine en remplacement.

**Les liens de l'œuvre.** Un lien qui ne répond plus se **garde tel quel** : il fait partie de
l'œuvre. Signalez-le dans `LISEZMOI_PORTAGE.md` et à la personne, avec, si elle existe, l'adresse
d'une copie archivée (Wayback Machine, `web.archive.org`) proche de la date de l'œuvre ; c'est à
elle de choisir. Rendez l'adresse facile à changer (une seule ligne).

### 6. Comparer, puis corriger

```bash
python3 5_verifier_portage/capturer_page.py  portage/autonome.html  800 600  port  script.json
python3 4_mesurer/superposer.py  /tmp/orig_3.png  /tmp/port_3.png  diff.png
```

`autonome.html` (fourni dans `6_modele_portage/`) montre l'œuvre seule, sans le gabarit,
pour que les captures soient à la taille de la scène ; gardez-le dans le portage. Mêmes
instants, mêmes gestes que pour l'original.

**Plusieurs navigateurs.** Comparez dans Chromium, puis essayez au moins une fois dans Firefox et
WebKit (le moteur de Safari) : `--navigateur firefox` ou `--navigateur webkit`. Si un navigateur
n'est pas installable dans votre environnement, dites-le. WebKit n'est pas Safari : le rendu
dans le vrai Safari reste à regarder sur un Mac ou un iPhone. `superposer.py` montre l'original en rouge
et le portage en vert : ce qui coïncide devient jaune. Corrigez, recapturez, recommencez.

À vérifier à chaque fois :

- **les positions** au pixel près, et **les couleurs** ;
- **les polices** : celles que l'auteur a choisies (voir « Pièges ») ;
- **les majuscules accentuées** (É, À, Ê…) : la lettre doit avoir **exactement la même hauteur**
  que la même lettre sans accent, l'accent se plaçant au-dessus ;
- **le rythme** : durées des fondus, des attentes, des boucles ;
- **les sons** : départ, superposition, fin ;
- **les réactions** à la souris et au clavier ;
- **la console du navigateur** : aucune erreur, dans chaque navigateur essayé ;
- **les polices jointes** : libres, avec leur licence ;
- **les liens** : ouverts au moins une fois ; un lien mort est signalé.

### 7. Livrer

Le portage se livre **complet, dans une seule archive** (page, JavaScript, images, sons,
polices libres s'il en faut), prêt à être déposé tel quel, avec un fichier
**`LISEZMOI_PORTAGE.md`** qui dit :

- l'œuvre, le fichier d'origine, la méthode suivie (à la main ou à partir du moteur) ;
- **ce qui a été comparé à l'original, et comment** (instants capturés, mesures) ;
- **les écarts connus** et ce qui n'a pas pu être vérifié ;
- les choix faits faute de mieux (une police de remplacement, un fichier manquant) ;
- les fichiers externes absents, s'il y en a ;
- les navigateurs essayés, et si la page a été essayée dans le site (feuille de style) ;
- les liens morts, avec la copie archivée si vous l'avez trouvée ;
- les polices jointes et leur licence.

---

## Quand est-ce terminé ?

Le portage est terminé quand :

1. chaque partie de l'œuvre décrite à l'étape 1 existe dans le portage ;
2. les captures du portage et de l'original coïncident aux mêmes instants, ou les écarts
   restants sont expliqués dans `LISEZMOI_PORTAGE.md` ;
3. le rythme mesuré sur le portage est celui de l'original ;
4. la console du navigateur ne montre aucune erreur ;
5. l'archive complète et `LISEZMOI_PORTAGE.md` sont livrés.

Sans original à comparer, seuls 1, 4 et 5 sont possibles : dites-le clairement.

---

## Pièges connus

Tirés des portages déjà faits (le détail est dans [docs/MODE_EMPLOI.md](docs/MODE_EMPLOI.md)) :

- **Le temps.** Le tempo, les `the timer < 150` et les durées de transition annoncées ne
  donnent pas le rythme vu à l'écran ; « Si l'art... » annonçait 2 s de fondu, on en mesure
  1,8. On reproduit ce qui est mesuré. `the timer` compte en ticks (60 par seconde).
- **Les polices.** Le fichier dit la police choisie par l'auteur (`membres.txt`,
  `xmed_voir.py`). Sous Wine, les polices absentes sont remplacées : Arial, Times et Courier
  par des polices de mêmes dimensions (positions fiables), les autres non. Si l'auteur
  travaillait sur **Mac** (fichier RIFX, ou ce que dit la personne), suivez le rendu Mac des
  polices qu'il a choisies, pas le rendu PC de Wine ; la table `FXmp` du fichier donne la
  correspondance Mac → Windows que Director appliquait (Geneva → MS Sans Serif, Chicago →
  System, New York → MS Serif).
- **La palette.** En 8 bits, `foreColor = 78` est un numéro dans la palette système Mac
  (`commun.palette_systeme()` : 0 = blanc, 255 = noir).
- **Les encres.** « Fond transparent » (36), « copie » (0), « cache » (8) ne donnent pas le
  même résultat sur un texte et sur une image ; regardez l'original.
- **Le texte en Director 11** est en UTF-8, avant en MacRoman ; un accent qui s'affiche mal
  vient souvent de là.
- **Les fichiers externes** (`.swa`, vidéos QuickTime ou Flash, autres films, adresses
  Internet) ne sont pas dans le `.dcr` : il faut les demander, ou dire qu'ils manquent.
- **Les scripts orphelins** (`lingo.txt` le signale) sont des restes d'une ancienne version :
  ils ne servent pas.
- **Plusieurs fichiers pour une œuvre** : certaines œuvres en enchaînent plusieurs (`play`,
  `gotoNetMovie`) ; le portage les réunit en une page, ou en plusieurs si l'œuvre l'exige.
- **Le hasard** empêche de comparer pixel par pixel : comparez alors ce qui est affiché (quels
  éléments, où, de quelles couleurs), et plusieurs tirages.

---

## Où chercher

| besoin | où |
|---|---|
| comment lire chaque fichier d'analyse | [docs/MODE_EMPLOI.md](docs/MODE_EMPLOI.md), section 1 |
| installer et piloter le vrai lecteur | [docs/MODE_EMPLOI.md](docs/MODE_EMPLOI.md), sections 2 et 3 ; en-tête de `3_lecteur_shockwave/pilote.py` |
| mesurer | `4_mesurer/*.py` (chaque programme lancé sans argument explique son usage) |
| le modèle de portage | `6_modele_portage/` et [docs/MODE_EMPLOI.md](docs/MODE_EMPLOI.md), section 4 |
| le moteur et son ébauche | [7_moteur/LISEZMOI.md](7_moteur/LISEZMOI.md) |
| ce qui est lu ou non, version par version | [README.md](README.md), « Ce qui est lu » |
| un outil qui se trompe | [CONTRIBUER.md](CONTRIBUER.md) |
