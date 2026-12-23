"""Décompilateur Lingo (Director 6 à 11.5) : bytecode -> arbre -> Lingo / JavaScript.

Vérifié contre 2_analyser/lingo_decompiler.py, qui reconstitue les mêmes scripts par un autre
chemin : tests/verifier_lingo.py compare les deux, handler par handler, sur tout un corpus."""
import json
import math

from lingo import load_scripts

# ---------------------------------------------------------------- AST
BINOPS = {'mul': '*', 'add': '+', 'sub': '-', 'div': '/', 'mod': 'mod', 'joinstr': '&', 'joinpadstr': '&&',
          'lt': '<', 'lteq': '<=', 'nteq': '<>', 'eq': '=', 'gt': '>', 'gteq': '>=', 'and': 'and', 'or': 'or',
          'containsstr': 'contains', 'contains0str': 'starts'}
JSBIN = {'mul': 'mul', 'add': 'add', 'sub': 'sub', 'div': 'div', 'mod': 'mod', 'joinstr': 'cat',
         'joinpadstr': 'cat2', 'lt': 'lt', 'lteq': 'le', 'nteq': 'ne', 'eq': 'eq', 'gt': 'gt', 'gteq': 'ge',
         'and': 'and', 'or': 'or', 'containsstr': 'contains', 'contains0str': 'starts'}
PREC = {'or': 1, 'and': 2, 'lt': 3, 'lteq': 3, 'nteq': 3, 'eq': 3, 'gt': 3, 'gteq': 3, 'containsstr': 3,
        'contains0str': 3, 'joinstr': 4, 'joinpadstr': 4, 'add': 5, 'sub': 5, 'mul': 6, 'div': 6, 'mod': 6}

ANIM_PROPS = {0x01: 'beepOn', 0x02: 'buttonStyle', 0x03: 'centerStage', 0x04: 'checkBoxAccess',
              0x05: 'checkboxType', 0x06: 'colorDepth', 0x07: 'colorQD', 0x08: 'exitLock', 0x09: 'fixStageSize',
              0x0a: 'fullColorPermit', 0x0b: 'imageDirect', 0x0c: 'doubleClick', 0x0d: 'key', 0x0e: 'lastClick',
              0x0f: 'lastEvent', 0x10: 'keyCode', 0x11: 'lastKey', 0x12: 'lastRoll', 0x13: 'timeoutLapsed',
              0x14: 'multiSound', 0x15: 'pauseState', 0x16: 'quickTimePresent', 0x17: 'selEnd',
              0x18: 'selStart', 0x19: 'soundEnabled', 0x1a: 'soundLevel', 0x1b: 'stageColor',
              0x1d: 'switchColorDepth', 0x1e: 'timeoutKeyDown', 0x1f: 'timeoutLength', 0x20: 'timeoutMouse',
              0x21: 'timeoutPlay', 0x22: 'timer', 0x23: 'preLoadRAM', 0x24: 'videoForWindowsPresent',
              0x25: 'netPresent', 0x26: 'safePlayer', 0x27: 'soundKeepDevice', 0x28: 'soundMixMedia'}
ANIM2_PROPS = {0x01: 'perFrameHook', 0x02: 'number of castMembers', 0x03: 'number of menus',
               0x04: 'number of castLibs', 0x05: 'number of xtras'}
CHUNK = {1: 'char', 2: 'word', 3: 'item', 4: 'line'}
SPRITE_PROPS = {0x01: 'type', 0x02: 'backColor', 0x03: 'bottom', 0x04: 'castNum', 0x05: 'constraint',
                0x06: 'cursor', 0x07: 'foreColor', 0x08: 'height', 0x09: 'immediate', 0x0a: 'ink', 0x0b: 'left',
                0x0c: 'lineSize', 0x0d: 'locH', 0x0e: 'locV', 0x0f: 'movieRate', 0x10: 'movieTime',
                0x11: 'pattern', 0x12: 'puppet', 0x13: 'right', 0x14: 'startTime', 0x15: 'stopTime',
                0x16: 'stretch', 0x17: 'top', 0x18: 'trails', 0x19: 'visible', 0x1a: 'volume', 0x1b: 'width',
                0x1c: 'blend', 0x1d: 'scriptNum', 0x1e: 'moveableSprite', 0x1f: 'editableText',
                0x20: 'scoreColor', 0x21: 'loc', 0x22: 'rect', 0x23: 'memberNum', 0x24: 'castLibNum',
                0x25: 'member', 0x26: 'scriptInstanceList', 0x27: 'currentTime', 0x28: 'mostRecentCuePoint',
                0x29: 'tweened', 0x2a: 'name'}
MEMBER_PROPS = {0x01: 'name', 0x02: 'text', 0x03: 'textStyle', 0x04: 'textFont', 0x05: 'textHeight',
                0x06: 'textAlign', 0x07: 'textSize', 0x08: 'picture', 0x09: 'hilite', 0x0a: 'number',
                0x0b: 'size', 0x0c: 'loop', 0x0d: 'duration', 0x0e: 'controller', 0x0f: 'directToStage',
                0x10: 'sound', 0x11: 'foreColor', 0x12: 'backColor', 0x13: 'type'}


