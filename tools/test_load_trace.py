#!/usr/bin/env python3
import contextlib
import io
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

    def steps(self, place, mode='warm'):
        done = []

        class Game:
            def cmd(self, *words):
                done.append(' '.join(words))
        lt.record(Game(), place, mode, lambda count, seconds, what: done.append('espera {} {}'.format(count, what)),
                  lambda: done.append('vacía la caché'))
        return done

    def test_continue_is_recorded_from_before_its_load(self):
        self.assertEqual(self.steps('Continuar'), ['prof start', 'espera 1 Continuar', 'prof stop'])

    def test_continue_is_only_recorded_warm(self):
        with contextlib.redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit):
            lt.main(['no-existe', '--place', 'Continuar', '--mode', 'cold'])
        self.assertIn('Continuar solo se graba en caliente', err.getvalue())

    def test_travel_is_recorded_after_the_warmup(self):
        self.assertEqual(self.steps("Maag No'rah", 'cold'),
                         ['espera 1 Continuar', "travel Dow Na'eh", "espera 2 Dow Na'eh", 'vacía la caché', 'prof start',
                          "travel Maag No'rah", "espera 3 Maag No'rah", 'prof stop'])


if __name__ == '__main__':
    unittest.main()
