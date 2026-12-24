#!/usr/bin/env python3
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Score timelapse frames with Obico's failure-detection model api and replay
Obico's own warn and pause rule over them. The api only fetches images by
url, so the frames are served over http, from this host or (--bind '') from
inside the api container when a host firewall drops container traffic.
Per frame: score p = sum of box confidences. Over the print: Obico's smoothed
score and rolling means (FD_1ST_GEN_PARAMS in backend/config/settings.py,
rule in backend/lib/prediction.py), with sensitivity 1.0, a new camera, and
one frame per layer standing in for one snapshot every 10 s.
'''
import argparse
import csv
import functools
import http.server
import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request

PARAMS = {
    'EWM_SPAN'                   : 12,
    'ROLLING_WIN_SHORT'          : 310,
    'ROLLING_WIN_LONG'           : 7200,
    'THRESHOLD_LOW'              : 0.38,
    'THRESHOLD_HIGH'             : 0.78,
    'INIT_SAFE_FRAME_NUM'        : 30,
    'ROLLING_MEAN_SHORT_MULTIPLE': 3.8,
    'ESCALATING_FACTOR'          : 1.75,
}


def rng(text):
    '''
    Args:
        text (str): inclusive range such as 1-256

    Returns:
        range: the layers in it.
    '''
    a, b = (int(x) for x in text.split('-'))
    return range(a, b + 1)


def serve(root, host, port):
    '''
    Serve a folder over http in a background thread.

    Args:
        root (str): folder to serve
        host (str): address to bind
        port (int): port to bind

    Returns:
        ThreadingHTTPServer: the running server.
    '''
    quiet = type('quiet', (http.server.SimpleHTTPRequestHandler,), {'log_message': lambda *a: None})
    srv   = http.server.ThreadingHTTPServer((host, port), functools.partial(quiet, directory=root))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def detect(api, url):
    '''
    Ask the model api about one image.

    Args:
        api (str): model api base url
        url (str): image url as the api container sees it

    Returns:
        list: [label, confidence, [cx, cy, w, h]] detections.
    '''
    q = urllib.parse.urlencode({'img': url})
    with urllib.request.urlopen(f'{api}/p/?{q}', timeout=60) as r:
        return json.load(r)['detections']


def is_failing(ewm, short, long_, n, sens, factor):
    '''
    Obico's decision for one snapshot (backend/lib/prediction.py is_failing).

    Args:
        ewm    (float): smoothed score
        short  (float): rolling mean over this print
        long_  (float): rolling mean over the camera's life
        n      (int):   frames seen in this print
        sens   (float): detective sensitivity
        factor (float): 1 for a warning, ESCALATING_FACTOR for a pause

    Returns:
        bool: the print looks like it is failing.
    '''
    p = PARAMS
    if n < p['INIT_SAFE_FRAME_NUM']:
        return False
    adj = (ewm - long_) * sens / factor
    if adj < p['THRESHOLD_LOW']:
        return False
    if adj > p['THRESHOLD_HIGH']:
        return True
    return adj > (short - long_) * p['ROLLING_MEAN_SHORT_MULTIPLE']


def stats(rows, layers):
    '''
    Args:
        rows   (list):  per-frame rows
        layers (range): layers to summarize

    Returns:
        str: count, mean and max score, frames with any box.
    '''
    sel = [r for r in rows if r['layer'] in layers]
    if not sel:
        return 'no frames'
    ps  = [r['p'] for r in sel]
    hit = sum(1 for r in sel if r['boxes'])
    return (f'{len(sel)} frames, mean score {sum(ps) / len(ps):.3f}, max {max(ps):.3f}, '
            f'{hit} with at least one box')


def main():
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument('--frames', required=True, help='folder of layer_NNNN.jpg frames')
    ap.add_argument('--api',    default='http://127.0.0.1:3333', help='model api as this host sees it')
    ap.add_argument('--bind',   default='172.17.0.1',
                    help='address to serve the frames on; empty when they are served elsewhere')
    ap.add_argument('--seen',   default='host.docker.internal', help='this host as the api container sees it')
    ap.add_argument('--port',   type=int, default=8765)
    ap.add_argument('--clean',  default='1-256', help='layers known clean')
    ap.add_argument('--fail',   default='291-587', help='layers known failed')
    ap.add_argument('--sens',   type=float, default=1.0, help='Obico detective sensitivity')
    ap.add_argument('--out',    required=True, help='csv of per-frame scores')
    args = ap.parse_args()

    names = sorted(f for f in os.listdir(args.frames) if re.match(r'layer_\d+\.jpg$', f))
    srv   = serve(args.frames, args.bind, args.port) if args.bind else None
    alpha = 2 / (PARAMS['EWM_SPAN'] + 1)
    ewm = short = long_ = 0.0
    rows, warn1, pause1, t0 = [], None, None, time.time()
    try:
        for n, name in enumerate(names):
            layer = int(re.findall(r'\d+', name)[0])
            det   = detect(args.api, f'http://{args.seen}:{args.port}/{name}')
            p     = sum(d[1] for d in det)
            ewm   = p * alpha + ewm * (1 - alpha)
            short = short + (p - short) / float(min(PARAMS['ROLLING_WIN_SHORT'], n + 1))
            long_ = long_ + (p - long_) / float(min(PARAMS['ROLLING_WIN_LONG'], n + 1))
            pause = is_failing(ewm, short, long_, n + 1, args.sens, PARAMS['ESCALATING_FACTOR'])
            warn  = pause or is_failing(ewm, short, long_, n + 1, args.sens, 1)
            warn1  = warn1  or (layer if warn else None)
            pause1 = pause1 or (layer if pause else None)
            rows.append({'layer': layer, 'p': round(p, 4), 'boxes': len(det),
                         'max_conf': round(max((d[1] for d in det), default=0), 4),
                         'ewm': round(ewm, 4), 'warn': int(warn), 'pause': int(pause)})
    finally:
        if srv:
            srv.shutdown()

    with open(args.out, 'w', newline='') as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0]))
        wr.writeheader()
        wr.writerows(rows)
    dt = (time.time() - t0) / max(1, len(rows))
    print(f'{len(rows)} frames scored, {dt:.2f} s per frame, csv: {args.out}')
    print(f'clean  layers {args.clean}: {stats(rows, rng(args.clean))}')
    print(f'failed layers {args.fail}: {stats(rows, rng(args.fail))}')
    print(f'first warning at layer {warn1}, first pause at layer {pause1} (sensitivity {args.sens})')


if __name__ == '__main__':
    main()
