import struct, zlib, io, wave


def packbits(d, n_expected=None):
    out = bytearray()
    p = 0
    while p < len(d):
        c = d[p]; p += 1
        if c < 0x80:
            out += d[p:p + c + 1]; p += c + 1
        else:
            out += bytes([d[p]]) * (257 - c); p += 1
        if n_expected and len(out) >= n_expected:
            break
    return bytes(out)


def bitmap_info(spec):
    pitch = struct.unpack('>H', spec[0:2])[0] & 0x7fff
    t, l, b, r = struct.unpack('>hhhh', spec[2:10])
    regY, regX = struct.unpack('>hh', spec[18:22])
    bpp = spec[23] if len(spec) > 23 else 1
    return dict(pitch=pitch, w=r - l, h=b - t, regX=regX - l, regY=regY - t, bpp=bpp)


def png(w, h, rgba):
    def chunk(t, d):
        c = struct.pack('>I', len(d)) + t + d
        return c + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    raw = b''.join(b'\x00' + rgba[y * w * 4:(y + 1) * w * 4] for y in range(h))
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)) + \
        chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b'')


def packbits_encode(data):
    """compression PackBits (celle de Director) : n<128 -> n+1 octets littéraux ; n>128 -> 257-n répétitions"""
    out = bytearray()
    i, n = 0, len(data)
    while i < n:
        j = i
        while j < n and j - i < 128 and data[j] == data[i]:
            j += 1
        if j - i >= 3:
            out += bytes([257 - (j - i), data[i]]); i = j; continue
        j = i
        while j < n and j - i < 128 and not (j + 2 < n and data[j] == data[j + 1] == data[j + 2]):
            j += 1
        out += bytes([j - i - 1]) + data[i:j]; i = j
    return bytes(out)


def pixdata(w, h, rgba):
    """Pixels d'une image pour le moteur : palette des couleurs RVBA distinctes + indices compressés
    (PackBits), le tout en base64. Le moteur les décode lui-même : aucune image n'est lue dans un canevas."""
    import base64
    cols, idx = {}, bytearray()
    px = [bytes(rgba[i:i + 4]) for i in range(0, w * h * 4, 4)]
    # une photo peut avoir plus de 65 536 couleurs : on arrondit alors les composantes (en gardant
    # 7, puis 6 bits...) jusqu'à tenir dans les indices sur 2 octets ; l'écart reste invisible
    bits = 8
    while len(set(px)) > 65536 and bits > 4:
        bits -= 1
        m = (0xFF << (8 - bits)) & 0xFF
        px = [bytes((c[0] & m, c[1] & m, c[2] & m, c[3])) for c in px]
    for c in px:
        if c not in cols:
            cols[c] = len(cols)
    bpi = 1 if len(cols) <= 256 else 2
    for c in px:
        k = cols[c]
        idx += bytes([k]) if bpi == 1 else bytes([k >> 8, k & 255])
    pal = b''.join(cols)
    return dict(bpi=bpi, pal=base64.b64encode(pal).decode(), idx=base64.b64encode(packbits_encode(bytes(idx))).decode())


def decode_bitd32(bitd, alfa, info):
    w, h = info['w'], info['h']
    pitch = info['pitch']
    raw = packbits(bitd)
    if len(raw) < h * pitch:
        raw = raw + bytes(h * pitch - len(raw))
    rgba = bytearray(w * h * 4)
    a = None
    ap = w
    if alfa:
        a = packbits(alfa)
        # lignes du masque alpha alignées sur un nombre pair d'octets (voyel_son : largeur 63)
        if len(a) >= h * (w + (w & 1)):
            ap = w + (w & 1)
        # masque entièrement nul : l'image n'utilise pas sa couche alpha (anneau de voyel_son, visible
        # dans l'enregistrement)
        if not any(a[y * ap + x] for y in range(h) for x in range(w) if y * ap + x < len(a)):
            a = None
    for y in range(h):
        row = raw[y * pitch:(y + 1) * pitch]
        # 4 plans A R G B de 'pitch/4' octets
        pw = pitch // 4
        A, R, G, B = row[0:pw], row[pw:2 * pw], row[2 * pw:3 * pw], row[3 * pw:4 * pw]
        for x in range(w):
            o = (y * w + x) * 4
            rgba[o] = R[x]; rgba[o + 1] = G[x]; rgba[o + 2] = B[x]
            rgba[o + 3] = a[y * ap + x] if a and len(a) >= w * h else 255
    return bytes(rgba), len(raw)


def snd_to_wav(sndH, sndS):
    h = sndH
    nframes = struct.unpack('>I', h[36:40])[0]
    rate = struct.unpack('>I', h[44:48])[0]
    bits = struct.unpack('>I', h[68:72])[0]
    ch = struct.unpack('>I', h[76:80])[0]
    data = sndS
    if bits == 16:
        # big-endian -> little-endian
        a = bytearray(data)
        a[0::2], a[1::2] = data[1::2], data[0::2]
        data = bytes(a)
    bio = io.BytesIO()
    w = wave.open(bio, 'wb')
    w.setnchannels(ch); w.setsampwidth(bits // 8); w.setframerate(rate)
    w.writeframes(data)
    w.close()
    return bio.getvalue(), dict(rate=rate, bits=bits, ch=ch, frames=nframes, dur=nframes / rate)


def decode_edim(edim, alfa, info):
    """Image importée en JPEG (bloc ediM, Director 10+), avec son masque alpha ALFA (PackBits,
    lignes de largeur paire)."""
    import io
    from PIL import Image
    w, h = info['w'], info['h']
    im = Image.open(io.BytesIO(edim)).convert('RGBA')
    if im.size != (w, h):
        print('  ediM', im.size, '-> acteur', (w, h), ': mis à la taille de l\'acteur')
        im = im.resize((w, h), Image.LANCZOS)
    if alfa:
        a = packbits(alfa)
        ap = w + (w & 1) if len(a) >= h * (w + (w & 1)) else w
        if len(a) >= ap * h and any(a):
            rows = b''.join(a[y * ap:y * ap + w] for y in range(h))
            im.putalpha(Image.frombytes('L', (w, h), rows))
    return im.tobytes(), w * h * 4
