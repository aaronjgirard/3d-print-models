#!/usr/bin/env python3
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Keep a safe copy of a printer's log file (by default the Obico agent's
moonraker-obico.log) on another computer. Every run reads only the bytes
added since the last run, through Moonraker's read-only log root with HTTP
range requests, hides secrets such as the agent's auth token, and appends
the complete lines to a daily archive file. It follows the agent's log
rotation (.log becomes .log.1), deletes archive files older than keep_days,
and changes nothing on the printer.
'''
import argparse
import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

HERE  = os.path.dirname(os.path.abspath(__file__))
HEADN = 64              # [byte] length of the head kept to notice rotation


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


def redactor(keys):
    '''
    Build a function that hides the value after any of the given keys.

    Args:
        keys (list): key names such as auth_token

    Returns:
        callable: text -> text with "key: value" and "key = value" values replaced.
    '''
    pat = re.compile(r'''(['"]?(?:%s)['"]?\s*[:=]\s*['"]?)[^'"\s,}]+''' % '|'.join(map(re.escape, keys)))
    return lambda text: pat.sub(r'\1<redacted>', text)


def plan(state, name, size, head, old_size):
    '''
    Decide which byte ranges to read this run.

    Args:
        state    (dict): {'offset', 'head'} from the last run, or {} on the first
        name     (str):  log file name
        size     (int):  [byte] current size of the log
        head     (str):  first bytes of the log now (up to len of the saved head)
        old_size (int):  [byte] size of name + '.1', or None if absent

    Returns:
        tuple: (list of (file, start, end) ranges, end exclusive; rotated flag).
    '''
    if not state:
        return [(name, 0, size)], False
    off, was = state['offset'], state['head']
    rotated  = size < len(was) or head != was or size < off
    if not rotated:
        return ([(name, off, size)] if size > off else []), False
    out = []
    if old_size is not None and old_size > off:
        out.append((name + '.1', off, old_size))
    out.append((name, 0, size))
    return out, True


def complete_lines(data):
    '''
    Split off a trailing partial line.

    Args:
        data (bytes): bytes read from the growing log

    Returns:
        tuple: (bytes up to and including the last newline, length of that part).
    '''
    cut = data.rfind(b'\n') + 1
    return data[:cut], cut


class Moonraker:
    '''
    Read-only access to one Moonraker file root.

    Args:
        host    (str):   host:port of Moonraker
        root    (str):   file root, normally logs
        timeout (float): [s] request timeout
    '''

    def __init__(self, host, root, timeout):
        self.base    = f'http://{host}'
        self.root    = root
        self.timeout = timeout

    def sizes(self):
        '''
        Returns:
            dict: file path -> size in bytes for the root.
        '''
        url = f'{self.base}/server/files/list?root={urllib.parse.quote(self.root)}'
        with urllib.request.urlopen(url, timeout=self.timeout) as r:
            return {f['path']: f['size'] for f in json.load(r)['result']}

    def read(self, name, start, end):
        '''
        Args:
            name  (str): file in the root
            start (int): [byte] first byte
            end   (int): [byte] one past the last byte

        Returns:
            bytes: the requested range (empty if end <= start).
        '''
        if end <= start:
            return b''
        url = f'{self.base}/server/files/{urllib.parse.quote(self.root)}/{urllib.parse.quote(name)}'
        req = urllib.request.Request(url, headers={'Range': f'bytes={start}-{end - 1}'})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            data = r.read()
            if r.status == 200:
                data = data[start:end]     # server ignored the range
        return data


class Archive:
    '''
    Daily archive files plus the small state file.

    Args:
        cfg (dict): configuration (archive, state, tz, keep_days, file)
    '''

    def __init__(self, cfg):
        self.dir   = os.path.expanduser(cfg['archive'])
        self.state = os.path.expanduser(cfg['state'])
        self.tz    = ZoneInfo(cfg['tz'])
        self.keep  = cfg['keep_days']
        self.stem  = cfg['file'].rsplit('.', 1)[0]
        os.makedirs(self.dir, exist_ok=True)

    def load(self):
        '''
        Returns:
            dict: the last run's state, or {}.
        '''
        try:
            with open(self.state) as f:
                return json.load(f)
        except FileNotFoundError:
            return {}

    def save(self, state):
        '''
        Write the state atomically.

        Args:
            state (dict): {'offset', 'head'}
        '''
        tmp = self.state + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(state, f)
        os.replace(tmp, self.state)

    def append(self, text, now):
        '''
        Args:
            text (str):      complete, redacted lines
            now  (datetime): fetch time, which names the daily file

        Returns:
            str: the daily file written to.
        '''
        path = os.path.join(self.dir, f'{self.stem}_{now:%Y-%m-%d}.log')
        with open(path, 'a') as f:
            f.write(text)
        return path

    def prune(self, now):
        '''
        Delete daily files older than keep_days, judged by the date in the name.

        Args:
            now (datetime): current time

        Returns:
            list: names of the deleted files.
        '''
        cut, gone = (now - dt.timedelta(days=self.keep)).date(), []
        for n in sorted(os.listdir(self.dir)):
            m = re.fullmatch(re.escape(self.stem) + r'_(\d{4}-\d{2}-\d{2})\.log', n)
            if m and dt.date.fromisoformat(m.group(1)) < cut:
                os.remove(os.path.join(self.dir, n))
                gone.append(n)
        return gone


def run(mr, arc, cfg, now=None):
    '''
    One pass: read what is new, archive its complete lines, save the state.

    Args:
        mr  (Moonraker): log reader (or a stand-in with sizes and read)
        arc (Archive):   archive and state
        cfg (dict):      configuration
        now (datetime):  fetch time, default the clock in the configured zone

    Returns:
        tuple: (bytes archived, rotated flag).
    '''
    now   = now or dt.datetime.now(arc.tz)
    name  = cfg['file']
    sizes = mr.sizes()
    if name not in sizes:
        return 0, False
    state = arc.load()
    size  = sizes[name]
    k     = len(state.get('head', '')) or min(HEADN, size)
    head  = mr.read(name, 0, min(k, size)).decode('latin-1')
    rngs, rotated = plan(state, name, size, head, sizes.get(name + '.1'))
    hide  = redactor(cfg['redact_keys'])
    total = 0
    off   = state.get('offset', 0) if not rotated else 0
    for f, a, b in rngs:
        data = mr.read(f, a, b)
        if f == name:
            data, n = complete_lines(data)
            off     = a + n
        if data:
            arc.append(hide(data.decode('utf-8', 'replace')), now)
            total += len(data)
    if not state or rotated:
        head = mr.read(name, 0, min(HEADN, size)).decode('latin-1')
    arc.save({'offset': off, 'head': head})
    arc.prune(now)
    return total, rotated


def main():
    ap = argparse.ArgumentParser(description=__doc__.strip().split('\n')[0])
    ap.add_argument('--cfg', default=os.path.join(HERE, 'agentlog.json'))
    args = ap.parse_args()

    cfg = load_cfg(args.cfg)
    mr  = Moonraker(cfg['host'], cfg['root'], cfg['timeout'])
    arc = Archive(cfg)
    try:
        n, rotated = run(mr, arc, cfg)
    except (urllib.error.URLError, OSError, ValueError, KeyError) as e:
        print(f'printer not reachable or unexpected reply: {type(e).__name__}: {e}')
        return
    if n or rotated:
        print(f'archived {n} bytes' + (' (log rotated)' if rotated else ''))


if __name__ == '__main__':
    main()
