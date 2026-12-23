"""Décompression des films Shockwave « Afterburner » (.dcr / .cct, signature FGDM)
vers un objet compatible avec rifx.RIFX (blocs indexés par leur numéro de ressource)."""
import struct
import zlib

from rifx import RIFX, Chunk, ENC


class _Reader:
    def __init__(self, b, p=0):
        self.b, self.p = b, p

    def varint(self):
        v = 0
        while True:
            c = self.b[self.p]; self.p += 1
            v = (v << 7) | (c & 0x7f)
            if not c & 0x80:
                return v

    def u8(self):
        v = self.b[self.p]; self.p += 1
        return v

    def raw(self, n):
        v = self.b[self.p:self.p + n]; self.p += n
        return v


class ABChunk(Chunk):
    def __init__(self, f, idx, fourcc, data):
        self.f, self.idx, self.fourcc, self._data = f, idx, fourcc, data
        self.length, self.offset = len(data), 0

    @property
    def data(self):
        return self._data


class Afterburner(RIFX):
    def __init__(self, raw, name=''):
        self.name, self.raw = name, raw
        sig = raw[:4]
        self.le = sig == b'XFIR'
        self.E = '<' if self.le else '>'
        self.codec = self.fcc(raw[8:12])
        assert self.codec == 'FGDM', self.codec
        r = _Reader(raw, 12)

        def tag():
            return self.fcc(r.raw(4))
        assert tag() == 'Fver'
        ln = r.varint(); end = r.p + ln
        self.fver = r.varint()
        if self.fver >= 0x401:
            self.imap_version = r.varint(); self.dir_version = r.varint()
        if self.fver >= 0x501:
            n = r.u8(); self.version_string = r.raw(n).decode('latin1')
        r.p = end
        try:
            if int(self.version_string.split('.')[0]) >= 11:
                ENC[0] = 'utf-8'
        except (AttributeError, ValueError):
            pass
        assert tag() == 'Fcdr'
        ln = r.varint()
        fcdr = zlib.decompress(r.raw(ln))
        fr = _Reader(fcdr)
        nc = struct.unpack(self.E + 'H', fr.raw(2))[0]
        guids = [fr.raw(16) for _ in range(nc)]
        names = fcdr[fr.p:].split(b'\0')[:nc]
        self.compressions = [(g.hex(), n.decode('latin1')) for g, n in zip(guids, names)]
        assert tag() == 'ABMP'
        ln = r.varint(); end = r.p + ln
        r.varint(); r.varint()  # type, taille décompressée
        abmp = zlib.decompress(raw[r.p:end]); r.p = end
        ar = _Reader(abmp)
        ar.varint(); ar.varint()
        count = ar.varint()
        entries = []
        for _ in range(count):
            rid = ar.varint(); off = ar.varint(); cs = ar.varint(); us = ar.varint(); ct = ar.varint()
            t = self.fcc(ar.raw(4))
            if off >= 0x80000000:
                off -= 1 << 32
            entries.append((rid, off, cs, us, ct, t))
        self.entries = entries
        assert tag() == 'FGEI'
        r.varint()
        ils_start = r.p
        byid = {e[0]: e for e in entries}
        datas = {}
        # ILS (ressource 2) : flux zlib contenant les petites ressources, (varint id, données)…
        e2 = byid[2]
        ils = zlib.decompress(raw[ils_start + e2[1]:ils_start + e2[1] + e2[2]])
        ir = _Reader(ils)
        while ir.p < len(ils):
            rid = ir.varint()
            datas[rid] = ir.raw(byid[rid][3])
        for rid, off, cs, us, ct, t in entries:
            if rid in datas or rid == 2:
                continue
            if off < 0:
                continue
            blob = raw[ils_start + off:ils_start + off + cs]
            cname = self.compressions[ct][1] if ct < len(self.compressions) else ''
            if 'zlib' in cname.lower() or (cs != us and blob[:1] == b'\x78'):
                try:
                    blob = zlib.decompress(blob)
                except zlib.error:
                    pass
            datas[rid] = blob
        n = max(byid) + 1
        self.chunks = [None] * n
        for rid, off, cs, us, ct, t in entries:
            self.chunks[rid] = ABChunk(self, rid, t, datas.get(rid, b''))
        self.chunks = [c if c is not None else ABChunk(self, i, 'free', b'') for i, c in enumerate(self.chunks)]
        self._key()
