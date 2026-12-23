# Contribuer

Ces outils ont été écrits pour sauver des œuvres. Chaque film qui résiste apprend quelque
chose sur le format : vos retours sont précieux, même sans écrire une ligne de code.

## Signaler un film qui résiste

1. Lancez le bilan sur le film (ou sur tout un dossier) :

   ```bash
   python3 -I tests/verifier_corpus.py  dossier_du_film  bilan
   ```

2. Ouvrez une *issue* sur GitHub en joignant :
   - la ligne du film dans `bilan/bilan.txt` et le « Détail des échecs » ;
   - la version de Director (dans `bilan/<film>/infos.txt`) ;
   - si possible, ce que vous voyez dans le vrai lecteur et que les outils ne disent pas.

3. **Ne joignez pas le film lui-même** s'il n'est pas à vous : il appartient à son auteur
   ou à ses ayants droit. Si l'œuvre est déjà en ligne, son adresse suffit. Un morceau
   précis (`x/0123_XMED.bin`, par exemple) peut aider ; demandez-vous d'abord s'il contient
   un texte ou une image de l'œuvre.

Les *issues* peuvent être écrites en français ou en anglais.

## Proposer une correction

- **Commentez comme le reste du code** : en français, pour quelqu'un qui découvre le
  format. Chaque programme commence par une explication de ce qu'il lit ; si vous
  découvrez un champ, ajoutez-le à cette explication, avec le film sur lequel vous l'avez
  vérifié.
- **Distinguez ce qui est vérifié de ce qui est supposé.** Le code dit « vérifié sur tel
  film » ou « d'après le format, non vérifié ». Gardez cette honnêteté : c'est elle qui
  permet au suivant de savoir où chercher.
- **Ajoutez un test** dans `tests/test_outils.py` : fabriquez, octet par octet, un petit
  morceau qui montre le cas, plutôt que d'extraire un morceau d'une œuvre.
- **Relancez** `python3 -I tests/test_outils.py` et, si vous avez des films,
  `tests/verifier_corpus.py` avant et après votre modification (puis
  `tests/verifier_lingo.py` sur le bilan, si vous touchez au Lingo) : les bilans ne doivent
  pas reculer.
- Pas de dépendance nouvelle sans nécessité : Python 3, numpy et Pillow suffisent à
  l'analyse.

## Ce qui serait le plus utile

- Des films de **Director 4 et 5**, et des `.dir` / `.dxr` non compressés, pour éprouver
  les parties écrites d'après le format.
- Le **gras** et l'**italique** dans les styles de texte (XMED).
- Les **palettes intégrées** de Director (Windows, arc-en-ciel, pastels…).
- Des traductions de la documentation.
