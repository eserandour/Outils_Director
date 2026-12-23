#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
construire.py — Prépare un film Director pour le moteur JavaScript (dossier 7_moteur/moteur).

    python3 -I 7_moteur/exporter/construire.py  film.dcr  dossier_sortie

Le film peut être un .dcr / .cct (compressé, « afterburned ») ou un .dir / .dxr / .cst / .cxt.
Si le film utilise des distributions externes (.cst, .cxt, .cct), posez-les à côté du film :
elles sont exportées en même temps.

On obtient dans dossier_sortie :
    jouer.html            la page de l'ébauche (pas un portage à l'identique) (ouvrir avec un petit serveur web, voir plus bas)
    moteur/               le moteur JavaScript (copié depuis 7_moteur/moteur)
    data/<film>.js        le film : scène, distributions, partition, repères, scripts traduits
    data/cast_<nom>.js    chaque distribution externe
    data/glyphes.js       les dessins des lettres des polices utilisées
    lingo/<film>.ls       les scripts Lingo, lisibles (pour vérifier les traductions)

Pour regarder le résultat :
    cd dossier_sortie && python3 -m http.server 8000
    puis ouvrir http://localhost:8000/jouer.html

----------------------------------------------------------------------------------
CE QUE FAIT CE PROGRAMME
----------------------------------------------------------------------------------
Il lit le film (lecteurs rifx.py et afterburner.py), puis traduit chaque élément dans la forme
que le moteur sait jouer :

    réglages de la scène (DRCF)   -> taille, couleur de fond, tempo
    distributions (MCsL, CAS*)    -> les acteurs, avec leur numéro de Director
    images (BITD, ediM, ALFA)     -> pixels décodés ici (1 à 32 bits, JPEG, transparence),
                                     livrés en palette + indices compressés
    textes (XMED)                 -> texte, polices, tailles, couleurs, gras, italique,
                                     alignement (décodage de 2_analyser/commun.py)
    champs et boutons (STXT)      -> textes simples
    textes enrichis (RTE2)        -> l'image du texte que Director avait déjà dessinée
    formes                        -> rectangles, ovales, lignes
    sons (ediM, snd, sndH/sndS)   -> MP3 tels quels, ou WAV compressé en FLAC
    partition (VWSC)              -> chaque image : script, sprites, encres, couleurs, comportements
    scripts (Lscr)                -> traduits en JavaScript par decomp.py ; le moteur fournit
                                     les fonctions du Lingo (moteur/lingo.js, moteur/lecteur.js)

Les décodeurs d'images, de textes et de sons sont ceux des outils d'analyse (2_analyser) :
ce que vous lisez dans membres.txt est ce que le moteur affiche.