def jsname(n):
    return 'v_' + n.lower()


def jsstr(s):
    return json.dumps(s, ensure_ascii=False)


class N:
    """noeud d'AST générique : kind + champs"""

    def __init__(self, kind, *a):
        self.k = kind
        self.a = list(a)

    def __repr__(self):
        return f"N({self.k},{self.a})"


def lit_lingo(v):
    t, x = v
    if t == 'int':
        return str(x)
    if t == 'float':
        s = repr(float(x))
        if 'e' in s or 'inf' in s or 'nan' in s:
            s = '%.10f' % x
        return s
    if t == 'str':
        # "..." ; les guillemets et les retours à la ligne deviennent QUOTE et RETURN
        if x == '':
            return 'EMPTY'
        morceaux, cur = [], ''
        for c in x:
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
    return repr(x)


def lit_js(v):
    t, x = v
    if t == 'int':
        return str(x) if x >= 0 else '(%d)' % x
    if t == 'float':
        return 'F(%r)' % float(x)
    if t == 'str':
        return jsstr(x)
    return 'null'


# -------------------------------------------------------------- printers
class LingoPrinter:
    def __init__(self, sc):
        self.sc = sc

    def e(self, n, parent=99):
        k, a = n.k, n.a
        if k == 'lit':
            return lit_lingo(a[0])
        if k == 'sym':
            return '#' + a[0]
        if k == 'var':
            return a[1]
        if k == 'bin':
            op = a[0]
            p = PREC[op]
            s = f"{self.e(a[1], p - 0.5)} {BINOPS[op]} {self.e(a[2], p + 0.5)}"
            return f"({s})" if p < parent and parent != 99 or p <= parent and parent != 99 and False else (
                f"({s})" if parent != 99 and p <= parent else s)
        if k == 'neg':
            return '-' + self.e(a[0], 7)
        if k == 'not':
            return 'not ' + self.e(a[0], 7)
        if k == 'call':
            return f"{a[0].replace('@local:', '')}({', '.join(self.e(x) for x in a[1])})"
        if k == 'mcall':
            obj = self.e(a[0], 8)
            if a[1] == 'getAt' and len(a[2]) == 1:
                return f"{obj}[{self.e(a[2][0])}]"
            return f"{obj}.{a[1]}({', '.join(self.e(x) for x in a[2])})"
        if k == 'list':
            return '[' + ', '.join(self.e(x) for x in a[0]) + ']'
        if k == 'plist':
            if not a[0]:
                return '[:]'
            it = a[0]
            return '[' + ', '.join(f"{self.e(it[i])}: {self.e(it[i + 1])}" for i in range(0, len(it), 2)) + ']'
        if k == 'the':
            return 'the ' + a[0]
        if k == 'prop':
            return f"{self.e(a[0], 8)}.{a[1]}"
        if k == 'spriteprop':
            return f"sprite({self.e(a[0])}).{a[1]}"
        if k == 'memberprop':
            return f"member({self.e(a[0])}{', ' + self.e(a[2]) if a[2] else ''}).{a[1]}"
        if k == 'soundprop':
            return f"sound({self.e(a[0])}).{a[1]}"
        if k == 'numchunks':
            return f"the number of {a[0]}s in {self.e(a[1])}"
        if k == 'numcast':
            return f"the number of castMembers of castLib {self.e(a[0])}"
        if k == 'chunk':
            return self.chunk(a)
        if k == 'field':
            return f"field({self.e(a[0])})"
        if k == 'toplevel':
            return a[0]
        if k == 'intersects':
            return f"sprite({self.e(a[0])}).intersects({self.e(a[1])})"
        if k == 'within':
            return f"sprite({self.e(a[0])}).within({self.e(a[1])})"
        if k == 'raw':
            return a[0]
        return f"<{k}?>"

    def chunk(self, a):
        s = ''
        for t, (f, l) in zip(('char', 'word', 'item', 'line'), a[0]):
            if f is None:
                continue
            if l is None:
                s += f"{t} {self.e(f)} of "
            else:
                s += f"{t} {self.e(f)} to {self.e(l)} of "
        return s + self.e(a[1])

    def stmts(self, L, ind):
        out = []
        pad = '  ' * ind
        for s in L:
            k, a = s.k, s.a
            if k == 'expr':
                out.append(pad + self.e(a[0]))
            elif k == 'call':
                args = ', '.join(self.e(x) for x in a[1])
                nm = a[0].replace('@local:', '')
                out.append(pad + (f"{nm}({args})" if a[1] else nm))
            elif k == 'mcall':
                out.append(pad + self.e(N('mcall', *a)))
            elif k == 'assign':
                out.append(pad + f"{self.e(a[0])} = {self.e(a[1])}")
            elif k == 'put':
                out.append(pad + f"put {self.e(a[1])} {a[0]} {self.e(a[2])}")
            elif k == 'delete':
                out.append(pad + f"delete {self.e(a[0])}")
            elif k == 'ret':
                out.append(pad + ('return ' + self.e(a[0]) if a and a[0] is not None else 'exit'))
            elif k == 'if':
                out.append(pad + f"if {self.e(a[0])} then")
                out += self.stmts(a[1], ind + 1)
                el = a[2]
                while el and len(el) == 1 and el[0].k == 'if':
                    out.append(pad + f"else if {self.e(el[0].a[0])} then")
                    out += self.stmts(el[0].a[1], ind + 1)
                    el = el[0].a[2]
                if el:
                    out.append(pad + 'else')
                    out += self.stmts(el, ind + 1)
                out.append(pad + 'end if')
            elif k == 'while':
                out.append(pad + f"repeat while {self.e(a[0])}")
                out += self.stmts(a[1], ind + 1)
                out.append(pad + 'end repeat')
            elif k == 'for':
                v, lo, hi, down, body = a
                out.append(pad + f"repeat with {self.e(v)} = {self.e(lo)} {'down to' if down else 'to'} {self.e(hi)}")
                out += self.stmts(body, ind + 1)
                out.append(pad + 'end repeat')
            elif k == 'forin':
                v, lst, body = a
                out.append(pad + f"repeat with {self.e(v)} in {self.e(lst)}")
                out += self.stmts(body, ind + 1)
                out.append(pad + 'end repeat')
            elif k == 'case':
                out.append(pad + f"case {self.e(a[0])} of")
                for vals, body in a[1]:
                    out.append(pad + '  ' + ', '.join(self.e(v) for v in vals) + ':')
                    out += self.stmts(body, ind + 2)
                if a[2] is not None:
                    out.append(pad + '  otherwise:')
                    out += self.stmts(a[2], ind + 2)
                out.append(pad + 'end case')
            elif k == 'break':
                out.append(pad + 'exit repeat')
            elif k == 'continue':
                out.append(pad + 'next repeat')
            elif k == 'tell':
                out.append(pad + f"tell {self.e(a[0])}")
                out += self.stmts(a[1], ind + 1)
                out.append(pad + 'end tell')
            elif k == 'comment':
                out.append(pad + '-- ' + a[0])
            else:
                out.append(pad + f"<{k}?>")
        return out


