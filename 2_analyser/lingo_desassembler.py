#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
lingo_desassembler.py — Affiche les scripts Lingo compilés d'un film, instruction par
instruction (« désassemblage »), pour comprendre ce que faisait le film.

    python3 -I lingo_desassembler.py dossier_extrait            (tout automatique)
    python3 -I lingo_desassembler.py dossier_extrait > lingo.txt

« dossier_extrait » est le dossier produit par dcr_extraire.py (les fichiers NNNN_TYPE.bin).

----------------------------------------------------------------------------------
COMMENT LINGO EST STOCKÉ
----------------------------------------------------------------------------------
Director ne garde pas le texte des scripts dans un .dcr : seulement leur traduction
en « bytecode » pour une petite machine à pile (comme une calculatrice en notation
polonaise inverse). Exemple : « if the timer < 200 then go the frame » devient :

    pushInt16 34        <- n° de la propriété « timer »
    get 7               <- 7 = famille « propriétés du film » : empile the timer
    pushInt16 200
    lt                  <- compare les deux valeurs du haut de la pile
    jmpIfZ 11 -> 20     <- si faux, saute plus loin
    pushArgList 0
    theBuiltin frame    <- empile « the frame »
    pushArgListNoRet 1
    extCall go          <- appelle la commande go avec 1 argument

Pour savoir quel membre porte un script, on lit dans la fiche de chaque membre le n° de
son entrée dans le contexte (« scriptId ») : c'est le lien fiable. Un film peut garder des
scripts « orphelins » (membre supprimé) : ils sont signalés comme tels.

Trois sortes de morceaux sont utiles :
    Lnam    la liste de tous les NOMS (handlers, variables, commandes) : les instructions
            n'y font référence que par leur numéro dans cette liste ;
    LctX    (ou Lctx) le « contexte » : la liste des scripts de la distribution ;
    Lscr    un script : ses handlers (on exitFrame, on mouseUp...), ses constantes
            (« littéraux » : chaînes, nombres), et le bytecode.

