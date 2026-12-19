#!/usr/bin/env python3
import os
import random
import tempfile
import unittest
from unittest import mock

import load_measure as lm

COST = '[load] cost total_ms={} before_ms=100.0 screen_ms=1.0 after_ms=0.0 disk_mb={} frames=10\n'
AFTER = '[load] after seconds=5.00 slowest_frame_ms={} frames_over_33ms=2 pipeline_waits=0 pipeline_wait_ms=0.0\n'


def log(total, disk=50.0, slowest=40.0, loads=9, after=True):
    return 'ruido\n' + ''.join('1.5 t1 ' + COST.format(total, disk) + (AFTER.format(slowest) if after else '')
                               for _ in range(loads))


def rows(a, b, save=('x', 'x'), **kw_b):
    out = []
    for version, totals, sav, kw in (('A', a, save[0], {}), ('B', b, save[1], kw_b)):
        for boot, total in enumerate(totals, 1):
            out += [dict(version=version, mode='warm', boot=boot, save_sha256=sav, **load)
                    for load in lm.boot_rows(log(total, **kw))]
    return out


BASE = [5000, 5060, 4950, 5020, 4990]


class Verdict(unittest.TestCase):
    def judge(self, a, b, **kw):
        return lm.compare(rows(a, b, **kw), ['A', 'B'], 'warm')

    def test_same(self):
        self.assertEqual(self.judge(BASE, [5010, 4970, 5050, 5000, 4960])['verdict'], 'no se distingue')

    def test_worse_and_better(self):
        slow = [t + 500 for t in BASE]
        self.assertEqual(self.judge(BASE, slow)['verdict'], 'peor')
        self.assertEqual(self.judge(slow, BASE)['verdict'], 'mejor')

    def test_same_version_rarely_differs(self):
        rng = random.Random(7)
        wrong = 0
        for _ in range(60):
            a, b = ([rng.gauss(5000, 80) for _ in range(5)] for _ in range(2))
            wrong += lm.verdict(*lm.difference(a, b)[1:]) != 'no se distingue'
        self.assertLessEqual(wrong, 7)

    def test_warnings(self):
        self.assertEqual(self.judge(BASE, BASE)['warnings'], [])
        self.assertIn('MB', self.judge(BASE, BASE, disk=80.0)['warnings'][0])
        self.assertIn('5 s', self.judge(BASE, BASE, slowest=90.0)['warnings'][0])

    def test_other_save(self):
        with self.assertRaises(ValueError):
            self.judge(BASE, BASE, save=('x', 'y'))

    def test_summary_names_the_discards(self):
        text = lm.summary(rows(BASE, BASE), ['A', 'B'], [('GPU', 'g')], ['warm-A-2: motivo'])
        self.assertIn('no se distingue', text)
        self.assertIn('warm-A-2: motivo', text)


class Discards(unittest.TestCase):
    def test_failed_load(self):
        with self.assertRaisesRegex(lm.Discard, '8 cargas de 9'):
            lm.boot_rows(log(5000, loads=8))
        with self.assertRaisesRegex(lm.Discard, '5 s'):
            lm.boot_rows(log(5000, after=False))

    def test_slow_load_stays(self):
        self.assertEqual(len(lm.boot_rows(log(90000))), 9)

    def test_machine(self):
        lm.check_machine([], 0.02)
        with self.assertRaisesRegex(lm.Discard, 'otro juego'):
            lm.check_machine(['42'], 0)
        with self.assertRaisesRegex(lm.Discard, 'CPU'):
            lm.check_machine([], 0.5)

    def test_repeats_once(self):
        calls, notes = [], []

        def boot(args, exe, mode, run_dir):
            calls.append(run_dir)
            raise lm.Discard('motivo')
        real, lm.boot = lm.boot, boot
        try:
            self.assertIsNone(lm.boot_twice(None, None, 'warm', 'd', notes))
        finally:
            lm.boot = real
        self.assertEqual(calls, ['d', 'd-repetido'])
        self.assertEqual(len(notes), 2)


class Machine(unittest.TestCase):
    def governor(self, *values):
        with tempfile.TemporaryDirectory() as d:
            for i, value in enumerate(values):
                with open(os.path.join(d, 'policy{}'.format(i)), 'w') as f:
                    f.write(value + '\n')
            with mock.patch.object(lm, 'GOVERNORS', os.path.join(d, 'policy*')):
                lm.check_governor()

    def test_governor(self):
        self.governor('performance', 'performance')
        with self.assertRaisesRegex(SystemExit, 'powersave'):
            self.governor('performance', 'powersave')
        with self.assertRaisesRegex(SystemExit, 'desconocido'):
            self.governor()

    def test_governor_stops_the_measure(self):
        with mock.patch.object(lm, 'GOVERNORS', '/no/existe'), self.assertRaises(SystemExit):
            lm.boot_twice(None, None, 'warm', 'd', [])

    def test_conditions_cover_only_the_load(self):
        load = lm.parse_loads('20.0 t1 ' + COST.format(5000, 50.0))[0]
        marks = [(10.0, 100.0, 7.0, 0), (14.8, 110.0, 8.0, 1), (15.3, 120.0, 8.0, 1), (19.9, 150.0, 9.0, 3),
                 (20.4, 160.0, 10.5, 3), (25.0, 900.0, 99.0, 4)]
        samples = [[1, 0, 0, 1, 1, 1], [1000, 0, 0, 50, 4000, 60], [2000, 0, 0, 60, 5000, 70], [9, 0, 0, 9, 9, 9]]
        self.assertEqual(lm.conditions(load, marks, samples), {
            'game_disk_mb': 50.0, 'other_disk_mb': 2.5, 'gpu_mhz': 1500, 'gpu_temp_c': 55, 'cpu_mhz': 4500, 'cpu_temp_c': 65})

    def test_conditions_without_samples_or_with_late_writes(self):
        load = {'end_s': 2.0, 'total_ms': 1000}
        out = lm.conditions(load, [(1.0, 0.0, 5.0, 0), (2.0, 0.0, 3.0, 0)], [])
        self.assertEqual((out['other_disk_mb'], out['gpu_mhz']), (0.0, -1))


class Facts(unittest.TestCase):
    def test_run_facts(self):
        with tempfile.TemporaryDirectory() as d:
            exe = os.path.join(d, 'savagewind')
            with open(exe, 'wb') as f:
                f.write(b'x')
            with open(os.path.join(d, 'log.txt'), 'w') as f:
                f.write('[savagewind] v9 abc\n[vk] GPU: Tarjeta\n')
            with mock.patch.object(lm, 'driver', return_value=None):
                facts = dict(lm.run_facts({'A': (exe, d)}, [('frame_rate', '0')], 'sha'))
        self.assertEqual(facts['A'], 'v9 abc (`savagewind` 2d711642b726)')
        self.assertEqual(facts['GPU y driver'], '[vk] GPU: Tarjeta')
        self.assertEqual(facts['Ajustes'], '`tools/load_measure.ini`, `frame_rate = 0`')
        self.assertEqual(facts['Partida'], '`sha`')


if __name__ == '__main__':
    unittest.main()