Limites : voir le mode d'emploi (docs/MODE_EMPLOI.md, section 7). La traduction automatique
des scripts couvre le Lingo le plus courant ; ce qu'elle ne sait pas faire est signalé dans la
console du navigateur (« gestionnaire inconnu », « propriété absente »...). C'est là qu'il faut
reprendre la main.
"""
import base64
import glob
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
sys.path.insert(0, os.path.join(ICI, '..', '..', '2_analyser'))

import rifx                                                        # noqa: E402
from rifx import RIFX, casts, pstr, dec                            # noqa: E402
from lingo import load_scripts                                     # noqa: E402
from decomp import decompile_script, jsstr                         # noqa: E402
from score import vwsc_entries                                     # noqa: E402
from media import pixdata, decode_bitd32, decode_edim, snd_to_wav, bitmap_info  # noqa: E402
from swfshape import vector_props                                  # noqa: E402
from commun import analyser_xmed, palette_systeme                  # noqa: E402
from images_extraire import decoder as decoder_image, texte_dessine, PALETTE_MAC16, PALETTE_GRIS4  # noqa: E402
from sons_extraire import debut_mp3, snd_vers_wav                  # noqa: E402
from polices import famille_de, ecrire_glyphes                     # noqa: E402

MEDIA = []           # sons du film en cours : [{src, kind, b64}]
POLICES = set()      # (famille, style) utilisées par les textes


# ---------------------------------------------------------------------------- ouverture
def ouvrir(chemin):
    """Ouvre un fichier Director, compressé ou non."""
    raw = open(chemin, 'rb').read()
    nom = os.path.splitext(os.path.basename(chemin))[0]
    if raw[:4] in (b'RIFX', b'XFIR') and raw[8:12] in (b'FGDM', b'MDGF', b'FGDC', b'CDGF'):
        from afterburner import Afterburner
        return Afterburner(raw, name=nom)
    return RIFX(raw, name=nom)


def liste_distributions(r):
    """MCsL : pour chaque distribution, son nom, son fichier externe éventuel, son 1er membre."""
    m = r.first('MCsL')
    if not m:
        return [dict(name='Internal', ext=None, min=1)]
    d = m.data
    doff = struct.unpack('>I', d[:4])[0]
    ncast, per = struct.unpack('>HH', d[6:10])
    p = doff
    n = struct.unpack('>H', d[p:p + 2])[0]; p += 2
    offs = struct.unpack('>%dI' % n, d[p:p + 4 * n]); p += 4 * n
    ilen = struct.unpack('>I', d[p:p + 4])[0]; p += 4
    items = [d[p + offs[i]:p + (offs[i + 1] if i + 1 < n else ilen)] for i in range(n)]
    out = []
    for c in range(ncast):
        it = items[c * per + 1:(c + 1) * per + 1]
        nm = pstr(it[0]) if it else ''
        path = pstr(it[1]) if len(it) > 1 else ''
        mn = struct.unpack('>H', it[3][:2])[0] if len(it) > 3 and len(it[3]) >= 2 else 1
        ext = re.split(r'[\\:/]', path)[-1].rsplit('.', 1)[0] if path else None
        out.append(dict(name=nm, ext=ext, min=mn))
    return out


# ---------------------------------------------------------------------------- images
def palette_pour(spec, bpp, acteurs):
    """Palette d'une image de 8 bits ou moins (voir 2_analyser/images_extraire.py)."""
    lib, num = struct.unpack('>hh', spec[24:28]) if len(spec) >= 28 else (0, -1)
    if num > 0:
        m = acteurs.get(num)
        c = m.child('CLUT') if m else None
        if c and c.data:
            b = c.data
            p = [(b[i], b[i + 2], b[i + 4]) for i in range(0, len(b) - 5, 6)]
            return p + [(0, 0, 0)] * (256 - len(p))
    if num == -3:
        n = 1 << bpp
        return [(255 - 255 * i // (n - 1),) * 3 for i in range(n)]
    return PALETTE_MAC16 if bpp == 4 else PALETTE_GRIS4 if bpp == 2 else palette_systeme()


def image(m, acteurs):
    spec = m.spec
    info = bitmap_info(spec)
    w, h = info['w'], info['h']
    alfa = m.child('ALFA').data if m.child('ALFA') else None
    edim = m.child('ediM')
    bitd = m.child('BITD')
    if edim and edim.data and edim.data[:2] == b'\xff\xd8':
        rgba, _ = decode_edim(edim.data, alfa, info)                 # photo JPEG
    elif bitd is None or not bitd.data:
        # image sans pixels (souvent 0 × 0) : une image vide, que les scripts remplissent
        # (member("fant1").image = member("txt").image dans FIAT !)
        w, h = max(0, w), max(0, h)
        rgba = bytes(4 * w * h)
    elif info['bpp'] == 32:
        if info['pitch'] < w * 4:
            info['pitch'] = w * 4
        rgba, _ = decode_bitd32(bitd.data, alfa, info)
    else:
        pal = palette_pour(spec, info['bpp'], acteurs) if info['bpp'] <= 8 else None
        im, _ = decoder_image(spec, bitd.data, pal)
        if im is None:
            return None
        im = im.convert('RGBA')
        if (w, h) != im.size:
            w, h = im.size
        rgba = im.tobytes()
    return dict(type='bitmap', w=w, h=h, regX=info['regX'], regY=info['regY'], pix=pixdata(w, h, rgba))


def texte_enrichi(m):
    """Texte enrichi de Director 5 et 6 : on livre l'image du texte que Director a gardée."""
    c = m.child('RTE2')
    if not c or not c.data:
        return None
    im = texte_dessine(c.data)
    w, h = im.size
    d = dict(type='bitmap', w=w, h=h, regX=0, regY=0, pix=pixdata(w, h, im.tobytes()))
    t = m.child('RTE1')
    if t and t.data:
        d['text'] = t.data.decode('mac_roman', 'replace')
    return d


# ---------------------------------------------------------------------------- textes
ALIGN = {'gauche': 0, 'centre': 1, 'droite': 2, 'justifie': 3}


def positions_en_caracteres(octets_texte, texte, n):
    """Les positions du XMED comptent des octets ; en UTF-8 (Director 11) un caractère accentué
    en prend deux : on les convertit en rang de caractère."""
    if octets_texte is None or len(octets_texte) == len(texte):
        return n
    return len(octets_texte[:n].decode('utf-8', 'replace'))


def texte_xmed(m):
    xm = m.child('XMED')
    if not xm or not xm.data:
        return None
    x = xm.data
    if x[:4] == b'PFR1':
        return dict(type='font')                                   # police intégrée (PFR)
    a = analyser_xmed(x)
    brut = None
    j = x.find(b'\x030002')
    if j >= 0:
        mm = re.match(rb'\x00*([0-9A-F]+),', x[j + 21:])
        if mm:
            brut = x[j + 21 + mm.end():j + 21 + mm.end() + int(mm.group(1), 16)]
    texte = a['texte']
    if brut is not None:
        try:
            brut.decode('utf-8')
        except UnicodeDecodeError:
            # texte sur un octet : saisi sur Mac (MacRoman) ou sur Windows (cp1252) ; un même film
            # mêle parfois les deux. On garde le décodage qui donne le plus de lettres françaises.
            fr = set('éèàùçêâîôûëïüœÉÈÀÇÊ«»’')
            texte = max((brut.decode(e, 'replace') for e in ('mac_roman', 'cp1252')),
                        key=lambda t: sum(c in fr for c in t))
    styles = []
    for st in a['styles']:
        nom = st['nom_police'] if st['nom_police'] != '?' else (a['polices'][0] if a['polices'] else 'Arial')
        styles.append(dict(font=nom, size=abs(int(round(st['taille']))) or 12, color=list(st['couleur']),
                           **({'spacing': int(round(st['espacement']))} if st['espacement'] else {}),
                           **({'bold': 1} if st['gras'] else {}), **({'italic': 1} if st['italique'] else {})))
        POLICES.add((famille_de(nom), ('gras' if st['gras'] else '') + ('italique' if st['italique'] else '') or 'normal'))
    if not styles:
        styles = [dict(font='Arial', size=12, color=[0, 0, 0])]
    runs = [[positions_en_caracteres(brut, texte, p), k] for p, k in a['runs']] or [[0, 0]]
    pstyles = [ALIGN.get(p, 0) for p in a['paras']] or [0]
    pruns = [[positions_en_caracteres(brut, texte, p), k] for p, k in a['par_runs']] or [[0, 0]]
    sp = m.spec
    d = dict(type='text', text=texte, fonts=a['polices'], styles=styles, runs=runs, pstyles=pstyles, pruns=pruns,
             bg=list(a['fond']))
    # boîte et point d'alignement (spec de l'Xtra Texte, relevé sur nos films)
    if len(sp) >= 80:
        h, w = struct.unpack('>ii', sp[48:56])
        regY, regX, center = struct.unpack('>iii', sp[68:80])
        d.update(width=w, height=h, regX=regX, regY=regY, center=center)
    else:
        d.update(width=a['boite'][0] or 100, height=a['boite'][1] or 20)
    if rifx.ENC[0] == 'utf-8':
        d['wrap'] = True
    return d


# n° des polices Mac (les champs STXT les désignent par n°)
POLICES_MAC = {0: 'Chicago', 1: 'Geneva', 2: 'New York', 3: 'Geneva', 4: 'Monaco', 20: 'Times', 21: 'Helvetica',
               22: 'Courier', 23: 'Symbol'}


def champ(m):
    """Champ (field) ou bouton : texte STXT. Le style de chaque passage y est rangé en clair."""
    c = m.child('STXT')
    if not c or not c.data:
        return None
    b = c.data
    hl, tl, sl = struct.unpack('>III', b[:12])
    brut = b[hl:hl + tl]
    try:
        texte = brut.decode('utf-8')
    except UnicodeDecodeError:
        texte = brut.decode('mac_roman')
    styles, runs = [], []
    s = b[hl + tl:hl + tl + sl]
    if len(s) >= 2:
        n = struct.unpack('>H', s[:2])[0]
        for i in range(n):
            e = s[2 + 20 * i:22 + 20 * i]
            if len(e) < 20:
                break
            pos, _, _, fid, sty, _, taille, r, g, bl = struct.unpack('>IHHHBBHHHH', e)
            nom = POLICES_MAC.get(fid, 'Arial')
            styles.append(dict(font=nom, size=taille or 12, color=[r >> 8, g >> 8, bl >> 8],
                               **({'bold': 1} if sty & 1 else {}), **({'italic': 1} if sty & 2 else {})))
            POLICES.add((famille_de(nom), ('gras' if sty & 1 else '') + ('italique' if sty & 2 else '') or 'normal'))
            runs.append([pos, i])
    if not styles:
        styles, runs = [dict(font='Geneva', size=12, color=[0, 0, 0])], [[0, 0]]
        POLICES.add((famille_de('Geneva'), 'normal'))
    sp = m.spec
    w, h, al = 100, 20, 0
    if len(sp) >= 22:
        al = struct.unpack('>h', sp[4:6])[0]
        t, l, bb, rr = struct.unpack('>hhhh', sp[14:22])
        w, h = max(1, rr - l), max(1, bb - t)
    return dict(type='text', text=texte, fonts=[], styles=styles, runs=runs,
                pstyles=[{0: 0, 1: 1, -1: 2}.get(al, 0)], pruns=[[0, 0]], width=w, height=h, wrap=True)


# ---------------------------------------------------------------------------- sons
def son(m, film, nom_dist):
    fichier = f"media/{film}/{nom_dist}_{m.num}"
    e = m.child('ediM')
    h, s = m.child('sndH'), m.child('sndS')
    snd = m.child('snd ')
    if e and e.data and debut_mp3(e.data) >= 0:                    # Shockwave Audio : un MP3
        d = e.data[debut_mp3(e.data):]
        MEDIA.append(dict(src=fichier + '.mp3', kind='snd', b64=base64.b64encode(d).decode()))
        return dict(type='sound', src=fichier + '.mp3')
    if h and s and h.data and s.data:                              # non compressé (Director 8.5 et +)
        wav, info = snd_to_wav(h.data, s.data)
    elif snd and snd.data:                                         # ressource son Mac
        with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as f:
            chemin = f.name
        if snd_vers_wav(snd.data, chemin) is None:
            return dict(type='sound')
        wav = open(chemin, 'rb').read(); os.unlink(chemin)
    else:
        return dict(type='sound')
    with tempfile.TemporaryDirectory() as t:
        open(t + '/s.wav', 'wb').write(wav)
        subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-i', t + '/s.wav', '-c:a', 'flac',
                        '-compression_level', '8', t + '/s.flac'], check=True)
        flac = open(t + '/s.flac', 'rb').read()
    MEDIA.append(dict(src=fichier + '.flac', kind='snd', b64=base64.b64encode(flac).decode()))
    return dict(type='sound', src=fichier + '.flac')


