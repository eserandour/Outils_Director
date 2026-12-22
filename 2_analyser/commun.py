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


class Distribution:
    """Une distribution (cast library) : son numéro (1, 2...), son nom, le premier numéro
    de membre (min), son identifiant interne et la liste de ses cases (n° de fiche CASt,
    0 = case vide). Le membre de la case k (k = 0, 1, 2...) porte le numéro min + k."""
    def __init__(self, num, nom, chemin, mini, ident, cases, fichier):
        self.num, self.nom, self.chemin, self.min, self.id = num, nom, chemin, mini, ident
        self.cases, self.fichier = cases, fichier

    def membres(self):
        """(numéro du membre, n° de la fiche CASt) pour chaque case occupée."""
        for k, cast in enumerate(self.cases):
            if cast:
                yield self.min + k, cast


def lire_mcsl(X):
    """MCsL (« Movie Cast List ») : la liste des distributions du film, dans l'ordre de
    Director. Pour chacune : nom, chemin (vide si interne), premier et dernier numéro de
    membre (minMember, maxMember) et identifiant (le « propriétaire » de ses morceaux dans
    KEYx). Retourne [] si le film n'a pas de MCsL (versions anciennes)."""
    f = fichiers(X, 'MCsL')
    if not f:
        return []
    m = open(f[0], 'rb').read()
    pos, = be('I', m, 0)
    _, nb, par_dist, _ = be('HHHH', m, 4)
    n, = be('H', m, pos)
    offs = [be('I', m, pos + 2 + 4 * i)[0] for i in range(n)]
    total, = be('I', m, pos + 2 + 4 * n)
    base = pos + 2 + 4 * n + 4

    def element(i):
        fin = offs[i + 1] if i + 1 < n else total
        return m[base + offs[i]:base + fin]

    def pascal(b):
        return b[1:1 + b[0]].decode('mac_roman') if b else ''

    res = []
    for c in range(nb):
        nom, chemin = pascal(element(c * par_dist + 1)), pascal(element(c * par_dist + 2))
        e = element(c * par_dist + 4)
        mini, maxi, ident = be('HHi', e, 0) if len(e) >= 8 else (1, 0, 1024 + c)
        res.append((nom, chemin, mini, ident))
    return res


