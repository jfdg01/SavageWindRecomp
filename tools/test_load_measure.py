#!/usr/bin/env python3
import contextlib
import io
import os
import random
import tempfile
import unittest
from unittest import mock

import load_measure as lm

COST = '[load] cost total_ms={} before_ms=100.0 screen_ms=1.0 after_ms=0.0 disk_mb={} frames=10\n'
AFTER = '[load] after seconds={seconds} slowest_frame_ms={} frames_over_33ms=2 pipeline_waits=0 pipeline_wait_ms=0.0\n'


def log(total, disk=50.0, slowest=40.0, loads=9, after=True, seconds='2.00'):
    return 'ruido\n' + ''.join('1.5 t1 ' + COST.format(total, disk) + (AFTER.format(slowest, seconds=seconds) if after else '')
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
        self.assertIn('los 2 s', self.judge(BASE, BASE, slowest=90.0)['warnings'][0])

    def test_other_window(self):
        with self.assertRaisesRegex(ValueError, 'A 2 s, B 5 s'):
            self.judge(BASE, BASE, seconds='5.01')
        self.assertEqual(self.judge(BASE, BASE, seconds='2.31')['verdict'], 'no se distingue')

    def test_more_looks_widen_the_interval(self):
        a, b = BASE, [t + 60 for t in BASE]
        _, low, high = lm.difference(a, b)
        _, low4, high4 = lm.difference(a, b, lm.alpha(5))
        self.assertLess(low4, low)
        self.assertGreater(high4, high)
        self.assertEqual(lm.alpha(5), 0.0125)

    def test_other_save(self):
        with self.assertRaises(ValueError):
            self.judge(BASE, BASE, save=('x', 'y'))

    def test_summary_names_the_discards(self):
        text = lm.summary(rows(BASE, BASE), ['A', 'B'], [('GPU', 'g')], ['warm-A-2: motivo'])
        self.assertIn('no se distingue', text)
        self.assertIn('warm-A-2: motivo', text)


class Discards(unittest.TestCase):
    def test_failed_load(self):
        with self.assertRaisesRegex(lm.Broken, '8 cargas de 9'):
            lm.boot_rows(log(5000, loads=8))
        with self.assertRaisesRegex(lm.Broken, 'después de Continuar'):
            lm.boot_rows(log(5000, after=False))

    def test_slow_load_stays(self):
        self.assertEqual(len(lm.boot_rows(log(90000))), 9)

    def test_machine(self):
        lm.check_machine([], 0.02)
        with self.assertRaisesRegex(lm.Discard, 'otro juego'):
            lm.check_machine(['42'], 0)
        with self.assertRaisesRegex(lm.Discard, 'CPU'):
            lm.check_machine([], 0.5)

    def boots(self, error):
        calls, notes = [], []

        def boot(args, exe, mode, run_dir, visit, full):
            calls.append(run_dir)
            raise error
        with mock.patch.object(lm, 'boot', boot):
            try:
                self.assertIsNone(lm.boot_twice(None, None, 'warm', 'd', notes))
            finally:
                self.calls = calls
        return notes

    def test_repeats_once(self):
        self.assertEqual(len(self.boots(lm.Discard('motivo'))), 2)
        self.assertEqual(self.calls, ['d', 'd-repetido'])

    def test_broken_is_not_repeated(self):
        with self.assertRaises(lm.Broken):
            self.boots(lm.Broken('motivo'))
        self.assertEqual(self.calls, ['d'])


class Travel(unittest.TestCase):
    def run_with(self, broken, *versions, error=lm.Broken, totals=None, checked=(), boots='2', mode='warm'):
        def boot(args, exe, mode, run_dir, visit, full):
            self.boots.append(os.path.basename(run_dir))
            if self.boots[-1] == broken:
                raise error('la imagen en Rito')
            return lm.boot_rows(log((totals or {}).get(exe, 5000) + len(self.boots)))
        self.boots, self.marked = [], []
        with tempfile.TemporaryDirectory() as d, mock.patch.multiple(
                lm, boot=boot, executable=lambda p: p, prepare_save=lambda: 'sha', read_reference=lambda f: {},
                save_names=dict, run_facts=lambda *a: [], checked=lambda exe: exe in checked,
                mark_checked=lambda exe, run_dir: self.marked.append(exe)):
            with contextlib.redirect_stdout(io.StringIO()):
                lm.main([*versions, '--boots', boots, '--mode', mode, '--out', os.path.join(d, 'o')])

    def test_checked_version_skips_its_trial(self):
        self.run_with(None, 'a', 'b', checked={'a'})
        self.assertEqual(self.boots[0], 'cache-B')
        self.assertEqual(self.marked, ['b'])
        self.run_with(None, 'a', checked={'a'})
        self.assertEqual(self.boots, ['cache-A'])

    def test_stops_at_the_first_verdict(self):
        self.run_with(None, 'a', 'b', totals={'b': 6000}, boots='5', mode='both')
        self.assertEqual(self.boots, ['cache-A', 'cache-B', 'warm-A-1', 'warm-B-1', 'warm-B-2', 'warm-A-2',
                                      'cold-A-1', 'cold-B-1', 'cold-B-2', 'cold-A-2'])
        self.run_with(None, 'a', 'b', boots='3')
        self.assertEqual(len(self.boots), 2 + 6)

    def test_verdicts(self):
        with self.assertRaisesRegex(SystemExit, '^B rompe la imagen en Rito'):
            self.run_with('cache-B', 'a', 'b')
        self.assertEqual(self.boots, ['cache-A', 'cache-B'])
        with self.assertRaisesRegex(SystemExit, '^B rompe'):
            self.run_with('warm-B-1', 'a', 'b')
        with self.assertRaisesRegex(SystemExit, '^La referencia está rota'):
            self.run_with('cache-A', 'a', 'b')

    def test_image_asks_for_a_review(self):
        with self.assertRaisesRegex(SystemExit, '^B: la imagen en Rito'):
            self.run_with('cache-B', 'a', 'b', error=lm.ImageDiffers)

    def test_one_version(self):
        self.run_with(None, 'a')
        self.assertEqual(self.boots, ['cache-A'])
        with self.assertRaisesRegex(SystemExit, '^La versión rompe'):
            self.run_with('cache-A', 'a')

    def test_recording_goes_on_after_a_stop(self):
        def boot(args, exe, mode, run_dir, visit, full):
            boots.append(os.path.basename(run_dir))
            if stop == boots[-1]:
                raise SystemExit('Parada.')
            os.makedirs(run_dir)
            png = os.path.join(run_dir, 'p.png')
            open(png, 'w').close()
            visit.update(changed={'a', 'Conejo_1'}, visits=[
                {'place': 'Rito', 'pos': [1, 2, 3], 'grids': [[[0, 0, 0]] * 2304], 'pngs': [png]}])
            return [1]
        with tempfile.TemporaryDirectory() as d:
            exe, data, out = (os.path.join(d, n) for n in ('exe', 'data', 'o'))
            for path in (exe, data):
                open(path, 'w').close()
            with open(data, 'w') as f:
                f.write('Conejo_*\n')
            with mock.patch.multiple(lm, boot=boot, executable=lambda p: p, prepare_save=lambda: 'sha', save_names=dict,
                                     recorder=lambda seen, names: seen, driver=lambda: 'x', REFERENCE=os.path.join(d, 'r'), SAVE_DATA=data):
                command = [exe, '--record', '--boots', '2', '--out', out]
                boots, stop = [], 'referencia-2'
                with self.assertRaisesRegex(SystemExit, 'Parada'):
                    lm.main(command)
                boots, stop = [], None
                with contextlib.redirect_stdout(io.StringIO()) as printed:
                    lm.main(command)
                self.assertRegex(printed.getvalue(), r'Datos de la partida fuera de .*:\na\n$')
                self.assertEqual(boots, ['referencia-2'])
                self.assertEqual(lm.read_reference({})['always'], ['Conejo_1', 'a'])
                with open(exe, 'w') as f:
                    f.write('x')
                with self.assertRaisesRegex(SystemExit, 'otra versión'):
                    lm.main(command)

    def test_the_save_is_checked_once_at_the_end(self):
        reference = {'places': {place: {'pos': [1, 2, 3], 'cells': []} for place, _ in lm.LOADS}, 'always': ['x']}
        with mock.patch.object(lm, 'travel_check') as check, mock.patch.object(lm, 'final_save', return_value={'x'}) as save:
            check.wait_state.side_effect = lambda game, place, target: target
            visit = lm.checker(reference, True, {})
            for i in range(len(lm.LOADS)):
                self.assertEqual(save.call_count, 0)
                visit(None, '', i)
        self.assertEqual([c.args[0] for c in check.check_image.call_args_list], list(lm.CIRCUIT) * 2)
        self.assertEqual([c.args[:3] for c in check.check_save.call_args_list], [('Noya Neha', {'x'}, ['x'])])

    def test_the_clock_stops_again(self):
        game = mock.Mock()
        lm.stop_clock(game)
        self.assertEqual([c.args for c in game.cmd.call_args_list], [('time', 'unfreeze'), ('time', '12'), ('time', 'freeze')])

    def test_reference_of_another_machine(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(lm, 'REFERENCE', d):
            with self.assertRaisesRegex(SystemExit, 'Falta la referencia'):
                lm.read_reference({'GPU y driver': 'x'})
            with open(os.path.join(d, 'reference.json'), 'w') as f:
                f.write('{"facts": {"GPU y driver": "y"}}')
            with self.assertRaisesRegex(SystemExit, 'y → x'):
                lm.read_reference({'GPU y driver': 'x'})
            lm.read_reference({'GPU y driver': 'y'})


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


    def test_checked_versions(self):
        with tempfile.TemporaryDirectory() as d:
            exe, lib, cache, run_dir = (os.path.join(d, n) for n in ('exe', 'swgame.so', 'cache', 'run'))
            os.makedirs(os.path.join(cache, 'vk'))
            os.makedirs(os.path.join(d, 'ref'))
            os.makedirs(run_dir)
            for path, text in ((exe, 'e'), (lib, 'g'), (os.path.join(cache, 'vk', 'p.bin'), 'c'),
                               (os.path.join(d, 'ref', 'reference.json'), '{}'),
                               (os.path.join(run_dir, 'log.txt'), '0.1 t1 [gamelib] {} (game version 1.9.0, 4 sites)\n'.format(lib))):
                with open(path, 'w') as f:
                    f.write(text)
            with mock.patch.multiple(lm, CHECKED=os.path.join(d, 'loads', 'comprobados.json'), CACHE=cache,
                                     REFERENCE=os.path.join(d, 'ref')):
                self.assertFalse(lm.checked(exe))
                lm.mark_checked(exe, run_dir)
                self.assertTrue(lm.checked(exe))
                with open(lib, 'w') as f:
                    f.write('otro')
                self.assertFalse(lm.checked(exe))
                lm.mark_checked(exe, run_dir)
                self.assertTrue(lm.checked(exe))
                os.remove(os.path.join(cache, 'vk', 'p.bin'))
                self.assertFalse(lm.checked(exe))


if __name__ == '__main__':
    unittest.main()
