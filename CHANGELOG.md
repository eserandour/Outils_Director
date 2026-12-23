# Historique

## 1.1 — 23 décembre 2026

**Plus d'œuvres lues**

- Partition des films **Director 5 et 6** (fiches de 24 octets), vérifiée sur un film
  Director 6.
- **Boucles** (film loops) : leurs petites partitions sont décodées à la fin de
  `partition.txt`.
- Images **JPEG** (Director 8 et +) recopiées sans perte, avec leur **transparence** dans
  un PNG à part.
  Elles sont reprises aussi quand le fichier annonce des pixels bruts qu'il ne contient pas.
- Images **16 bits** ; images 2 et 4 bits et **palettes** propres au film (d'après le
  format).
- **Textes enrichis** de Director 5-6 : leur texte dans `membres.txt`, et leur image déjà
  dessinée, lissée, en couleurs, dans `images/`.
- Fichiers de travail **`.dir`** non compressés, éprouvés sur « Orion » (Director 8.5) :
  `lingo.txt` y montre le **texte d'origine** des scripts, commentaires compris.
- Fichiers **`.dxr`** (protégés) et distributions externes **`.cxt`**, éprouvés sur les 27
  fichiers de « La colonie » ; les polices intégrées (membres « police », format PFR) sont
  signalées dans `membres.txt`.
- Sons **non compressés** de Director 8.5 et + (morceaux sndH / sndS) → WAV.
- `membres.txt` décrit aussi les **formes** (rectangle, ovale, ligne, couleurs, trait) et
  les **boutons**.

**Porter avec une IA**

- Nouveau `AGENTS.md` : la procédure de portage pour une IA (ou une personne) qui reçoit une
  œuvre, ce dépôt et une page modèle : étapes, vérifications, définition de « terminé »,
  livraison avec `LISEZMOI_PORTAGE.md`, pièges connus. `CLAUDE.md` y renvoie. Éprouvé sur
  « Sans_Titre » par une IA sans autre consigne ; complété ensuite : feuille de style du site,
  plusieurs navigateurs, polices libres avec licence, liens morts.
- `capturer_page.py` : options `--navigateur firefox|webkit` (WebKit, le moteur de Safari) et
  `--racine` (essayer la page dans une copie du site) ; les erreurs de la console sont
  signalées aussi.

**Le moteur (7_moteur)**

- `7_moteur/exporter/construire.py` tire d'un film une **ébauche** de page web : partition,
  acteurs, encres, fondus, sons, et scripts Lingo **traduits automatiquement en JavaScript**.
  Ce n'est pas un portage à l'identique : le rendu reste à comparer à l'original.
- Le moteur vient des portages de « La colonie » et de « Carte du tendre », rendu générique :
  polices libres par famille, minuteries `timeout`, `getNetText`, `delay`, `marker`,
  préférences, visibilité des pistes gardée comme dans Director.
- Ajouts venus d'un lot de 10 nouveaux films de Philippe Castellin : paramètres de
  comportement qui citent un acteur (`member 27 of castLib 1`), `findPos` sur une liste simple,
  `textFont` / `textSize` / `textStyle`, `getStreamStatus`, `gotoNetMovie`, les deux écritures
  de `timeout().new(...)`, photos de plus de 65 536 couleurs.
- **Traduction du Lingo corrigée** : 107 handlers de 13 films étaient traduits vides (le moteur
  ne les exécutait pas, sans le dire) : index des littéraux et des variables multipliés par 8
  dans les films anciens, `case` à plusieurs valeurs suivis d'un `otherwise`, `return` dans un
  `case`, boucles `repeat with` comptées en `pushInt16`. Les 2 193 handlers sont maintenant
  traduits, et un handler non traduit se signale dans la console (`handler non traduit`).
- La traduction est **vérifiée** contre `lingo_decompiler.py` : `tests/verifier_lingo.py`
  compare les deux reconstitutions handler par handler (aucune différence sur nos 60 fichiers).
- Nouveau `2_analyser/lingo_vers_js.py` : les scripts traduits en JavaScript, utilisables
  dans un portage à la main ; `analyser_tout.py` écrit aussi `lingo.js`.
- `member.image` d'un texte ; images sans pixels (0 × 0) gardées comme images.
- Essayé sur 59 films : 50 démarrent sans message d'erreur (rendu non comparé à l'original).
  Plusieurs films font maintenant ce que leurs scripts demandent : FIAT ! attend le clic
  au lieu de dérouler la partition.

**Lingo lisible**

- Nouveau `lingo_decompiler.py` : les scripts reconstitués (`if`, `repeat`, `case`…),
  avec les noms d'origine. `lingo.txt` en est maintenant le résultat ; le désassemblage
  passe dans `lingo_brut.txt`.
- Noms corrigés : `the floatPrecision` (et les autres propriétés du film, décalées d'un
  rang), `the number of castLibs`, `the number of xtras`, `the number of castMembers of
  castLib n`, `the last word in ...`.

**Corrections**

- Numérotation des membres lue dans le fichier (MCsL) : plus de décalage à corriger à la
  main.
- Chaque script est rattaché au membre qui le porte ; les scripts orphelins sont signalés.
- **Styles des textes** (XMED) lus selon leur vrai codage, celui du moteur Paige : la
  **police** de chaque passage (auparavant presque toujours annoncée, à tort, en
  Geneva), la **taille** exacte (auparavant parfois fausse de 2 points), le **gras**,
  l'**italique**, le souligné. Vérifié sur Patience, Fondu au noir, FIAT ! et Si l'art.
- `xmed_voir.py` affiche ces styles en tableau, avec la boîte, le fond et l'alignement.

**Diffusion**

- Tests automatiques des décodeurs (`tests/test_outils.py`).
- `tests/verifier_corpus.py` : bilan de l'analyse sur tout un dossier de films.
- Résumé en anglais dans le README, `CONTRIBUER.md`, `CITATION.cff`.
- Le modèle de portage ne fait plus référence à un site ou un auteur particulier.

## 1.0 — décembre 2026

Première publication : extraction des `.dcr`, analyse (membres, Lingo désassemblé,
partition Director 7+, images 1/8/32 bits, sons), lecteur Shockwave sous Wine, outils de
mesure et de comparaison, modèle de portage.