# ---------------------------------------------------------------------------- acteurs
def acteur(m, film, nom_dist, acteurs):
    t = m.type
    base = dict(name=m.name, num=m.num)
    d = None
    if t == 1:
        d = image(m, acteurs)
    elif t == 3 or t == 7:
        d = champ(m)
    elif t == 6:
        d = son(m, film, nom_dist)
    elif t == 8:
        sp = m.spec
        st, = struct.unpack('>H', sp[0:2])
        tt, ll, bb, rr = struct.unpack('>hhhh', sp[2:10])
        pat, = struct.unpack('>H', sp[10:12])
        d = dict(type='shape', shapeType={1: 'rect', 2: 'roundRect', 3: 'oval', 4: 'line'}.get(st, 'rect'),
                 w=rr - ll, h=bb - tt, pattern=pat, fore=sp[12], back=sp[13], filled=sp[14],
                 lineSize=sp[15], lineDirection=sp[16])
    elif t == 11:
        kind = struct.unpack('>H', m.spec[:2])[0] if len(m.spec) >= 2 else 1
        d = dict(type='script', kind={1: 'score', 3: 'movie', 7: 'parent'}.get(kind, 'score'), sid=m.script_id)
    elif t == 12:
        d = texte_enrichi(m)
    elif t == 15:
        n = struct.unpack('>I', m.spec[:4])[0]
        xt = m.spec[4:4 + n].decode('latin1')
        if xt == 'text':
            d = texte_xmed(m)
        elif xt == 'vectorShape':
            vp = vector_props(m.spec)
            vp.pop('raw', None); vp.pop('tail', None)
            d = dict(type='vector', **vp)
        elif xt == 'font':
            d = dict(type='font')
        else:
            d = dict(type='xtra', xtra=xt)
    if d is None:
        d = dict(type='other', t=t)
    base.update(d)
    return base


