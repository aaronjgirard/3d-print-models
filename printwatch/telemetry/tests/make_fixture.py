#!/usr/bin/env python3
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Rebuild a replay fixture for printwatch from a klippy.log and the Moonraker
job history, for a job whose console lines are no longer in the console store.
The job is found as the "Starting SD card print" / "Exiting SD card print"
pair whose length matches the job's total_duration; Klipper's event clock is
tied to wall time at the job's start_time. Each snapshot carries the heater
targets and temperatures and the file position from the 1 s Stats lines, and
the console lines Klipper wrote for gcode errors ("!! " + message, the lines
confirmed by a gcode.CommandError) and for respond_info ("// " + message).
'''
import argparse
import json
import re

STAT = re.compile(r'^Stats (\d+\.\d+):')
KV   = {'sd_pos'     : re.compile(r'sd_pos=(\d+)'),
        'bed_target' : re.compile(r'heater_bed: target=([\d.]+)'),
        'bed_temp'   : re.compile(r'heater_bed: target=[\d.]+ temp=([\d.]+)'),
        'ext_target' : re.compile(r'extruder: target=([\d.]+)'),
        'ext_temp'   : re.compile(r'extruder: target=[\d.]+ temp=([\d.]+)')}
INFO = ['Cancel Print Success!']


def read_log(path):
    '''
    Split a klippy.log into lines tagged with the latest Stats eventtime.

    Args:
        path (str): klippy.log path

    Returns:
        list: (line number, boot index, eventtime, text).
    '''
    out, boot, et = [], 0, None
    for n, line in enumerate(open(path, errors='replace'), 1):
        line = line.rstrip('\n')
        if line.startswith('Start printer at'):
            boot, et = boot + 1, None
        m = STAT.match(line)
        if m:
            et = float(m.group(1))
        out.append((n, boot, et, line))
    return out


def find_job(lines, dur):
    '''
    Find the sd print whose start to exit time matches a job length.

    Args:
        lines (list):  output of read_log
        dur   (float): [s] job total_duration

    Returns:
        tuple: (boot, start eventtime, exit eventtime).
    '''
    best, start = None, None
    for n, boot, et, txt in lines:
        if txt.startswith('Starting SD card print'):
            start = (boot, et)
        elif txt.startswith('Exiting SD card print') and start and start[0] == boot:
            gap = abs((et - start[1]) - dur)
            if best is None or gap < best[0]:
                best = (gap, boot, start[1], et)
    if best is None or best[0] > 3.0:
        raise SystemExit(f'no sd print matches a {dur:.1f} s job')
    return best[1:]


def main():
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument('--klippy',  required=True, help='klippy.log that holds the job')
    ap.add_argument('--history', required=True, help='saved /server/history/list reply')
    ap.add_argument('--job',     required=True, help='job_id to rebuild')
    ap.add_argument('--pre',     type=float, default=30.0, help='[s] before the start')
    ap.add_argument('--post',    type=float, default=30.0, help='[s] after the end')
    ap.add_argument('--step',    type=float, default=5.0,  help='[s] between snapshots')
    ap.add_argument('--out',     required=True, help='jsonl fixture to write')
    args = ap.parse_args()

    jobs = json.load(open(args.history))['result']['jobs']
    jobs = sorted(jobs, key=lambda j: j['start_time'])
    idx  = [j['job_id'] for j in jobs].index(args.job)
    job, prev = jobs[idx], (jobs[idx - 1] if idx else None)
    size = (job.get('metadata') or {}).get('size') or 1

    lines = read_log(args.klippy)
    boot, et0, et1 = find_job(lines, job['total_duration'])
    wall  = lambda et: job['start_time'] + (et - et0)
    span  = [l for l in lines if l[1] == boot and l[2] is not None
             and et0 - args.pre <= l[2] <= et1 + args.post]

    errs  = {l[3].split('gcode.CommandError: ', 1)[1] for l in span
             if l[3].startswith('gcode.CommandError: ')}
    cons, stats = [], []
    for n, _, et, txt in span:
        if STAT.match(txt):
            row = {k: (float(r.search(txt).group(1)) if r.search(txt) else None)
                   for k, r in KV.items()}
            stats.append((et, row))
        elif txt in errs:
            cons.append({'message': f'!! {txt}', 'time': wall(et) + 1e-3 * len(cons),
                         'type': 'response'})
        elif txt in INFO:
            cons.append({'message': f'// {txt}', 'time': wall(et) + 1e-3 * len(cons),
                         'type': 'response'})

    final = {'complete': 'complete', 'completed': 'complete'}.get(job['status'], job['status'])
    keep  = ('job_id', 'filename', 'status', 'start_time', 'end_time', 'print_duration',
             'total_duration', 'filament_used')
    rec   = lambda j, **kw: dict({k: j.get(k) for k in keep},
                                 estimated_time=(j.get('metadata') or {}).get('estimated_time'), **kw)

    out = [{'comment': f'rebuilt by make_fixture.py from klippy.log (Stats lines, error and '
                       f'respond_info lines) and history job {args.job}; webhooks ready and '
                       f'filament present throughout, as the log shows no other state'}]
    t, sent = wall(et0 - args.pre), 0
    while t <= wall(et1 + args.post):
        et   = et0 + (t - job['start_time'])
        row  = max((s for s in stats if s[0] <= et), key=lambda s: s[0], default=stats[0])[1]
        live = et0 <= et < et1
        done = et >= et1
        pos  = int(row['sd_pos'] or 0) if (live or done) else 0
        ps   = {'state'   : 'printing' if live else (final if done else 'standby'),
                'filename': job['filename'] if (live or done) else (prev or {}).get('filename', ''),
                'message' : ''}
        if done and job['status'] == 'error' and errs:
            ps['message'] = sorted(errs)[0]
        status = {
            'webhooks'      : {'state': 'ready', 'state_message': 'Printer is ready'},
            'print_stats'   : ps,
            'virtual_sdcard': {'file_position': pos, 'progress': pos / size, 'is_active': live},
            'extruder'      : {'temperature': row['ext_temp'], 'target': row['ext_target']},
            'heater_bed'    : {'temperature': row['bed_temp'], 'target': row['bed_target']},
            'filament_switch_sensor filament_sensor': {'filament_detected': True, 'enabled': True},
        }
        new  = [c for c in cons[sent:] if c['time'] <= t]
        sent += len(new)
        if live:
            jrec = rec(job, status='in_progress', end_time=None)
        elif done:
            jrec = rec(job)
        else:
            jrec = rec(prev) if prev else None
        out.append({'t': round(t, 3), 'ok': True, 'err': None, 'klippy': 'ready',
                    'status': status, 'console': new, 'job': jrec})
        t += args.step

    with open(args.out, 'w') as f:
        for s in out:
            f.write(json.dumps(s) + '\n')
    print(f'{args.out}: {len(out) - 1} snapshots, {len(cons)} console lines, '
          f'start eventtime {et0:.1f}, end {et1:.1f}')


if __name__ == '__main__':
    main()
