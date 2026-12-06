#!/usr/bin/env python
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Write the tree's flat Orca presets: printer and process from a cli_slice
style, filament from a filament file, with overrides.json applied.
'''
import argparse
import json
import os


def load(path):
    with open(path) as f:
        return json.load(f)


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    cli  = os.path.join(here, '..', '..', 'cli_slice')
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--style', default=os.path.join(cli, 'track_pla'))
    p.add_argument('--fil',   default=os.path.join(cli, 'relief', 'filament_christmas_green.json'))
    p.add_argument('--ovr',   default=os.path.join(here, 'overrides.json'))
    p.add_argument('--out',   default=here)
    a   = p.parse_args()
    ovr = load(a.ovr)
    src = {'printer' : os.path.join(a.style, 'printer.json'),
           'process' : os.path.join(a.style, 'process.json'),
           'filament': a.fil}
    for kind, path in src.items():
        d = load(path)
        d.update(ovr.get(kind, {}))
        with open(os.path.join(a.out, f'{kind}.json'), 'w') as f:
            json.dump(d, f, indent=4)
        print(f'{kind}.json from {os.path.relpath(path, a.out)}')


if __name__ == '__main__':
    main()
