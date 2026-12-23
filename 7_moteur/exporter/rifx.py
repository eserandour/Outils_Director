"""Lecteur minimal de fichiers Director MV93 (XFIR / RIFX non compressés)."""
import struct

# Codage des chaînes : MacRoman jusqu'à Director 10, UTF-8 à partir de Director 11
ENC = ['mac_roman']


def dec(b, errors='replace'):
    if ENC[0] == 'utf-8':
        try:
            return b.decode('utf-8')
        except UnicodeDecodeError:
            pass
    return b.decode('mac_roman', errors)


class Chunk:
    def __init__(self, f, idx, fourcc, length, offset):
        self.f, self.idx, self.fourcc, self.length, self.offset = f, idx, fourcc, length, offset

    @property
    def data(self):
        return self.f.raw[self.offset + 8:self.offset + 8 + self.length]

    def __repr__(self):
        return f"<{self.fourcc} #{self.idx} len={self.length}>"


class RIFX:
    def __init__(self, raw, base=0, name=''):
        self.name = name
        self.raw = raw
        r = self.raw
        sig = r[base:base + 4]
        self.le = sig == b'XFIR'
        if not self.le:
            assert sig == b'RIFX', sig
        self.E = '<' if self.le else '>'
        self.codec = self.fcc(r[base + 8:base + 12])
        # imap
        imap_off = base + 12
        assert self.fcc(r[imap_off:imap_off + 4]) == 'imap'
        mmap_off = self.u32(r, imap_off + 8 + 4)
        assert self.fcc(r[mmap_off:mmap_off + 4]) == 'mmap', self.fcc(r[mmap_off:mmap_off + 4])
        p = mmap_off + 8
        hs, es = struct.unpack(self.E + 'HH', r[p:p + 4])
        maxc, used = struct.unpack(self.E + 'ii', r[p + 4:p + 12])
        p += hs
        self.chunks = []
        for i in range(used):
            fc = self.fcc(r[p:p + 4])
            ln, off = struct.unpack(self.E + 'Ii', r[p + 4:p + 12])
            self.chunks.append(Chunk(self, i, fc, ln, off))
            p += es
        self._key()

    def fcc(self, b):
        return (b[::-1] if self.le else b).decode('latin1')

    def u32(self, b, o):
        return struct.unpack(self.E + 'I', b[o:o + 4])[0]

    def first(self, fc):
        for c in self.chunks:
            if c.fourcc == fc:
                return c
        return None

    def all(self, fc):
        return [c for c in self.chunks if c.fourcc == fc]

    def _key(self):
        k = self.first('KEY*')
        self.children = {}  # parent id -> list of (fourcc, child id)
        if not k:
            return
        d = k.data
        es, es2, maxc, used = struct.unpack(self.E + 'HHII', d[:12])
        p = es  # header size is first entry size? (12)
        p = 12
        for i in range(used):
            sec, cast = struct.unpack(self.E + 'ii', d[p:p + 8])
            fc = self.fcc(d[p + 8:p + 12])
            self.children.setdefault(cast, []).append((fc, sec))
            p += 12

    def child(self, parent, fc):
        for f, s in self.children.get(parent, []):
            if f == fc:
                return self.chunks[s]
        return None

    def cast_tables(self):
        """renvoie [(nom, [ids CASt])] depuis MCsL + CAS*."""
        res = []
        mcsl = self.first('MCsL')
        cass = self.all('CAS*')
        for c in cass:
            d = c.data
            ids = list(struct.unpack('>%di' % (len(d) // 4), d))
            res.append(ids)
        return res


TYPES = {1: 'bitmap', 2: 'filmLoop', 3: 'text', 4: 'palette', 5: 'picture', 6: 'sound', 7: 'button',
         8: 'shape', 9: 'movie', 10: 'digitalVideo', 11: 'script', 12: 'RTE', 14: 'transition', 15: 'xtra'}


def parse_list(d):
    """ListChunk du CASt (info). renvoie (header, items)"""
    if len(d) < 4:
        return None, []
    data_off = struct.unpack('>I', d[:4])[0]
    hdr = d[:data_off]
    p = data_off
    n = struct.unpack('>H', d[p:p + 2])[0]; p += 2
    offs = list(struct.unpack('>%dI' % n, d[p:p + 4 * n])); p += 4 * n
    ilen = struct.unpack('>I', d[p:p + 4])[0]; p += 4
    base = p
    items = []
    for i in range(n):
        a = offs[i]
        b = offs[i + 1] if i + 1 < n else ilen
        items.append(d[base + a:base + b])
    return hdr, items


def pstr(b):
    if not b:
        return ''
    n = b[0]
    return dec(b[1:1 + n])


class Member:
    def __init__(self, rifx, chunk, num):
        self.rifx, self.chunk, self.num = rifx, chunk, num
        d = chunk.data
        self.type, ilen, slen = struct.unpack('>III', d[:12])
        self.info_raw = d[12:12 + ilen]
        self.spec = d[12 + ilen:12 + ilen + slen]
        self.info_hdr, self.items = parse_list(self.info_raw)
        self.name = pstr(self.items[1]) if len(self.items) > 1 else ''
        self.script_text = dec(self.items[0]) if self.items else ''
        self.script_id = struct.unpack('>I', self.info_hdr[16:20])[0] if self.info_hdr and len(self.info_hdr) >= 20 else 0
        self.tname = TYPES.get(self.type, str(self.type))

    def child(self, fc):
        return self.rifx.child(self.chunk.idx, fc)

    def __repr__(self):
        return f"{self.num}:{self.tname}:{self.name!r}"


def casts(r):
    """liste des distributions : [(nom, min, [Member|None])]"""
    out = []
    mcsl = r.first('MCsL')
    names = []
    if mcsl:
        d = mcsl.data
        hdr, items = None, None
        # MCsL: dataOffset(4) unk(2) castCount(4) itemsPerCast(2) unk(2) ...
        doff = struct.unpack('>I', d[:4])[0]
        ncast = struct.unpack('>H', d[6:8])[0]
        per = struct.unpack('>H', d[8:10])[0]
        p = doff
        n = struct.unpack('>H', d[p:p + 2])[0]; p += 2
        offs = struct.unpack('>%dI' % n, d[p:p + 4 * n]); p += 4 * n
        ilen = struct.unpack('>I', d[p:p + 4])[0]; p += 4
        base = p
        items = [d[base + offs[i]: base + (offs[i + 1] if i + 1 < n else ilen)] for i in range(n)]
        for c in range(ncast):
            it = items[c * per:(c + 1) * per + 1]
            nm = pstr(it[1]) if len(it) > 1 else ''
            path = pstr(it[2]) if len(it) > 2 else ''
            mn, mx, cid = struct.unpack('>HHi', it[4][:8]) if len(it) > 4 and len(it[4]) >= 8 else (1, 0, 1024 + c)
            names.append((nm, path, mn, mx, cid))
    cass = r.all('CAS*')
    # ordre des distributions : celui de MCsL ; chaque CAS* est rattaché à sa distribution par KEY*
    # (dans un .dir, l'ordre des blocs CAS* peut différer de celui des distributions)
    if names and all(r.child(n[4], 'CAS*') for n in names):
        cass = [r.child(n[4], 'CAS*') for n in names]
    for i, c in enumerate(cass):
        d = c.data
        ids = struct.unpack('>%di' % (len(d) // 4), d)
        nm = names[i] if i < len(names) else ('', '', 1, len(ids), 1024)
        mems = []
        for j, cid in enumerate(ids):
            mems.append(Member(r, r.chunks[cid], nm[2] + j) if cid > 0 else None)
        out.append((nm, mems))
    return out


import os
EXT = os.environ.get('LOOP_EXT', 'ext') + '/'


def open_movie(name):
    import os as _os
    if '.' not in name:
        for ext in ('.dcr', '.cct'):
            if _os.path.exists(EXT + name + ext):
                from afterburner import Afterburner
                return Afterburner(open(EXT + name + ext, 'rb').read(), name=name)
        for ext in ('.dxr', '.dir', '.cxt', '.cst'):
            if _os.path.exists(EXT + name + ext):
                return RIFX(open(EXT + name + ext, 'rb').read(), name=name)
    if name in ('lance_s', 'lance_start'):
        d = open(EXT + 'lance_s.exe', 'rb').read()
        return RIFX(d, base=0x2bb63e, name='lance_s')
    fn = name if '.' in name else name + '.dxr'
    return RIFX(open(EXT + fn, 'rb').read(), name=name)


MOVIES = ['lance_s', 'init_g_s', 'interf_S', 'r_cell_S', 'fig_dans', 'aut_s', 'bhgd', 'gen1x8', 'jungle',
          'micromx', 'scinetiq']
