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


def trace(folder, yaz0_end=20):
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
        f.write(build(SITES, ['guest-1', 'guest-2', 'guest-3'], recs,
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
        self.assertEqual(threads[('descomprime Yaz0', 'guest-1')],
                         {('trabajo', 'yaz0'): 10, ('espera', 'disco'): 5, ('trabajo', la.NO_ZONE): 5})
        self.assertEqual(threads[(la.NO_ROLE, 'guest-2')], {('espera', la.UNKNOWN): 20})
        self.assertEqual(threads[(la.NO_ROLE, 'guest-3')], {('espera', la.SYSTEM): 20})

    def test_parallel_and_gpu(self):
        p = self.screen()
        self.assertEqual(p['parallel'], [5, 15, 0, 0, 0])
        self.assertEqual(p['gpu_busy'], 10)
        self.assertEqual(p['gpu_busy_cpu_idle'], 0)

    def test_chain_follows_the_wakes_back(self):
        sites = {**SITES, 7: 'present pace', 8: 'kernel wait (handles)'}
        ms = lambda v: int(v * TPM)
        zone = lambda th, a, b, site: (th, ms(a), ms(b), 0, site, swprof.ZONE)
        wake = lambda th, t, handle: (th, ms(t), 0, handle, 0, swprof.WAKE)
        recs = [(0, ms(t), v, 0, 1, swprof.COUNTER) for t, v in ((0, 1), (10, 2), (30, 3))]
        recs += [zone(0, 0, 8, 7), zone(0, 12, 25, 4), wake(1, 24, 1), wake(2, 24.5, 1),
                 zone(1, 5, 20, 8), wake(2, 20, 2), zone(1, 21, 22, 2), zone(0, 38, 39, 4)]
        for t in range(40):
            for th in (0, 1):
                recs += [(th, ms(t), 100 + th, 0, 0, swprof.SAMPLE | (1 << 8)), (th, GAME, 0, 0, 0, swprof.STACK)]
        folder = os.path.join(self.dir.name, 'c')
        os.makedirs(folder)
        with open(os.path.join(folder, la.CAPTURE), 'wb') as f:
            f.write(build(sites, ['guest-1', 'guest-2', 'vsync'], recs,
                          [(GAME, 0x1000, 0, swprof.MOD_GAME, 'game')]))
        res = la.analyse(folder)
        screen = self.screen(res)
        c = next(c for c in screen['chains'] if c['from'][1] == 'guest-1')
        self.assertEqual([(who[1], wait, round(v)) for who, wait, v in c['last']],
                         [('guest-1', None, 5), ('guest-2', None, 4), ('guest-2', 'lo despierta vsync', 10)])
        self.assertEqual(round(c['totals'][('lee disco', 'guest-2'), 'espera', 'disco']), 1)
        self.assertEqual(screen['threads'][('presenta', 'guest-1')][('espera', 'lo despierta guest-2')], 13)
        self.assertEqual(res['phases'][2]['threads'][('presenta', 'guest-1')][('espera', la.TIMEOUT)], 1)
        self.assertIn('el final: guest-1 5.00 ← guest-2 4.00 ← guest-2 lo despierta vsync 10.00', la.report(res))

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
            f.write(build(sites, ['nvn-queue', 'vk-record', 'present', 'guest-1'], recs,
                          [(LIBC, 0x1000, 0, swprof.MOD_OTHER, 'libc')]))
        threads = {name: counts for (_, name), counts in self.screen(la.analyse(folder))['threads'].items()}
        for name in ('nvn-queue', 'vk-record', 'present'):
            self.assertEqual(threads[name], {('espera', 'sin trabajo'): 20})
        self.assertEqual(threads['guest-1'], {('espera', 'cola de comandos'): 15, ('espera', 'GPU'): 5})

    def test_report_names_no_game_data(self):
        text = la.report(self.res)
        self.assertIn('descomprime Yaz0 [guest-1]', text)
        self.assertNotIn('0x1000', text)

    def test_compare_names_the_biggest_change(self):
        other = la.analyse(trace(os.path.join(self.dir.name, 'b'), yaz0_end=28))
        top = la.changes(self.res, other)[0]
        self.assertEqual(top[:4], ('pantalla de carga', 'descomprime Yaz0', 'trabajo', 'yaz0'))
        self.assertEqual(top[4:], (10, 18))


if __name__ == '__main__':
    unittest.main()
