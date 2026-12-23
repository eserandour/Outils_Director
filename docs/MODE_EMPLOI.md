# Outils pour porter des œuvres Director / Shockwave vers le Web

Cette trousse rassemble les outils construits pendant les portages des œuvres de Philippe
Castellin, Alexandre Gherban et Tibor Papp. Tous ces portages suivent la même méthode :

1. **ouvrir** le fichier `.dcr` et en sortir les morceaux ;
2. **comprendre** ce que fait le film : sa distribution, ses scripts Lingo et sa partition ;
3. **regarder tourner** l'original dans le vrai lecteur Shockwave et le mesurer ;
4. **réécrire** l'œuvre en JavaScript, éventuellement à partir de l'ébauche du moteur (section 6) ;
5. **comparer** le portage à l'original, capture contre capture, puis corriger.

Les programmes sont écrits en Python 3, sauf l'hôte du lecteur (en C) et le modèle de
portage (en JavaScript). Chacun commence par une longue explication : lancé sans
argument, il l'affiche.

```
Outils_Director/
├── README.md                 présentation
├── docs/MODE_EMPLOI.md       ce fichier
├── analyser_tout.py          étapes 1 et 2 en une seule commande
├── 1_extraire/
│   └── dcr_extraire.py       sort les morceaux d'un .dcr / .dir / .cct
├── 2_analyser/
│   ├── commun.py             fonctions partagées (distribution, KEYx, textes, palette)
│   ├── film_infos.py         taille de la scène, couleur de fond, tempo, version
│   ├── membres.py            inventaire de la distribution, avec les textes
│   ├── lingo_decompiler.py   les scripts Lingo, reconstitués et lisibles
│   ├── lingo_vers_js.py      les mêmes, traduits en JavaScript (comme dans le moteur)
│   ├── lingo_desassembler.py les scripts Lingo, instruction par instruction
│   ├── partition.py          la partition, image par image (et les boucles)
│   ├── images_extraire.py    images -> PNG (et JPEG), textes enrichis dessinés -> PNG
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
├── 6_modele_portage/
│   ├── index.htm             page de présentation (scène, plein écran, crédits, droits)
│   ├── autonome.html         page autonome
│   └── oeuvre.js             squelette commenté : texte espacé, fondus, deux pistes son,
│                             événements traités entre deux images
├── 7_moteur/
│   ├── exporter/construire.py   tire du film une ébauche de page web
│   ├── moteur/               le moteur JavaScript (partition, acteurs, rendu, sons, Lingo)
│   └── modele/jouer.html     la page produite
└── tests/
    ├── test_outils.py        tests automatiques des décodeurs (données fabriquées)
    ├── verifier_corpus.py    bilan de l'analyse sur tout un dossier de films
    └── verifier_lingo.py     les deux reconstitutions du Lingo, comparées handler par handler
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
| `lingo.txt`      | les scripts Lingo, reconstitués (lisibles)                     |
| `lingo_brut.txt` | les mêmes, instruction par instruction (désassemblés)          |
| `partition.txt`  | ce qui change à chaque image (+ `frames.json`)                 |
| `images/`        | les images en PNG (ou JPEG), et les textes enrichis dessinés   |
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

La taille de la scène est celle du canevas du portage.

**Méfiance avec le tempo** : ce n'est qu'un maximum. Voir l'étape 3.

### Lire `membres.txt`

```
Distribution 1 « Interne » : membres 1 à 89
  38  Xtra (texte, Flash...) « SILART »  [Thum, XMED]  polices ['Geneva', 'Arial']
        texte : "si l'art "
        début du texte : Arial 24 pt, couleur (187, 187, 187), espacement -1, alignement : centre
  74  script                 « lanceson »  []
```

La police, la taille, le gras et l'italique sont ceux que l'auteur avait choisis. Ce
que le public voyait pouvait différer : une police Mac (Geneva, Chicago, Courier, Apple
Chancery…) absente d'un PC y était remplacée par une autre. Pour ces polices-là, comparez
avec une capture du vrai lecteur (étape 3) et décidez quel rendu le portage doit suivre.

Les **numéros** sont ceux de Director, ceux qu'utilisent la partition et les scripts.
Une distribution ne commence pas toujours au membre 1 : le premier numéro (« minMember »)
est lu dans la liste des distributions du film (morceau MCsL). Dans « Un Pequeño
Versilio », par exemple, la distribution commence au membre 2. Les distributions sont
dans l'ordre de Director (1 = la distribution interne en général).

### Lire `lingo.txt`

`lingo_decompiler.py` reconstitue les scripts sous une forme proche de celle qu'avait
écrite l'auteur :

```
-- script n°3 : membre 3 de la distribution 1
on exitFrame me
  set the foreColor of sprite 5 to random(253)
  startTimer()
  t = random(150)
  repeat while the timer < t
    if soundBusy(1) = 1 and soundBusy(2) = 0 then
      puppetSound(2, son2)
      updateStage()
    end if
  end repeat
  go(the frame)
