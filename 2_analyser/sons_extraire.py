#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sons_extraire.py — Enregistre les sons de la distribution (MP3 tels quels, ou WAV).

    python3 -I sons_extraire.py dossier_extrait dossier_sons

Produit dossier_sons/son6.mp3, ... (nom du membre, sinon d1_m012.mp3) et affiche, pour
chaque son, sa durée approximative et s'il doit tourner en boucle.

----------------------------------------------------------------------------------
LES QUATRE CAS RENCONTRÉS
----------------------------------------------------------------------------------
1. Morceau « ediM » : le son compressé par Shockwave, en général un MP3 brut.
   On l'enregistre tel quel. (Le morceau « snd » qui l'accompagne n'est qu'un en-tête.)
2. Morceau « snd » seul : une ressource son Macintosh (« snd resource ») :
      format (1 ou 2), quelques « commandes », puis un en-tête d'échantillons :
      position, nombre d'échantillons (ou de voies), fréquence (nombre à virgule fixe 16.16),
      bornes de boucle, codage (0 = standard 8 bits, 0xFF = étendu, 0xFE = compressé),
      puis les échantillons.
   Parfois ces échantillons sont en fait un MP3 (on cherche alors l'octet de synchro
   0xFF 0xFB / 0xFF 0xF3) ; sinon on écrit un WAV.
3. Morceaux « sndH » + « sndS » (Director 8.5 et suivants, son non compressé) :
      sndH est l'en-tête : fréquence (entier sur 4 octets, octet 44), bits par
      échantillon (octet 68), nombre de voies (octet 76) ; sndS contient les
      échantillons, en 16 bits gros-boutistes (il faut inverser les octets pour un WAV).
   Vérifié sur « Orion » (fichier .dir Windows, 29 sons en 44,1 kHz stéréo) : mêmes sons
   que ceux du portage, qui avait été validé à l'oreille contre l'original.
4. Fichiers .SWA à côté du .dcr (« Shockwave Audio », son en flux) : ce ne sont pas des
   membres internes ; un .swa est un MP3 précédé d'un en-tête : on retrouve le début du
   MP3 de la même façon (voir la fonction debut_mp3 ; utilisable seule :
   python3 -I sons_extraire.py --swa fichier.swa sortie.mp3).

La boucle : dans les infos de la fiche CASt, l'entier à l'octet 12 contient des drapeaux ;
le bit 0x10 veut dire « ne pas boucler » (convention vérifiée dans ScummVM).
"""
import sys, os, struct, wave
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from commun import distributions, table_keyx, fiche, lire, be


def debut_mp3(d):
    """Position de la 1re trame MP3 (octets de synchro 0xFF 0xFx), ou d'une balise ID3."""
    cands = [d.find(m) for m in (b'ID3', b'\xff\xfb', b'\xff\xf3', b'\xff\xfa', b'\xff\xf2', b'\xff\xe3')]
    cands = [c for c in cands if c >= 0]
    return min(cands) if cands else -1


def duree_mp3(d):
    """Durée approximative : on compte les trames MP3 (chaque trame dure 1152 ou 576 échantillons)."""
    debits = {1: [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320],      # MPEG-1 couche 3
              2: [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160]}       # MPEG-2 / 2.5
    freqs = {3: [44100, 48000, 32000], 2: [22050, 24000, 16000], 0: [11025, 12000, 8000]}
    p, t = debut_mp3(d), 0.0
    if p >= 0 and d[p:p + 3] == b'ID3':
        p += 10 + ((d[p + 6] << 21) | (d[p + 7] << 14) | (d[p + 8] << 7) | d[p + 9])
    while 0 <= p < len(d) - 4:
        h = be('I', d, p)[0]
        if h >> 21 != 0x7ff:
            p = d.find(b'\xff', p + 1)
            continue
        v = (h >> 19) & 3; br = (h >> 12) & 15; fr = (h >> 10) & 3; pad = (h >> 9) & 1
        if v == 1 or br in (0, 15) or fr == 3:
            p += 1; continue
        kbps = debits[1 if v == 3 else 2][br]
        f = freqs[v][fr]
        ech = 1152 if v == 3 else 576
        p += (144 if v == 3 else 72) * kbps * 1000 // f + pad
        t += ech / f
    return t