Deux détails changent selon la version de Director, et le programme les devine tout
seul en essayant les combinaisons et en gardant celle qui ne produit aucune incohérence :
  - la taille de la fiche qui décrit un handler : 42 octets (anciennes versions) ou 46 ;
  - le « multiplicateur » des numéros de variables locales et de constantes : 8 jusqu'à
    Director 8, 1 ensuite (ProjectorRays l'appelle variableMultiplier).

Format établi par ProjectorRays (https://github.com/ProjectorRays/ProjectorRays).
"""
import sys, struct, glob, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from commun import scripts_des_membres


def be(fmt, d, o):
    """Lit des valeurs « gros-boutistes » (format des scripts, même dans les fichiers PC)."""
    return struct.unpack_from('>' + fmt, d, o)


# --- Table des instructions (opcodes). Les codes >= 0x40 prennent un argument.
OPS = {
    0x01: 'ret', 0x03: 'pushZero', 0x04: 'mul', 0x05: 'add', 0x06: 'sub', 0x07: 'div', 0x08: 'mod',
    0x09: 'inv', 0x0a: 'joinStr', 0x0b: 'joinPadStr', 0x0c: 'lt', 0x0d: 'ltEq', 0x0e: 'ntEq', 0x0f: 'eq',
    0x10: 'gt', 0x11: 'gtEq', 0x12: 'and', 0x13: 'or', 0x14: 'not', 0x15: 'containsStr', 0x16: 'contains0Str',
    0x17: 'getChunk', 0x18: 'hiliteChunk', 0x19: 'ontoSpr', 0x1a: 'intoSpr', 0x1b: 'getField',
    0x1c: 'startTell', 0x1d: 'endTell', 0x1e: 'pushList', 0x1f: 'pushPropList', 0x21: 'swap',
    0x41: 'pushInt8', 0x42: 'pushArgListNoRet', 0x43: 'pushArgList', 0x44: 'pushCons', 0x45: 'pushSymb',
    0x46: 'pushVarRef', 0x48: 'getGlobal2', 0x49: 'getGlobal', 0x4a: 'getProp', 0x4b: 'getParam',
    0x4c: 'getLocal', 0x4e: 'setGlobal2', 0x4f: 'setGlobal', 0x50: 'setProp', 0x51: 'setParam',
    0x52: 'setLocal', 0x53: 'jmp', 0x54: 'endRepeat', 0x55: 'jmpIfZ', 0x56: 'localCall', 0x57: 'extCall',
    0x58: 'objCallV4', 0x59: 'put', 0x5a: 'putChunk', 0x5b: 'deleteChunk', 0x5c: 'get', 0x5d: 'set',
    0x5f: 'getMovieProp', 0x60: 'setMovieProp', 0x61: 'getObjProp', 0x62: 'setObjProp', 0x63: 'tellCall',
    0x64: 'peek', 0x65: 'pop', 0x66: 'theBuiltin', 0x67: 'objCall', 0x6d: 'pushChunkVarRef',
    0x6e: 'pushInt16', 0x6f: 'pushInt32', 0x70: 'getChainedProp', 0x71: 'pushFloat32',
    0x72: 'getTopLevelProp', 0x73: 'newObj'}
# instructions dont l'argument est un numéro dans la table des noms (Lnam)
AVEC_NOM = {'pushSymb', 'getGlobal', 'getGlobal2', 'setGlobal', 'setGlobal2', 'getProp', 'setProp',
            'extCall', 'objCall', 'getObjProp', 'setObjProp', 'getMovieProp', 'setMovieProp', 'theBuiltin',
            'pushVarRef', 'getChainedProp', 'getTopLevelProp', 'tellCall', 'newObj', 'objCallV4',
            'localCall'}

# --- « get N » / « set N » : N donne la famille, l'entier empilé juste avant donne la propriété.
#     Ce sont les numéros vérifiés sur nos œuvres (et dans ProjectorRays pour les sprites).
PROP_SPRITE = {1: 'type', 2: 'backColor', 3: 'bottom', 4: 'castNum', 5: 'constraint', 6: 'cursor',
               7: 'foreColor', 8: 'height', 9: 'immediate', 10: 'ink', 11: 'left', 12: 'lineSize',
               13: 'locH', 14: 'locV', 15: 'movieRate', 16: 'movieTime', 17: 'pattern', 18: 'puppet',
               19: 'right', 20: 'startTime', 21: 'stopTime', 22: 'stretch', 23: 'top', 24: 'trails',
               25: 'visible', 26: 'volume', 27: 'width', 28: 'blend', 29: 'scriptNum',
               30: 'moveableSprite', 31: 'editableText', 32: 'scoreColor', 33: 'loc', 34: 'rect',
               35: 'memberNum', 36: 'castLibNum', 37: 'member'}
PROP_FILM = {27: 'stageColor', 34: 'timer'}
PROP_MEMBRE = {2: 'text', 4: 'textFont', 7: 'textSize', 17: 'foreColor'}
FAMILLES = {6: ('sprite', PROP_SPRITE), 7: ('film', PROP_FILM), 9: ('membre', PROP_MEMBRE)}


def lire_noms(lnam):
    """Lnam : à l'octet 16, position et nombre des noms ; chaque nom = 1 octet de longueur + lettres."""
    pos, nb = be('HH', lnam, 16)
    noms = []
    for _ in range(nb):
        l = lnam[pos]
        noms.append(lnam[pos + 1:pos + 1 + l].decode('latin1'))
        pos += 1 + l
    return noms


def lire_contexte(lctx):
    """LctX : la liste des scripts. Retourne {n° de ressource Lscr: n° du script} et le n° du Lnam."""
    nb = be('I', lctx, 8)[0]
    pos = be('H', lctx, 16)[0]
    lnam = be('i', lctx, 32)[0]
    scripts = {}
    for i in range(nb):
        sid = be('i', lctx, pos + 12 * i + 4)[0]
        if sid > -1:
            scripts[sid] = i + 1
    return scripts, lnam


def desassembler(d, noms, taille_fiche, mult, sortie):
    """Désassemble un Lscr. Retourne le nombre d'incohérences rencontrées
    (utilisé pour deviner taille_fiche et mult)."""
    def nom(k):
        return noms[k] if 0 <= k < len(noms) else '?%d' % k

    soucis = 0
    cast_id = be('i', d, 44)[0]
    nb_prop, pos_prop = be('HI', d, 60)       # propriétés (property ...)
    nb_glob, pos_glob = be('HI', d, 66)       # globales (global ...)
    nb_h, pos_h = be('HI', d, 72)             # handlers
    nb_lit, pos_lit = be('HI', d, 78)         # littéraux : (type, position)
    _, pos_donnees = be('II', d, 84)          # où sont rangées les valeurs des littéraux

    # Les littéraux : type 1 = chaîne, 4 = entier (valeur directe), 9 = nombre à virgule
    lits = []
    for i in range(nb_lit):
        t, off = be('II', d, pos_lit + 8 * i)
        if t == 4:
            lits.append(off)
        else:
            L = be('I', d, pos_donnees + off)[0]
            if t == 1:
                lits.append(repr(d[pos_donnees + off + 4:pos_donnees + off + 3 + L].decode('latin1')))
            elif t == 9:
                lits.append(be('d', d, pos_donnees + off + 4)[0] if L == 8 else '(réel 80 bits)')
            else:
                lits.append('(type %d)' % t)

    if nb_prop:
        sortie.append('  property ' + ', '.join(nom(be('H', d, pos_prop + 2 * i)[0]) for i in range(nb_prop)))
    if nb_glob:
        sortie.append('  global ' + ', '.join(nom(be('H', d, pos_glob + 2 * i)[0]) for i in range(nb_glob)))

    for h in range(nb_h):
        r = pos_h + h * taille_fiche
        (nid, _, lg_code, pos_code, nb_arg, pos_arg, nb_loc, pos_loc, _, _) = be('hHIIHIHIHI', d, r)
        if not (0 <= nid < len(noms)) or pos_code + lg_code > len(d):
            return soucis + 100                # fiche mal lue : mauvaise taille_fiche
        args = [nom(be('H', d, pos_arg + 2 * i)[0]) for i in range(nb_arg)]
        locaux = [nom(be('H', d, pos_loc + 2 * i)[0]) for i in range(nb_loc)]
        sortie.append('')
        sortie.append('  on %s %s' % (nom(nid), ', '.join(args)))
        if locaux:
            sortie.append('    -- variables locales : ' + ', '.join(locaux))
        p = pos_code
        dernier_entier = None                  # pour nommer « get / set » (voir FAMILLES)
        while p < pos_code + lg_code:
            op = d[p]; p0 = p; p += 1
            # les opcodes >= 0x40 existent en 3 variantes selon la taille de l'argument :
            # 0x40-0x7f (1 octet), 0x80-0xbf (2 octets), 0xc0-0xff (4 octets)
            code = 0x40 + op % 0x40 if op >= 0x40 else op
            arg = None
            if op >= 0xc0:
                arg = be('i', d, p)[0]; p += 4
            elif op >= 0x80:
                arg = be('h' if code in (0x41, 0x6e) else 'H', d, p)[0]; p += 2
            elif op >= 0x40:
                arg = struct.unpack_from('b' if code == 0x41 else 'B', d, p)[0]; p += 1
            mn = OPS.get(code, 'op_%02x' % code)
            note = ''
            if mn in AVEC_NOM and arg is not None:
                note = nom(arg)
                soucis += arg >= len(noms)
            elif mn == 'pushCons':
                k = arg // mult
                note = str(lits[k]) if k < len(lits) else '?'
                soucis += k >= len(lits) or arg % mult != 0
            elif mn in ('getParam', 'setParam'):
                k = arg // mult
                note = args[k] if k < len(args) else '?'
                soucis += k >= len(args)
            elif mn in ('getLocal', 'setLocal'):
                k = arg // mult
                note = locaux[k] if k < len(locaux) else '?'
                soucis += k >= len(locaux) or arg % mult != 0
            elif mn in ('jmp', 'jmpIfZ'):
                note = '-> %d' % (p0 - pos_code + arg)
            elif mn == 'endRepeat':
                note = '-> %d' % (p0 - pos_code - arg)
            elif mn in ('get', 'set') and arg in FAMILLES and dernier_entier is not None:
                fam, table = FAMILLES[arg]
                note = '(%s.%s)' % (fam, table.get(dernier_entier, '#%d' % dernier_entier))
            # on retient l'entier empilé juste avant (le n° de propriété de get / set)
            if mn in ('pushInt8', 'pushInt16', 'pushInt32'):
                dernier_entier = arg
            elif mn == 'pushZero':
                dernier_entier = 0
            else:
                dernier_entier = None
            sortie.append('    %4d  %-17s %s %s' % (p0 - pos_code, mn, '' if arg is None else arg, note))
    return soucis


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    X = sys.argv[1]
    lctxs = sorted(glob.glob(os.path.join(X, '*_LctX.bin')) + glob.glob(os.path.join(X, '*_Lctx.bin')))
    if not lctxs:
        sys.exit('Aucun script (LctX) dans ' + X)
    try:
        proprietaires = scripts_des_membres(X)     # (LctX, n° d'entrée) -> (distribution, membre, nom)
    except Exception:
        proprietaires = {}
    for f in lctxs:
        n_ctx = int(os.path.basename(f)[:4])
        scripts, n_lnam = lire_contexte(open(f, 'rb').read())
        g = glob.glob(os.path.join(X, '%04d_Lnam.bin' % n_lnam)) or glob.glob(os.path.join(X, '*_Lnam.bin'))
        noms = lire_noms(open(g[0], 'rb').read())
        lscrs = {sid: open(os.path.join(X, '%04d_Lscr.bin' % sid), 'rb').read()
                 for sid in scripts if os.path.exists(os.path.join(X, '%04d_Lscr.bin' % sid))}
        # On essaie les 4 combinaisons et on garde celle qui ne donne pas d'incohérence.
        meilleur = None
        for taille in (46, 42):
            for mult in (1, 8):
                total = 0
                for d in lscrs.values():
                    try:
                        total += desassembler(d, noms, taille, mult, [])
                    except Exception:
                        total += 1000
                if meilleur is None or total < meilleur[0]:
                    meilleur = (total, taille, mult)
        _, taille, mult = meilleur
        print('#### %s : %d scripts, %d noms ; fiche de handler %d octets, multiplicateur %d'
              % (os.path.basename(f), len(lscrs), len(noms), taille, mult))
        for sid in sorted(lscrs):
            lignes = []
            try:
                desassembler(lscrs[sid], noms, taille, mult, lignes)
            except Exception as e:
                lignes.append('  !! erreur de lecture : %s' % e)
            qui = proprietaires.get((n_ctx, scripts[sid]))
            if qui:
                titre = 'membre %d de la distribution %d%s' % (qui[1], qui[0], ' « %s »' % qui[2] if qui[2] else '')
            else:
                cid = struct.unpack_from('>i', lscrs[sid], 44)[0]
                titre = ('aucun membre ne le porte (script orphelin, sans doute un reste d\'une version '
                         'antérieure du film ; son castID indique le membre %d de la distribution %d)' % (cid & 0xffff, cid >> 16))
            print('\n=== script n°%d (ressource %d) : %s' % (scripts[sid], sid, titre))
            print('\n'.join(lignes))


if __name__ == '__main__':
    main()
