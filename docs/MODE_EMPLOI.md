# Outils pour porter des œuvres Director / Shockwave vers le Web

Cette trousse rassemble les outils construits pendant les portages des œuvres de Philippe
Castellin, Alexandre Gherban et Tibor Papp. Tous ces portages suivent la même méthode :

1. **ouvrir** le fichier `.dcr` et en sortir les morceaux ;
2. **comprendre** ce que fait le film : sa distribution, ses scripts Lingo et sa partition ;
3. **regarder tourner** l'original dans le vrai lecteur Shockwave et le mesurer ;
4. **réécrire** l'œuvre en JavaScript ;
5. **comparer** le portage à l'original, capture contre capture, puis corriger.

Les programmes sont écrits en Python 3, sauf l'hôte du lecteur (en C) et le modèle de
portage (en JavaScript). Chacun commence par une longue explication : lancé sans
argument, il l'affiche.

```
outils-director/
├── README.md                 présentation
├── docs/MODE_EMPLOI.md       ce fichier
├── analyser_tout.py          étapes 1 et 2 en une seule commande
├── 1_extraire/
│   └── dcr_extraire.py       sort les morceaux d'un .dcr / .dir / .cct
├── 2_analyser/
│   ├── commun.py             fonctions partagées (distribution, KEYx, textes, palette)
│   ├── film_infos.py         taille de la scène, couleur de fond, tempo, version
│   ├── membres.py            inventaire de la distribution, avec les textes
│   ├── lingo_desassembler.py les scripts Lingo, instruction par instruction
│   ├── partition.py          la partition, image par image
│   ├── images_extraire.py    images -> PNG
│   ├── sons_extraire.py      sons -> MP3 / WAV (et fichiers .swa)
│   └── xmed_voir.py          détail d'un texte : polices, tailles, couleurs, espacement
├── 3_lecteur_shockwave/
│   ├── installer.sh          installe Wine + Shockwave + polices (une seule fois)
│   ├── hote.c / compiler.sh  le « mini-navigateur » qui fait tourner le plugin Shockwave
│   ├── polices.reg           polices de remplacement pour Wine
│   ├── ecran_virtuel.sh      démarre l'écran virtuel Xvfb
│   └── pilote.py             lance un film, capture, bouge et clique la souris
├── 4_mesurer/
│   ├── mesurer.py            positions et couleurs relevées sur une capture
│   ├── ajuster_police.py     retrouve la taille et l'espacement d'un texte mesuré
│   ├── chronometrer.py       rythme réel d'un film (fondus, attentes)
│   └── superposer.py         original en rouge, portage en vert : jaune = identique
├── 5_verifier_portage/
│   └── capturer_page.py      mêmes actions et captures, mais sur le portage dans Chrome
└── 6_modele_portage/
    ├── index.htm             page sur le gabarit du site reboot (contenu-<largeur>, plein écran)
    ├── autonome.html         page autonome
    └── oeuvre.js             squelette commenté : texte espacé, fondus, deux pistes son,
                              événements traités entre deux images
```

---

## 0. Ce qu'il faut installer

Tout a été conçu sous **Linux** (Ubuntu ou Debian).

- **Analyse** (étapes 1 et 2) : il suffit de Python 3, avec `pip install numpy pillow`.
  Ces outils marchent aussi sous Windows et macOS.
- **Mesure** (dossier 4) : les mêmes, plus les polices Liberation
  (`sudo apt install fonts-liberation`).
- **Vrai lecteur** (dossier 3) : Wine, Xvfb, xdotool, ImageMagick et mingw. Le script
  `installer.sh` installe tout.
  - L'installeur de Shockwave (Adobe, version 11.5 ou 12 « Full ») **n'est pas fourni**.
    Gardez précieusement celui que vous avez.
- **Vérification** (dossier 5) : `pip install playwright`, puis `playwright install chromium`.
  Vous pouvez aussi utiliser un Chrome déjà installé, avec `CHROME=/usr/bin/google-chrome`.

Une précaution de sécurité : un `.dcr` téléchargé est une donnée étrangère. Mettez
chaque fichier dans **un dossier vide à lui**, et lancez Python avec `-I` comme dans les
exemples. Ainsi, un fichier piégé posé à côté ne peut pas être exécuté par erreur.

---

## 1. Ouvrir le film

```
python3 -I analyser_tout.py  /chemin/vers/film.dcr  analyse_film
```

Cette commande crée `analyse_film/` :