end
```

Si le film est un fichier de travail (`.dir`), Director y a gardé le texte même que
l'auteur avait tapé, avec ses commentaires : c'est lui que `lingo.txt` montre alors
(« texte d'origine, conservé dans le fichier »). Pour voir quand même la reconstitution :
`lingo_decompiler.py dossier/x --decompiler`.

Dans un `.dcr`, les noms des variables et des paramètres sont ceux d'origine (ils restent dans le
fichier) ; les commentaires, eux, ont disparu à la compilation. Les structures `if` /
`else`, `repeat while`, `repeat with`, `case`, `exit repeat` sont reconnues ; ce qui ne
l'est pas est signalé par `-- ?` (sur nos films : rien).

Un script qu'aucun membre ne porte est signalé comme **orphelin** : c'est un reste d'une
version antérieure du film, que Director a gardé dans le fichier mais qui ne sert plus.

Repères utiles :

- `go(the frame)` : rester sur l'image (une attente) ; `go(the frame + 1)` : passer à la
  suivante ; `go("TELE")` : aller au repère TELE.
- `the timer` se compte en **ticks** : 60 par seconde (`the timer < 150` = 2,5 s).
- `puppetSound(2, "son8")` joue un son sur la piste 2 ; `soundBusy(1)` : la piste 1
  joue encore.
- `gotoNetPage(...)` ouvre une page web ; `play(...)` ou `gotoNetMovie(...)` passe à un
  autre film.

**En cas de doute**, `lingo_brut.txt` (produit par `lingo_desassembler.py`) montre les
mêmes scripts instruction par instruction :

```
       0  pushInt16         5
       3  pushInt16         253
       6  pushArgList       1
       8  extCall           19 random
      10  pushInt16         7
      13  set               6 (sprite.foreColor)
