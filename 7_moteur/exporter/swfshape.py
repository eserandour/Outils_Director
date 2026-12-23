"""Décodage minimal des formes vectorielles Director (SWF v1 embarqué dans XMED)."""
import struct


class Bits:
    def __init__(self, d, p=0):
        self.d, self.p, self.bit = d, p, 0

    def ub(self, n):
        v = 0
        for _ in range(n):
            byte = self.d[self.p]
            v = (v << 1) | ((byte >> (7 - self.bit)) & 1)
            self.bit += 1
            if self.bit == 8:
                self.bit = 0; self.p += 1
        return v

    def sb(self, n):
        v = self.ub(n)
        if n and v & (1 << (n - 1)):
            v -= 1 << n
        return v

    def align(self):
        if self.bit:
            self.bit = 0; self.p += 1

    def u8(self):
        self.align(); v = self.d[self.p]; self.p += 1; return v

    def u16(self):
        self.align(); v = struct.unpack('<H', self.d[self.p:self.p + 2])[0]; self.p += 2; return v


def rect(b):
    n = b.ub(5)
    r = [b.sb(n) for _ in range(4)]
    b.align()
    return r  # xmin xmax ymin ymax


def matrix(b):
    b.align()
    m = dict(sx=1.0, sy=1.0, r0=0.0, r1=0.0, tx=0, ty=0)
    if b.ub(1):
        n = b.ub(5); m['sx'] = b.sb(n) / 65536.0; m['sy'] = b.sb(n) / 65536.0
    if b.ub(1):
        n = b.ub(5); m['r0'] = b.sb(n) / 65536.0; m['r1'] = b.sb(n) / 65536.0
    n = b.ub(5); m['tx'] = b.sb(n); m['ty'] = b.sb(n)
    b.align()
    return m


def styles(b, shape_ver):
    fills = []
    n = b.u8()
    if n == 0xff:
        n = b.u16()
    for _ in range(n):
        t = b.u8()
        f = dict(type=t)
        if t == 0:
            f['color'] = [b.u8(), b.u8(), b.u8()] + ([b.u8()] if shape_ver >= 3 else [])
        elif t in (0x10, 0x12):
            f['matrix'] = matrix(b)
            ng = b.u8()
            f['grad'] = []
            for _ in range(ng):
                r = b.u8()
                c = [b.u8(), b.u8(), b.u8()] + ([b.u8()] if shape_ver >= 3 else [])
                f['grad'].append((r, c))
        elif t in (0x40, 0x41, 0x42, 0x43):
            f['bitmap'] = b.u16(); f['matrix'] = matrix(b)
        fills.append(f)
    lines = []
    n = b.u8()
    if n == 0xff:
        n = b.u16()
    for _ in range(n):
        w = b.u16()
        c = [b.u8(), b.u8(), b.u8()] + ([b.u8()] if shape_ver >= 3 else [])
        lines.append(dict(width=w, color=c))
    return fills, lines


def parse_shape(body, shape_ver):
    b = Bits(body)
    sid = b.u16()
    bounds = rect(b)
    fills, lines = styles(b, shape_ver)
    b.align()
    nf, nl = b.ub(4), b.ub(4)
    x = y = 0
    recs = []
    while True:
        if b.ub(1) == 0:
            flags = b.ub(5)
            if flags == 0:
                break
            r = dict(kind='style')
            if flags & 1:
                n = b.ub(5); x = b.sb(n); y = b.sb(n); r['move'] = (x, y)
            if flags & 2:
                r['fill0'] = b.ub(nf)
            if flags & 4:
                r['fill1'] = b.ub(nf)
            if flags & 8:
                r['line'] = b.ub(nl)
            if flags & 16:
                fills, lines = styles(b, shape_ver)
                nf, nl = b.ub(4), b.ub(4)
            recs.append(r)
        else:
            if b.ub(1):  # straight
                n = b.ub(4) + 2
                if b.ub(1):
                    dx = b.sb(n); dy = b.sb(n)
                elif b.ub(1):
                    dx = 0; dy = b.sb(n)
                else:
                    dx = b.sb(n); dy = 0
                x += dx; y += dy
                recs.append(dict(kind='line', to=(x, y)))
            else:
                n = b.ub(4) + 2
                cx = x + b.sb(n); cy = y + b.sb(n)
                ax = cx + b.sb(n); ay = cy + b.sb(n)
                x, y = ax, ay
                recs.append(dict(kind='curve', c=(cx, cy), to=(ax, ay)))
    return dict(bounds=bounds, fills=fills, lines=lines, recs=recs)


