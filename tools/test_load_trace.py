#!/usr/bin/env python3
import os
import unittest

import load_measure as lm
import load_trace as lt


class Trace(unittest.TestCase):
    def test_warmup_is_another_place(self):
        for place in lm.CIRCUIT:
            self.assertNotEqual(lt.warmup_place(place), place)
            self.assertIn(lt.warmup_place(place), lm.CIRCUIT)

    def test_written_capture(self):
        self.assertIsNone(lt.written_capture('ruido\n[prof] capturing\n'))
        log = '1.5 t1 [prof] wrote profile/swprof-1.swprof: 10 events, 3 threads, 2.00 s\n'
        self.assertEqual(lt.written_capture(log), os.path.join(lm.ROOT, 'profile', 'swprof-1.swprof'))


if __name__ == '__main__':
    unittest.main()
