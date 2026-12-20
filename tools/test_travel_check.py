#!/usr/bin/env python3
import os
import struct
import tempfile
import unittest
import zlib
from unittest import mock

import travel_check as tc

SIZE = tc.GRID_W * 2, tc.GRID_H * 2
IDLE = {'loading_screen': False, 'event': False, 'game_menu': False, 'overlay_menu': False}
LINK = {y * tc.GRID_W + x for y in range(18, 28) for x in range(30, 34)}


def picture(change=()):
    width, height = SIZE
    return width, height, [bytearray(b''.join(
        bytes((200, 30, 30, 255) if y // 2 * tc.GRID_W + x // 2 in change else (x, y * 2, 90, 255)) for x in range(width)))
        for y in range(height)]


def filtered(rows):
    def paeth(a, b, c):
        return min((abs(b - c), 0, a), (abs(a - c), 1, b), (abs(a + b - 2 * c), 2, c))[2]
    out, up = b'', bytes(len(rows[0]))
    for y, row in enumerate(rows):
        kind = y % 5
        left, corner = bytes(4) + bytes(row[:-4]), bytes(4) + bytes(up[:-4])
        guess = {0: lambda a, b, c: 0, 1: lambda a, b, c: a, 2: lambda a, b, c: b, 3: lambda a, b, c: (a + b) // 2, 4: paeth}[kind]
        out += bytes([kind]) + bytes((x - guess(a, b, c)) & 255 for x, a, b, c in zip(row, left, up, corner))
        up = row
    return out


class Image(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, 'p.png')
        self.comparison = os.path.join(folder.name, 'c.png')
        width, _, rows = picture()
        tc.write_png(self.path, width, rows)
        self.reference = {'pngs': [self.path], 'cells': tc.spread([tc.grid(picture()), tc.grid(picture({5, 6, 7, 8, 9, 10, 11, 12}))])}

    def check(self, *pictures):
        tc.check_image('Rito', self.reference, mock.Mock(side_effect=pictures), self.comparison, seconds=0 if len(pictures) == 1 else 60)

    def test_png_filters(self):
        width, height, rows = picture({700})
        with open(self.path, 'rb') as f:
            plain = f.read()
        at = plain.index(b'IDAT') - 4
        body = zlib.compress(filtered(rows))
        with open(self.path, 'wb') as f:
            f.write(plain[:at] + struct.pack('>I', len(body)) + b'IDAT' + body + b'\0\0\0\0' + plain[-12:])
        self.assertEqual(tc.read_png(self.path), (width, height, rows))

    def test_same_picture_and_unstable_cells(self):
        self.check(picture())
        self.check(picture(range(5, 13)))

    def test_missing_link(self):
        with self.assertRaisesRegex(tc.ImageDiffers, 'imagen por revisar en Rito: fallan 40 celdas'):
            self.check(picture(LINK))
        width, _, rows = tc.read_png(self.comparison)
        self.assertEqual(width, SIZE[0] * 3)
        self.assertEqual(rows[40][(SIZE[0] * 2 + 62) * 4], 255)

    def test_a_later_picture_passes(self):
        self.check(picture(LINK), picture())


class State(unittest.TestCase):
    def check(self, x=0.0, **state):
        return tc.check_state(dict(IDLE, **state), {'x': x, 'y': 1.0, 'z': 2.0}, 'Rito', [0.0, 1.0, 2.0])

    def test_state(self):
        self.assertEqual(self.check(), [0.0, 1.0, 2.0])
        for key in IDLE:
            with self.assertRaisesRegex(tc.Broken, 'el estado en Rito'):
                self.check(**{key: True})
        with self.assertRaisesRegex(tc.Broken, '9.0 m del destino'):
            self.check(x=9.0)

    def test_waits_for_the_arrival(self):
        pos = {'x': 0.0, 'y': 1.0, 'z': 2.0}
        game = mock.Mock(cmd=mock.Mock(side_effect=[dict(IDLE, loading_screen=True), pos, IDLE, pos]))
        self.assertEqual(tc.wait_state(game, 'Rito', [0.0, 1.0, 2.0]), [0.0, 1.0, 2.0])
        game.cmd = mock.Mock(side_effect=[dict(IDLE, event=True), pos])
        with self.assertRaisesRegex(tc.Broken, 'un evento sigue abierto'):
            tc.wait_state(game, 'Rito', seconds=-1)


class Save(unittest.TestCase):
    def test_changed(self):
        self.assertEqual(tc.changed({1: [b'a'], 2: [b'b']}, {1: [b'a'], 2: [b'c'], 3: [b'd']}, {2: 'WM_Time'}), {'WM_Time', '0x3'})

    def test_check_save(self):
        tc.check_save('Rito', {'WM_Time'}, ['WM_Time'], {'WM_Time', 'Otro'})
        with self.assertRaisesRegex(tc.Broken, 'cambia IsGet_Espada'):
            tc.check_save('Rito', {'WM_Time', 'IsGet_Espada'}, ['WM_Time'], {'WM_Time'})
        with self.assertRaisesRegex(tc.Broken, 'no cambia WM_Time'):
            tc.check_save('Rito', set(), ['WM_Time'], {'WM_Time'})

    def test_check_save_ignores_a_family(self):
        allowed = {'WM_Time', 'Animal_Rabbit_*'}
        tc.check_save('Rito', {'WM_Time', 'Animal_Rabbit_1'}, ['WM_Time'], allowed)
        tc.check_save('Rito', {'WM_Time'}, ['WM_Time', 'Animal_Rabbit_1'], allowed)
        with self.assertRaisesRegex(tc.Broken, 'cambia Animal_Fox_1$'):
            tc.check_save('Rito', {'WM_Time', 'Animal_Rabbit_1', 'Animal_Fox_1'}, ['WM_Time'], allowed)

    def test_no_save(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(tc, 'SAVE_SECONDS', 0.1):
            with self.assertRaisesRegex(tc.Broken, 'no guarda'):
                tc.ask_save(mock.Mock(), d, 'Rito')

    def test_finds_the_new_save(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'save_0', '2', 'game_data.sav')

            def save(_):
                os.makedirs(os.path.dirname(path))
                with open(path, 'wb'):
                    pass
            self.assertEqual(tc.ask_save(mock.Mock(cmd=save), d, 'Rito'), path)


class Stick(unittest.TestCase):
    def test_stick(self):
        wanted = [[0, 3.5], [0, -3.5]]
        tc.check_stick('Rito', [[0.1, 3.3]] + wanted[1:], wanted)
        with self.assertRaisesRegex(tc.Broken, 'hacia atrás, Link se mueve 0.0 m'):
            tc.check_stick('Rito', wanted[:1] + [[0, 0]], wanted)
        with self.assertRaisesRegex(tc.Broken, 'hacia delante'):
            tc.check_stick('Rito', [[3.5, 0]] + wanted[1:], wanted)


class Reference(unittest.TestCase):
    def test_moving_sky_does_not_count(self):
        cells = tc.spread([tc.grid(picture())])
        hidden = tc.hide_sky('Continuar', cells)
        self.assertEqual((len(hidden), sum(map(tc.counts, hidden))), (64 * 36, 64 * 18))
        self.assertEqual(tc.hide_sky('Rito', cells), cells)

    def test_merge(self):
        def visit(place, changed, move):
            return {'place': place, 'pos': [1, 2, 3], 'pngs': ['p'], 'grids': [tc.grid(picture())], 'changed': set(changed),
                    'stick': [[move, 0]] * 2}
        out = tc.merge([[visit('Rito', 'ab', 3), visit('Rito', 'a', 5)], [visit('Rito', 'a', 3), visit('Rito', 'ac', 5)]])
        self.assertEqual(out['always'], [['a'], ['a']])
        self.assertEqual(out['places']['Rito']['stick'], [[4, 0]] * 2)


if __name__ == '__main__':
    unittest.main()
