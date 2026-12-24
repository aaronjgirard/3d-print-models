#!/usr/bin/env python3
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Tests for agentlog with a stand-in printer log that grows, stops mid-line and
rotates: every line must reach the archive exactly once, in order, with the
auth token hidden, and old archive files must be deleted.
Run: python3 -m unittest discover -s tests -v
'''
import datetime as dt
import glob
import os
import sys
import tempfile
import unittest
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import agentlog as al

TZ  = ZoneInfo('America/Denver')
NOW = dt.datetime(2026, 12, 24, 0, 10, tzinfo=TZ)
LOG = 'moonraker-obico.log'


class FakeLogs:
    '''
    Stand-in for Moonraker's log root: files that grow and rotate like the
    agent's RotatingFileHandler (.log -> .log.1 -> .log.2).
    '''

    def __init__(self):
        self.files = {LOG: b''}
        self.reads = []

    def write(self, text):
        self.files[LOG] += text.encode()

    def rotate(self):
        if LOG + '.1' in self.files:
            self.files[LOG + '.2'] = self.files[LOG + '.1']
        self.files[LOG + '.1'] = self.files[LOG]
        self.files[LOG]        = b''

    def sizes(self):
        return {k: len(v) for k, v in self.files.items()}

    def read(self, name, start, end):
        self.reads.append((name, start, end))
        return self.files[name][start:end]


def line(i):
    return f'2026-12-24 07:{i // 60:02d}:{i % 60:02d},000      INFO  obico.app - event {i}\n'


class TestAgentlog(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = {'file': LOG, 'archive': self.tmp.name, 'state': os.path.join(self.tmp.name, '.state.json'),
                    'tz': 'America/Denver', 'keep_days': 365, 'redact_keys': ['auth_token', 'api_key']}
        self.arc  = al.Archive(self.cfg)
        self.logs = FakeLogs()

    def tearDown(self):
        self.tmp.cleanup()

    def archived(self):
        out = ''
        for p in sorted(glob.glob(os.path.join(self.tmp.name, '*.log'))):
            with open(p) as f:
                out += f.read()
        return out

    def run_once(self, now=NOW):
        return al.run(self.logs, self.arc, self.cfg, now=now)

    def test_first_run_then_nothing_new(self):
        self.logs.write(''.join(line(i) for i in range(5)))
        n, rotated = self.run_once()
        self.assertEqual((n, rotated), (len(self.logs.files[LOG]), False))
        self.assertEqual(self.run_once(), (0, False))
        self.assertEqual(self.archived(), ''.join(line(i) for i in range(5)))

    def test_growth_reads_only_new_bytes(self):
        self.logs.write(line(0))
        self.run_once()
        self.logs.write(line(1) + line(2))
        self.logs.reads.clear()
        self.run_once()
        start = len(line(0))
        self.assertIn((LOG, start, start + len(line(1) + line(2))), self.logs.reads)
        self.assertEqual(self.archived(), line(0) + line(1) + line(2))

    def test_partial_line_waits_for_its_end(self):
        self.logs.write(line(0) + '2026-12-24 07:05:00,000      INFO  obico.app - half')
        self.run_once()
        self.assertEqual(self.archived(), line(0))
        self.logs.write(' and the rest\n')
        self.run_once()
        self.assertEqual(self.archived(), line(0) + '2026-12-24 07:05:00,000      INFO  obico.app - half and the rest\n')

    def test_rotation_loses_and_repeats_nothing(self):
        want = ''
        for i in range(3):
            self.logs.write(line(i)); want += line(i)
        self.run_once()
        self.logs.write(line(3)); want += line(3)
        self.logs.rotate()
        self.logs.write(line(4)); want += line(4)
        n, rotated = self.run_once()
        self.assertTrue(rotated)
        self.logs.write(line(5)); want += line(5)
        self.run_once()
        self.assertEqual(self.archived(), want)

    def test_rotation_to_a_longer_file(self):
        self.logs.write(line(0))
        self.run_once()
        self.logs.rotate()
        self.logs.write(line(10) + line(11) + line(12))
        n, rotated = self.run_once()
        self.assertTrue(rotated)
        self.assertEqual(self.archived(), line(0) + line(10) + line(11) + line(12))

    def test_token_hidden(self):
        hide = al.redactor(['auth_token', 'api_key'])
        cfg  = "config: {'server': {'url': 'http://192.168.86.87:3334', 'auth_token': '0123456789abcdefABCD'}, 'x': 1}"
        self.assertEqual(hide(cfg), "config: {'server': {'url': 'http://192.168.86.87:3334', 'auth_token': '<redacted>'}, 'x': 1}")
        self.assertEqual(hide('auth_token = 0123456789abcdef'), 'auth_token = <redacted>')
        keep = 'Backing off ensure_api_key(...) for 0.5s'
        self.assertEqual(hide(keep), keep)
        self.logs.write(cfg + '\n')
        self.run_once()
        self.assertNotIn('0123456789abcdefABCD', self.archived())

    def test_old_archive_files_deleted(self):
        old = os.path.join(self.tmp.name, 'moonraker-obico_2025-12-01.log')
        new = os.path.join(self.tmp.name, 'moonraker-obico_2026-12-01.log')
        for p in (old, new):
            with open(p, 'w') as f:
                f.write('x\n')
        self.logs.write(line(0))
        self.run_once()
        self.assertFalse(os.path.exists(old))
        self.assertTrue(os.path.exists(new))
        self.assertTrue(os.path.exists(self.cfg['state']))

    def test_missing_log_does_nothing(self):
        self.logs.files = {}
        self.assertEqual(self.run_once(), (0, False))


if __name__ == '__main__':
    unittest.main()