```

Lingo compilé est une machine à pile : on lit de haut en bas en empilant les valeurs ;
une commande (`extCall`) consomme ses arguments ; `set 6` consomme le n° de propriété (7,
foreColor dans la famille 6, les sprites), la valeur et le n° du sprite. Les tables de
propriétés connues sont en tête de `lingo_desassembler.py` et de `lingo_decompiler.py` :
complétez-les quand vous en découvrez une nouvelle.

### Les scripts en JavaScript : `lingo.js`

`lingo_vers_js.py` traduit chaque handler en JavaScript, avec le Lingo en commentaire
au-dessus. C'est la traduction même du moteur (section 6), utilisable aussi dans un
portage écrit à la main :

```
"exitframe": function (ctx, args) {
  let v_me = L.arg(args, 0);
  if (L.truth(L.lt(L.the("timer"), 150))) {
    L.call("go", [L.the("frame")], ctx);
  }
}
```

Le code appelle les fonctions du Lingo par l'objet `L` (`L.call` pour une commande,
`L.gp` / `L.sp` pour lire / changer une propriété, `L.the`, `L.add`, `L.eq`...) ; les
globales sont dans `G`, les propriétés du script dans `ctx.p`. Ces fonctions sont celles du
moteur (`7_moteur/moteur/lingo.js` et `lecteur.js`) : dans un portage à la main, on les
reprend, ou l'on remplace chaque appel par ce qui convient à l'œuvre.

**La traduction est vérifiée.** Deux programmes reconstituent les scripts par des chemins
différents : `lingo_decompiler.py` (le texte de `lingo.txt`) et le traducteur du moteur.
`tests/verifier_lingo.py` les compare handler par handler ; sur nos 60 fichiers, les 2 193
handlers ont la même structure (mêmes `if`, boucles, `case`, sorties de boucle) des deux
côtés. Ce n'est pas une preuve que le JavaScript fait tout ce que faisait Director (les
fonctions `L.*` du moteur peuvent différer), mais aucun script n'est plus perdu ni mal
découpé en route.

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

Les **boucles** (film loops) sont de petites partitions rangées dans un membre. Elles
sont décodées à la fin du fichier, de la même façon :

```
=== boucle : membre 82 de la distribution 1 (morceau 343) — 35 images, ...
1 1:-1:83 cache (matte)@539,159 59x27 fg255 bg0
2 1:-1:83 cache (matte)@526,159 59x27 fg255 bg0
```

La distribution `-1` veut dire « celle du film ». Les positions sont relatives : Director
les décale pour que la boucle se place là où l'on a posé son sprite.

Les films de **Director 5 et 6** ont une partition plus compacte (fiches de 24 octets au
lieu de 48) : le programme s'en aperçoit tout seul et le signale (« format Director 5/6 »).
Les couleurs des sprites y sont des numéros de palette.

Une **transition** est un membre. Son « spec » (dans `membres.txt`) se lit
`00 08 34 02 07d0`, c'est-à-dire morceau 8, type 0x34 et durée 0x7d0 = 2000 ms. Types
rencontrés :

| code | effet                       |
|------|-----------------------------|
| 0x17 | dissolve pixels fast        |
| 0x33 | dissolve pixels             |
| 0x34 | dissolve bits               |

### Les images

`images.txt` liste ce que `images_extraire.py` a enregistré dans `images/` :

```
d1 m039 curseuretoile          15×13   16 bits  alignement (7, 6)  -> d1_m039_curseuretoile.png
d1 m013 EPAN                  800×659   JPEG   alignement (400, 300)  -> d1_m013_EPAN.jpg  (JPEG + transparence -> d1_m013_EPAN.png)
d1 m054                       722×25   texte enrichi dessiné     -> d1_m054_texte.png
```

- Les images « bitmap » (1, 2, 4, 8, 16 ou 32 bits) deviennent des PNG. En 8 bits et
  moins, la palette est celle du Mac, ou celle d'un membre « palette » du film.
- Les photos importées en JPEG (Director 8 et suivants) sont recopiées telles quelles,
  sans perte ; si elles ont une transparence, un PNG est fabriqué en plus.
- Les **textes enrichis** de Director 5 et 6 (type « texte enrichi (RTE) ») sont gardés
  dans le fichier déjà dessinés, lissés, avec leurs couleurs : c'est exactement ce que
  voyait le public. Plutôt que de chercher la police, on peut utiliser directement cette
  image dans le portage.

L'**alignement** est le point de l'image qui se pose sur les coordonnées du sprite. Si la
partition dit `@164,-4` et que l'alignement est `(0, 0)`, le coin haut gauche de l'image
est en (164, -4).

### Les textes en détail

```
python3 -I 2_analyser/xmed_voir.py analyse_film/x/0694_XMED.bin
```

```
boîte      : 313 × 11      fond du membre : (0, 0, 0)
polices    : 1 Geneva, 2 Arial, 3 Times New Roman
styles     :  n°  taille  police            style       couleur          espacement
               7     10   Times New Roman   gras ital.  (187, 187, 187)       1
texte      : [7]ph.castellin/Akenaton prod.
paragraphe : centre
```

`[7]` marque l'endroit où commence le style n° 7. Le programme donne la taille de la
boîte, la **couleur de fond du membre**, et pour chaque style la taille (en points), la
police, le gras, l'italique, le soulignement, la couleur et l'espacement des lettres ;
puis l'alignement des paragraphes.
Avec `--brut`, il montre aussi les sections telles quelles.

La couleur de fond compte : avec l'encre « copie », Director « colorise » le texte avec
les couleurs du sprite. Le noir devient la couleur de premier plan du sprite, le blanc
sa couleur de fond, et une autre couleur est combinée (OU binaire) avec la couleur de
premier plan. C'est ce qui explique qu'un texte noté gris sur fond noir s'affiche dans
un bandeau coloré quand le script change la couleur du sprite.

Ce format est celui du moteur de texte Paige, que Director utilisait. Son codage a été
repris des travaux du lecteur libre DirPlayer, puis vérifié sur nos œuvres (détails en
tête de `xmed_voir.py`).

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

La page `index.htm` est volontairement neutre (aucune feuille de style extérieure) :
adaptez-la à votre site. Quelques règles utiles :

- la scène garde la **taille d'origine** (le canevas fait 800 × 600 si le film fait
  800 × 600) ; c'est la page qui l'agrandit ou la réduit, en gardant le rapport ;
- les **crédits** : auteur, titre, date, lien vers la publication d'origine, et qui a
  reprogrammé l'œuvre ; puis une note sur les **droits** (accord des ayants droit, ou
  démarche suivie et moyen de vous contacter) ;
- **titres et dates** : ceux de la publication d'origine ; signalez quand l'œuvre affiche
  autre chose ;
- **œuvre sonore** : soit un bouton « Démarrer + activer le son » (déjà prévu dans le
  modèle, en commentaire), soit un premier clic qui fait partie de l'œuvre (un menu) ;
- **majuscules accentuées** (É, À…) : la lettre doit garder la hauteur de la même lettre
  sans accent.

---

## 5. Comparer, puis corriger

> `capturer_page.py` sait aussi piloter Firefox et WebKit (le moteur de Safari) :
> `--navigateur firefox` ou `--navigateur webkit` ; et essayer la page dans une copie du site :
> `--racine dossier_du_site` (voir l'en-tête du programme).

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

## 6. Tirer une ébauche du film avec le moteur

> **Ce n'est pas un portage.** La page produite est une **ébauche automatique** : elle démarre le film, mais ne le reproduit pas à l'identique. Rythme, polices, encres, textes, sons et comportements peuvent différer de l'original, même quand la console ne signale rien. Un portage fidèle demande ensuite une comparaison capture contre capture avec le vrai lecteur, et des corrections œuvre par œuvre, comme pour les portages publiés sur reboot.

Plutôt que de partir de rien, on peut d'abord tirer du film une ébauche automatique :

```
python3 -I 7_moteur/exporter/construire.py  film.dcr  film_web
cd film_web && python3 -m http.server 8000
```

puis ouvrir `http://localhost:8000/jouer.html` (`jouer.html?debug` affiche le n° de l'image).
Les distributions externes (`.cst`, `.cxt`) doivent être posées à côté du film.

