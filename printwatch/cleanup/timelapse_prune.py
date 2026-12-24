#!/usr/bin/env python3
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Delete timelapse videos and their preview images older than a set number of
days from a Klipper printer, through Moonraker's file API. It reads the
printer state before every deletion and does nothing while a print is
running or paused. Every run writes to a daily log. Meant to run from a
systemd timer on another computer, so nothing is installed on the printer.
'''
import argparse
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
BUSY = {'printing', 'paused'}


def load_cfg(path):
    '''
    Read the json configuration.

    Args:
        path (str): path to the json configuration file

    Returns:
        dict: configuration values.
    '''
    with open(path) as f:
        return json.load(f)


def select_old(files, now, days):
    '''
    Pick the files older than the retention period, oldest first.

    Args:
        files (list):  Moonraker file entries with 'path', 'modified', 'size'
        now   (float): [s] current unix time
        days  (float): [day] files modified before now minus this are old

    Returns:
        list: the old file entries, oldest first.
    '''
    cut = now - days * 86400.0
    return sorted((f for f in files if f['modified'] < cut), key=lambda f: f['modified'])


class Moonraker:
    '''
    Minimal Moonraker client: printer state, file list, file deletion.

    Args:
        host    (str):   host:port of Moonraker
        timeout (float): [s] request timeout
    '''

    def __init__(self, host, timeout):
        self.base    = f'http://{host}'
        self.timeout = timeout

    def req(self, method, path):
        '''
        Args:
            method (str): GET or DELETE
            path   (str): request path with query

        Returns:
            dict or list: the 'result' member of the reply.
        '''
        r = urllib.request.Request(self.base + path, method=method)
        with urllib.request.urlopen(r, timeout=self.timeout) as resp:
            return json.load(resp)['result']

    def state(self):
        '''
        Returns:
            str: print_stats.state (standby, printing, paused, complete, ...).
        '''
        q = self.req('GET', '/printer/objects/query?print_stats=state')
        return q['status']['print_stats']['state']

    def files(self, root):
        '''
        Args:
            root (str): Moonraker file root

        Returns:
            list: file entries of that root.
        '''
        return self.req('GET', '/server/files/list?root=' + urllib.parse.quote(root))

    def delete(self, root, path):
        '''
        Args:
            root (str): Moonraker file root
            path (str): file path inside the root
        '''
        self.req('DELETE', f'/server/files/{urllib.parse.quote(root)}/{urllib.parse.quote(path)}')


class Log:
    '''
    Daily log file, one line per event with date, time and zone.

    Args:
        logdir (str):  directory of the daily files
        tz     (str):  time zone name
        echo   (bool): also print each line
    '''

    def __init__(self, logdir, tz, echo=False):
        self.logdir = logdir
        self.tz     = ZoneInfo(tz)
        self.echo   = echo
        os.makedirs(logdir, exist_ok=True)

    def __call__(self, level, text):
        now  = dt.datetime.now(self.tz)
        line = f'{now:%Y-%m-%d %H:%M:%S %Z}  {level.upper():<5}  {text}'
        with open(os.path.join(self.logdir, f'timelapse_prune_{now:%Y-%m-%d}.log'), 'a') as f:
            f.write(line + '\n')
        if self.echo:
            print(line)


def prune(mr, root, days, log, dry=False, now=None):
    '''
    Delete the files of one root older than days, one at a time, reading the
    printer state before each deletion.

    Args:
        mr   (Moonraker): client (or a stand-in with state, files, delete)
        root (str):       Moonraker file root
        days (float):     [day] retention period
        log  (callable):  log(level, text)
        dry  (bool):      list what would go, delete nothing
        now  (float):     [s] current unix time, default the clock

    Returns:
        tuple: (files deleted, MB deleted, files kept, reason it stopped or '').
    '''
    now   = time.time() if now is None else now
    state = mr.state()
    if state in BUSY:
        log('note', f'skipped: printer is {state}')
        return 0, 0.0, None, state
    files = mr.files(root)
    old   = select_old(files, now, days)
    kept  = len(files) - len(old)
    done, mb, why = 0, 0.0, ''
    for f in old:
        if not dry:
            state = mr.state()
            if state in BUSY:
                why = state
                log('note', f'stopped: printer is {state}, {len(old) - done} old files left')
                break
            mr.delete(root, f['path'])
        day   = dt.datetime.fromtimestamp(f['modified']).strftime('%Y-%m-%d')
        size  = f['size'] / 1e6     # [MB]
        verb  = 'would delete' if dry else 'deleted'
        log('note', f'{verb} {f["path"]} ({size:.1f} MB, {day})')
        done += 1
        mb   += size
    verb = 'would delete' if dry else 'deleted'
    log('info', f'{verb} {done} files, {mb:.0f} MB older than {days:g} days from {root}; {kept} kept')
    return done, mb, kept, why


def main():
    ap = argparse.ArgumentParser(description=__doc__.strip().split('\n')[0])
    ap.add_argument('--cfg',    default=os.path.join(HERE, 'timelapse_prune.json'))
    ap.add_argument('--days',   type=float, default=None, help='retention in days (default from the json)')
    ap.add_argument('--dry',    action='store_true', help='list what would be deleted, delete nothing')
    ap.add_argument('--logdir', default='', help='log directory (default from the json)')
    args = ap.parse_args()

    cfg  = load_cfg(args.cfg)
    days = cfg['keep_days'] if args.days is None else args.days
    log  = Log(os.path.expanduser(args.logdir or cfg['logdir']), cfg['tz'], echo=sys.stdout.isatty() or args.dry)
    mr   = Moonraker(cfg['host'], cfg['timeout'])
    try:
        prune(mr, cfg['root'], days, log, dry=args.dry)
    except (urllib.error.URLError, OSError, ValueError, KeyError) as e:
        log('note', f'printer not reachable or unexpected reply: {type(e).__name__}: {e}')


if __name__ == '__main__':
    main()
