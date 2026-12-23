#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_outils.py — Tests automatiques des décodeurs, sur des données fabriquées.

    python3 -I tests/test_outils.py

Pourquoi des données fabriquées ? Les vraies œuvres ne peuvent pas être publiées avec les
outils (elles appartiennent à leurs auteurs). Chaque test construit donc, octet par octet,
un petit morceau au format de Director, le fait lire par l'outil et vérifie le résultat.
Ces tests ne prouvent pas que le format est bien compris (c'est le rôle de la comparaison
avec le vrai lecteur, étape 3) : ils garantissent qu'une modification du code ne casse pas
ce qui marchait. Lancez-les avant chaque envoi sur GitHub.

Pour tester sur de vrais films, voir tests/verifier_corpus.py.
"""
import os, sys, struct, unittest

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ICI, '..', '2_analyser'))

from images_extraire import packbits, decoder, texte_dessine, PALETTE_MAC16   # noqa: E402
from lingo_decompiler import decompiler_handler, E                              # noqa: E402
import partition                                                                 # noqa: E402
from commun import LecteurPaige                                                  # noqa: E402
sys.path.insert(0, os.path.join(ICI, '..', '7_moteur', 'exporter'))
from lingo import Script, Handler, Instr, OP1, OPN                               # noqa: E402
from decomp import HandlerDecomp, LingoPrinter, JSPrinter                        # noqa: E402


def spec_image(w, h, bpp, pitch):
    """Fabrique le « spec » d'un membre image : pitch, rectangle, alignement, profondeur."""
    return (struct.pack('>Hhhhh', pitch, 0, 0, h, w) + bytes(8)
            + struct.pack('>hh', h // 2, w // 2) + bytes([0, bpp]) + struct.pack('>hh', 0, -1))


class Images(unittest.TestCase):

    def test_packbits(self):
        # 0x02 = copier 3 octets ; 0xFE = répéter 3 fois l'octet suivant
        self.assertEqual(packbits(bytes([2, 1, 2, 3, 0xFE, 9]), 6), bytes([1, 2, 3, 9, 9, 9]))

    def test_8_bits_palette_mac(self):
        im, (w, h, bpp, rx, ry) = decoder(spec_image(2, 1, 8, 2), bytes([0, 255]))
        self.assertEqual((w, h, bpp, rx, ry), (2, 1, 8, 1, 0))
        self.assertEqual(im.getpixel((0, 0)), (255, 255, 255))     # index 0 : blanc
        self.assertEqual(im.getpixel((1, 0)), (0, 0, 0))           # index 255 : noir

    def test_16_bits_par_plans(self):
        # 2 pixels : rouge pur (0x7C00) et bleu pur (0x001F), octets forts puis faibles
        im, _ = decoder(spec_image(2, 1, 16, 4), bytes([0x7C, 0x00, 0x00, 0x1F]))
        self.assertEqual(im.getpixel((0, 0)), (255, 0, 0))
        self.assertEqual(im.getpixel((1, 0)), (0, 0, 255))

    def test_32_bits_par_plans(self):
        # 1 pixel : A, R, G, B rangés en plans
        im, _ = decoder(spec_image(1, 1, 32, 4), bytes([128, 10, 20, 30]))
        self.assertEqual(im.getpixel((0, 0)), (10, 20, 30, 128))

    def test_4_et_2_bits(self):
        im, _ = decoder(spec_image(3, 1, 4, 2), bytes([0x0F, 0x30]), PALETTE_MAC16)
        self.assertEqual([im.getpixel((x, 0)) for x in range(3)],
                         [PALETTE_MAC16[0], PALETTE_MAC16[15], PALETTE_MAC16[3]])
        gris = [(0, 0, 0), (1, 1, 1), (2, 2, 2), (3, 3, 3)]
        im, _ = decoder(spec_image(4, 1, 2, 2), bytes([0b00011011, 0]), gris)
        self.assertEqual([im.getpixel((x, 0)) for x in range(4)], gris)

    def test_1_bit(self):
        im, _ = decoder(spec_image(8, 1, 1, 2), bytes([0b10000001, 0]))
        self.assertEqual([im.getpixel((x, 0)) for x in range(8)], [0, 255, 255, 255, 255, 255, 255, 0])

    def test_texte_enrichi_dessine(self):
        # 4 × 2 : ligne 1 = 1 transparent, 2 pleins, 1 lissé (opacité 5/15) ;
        # ligne 2 = couleur rouge, puis 4 pleins
        rte2 = struct.pack('>HHH', 4, 2, 4) + bytes([
            0x00, 1, 0x0F, 2, 0x05, 0x00, 0x00,
            0x1F, 255, 0, 0, 0x0F, 4, 0x00, 0x00])
        im = texte_dessine(rte2)
        self.assertEqual(im.size, (4, 2))
        self.assertEqual(im.getpixel((0, 0))[3], 0)
        self.assertEqual(im.getpixel((1, 0)), (0, 0, 0, 255))
        self.assertEqual(im.getpixel((3, 0)), (0, 0, 0, 85))
        self.assertEqual(im.getpixel((2, 1)), (255, 0, 0, 255))


class TextesPaige(unittest.TestCase):

    def test_nombres_et_repetitions(self):
        # 12, 3, « encore 3 », puis « encore 3 » × 4 (octet C1 suivi du nombre de fois)
        L = LecteurPaige(b'\x01C\x013\x81\xc1\x04\x02-A\x01FFFF')
        self.assertEqual([L.nombre() for _ in range(8)], [12, 3, 3, 3, 3, 3, 3, -10])
        self.assertEqual(L.nombre(), 0xFFFF)

    def test_bloc_d_octets(self):
        L = LecteurPaige(b'\x0005,\x04Abcd\x017')
        self.assertEqual(L.octets(), b'\x04Abcd')
        self.assertEqual(L.nombre(), 7)


def assembler(prog):
    """Mini-assembleur Lingo : une liste d'instructions (opcode, argument) et d'étiquettes
    (chaînes). Les sauts visent une étiquette. Renvoie [(position, opcode, argument)]."""
    def taille(op, a):
        return 1 if a is None else (3 if op in (0x53, 0x54, 0x55) else 2)
    pos, etiquettes, tmp = 0, {}, []
    for it in prog:
        if isinstance(it, str):
            etiquettes[it] = pos
            continue
        tmp.append((pos,) + it)
        pos += taille(*it)
    code = []
    for p, op, a in tmp:
        if isinstance(a, str):          # jmp / jmpIfZ : en avant ; endRepeat : en arrière
            a = p - etiquettes[a] if op == 0x54 else etiquettes[a] - p
        code.append((p, op, a))
    return code


class Lingo(unittest.TestCase):
    GET_LOCAL, SET_LOCAL, PUSH_INT, LT, GT, ADD, JMP_IF_Z, END_REPEAT, RET = \
        0x4c, 0x52, 0x41, 0x0c, 0x10, 0x05, 0x55, 0x54, 0x01

    def decompiler(self, prog):
        sc = {'proprietes': [], 'globales': [], 'litteraux': [E('"bonjour"')],
              'handlers': [], 'noms': ['x', 'y', 'exitFrame'], 'mult': 1}
        h = {'nom': 'exitFrame', 'args': [], 'locs': ['x', 'y'], 'globales': [], 'code': assembler(prog)}
        return decompiler_handler(sc, h)

    def test_if_et_repeat_while(self):
        o = self
        lignes = self.decompiler([
            (o.GET_LOCAL, 0), (o.PUSH_INT, 3), (o.GT, None), (o.JMP_IF_Z, 'fin_si'),
            (o.PUSH_INT, 1), (o.SET_LOCAL, 1),
            'fin_si',
            'boucle', (o.GET_LOCAL, 1), (o.PUSH_INT, 10), (o.LT, None), (o.JMP_IF_Z, 'sortie'),
            (o.GET_LOCAL, 1), (o.PUSH_INT, 1), (o.ADD, None), (o.SET_LOCAL, 1),
            (o.END_REPEAT, 'boucle'),
            'sortie', (o.RET, None)])
        self.assertEqual(lignes, [
            'on exitFrame',
            '  if x > 3 then', '    y = 1', '  end if',
            '  repeat while y < 10', '    y = y + 1', '  end repeat',
            'end'])


class TraductionJS(unittest.TestCase):
    """La traduction du moteur (7_moteur/exporter/decomp.py), sur du code fabriqué."""
    GET_LOCAL, SET_LOCAL, PUSH_INT, EQ, NT_EQ, JMP, JMP_IF_Z, PEEK, POP, RET = \
        0x4c, 0x52, 0x41, 0x0f, 0x0e, 0x53, 0x55, 0x64, 0x65, 0x01

    def script(self, prog, locaux):
        code = assembler(prog)
        fin = [p for p, _, _ in code[1:]] + [code[-1][0] + 1]
        h = Handler()
        h.name, h.args, h.locals, h.globals = 'exitFrame', [], locaux, []
        h.code = [Instr(p, op, OP1.get(op) or OPN.get(op), a, f - p) for (p, op, a), f in zip(code, fin)]
        sc = Script.__new__(Script)
        sc.names, sc.literals, sc.handlers, sc.props, sc.globals = ['exitFrame'], [], [h], [], []
        return sc, h

    def test_case_a_plusieurs_valeurs_et_otherwise(self):
        o = self
        sc, h = self.script([
            (o.GET_LOCAL, 0),
            (o.PEEK, 0), (o.PUSH_INT, 1), (o.NT_EQ, None), (o.JMP_IF_Z, 'corps'),
            (o.PEEK, 0), (o.PUSH_INT, 2), (o.EQ, None), (o.JMP_IF_Z, 'autre'),
            'corps', (o.PUSH_INT, 1), (o.SET_LOCAL, 1), (o.JMP, 'fin'),
            'autre', (o.PUSH_INT, 2), (o.SET_LOCAL, 1),
            'fin', (o.POP, 1), (o.RET, None)], ['x', 'y'])
        arbre = HandlerDecomp(sc, h).run()
        self.assertEqual(LingoPrinter(sc).stmts(arbre, 1), [
            '  case x of', '    1, 2:', '      y = 1', '    otherwise:', '      y = 2', '  end case'])
        js = '\n'.join(JSPrinter(sc, h).stmts(arbre, 1))
        self.assertIn('L.eqb(_c', js)
        self.assertIn('} else {', js)

    def test_index_multiplies_par_8(self):
        # films anciens : les index des variables locales sont des décalages de 8 octets
        o = self
        sc, h = self.script([(o.PUSH_INT, 5), (o.SET_LOCAL, 8), (o.RET, None)], ['x', 'y'])
        self.assertFalse(sc.coherent_mult(1))
        self.assertTrue(sc.coherent_mult(8))
        sc.apply_mult(8)
        self.assertEqual(LingoPrinter(sc).stmts(HandlerDecomp(sc, h).run(), 1), ['  y = 5'])


def partition_fabriquee(T, sprite):
    """Une partition d'une seule image : script d'image 1:5, et un sprite en piste 1.
    T = taille d'une fiche (48 en Director 7 et +, 24 en Director 5/6)."""
    nb_fiches = 8
    piste1 = 6 * T
    image = struct.pack('>HHHH', 4, 0, 1, 5) + struct.pack('>HH', len(sprite), piste1) + sprite
    image = struct.pack('>H', 2 + len(image)) + image
    entete = struct.pack('>IIIHHHH', 0, 20, 0 if T < 48 else 1, 13, T, nb_fiches, nb_fiches)
    entree1 = entete + image
    table = struct.pack('>IiIIII', 0, -3, 12, 1, 0, 0) + struct.pack('>II', 0, len(entree1))
    return table + entree1


class Partition(unittest.TestCase):

    def sprite(self, T):
        s = bytes([0x10, 36, 255, 0]) + struct.pack('>HHI', 1, 7, 0) + struct.pack('>hhhh', 10, 20, 30, 40)
        return s + bytes(T - len(s))

    def test_director_7(self):
        lignes, images, resume = partition.decoder(partition_fabriquee(48, self.sprite(48)))
        self.assertEqual(len(images), 1)
        self.assertEqual(lignes, ['1 S=1:5 | 1:1:7 fond transparent@20,10 40x30 fg255 bg0'])

    def test_director_6(self):
        lignes, images, resume = partition.decoder(partition_fabriquee(24, self.sprite(24)))
        self.assertIn('Director 5/6', resume)
        self.assertEqual(lignes, ['1 S=1:5 | 1:1:7 fond transparent@20,10 40x30 fg255 bg0'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
