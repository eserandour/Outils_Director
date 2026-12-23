"""Lecture du bytecode Lingo (LctX / Lnam / Lscr), Director 6 à 11.5."""
import struct
from rifx import dec

OP1 = {0x01: 'ret', 0x02: 'retfactory', 0x03: 'pushzero', 0x04: 'mul', 0x05: 'add', 0x06: 'sub', 0x07: 'div',
       0x08: 'mod', 0x09: 'inv', 0x0a: 'joinstr', 0x0b: 'joinpadstr', 0x0c: 'lt', 0x0d: 'lteq', 0x0e: 'nteq',
       0x0f: 'eq', 0x10: 'gt', 0x11: 'gteq', 0x12: 'and', 0x13: 'or', 0x14: 'not', 0x15: 'containsstr',
       0x16: 'contains0str', 0x17: 'getchunk', 0x18: 'hilitechunk', 0x19: 'ontospr', 0x1a: 'intospr',
       0x1b: 'getfield', 0x1c: 'starttell', 0x1d: 'endtell', 0x1e: 'pushlist', 0x1f: 'pushproplist',
       0x21: 'swap', 0x24: 'calljavascript'}
OPN = {0x41: 'pushint8', 0x42: 'pusharglistnoret', 0x43: 'pusharglist', 0x44: 'pushcons', 0x45: 'pushsymb',
       0x46: 'pushvarref', 0x48: 'getglobal2', 0x49: 'getglobal', 0x4a: 'getprop', 0x4b: 'getparam',
       0x4c: 'getlocal', 0x4e: 'setglobal2', 0x4f: 'setglobal', 0x50: 'setprop', 0x51: 'setparam',
       0x52: 'setlocal', 0x53: 'jmp', 0x54: 'endrepeat', 0x55: 'jmpifz', 0x56: 'localcall', 0x57: 'extcall',
       0x58: 'objcallv4', 0x59: 'put', 0x5a: 'putchunk', 0x5b: 'deletechunk', 0x5c: 'get', 0x5d: 'set',
       0x5f: 'getmovieprop', 0x60: 'setmovieprop', 0x61: 'getobjprop', 0x62: 'setobjprop', 0x63: 'tellcall',
       0x64: 'peek', 0x65: 'pop', 0x66: 'thebuiltin', 0x67: 'objcall', 0x6d: 'pushchunkvarref',
       0x6e: 'pushint16', 0x6f: 'pushint32', 0x70: 'getchainedprop', 0x71: 'pushfloat32',
       0x72: 'gettoplevelprop', 0x73: 'newobj'}


def names_from_lnam(data):
    unk0, unk1, l1, l2, off, cnt = struct.unpack('>iiIIHH', data[:20])
    p = off
    out = []
    for i in range(cnt):
        n = data[p]
        out.append(dec(data[p + 1:p + 1 + n]))
        p += 1 + n
    return out


class Instr:
    __slots__ = ('pos', 'op', 'name', 'arg', 'size')

    def __init__(self, pos, op, name, arg, size):
        self.pos, self.op, self.name, self.arg, self.size = pos, op, name, arg, size

    def __repr__(self):
        return f"{self.pos:4d} {self.name} {'' if self.arg is None else self.arg}"


class Handler:
    pass