| fichier          | contenu                                                        |
|------------------|----------------------------------------------------------------|
| `x/`             | les morceaux bruts : `0591_XMED.bin`, `0003_KEYx.bin`…        |
| `infos.txt`      | scène 800 x 600, fond, tempo, version de Director              |
| `membres.txt`    | chaque membre : type, nom, morceaux, texte                     |
| `lingo.txt`      | les scripts                                                    |
| `partition.txt`  | ce qui change à chaque image (+ `frames.json`)                 |
| `images/`        | les images en PNG                                              |
| `sons/`          | les sons                                                       |

Chaque outil peut aussi être relancé seul, par exemple :
`python3 -I 2_analyser/partition.py analyse_film/x > partition.txt`.

### Lire `infos.txt`

```
scène      : 800 x 600
fond       : palette n° 255 -> rgb(0, 0, 0)
tempo      : 19 images par seconde
version    : 0x782 -> Director 11.5
```

La taille de la scène est celle du canevas du portage. C'est aussi elle qui donne la
classe `contenu-800` de la page.

**Méfiance avec le tempo** : ce n'est qu'un maximum. Voir l'étape 3.

### Lire `membres.txt`

```
  38  Xtra (texte, Flash...) « SILART »  [Thum, XMED]  polices ['Geneva', 'Arial']
        texte : "si l'art "
  74  script                 « lanceson »  []
```

Le **numéro** est celui de la case dans la distribution.

> ⚠ **Piège n° 1, la numérotation des membres.** Dans certains films, la partition
> compte les membres avec un décalage de 1 ou 2 (pour « Un Pequeño Versilio », il
> fallait prendre la case n-2). Vérifiez toujours sur un membre facile à reconnaître,
> comme un texte, en comparant `membres.txt` et `partition.txt`.
>
> L'ordre des distributions suit les numéros de fichiers, pas forcément celui de
> Director. La distribution « interne » est celle qui contient les scripts.

### Lire `lingo.txt`

```
=== script n°3 (ressource 570)
  (membre 3 de la distribution 1)

  on exitFrame me
    -- variables locales : t, i, z, son2
       0  pushInt16         5
       3  pushInt16         253
       6  pushArgList       1
       8  extCall           19 random
      10  pushInt16         7
      13  set               6 (sprite.foreColor)
```

**Comment lire le bytecode.** Lingo compilé est une machine à pile. On lit de haut en
bas en empilant les valeurs. Une commande (`extCall`) consomme ses arguments ; une
affectation (`set`) consomme la valeur et le numéro.

Dans l'exemple : `5`, puis `random(253)`, puis `7`, puis `set 6`. Le numéro de
propriété 7, dans la famille 6 (sprite), est foreColor. La ligne se lit donc :

```
set the foreColor of sprite 5 to random(253)
```

Les annotations entre parenthèses viennent d'une petite table de propriétés connues,
dans `lingo_desassembler.py`. Complétez-la quand vous en découvrez une nouvelle.

Repères utiles :

- `jmpIfZ … -> 61` : « si faux, aller à 61 ». `endRepeat … -> 31` : retour au début d'une
  boucle `repeat`.
- `theBuiltin frame` + `extCall go` = `go the frame` (rester sur l'image : une
  attente).
- `get 7 (film.timer)` = `the timer`. Les durées Lingo sont en **ticks** : 60 par seconde.
- `puppetSound 2, "son8"` : joue un son sur la piste 2. `soundBusy(1)` : la piste 1
  joue encore.
- `gotoNetPage` : ouvre une page web. `play movie` / `gotoNetMovie` : passe à un autre
  film.

### Lire `partition.txt`

```
2 S=1:80 | Tr=1:81 | 5:1:38 copie@114,270 601x28 fg255 bg0 | 11:1:68 copie@-4,544 804x56 fg255 bg0 [(1, 48, '')]
3 S=1:79 | -Tr | -5
```

Cela se lit ainsi :

- **image 2** : le script d'image est le membre 80, et la transition le membre 81 ;
- **piste 5** : le membre 38, encre « copie », en (114, 270), de 601×28 ;
- **piste 11** : le « R », qui porte le comportement 48 ;
- **image 3** : le script 79 ; la transition et la piste 5 disparaissent.

Les **repères** (`repères : [(104, 'TELE')]`) sont les noms des images utilisés par
`go "TELE"`.

Une **transition** est un membre. Son « spec » (dans `membres.txt`) se lit
`00 08 34 02 07d0`, c'est-à-dire morceau 8, type 0x34 et durée 0x7d0 = 2000 ms. Types
rencontrés :

