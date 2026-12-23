#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
lingo_decompiler.py — Reconstitue les scripts Lingo d'un film sous une forme lisible.

    python3 -I lingo_decompiler.py dossier_extrait                 > lingo.txt
    python3 -I lingo_decompiler.py dossier_extrait --decompiler    > lingo.txt

Dans un fichier de travail (.dir, .cst), Director garde aussi le texte que l'auteur avait
tapé, commentaires compris : le programme l'affiche alors tel quel, à la place de la
reconstitution. L'option --decompiler force la reconstitution (pour comparer, ou si le
texte gardé ne correspond plus au code compilé). Dans un .dcr, ce texte est toujours
absent : seule la reconstitution est possible.

Là où lingo_desassembler.py montre les instructions de la machine :

       0  pushInt16         34
       3  get               7 (film.timer)
       5  pushInt16         150
       8  lt
       9  jmpIfZ            11 -> 20
      12  pushArgList       0
      14  theBuiltin        15 frame
      16  pushArgListNoRet  1
      18  extCall           16 go

ce programme écrit :

    on exitFrame me
      if the timer < 150 then
        go(the frame)
      end if
    end

----------------------------------------------------------------------------------
COMMENT ÇA MARCHE
----------------------------------------------------------------------------------
1. Les expressions. La machine Lingo travaille sur une PILE : « pushInt16 34 » pose 34,
   « lt » prend les deux valeurs du haut et pose « a < b »... Le décompilateur rejoue ces
   instructions, mais au lieu de calculer, il pose sur sa pile le TEXTE de l'expression
   (« the timer », puis « the timer < 150 »). Quand une instruction consomme la pile sans
   rien reposer (une affectation, une commande), on obtient une ligne de script.
2. Les structures. Les « if » et les boucles sont devenus des sauts :
     jmpIfZ   « si c'est faux, sauter plus loin »   -> début d'un if ou d'une boucle
     jmp      « sauter plus loin »                  -> passage au else, ou exit repeat
     endRepeat « revenir en arrière »                -> fin d'une boucle repeat
   Un jmpIfZ dont la cible suit immédiatement un endRepeat qui remonte jusqu'au début de
   la condition est une boucle « repeat while » ; sinon c'est un « if ». Un jmp placé
   juste avant la cible du jmpIfZ, et qui saute plus loin, marque un « else ».
   « repeat with i = a to b » est reconnu ensuite : c'est un « i = a » suivi d'un
   « repeat while i <= b » dont la dernière ligne est « i = i + 1 ».
3. Les « case » sont rendus comme une suite de « if » (le Lingo compilé ne les distingue
   pas autrement que par une copie de la valeur testée).

