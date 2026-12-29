## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
checks before slicing: closed solids, one body, clearances between the parts
as printed, and each leg hinge swept from 60 degrees up to 90 degrees down.

usage: python check.py [--config config.json]
'''
import argparse

import numpy as np

import planter as pl


def turn_about_hinge(part, y_ax, z_ax, deg):
    '''
    Rotate a part about a hinge axis parallel to x through (y_ax, z_ax).
    '''
    return part.translate((0, -y_ax, -z_ax)).rotate((deg, 0, 0)).translate((0, y_ax, z_ax))


def rest_gaps(parts):
    '''
    Print the smallest gap between every pair of parts closer than 3 mm, and return the smallest.
    '''
    named = [('body', parts['body'])] + [(f'leg{i}', leg) for i, leg in enumerate(parts['legs'])]
    least = 9.0
    for i in range(len(named)):
        for j in range(i + 1, len(named)):
            gap = named[i][1].min_gap(named[j][1], 3.0)
            if gap < 3.0:
                print(f'rest gap {named[i][0]} - {named[j][0]}: {gap:.3f}')
                least = min(least, gap)
    return least


def sweep_hinges(par, parts):
    '''
    Swing each hinge through its range and print the gap and overlap at the ends and wherever it gets tight.
    '''
    body, legs = parts['body'], parts['legs']
    for side, base in ((-1, 0), (1, 3)):
        lnk    = legs[base:base + 3]
        hinges = [(par['hip_y'], body, lnk), (par['hip_y'] - par['pitch'], lnk[0], lnk[1:]),
                  (par['hip_y'] - 2 * par['pitch'], lnk[1], lnk[2:])]
        for num, (y_ax, parent, chain) in enumerate(hinges):
            for deg in list(range(-60, 0, 10)) + list(range(0, 91, 5)):
                moved = [turn_about_hinge(part, y_ax, par['za'], deg) for part in chain]
                gap   = min(parent.min_gap(part, 2.0) for part in moved)
                if deg in (-60, -30, 0, 45, 85, 90) or gap < 0.3:
                    over = sum((parent ^ part).volume() for part in moved)
                    print(f'  leg {side:+d} hinge {num} at {deg:+4d} deg: min gap {gap:.3f}, overlap {over:.3f} mm3')


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument('--config', default=None, help='config file (default config.json beside this script)')
    arg = arg.parse_args()
    par   = pl.load_par(arg.config)
    parts = pl.build(par)
    pl.report(par, parts)
    assert len(parts['body'].decompose()) == 1, 'the body is in more than one piece'
    least = rest_gaps(parts)
    assert least > 0.35, 'parts closer than 0.35 mm as printed'
    sweep_hinges(par, parts)
    print('done')


if __name__ == '__main__':
    main()
