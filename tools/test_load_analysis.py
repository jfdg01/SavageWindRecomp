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