Les noms des variables locales et des paramètres sont ceux d'origine (ils sont gardés dans
le fichier). Les commentaires, eux, ont disparu à la compilation.
Ce qui n'est pas reconnu est signalé par un commentaire « -- ? » avec l'instruction brute.
"""
import sys, os, struct, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lingo_desassembler import lire_noms, lire_contexte, OPS, desassembler, PROP_SPRITE, PROP_FILM, PROP_MEMBRE
from commun import scripts_des_membres


def be(fmt, d, o):
    return struct.unpack_from('>' + fmt, d, o)


# --------------------------------------------------------------------------- noms des « the »
NOMS_ANIM = {1: 'beepOn', 2: 'buttonStyle', 3: 'centerStage', 4: 'checkBoxAccess', 5: 'checkboxType', 6: 'colorDepth',
             7: 'colorQD', 8: 'exitLock', 9: 'fixStageSize', 10: 'fullColorPermit', 11: 'imageDirect', 12: 'doubleClick',
             13: 'key', 14: 'lastClick', 15: 'lastEvent', 16: 'keyCode', 17: 'lastKey', 18: 'lastRoll', 19: 'timeoutLapsed',
             20: 'multiSound', 21: 'pauseState', 22: 'quickTimePresent', 23: 'selEnd', 24: 'selStart', 25: 'soundEnabled',
             26: 'soundLevel', 27: 'stageColor', 29: 'stillDown', 30: 'timeoutKeyDown', 31: 'timeoutLength',
             32: 'timeoutMouse', 33: 'timeoutPlay', 34: 'timer'}
NOMS_SPRITE = dict(PROP_SPRITE); NOMS_SPRITE.update({38: 'scriptInstanceList', 39: 'currentTime', 40: 'mostRecentCuePoint', 41: 'tweened', 42: 'name'})
NOMS_MEMBRE = {1: 'name', 2: 'text', 3: 'textStyle', 4: 'textFont', 5: 'textHeight', 6: 'textAlign', 7: 'textSize', 8: 'picture',
               9: 'hilite', 10: 'number', 11: 'size', 12: 'loop', 13: 'duration', 14: 'controller', 15: 'directToStage',
               16: 'sound', 17: 'foreColor', 18: 'backColor', 19: 'type'}
NOMS_FILM = {0: 'floatPrecision', 1: 'mouseDownScript', 2: 'mouseUpScript', 3: 'keyDownScript', 4: 'keyUpScript',
             5: 'timeoutScript', 6: 'short time', 7: 'abbr time', 8: 'long time', 9: 'short date', 10: 'abbr date', 11: 'long date'}
NOMS_ANIM2 = {1: 'perFrameHook', 3: 'number of menus', 4: 'number of castLibs', 5: 'number of xtras'}
MORCEAUX = {1: 'chars', 2: 'words', 3: 'items', 4: 'lines'}


# --------------------------------------------------------------------------- expressions
class E:
    """Une expression : son texte, sa priorité (pour savoir où mettre des parenthèses) et,
    pour certaines, leur structure (utile pour reconnaître « repeat with »)."""
    def __init__(self, txt, prio=10, sorte=None, a=None, b=None):
        self.txt, self.prio, self.sorte, self.a, self.b = txt, prio, sorte, a, b

    def __str__(self):
        return self.txt


class Args:
    """Liste d'arguments posée par pushArgList (ret = la commande renvoie une valeur)."""
    def __init__(self, a, ret):
        self.a, self.ret = a, ret


PRIO = {'or': 2, 'and': 3, '<': 5, '<=': 5, '>': 5, '>=': 5, '=': 5, '<>': 5, 'contains': 5, 'starts': 5,
        '&': 6, '&&': 6, '+': 7, '-': 7, '*': 8, '/': 8, 'mod': 8}
BIN = {0x04: '*', 0x05: '+', 0x06: '-', 0x07: '/', 0x08: 'mod', 0x0a: '&', 0x0b: '&&', 0x0c: '<', 0x0d: '<=',
       0x0e: '<>', 0x0f: '=', 0x10: '>', 0x11: '>=', 0x12: 'and', 0x13: 'or', 0x15: 'contains', 0x16: 'starts'}


def binaire(op, a, b):
    p = PRIO[op]
    ta = a.txt if a.prio >= p else '(%s)' % a.txt
    tb = b.txt if b.prio > p else '(%s)' % b.txt
    return E('%s %s %s' % (ta, op, tb), p, 'bin', a, b)


def chaine(s):
    """Écrit une chaîne Lingo : "..." ; les guillemets et retours deviennent QUOTE et RETURN."""
    if s == '':
        return 'EMPTY'
    morceaux, cur = [], ''
    for c in s:
        if c in '"\r':
            if cur:
                morceaux.append('"%s"' % cur)
            morceaux.append('QUOTE' if c == '"' else 'RETURN')
            cur = ''
        else:
            cur += c
    if cur:
        morceaux.append('"%s"' % cur)
    return ' & '.join(morceaux)


def args_txt(l):
    return ', '.join(str(x) for x in l)


