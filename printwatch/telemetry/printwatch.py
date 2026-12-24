#!/usr/bin/env python3
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Print-failure telemetry watcher for a Klipper + Moonraker printer. Every
interval it reads the printer state, the console store and the latest job
from Moonraker with GET requests only, writes every event to a daily log, and
sends an alert for a Klipper error or shutdown, a "!!" console line, a job
ending cancelled or failed, a heater far from target, a file position that
stops advancing, a filament runout, and the printer dropping off the network
mid-print, plus one line at print start and print end. For files listed in
the look file it also sends a loud "look now" when the nozzle passes a set
height, so a risky spot can be checked on the camera. It never sends G-code
and changes nothing on the printer. It cannot see the print itself.
'''
import argparse
import datetime as dt
import fnmatch
import json
import os
import signal
import smtplib
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from email.message import EmailMessage
from email.utils import formataddr
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
BAD  = {'cancelled', 'error', 'klippy_shutdown', 'klippy_disconnect',
        'interrupted', 'server_exit'}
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


def read_env(paths):
    '''
    Read KEY=VALUE lines from shell-style env files, later files winning.

    Args:
        paths (list): env file paths; missing files are skipped

    Returns:
        dict: key -> value, surrounding quotes removed.
    '''
    out = {}
    for p in paths:
        p = os.path.expanduser(p)
        if not os.path.exists(p):
            continue
        with open(p) as f:
            rows = f.read().splitlines()
        for line in rows:
            line = line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            k, v = line.split('=', 1)
            out[k.strip().removeprefix('export ').strip()] = v.strip().strip('"\'')
    return out


def fmt_dur(sec):
    '''
    Format a duration for a message.

    Args:
        sec (float): [s] duration

    Returns:
        str: duration such as 1h53m, 3m34s or 40s.
    '''
    sec = int(round(sec or 0))
    if sec >= 3600:
        mins = int(round(sec / 60))
        return f'{mins // 60}h{mins % 60:02d}m'
    m, s = sec // 60, sec % 60
    return f'{m}m{s:02d}s' if m else f'{s}s'


def looks_for(cfg, filename):
    '''
    Look points for one print file. They come from cfg['looks'] when given
    (tests), else from the json file cfg['look_file'], read fresh at every
    print start: {"pattern*": [{"z": 95, "note": "..."}], ...}. Patterns match
    the file's base name without case; keys starting with "_" are comments.

    Args:
        cfg      (dict): configuration
        filename (str):  the job's file name

    Returns:
        tuple: (list of {'z', 'note'} sorted by z, error text or None).
    '''
    table = cfg.get('looks')
    if table is None:
        path = os.path.expanduser(cfg.get('look_file') or '')
        if not path:
            return [], None
        path = path if os.path.isabs(path) else os.path.join(HERE, path)
        try:
            with open(path) as f:
                table = json.load(f)
        except FileNotFoundError:
            return [], None
        except (OSError, ValueError) as e:
            return [], f'look file unreadable: {type(e).__name__}: {e}'
    base = os.path.basename(filename or '').lower()
    pts  = []
    try:
        for pat, lst in table.items():
            if not pat.startswith('_') and fnmatch.fnmatchcase(base, pat.lower()):
                pts += [{'z': float(p['z']), 'note': p.get('note', 'check the print')} for p in lst]
    except (AttributeError, KeyError, TypeError, ValueError) as e:
        return [], f'look file unreadable: {type(e).__name__}: {e}'
    return sorted(pts, key=lambda p: p['z']), None


class Moonraker:
    '''
    Read-only Moonraker client: every request is an http GET.
    '''

    def __init__(self, cfg):
        host         = cfg['host']
        self.base    = host if host.startswith('http') else f'http://{host}'
        self.timeout = cfg['timeout']
        objs         = ['webhooks', 'print_stats', 'virtual_sdcard', 'toolhead'] + list(cfg['heaters'])
        if cfg.get('sensor'):
            objs.append(cfg['sensor'])
        self.query   = '&'.join(urllib.parse.quote(o) for o in objs)
        self.cursor  = None

    def get(self, path):
        '''
        GET one api path.

        Args:
            path (str): api path with query string

        Returns:
            dict: the reply's "result" member.
        '''
        with urllib.request.urlopen(self.base + path, timeout=self.timeout) as r:
            return json.load(r)['result']

    def poll(self):
        '''
        Take one snapshot of the printer.

        Returns:
            dict: t, ok, err, klippy, status, console (lines newer than the
            previous poll), job (latest history entry).
        '''
        snap = {'t': time.time(), 'ok': True, 'err': None, 'klippy': None,
                'status': None, 'console': [], 'job': None}
        try:
            try:
                snap['status'] = self.get(f'/printer/objects/query?{self.query}')['status']
                snap['klippy'] = snap['status'].get('webhooks', {}).get('state')
            except urllib.error.HTTPError:
                snap['klippy'] = self.get('/server/info')['klippy_state']
            lines = self.get('/server/gcode_store?count=200')['gcode_store']
            if self.cursor is not None:
                snap['console'] = [c for c in lines if c['time'] > self.cursor]
            if lines:
                self.cursor = max(self.cursor or 0, lines[-1]['time'])
            jobs = self.get('/server/history/list?limit=1&order=desc')['jobs']
            if jobs:
                j = jobs[0]
                snap['job'] = {k: j.get(k) for k in ('job_id', 'filename', 'status',
                               'start_time', 'end_time', 'print_duration',
                               'total_duration', 'filament_used')}
                snap['job']['estimated_time'] = (j.get('metadata') or {}).get('estimated_time')
        except (urllib.error.URLError, OSError, ValueError, KeyError) as e:
            snap['ok'], snap['err'] = False, f'{type(e).__name__}: {e}'
        return snap


class Watcher:
    '''
    Turns successive snapshots into events. Pure logic, no input or output,
    so live polling and recorded replays go through the same code.
    '''

    def __init__(self, cfg):
        self.cfg     = cfg
        self.klippy  = None
        self.state   = None
        self.job     = None
        self.vsd     = {}
        self.ps      = {}
        self.down_t  = None
        self.down_al = False
        self.heat    = {}
        self.pos     = None
        self.pos_t   = None
        self.stall   = False
        self.fil     = None
        self.fil_al  = False
        self.seen    = {}
        self.errs    = []
        self.looks   = []

    def where(self):
        '''
        Short description of the current job for messages.

        Returns:
            str: file name and progress, or the state when idle.
        '''
        name = self.ps.get('filename') or (self.job or {}).get('filename') or ''
        prog = self.vsd.get('progress')
        pct  = f' at {100 * prog:.0f}%' if prog is not None and self.state in BUSY else ''
        return f'{name}{pct}' if name else 'no file'

    def step(self, snap):
        '''
        Process one snapshot.

        Args:
            snap (dict): one snapshot from Moonraker.poll or a recording

        Returns:
            list: (level, text) events, level alert, look, info or note; a
            failed job's event and a look event carry a third item, the
            message subject.
        '''
        t = snap['t']
        if not snap['ok']:
            return self.unreachable(snap, t)
        ev = []
        if self.down_t is not None:
            lvl = 'alert' if self.down_al else 'note'
            ev.append((lvl, f'printer reachable again after {fmt_dur(t - self.down_t)}'))
            self.down_t, self.down_al = None, False

        st = snap['status'] or {}
        wh = st.get('webhooks', {})
        kl = snap['klippy']
        if kl != self.klippy:
            if kl in ('shutdown', 'error'):
                msg = wh.get('state_message', '').strip().splitlines()
                ev.append(('alert', f'klipper {kl}: {msg[0] if msg else "no message"}'))
            elif self.klippy is not None:
                ev.append(('note', f'klipper {self.klippy} -> {kl}'))
            self.klippy = kl

        if st:
            self.ps  = st.get('print_stats', self.ps)
            self.vsd = st.get('virtual_sdcard', self.vsd)
            state    = self.ps.get('state')
            if state != self.state:
                if self.state is not None:
                    ev.append(('note', f'print state {self.state} -> {state} ({self.where()})'))
                self.state = state

        ev += self.console(snap['console'], t)
        if snap['job']:
            ev += self.job_events(snap['job'])
        if st:
            printing = self.state == 'printing'
            ev += self.heaters(st, t, printing)
            ev += self.stalled(t, printing)
            ev += self.filament(st.get(self.cfg.get('sensor')))
            ev += self.look(st, printing)
        return ev

    def unreachable(self, snap, t):
        '''
        Track a failed poll.

        Args:
            snap (dict): the failed snapshot
            t    (float): [s] snapshot time

        Returns:
            list: (level, text) events.
        '''
        ev = []
        if self.down_t is None:
            self.down_t = t
            ev.append(('note', f'printer not reachable: {snap["err"]}'))
        if (self.state in BUSY and not self.down_al
                and t - self.down_t >= self.cfg['unreach_s']):
            self.down_al = True
            ev.append(('alert', f'printer unreachable for {fmt_dur(t - self.down_t)} '
                                f'while {self.state} {self.where()}'))
        return ev

    def console(self, lines, t):
        '''
        Alert on new "!!" console lines, one alert per distinct message.

        Args:
            lines (list): console entries newer than the previous poll
            t     (float): [s] snapshot time

        Returns:
            list: (level, text) events.
        '''
        cnt = {}
        for c in lines:
            msg = c['message'].strip()
            if msg.startswith('!!'):
                cnt[msg] = cnt.get(msg, 0) + 1
        ev = []
        for msg, n in cnt.items():
            if self.state in BUSY or (self.job or {}).get('status') == 'in_progress':
                self.errs.append(msg)
            last = self.seen.get(msg)
            self.seen[msg] = t
            if last is not None and t - last < self.cfg['repeat_s']:
                continue
            ev.append(('alert', f'console: {msg}' + (f' (x{n})' if n > 1 else '')))
        return ev

    def job_events(self, job):
        '''
        Print start and end lines from the latest history entry.

        Args:
            job (dict): latest job from the history

        Returns:
            list: (level, text) events.
        '''
        prev, self.job = self.job, job
        if prev is None:
            if job['status'] == 'in_progress':
                return ([('note', f'watching job {job["job_id"]} in progress: {job["filename"]}')]
                        + self.arm_looks(job['filename']))
            return []
        ev  = []
        new = job['job_id'] != prev['job_id']
        if new:
            est = job.get('estimated_time')
            ev.append(('info', f'print started: {job["filename"]}'
                               + (f' (estimated {fmt_dur(est)})' if est else '')))
            self.reset_job()
            ev += self.arm_looks(job['filename'])
        if job['status'] != 'in_progress' and (new or prev['status'] == 'in_progress'):
            ev.append(self.end_event(job))
        return ev

    def end_event(self, job):
        '''
        One line for a finished job.

        Args:
            job (dict): finished job from the history

        Returns:
            tuple: (level, text) or, for a failed job, (level, text, subject).
        '''
        st, name = job['status'], job['filename']
        took     = fmt_dur(job.get('total_duration'))
        if st not in BAD:
            fil = (job.get('filament_used') or 0) / 1e3
            return ('info', f'print {st}: {name} in {took}, {fil:.2f} m filament')
        why = self.errs[0] if self.errs else (self.ps.get('message') or '').strip()
        txt = f'print {st}: {name} after {took}'
        if why:
            more = len(set(self.errs)) - 1
            txt += f'; first error: {why}' + (f' (+{more} more)' if more > 0 else '')
        subj = f'print {st} after {took}: ' + (why.removeprefix('!!').strip() or name)
        return ('alert', txt, subj)

    def reset_job(self):
        '''
        Clear the per-print trackers when a new job starts.
        '''
        self.heat, self.pos, self.pos_t, self.stall = {}, None, None, False
        self.fil_al, self.errs, self.looks = False, [], []

    def arm_looks(self, filename):
        '''
        Load the look points for a job that starts or is picked up mid-print.

        Args:
            filename (str): the job's file name

        Returns:
            list: (level, text) note events naming the points, or a read error.
        '''
        self.looks, err = looks_for(self.cfg, filename)
        ev = [('note', err)] if err else []
        if self.looks:
            ev.append(('note', 'look points: ' + ', '.join(f'z {p["z"]:g} mm ({p["note"]})'
                                                           for p in self.looks)))
        return ev

    def look(self, st, printing):
        '''
        Send "look now" once for each look point the nozzle has reached.
        While the slicer's layer count shows the first layer has not started
        (nozzle clean and bed probe), heights are not counted.

        Args:
            st       (dict): printer objects from the snapshot
            printing (bool): print_stats state is printing

        Returns:
            list: (look, text, subject) events.
        '''
        z = ((st.get('toolhead') or {}).get('position') or [None] * 3)[2]
        if not printing or not self.looks or z is None:
            return []
        info = self.ps.get('info') or {}
        if info.get('total_layer') and (info.get('current_layer') or 0) < 1:
            return []
        due        = [p for p in self.looks if z >= p['z']]
        self.looks = [p for p in self.looks if z < p['z']]
        return [('look', f'look now: {p["note"]} (nozzle at z {z:.1f} mm, {self.where()})',
                 f'look now: {p["note"]}') for p in due]

    def heaters(self, st, t, printing):
        '''
        Alert when a heater leaves its band after reaching it, or never
        reaches a new target, while printing.

        Args:
            st       (dict): printer objects from the snapshot
            t        (float): [s] snapshot time
            printing (bool): print_stats state is printing

        Returns:
            list: (level, text) events.
        '''
        if not printing:
            self.heat = {}
            return []
        ev = []
        for name, tol in self.cfg['heaters'].items():
            h = st.get(name)
            if h is None:
                continue
            temp, tgt = h['temperature'], h['target']
            k = self.heat.get(name)
            if k is None or abs(tgt - k['target']) > 0.5:
                k = self.heat[name] = {'target': tgt, 'since': t, 'ok': False,
                                       'out': None, 'al': False, 'slow': False}
            if tgt <= 0:
                continue
            if abs(temp - tgt) <= tol:
                if k['al']:
                    ev.append(('note', f'{name} back in band: {temp:.1f} C, target {tgt:.0f} C'))
                k.update(ok=True, out=None, al=False)
                continue
            if not k['ok']:
                if not k['slow'] and t - k['since'] >= self.cfg['heatup_s']:
                    k['slow'] = True
                    ev.append(('alert', f'{name} not reaching target: {temp:.1f} C, target '
                                        f'{tgt:.0f} C after {fmt_dur(t - k["since"])}'))
                continue
            k['out'] = k['out'] or t
            if not k['al'] and t - k['out'] >= self.cfg['heat_grace_s']:
                k['al'] = True
                ev.append(('alert', f'{name} off target during print: {temp:.1f} C, target '
                                    f'{tgt:.0f} C for {fmt_dur(t - k["out"])} ({self.where()})'))
        return ev

    def heating(self):
        '''
        Returns:
            bool: some heater has a target it has not reached yet.
        '''
        return any(k['target'] > 0 and not k['ok'] for k in self.heat.values())

    def stalled(self, t, printing):
        '''
        Alert when the file position stops advancing while printing, except
        while a heater is still coming up to a new target.

        Args:
            t        (float): [s] snapshot time
            printing (bool): print_stats state is printing

        Returns:
            list: (level, text) events.
        '''
        if not printing:
            self.pos, self.pos_t, self.stall = None, None, False
            return []
        pos = self.vsd.get('file_position')
        if pos != self.pos:
            ev = [('note', f'file position moving again ({self.where()})')] if self.stall else []
            self.pos, self.pos_t, self.stall = pos, t, False
            return ev
        if self.heating():
            self.pos_t = t
            return []
        if not self.stall and t - self.pos_t >= self.cfg['stall_s']:
            self.stall = True
            return [('alert', f'file position stuck at byte {pos} for '
                              f'{fmt_dur(t - self.pos_t)} while printing {self.where()}')]
        return []

    def filament(self, fs):
        '''
        Alert when the filament sensor reports no filament during a job.

        Args:
            fs (dict): filament sensor object, or None

        Returns:
            list: (level, text) events.
        '''
        if fs is None:
            return []
        det, prev, self.fil = fs.get('filament_detected'), self.fil, fs.get('filament_detected')
        off = '' if fs.get('enabled', True) else ' (sensor disabled)'
        if det is False and self.state in BUSY and not self.fil_al:
            self.fil_al = True
            return [('alert', f'filament sensor reports no filament{off} ({self.where()})')]
        if det is False and prev is not False and self.state not in BUSY:
            return [('note', f'filament sensor reports no filament{off} (idle)')]
        if det is True and prev is False:
            self.fil_al = False
            return [('note', 'filament sensor reports filament again')]
        return []


class Notifier:
    '''
    Writes events to the daily log and sends alert and info lines by email
    (home-upkeep's notify.env) and, when its keys are set, Pushover.
    '''

    def __init__(self, cfg, logdir, dry=False):
        self.cfg     = cfg
        self.logdir  = logdir
        self.dry     = dry
        self.tz      = ZoneInfo(cfg['tz'])
        self.env     = read_env(cfg['notify_env'])
        self.sent    = []
        self.pending = []
        self.outbox  = []
        os.makedirs(logdir, exist_ok=True)

    def stamp(self, t):
        '''
        Args:
            t (float): [s] unix time

        Returns:
            datetime: t in the configured zone.
        '''
        return dt.datetime.fromtimestamp(t, self.tz)

    def log(self, t, level, text):
        '''
        Append one event to the daily log.

        Args:
            t     (float): [s] event time
            level (str):   alert, look, info or note
            text  (str):   event text
        '''
        now  = self.stamp(t)
        path = os.path.join(self.logdir, f'printwatch_{now:%Y-%m-%d}.log')
        line = f'{now:%Y-%m-%d %H:%M:%S %Z}  {level.upper():<5}  {text}'
        with open(path, 'a') as f:
            f.write(line + '\n')
        if self.dry:
            print(line)

    def handle(self, t, events, status_line=''):
        '''
        Log every event and send one message for the alert, look and info lines.

        Args:
            t           (float): [s] snapshot time
            events      (list):  (level, text) events from Watcher.step
            status_line (str):   printer summary added to the message body
        '''
        for e in events:
            self.log(t, e[0], e[1])
        out = [e for e in events if e[0] != 'note']
        if not out:
            return
        top  = (next((e for e in out if len(e) > 2), None)
                or next((e for e in out if e[0] == 'alert'), out[0]))
        subj = f'{self.cfg["name"]}: {top[2] if len(top) > 2 else top[1]}'
        subj = subj if len(subj) <= 140 else subj[:137] + '...'
        when = f'{self.stamp(t):%Y-%m-%d %H:%M:%S %Z}'
        cam  = self.cfg.get('look_url') if any(e[0] == 'look' for e in out) else ''
        body = '\n'.join([when] + [f'{e[0].upper()}: {e[1]}' for e in out]
                         + ([status_line] if status_line else [])
                         + ([f'camera: {cam}'] if cam else [])
                         + [f'printer: {self.cfg.get("web_url", "")}'])
        prio = 1 if any(e[0] in ('alert', 'look') for e in out) else 0
        self.send(t, subj, body, prio)

    def send(self, t, subj, body, prio, tries=0):
        '''
        Send through every configured channel, capped per hour; a failed
        send is queued for a retry.

        Args:
            t     (float): [s] current time
            subj  (str):   subject or title
            body  (str):   message text
            prio  (int):   1 for alerts and look points, 0 for info lines
            tries (int):   earlier attempts of this message
        '''
        self.sent = [s for s in self.sent if t - s < 3600]
        if len(self.sent) >= self.cfg['max_per_hour']:
            self.log(t, 'note', f'not sent (over {self.cfg["max_per_hour"]} per hour): {subj}')
            return
        self.sent.append(t)
        if self.dry:
            self.outbox.append({'t': t, 'subject': subj, 'body': body, 'priority': prio})
            print(f'--- would send (priority {prio}) ---\nSubject: {subj}\n{body}\n---')
            return
        failed = []
        for name, fn in self.channels():
            try:
                fn(subj, body, prio)
                self.log(t, 'note', f'sent by {name}: {subj}')
            except Exception as e:
                failed.append(name)
                self.log(t, 'note', f'{name} send failed ({type(e).__name__}: {e}): {subj}')
        if failed and tries < self.cfg['retries']:
            self.pending.append((t + self.cfg['retry_s'], subj, body, prio, tries + 1))

    def retry(self, t):
        '''
        Resend queued messages whose retry time has come.

        Args:
            t (float): [s] current time
        '''
        due, self.pending = ([p for p in self.pending if p[0] <= t],
                             [p for p in self.pending if p[0] > t])
        for _, subj, body, prio, tries in due:
            self.send(t, subj, body, prio, tries)

    def channels(self):
        '''
        Returns:
            list: (name, send function) for each configured channel.
        '''
        out = []
        if self.env.get('SMTP_PASSWORD') and self.env.get('MAIL_TO'):
            out.append(('email', self.email))
        if self.env.get('PUSHOVER_TOKEN') and self.env.get('PUSHOVER_USER'):
            out.append(('pushover', self.pushover))
        return out

    def email(self, subj, body, prio):
        '''
        Send through the home-upkeep Gmail sender, as mail_report.py does.
        '''
        e   = self.env
        msg = EmailMessage()
        msg['Subject'] = subj
        msg['From']    = formataddr((self.cfg['mail_from_name'], e['MAIL_FROM']))
        msg['To']      = e['MAIL_TO']
        msg.set_content(body)
        with smtplib.SMTP(e['SMTP_SERVER'], int(e.get('SMTP_PORT', 587)), timeout=30) as srv:
            srv.starttls()
            srv.login(e['MAIL_FROM'], e['SMTP_PASSWORD'])
            srv.send_message(msg)

    def pushover(self, subj, body, prio):
        '''
        Send through the Pushover messages api (1024 character limit).
        '''
        data = urllib.parse.urlencode({
            'token'   : self.env['PUSHOVER_TOKEN'],
            'user'    : self.env['PUSHOVER_USER'],
            'title'   : subj[:250],
            'message' : body[:1024],
            'priority': prio,
            'url'     : self.cfg.get('web_url', ''),
        }).encode()
        req = urllib.request.Request('https://api.pushover.net/1/messages.json', data=data)
        with urllib.request.urlopen(req, timeout=30) as r:
            if json.load(r).get('status') != 1:
                raise RuntimeError('pushover refused the message')


def status_line(w):
    '''
    One-line printer summary for message bodies.

    Args:
        w (Watcher): watcher holding the latest state

    Returns:
        str: state, file, progress.
    '''
    return f'state: klipper {w.klippy}, print {w.state}, {w.where()}'


def replay(cfg, path, logdir, send):
    '''
    Run a recorded snapshot file through the watcher.

    Args:
        cfg    (dict): configuration values
        path   (str):  jsonl file of snapshots
        logdir (str):  where the replay writes its daily log
        send   (bool): really send the messages instead of printing them

    Returns:
        Notifier: holds the outbox of messages that would be sent.
    '''
    cfg = dict(cfg, name=f'{cfg["name"]} replay')
    w   = Watcher(cfg)
    n   = Notifier(cfg, logdir, dry=not send)
    with open(path) as f:
        rows = f.read().splitlines()
    for line in rows:
        snap = json.loads(line)
        if snap.get('comment'):
            continue
        n.handle(snap['t'], w.step(snap), status_line(w))
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument('--cfg',    default=os.path.join(HERE, 'printwatch.json'))
    ap.add_argument('--once',   action='store_true', help='take one snapshot, print it, exit')
    ap.add_argument('--record', default='', help='append every snapshot to this jsonl file')
    ap.add_argument('--replay', default='', help='run a recorded jsonl file instead of polling')
    ap.add_argument('--logdir', default='', help='log directory (default from the json)')
    ap.add_argument('--dry',    action='store_true', help='print messages instead of sending them')
    ap.add_argument('--send',   action='store_true', help='with --replay: really send the messages')
    ap.add_argument('--test-message', action='store_true',
                    help='send one test message through every configured channel, then exit')
    args = ap.parse_args()

    cfg    = load_cfg(args.cfg)
    logdir = os.path.expanduser(args.logdir or cfg['logdir'])

    if args.replay:
        replay(cfg, args.replay, logdir, args.send)
        return
    if args.test_message:
        n = Notifier(cfg, logdir, dry=args.dry)
        print('channels:', ', '.join(c for c, _ in n.channels()) or 'none configured')
        n.send(time.time(), f'{cfg["name"]}: test message from the print watcher',
               'If this arrived, print alerts will reach you this way.', 0)
        return

    src = Moonraker(cfg)
    if args.once:
        print(json.dumps(src.poll(), indent=2))
        return

    w   = Watcher(cfg)
    n   = Notifier(cfg, logdir, dry=args.dry)
    rec = open(args.record, 'a') if args.record else None
    n.log(time.time(), 'note', f'watcher start: {src.base}, every {cfg["interval"]} s, '
                               f'channels: {", ".join(c for c, _ in n.channels()) or "none"}')

    def stop(signum, frame):
        n.log(time.time(), 'note', 'watcher stop')
        sys.exit(0)
    signal.signal(signal.SIGTERM, stop)

    while True:
        t0   = time.time()
        snap = src.poll()
        if rec:
            rec.write(json.dumps(snap) + '\n')
            rec.flush()
        n.handle(snap['t'], w.step(snap), status_line(w))
        n.retry(snap['t'])
        time.sleep(max(0.0, cfg['interval'] - (time.time() - t0)))


if __name__ == '__main__':
    main()