class Script:
    def __init__(self, data, names):
        self.names = names
        # un script orphelin (reste d'une ancienne version du film) peut citer des noms disparus
        nm = lambda x: names[x] if 0 <= x < len(names) else '?%d' % x
        d = data
        self.d = d
        g = lambda f, o: struct.unpack('>' + f, d[o:o + struct.calcsize(f)])[0]
        self.number = g('H', 18)
        self.flags = g('I', 38)
        self.castID = g('i', 44)
        self.factoryNameID = g('h', 48)
        nh = g('H', 50)
        self.props = self._ids(g('H', 60), g('I', 62))
        self.globals = self._ids(g('H', 66), g('I', 68))
        hc, ho = g('H', 72), g('I', 74)
        lc, lo = g('H', 78), g('I', 80)
        ldc, ldo = g('I', 84), g('I', 88)
        # literals
        self.literals = []
        for i in range(lc):
            t, off = struct.unpack('>Ii', d[lo + 8 * i:lo + 8 * i + 8])
            if t == 4:
                self.literals.append(('int', off))
            else:
                p = ldo + off
                ln = struct.unpack('>I', d[p:p + 4])[0]
                raw = d[p + 4:p + 4 + ln]
                if t == 1:
                    self.literals.append(('str', dec(raw.rstrip(b'\x00'))))
                elif t == 9:
                    if ln == 8:
                        v = struct.unpack('>d', raw)[0]
                    else:  # 80-bit extended
                        v = ext80(raw)
                    self.literals.append(('float', v))
                else:
                    self.literals.append(('?%d' % t, raw))
        # handlers: size of a record
        # taille d'une fiche de handler : 46 octets (Director 10 et +) ou 42 (Director 8.5 et avant) ;
        # on garde la première qui donne des fiches cohérentes (noms connus, code dans le script)
        def coherent(rec):
            for i in range(hc):
                p = ho + rec * i
                if p + 30 > len(d):
                    return False
                nid, _, clen, coff, argc, argo, locc, loco, gc, go = struct.unpack('>HHIIHIHIHI', d[p:p + 30])
                if nid >= len(names) or coff + clen > len(d):
                    return False
                for n, o in ((argc, argo), (locc, loco), (gc, go)):
                    if n and (o + 2 * n > len(d) or any(x >= len(names) for x in struct.unpack('>%dH' % n, d[o:o + 2 * n]))):
                        return False
            return True
        rec = 46 if coherent(46) else 42
        self.handlers = []
        for i in range(hc):
            p = ho + rec * i
            h = Handler()
            (h.nameID, h.vectorPos, h.clen, h.coff, h.argc, h.argo, h.locc, h.loco, h.gc, h.go) = \
                struct.unpack('>HHIIHIHIHI', d[p:p + 30])
            h.name = nm(h.nameID)
            h.args = [nm(x) for x in self._ids(h.argc, h.argo)]
            h.locals = [nm(x) for x in self._ids(h.locc, h.loco)]
            h.globals = [nm(x) for x in self._ids(h.gc, h.go)]
            h.code = self._disasm(d[h.coff:h.coff + h.clen])
            self.handlers.append(h)
        self.props = [nm(x) for x in self.props]
        self.globals = [nm(x) for x in self.globals]

    # Les index des littéraux, paramètres et variables locales sont des numéros (Director 8.5 et
    # après) ou des décalages de 8 octets (versions plus anciennes) : « mult » vaut 1 ou 8.
    INDEXES = {'pushcons': 'literals', 'getparam': 'args', 'setparam': 'args',
               'getlocal': 'locals', 'setlocal': 'locals'}

    def coherent_mult(self, mult):
        for h in self.handlers:
            for ins in h.code:
                t = self.INDEXES.get(ins.name)
                if t is None:
                    continue
                n = len(self.literals) if t == 'literals' else len(getattr(h, t))
                if ins.arg % mult or not 0 <= ins.arg // mult < n:
                    return False
        return True

    def apply_mult(self, mult):
        self.mult = mult
        if mult == 1:
            return
        for h in self.handlers:
            for ins in h.code:
                if ins.name in self.INDEXES:
                    ins.arg //= mult

    def _ids(self, n, o):
        return list(struct.unpack('>%dH' % n, self.d[o:o + 2 * n])) if n else []

    def _disasm(self, c):
        out = []
        p = 0
        while p < len(c):
            op = c[p]
            start = p
            p += 1
            if op >= 0x40:
                base = 0x40 + op % 0x40
                name = OPN.get(base, 'op%02x' % base)
                if op >= 0xc0:
                    arg = struct.unpack('>i', c[p:p + 4])[0]; p += 4
                elif op >= 0x80:
                    if base in (0x41, 0x6e):
                        arg = struct.unpack('>h', c[p:p + 2])[0]
                    else:
                        arg = struct.unpack('>H', c[p:p + 2])[0]
                    p += 2
                else:
                    arg = c[p] if base != 0x41 else struct.unpack('>b', c[p:p + 1])[0]
                    p += 1
                if base == 0x71:
                    arg = struct.unpack('>f', struct.pack('>i', arg))[0]
                out.append(Instr(start, base, name, arg, p - start))
            else:
                out.append(Instr(start, op, OP1.get(op, 'op%02x' % op), None, 1))
        return out


def ext80(b):
    exp = ((b[0] & 0x7f) << 8) | b[1]
    mant = int.from_bytes(b[2:10], 'big')
    sign = -1 if b[0] & 0x80 else 1
    if exp == 0 and mant == 0:
        return 0.0
    return sign * mant * 2.0 ** (exp - 16383 - 63)


def load_scripts(r):
    """renvoie (names, {sectionID: Script}, liste ordonnée des entrées LctX)"""
    lctx = r.first('LctX') or r.first('Lctx')
    res = []
    ctxs = r.all('LctX') + r.all('Lctx')
    allscripts = []
    for lctx in ctxs:
        d = lctx.data
        u0, u1, cnt, cnt2, eoff = struct.unpack('>iiIIH', d[:18])
        lnam_id = struct.unpack('>i', d[32:36])[0]
        names = names_from_lnam(r.chunks[lnam_id].data)
        scripts = []
        for i in range(cnt):
            p = eoff + 12 * i
            u, sec, a, b = struct.unpack('>iiHH', d[p:p + 12])
            if sec > 0 and r.chunks[sec].fourcc == 'Lscr':
                scripts.append(Script(r.chunks[sec].data, names))
            else:
                scripts.append(None)
        # même multiplicateur pour tout le contexte : le premier qui rend tous les index valides
        vals = [s for s in scripts if s]
        mult = next((m for m in (1, 8) if all(s.coherent_mult(m) for s in vals)), None)
        if mult is None:                          # aucun parfait : le moins mauvais, script par script
            for s in vals:
                s.apply_mult(next((m for m in (1, 8) if s.coherent_mult(m)), 1))
        else:
            for s in vals:
                s.apply_mult(mult)
        allscripts.append((names, scripts))
    return allscripts