| code | effet                       |
|------|-----------------------------|
| 0x17 | dissolve pixels fast        |
| 0x33 | dissolve pixels             |
| 0x34 | dissolve bits               |

### Les textes en détail

```
python3 -I 2_analyser/xmed_voir.py analyse_film/x/0694_XMED.bin
```

Le programme affiche les sections du texte : le texte, les polices et les styles.
Exemple de style : `2 0 A 2 1 0 BB00 0 FFFF 0 A0000 0 3 0 10000` se lit ainsi :

- `2` : italique ;
- `A` : 10 points ;
- `BB00` : gris BB ;
- `3` : police n° 3 (Times New Roman) ;
- `10000` : espacement des lettres de 1 pixel.

Ce format n'est pas documenté. Ces correspondances ont été établies par comparaison
avec le vrai lecteur : elles sont détaillées en tête du programme.

---

## 2. Installer le vrai lecteur (une seule fois)

```
cd 3_lecteur_shockwave
./installer.sh  /chemin/Shockwave_Installer_Full.exe   [/chemin/QuickTimeInstaller.exe]
```

Le script crée un « faux disque C: » Wine dans `3_lecteur_shockwave/pfx/`, y installe
Shockwave, déclare les polices de remplacement et compile `hote.exe`. Le fonctionnement
de l'hôte est expliqué en tête de `hote.c`.

> L'installeur Shockwave est lancé en mode silencieux (`/S`). Si votre version attend
> malgré tout un clic, faites une capture de l'écran virtuel pour voir où elle en est
> (`import -display :77 -window root /tmp/ecran.png`), puis cliquez avec
> `xdotool mousemove X Y click 1`.

Copiez ensuite le film **avec tous les fichiers qu'il appelle** (autres `.dcr`,
`.cct`, `.swa`, vidéos) dans `pfx/drive_c/films/<nom>/`. Pour Windows, ce dossier
s'appelle `C:\films\<nom>\`.

---

## 3. Regarder tourner l'original, et le mesurer

```
./3_lecteur_shockwave/ecran_virtuel.sh          # si l'écran virtuel n'est pas lancé
cat > /tmp/s.json <<'FIN'
[["move", 0.5, 790, 10], ["cap", 2], ["cap", 5], ["clic", 6, 190, 278], ["cap", 9]]
FIN
CONDS='[[400,300,0,0,0]]' python3 3_lecteur_shockwave/pilote.py 'C:\films\silart\startexpo.dcr' 800 600 se /tmp/s.json
```

Les captures arrivent dans `/tmp/se_2.png`, `/tmp/se_5.png`… Le temps 0 est le moment
où le pixel (400, 300) est devenu noir : c'est la condition `CONDS`. La première action
`move` écarte la souris dans un coin, pour qu'elle ne survole rien par hasard.

### Positions et couleurs

```
python3 4_mesurer/mesurer.py /tmp/se_2.png
lignes 200-212  x 322-447  couleur principale (187, 187, 187)    321 pixels
lignes 235-246  x 345-425  couleur principale (255, 0, 0)        125 pixels
```

### Taille et espacement d'un texte

```
python3 4_mesurer/ajuster_police.py "si l'art..." 125 12 --police sans-gras
écart  taille  espacement  largeur  hauteur
  0.1    16 px     6.5 px    124.9     12
  1.5    17 px     6.0 px    123.5     12
```

On retient la proposition qui s'accorde avec le fichier : `xmed_voir.py` y donnait
18 points et un espacement de 6. On choisit donc 17 px et 6.

### Le rythme réel

Faites des captures toutes les 0,2 s, puis :

```
python3 -c "import json; json.dump([['cap', round(1+i*0.2,1)] for i in range(100)], open('/tmp/s.json','w'))"
CONDS='[[400,300,0,0,0]]' python3 3_lecteur_shockwave/pilote.py 'C:\films\silart\SILARTvisuelle.dcr' 800 600 vq /tmp/s.json
python3 4_mesurer/chronometrer.py "/tmp/vq_*.png"
```

> ⚠ **Piège n° 2, le temps.** Le tempo, les `the timer < 150` et la durée annoncée
> des transitions ne donnent pas le rythme vu à l'écran. Pour « Si l'art... », le
> fichier annonçait un fondu de 2 s et une attente de 2,5 s. À l'écran, on mesure un
> fondu de 1,8 s et un vers affiché 2 s, soit un cycle de 3,85 s. **On reproduit
> toujours ce qui est mesuré.**

