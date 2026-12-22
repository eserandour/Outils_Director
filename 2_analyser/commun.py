# -*- coding: utf-8 -*-
"""
commun.py — Fonctions partagées par les outils d'analyse (on ne le lance pas seul).

Elles servent toutes à répondre à la même question : « pour le membre n° N de la
distribution, quels fichiers extraits lui appartiennent ? ».

Rappel du vocabulaire Director :
  - la DISTRIBUTION (cast) est la liste numérotée des éléments du film : images, textes,
    sons, scripts... ; chacun est un MEMBRE (member). Un film peut avoir plusieurs
    distributions (cast libraries) : « member 5 of castLib 2 ».
  - la PARTITION (score) dit, image par image, quel membre est posé sur quelle piste
    (channel), où, avec quelle encre (ink) et quelle couleur. Un membre posé sur la scène
    s'appelle un SPRITE.

Dans le fichier extrait :
  CASx       la liste des membres d'une distribution : pour chaque membre, le n° de son
             morceau CASt (0 = case vide) ;
  CASt       la fiche du membre : type, nom, réglages (« spec ») ;
  KEYx       la table de rattachement : « le morceau n° S (de type T) appartient au
             morceau n° P » (P = la fiche CASt du membre, ou la distribution elle-même).
             Exemple : le texte XMED n° 591 appartient à la fiche CASt n° 120.
"""
import struct, glob, os, re

TYPES = {1: 'image', 2: 'boucle (film loop)', 3: 'texte (champ)', 4: 'palette', 5: 'image PICT',
         6: 'son', 7: 'bouton', 8: 'forme', 9: 'film', 10: 'vidéo', 11: 'script', 12: 'texte enrichi (RTE)',
         14: 'transition', 15: 'Xtra (texte, Flash...)'}


def be(fmt, d, o=0):
    """Lit des nombres gros-boutistes (« big-endian », l'ordre des Mac)."""
    return struct.unpack_from('>' + fmt, d, o)


def fichiers(X, tag):
    """Liste triée des fichiers extraits d'un type donné, ex. fichiers(X, 'CASx')."""
    return sorted(glob.glob(os.path.join(X, '*_%s.bin' % tag)))


def lire(X, num, tag):
    """Contenu du morceau n° num (ex. lire(X, 591, 'XMED')), ou None s'il n'existe pas."""
    f = os.path.join(X, '%04d_%s.bin' % (num, tag.strip()))
    return open(f, 'rb').read() if os.path.exists(f) else None


def table_keyx(X):
    """KEYx -> dictionnaire {n° du propriétaire: {type: n° du morceau}}.
    Le KEYx est gros-boutiste dans les fichiers Mac et petit-boutiste dans les fichiers PC
    (XFIR) : on essaie un sens, et si les nombres sont absurdes, on prend l'autre."""
    k = open(fichiers(X, 'KEYx')[0], 'rb').read()
    for ordre in ('>', '<'):
        _, _, _, n = struct.unpack_from(ordre + 'HHII', k, 0)
        if 12 + 12 * n <= len(k):
            break
    proprio = {}
    for i in range(n):
        s, p, t = struct.unpack_from(ordre + 'II4s', k, 12 + 12 * i)
        t = (t[::-1] if ordre == '<' else t).decode('latin1')
        proprio.setdefault(p, {})[t] = s
    return proprio


def distributions(X):
    """Retourne la liste des distributions : [(fichier CASx, [n° de CASt pour chaque membre])].
    ATTENTION au numéro des membres : ici le membre n° 1 est la 1re case de CASx. Dans
    certains films la partition compte autrement (décalage de 1 ou 2 : la distribution
    commence à « minMember ») ; vérifiez toujours sur un membre connu, par exemple un texte."""
    res = []
    for f in fichiers(X, 'CASx'):
        d = open(f, 'rb').read()
        res.append((f, [be('i', d, 4 * i)[0] for i in range(len(d) // 4)]))
    return res


def fiche(X, cast):
    """Lit une fiche CASt : (type, nom, spec).
    Structure : 3 entiers (type, longueur des infos, longueur du spec), puis les infos
    (dont le nom du membre), puis le spec (réglages propres au type : taille d'une image...)."""
    d = lire(X, cast, 'CASt')
    if d is None:
        return None
    t, li, ls = be('III', d, 0)
    infos = d[12:12 + li]
    spec = d[12 + li:12 + li + ls]
    # Les infos sont une petite liste d'éléments : [position des données][nb d'éléments]
    # [table des positions][longueur totale][éléments...]. L'élément n° 0 est le texte du
    # script de membre (vide dans un .dcr), l'élément n° 1 est le NOM, écrit
    # « 1 octet de longueur + lettres » (chaîne Pascal).
    nom = ''
    try:
        pos = be('I', infos, 0)[0]
        n = be('H', infos, pos)[0]
        positions = [be('I', infos, pos + 2 + 4 * i)[0] for i in range(n)]
        base = pos + 2 + 4 * n + 4
        if n >= 2 and positions[1] < len(infos) - base:
            el = infos[base + positions[1]:]
            nom = el[1:1 + el[0]].decode('mac_roman') if el else ''
    except struct.error:
        pass
    return t, nom, spec, infos


def texte_xmed(octets):
    """Extrait le texte d'un membre texte récent (XMED).
    Le XMED est un format « texte » : des nombres écrits en hexadécimal en clair.
    Le texte lui-même suit la balise « 0002 », sous la forme  <longueur hexa>,<texte>.
    Les retours à la ligne sont des \\r (convention Mac)."""
    j = octets.find(b'\x030002')
    if j < 0:
        return None
    s = octets[j + 21:]
    m = re.match(rb'\x00*([0-9A-F]+),', s)
    if not m:
        return None
    brut = s[m.end():m.end() + int(m.group(1), 16)]
    try:
        return brut.decode('utf-8')
    except UnicodeDecodeError:
        return brut.decode('mac_roman')            # textes saisis sur Mac avant 2004


def polices_xmed(octets):
    """Les noms des polices citées par le texte (table « 40,<nom> »)."""
    return [x.decode('latin1').strip() for x in re.findall(rb'40,.([A-Za-z][A-Za-z *]+)', octets)]


def texte_stxt(octets):
    """Ancien format de texte (STXT) : 2 entiers (longueur de l'en-tête, du texte), puis le texte."""
    lh, lt = be('II', octets, 0)
    return octets[lh:lh + lt].decode('mac_roman')


def palette_systeme():
    """La palette 8 bits « Système Mac » utilisée par défaut par Director.
    Index 0 à 214 : le cube 6×6×6 (255, 204, 153, 102, 51, 0 pour chaque composante, le bleu
    varie le plus vite) ; 215 à 254 : 4 dégradés de 10 teintes (rouge, vert, bleu, gris) ;
    255 : noir. L'index 0 est le blanc."""
    p = []
    for i in range(215):
        p.append((255 - 51 * (i // 36), 255 - 51 * ((i // 6) % 6), 255 - 51 * (i % 6)))
    rampe = [0xEE, 0xDD, 0xBB, 0xAA, 0x88, 0x77, 0x55, 0x44, 0x22, 0x11]
    for q in range(4):
        for v in rampe:
            p.append([(v, 0, 0), (0, v, 0), (0, 0, v), (v, v, v)][q])
    p.append((0, 0, 0))
    return p