class JSPrinter:
    """Traduit l'AST en JavaScript (fonctions génératrices : yield pour updateStage & co)."""

    def __init__(self, sc, h):
        self.sc, self.h = sc, h

    def var(self, n):
        scope, name = n.a
        if scope == 'local' or scope == 'param':
            return jsname(name)
        if scope == 'global':
            return f"G.{name.lower()}"
        if scope == 'prop':
            return f"ctx.p[{jsstr(name.lower())}]"
        if scope == 'ref':
            return jsstr(name)
        return 'undefined'

    def e(self, n):
        k, a = n.k, n.a
        if k == 'lit':
            return lit_js(a[0])
        if k == 'sym':
            return f"S({jsstr(a[0])})"
        if k == 'var':
            return self.var(n)
        if k == 'bin':
            return f"L.{JSBIN[a[0]]}({self.e(a[1])}, {self.e(a[2])})"
        if k == 'neg':
            return f"L.neg({self.e(a[0])})"
        if k == 'not':
            return f"L.not({self.e(a[0])})"
        if k == 'call':
            return self.call(a[0], a[1], True)
        if k == 'mcall':
            return f"L.mcall({self.e(a[0])}, {jsstr(a[1].lower())}, [{', '.join(self.e(x) for x in a[2])}], ctx)"
        if k == 'list':
            return f"L.list([{', '.join(self.e(x) for x in a[0])}])"
        if k == 'plist':
            it = a[0]
            return f"L.plist([{', '.join(self.e(x) for x in it)}])"
        if k == 'the':
            return f"L.the({jsstr(a[0])})"
        if k == 'prop':
            return f"L.gp({self.e(a[0])}, {jsstr(a[1].lower())})"
        if k == 'spriteprop':
            return f"L.gp(L.sprite({self.e(a[0])}), {jsstr(a[1].lower())})"
        if k == 'memberprop':
            return f"L.gp(L.member({self.e(a[0])}{', ' + self.e(a[2]) if a[2] else ''}), {jsstr(a[1].lower())})"
        if k == 'soundprop':
            return f"L.gp(L.sound({self.e(a[0])}), {jsstr(a[1].lower())})"
        if k == 'numchunks':
            return f"L.numChunks({jsstr(a[0])}, {self.e(a[1])})"
        if k == 'numcast':
            return f"L.numCastMembers({self.e(a[0])})"
        if k == 'chunk':
            return f"L.chunk({self.chunkspec(a[0])}, {self.e(a[1])})"
        if k == 'field':
            return f"L.field({self.e(a[0])})"
        if k == 'toplevel':
            return f"L.top({jsstr(a[0])})"
        if k == 'intersects':
            return f"L.intersects({self.e(a[0])}, {self.e(a[1])})"
        if k == 'within':
            return f"L.within({self.e(a[0])}, {self.e(a[1])})"
        if k == 'raw':
            return 'undefined'
        return f"undefined /*{k}*/"

    def chunkspec(self, spec):
        parts = []
        for f, l in spec:
            parts.append('[%s,%s]' % ('0' if f is None else self.e(f), '0' if l is None else self.e(l)))
        return '[' + ','.join(parts) + ']'

    def call(self, name, args, expr):
        a = ', '.join(self.e(x) for x in args)
        if name.startswith('@local:'):
            hn = name[7:]
            return f"L.local(SC, {jsstr(hn.lower())}, [{a}], ctx)"
        return f"L.call({jsstr(name.lower())}, [{a}], ctx)"

    def assign(self, tgt, val):
        k, a = tgt.k, tgt.a
        v = self.e(val)
        if k == 'var':
            return f"{self.var(tgt)} = {v};"
        if k == 'prop':
            return f"L.sp({self.e(a[0])}, {jsstr(a[1].lower())}, {v});"
        if k == 'spriteprop':
            return f"L.sp(L.sprite({self.e(a[0])}), {jsstr(a[1].lower())}, {v});"
        if k == 'memberprop':
            return f"L.sp(L.member({self.e(a[0])}{', ' + self.e(a[2]) if a[2] else ''}), {jsstr(a[1].lower())}, {v});"
        if k == 'soundprop':
            return f"L.sp(L.sound({self.e(a[0])}), {jsstr(a[1].lower())}, {v});"
        if k == 'the':
            return f"L.setThe({jsstr(a[0])}, {v});"
        if k == 'field':
            return f"L.setField({self.e(a[0])}, {v});"
        return f"/* affectation non gérée {k} */"

    def stmts(self, L, ind):
        out = []
        pad = '  ' * ind
        for s in L:
            k, a = s.k, s.a
            if k == 'expr':
                out.append(pad + self.e(a[0]) + ';')
            elif k == 'call':
                out.append(pad + self.call(a[0], a[1], False) + ';')
                if a[0].lower() == 'pass':  # pass : quitte le gestionnaire et transmet l'événement
                    out.append(pad + 'return;')
            elif k == 'mcall':
                out.append(pad + self.e(N('mcall', *a)) + ';')
            elif k == 'assign':
                out.append(pad + self.assign(a[0], a[1]))
            elif k == 'put':
                mode, val, tgt = a
                if mode == 'into':
                    out.append(pad + self.assign(tgt, val))
                elif tgt.k == 'chunk':
                    out.append(pad + f"/* put chunk */ L.putChunk({jsstr(mode)}, {self.chunkspec(tgt.a[0])}, {self.e(tgt.a[1])}, {self.e(val)}, (v) => {{ {self.assign(tgt.a[1], N('raw', 'v')).replace('undefined', 'v')} }});")
                else:
                    fn = 'cat' if mode == 'after' else 'catb'
                    if mode == 'after':
                        out.append(pad + self.assign(tgt, N('bin', 'joinstr', tgt, val)))
                    else:
                        out.append(pad + self.assign(tgt, N('bin', 'joinstr', val, tgt)))
            elif k == 'delete':
                out.append(pad + f"/* delete */")
            elif k == 'ret':
                out.append(pad + (f"return {self.e(a[0])};" if a and a[0] is not None else 'return;'))
            elif k == 'if':
                out.append(pad + f"if (L.truth({self.e(a[0])})) {{")
                out += self.stmts(a[1], ind + 1)
                if a[2]:
                    out.append(pad + '} else {')
                    out += self.stmts(a[2], ind + 1)
                out.append(pad + '}')
            elif k == 'while':
                out.append(pad + f"while (L.truth({self.e(a[0])})) {{")
                out.append(pad + '  L.guard();')
                out += self.stmts(a[1], ind + 1)
                out.append(pad + '}')
            elif k == 'for':
                v, lo, hi, down, body = a
                vn = self.e(v)
                tmp = '_e' + str(id(s) % 100000)
                out.append(pad + f"for ({vn} = {self.e(lo)}; ; {vn} = L.{'sub' if down else 'add'}({vn}, 1)) {{")
                out.append(pad + f"  if (!L.truth(L.{'ge' if down else 'le'}({vn}, {self.e(hi)}))) break;")
                out += self.stmts(body, ind + 1)
                out.append(pad + '}')
            elif k == 'forin':
                v, lst, body = a
                tmp = '_l' + str(abs(hash(id(s))) % 100000)
                out.append(pad + f"for (const {tmp} of L.iter({self.e(lst)})) {{")
                out.append(pad + f"  {self.e(v)} = {tmp};")
                out += self.stmts(body, ind + 1)
                out.append(pad + '}')
            elif k == 'case':
                tmp = '_c' + str(abs(hash(id(s))) % 100000)
                out.append(pad + f"{{ const {tmp} = {self.e(a[0])};")
                first = True
                for vals, body in a[1]:
                    cond = ' || '.join(f"L.eqb({tmp}, {self.e(v)})" for v in vals)
                    out.append(pad + ('  if (' if first else '  } else if (') + cond + ') {')
                    out += self.stmts(body, ind + 2)
                    first = False
                if a[2] is not None:
                    if first:
                        out.append(pad + '  {')
                    else:
                        out.append(pad + '  } else {')
                    out += self.stmts(a[2], ind + 2)
                if not first or a[2] is not None:
                    out.append(pad + '  }')
                out.append(pad + '}')
            elif k == 'break':
                out.append(pad + 'break;')
            elif k == 'continue':
                out.append(pad + 'continue;')
            elif k == 'tell':
                out += self.stmts(a[1], ind)
            elif k == 'comment':
                out.append(pad + '// ' + a[0])
            else:
                out.append(pad + f"/* {k}? */")
        return out


