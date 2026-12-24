#!/usr/bin/env python3
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Tests for timelapse_prune with a stand-in printer: what counts as old, that
nothing is deleted while printing or paused, that a print starting midway
stops the run, and that a dry run deletes nothing.
Run: python3 -m unittest discover -s tests -v
'''
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import timelapse_prune as tp

DAY = 86400.0
NOW = 1798000000.0      # [s] a fixed "now"


class FakePrinter:
    '''
    Stand-in for Moonraker: a file list, a state sequence, a delete log.

    Args:
        ages   (list): [day] age of each file
        states (list): states returned by successive state() calls; the last repeats
    '''

    def __init__(self, ages, states=('standby',)):
        self.list    = [{'path': f'f{i}.mp4', 'modified': NOW - a * DAY, 'size': 10e6}
                        for i, a in enumerate(ages)]
        self.states  = list(states)
        self.deleted = []

    def state(self):
        return self.states.pop(0) if len(self.states) > 1 else self.states[0]

    def files(self, root):
        return list(self.list)

    def delete(self, root, path):
        self.deleted.append(path)


class TestPrune(unittest.TestCase):

    def setUp(self):
        self.lines = []
        self.log   = lambda level, text: self.lines.append((level, text))

    def test_select_old_oldest_first(self):
        files = FakePrinter([5, 30, 22, 21.5, 1]).list
        old   = tp.select_old(files, NOW, 21)
        self.assertEqual([f['path'] for f in old], ['f1.mp4', 'f2.mp4', 'f3.mp4'])

    def test_deletes_only_old(self):
        p = FakePrinter([5, 30, 22, 1])
        n, mb, kept, why = tp.prune(p, 'timelapse', 21, self.log, now=NOW)
        self.assertEqual(p.deleted, ['f1.mp4', 'f2.mp4'])
        self.assertEqual((n, round(mb), kept, why), (2, 20, 2, ''))

    def test_days_zero_deletes_all(self):
        p = FakePrinter([5, 30, 0.01])
        tp.prune(p, 'timelapse', 0, self.log, now=NOW)
        self.assertEqual(sorted(p.deleted), ['f0.mp4', 'f1.mp4', 'f2.mp4'])

    def test_skips_while_printing_or_paused(self):
        for s in ('printing', 'paused'):
            p = FakePrinter([30, 40], states=(s,))
            n, mb, kept, why = tp.prune(p, 'timelapse', 21, self.log, now=NOW)
            self.assertEqual((p.deleted, n, why), ([], 0, s))
            self.assertIn(f'skipped: printer is {s}', self.lines[-1][1])

    def test_stops_when_a_print_starts(self):
        p = FakePrinter([30, 40, 50], states=('standby', 'standby', 'printing'))
        n, mb, kept, why = tp.prune(p, 'timelapse', 21, self.log, now=NOW)
        self.assertEqual(p.deleted, ['f2.mp4'])
        self.assertEqual((n, why), (1, 'printing'))

    def test_dry_run_deletes_nothing(self):
        p = FakePrinter([30, 40, 1])
        n, mb, kept, why = tp.prune(p, 'timelapse', 21, self.log, dry=True, now=NOW)
        self.assertEqual((p.deleted, n, kept), ([], 2, 1))
        self.assertTrue(all('would delete' in t for _, t in self.lines))


if __name__ == '__main__':
    unittest.main()