# ---------------------------------------------------------------------------- partition
def partition(r):
    """VWSC -> [{script, sprites}] et repères. Fiches de 48 octets (Director 7 et +) ou de 24
    (Director 5, 6) : même disposition, à l'échelle (voir 2_analyser/partition.py)."""
    v = r.first('VWSC')
    if not v:
        return [], {}
    E = vwsc_entries(v.data)
    e0 = E[0]
    _, debut, nb, _, T, nfiches, _ = struct.unpack('>iiiHHHH', e0[:20])
    buf = bytearray(nfiches * T)
    p, images = debut, []
    while (len(images) < nb) if nb else (p + 2 <= len(e0)):
        lg = struct.unpack('>H', e0[p:p + 2])[0]
        if lg < 2:
            break
        if p + lg > len(e0):
            break
        q = p + 2
        while q + 4 <= p + lg:
            sz, off = struct.unpack('>HH', e0[q:q + 4]); q += 4
            buf[off:off + sz] = e0[q:q + sz]; q += sz
        images.append(bytes(buf))
        p += lg

    def comportements(idx):
        if idx <= 0 or idx + 1 >= len(E):
            return []
        b, res = E[idx + 1], []
        for k in range(0, len(b) - 7, 8):
            cl, mn, ini = struct.unpack('>hhi', b[k:k + 8])
            init = dec(E[ini].rstrip(b'\x00')) if 0 < ini < len(E) else None
            res.append(dict(cl=cl, mn=mn, init=init))
        return res

    out = []
    for fr in images:
        fo = {}
        cl, mn, idx = struct.unpack('>hhi', fr[0:8])
        if mn:
            bs = comportements(idx)
            fo['script'] = dict(cl=cl, mn=mn, span=idx, init=bs[0]['init'] if bs else None)
        sprites = {}
        for ch in range(6, nfiches):
            b = fr[ch * T:ch * T + T]
            if len(b) < 24 or not any(b[4:12]):
                continue
            cl, mn, idx = struct.unpack('>hhi', b[4:12])
            y, x, h, w = struct.unpack('>hhhh', b[12:20])
            rot = struct.unpack('>i', b[28:32])[0] / 100.0 if T >= 48 else 0
            skew = struct.unpack('>i', b[32:36])[0] / 100.0 if T >= 48 else 0
            ink = b[1]
            s = dict(cl=cl, mn=mn, span=idx, x=x, y=y, w=w, h=h, ink=ink & 0x3f, stretch=1 if ink & 0x80 else 0,
                     trails=1 if ink & 0x40 else 0, blend=b[21], fore=b[2], back=b[3],
                     rot=rot, skew=skew, flags=b[23], beh=comportements(idx))
            if T >= 48 and b[20] & 0x10:
                s['foreRGB'] = [b[2], b[24], b[26]]
            if T >= 48 and b[20] & 0x20:
                s['backRGB'] = [b[3], b[25], b[27]]
            sprites[ch - 5] = s
        fo['sprites'] = sprites
        out.append(fo)
    reperes = {}
    lb = r.first('VWLB')
    if lb:
        d = lb.data
        n = struct.unpack('>H', d[:2])[0]
        ent = [struct.unpack('>HH', d[2 + 4 * i:6 + 4 * i]) for i in range(n + 1)]
        base = 2 + 4 * (n + 1)
        for i in range(n):
            nm = dec(d[base + ent[i][1]:base + ent[i + 1][1]])
            if nm and nm not in reperes:
                reperes[nm] = ent[i][0]
    return out, reperes