# -------------------------------------------------------------- decompiler
class DecompError(Exception):
    pass


class HandlerDecomp:
    def __init__(self, sc, h):
        self.sc, self.h = sc, h
        self.code = h.code
        self.idx = {ins.pos: i for i, ins in enumerate(self.code)}
        self.endpos = (self.code[-1].pos + self.code[-1].size) if self.code else 0
        self.names = sc.names
        self.find_loops()

    # ---- helpers
    def at(self, pos):
        if pos == self.endpos:
            return len(self.code)
        return self.idx[pos]

    def target(self, ins):
        if ins.name == 'endrepeat':
            return ins.pos - ins.arg
        return ins.pos + ins.arg

    def var_of(self, ins):
        n = ins.name
        if n in ('getlocal', 'setlocal'):
            return N('var', 'local', self.h.locals[ins.arg])
        if n in ('getparam', 'setparam'):
            return N('var', 'param', self.h.args[ins.arg])
        if n in ('getglobal', 'setglobal', 'getglobal2', 'setglobal2'):
            return N('var', 'global', self.names[ins.arg])
        if n in ('getprop', 'setprop'):
            return N('var', 'prop', self.names[ins.arg])
        return None

    def is_one_step(self, x, y, v):
        """« i + 1 » ou « 1 + i » : un entier 1 (pushint8, 16 ou 32) et la variable de la boucle"""
        un = lambda ins: ins.name in ('pushint8', 'pushint16', 'pushint32') and ins.arg == 1
        return (un(x) and self.same_var(y, v)) or (un(y) and self.same_var(x, v))

    def same_var(self, a, b):
        va, vb = self.var_of(a), self.var_of(b)
        return va is not None and vb is not None and va.a[0] == vb.a[0] and va.a[1] == vb.a[1]

    def find_loops(self):
        """repère les boucles repeat à partir des sauts arrière"""
        self.loops = {}  # index de début (cible endrepeat) -> info
        self.loop_by_end = {}
        C = self.code
        for ei, ins in enumerate(C):
            if ins.name != 'endrepeat':
                continue
            start = self.at(self.target(ins))
            endpos = ins.pos + ins.size
            # condition : premier jmpifz après start qui sort de la boucle
            ji = None
            for k in range(start, ei):
                if C[k].name == 'jmpifz' and self.target(C[k]) == endpos:
                    ji = k
                    break
            info = {'start': start, 'end': ei, 'cond': ji, 'type': 'while', 'next': start}
            # repeat with x in list
            if ji is not None and ji - start == 3 and C[start].name == 'peek' and C[start].arg == 0 and \
                    C[start + 1].name == 'peek' and C[start + 1].arg == 2 and C[start + 2].name == 'lteq':
                info['type'] = 'in'
                info['next'] = ei - 2  # pushint8 1 ; add ; endrepeat
                info['var_set'] = ji + 5  # peek2 peek1 pusharglist2 extcall getAt set
            elif ji is not None and ji >= 2 and C[ji - 1].name in ('lteq', 'gteq') and self.var_of(C[start]) \
                    and start > 0 and self.var_of(C[start - 1]) and self.same_var(C[start - 1], C[start]) \
                    and ei >= 4 and C[ei - 1].name.startswith('set') and self.same_var(C[ei - 1], C[start]) \
                    and C[ei - 2].name in ('add', 'sub') and self.is_one_step(C[ei - 4], C[ei - 3], C[start]):
                info['type'] = 'with'
                info['down'] = C[ji - 1].name == 'gteq'
                info['next'] = ei - 4
            self.loops[start] = info
            self.loop_by_end[ei] = info

    # ---- main
    def run(self):
        self.loopstack = []
        body = self.block(0, len(self.code), [])
        # retirer le dernier 'exit' implicite
        if body and body[-1].k == 'ret' and not body[-1].a:
            body = body[:-1]
        return body

    def block(self, i, j, stack):
        out = []
        C = self.code
        while i < j:
            ins = C[i]
            # boucle ?
            if i in self.loops and not getattr(self, '_inloop_start', None) == i:
                info = self.loops[i]
                i = self.do_loop(info, out, stack)
                continue
            n = ins.name
            a = ins.arg
            if n == 'jmpifz':
                tgt = self.at(self.target(ins))
                cond = stack.pop()
                # case : peek 0 ; valeur ; eq ; jmpifz
                then_end = tgt
                else_end = None
                if tgt > i and tgt - 1 > i and C[tgt - 1].name == 'jmp' and self.target(C[tgt - 1]) > C[tgt - 1].pos \
                        and not self.is_loop_jump(C[tgt - 1]):
                    else_end = self.at(self.target(C[tgt - 1]))
                    then_end = tgt - 1
                if tgt <= i:
                    raise DecompError('jmpifz arrière')
                then = self.block(i + 1, then_end, list(stack))
                els = []
                if else_end is not None:
                    els = self.block(tgt, else_end, list(stack))
                    i = else_end
                else:
                    i = tgt
                out.append(N('if', cond, then, els))
                continue
            if n == 'jmp':
                lj = self.is_loop_jump(ins)
                if lj == 'break':
                    out.append(N('break'))
                elif lj == 'continue':
                    out.append(N('continue'))
                else:
                    tgt = self.at(self.target(ins))
                    if tgt == len(C) or (tgt < len(C) and C[tgt].name == 'ret' and tgt == len(C) - 1):
                        out.append(N('ret'))
                    else:
                        out.append(N('comment', f'jmp {ins.pos}->{self.target(ins)} non résolu'))
                i += 1
                continue
            if n == 'peek' and a == 0:
                # début de 'case'
                r = self.try_case(i, j, stack, out)
                if r is not None:
                    i = r
                    continue
            self.simple(ins, stack, out)
            i += 1
        return out

    def is_loop_jump(self, ins):
        if ins.name != 'jmp':
            return None
        tpos = self.target(ins)
        for info in reversed(self.loopstack):
            endpos = self.code[info['end']].pos + self.code[info['end']].size
            if info['type'] == 'in':
                # sortie vers le 'pop 3'
                if tpos == endpos:
                    return 'break'
            elif tpos == endpos:
                return 'break'
            if tpos == self.code[info['next']].pos:
                return 'continue'
            return None
        return None

    def do_loop(self, info, out, stack):
        C = self.code
        s, e, ji = info['start'], info['end'], info['cond']
        if ji is None:
            # repeat while TRUE sans condition explicite
            self.loopstack.append(info)
            body = self.block(s, e, [])
            self.loopstack.pop()
            out.append(N('while', N('lit', ('int', 1)), body))
            return e + 1
        if info['type'] == 'with':
            # l'initialisation vient d'être émise : dernière instruction 'assign'
            init = out.pop() if out and out[-1].k == 'assign' else None
            st = []
            self.exprs(s + 1, ji - 1, st)
            hi = st[-1]
            var = self.var_of(C[s])
            self.loopstack.append(info)
            body = self.block(ji + 1, info['next'], [])
            self.loopstack.pop()
            lo = init.a[1] if init else N('lit', ('int', 0))
            out.append(N('for', var, lo, hi, info['down'], body))
            return e + 1
        if info['type'] == 'in':
            # pile : liste, count(liste), 1
            lst = stack[-3]
            del stack[-3:]
            setins = C[info['var_set']]
            var = self.var_of(setins)
            self.loopstack.append(info)
            body = self.block(info['var_set'] + 1, info['next'], [])
            self.loopstack.pop()
            out.append(N('forin', var, lst, body))
            k = e + 1
            if k < len(C) and C[k].name == 'pop' and C[k].arg == 3:
                k += 1
            return k
        st = []
        self.exprs(s, ji, st)
        cond = st[-1]
        self.loopstack.append(info)
        body = self.block(ji + 1, e, [])
        self.loopstack.pop()
        out.append(N('while', cond, body))
        return e + 1

    def exprs(self, i, j, st):
        out = []
        for k in range(i, j):
            self.simple(self.code[k], st, out)
        if out:
            raise DecompError('instruction dans une condition')

    def try_case(self, i, j, stack, out):
        """case x of : peek 0, push v, eq, jmpifz next / (plusieurs valeurs : jmpifz -> jmp)"""
        C = self.code
        subject = stack[-1]
        branches = []
        k = i
        end_target = None
        other = None
        while True:
            if k < j and C[k].name == 'peek' and C[k].arg == 0:
                vals = []
                body_start = None
                # une ou plusieurs valeurs
                while C[k].name == 'peek' and C[k].arg == 0:
                    st = [subject]
                    m = k + 1
                    st2 = []
                    while C[m].name not in ('eq', 'nteq'):
                        self.simple(C[m], st2, [])
                        m += 1
                    vals.append(st2[-1])
                    if C[m].name == 'eq' and C[m + 1].name == 'jmpifz':
                        nxt = self.at(self.target(C[m + 1]))
                        body_start = m + 2
                        k = nxt
                        break
                    elif C[m].name == 'nteq' and C[m + 1].name == 'jmpifz':
                        # valeur multiple : saute vers le corps si égal
                        k = m + 2
                        body_start = self.at(self.target(C[m + 1]))
                        continue
                    else:
                        return None
                # le corps se termine par jmp vers la fin (ou est le dernier)
                body_end = k
                if C[body_end - 1].name == 'jmp':
                    end_target = self.at(self.target(C[body_end - 1]))
                    body_end -= 1
                body = self.block(body_start, body_end, [])
                branches.append((vals, body))
                if end_target is not None and k >= end_target:
                    break
                continue
            # otherwise ou fin : pop 1
            if C[k].name == 'pop' and C[k].arg == 1:
                k += 1
                if end_target is not None and k < end_target:
                    other = self.block(k, end_target, [])
                    k = end_target
                break
            if end_target is not None and k < end_target:
                # otherwise : le corps suit directement la dernière clause, le « pop 1 » vient après
                other = self.block(k, end_target, [])
                k = end_target
            break
        if end_target is not None and k < end_target:
            k = end_target
        stack.pop()
        if k < len(C) and C[k].name == 'pop' and C[k].arg == 1:
            k += 1
        out.append(N('case', subject, branches, other))
        return k

    def name(self, i):
        return self.names[i]

    def chunkref(self, stack, string):
        lastLine = stack.pop(); firstLine = stack.pop()
        lastItem = stack.pop(); firstItem = stack.pop()
        lastWord = stack.pop(); firstWord = stack.pop()
        lastChar = stack.pop(); firstChar = stack.pop()

        def z(n):
            return n.k == 'lit' and n.a[0] == ('int', 0)

        spec = []
        for f, l in ((firstChar, lastChar), (firstWord, lastWord), (firstItem, lastItem), (firstLine, lastLine)):
            if z(f):
                spec.append((None, None))
            else:
                spec.append((f, None if z(l) else l))
        return N('chunk', spec, string)

    def readvar(self, vt, stack):
        castID = None
        if vt == 6:
            castID = stack.pop()
        idn = stack.pop()
        if vt in (1, 2):
            return N('var', 'global', idn.a[1] if idn.k == 'var' else self.e_name(idn))
        if vt == 3:
            return N('var', 'prop', self.e_name(idn))
        if vt == 4:
            return N('var', 'param', self.h.args[idn.a[0][1] // getattr(self.sc, 'mult', 1)])
        if vt == 5:
            return N('var', 'local', self.h.locals[idn.a[0][1] // getattr(self.sc, 'mult', 1)])
        if vt == 6:
            return N('field', idn)
        raise DecompError('readvar %d' % vt)

    def e_name(self, n):
        if n.k == 'var':
            return n.a[1]
        if n.k == 'sym':
            return n.a[0]
        if n.k == 'lit':
            return str(n.a[0][1])
        return '?'

    def simple(self, ins, st, out):
        n, a = ins.name, ins.arg
        if n == 'pushzero':
            st.append(N('lit', ('int', 0)))
        elif n in ('pushint8', 'pushint16', 'pushint32'):
            st.append(N('lit', ('int', a)))
        elif n == 'pushfloat32':
            st.append(N('lit', ('float', a)))
        elif n == 'pushcons':
            st.append(N('lit', self.sc.literals[a]))
        elif n == 'pushsymb':
            st.append(N('sym', self.name(a)))
        elif n == 'pushvarref':
            st.append(N('var', 'ref', self.name(a)))
        elif n in BINOPS:
            b = st.pop(); x = st.pop()
            st.append(N('bin', n, x, b))
        elif n == 'inv':
            x = st.pop()
            if x.k == 'lit' and x.a[0][0] in ('int', 'float'):
                st.append(N('lit', (x.a[0][0], -x.a[0][1])))
            else:
                st.append(N('neg', x))
        elif n == 'not':
            st.append(N('not', st.pop()))
        elif n in ('pusharglist', 'pusharglistnoret'):
            args = st[len(st) - a:] if a else []
            del st[len(st) - a:]
            st.append(N('args', args, n == 'pusharglistnoret'))
        elif n == 'pushlist':
            al = st.pop()
            st.append(N('list', al.a[0]))
        elif n == 'pushproplist':
            al = st.pop()
            st.append(N('plist', al.a[0]))
        elif n in ('getlocal', 'getparam', 'getglobal', 'getglobal2', 'getprop'):
            st.append(self.var_of(ins))
        elif n in ('setlocal', 'setparam', 'setglobal', 'setglobal2', 'setprop'):
            v = st.pop()
            out.append(N('assign', self.var_of(ins), v))
        elif n in ('extcall', 'localcall'):
            al = st.pop()
            nm = self.name(a) if n == 'extcall' else '@local:' + self.sc.handlers[a].name
            args = al.a[0]
            if n == 'extcall' and nm == 'return' and al.a[1]:
                out.append(N('ret', args[0] if args else None))
                return
            if al.a[1]:
                out.append(N('call', nm, args))
            else:
                st.append(N('call', nm, args))
        elif n == 'objcall':
            al = st.pop()
            args = al.a[0]
            node = N('mcall', args[0], self.name(a), args[1:])
            if al.a[1]:
                out.append(N('mcall', args[0], self.name(a), args[1:]))
            else:
                st.append(node)
        elif n == 'thebuiltin':
            st.pop()
            st.append(N('the', self.name(a)))
        elif n == 'getmovieprop':
            st.append(N('the', self.name(a)))
        elif n == 'setmovieprop':
            out.append(N('assign', N('the', self.name(a)), st.pop()))
        elif n == 'gettoplevelprop':
            st.append(N('toplevel', self.name(a)))
        elif n in ('getobjprop', 'getchainedprop'):
            o = st.pop()
            st.append(N('prop', o, self.name(a)))
        elif n == 'setobjprop':
            v = st.pop(); o = st.pop()
            out.append(N('assign', N('prop', o, self.name(a)), v))
        elif n == 'ret':
            out.append(N('ret'))
        elif n == 'peek':
            st.append(st[-1 - a])
        elif n == 'pop':
            for _ in range(a):
                if not st:              # « pop 1 » avant un return dans un case : le sujet est hors du bloc
                    break
                x = st.pop()
                if x.k in ('call', 'mcall'):
                    out.append(N('expr', x))
        elif n == 'swap':
            st[-1], st[-2] = st[-2], st[-1]
        elif n == 'get':
            pid = st.pop().a[0][1]
            st.append(self.prop_v4(a, pid, st))
        elif n == 'set':
            pid = st.pop().a[0][1]
            v = st.pop()
            out.append(N('assign', self.prop_v4(a, pid, st), v))
        elif n == 'getchunk':
            s = st.pop()
            st.append(self.chunkref(st, s))
        elif n == 'put':
            pt = (a >> 4) & 0xF
            vt = a & 0xF
            var = self.readvar(vt, st)
            val = st.pop()
            out.append(N('put', {1: 'into', 2: 'after', 3: 'before'}.get(pt, 'into'), val, var))
        elif n == 'putchunk':
            pt = (a >> 4) & 0xF
            vt = a & 0xF
            var = self.readvar(vt, st)
            ch = self.chunkref(st, var)
            val = st.pop()
            out.append(N('put', {1: 'into', 2: 'after', 3: 'before'}.get(pt, 'into'), val, ch))
        elif n == 'deletechunk':
            var = self.readvar(a, st)
            out.append(N('delete', self.chunkref(st, var)))
        elif n == 'getfield':
            fid = st.pop()
            st.append(N('field', fid))
        elif n == 'ontospr':
            b = st.pop(); x = st.pop()
            st.append(N('intersects', x, b))
        elif n == 'intospr':
            b = st.pop(); x = st.pop()
            st.append(N('within', x, b))
        elif n == 'pushchunkvarref':
            st.append(self.readvar(a, st))
        else:
            raise DecompError('opcode non géré: %s' % n)

    def prop_v4(self, t, pid, st):
        if t == 0x00:
            if pid <= 0x0b:
                return N('the', ['floatPrecision', 'mouseDownScript', 'mouseUpScript', 'keyDownScript',
                                 'keyUpScript', 'timeoutScript', 'short time', 'abbr time', 'long time',
                                 'short date', 'abbr date', 'long date'][pid])
            s = st.pop()
            return N('raw', 'the last %s in %s' % (CHUNK.get(pid - 0x0b), LingoPrinter(self.sc).e(s)))
        if t == 0x01:
            s = st.pop()
            return N('numchunks', CHUNK[pid], s)
        if t == 0x04:
            sid = st.pop()
            return N('soundprop', sid, 'volume')
        if t == 0x06:
            sid = st.pop()
            return N('spriteprop', sid, SPRITE_PROPS[pid])
        if t == 0x07:
            return N('the', ANIM_PROPS[pid])
        if t == 0x08:
            if pid == 0x02:
                cl = st.pop()
                if cl.k == 'lit' and cl.a[0] == ('int', 0):
                    return N('the', 'number of castMembers')
                return N('numcast', cl)
            return N('the', ANIM2_PROPS[pid])
        if t in (0x09, 0x0a):
            cl = st.pop()
            mid = st.pop()
            if cl.k == 'lit' and cl.a[0] == ('int', 0):
                cl = None
            if t == 0x0a:
                return N('field', mid)
            return N('memberprop', mid, MEMBER_PROPS[pid], cl)
        raise DecompError('get/set type %x' % t)


def decompile_script(sc, title=''):
    lp = LingoPrinter(sc)
    lines = []
    if sc.props:
        lines.append('property ' + ', '.join(sc.props))
    if sc.globals:
        lines.append('global ' + ', '.join(sc.globals))
    if lines:
        lines.append('')
    hjs = []
    for h in sc.handlers:
        try:
            body = HandlerDecomp(sc, h).run()
            err = None
        except Exception as ex:  # noqa
            import traceback
            err = '%s: %s' % (type(ex).__name__, ex)
            body = [N('comment', 'ERREUR DE DÉCOMPILATION : ' + err)]
        lines.append(f"on {h.name}{' ' + ', '.join(h.args) if h.args else ''}")
        if h.globals:
            lines.append('  global ' + ', '.join(h.globals))
        lines += lp.stmts(body, 1)
        lines.append('end')
        lines.append('')
        jp = JSPrinter(sc, h)
        params = [a for a in h.args]
        js = []
        js.append(f"{jsstr(h.name.lower())}: function (ctx, args) {{")
        decl = []
        for k, p in enumerate(params):
            decl.append(f"{jsname(p)} = L.arg(args, {k})")
        for l in h.locals:
            if l not in params:
                decl.append(f"{jsname(l)} = L.VOID")
        if decl:
            js.append('  let ' + ', '.join(decl) + ';')
        if err:
            js.append(f"  L.untranslated({jsstr(h.name)}, {jsstr(err)});")
        js += jp.stmts(body, 1)
        js.append('}')
        hjs.append(('\n'.join(js), err))
    return '\n'.join(lines), hjs