# --------------------------------------------------------------------------- lecture d'un script
def lire_script(d, noms, taille_fiche, mult):
    """Comme le désassembleur, mais renvoie une structure : propriétés, globales, littéraux
    et, pour chaque handler, son nom, ses paramètres, ses variables locales et ses
    instructions [(position, opcode, argument)]."""
    nb_prop, pos_prop = be('HI', d, 60)
    nb_glob, pos_glob = be('HI', d, 66)
    nb_h, pos_h = be('HI', d, 72)
    nb_lit, pos_lit = be('HI', d, 78)
    _, pos_donnees = be('II', d, 84)
    nom = lambda k: noms[k] if 0 <= k < len(noms) else '?%d' % k
    lits = []
    for i in range(nb_lit):
        t, off = be('II', d, pos_lit + 8 * i)
        if t == 4:
            lits.append(E(str(off)))
        else:
            L = be('I', d, pos_donnees + off)[0]
            if t == 1:
                brut = d[pos_donnees + off + 4:pos_donnees + off + 3 + L]
                try:
                    s = brut.decode('utf-8')
                except UnicodeDecodeError:
                    s = brut.decode('mac_roman')
                lits.append(E(chaine(s)))
            elif t == 9:
                lits.append(E(repr(be('d', d, pos_donnees + off + 4)[0]) if L == 8 else '0.0'))
            else:
                lits.append(E('?'))
    sc = {'proprietes': [nom(be('H', d, pos_prop + 2 * i)[0]) for i in range(nb_prop)],
          'globales': [nom(be('H', d, pos_glob + 2 * i)[0]) for i in range(nb_glob)],
          'litteraux': lits, 'handlers': [], 'noms': noms, 'mult': mult}
    for h in range(nb_h):
        r = pos_h + h * taille_fiche
        nid, _, lg, pc, na, pa, nl, pl, ng, pg = be('hHIIHIHIHI', d, r)
        code, p = [], pc
        while p < pc + lg:
            op = d[p]; p0 = p; p += 1
            c = 0x40 + op % 0x40 if op >= 0x40 else op
            a = None
            if op >= 0xc0:
                a = be('i', d, p)[0]; p += 4
            elif op >= 0x80:
                a = be('h' if c in (0x41, 0x6e) else 'H', d, p)[0]; p += 2
            elif op >= 0x40:
                a = struct.unpack_from('b' if c == 0x41 else 'B', d, p)[0]; p += 1
            code.append((p0 - pc, c, a))
        sc['handlers'].append({'nom': nom(nid), 'args': [nom(be('H', d, pa + 2 * i)[0]) for i in range(na)],
                               'locs': [nom(be('H', d, pl + 2 * i)[0]) for i in range(nl)],
                               'globales': [nom(be('H', d, pg + 2 * i)[0]) for i in range(ng)], 'code': code})
    return sc


