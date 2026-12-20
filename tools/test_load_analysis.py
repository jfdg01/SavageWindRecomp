#!/usr/bin/env python3
import os
import tempfile
import unittest

import load_analysis as la
import swprof
from test_swprof import TPM, build

GAME = 0x1000
LIBC = 0x9000
SITES = {1: 'load phase', 2: 'file read', 3: 'yaz0', 4: 'kernel wait', 5: '(gpu idle)', 6: 'pass'}


def guest(number, priority=44):
    return 'hilo-{}'.format(number), number, priority


def trace(folder, yaz0_end=20, threads=(guest(1), guest(2), guest(3))):
    ms = lambda v: int(v * TPM)
    recs = [(0, ms(t), v, 0, 1, swprof.COUNTER) for t, v in ((0, 1), (10, 2), (30, 3))]
    recs += [(0, ms(10), ms(yaz0_end), 0, 3, swprof.ZONE), (0, ms(yaz0_end), ms(yaz0_end + 5), 0, 2, swprof.ZONE),
             (1, ms(0), ms(40), 0, 4, swprof.ZONE),
             (0, ms(10), ms(20), 0, 6, swprof.GPU), (0, ms(20), ms(30), 0, 5, swprof.GPU)]
    for t in range(40):
        for th, pc in ((0, GAME), (1, GAME), (2, LIBC)):
            recs += [(th, ms(t), 100 + th, 0, 0, swprof.SAMPLE | (1 << 8)), (th, pc, 0, 0, 0, swprof.STACK)]
    os.makedirs(folder)
    with open(os.path.join(folder, la.CAPTURE), 'wb') as f:
        f.write(build(SITES, threads, recs,
                      [(GAME, 0x1000, 0, swprof.MOD_GAME, 'game'), (LIBC, 0x1000, 0, swprof.MOD_OTHER, 'libc')]))
    return folder


