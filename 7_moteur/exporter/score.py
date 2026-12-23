import struct


def vwsc_entries(d):
    tot, u1, u2, cnt, cnt1, esz = struct.unpack('>iiiiii', d[:24])
    offs = struct.unpack('>%di' % (cnt + 1), d[24:24 + 4 * (cnt + 1)])
    base = 24 + 4 * (cnt + 1)
    return [d[base + offs[i]:base + offs[i + 1]] for i in range(cnt)]


def frames(e0):
    tot, f1, nf, ver, srs, nch, disp = struct.unpack('>iiiHHHH', e0[:20])
    buf = bytearray(nch * srs)
    p = f1
    out = []
    for f in range(nf):
        flen = struct.unpack('>H', e0[p:p + 2])[0]
        q = p + 2
        end = p + flen
        while q < end:
            sz, off = struct.unpack('>HH', e0[q:q + 4])
            q += 4
            buf[off:off + sz] = e0[q:q + sz]
            q += sz
        out.append(bytes(buf))
        p = end
    return dict(nframes=nf, version=ver, srs=srs, nch=nch, disp=disp), out