def snd_vers_wav(d, chemin):
    """Ressource son Mac -> WAV. Retourne la durée, ou None si le format est inconnu."""
    fmt = be('H', d, 0)[0]
    if fmt == 1:
        nb_types = be('H', d, 2)[0]
        p = 4 + 6 * nb_types
    else:
        p = 4
    nb_cmd = be('H', d, p)[0]
    p += 2 + 8 * nb_cmd                       # chaque commande fait 8 octets
    _, n, fixe, _, _ = be('IIIII', d, p)
    codage = d[p + 20]
    freq = fixe / 65536.0
    if codage == 0:                           # standard : 8 bits non signés, mono
        voies, bits, ech = 1, 8, d[p + 22:p + 22 + n]
    elif codage == 0xFF:                      # étendu
        voies = n
        nb_trames = be('I', d, p + 22)[0]
        bits = be('H', d, p + 48)[0]
        ech = d[p + 64:p + 64 + nb_trames * voies * bits // 8]
        if bits == 16:                        # le Mac range les 16 bits « gros-boutistes »
            ech = bytes(b for i in range(0, len(ech) - 1, 2) for b in (ech[i + 1], ech[i]))
    else:
        return None
    w = wave.open(chemin, 'wb')
    w.setnchannels(voies); w.setsampwidth(bits // 8); w.setframerate(int(round(freq)))
    w.writeframes(ech)
    w.close()
    return len(ech) / (voies * bits / 8) / freq


def main():
    if len(sys.argv) >= 4 and sys.argv[1] == '--swa':
        d = open(sys.argv[2], 'rb').read()
        p = debut_mp3(d)
        open(sys.argv[3], 'wb').write(d[p:])
        print('MP3 à partir de l\'octet', p, ':', round(duree_mp3(d[p:]), 2), 's')
        return
    if len(sys.argv) < 3:
        print(__doc__); sys.exit(1)
    X, S = sys.argv[1], sys.argv[2]
    os.makedirs(S, exist_ok=True)
    proprio = table_keyx(X)
    for dist in distributions(X):
        nd = dist.num
        for m, cast in dist.membres():
            mo = proprio.get(cast, {})
            if not ('ediM' in mo or 'snd ' in mo or 'sndS' in mo):
                continue
            t, nom, spec, infos = fiche(X, cast)
            if t != 6:
                continue                      # un ediM peut aussi contenir le JPEG d'une image
            boucle = ''
            if len(infos) >= 16:
                boucle = 'une fois' if be('I', infos, 12)[0] & 0x10 else 'EN BOUCLE'
            propre = ''.join(c if c.isalnum() or c in ' -_' else '_' for c in nom)
            base = os.path.join(S, propre if propre else 'd%d_m%03d' % (nd, m))
            if 'sndH' in mo and 'sndS' in mo:
                h = lire(X, mo['sndH'], 'sndH')
                s = lire(X, mo['sndS'], 'sndS')
                if h and s and len(h) >= 80:
                    freq, bits, voies = be('I', h, 44)[0], be('I', h, 68)[0], be('I', h, 76)[0]
                    if bits == 16 and voies in (1, 2) and freq:
                        pcm = bytearray(s[:len(s) // 2 * 2])
                        pcm[0::2], pcm[1::2] = s[1:len(pcm):2], s[0:len(pcm):2]   # gros -> petit-boutiste
                        w = wave.open(base + '.wav', 'wb')
                        w.setnchannels(voies); w.setsampwidth(2); w.setframerate(freq)
                        w.writeframes(bytes(pcm)); w.close()
                        print('d%d m%03d %-16s WAV %6.2f s  %s' % (nd, m, nom, len(pcm) / (2 * voies * freq), boucle))
                        continue
            d = lire(X, mo['ediM'], 'ediM') if 'ediM' in mo else lire(X, mo['snd '], 'snd')
            if d is None:
                print('d%d m%03d %-16s données absentes du fichier (son externe ou en flux ?)' % (nd, m, nom))
                continue
            p = debut_mp3(d)
            if p >= 0 and ('ediM' in mo or p < 200):
                open(base + '.mp3', 'wb').write(d[p:])
                print('d%d m%03d %-16s MP3 %6.2f s  %s' % (nd, m, nom, duree_mp3(d[p:]), boucle))
            else:
                try:
                    du = snd_vers_wav(d, base + '.wav')
                except struct.error:
                    du = None
                if du is None:
                    open(base + '.bin', 'wb').write(d)
                    print('d%d m%03d %-16s format inconnu, octets bruts enregistrés' % (nd, m, nom))
                else:
                    print('d%d m%03d %-16s WAV %6.2f s  %s' % (nd, m, nom, du, boucle))


if __name__ == '__main__':
    main()