class Analysis(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.res = la.analyse(trace(os.path.join(self.dir.name, 'a')))

    def screen(self, res=None):
        return next(p for p in (res or self.res)['phases'] if p['name'] == 'pantalla de carga')

    def test_phases(self):
        self.assertEqual([(p['name'], round(p['ms'])) for p in self.res['phases']],
                         [('antes de la pantalla', 10), ('pantalla de carga', 20), ('después', 10)])

    def test_threads_by_role_with_work_and_wait(self):
        threads = self.screen()['threads']
        self.assertEqual(threads[('descomprime Yaz0', 'hilo-1')],
                         {('trabajo', 'yaz0'): 10, ('espera', 'disco'): 5, ('trabajo', la.NO_ZONE): 5})
        self.assertEqual(threads[(la.NO_ROLE, 'hilo-2')], {('espera', la.UNKNOWN): 20})
        self.assertEqual(threads[(la.NO_ROLE, 'hilo-3')], {('espera', la.SYSTEM): 20})

    def test_parallel_and_gpu(self):
        p = self.screen()
        self.assertEqual(p['parallel'], [5, 15, 0, 0, 0])
        self.assertEqual(p['gpu_busy'], 10)
        self.assertEqual(p['gpu_busy_cpu_idle'], 0)

    def test_chain_follows_the_wakes_back(self):
        sites = {**SITES, 7: 'present pace', 8: 'kernel wait (handles)'}
        ms = lambda v: int(v * TPM)
        zone = lambda th, a, b, site: (th, ms(a), ms(b), 0, site, swprof.ZONE)
        wake = lambda th, t, number: (th, ms(t), 0, number, 0, swprof.WAKE)
        recs = [(0, ms(t), v, 0, 1, swprof.COUNTER) for t, v in ((0, 1), (10, 2), (30, 3))]
        recs += [zone(0, 0, 8, 7), zone(0, 12, 25, 4), wake(1, 24, 1), wake(2, 24.5, 1),
                 zone(1, 5, 20, 8), wake(2, 20, 2), zone(1, 21, 22, 2), zone(0, 38, 39, 4)]
        for t in range(40):
            for th in (0, 1):
                recs += [(th, ms(t), 100 + th, 0, 0, swprof.SAMPLE | (1 << 8)), (th, GAME, 0, 0, 0, swprof.STACK)]
        folder = os.path.join(self.dir.name, 'c')
        os.makedirs(folder)
        with open(os.path.join(folder, la.CAPTURE), 'wb') as f:
            f.write(build(sites, [guest(1), guest(2), 'vsync'], recs,
                          [(GAME, 0x1000, 0, swprof.MOD_GAME, 'game')]))
        res = la.analyse(folder)
        screen = self.screen(res)
        c = next(c for c in screen['chains'] if c['from'][1] == 'hilo-1')
        self.assertEqual([(who[1], wait, round(v)) for who, wait, v in c['last']],
                         [('hilo-1', None, 5), ('hilo-2', None, 4), ('hilo-2', 'lo despierta vsync', 10)])
        self.assertEqual(round(c['totals'][('lee disco', 'hilo-2'), 'espera', 'disco']), 1)
        self.assertEqual(screen['threads'][('presenta', 'hilo-1')][('espera', 'lo despierta hilo-2')], 13)
        self.assertEqual(res['phases'][2]['threads'][('presenta', 'hilo-1')][('espera', la.TIMEOUT)], 1)
        self.assertIn('el final: hilo-1 5.00 ← hilo-2 4.00 ← hilo-2 lo despierta vsync 10.00', la.report(res))

    def test_critical_path_goes_from_the_ask_to_control_through_the_marks(self):
        sites = {**SITES, 7: 'present pace', 8: 'kernel wait (handles)', 9: 'event Demo005_1', 10: 'fade in'}
        ms = lambda v: int(v * TPM)
        zone = lambda th, a, b, site: (th, ms(a), ms(b), 0, site, swprof.ZONE)
        wake = lambda th, t, number: (th, ms(t), 0, number, 0, swprof.WAKE)
        count = lambda t, site, v: (0, ms(t), v, 0, site, swprof.COUNTER)
        recs = [count(t, 1, v) for t, v in ((0, 1), (10, 2), (30, 3))]
        recs += [count(1, 9, 0), count(2, 9, 1), count(12, 9, 0), count(22, 10, 1), count(24, 10, 0)]
        recs += [zone(0, 0, 8, 7), zone(0, 12, 25, 4), wake(1, 24, 1), zone(1, 5, 20, 8), wake(2, 20, 2),
                 zone(1, 21, 22, 2)]
        for t in range(40):
            for th in (0, 1):
                recs += [(th, ms(t), 100 + th, 0, 0, swprof.SAMPLE | (1 << 8)), (th, GAME, 0, 0, 0, swprof.STACK)]
        folder = os.path.join(self.dir.name, 'k')
        os.makedirs(folder)
        with open(os.path.join(folder, la.CAPTURE), 'wb') as f:
            f.write(build(sites, [guest(1), guest(2), 'vsync'], recs, [(GAME, 0x1000, 0, swprof.MOD_GAME, 'game')]))
        res = la.analyse(folder)
        c = res['critical']
        self.assertEqual((c['from'], round(c['ms']), round(c['idle_ms'])), (('presenta', 'hilo-1'), 30, 1))
        self.assertEqual([round(v) for v in la.split(c['totals'])], [12, 17])
        self.assertEqual([(s['name'], round(s['at']), round(s['ms']), [round(v) for v in la.split(s['totals'])],
                           round(s['others'])) for s in c['spans']],
                         [('event Demo005_1', 0, 1, [1, 0], 1), ('event Demo005_1', 2, 10, [3, 7], 3),
                          ('fade in', 22, 2, [2, 0], 2)])
        self.assertIn('event Demo005_1 · 2–12 (10) · camino: trabajo 3, espera 7', la.report(res))

    def test_runtime_waits_have_a_cause(self):
        sites = {1: 'load phase', 2: 'queue idle', 3: 'recorder idle', 4: 'present idle', 5: 'nvnSyncWait',
                 6: 'queue wait'}
        ms = lambda v: int(v * TPM)
        zone = lambda th, a, b, site: (th, ms(a), ms(b), 0, site, swprof.ZONE)
        recs = [(0, ms(t), v, 0, 1, swprof.COUNTER) for t, v in ((0, 1), (10, 2), (30, 3))]
        recs += [zone(0, 0, 40, 2), zone(1, 0, 40, 3), zone(2, 0, 40, 4), zone(3, 0, 40, 5), zone(3, 5, 25, 6)]
        for t in range(40):
            for th in range(4):
                recs += [(th, ms(t), 100 + th, 0, 0, swprof.SAMPLE | (1 << 8)), (th, LIBC, 0, 0, 0, swprof.STACK)]
        folder = os.path.join(self.dir.name, 'w')
        os.makedirs(folder)
        with open(os.path.join(folder, la.CAPTURE), 'wb') as f:
            f.write(build(sites, ['nvn-queue', 'vk-record', 'present', guest(1)], recs,
                          [(LIBC, 0x1000, 0, swprof.MOD_OTHER, 'libc')]))
        threads = {name: counts for (_, name), counts in self.screen(la.analyse(folder))['threads'].items()}
        for name in ('nvn-queue', 'vk-record', 'present'):
            self.assertEqual(threads[name], {('espera', 'sin trabajo'): 20})
        self.assertEqual(threads['hilo-1'], {('espera', 'cola de comandos'): 15, ('espera', 'GPU'): 5})

    def test_a_wait_still_open_at_the_end_is_not_a_timeout(self):
        sites = {**SITES, 7: 'audio wait', 8: 'kernel wait (handles)'}
        ms = lambda v: int(v * TPM)
        zone = lambda th, a, b, site: (th, ms(a), ms(b), 0, site, swprof.ZONE)
        recs = [(0, ms(t), v, 0, 1, swprof.COUNTER) for t, v in ((0, 1), (10, 2), (30, 3))]
        recs += [zone(0, 5, 15, 4), zone(0, 20, 40, 8), zone(0, 20, 40, 4),
                 zone(1, 0, 40, 7), (1, ms(3), 0, 1, 0, swprof.WAKE)]
        for t in range(40):
            for th in (0, 1, 2):
                recs += [(th, ms(t), 100 + th, 0, 0, swprof.SAMPLE | (1 << 8)), (th, GAME, 0, 0, 0, swprof.STACK)]
        folder = os.path.join(self.dir.name, 'open')
        os.makedirs(folder)
        with open(os.path.join(folder, la.CAPTURE), 'wb') as f:
            f.write(build(sites, [guest(1), 'audren'], recs, [(GAME, 0x1000, 0, swprof.MOD_GAME, 'game')], tail=0))
        res = la.analyse(folder)
        threads = self.screen(res)['threads']
        self.assertEqual(threads[(la.NO_ROLE, 'hilo-1')],
                         {('espera', la.TIMEOUT): 5, ('trabajo', la.NO_ZONE): 5, ('espera', 'sigue esperando'): 10})
        self.assertEqual(threads[('audren', 'audren')], {('espera', 'audio'): 20})
        self.assertEqual(res['lost_samples'], 40)
        self.assertIn('40 muestras', la.report(res))

    def test_report_names_no_game_data(self):
        text = la.report(self.res)
        self.assertIn('descomprime Yaz0 [hilo-1]', text)
        self.assertNotIn('0x1000', text)

    def other(self, **kwargs):
        return la.analyse(trace(os.path.join(self.dir.name, 'b'), **kwargs))

    def test_a_thread_keeps_its_own_wakes_when_the_game_reuses_its_handle(self):
        ms = lambda v: int(v * TPM)
        recs = [(0, ms(0), ms(10), 0, 4, swprof.ZONE), (1, ms(20), ms(30), 0, 4, swprof.ZONE),
                (2, ms(10), 0, 1, 0, swprof.WAKE), (2, ms(30), 0, 2, 0, swprof.WAKE)]
        for t in range(40):
            for th in (0, 1):
                recs += [(th, ms(t), 100 + th, 0x126, 0, swprof.SAMPLE | (1 << 8)), (th, GAME, 0, 0, 0, swprof.STACK)]
        folder = os.path.join(self.dir.name, 'h')
        os.makedirs(folder)
        with open(os.path.join(folder, la.CAPTURE), 'wb') as f:
            f.write(build(SITES, [guest(1), guest(2), 'vsync'], recs,
                          [(GAME, 0x1000, 0, swprof.MOD_GAME, 'game')]))
        threads = la.analyse(folder)['phases'][0]['threads']
        for name in ('hilo-1', 'hilo-2'):
            self.assertEqual(threads[(la.NO_ROLE, name)][('espera', 'lo despierta vsync')], 10)

    def test_compare_names_the_thread_of_the_biggest_change(self):
        text = la.compare(self.res, self.other(yaz0_end=28))
        self.assertIn('pantalla de carga · descomprime Yaz0 [hilo-1] · trabajo yaz0: 10 → 18 (+8)', text)
        self.assertNotIn('solo en', text)
        self.assertNotIn('Aviso', text)

    def test_compare_shows_the_two_roles_of_a_thread(self):
        text = la.compare(self.res, self.other(yaz0_end=12))
        self.assertIn('pantalla de carga · descomprime Yaz0 → lee disco [hilo-1] · trabajo yaz0: 10 → 2 (-8)', text)

    def test_compare_marks_a_thread_in_only_one_trace(self):
        text = la.compare(self.res, self.other(threads=(guest(1), guest(2), guest(4))))
        self.assertIn('sin papel [hilo-3] · solo en A: trabajo 0, espera 40', text)
        self.assertIn('sin papel [hilo-4] · solo en B: trabajo 0, espera 40', text)
        self.assertEqual(text.count('hilo-3'), 1)

    def test_compare_warns_of_a_thread_with_another_priority(self):
        text = la.compare(self.res, self.other(threads=(guest(1), guest(2, 48), guest(3))))
        self.assertEqual([line for line in text.splitlines() if line.startswith('Aviso')],
                         ['Aviso: hilo-2 tiene prioridad 44 en A y 48 en B. El orden de creación puede haber cambiado, '
                          'y el número puede ser de otro hilo.'])


if __name__ == '__main__':
    unittest.main()