def parse_xmed(x):
    """XMED vectorShape : en-tête Director puis SWF"""
    i = x.find(b'FWS')
    swf = x[i:]
    ver = swf[3]
    ln = struct.unpack('<I', swf[4:8])[0]
    b = Bits(swf, 8)
    frame = rect(b)
    p = b.p + 4
    shapes = []
    while p < len(swf):
        tc = struct.unpack('<H', swf[p:p + 2])[0]; p += 2
        code, ln = tc >> 6, tc & 0x3f
        if ln == 0x3f:
            ln = struct.unpack('<I', swf[p:p + 4])[0]; p += 4
        body = swf[p:p + ln]; p += ln
        if code == 0:
            break
        if code in (2, 22, 32):
            shapes.append(parse_shape(body, {2: 1, 22: 2, 32: 3}[code]))
    return dict(header=x[:i], frame=frame, shapes=shapes)


def f32(u):
    return struct.unpack('>f', struct.pack('>I', u))[0]


class LVal:
    def __init__(self, d, p):
        self.d, self.p = d, p
        self.syms = []

    def u32(self):
        v = struct.unpack('>I', self.d[self.p:self.p + 4])[0]; self.p += 4; return v

    def i32(self):
        v = struct.unpack('>i', self.d[self.p:self.p + 4])[0]; self.p += 4; return v

    def val(self):
        t = self.u32()
        if t == 2:  # symbole
            n = self.u32()
            if n & 0x80000000:
                return ('sym', self.syms[n & 0x7fffffff])
            s = self.d[self.p:self.p + n].decode('latin1'); self.p += n
            self.syms.append(s)
            return ('sym', s)
        if t == 8:
            return ('point', self.i32(), self.i32())
        if t == 4:
            return ('int', self.i32())
        if t == 7:
            n = self.u32()
            return ('list', [self.val() for _ in range(n)])
        if t == 0x0a:
            n = self.u32()
            out = []
            for _ in range(n):
                k = self.val(); v = self.val(); out.append((k, v))
            return ('plist', out)
        if t == 0x12:
            return ('rgb', self.u32(), self.u32(), self.u32())
        if t == 9:
            return ('float', f32(self.u32()))
        raise ValueError('type %x à %d' % (t, self.p))


def vector_props(spec):
    i = spec.find(b'FLSH')
    d = spec[i + 8:]
    U = lambda k: struct.unpack('>I', d[4 * k:4 * k + 4])[0]
    I = lambda k: struct.unpack('>i', d[4 * k:4 * k + 4])[0]
    p = dict(regX=I(4), regY=I(3), rect=[I(6), I(5), I(8), I(7)], closed=U(30), strokeWidth=f32(U(31)),
             fillMode=['none', 'solid', 'gradient'][U(32)] if U(32) < 3 else 'none',
             gradientType=['linear', 'radial'][U(33)] if U(33) < 2 else 'linear',
             fillScale=f32(U(34)), fillDirection=f32(U(35)) if U(35) else 0.0, fillOffset=[I(36), I(37)],
             fillCycles=U(38), raw=[U(k) for k in range(9, 30)])
    cols = []
    k = 39
    for _ in range(4):
        assert U(k) == 0x12, (k, U(k))
        cols.append([U(k + 1), U(k + 2), U(k + 3)])
        k += 4
    # ordre vérifié sur le SWF embarqué : la 4e couleur est la couleur de fin du dégradé
    p['strokeColor'], p['fillColor'], p['backgroundColor'], p['endColor'] = cols
    lv = LVal(d, 4 * k)
    vl = lv.val()
    verts = []
    for item in vl[1]:
        if item[0] == 'plist':
            v = {}
            for (ks, vv) in item[1]:
                key = ks[1]
                if vv[0] == 'point':
                    # stocké (v, h) : vérifié sur la géométrie du SWF embarqué (bhgd, « cursor » vertical)
                    v[key] = [vv[2], vv[1]]
                else:
                    v[key] = vv
            verts.append(v)
        elif item[0] == 'list':
            verts.append({'newCurve': True})
        else:
            verts.append({'?': item})
    p['vertexList'] = verts
    p['tail'] = d[lv.p:].hex()
    return p