def scene(r):
    d = r.first('DRCF').data
    t, l, b, rr = struct.unpack('>hhhh', d[4:12])
    tempo = struct.unpack('>H', d[54:56])[0]
    if d[26] == 1:
        col = [d[18], d[19], d[27]]
    else:
        col = list(palette_systeme()[d[27]])
    return dict(w=rr - l, h=b - t, tempo=tempo, color=col)


# ---------------------------------------------------------------------------- scripts
def script_js(sc):
    src, hjs = decompile_script(sc)
    corps = ',\n'.join(code for code, err in hjs)
    props = [p.lower() for p in sc.props]
    return src, f"{{\n props: {json.dumps(props)},\n handlers: {{\n{corps}\n }}\n}}"


# ---------------------------------------------------------------------------- film
def exporter_film(chemin, sortie):
    MEDIA.clear()
    r = ouvrir(chemin)
    nom = r.name
    dists = liste_distributions(r)
    internes = [c for c in dists if not c['ext']]
    cs = casts(r)
    contextes = load_scripts(r)
    film = dict(name=nom, stage=scene(r), castLibs=[], scripts={})
    lingo = []
    for ci, (nm, mems) in enumerate(cs):
        cname = internes[ci]['name'] if ci < len(internes) else nm[0]
        acteurs = {m.num: m for m in mems if m}
        membres = {}
        for m in mems:
            if m:
                try:
                    membres[m.num] = acteur(m, nom, cname, acteurs)
                except Exception as e:                                 # un acteur illisible n'arrête pas tout
                    print('  acteur %d (%s) : %s' % (m.num, m.name, e))
                    membres[m.num] = dict(name=m.name, num=m.num, type='other', t=m.type)
        ctxs = r.all('LctX') + r.all('Lctx')
        own = r.child(nm[4], 'LctX') or r.child(nm[4], 'Lctx')
        cidx = ctxs.index(own) if own in ctxs else (ci if ci < len(contextes) else -1)
        if 0 <= cidx < len(contextes):
            noms, scripts = contextes[cidx]
            for m in mems:
                if m and m.type == 11 and 0 < m.script_id <= len(scripts) and scripts[m.script_id - 1]:
                    src, js = script_js(scripts[m.script_id - 1])
                    film['scripts'][f"{ci + 1}:{m.num}"] = js
                    lingo.append(f"-- ===== {cname} {m.num} : {m.name}\n{src}")
            # scripts attachés à un acteur qui n'est pas un script (bouton...), rattachés par scriptId
            for m in mems:
                if m and m.type != 11 and 0 < m.script_id <= len(scripts) and scripts[m.script_id - 1]:
                    src, js = script_js(scripts[m.script_id - 1])
                    film['scripts'][f"m{ci + 1}:{m.num}"] = js
                    lingo.append(f"-- ===== {cname} {m.num} : script de l'acteur {m.name}\n{src}")
        film['castLibs'].append(dict(name=cname, ext=None, members=membres))
    for c in dists:
        if c['ext']:
            film['castLibs'].append(dict(name=c['name'], ext=c['ext']))
    ordre = []
    for c in dists:
        for cl in film['castLibs']:
            if cl['name'] == c['name'] and cl not in ordre:
                ordre.append(cl); break
    film['castLibs'] = ordre or film['castLibs']
    film['frames'], film['labels'] = partition(r)
    film['media'] = list(MEDIA)
    scripts = film.pop('scripts', {})
    js = ['LOOP.register(' + json.dumps(film, ensure_ascii=False, separators=(',', ':')) + ', {']
    js.append(',\n'.join(f"{jsstr(k)}: function (L, G, S, F) {{ const SC = {v}; return SC; }}"
                         for k, v in scripts.items()))
    js.append('});')
    os.makedirs(os.path.join(sortie, 'data'), exist_ok=True)
    open(os.path.join(sortie, 'data', nom + '.js'), 'w', encoding='utf-8').write('\n'.join(js))
    os.makedirs(os.path.join(sortie, 'lingo'), exist_ok=True)
    open(os.path.join(sortie, 'lingo', nom + '.ls'), 'w', encoding='utf-8').write('\n'.join(lingo).replace('\r', '\n'))
    return film, dists


