## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
The way out of a tower, checked from the tower's axis: every piece with a tower that marbles drop into
calls this from its build and reports the numbers.

A marble lands on the inlet floor at the tower's axis and rolls down the middle of that floor, out through
the window in the wall and on along the track. Two numbers say whether that way is clear:

    entry_side      [mm] the track's line to the left of the floor's line, at the bore wall and at the
                    tower's outside. 0 when floor, window and track are one line.
    entry_hits_mm3  [mm3] of the piece inside balls a little bigger than the marble, rolled down the
                    middle of the floor from the axis to beyond the tower's outside. 0 when nothing is in
                    the marble's way: no step up in the floor, no tooth, no wall corner.

The floor's line is straight, from the axis along the way the track points where it leaves the bore
(heading). The floor's height along that line is given by the piece: floor() is the one of drain.inlet
followed by a track at one slope; a piece with another floor passes its own heights.

Usage, in a piece's build:
    info.update(entry.check(m, xy, tg, z_w, rise, slope, rm))
'''
import numpy as np
from manifold3d import Manifold

from parts import union, POST_OD, POST_ID

R_POST, R_BORE = POST_OD / 2, POST_ID / 2


def heading(xy, tg, axis=(0.0, 0.0)):
    '''
    The way the line points where it leaves the bore.

    Args:
        xy   (ndarray): [mm] the line seen from above, from the tower's axis on
        tg   (ndarray): unit tangents of the line
        axis (tuple):   [mm] the tower's axis

    Returns:
        float: [deg] heading
    '''
    ia = int(np.argmax(np.linalg.norm(xy - np.asarray(axis), axis=1) > R_BORE))
    return float(np.degrees(np.arctan2(tg[ia][1], tg[ia][0])))


def side(xy, hd, axis=(0.0, 0.0)):
    '''
    The line beside the floor's line: how far to its left the line is at the bore wall and at the tower's
    outside.

    Args:
        xy   (ndarray): [mm] the line seen from above, from the tower's axis on
        hd   (float):   [deg] the way the floor points
        axis (tuple):   [mm] the tower's axis

    Returns:
        list: [mm] at the bore wall, at the tower's outside
    '''
    q    = xy - np.asarray(axis)
    da   = np.linalg.norm(q, axis=1)
    left = np.array((-np.sin(np.radians(hd)), np.cos(np.radians(hd))))
    return [round(float(q[int(np.argmax(da > r))] @ left), 2) for r in (R_BORE, R_POST)]


def floor(d, z_w, rise, slope):
    '''
    Height of the floor down its middle: the inlet floor of drain.inlet inside the bore, a track at one
    slope outside it.

    Args:
        d     (ndarray): [mm] distance from the tower's axis along the floor's line
        z_w   (float):   [mm] floor at the window
        rise  (float):   [mm] rise of the inlet floor to the back
        slope (float):   [rad] slope of the track

    Returns:
        ndarray: [mm] floor height at d
    '''
    return np.where(d < R_BORE, z_w + rise * ((R_BORE - d) / (2 * R_BORE)) ** 2, z_w - (d - R_BORE) * np.tan(slope))


def way_in(m, hd, d, zf, rm, axis=(0.0, 0.0), more=0.3, lift=0.2):
    '''
    What a marble touches on its way out of the tower: balls more mm bigger than the marble, lift mm over
    the floor, down the middle of the floor.

    Args:
        m    (Manifold): the piece
        hd   (float):    [deg] the way the floor points
        d    (ndarray):  [mm] distances from the tower's axis along the floor's line
        zf   (ndarray):  [mm] floor height at d
        rm   (float):    [mm] marble radius
        axis (tuple):    [mm] the tower's axis

    Returns:
        float: [mm3] of the piece inside the balls
    '''
    b    = np.arctan(-np.gradient(zf, d))
    r    = rm + more
    c    = np.c_[d + (r + lift) * np.sin(b), 0 * d, zf + (r + lift) * np.cos(b)]
    ball = union([Manifold.sphere(r, 48).translate(tuple(float(v) for v in q)) for q in c])
    ball = ball.rotate((0, 0, hd)).translate((float(axis[0]), float(axis[1]), 0.0))
    return float((m ^ ball).volume())


def check(m, xy, tg, z_w, rise, slope, rm, axis=(0.0, 0.0), reach=2.0, ds=0.5, zf=None):
    '''
    Both numbers for a tower with the inlet floor of drain.inlet (or, with zf, a floor of the piece's own).

    Args:
        m     (Manifold): the piece
        xy    (ndarray):  [mm] the track's line seen from above, from the tower's axis on
        tg    (ndarray):  unit tangents of the line
        z_w   (float):    [mm] floor at the window
        rise  (float):    [mm] rise of the inlet floor to the back
        slope (float):    [rad] slope of the track
        rm    (float):    [mm] marble radius
        axis  (tuple):    [mm] the tower's axis
        reach (float):    [mm] how far beyond the tower's outside the balls go
        zf    (callable): floor height at distances d from the axis, in place of floor()

    Returns:
        dict: heading_out [deg], entry_side [mm, mm], entry_hits_mm3
    '''
    hd   = heading(xy, tg, axis)
    d    = np.arange(0.0, R_POST + reach + ds / 2, ds)
    z    = zf(d) if zf is not None else floor(d, z_w, rise, slope)
    return dict(heading_out=round(hd, 1), entry_side=side(xy, hd, axis),
                entry_hits_mm3=round(way_in(m, hd, d, z, rm, axis), 2))
