#!/usr/bin/env python3
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
##############################################################################
## sensor_log.py: log every change of the SV06 ACE filament sensor during a
## print, read-only. Subscribes to Moonraker over its websocket, writes one
## line per sensor change, print-state change or Klipper restart, a heartbeat
## line every few minutes, and a summary when the print ends.
##
## Sends no G-code and changes nothing on the printer, so it is safe to run
## during a print. Klipper reports status changes every 0.25 s, so a blip
## shorter than that can be missed. The sensor state still updates while the
## sensor is disabled (SET_FILAMENT_SENSOR ENABLE=0); only the pause is off.
##
## usage: python sensor_log.py [--host IP:PORT] [--out FILE] [--heartbeat S]
##        needs websocket-client (conda base env has it)
##############################################################################
import argparse, json, os, sys, time
import websocket

here   = os.path.dirname(os.path.abspath(__file__))
sensor = 'filament_switch_sensor filament_sensor'
done   = ('complete', 'cancelled', 'error')

def default_host():
    '''
    Read the printer API address from sv06_host.txt at the repo root.

    Returns:
        str: host:port of Moonraker.
    '''
    with open(os.path.join(here, '..', '..', 'sv06_host.txt')) as f:
        return f.read().strip()

def stamp():
    '''
    Local wall-clock time with zone, for log lines.

    Returns:
        str: e.g. 2026-12-02 22:10:03 MST.
    '''
    return time.strftime('%Y-%m-%d %H:%M:%S %Z')

def merge(state, diff):
    '''
    Fold a Moonraker status diff into the cached state, one level deep.

    Args:
        state (dict): cached status by object name
        diff  (dict): changed fields by object name

    Returns:
        dict: the updated state.
    '''
    for obj, fields in diff.items():
        state.setdefault(obj, {}).update(fields)
    return state

def describe(state):
    '''
    One-line summary of the sensor and print state.

    Args:
        state (dict): cached status by object name

    Returns:
        str: sensor flags, print state, layer and progress.
    '''
    sen  = state.get(sensor, {})
    pst  = state.get('print_stats', {})
    info = pst.get('info') or {}
    prog = 100 * state.get('display_status', {}).get('progress', 0.0)
    return 'detected=%s enabled=%s  state=%s layer=%s/%s progress=%.1f%%' % (
        int(bool(sen.get('filament_detected'))), int(bool(sen.get('enabled'))),
        pst.get('state'), info.get('current_layer'), info.get('total_layer'), prog)

class sensor_logger:
    '''
    Websocket client that writes sensor and print-state changes to a file.

    Args:
        host      (str):   Moonraker host:port
        out       (str):   log file path
        heartbeat (float): seconds between alive lines
    '''
    def __init__(self, host, out, heartbeat):
        self.url       = 'ws://%s/websocket' % host
        self.out       = out
        self.heartbeat = heartbeat
        self.state     = {}
        self.events    = []      # [(time, detected)] sensor changes
        self.lost_at   = None    # [s] epoch of first missing sensor reading
        self.started   = False   # true once a print was seen running

    def write(self, msg):
        '''Append one stamped line to the log and echo it.'''
        line = '%s  %s' % (stamp(), msg)
        with open(self.out, 'a') as f:
            f.write(line + '\n')
        print(line, flush=True)

    def subscribe(self, ws):
        '''Subscribe to the sensor and print state; return the full status.'''
        req = {'jsonrpc': '2.0', 'method': 'printer.objects.subscribe', 'id': 1,
               'params': {'objects': {sensor: None, 'print_stats': ['state', 'filename', 'info'],
                                      'display_status': ['progress']}}}
        ws.send(json.dumps(req))
        while True:
            msg = json.loads(ws.recv())
            if msg.get('id') == 1:
                return msg['result']['status']

    def note(self, diff):
        '''Log what changed in one status diff.'''
        prev_det = self.state.get(sensor, {}).get('filament_detected')
        prev_pst = self.state.get('print_stats', {}).get('state')
        merge(self.state, diff)
        det = self.state.get(sensor, {}).get('filament_detected')
        pst = self.state.get('print_stats', {}).get('state')
        if det is not None and det != prev_det:
            tag = 'SENSOR: filament NOT detected' if not det else 'sensor: filament detected'
            if prev_det is not None or not det:
                self.events.append((time.time(), det))
            self.lost_at = time.time() if not det else None
            self.write('%-30s %s' % (tag, describe(self.state)))
        if pst != prev_pst:
            self.started = self.started or pst in ('printing', 'paused')
            self.write('%-30s %s' % ('print state: %s' % pst, describe(self.state)))

    def summary(self):
        '''Write the count and total time of not-detected readings.'''
        lost = [t for t, d in self.events if not d]
        self.write('SUMMARY: %d not-detected events%s' % (
            len(lost), ''.join('\n    %s' % time.strftime('%H:%M:%S', time.localtime(t)) for t in lost)))

    def run(self):
        '''Log until the print ends; reconnect when the socket drops.'''
        self.write('logger start, %s, heartbeat %g s' % (self.url, self.heartbeat))
        while True:
            try:
                ws = websocket.create_connection(self.url, timeout=10)
                full = self.subscribe(ws)
                if self.state:
                    self.write('reconnected')
                self.note(full)
                ws.settimeout(self.heartbeat)
                beat = time.time()
                while True:
                    try:
                        msg = json.loads(ws.recv())
                    except websocket.WebSocketTimeoutException:
                        msg = {}
                    if time.time() - beat >= self.heartbeat:
                        beat = time.time()
                        self.write('%-30s %s' % ('alive', describe(self.state)))
                    meth = msg.get('method')
                    if meth == 'notify_status_update':
                        self.note(msg['params'][0])
                    elif meth in ('notify_klippy_disconnected', 'notify_klippy_shutdown'):
                        self.write('KLIPPER: %s' % meth)
                    elif meth == 'notify_klippy_ready':
                        self.write('KLIPPER: ready, resubscribing')
                        self.note(self.subscribe(ws))
                    if self.started and self.state.get('print_stats', {}).get('state') in done:
                        self.summary()
                        return 0
            except (OSError, websocket.WebSocketException) as err:
                self.write('connection lost (%s), retrying in 10 s' % err)
                time.sleep(10)

if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='read-only filament sensor logger for one print')
    ap.add_argument('--host',      default=None,  help='Moonraker host:port (default sv06_host.txt)')
    ap.add_argument('--out',       default=None,  help='log file (default sensor_<start time>.log here)')
    ap.add_argument('--heartbeat', default=300.0, type=float, help='[s] seconds between alive lines')
    arg = ap.parse_args()
    out = arg.out or os.path.join(here, time.strftime('sensor_%Y-%m-%d_%H%M.log'))
    sys.exit(sensor_logger(arg.host or default_host(), out, arg.heartbeat).run())
