#!/usr/bin/env python3
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Tests for printwatch: the 2026-12-22 calibration-failure replay, then one
synthetic case per alert. They read their own settings in
fixtures/printwatch_test.json, never printwatch.json, so a printer's own
settings and alert keys don't affect them.
Run: python3 -m unittest discover -s tests -v
'''
import contextlib
import copy
import glob
import io
import json
import os
import re
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import printwatch as pw

CFG     = pw.load_cfg(os.path.join(HERE, 'fixtures', 'printwatch_test.json'))
FIXTURE = os.path.join(HERE, 'fixtures', '2026-12-22_calibration_failed.jsonl')
SENSOR  = CFG['sensor']


def snap(t, state='printing', pos=1000, ext=(220.0, 220.0), bed=(60.0, 60.0),
         job='000100', job_status='in_progress', klippy='ready', console=(),
         filament=True, message=''):
    '''
    Build one snapshot in the shape Moonraker.poll returns.

    Args:
        t          (float): [s] snapshot time
        state      (str):   print_stats state
        pos        (int):   virtual_sdcard file position
        ext        (tuple): [C] extruder temperature and target
        bed        (tuple): [C] bed temperature and target
        job        (str):   latest job id
        job_status (str):   latest job status
        klippy     (str):   webhooks state
        console    (tuple): console messages new in this poll
        filament   (bool):  filament sensor reading
        message    (str):   print_stats and webhooks message

    Returns:
        dict: snapshot.
    '''
    return {
        't': t, 'ok': True, 'err': None, 'klippy': klippy,
        'status': {
            'webhooks'      : {'state': klippy, 'state_message': message or 'Printer is ready'},
            'print_stats'   : {'state': state, 'filename': 'part.gcode', 'message': message},
            'virtual_sdcard': {'file_position': pos, 'progress': pos / 1e5},
            'extruder'      : {'temperature': ext[0], 'target': ext[1]},
            'heater_bed'    : {'temperature': bed[0], 'target': bed[1]},
            SENSOR          : {'filament_detected': filament, 'enabled': True},
        },
        'console': [{'message': m, 'time': t, 'type': 'response'} for m in console],
        'job': {'job_id': job, 'filename': 'part.gcode', 'status': job_status,
                'start_time': 0.0, 'end_time': None, 'print_duration': 100.0,
                'total_duration': 130.0, 'filament_used': 1234.0, 'estimated_time': 3600},
    }


def down(t):
    '''
    Args:
        t (float): [s] snapshot time

    Returns:
        dict: a snapshot of a failed poll.
    '''
    return {'t': t, 'ok': False, 'err': 'URLError: timed out', 'klippy': None,
            'status': None, 'console': [], 'job': None}


def run(snaps):
    '''
    Feed snapshots to a fresh watcher.

    Args:
        snaps (list): snapshots in time order

    Returns:
        list: every (level, text, ...) event.
    '''
    w, ev = pw.Watcher(CFG), []
    for s in snaps:
        ev += w.step(s)
    return ev


def alerts(ev):
    return [e[1] for e in ev if e[0] == 'alert']


class TestReplay(unittest.TestCase):

    def test_calibration_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            with contextlib.redirect_stdout(io.StringIO()):
                n = pw.replay(CFG, FIXTURE, tmp, send=False)
            logs = glob.glob(os.path.join(tmp, 'printwatch_*.log'))
            with open(logs[0]) as f:
                lines = f.read().splitlines()
        self.assertEqual(len(n.outbox), 2)
        first, second = n.outbox
        self.assertIn('print started: snowman_orange_maze_tube', first['subject'])
        self.assertIn('estimated 1h53m', first['subject'])
        self.assertEqual(first['priority'], 0)
        self.assertEqual(second['priority'], 1)
        self.assertIn('print cancelled after 3m34s: Z endstop trigger position calibration failed',
                      second['subject'])
        self.assertIn('console: !! Z endstop trigger position calibration failed 5 times in a row',
                      second['body'])
        self.assertIn('2026-12-22 22:47:31 MST', second['body'])
        self.assertEqual(os.path.basename(logs[0]), 'printwatch_2026-12-22.log')
        stamp = re.compile(r'^2026-12-22 \d\d:\d\d:\d\d MST  (ALERT|INFO |NOTE )  ')
        self.assertTrue(all(stamp.match(l) for l in lines), lines)


class TestAlerts(unittest.TestCase):

    def test_klipper_shutdown(self):
        ev = run([snap(0), snap(5, klippy='shutdown', message="MCU 'mcu' shutdown: Timer too close")])
        self.assertIn("klipper shutdown: MCU 'mcu' shutdown: Timer too close", alerts(ev))

    def test_klipper_error_at_start(self):
        ev = run([snap(0, state='standby', klippy='error', message='Unable to connect')])
        self.assertIn('klipper error: Unable to connect', alerts(ev))

    def test_console_line_once(self):
        ev = run([snap(0), snap(5, console=['!! Heater extruder not heating at expected rate'] * 3),
                  snap(10, console=['!! Heater extruder not heating at expected rate'])])
        self.assertEqual(alerts(ev), ['console: !! Heater extruder not heating at expected rate (x3)'])

    def test_plain_console_lines_ignored(self):
        ev = run([snap(0), snap(5, console=['// probe at 110,110 is z=0.02', 'ok'])])
        self.assertEqual(alerts(ev), [])

    def test_job_ends(self):
        for status in ['cancelled', 'error', 'klippy_shutdown']:
            ev = run([snap(0), snap(5, state='standby', job_status=status)])
            self.assertTrue(any(a.startswith(f'print {status}: part.gcode after 2m10s')
                                for a in alerts(ev)), (status, ev))

    def test_start_and_completed_lines(self):
        ev = run([snap(0, state='complete', job='000099', job_status='completed'),
                  snap(5, pos=10), snap(10, pos=20),
                  snap(15, state='complete', pos=20, job_status='completed')])
        info = [e[1] for e in ev if e[0] == 'info']
        self.assertEqual(info, ['print started: part.gcode (estimated 1h00m)',
                                'print completed: part.gcode in 2m10s, 1.23 m filament'])
        self.assertEqual(alerts(ev), [])

    def test_heater_off_target(self):
        s = [snap(t, pos=t) for t in range(0, 30, 5)]
        s += [snap(t, pos=t, ext=(205.0, 220.0)) for t in range(30, 100, 5)]
        ev = run(s)
        self.assertEqual(len(alerts(ev)), 1)
        self.assertTrue(alerts(ev)[0].startswith('extruder off target during print: 205.0 C'))

    def test_heat_up_is_quiet(self):
        s = [snap(t, pos=1, ext=(25 + 0.7 * t, 220.0), bed=(min(60, 25 + t / 4), 60.0))
             for t in range(0, 300, 5)]
        self.assertEqual(alerts(run(s)), [])

    def test_heater_never_reaches(self):
        s = [snap(t, pos=t, ext=(100.0, 220.0)) for t in range(0, 905, 5)]
        self.assertEqual(len(alerts(run(s))), 1)
        self.assertIn('extruder not reaching target', alerts(run(s))[0])

    def test_stall(self):
        s = [snap(t, pos=500) for t in range(0, 605, 5)]
        a = alerts(run(s))
        self.assertEqual(len(a), 1)
        self.assertTrue(a[0].startswith('file position stuck at byte 500 for 10m00s'))

    def test_no_stall_while_heating_or_paused(self):
        heat  = [snap(t, pos=500, ext=(25 + 0.2 * t, 220.0)) for t in range(0, 700, 5)]
        pause = [snap(t, state='paused', pos=500) for t in range(0, 900, 5)]
        self.assertEqual(alerts(run(heat)), [])
        self.assertEqual(alerts(run(pause)), [])

    def test_filament_runout(self):
        ev = run([snap(0), snap(5, filament=False), snap(10, filament=False),
                  snap(15, state='paused', filament=False)])
        self.assertEqual(alerts(ev), ['filament sensor reports no filament (part.gcode at 1%)'])

    def test_filament_out_when_idle_is_a_note(self):
        ev = run([snap(0, state='standby'), snap(5, state='standby', filament=False)])
        self.assertEqual(alerts(ev), [])
        self.assertTrue(any('no filament' in e[1] for e in ev if e[0] == 'note'))

    def test_unreachable_mid_print(self):
        ev = run([snap(0)] + [down(t) for t in range(5, 70, 5)] + [snap(70)])
        a = alerts(ev)
        self.assertEqual(len(a), 2)
        self.assertTrue(a[0].startswith('printer unreachable for 1m00s while printing part.gcode'))
        self.assertEqual(a[1], 'printer reachable again after 1m05s')

    def test_unreachable_when_idle_is_a_note(self):
        ev = run([snap(0, state='standby')] + [down(t) for t in range(5, 300, 5)])
        self.assertEqual(alerts(ev), [])

    def test_normal_print_has_no_alerts(self):
        s  = [snap(0, state='standby', job='000099', job_status='completed', ext=(25.0, 0.0), bed=(25.0, 0.0))]
        s += [snap(t, pos=1, ext=(25 + 0.7 * t, 220.0), bed=(min(60, 25 + t / 4), 60.0)) for t in range(5, 300, 5)]
        s += [snap(t, pos=10 * t, ext=(219.0 + (t % 3), 220.0), bed=(59.8, 60.0)) for t in range(300, 4000, 5)]
        s += [snap(4000, state='complete', pos=40000, job_status='completed')]
        ev = run(s)
        self.assertEqual(alerts(ev), [])
        self.assertEqual([e[0] for e in ev if e[0] != 'note'], ['info', 'info'])


class TestNotifier(unittest.TestCase):

    def test_env_parse_and_cap(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = os.path.join(tmp, 'a.env')
            with open(env, 'w') as f:
                f.write('# x\nMAIL_FROM_NAME="Home Computer Updater"\nexport MAIL_TO=a@b\n')
            self.assertEqual(pw.read_env([env, os.path.join(tmp, 'missing.env')]),
                             {'MAIL_FROM_NAME': 'Home Computer Updater', 'MAIL_TO': 'a@b'})
            cfg = dict(copy.deepcopy(CFG), notify_env=[env])
            n = pw.Notifier(cfg, tmp, dry=True)
            with contextlib.redirect_stdout(io.StringIO()):
                for i in range(cfg['max_per_hour'] + 5):
                    n.handle(float(i), [('alert', f'a{i}')])
            self.assertEqual(len(n.outbox), cfg['max_per_hour'])


if __name__ == '__main__':
    unittest.main()