> ⚠ **Piège n° 3, les polices.** Wine remplace les polices absentes : voir
> `polices.reg`. Arial, Times et Courier sont remplacées par des polices de mêmes
> dimensions : les positions mesurées sont donc fiables. Les autres polices sont à
> regarder de près. Geneva, police Mac, devient Liberation Sans ; « Arno Pro »,
> absente, tombe sur une police quelconque.

> ⚠ **Piège n° 4, la palette.** En 8 bits, `foreColor = 78` est un numéro dans la
> palette système Mac. `commun.palette_systeme()` la reconstitue : 0 = blanc,
> 255 = noir.

---

## 4. Écrire le portage

Partez de `6_modele_portage/`. Copiez le dossier, renommez `oeuvre.js`, puis remplacez
la partie « L'ŒUVRE ». Le squelette contient déjà :

- le **texte avec espacement des lettres** (`espace`, `centre`, `aGauche`). `aGauche`
  place le bord gauche de l'encre exactement là où `mesurer.py` l'a relevé ;
- les **fondus en pixels** (`montrer(durée, largeur_bloc, hauteur_bloc, suite)`).
  Relevez la taille des blocs sur une capture prise pendant un fondu ;
- **deux pistes son** (`jouer`, `arreter`, `occupe`), sur le modèle de puppetSound et
  soundBusy ;
- des **événements traités entre deux images**, comme dans Director : un clic pendant
  une transition ou une boucle d'attente n'agit qu'après.

Règles des pages, sur le gabarit du site reboot :

- la classe `contenu-<largeur de la scène>` : `contenu-640`, `contenu-800`… ;
- `data-plein-ecran` : `4x3`, `16x9`, ou les dimensions exactes (`600x600`) ;
- les crédits (Auteur, Titre, Date, Source DOC(K)S, « Publication sur le Web en 2026 par
  Entropie »), puis la note sur les droits ;
- titres et dates : ceux de DOC(K)S. Signalez quand l'œuvre affiche autre chose ;
- œuvre sonore : soit un bouton « Démarrer + Activer le son », soit un premier clic
  qui fait partie de l'œuvre (comme le menu de « Si l'art... ») ;
- majuscules accentuées (É, À…) : la lettre doit garder la hauteur de la même lettre
  sans accent.

---

## 5. Comparer, puis corriger

```
python3 5_verifier_portage/capturer_page.py  mon_portage/autonome.html  800 600  po /tmp/s.json
python3 4_mesurer/superposer.py  /tmp/se_5.png  /tmp/po_5.png  /tmp/comparaison.png --zone 140,190,640,390 --zoom 2
```

Lisez `comparaison.png` ainsi :

- **jaune** : présent dans les deux images ;
- **rouge** : seulement dans l'original ;
- **vert** : seulement dans le portage.

Un décalage d'un pixel se voit comme un liseré. Corrigez, puis recommencez jusqu'à ce que
tout soit jaune. Les erreurs JavaScript de la page s'affichent à la fin de
`capturer_page.py`.

Pour les durées, faites passer la série du portage dans `chronometrer.py` et comparez
les deux courbes.

---

## 6. Limites connues

- `dcr_extraire.py` est éprouvé sur les `.dcr` (fichiers « afterburned »). La lecture des
  `.dir` / `.dxr` non compressés suit la documentation du format, mais aucun fichier de
  ce type n'a servi à la tester.
- `partition.py` lit les partitions de Director 7 et suivants. Celles de Director 6 et
  antérieurs ont une autre structure, non gérée.
- `images_extraire.py` lit les images en 8 et 32 bits, et en 1 bit. Le 16 bits et les
  palettes propres au film ne sont pas gérés : les couleurs seraient fausses.
- `sons_extraire.py` lit les MP3 de Shockwave. La conversion des sons Mac non compressés
  en WAV suit le format publié, mais aucune de nos œuvres n'en contenait.
- Les styles XMED sont décodés par observation (`xmed_voir.py`) et non d'après une
  documentation.
- Ces outils servent à **comprendre** un film pour le réécrire. Ils ne **jouent** pas
  un `.dcr`.
  - Pour essayer de lire un film directement dans le navigateur, il existe DirPlayer
    (https://github.com/igorlira/dirplayer-rs), un émulateur Shockwave en Rust compilé
    en WebAssembly, sous licence GPL-3.0.

## Crédits techniques

La structure des fichiers Director a été établie grâce aux travaux publiés de
**ProjectorRays** (https://github.com/ProjectorRays/ProjectorRays) et du moteur Director
de **ScummVM** (https://www.scummvm.org). Le reste (styles XMED, rythmes réels, rendu des
polices) a été établi par comparaison avec le lecteur Shockwave 11.5 sous Wine.