def distributions(X):
    """Les distributions du film, numérotées comme dans Director (1 = la première de MCsL),
    avec la bonne numérotation des membres (elle commence à minMember, pas toujours à 1 :
    dans « Un Pequeño Versilio », la distribution commence au membre 2).
    Le lien entre une distribution et sa liste de cases (CASx) est donné par KEYx : le
    propriétaire du CASx est l'identifiant de la distribution."""
    proprio = table_keyx(X)
    res = []
    for num, (nom, chemin, mini, ident) in enumerate(lire_mcsl(X), 1):
        t = proprio.get(ident, {})
        sec = t.get('CAS*') or t.get('CASx')
        cases, f = [], None
        if sec is not None:
            f = os.path.join(X, '%04d_CASx.bin' % sec)
            if os.path.exists(f):
                d = open(f, 'rb').read()
                cases = [be('i', d, 4 * i)[0] for i in range(len(d) // 4)]
        res.append(Distribution(num, nom, chemin, mini, ident, cases, f))
    if not res:                                   # pas de MCsL : une distribution par CASx
        for num, f in enumerate(fichiers(X, 'CASx'), 1):
            d = open(f, 'rb').read()
            res.append(Distribution(num, 'distribution %d' % num, '', 1, None,
                                    [be('i', d, 4 * i)[0] for i in range(len(d) // 4)], f))
    return res


def script_id(infos):
    """Dans les infos d'une fiche CASt, l'entier à l'octet 16 est le n° d'entrée du script
    du membre dans le contexte Lingo (LctX), en comptant à partir de 1 ; 0 = pas de script."""
    return be('I', infos, 16)[0] if len(infos) >= 20 else 0


def texte_source(infos):
    """Le texte d'origine du script d'un membre (élément n° 0 des infos de la fiche CASt),
    tel que l'auteur l'avait tapé, commentaires compris. Il n'est conservé que dans les
    fichiers de travail (.dir, .cst) ; dans un .dcr ou un .dxr « protégé », il est vide.
    Encodage : MacRoman (vérifié sur « Orion », fichier enregistré sous Windows)."""
    try:
        pos = be('I', infos, 0)[0]
        n = be('H', infos, pos)[0]
        if n < 1:
            return ''
        p0 = be('I', infos, pos + 2)[0]
        p1 = be('I', infos, pos + 6)[0] if n > 1 else be('I', infos, pos + 2 + 4 * n)[0]
        base = pos + 2 + 4 * n + 4
        return infos[base + p0:base + p1].decode('mac_roman').replace('\r\n', '\n').replace('\r', '\n')
    except struct.error:
        return ''


def scripts_des_membres(X):
    """{(n° du morceau LctX, n° d'entrée): (n° de distribution, n° de membre, nom)}.
    C'est le lien fiable entre un script compilé et le membre qui le porte. Le castID
    inscrit dans le script, lui, est parfois partagé par plusieurs scripts."""
    proprio = table_keyx(X)
    res = {}
    for d in distributions(X):
        t = proprio.get(d.id, {}) if d.id is not None else {}
        ctx = t.get('LctX', t.get('Lctx'))
        if ctx is None:
            continue
        for num, cast in d.membres():
            f = fiche(X, cast)
            if f and script_id(f[3]):
                res[(ctx, script_id(f[3]))] = (d.num, num, f[1], texte_source(f[3]))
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
        total = be('I', infos, pos + 2 + 4 * n)[0]
        base = pos + 2 + 4 * n + 4
        if n >= 2:
            fin = positions[2] if n > 2 else total          # l'élément n° 1 s'arrête où commence le suivant
            el = infos[base + positions[1]:base + fin]
            if el and el[0] < len(el):                      # vide ou incohérent : pas de nom
                nom = el[1:1 + el[0]].decode('mac_roman')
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


def sections_xmed(octets):
    """Découpe un XMED en sections : {n° de section (ex. '0006'): (octets, nombre d'éléments)}.
    Chaque section commence par 20 caractères : n° (4 hexa), longueur (8 hexa), nombre (8 hexa)."""
    sec = {}
    p = 0
    for m in re.finditer(rb'(00[0-9A-F]{2})([0-9A-F]{8})([0-9A-F]{8})', octets):
        if m.start() < p:
            continue
        lg = int(m.group(2), 16)
        sec.setdefault(m.group(1).decode(), (octets[m.start() + 20:m.start() + 20 + lg], int(m.group(3), 16)))
        p = m.start() + 20 + lg
    return sec


def champs_xmed(b):
    """Découpe une section en « champs », pour l'affichage brut (xmed_voir.py --brut) et
    pour les sections qui n'ont pas encore été décodées proprement (boîte, fond,
    changements de style). Les styles et les polices, eux, sont lus avec LecteurPaige, qui
    applique le vrai codage. Codage relevé ici par observation, approximatif :
         \x01v ou \x02v   une valeur v (hexadécimal en clair)
         \x81              « même valeur que le champ précédent »
         \x82              champ vide
         \xc1 n            n champs à leur valeur par défaut
         \xc2 n            n champs identiques à l'enregistrement précédent
         \x03              fin de la section
    Tout autre octet compte pour un champ inconnu (« ? »), pour garder l'alignement."""
    out, i = [], 0
    while i < len(b):
        c = b[i]
        if c in (1, 2):
            j = i + 1
            while j < len(b) and 0x20 <= b[j] < 0x80:
                j += 1
            out.append(b[i + 1:j].decode('latin1')); i = j
        elif c == 0x81:
            out.append('='); i += 1
        elif c == 0x82:
            out.append('_'); i += 1
        elif c in (0xc1, 0xc2):
            out += ['d' if c == 0xc1 else 's'] * b[i + 1]; i += 2
        elif c == 3:
            out.append('|'); i += 1
        else:
            out.append('?'); i += 1
    return out


class LecteurPaige:
    """Lit les nombres d'une section XMED. Le texte des membres « texte » de Director 7 et
    suivants est enregistré par le moteur de texte Paige (de DataPak), qui « tasse » ses
    nombres ainsi (méthode de Paige appelée « pack ») :
        un octet de contrôle c, puis :
        - si c < 0x80 : un nombre écrit en hexadécimal en clair ('1A', '-3'...) ;
          si les 4 bits du bas de c valent 1, c'est un entier court (16 bits) ;
        - si c a le bit 0x80 : « encore la même valeur que la précédente » ;
          si c a aussi le bit 0x40, l'octet suivant n dit combien de fois (n en tout).
    Exemple : 01 'C' 01 '3' 81 C1 05  ->  12, 3, 3, puis 3 encore 5 fois.
    Ce codage, et l'ordre des champs lus plus bas, viennent du lecteur libre DirPlayer
    (https://github.com/igorlira/dirplayer-rs), qui s'appuie sur le code de Paige ; ils ont
    été vérifiés ici sur les textes de nos œuvres (voir analyser_xmed)."""
    def __init__(self, octets):
        self.b, self.p, self.derniere, self.reste_a_repeter = octets, 0, 0, 0

    def reste(self):
        return len(self.b) - self.p

    def nombre(self):
        if self.reste_a_repeter > 0:
            self.reste_a_repeter -= 1
            return self.derniere
        if self.p >= len(self.b):
            return 0
        c = self.b[self.p]; self.p += 1
        if c & 0x80:                                   # répétition
            v = self.derniere
            if c & 0x40 and self.p < len(self.b):
                self.reste_a_repeter = self.b[self.p] - 1; self.p += 1
        else:
            q = self.p
            while self.p < len(self.b) and chr(self.b[self.p]) in '0123456789ABCDEFabcdef-':
                self.p += 1
            t = self.b[q:self.p].decode('ascii')
            v = int(t, 16) if t not in ('', '-') else 0
            if c & 0x0F == 1:
                v &= 0xFFFF
        self.derniere = v
        return v

    def octets(self):
        """Un bloc d'octets bruts : 0x00, sa longueur en hexadécimal, une virgule, les octets."""
        if self.p >= len(self.b) or self.b[self.p] != 0:
            return None
        self.p += 1; q = self.p
        while self.p < len(self.b) and chr(self.b[self.p]) in '0123456789ABCDEF':
            self.p += 1
        n = int(self.b[q:self.p] or b'0', 16)
        if self.p < len(self.b) and self.b[self.p] == ord(','):
            self.p += 1
        d = self.b[self.p:self.p + n]; self.p += n
        return d


def version_xmed(sec):
    """Le premier nombre de la section 0000 est la version du format Paige (0x40001 dans
    tous nos films) ; certains champs n'existent qu'à partir de telle version."""
    return LecteurPaige(sec['0000'][0]).nombre() if '0000' in sec else 0x40001


def polices_paige(b, ver):
    """Section 0008 : la table des polices, dans l'ordre où les styles y renvoient (n° 0 =
    la première). Chaque entrée : un nom (bloc de 64 octets : 1 octet de longueur + lettres),
    à partir de la version 0x1000E un second nom (presque toujours vide), puis des réglages."""
    L, noms = LecteurPaige(b), []
    while L.reste() > 0 and L.b[L.p] == 0:
        for k in range(2 if ver >= 65550 else 1):
            d = L.octets()
            if d is None:
                break
            if d and d[0]:
                noms.append(d[1:1 + d[0]].decode('mac_roman'))
            elif k == 0:
                noms.append('')
        for _ in range(4):
            L.nombre()
        if ver >= 65552:
            L.nombre()
        L.nombre()
        L.nombre()
        for _ in range(8):
            L.nombre()
        if ver >= 256:
            L.nombre(); L.nombre()
    return noms


def styles_paige(b, ver):
    """Section 0006 : les styles. D'abord leur nombre, puis pour chaque style, dans l'ordre :
         n° de police (dans la table 0008, à partir de 0), 2 nombres, la taille « de
         feuille de style », 1 nombre, 4 nombres,
         couleur du texte (4 nombres : R, V, B sur 16 bits, puis 1 inutilisé),
         couleur de fond (idem), [1 nombre si version < 0x1000B],
         11 nombres « à virgule fixe » (valeur × 65536) : largeur, TAILLE en points (n° 1),
           débords gauche et droit, marges haut et bas, crénage (n° 6),
           ESPACEMENT des lettres (n° 7), puis 3 autres,
         [1 si version < 0x1000B], [1 si version >= 0x1000F], 1 « refcon », 1 nombre,
         8 nombres, puis 32 indicateurs de style : GRAS (n° 0), ITALIQUE (n° 1),
           SOULIGNÉ (n° 2), ... (0 = non),
         [1 si version >= 0x10000], [4 si version >= 0x10010], [1 si version >= 0x10013].
    Vérifié sur nos œuvres : polices de « Patience » (Tahoma), « Fondu au noir » (Arial),
    « FIAT ! » (Times) et « Si l'art... » (Times et Arial, tailles, italiques, espacements),
    qui avaient été retrouvées à l'œil sur le vrai lecteur."""
    L, styles = LecteurPaige(b), []
    L.nombre()                                         # nombre de styles (indicatif)
    while L.reste() > 4 and len(styles) < 500:
        st = {}
        st['n_police'] = L.nombre()
        L.nombre(); L.nombre(); L.nombre(); L.nombre()
        for _ in range(4):
            L.nombre()
        c = [L.nombre() for _ in range(4)]
        st['couleur'] = tuple((x >> 8) & 255 for x in c[:3])
        f = [L.nombre() for _ in range(4)]
        st['fond'] = tuple((x >> 8) & 255 for x in f[:3])
        if ver < 65547:
            L.nombre()
        fixes = [L.nombre() for _ in range(11)]
        st['taille'] = round(fixes[1] / 65536, 2)
        st['espacement'] = round(fixes[7] / 65536, 2)
        if ver < 65547:
            L.nombre()
        if ver >= 65551:
            L.nombre()
        L.nombre(); L.nombre()
        for _ in range(8):
            L.nombre()
        drapeaux = [L.nombre() for _ in range(32 if ver >= 257 else 16)]
        st['gras'], st['italique'], st['souligne'] = (bool(x) for x in drapeaux[:3])
        if ver >= 65536:
            L.nombre()
        if ver >= 65552:
            for _ in range(4):
                L.nombre()
        if ver >= 65555:
            L.nombre()
        styles.append(st)
    return styles


def _hexa(v, defaut=0):
    try:
        return int(v, 16)
    except (TypeError, ValueError):
        return defaut


def analyser_xmed(octets):
    """Décode un membre texte XMED. Retourne un dictionnaire :
        texte       le texte (\r = retour à la ligne)
        boite       (largeur, hauteur) de la boîte de texte
        fond        couleur de fond du membre (r, v, b) ; noir par défaut
        polices     les noms de la table des polices (numérotée à partir de 1)
        styles      liste de styles : taille (points), couleur (r, v, b), police (n° dans
                    la table, à partir de 1) et nom_police, espacement (pixels ajoutés
                    entre les lettres), gras, italique, souligne (vrai / faux)
        runs        [(position dans le texte, n° de style)] : quel style à partir de quel caractère
        paras       alignement des paragraphes ('gauche', 'centre', 'droite')
        par_runs    [(position, n° de paragraphe)]
    Les styles et les polices suivent le codage du moteur Paige (voir styles_paige) ; la
    boîte, le fond et l'alignement viennent de l'observation (voir xmed_voir.py)."""
    sec = sections_xmed(octets)
    res = {'texte': texte_xmed(octets) or '', 'polices': polices_xmed(octets), 'styles': [], 'runs': [],
           'paras': [], 'par_runs': [], 'boite': (0, 0), 'fond': (0, 0, 0)}
    # 0000 : en-tête. Champs 28 et 29 = hauteur et largeur, 30 à 32 = couleur de fond (16 bits)
    v = []
    for x in champs_xmed(sec.get('0000', (b'', 0))[0]):
        v.append(v[-1] if x == '=' and v else x)
    if len(v) > 32:
        res['boite'] = (_hexa(v[29]), _hexa(v[28]))
        res['fond'] = tuple(_hexa(v[k]) >> 8 for k in (30, 31, 32))
    # 0006 : styles, 0008 : polices (codage Paige, voir LecteurPaige et styles_paige)
    ver = version_xmed(sec)
    noms = polices_paige(sec.get('0008', (b'', 0))[0], ver)
    if noms:
        res['polices'] = noms
    for st in styles_paige(sec.get('0006', (b'', 0))[0], ver):
        k = st['n_police']
        st['police'] = k + 1 if 0 <= k < len(res['polices']) else 0       # n° à partir de 1 ; 0 = inconnue
        st['nom_police'] = res['polices'][k] if st['police'] else '?'
        res['styles'].append(st)
    # 0004 et 0005 : (position, n°) ; « _ » ou « = » reprend la valeur précédente
    for cle, nom in (('0004', 'runs'), ('0005', 'par_runs')):
        t = []
        for x in champs_xmed(sec.get(cle, (b'', 0))[0]):
            if x == '|':
                continue
            t.append(t[-1] if x in ('_', '=') and t else x)
        res[nom] = [(_hexa(t[i]), _hexa(t[i + 1])) for i in range(0, len(t) - 1, 2)]
    # 0007 : paragraphes, séparés par \xc2\x12 ; le 1er champ de chacun (sauf le 1er) est
    # l'alignement : 1 = centré, 3 = gauche (2 = droite, supposé) ; absent = à gauche
    for k, r in enumerate(sec.get('0007', (b'', 0))[0].split(b'\xc2\x12')):
        m = re.match(rb'\x01([0-9])', r)
        al = 'gauche'
        if k > 0 and m:
            al = {b'1': 'centre', b'2': 'droite'}.get(m.group(1), 'gauche')
        res['paras'].append(al)
    return res


def polices_xmed(octets):
    """Les noms des polices citées par le texte (table « 40,<nom> »)."""
    return [x.decode('latin1').strip() for x in re.findall(rb'40,.([A-Za-z][A-Za-z *]+)', octets)]


def texte_stxt(octets):
    """Ancien format de texte (STXT) : 2 entiers (longueur de l'en-tête, du texte), puis le texte
    (en UTF-8 dans les films récents, en Mac Roman dans les anciens)."""
    lh, lt = be('II', octets, 0)
    brut = octets[lh:lh + lt]
    try:
        return brut.decode('utf-8')
    except UnicodeDecodeError:
        return brut.decode('mac_roman')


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