# --------------------------------------------------------------------------- décompilation
class Decompilateur:
    def __init__(self, sc, h):
        self.sc, self.h, self.code = sc, h, h['code']
        self.index = {pos: i for i, (pos, _, _) in enumerate(self.code)}
        self.mult = sc['mult']

    def nom(self, k):
        n = self.sc['noms']
        return n[k] if 0 <= k < len(n) else '?%d' % k

    def cible(self, i, rel):
        """Index de l'instruction visée par un saut relatif depuis l'instruction i."""
        pos = self.code[i][0] + rel
        return self.index.get(pos, len(self.code))

    # Décompile les instructions [i0, i1) ; renvoie une liste de lignes (structures)
    def bloc(self, i0, i1, boucle=None):
        lignes, pile = [], []
        debut_expr = i0
        i = i0

        def emettre(x):
            nonlocal debut_expr
            lignes.append(x)
            debut_expr = i + 1

        def pop():
            return pile.pop() if pile else E('?')

        while i < i1:
            pos, op, a = self.code[i]
            mult = self.mult
            if op == 0x55:                                            # jmpIfZ
                cond = pop()
                t = self.cible(i, a)
                avant = self.code[t - 1] if t - 1 > i else None
                if avant and avant[1] == 0x54 and self.cible(t - 1, -avant[2]) == debut_expr:
                    corps = self.bloc(i + 1, t - 1, (debut_expr, t))
                    lignes.append(('repeat', cond, corps))
                    i = t; debut_expr = i
                    continue
                if (avant and avant[1] == 0x53 and self.cible(t - 1, avant[2]) > t
                        and not (boucle and self.cible(t - 1, avant[2]) >= boucle[1])):
                    fin = min(self.cible(t - 1, avant[2]), i1)
                    alors = self.bloc(i + 1, t - 1, boucle)
                    sinon = self.bloc(t, fin, boucle)
                    lignes.append(('if', cond, alors, sinon))
                    i = fin; debut_expr = i
                    continue
                alors = self.bloc(i + 1, min(t, i1), boucle)
                lignes.append(('if', cond, alors, None))
                i = min(t, i1); debut_expr = i
                continue
            if op == 0x53:                                            # jmp
                t = self.cible(i, a)
                if boucle and t >= boucle[1]:
                    emettre(('ligne', 'exit repeat'))
                elif boucle and t == boucle[0]:
                    emettre(('ligne', 'next repeat'))
                else:
                    emettre(('ligne', '-- ? saut vers %d' % (pos + a)))
                i += 1
                continue
            if op == 0x64 and a == 0 and pile:                       # peek 0 : début d'un « case » ?
                c = self.case(i, i1, pile[-1], boucle)
                if c:
                    ligne, suite = c
                    pile.pop()
                    lignes.append(ligne)
                    i = suite; debut_expr = i
                    continue
            if op == 0x54:                                            # endRepeat isolé
                emettre(('ligne', 'next repeat')); i += 1
                continue
            r = self.instruction(op, a, pile, pop, emettre, mult)
            i += 1
        if pile and any(not isinstance(x, Args) for x in pile):
            pass                                                      # valeurs restées (case) : ignorées
        return lignes

    def instruction(self, op, a, pile, pop, emettre, mult):
        sc, h = self.sc, self.h
        if op == 0x01:
            emettre(('ligne', 'exit')); return
        if op == 0x03:
            pile.append(E('0')); return
        if op in BIN:
            b = pop(); x = pop(); pile.append(binaire(BIN[op], x, b)); return
        if op == 0x09:
            x = pop(); pile.append(E('-' + (x.txt if x.prio >= 9 else '(%s)' % x.txt), 9)); return
        if op == 0x14:
            x = pop(); pile.append(E('not ' + (x.txt if x.prio >= 4 else '(%s)' % x.txt), 4)); return
        if op in (0x41, 0x6e, 0x6f):
            pile.append(E(str(a))); return
        if op == 0x71:
            pile.append(E(repr(struct.unpack('>f', struct.pack('>i', a))[0]))); return
        if op in (0x42, 0x43):
            l = pile[len(pile) - a:] if a else []
            del pile[len(pile) - a:]
            pile.append(Args(l, op == 0x43)); return
        if op == 0x44:
            k = a // mult
            pile.append(sc['litteraux'][k] if k < len(sc['litteraux']) else E('?')); return
        if op == 0x45:
            pile.append(E('#' + self.nom(a))); return
        if op in (0x46,):
            pile.append(E(self.nom(a))); return
        if op in (0x48, 0x49):
            pile.append(E(self.nom(a))); return
        if op in (0x4e, 0x4f):
            emettre(('affecte', self.nom(a), pop())); return
        if op == 0x4a:
            pile.append(E(self.nom(a))); return
        if op == 0x50:
            emettre(('affecte', self.nom(a), pop())); return
        if op == 0x4b:
            k = a // mult; pile.append(E(h['args'][k] if k < len(h['args']) else '?param')); return
        if op == 0x51:
            k = a // mult; emettre(('affecte', h['args'][k] if k < len(h['args']) else '?param', pop())); return
        if op == 0x4c:
            k = a // mult; pile.append(E(h['locs'][k] if k < len(h['locs']) else '?local')); return
        if op == 0x52:
            k = a // mult; emettre(('affecte', h['locs'][k] if k < len(h['locs']) else '?local', pop())); return
        if op in (0x56, 0x57, 0x63):                                   # localCall, extCall, tellCall
            l = pop()
            l = l if isinstance(l, Args) else Args([l], True)
            n = sc['handlers'][a]['nom'] if op == 0x56 and a < len(sc['handlers']) else self.nom(a)
            if n.lower() == 'return':
                emettre(('ligne', 'return' + (' ' + str(l.a[0]) if l.a else ''))); return
            texte = '%s(%s)' % (n, args_txt(l.a))
            if n.lower() == 'put' and not l.ret:
                texte = 'put ' + args_txt(l.a)
            if l.ret:
                pile.append(E(texte))
            else:
                emettre(('ligne', texte))
            return
        if op in (0x58, 0x67):                                         # objCall
            l = pop()
            l = l if isinstance(l, Args) else Args([l], True)
            obj = l.a[0] if l.a else E('?')
            o = obj.txt if obj.prio >= 10 else '(%s)' % obj.txt
            texte = '%s.%s(%s)' % (o, self.nom(a), args_txt(l.a[1:]))
            if l.ret:
                pile.append(E(texte))
            else:
                emettre(('ligne', texte))
            return
        if op == 0x66:                                                 # theBuiltin
            l = pop()
            extra = args_txt(l.a) if isinstance(l, Args) and l.a else ''
            pile.append(E('the %s%s' % (self.nom(a), ('(' + extra + ')') if extra else ''))); return
        if op == 0x5f:
            pile.append(E('the ' + self.nom(a))); return
        if op == 0x60:
            emettre(('ligne', 'set the %s to %s' % (self.nom(a), pop()))); return
        if op == 0x72:
            pile.append(E(self.nom(a))); return
        if op in (0x61, 0x70):                                         # getObjProp, getChainedProp
            o = pop(); pile.append(E('%s.%s' % (o.txt if o.prio >= 10 else '(%s)' % o.txt, self.nom(a)))); return
        if op == 0x62:
            v = pop(); o = pop()
            emettre(('ligne', '%s.%s = %s' % (o.txt if o.prio >= 10 else '(%s)' % o.txt, self.nom(a), v))); return
        if op == 0x5c:                                                 # get : the ... of ...
            pile.append(E(self.the(a, pop(), pop))); return
        if op == 0x5d:                                                 # set the ... of ... to ...
            ident = pop(); v = pop()
            emettre(('ligne', 'set %s to %s' % (self.the(a, ident, pop), v))); return
        if op == 0x1e:
            l = pop(); pile.append(E('[%s]' % args_txt(l.a if isinstance(l, Args) else []))); return
        if op == 0x1f:
            l = pop(); t = l.a if isinstance(l, Args) else []
            pile.append(E('[%s]' % ', '.join('%s: %s' % (t[k], t[k + 1]) for k in range(0, len(t) - 1, 2)) if t else '[:]')); return
        if op == 0x17:                                                 # getChunk
            s = pop()
            pile.append(E(self.morceau(s, pop), 9)); return
        if op == 0x1b:
            pile.append(E('field %s' % pop())); return
        if op == 0x19:
            b = pop(); x = pop(); pile.append(E('sprite %s intersects %s' % (x, b), 5)); return
        if op == 0x1a:
            b = pop(); x = pop(); pile.append(E('sprite %s within %s' % (x, b), 5)); return
        if op == 0x21:
            b = pop(); x = pop(); pile.extend([b, x]); return
        if op == 0x64:                                                 # peek (case)
            pile.append(pile[-1 - a] if len(pile) > a else E('?')); return
        if op == 0x65:                                                 # pop
            for _ in range(a):
                if pile:
                    pile.pop()
            return
        if op == 0x1c:
            emettre(('ligne', 'tell %s' % pop())); return
        if op == 0x1d:
            emettre(('ligne', 'end tell')); return
        if op == 0x73:
            l = pop(); pile.append(E('new(%s%s)' % (self.nom(a), (', ' + args_txt(l.a)) if isinstance(l, Args) and l.a else ''))); return
        if op == 0x6d:                                                 # pushChunkVarRef : la variable
            pile.append(E(self.variable(a, pop))); return
        if op == 0x59:                                                 # put ... into/after/before variable
            var = self.variable(a & 0xF, pop); v = pop()
            emettre(('ligne', 'put %s %s %s' % (v, {1: 'into', 2: 'after', 3: 'before'}.get(a >> 4, 'into'), var))); return
        if op == 0x5a:                                                 # put ... into/after/before chunk of variable
            var = self.variable(a & 0xF, pop); morceau = self.morceau(E(var), pop); v = pop()
            emettre(('ligne', 'put %s %s %s' % (v, {1: 'into', 2: 'after', 3: 'before'}.get(a >> 4, 'into'), morceau))); return
        if op == 0x5b:                                                 # delete chunk of variable
            var = self.variable(a, pop); morceau = self.morceau(E(var), pop)
            emettre(('ligne', 'delete ' + morceau)); return
        emettre(('ligne', '-- ? %s %s' % (OPS.get(op, hex(op)), '' if a is None else a)))

    def case(self, i, i1, sujet, boucle):
        """Reconnaît « case sujet of ... end case ». Compilé, chaque clause est :
             peek 0 ; <valeur> ; eq ; jmpIfZ <clause suivante> ; <corps> ; jmp <fin>
           (plusieurs valeurs « a, b: » : ntEq + jmpIfZ <corps> pour chacune sauf la dernière),
           « otherwise » est le corps qui suit la dernière clause, et « pop 1 » termine.
           Renvoie (ligne, index après le pop) ou None si le motif ne correspond pas."""
        code, clauses, autrement, fin, j = self.code, [], None, None, i
        try:
            while True:
                if code[j][1] == 0x64 and code[j][2] == 0:
                    valeurs = []
                    while True:
                        k, tmp = j + 1, []
                        while code[k][1] not in (0x0e, 0x0f):
                            self.instruction(code[k][1], code[k][2], tmp, lambda: tmp.pop() if tmp else E('?'), lambda x: None, self.mult)
                            k += 1
                        valeurs.append(tmp[-1] if tmp else E('?'))
                        if code[k + 1][1] != 0x55:
                            return None
                        if code[k][1] == 0x0e:                       # ntEq : encore une valeur
                            j = k + 2
                            if not (code[j][1] == 0x64 and code[j][2] == 0):
                                return None
                            continue
                        suivante, debut = self.cible(k + 1, code[k + 1][2]), k + 2
                        break
                    if code[suivante - 1][1] == 0x53:
                        f = self.cible(suivante - 1, code[suivante - 1][2])
                        corps = self.bloc(debut, suivante - 1, boucle)
                    else:
                        f = suivante
                        corps = self.bloc(debut, suivante, boucle)
                    fin = f if fin is None else fin
                    clauses.append((valeurs, corps))
                    j = suivante
                    if j >= fin:
                        break
                else:
                    autrement = self.bloc(j, fin, boucle)
                    break
            if fin is None or fin >= min(i1, len(code)) or code[fin][1] != 0x65:
                return None
            return ('case', sujet, clauses, autrement), fin + 1
        except (IndexError, KeyError):
            return None

    def morceau(self, s, pop):
        """« char 2 to 5 of word 3 of texte » : 8 nombres sur la pile (0 = non utilisé)."""
        v = [pop() for _ in range(8)]                                  # ll, fl, li, fi, lw, fw, lc, fc
        texte = s.txt if s.prio >= 10 else '(%s)' % s.txt
        for sorte, (fin, debut) in (('line', (v[0], v[1])), ('item', (v[2], v[3])), ('word', (v[4], v[5])), ('char', (v[6], v[7]))):
            if debut.txt != '0':
                texte = '%s %s%s of %s' % (sorte, debut, (' to %s' % fin) if fin.txt not in ('0', debut.txt) else '', texte)
        return texte

    def variable(self, sorte, pop):
        """Une référence de variable : 1 ou 2 globale, 3 propriété, 4 paramètre, 5 locale, 6 champ."""
        x = pop()
        k = int(x.txt) if x.txt.lstrip('-').isdigit() else None
        if sorte in (1, 2, 3) and k is not None:
            return self.nom(k)
        if sorte == 4 and k is not None:
            a = self.h['args']; return a[k // self.mult] if k // self.mult < len(a) else '?param'
        if sorte == 5 and k is not None:
            l = self.h['locs']; return l[k // self.mult] if k // self.mult < len(l) else '?local'
        if sorte == 6:
            return 'field %s' % x
        return str(x)

    def the(self, famille, ident, pop):
        k = int(ident.txt) if ident.txt.lstrip('-').isdigit() else None
        if famille == 0x06:
            s = pop(); return 'the %s of sprite %s' % (NOMS_SPRITE.get(k, '#%s' % ident), s)
        if famille == 0x07:
            return 'the %s' % NOMS_ANIM.get(k, '#%s' % ident)
        if famille == 0x08:
            if k == 2:                                    # le n° de la distribution est sur la pile
                lib = pop()
                return 'the number of castMembers' + ('' if lib.txt == '0' else ' of castLib %s' % lib)
            return 'the %s' % NOMS_ANIM2.get(k, '#%s' % ident)
        if famille == 0x09:
            lib = pop(); m = pop()
            return 'the %s of member %s%s' % (NOMS_MEMBRE.get(k, '#%s' % ident), m, '' if lib.txt == '0' else ' of castLib %s' % lib)
        if famille == 0x04:
            s = pop(); return 'the volume of sound %s' % s
        if famille == 0x00:
            if k is not None and k <= 0x0b:
                return 'the %s' % NOMS_FILM.get(k, '#%s' % ident)
            s = pop(); return 'the last %s in %s' % ({1: 'char', 2: 'word', 3: 'item', 4: 'line'}.get(k - 0x0b, '?'), s)
        if famille == 0x01:
            s = pop(); return 'the number of %s in %s' % (MORCEAUX.get(k, '?'), s)
        return 'the ?%d/%s' % (famille, ident)


def repeat_with(lignes):
    """Reconnaît « i = a » + « repeat while i <= b » finissant par « i = i + 1 »."""
    res = []
    for x in lignes:
        if x[0] == 'repeat':
            x = ('repeat', x[1], repeat_with(x[2]))
        elif x[0] == 'if':
            x = ('if', x[1], repeat_with(x[2]), repeat_with(x[3]) if x[3] else None)
        elif x[0] == 'case':
            x = ('case', x[1], [(v, repeat_with(c)) for v, c in x[2]], repeat_with(x[3]) if x[3] else None)
        if (x[0] == 'repeat' and res and res[-1][0] == 'affecte' and x[1].sorte == 'bin'
                and x[1].a and x[1].a.txt == res[-1][1] and x[1].txt.split(' ')[1] in ('<=', '>=') and x[2]):
            var, debut = res[-1][1], res[-1][2]
            der = x[2][-1]
            if der[0] == 'affecte' and der[1] == var and der[2].txt in ('1 + %s' % var, '%s + 1' % var, '%s - 1' % var):
                sens = ' down to ' if '-' in der[2].txt else ' to '
                res[-1] = ('repeat', E('with %s = %s%s%s' % (var, debut, sens, x[1].b)), x[2][:-1], 'with')
                continue
        res.append(x)
    return res


def ecrire(lignes, ind, out):
    for x in lignes:
        if x[0] == 'ligne':
            out.append(ind + x[1])
        elif x[0] == 'affecte':
            out.append('%s%s = %s' % (ind, x[1], x[2]))
        elif x[0] == 'if':
            out.append('%sif %s then' % (ind, x[1]))
            ecrire(x[2], ind + '  ', out)
            if x[3]:
                if len(x[3]) == 1 and x[3][0][0] == 'if':          # else if
                    sous = []
                    ecrire(x[3], ind, sous)
                    sous[0] = ind + 'else ' + sous[0].lstrip()
                    if sous[-1].strip() == 'end if':
                        sous.pop()
                    out.extend(sous)
                else:
                    out.append(ind + 'else')
                    ecrire(x[3], ind + '  ', out)
            out.append(ind + 'end if')
        elif x[0] == 'case':
            out.append('%scase %s of' % (ind, x[1]))
            for valeurs, corps in x[2]:
                out.append('%s  %s:' % (ind, ', '.join(str(v) for v in valeurs)))
                ecrire(corps, ind + '    ', out)
            if x[3]:
                out.append(ind + '  otherwise:')
                ecrire(x[3], ind + '    ', out)
            out.append(ind + 'end case')
        elif x[0] == 'repeat':
            out.append('%srepeat %s%s' % (ind, '' if len(x) > 3 else 'while ', x[1]))
            ecrire(x[2], ind + '  ', out)
            out.append(ind + 'end repeat')


def decompiler_handler(sc, h):
    d = Decompilateur(sc, h)
    lignes = repeat_with(d.bloc(0, len(h['code'])))
    if lignes and lignes[-1] == ('ligne', 'exit'):                # le « ret » final est implicite
        lignes.pop()
    out = ['on %s%s' % (h['nom'], (' ' + ', '.join(h['args'])) if h['args'] else '')]
    globales = [g for g in h.get('globales', []) if g not in sc['globales']]
    if globales:
        out.append('  global ' + ', '.join(globales))
    ecrire(lignes, '  ', out)
    out.append('end')
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    X = sys.argv[1]
    forcer = '--decompiler' in sys.argv[2:]
    lctxs = sorted(glob.glob(os.path.join(X, '*_LctX.bin')) + glob.glob(os.path.join(X, '*_Lctx.bin')))
    if not lctxs:
        sys.exit('Aucun script (LctX) dans ' + X)
    try:
        proprietaires = scripts_des_membres(X)
    except Exception:
        proprietaires = {}
    for f in lctxs:
        n_ctx = int(os.path.basename(f)[:4])
        scripts, n_lnam = lire_contexte(open(f, 'rb').read())
        g = glob.glob(os.path.join(X, '%04d_Lnam.bin' % n_lnam)) or glob.glob(os.path.join(X, '*_Lnam.bin'))
        noms = lire_noms(open(g[0], 'rb').read())
        lscrs = {sid: open(os.path.join(X, '%04d_Lscr.bin' % sid), 'rb').read()
                 for sid in scripts if os.path.exists(os.path.join(X, '%04d_Lscr.bin' % sid))}
        meilleur = None                                            # taille des fiches et multiplicateur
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
        for sid in sorted(lscrs, key=lambda s: scripts[s]):
            qui = proprietaires.get((n_ctx, scripts[sid]))
            if qui:
                titre = 'membre %d de la distribution %d%s' % (qui[1], qui[0], ' « %s »' % qui[2] if qui[2] else '')
            else:
                titre = 'script orphelin (aucun membre ne le porte)'
            try:
                sc = lire_script(lscrs[sid], noms, taille, mult)
            except Exception as e:
                print('-- script n°%d : illisible (%s)' % (scripts[sid], e)); continue
            if not sc['handlers'] and not qui:
                continue                                            # orphelin vide : rien à montrer
            print('-- ' + '=' * 74)
            print('-- script n°%d : %s' % (scripts[sid], titre))
            source = qui[3] if qui and len(qui) > 3 else ''
            if source.strip() and not forcer:
                print('-- texte d\'origine, conservé dans le fichier (commentaires compris)')
                print('-- ' + '=' * 74)
                print(source.rstrip() + '\n')
                continue
            print('-- ' + '=' * 74)
            if sc['proprietes']:
                print('property ' + ', '.join(sc['proprietes']))
            if sc['globales']:
                print('global ' + ', '.join(sc['globales']))
            if not sc['handlers']:
                print('-- (aucun handler)\n')
            for h in sc['handlers']:
                try:
                    print('\n'.join(decompiler_handler(sc, h)))
                except Exception as e:
                    print('on %s\n  -- ? décompilation impossible (%s) : voir lingo_desassembler.py\nend' % (h['nom'], e))
                print()


if __name__ == '__main__':
    main()