def exporter_distribution(chemin, sortie, nom):
    MEDIA.clear()
    r = ouvrir(chemin)
    nm, mems = casts(r)[0]
    acteurs = {m.num: m for m in mems if m}
    membres = {m.num: acteur(m, nom, nom, acteurs) for m in mems if m}
    data = dict(name=nom, ext=nom, members=membres, media=list(MEDIA))
    open(os.path.join(sortie, 'data', 'cast_%s.js' % nom), 'w', encoding='utf-8').write(
        'LOOP.registerCast(' + json.dumps(data, ensure_ascii=False, separators=(',', ':')) + ');')


def page(sortie, film, externes):
    modele = open(os.path.join(ICI, '..', 'modele', 'jouer.html'), encoding='utf-8').read()
    st = film['stage']
    modele = (modele.replace('%FILM%', film['name']).replace('%LARGEUR%', str(st['w']))
              .replace('%HAUTEUR%', str(st['h'])).replace('%EXTERNES%', json.dumps(externes)))
    open(os.path.join(sortie, 'jouer.html'), 'w', encoding='utf-8').write(modele)


def main():
    if len(sys.argv) < 3:
        print(__doc__); sys.exit(1)
    chemin, sortie = sys.argv[1], sys.argv[2]
    os.makedirs(sortie, exist_ok=True)
    film, dists = exporter_film(chemin, sortie)
    print('film %s : %d images, %d distribution(s)' % (film['name'], len(film['frames']), len(film['castLibs'])))
    externes = []
    dossier = os.path.dirname(os.path.abspath(chemin))
    for c in dists:
        if not c['ext']:
            continue
        trouve = [f for f in glob.glob(os.path.join(dossier, '*'))
                  if os.path.splitext(os.path.basename(f))[0].lower() == c['ext'].lower()
                  and f.lower().endswith(('.cst', '.cxt', '.cct'))]
        if trouve:
            exporter_distribution(trouve[0], sortie, c['ext'])
            externes.append(c['ext'])
            print('distribution externe', c['ext'])
        else:
            print('distribution externe %s : fichier introuvable à côté du film' % c['ext'])
    ecrire_glyphes(POLICES, os.path.join(sortie, 'data', 'glyphes.js'))
    dst = os.path.join(sortie, 'moteur')
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(os.path.join(ICI, '..', 'moteur'), dst)
    page(sortie, film, externes)
    print('-> %s/jouer.html  (à ouvrir avec : cd %s && python3 -m http.server 8000)' % (sortie, sortie))


if __name__ == '__main__':
    main()