Le programme reprend la scène, la partition, tous les acteurs (images, textes avec leurs vraies
polices, formes, sons) et **traduit les scripts Lingo en JavaScript** (la même traduction que
`lingo.js`, vérifiée contre `lingo.txt` : voir section 1). Le moteur, dans
`film_web/moteur/`, imite ce que fait Director : messages `prepareMovie`, `beginSprite`,
`exitFrame`..., souris, clavier, encres, fondus, traînées, minuteries.

**Lire la console du navigateur (F12).** Le moteur y signale, une fois chacune, les choses
qu'il ne sait pas faire : `gestionnaire inconnu : xxx`, `the xxx non géré`, `handler non
traduit : xxx` (aucun sur nos films)... C'est la liste
de ce qui reste à reprendre. Sur nos 59 films, 50 démarrent sans aucun message ; les
autres appellent des vidéos (QuickTime, Flash), des fichiers externes absents, des adresses
Internet disparues ou des acteurs qui ne sont pas dans le fichier.

**Comparer** ensuite avec le vrai lecteur, comme pour un portage écrit à la main
(sections 3 et 5). C'est indispensable : un film qui démarre sans message diffère presque
toujours de l'original (rythme, polices, couleurs d'une encre, texte mal coupé, sons).

Puis, au choix :

- garder le moteur, et le compléter là où il le faut (le détail est dans
  `7_moteur/LISEZMOI.md`) ; la page `jouer.html` se reprend dans votre gabarit ;
- ou s'en servir comme référence pour une réécriture à la main (section 4), plus légère et
  plus facile à régler finement.

---

## 7. Limites connues

Le tableau de ce qui a été éprouvé, version par version, est dans le README (« Ce qui
est lu »). En résumé :

- Les films essayés vont de Director 6 à 11.5 (22 films). Director 4 et 5 n'ont pas pu
  être essayés : la partition de Director 5 suit la même règle que celle de Director 6,
  mais les fiches des membres de Director 4 ont une autre disposition.
- `dcr_extraire.py` est éprouvé sur les `.dcr` (fichiers « afterburned ») et sur un `.dir`
  non compressé de Director 8.5 (« Orion »), sur des `.dxr` (fichiers protégés) et une
  distribution externe `.cxt` (« La colonie »). Les `.cst` n'ont pas été essayés.
- `images_extraire.py` : les images en 2 et 4 bits, les palettes propres au film et la
  palette « niveaux de gris » suivent le format connu, sans avoir été vues dans un vrai
  film. Les autres palettes intégrées (Windows, arc-en-ciel, pastels…) ne sont pas
  fournies : le programme le signale et prend la palette Mac.
- `sons_extraire.py` lit les MP3 de Shockwave. La conversion des sons Mac non compressés
  en WAV suit le format publié, mais aucune de nos œuvres n'en contenait.
- Les styles des textes (XMED) donnent la police choisie par l'auteur ; une police Mac
  absente d'un PC y était remplacée : vérifier le rendu sur une capture.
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
