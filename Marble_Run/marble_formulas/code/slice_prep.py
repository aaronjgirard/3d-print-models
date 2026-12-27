#!/usr/bin/env python
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Place a formula piece on the bed and write its slice folder for the repo's
src/post_supports.py: the presets, supports.json (a support blocker over each
post bore, the keel ridge enforcer) and stl/<name>_0.stl, turned to the angle
with the smallest plan square and centred on the bed.

    python code/slice_prep.py --name marble_clover    --levels 2
    python code/slice_prep.py --name marble_butterfly --levels 3
    python ../src/post_supports.py --dir slice/marble_clover --name marble_clover

Default presets (slice/presets): the whirl_l "firm" process (organic trees from the
bed, threshold 30) with the drain funnel's Hyper PLA+ filament (220 C, 18 mm3/s).
'''
import argparse
import json
import os
import shutil

import numpy as np
import trimesh

par = {
    'pitch'   : 47.3,       # [mm] tube pitch, config tube_pitch
    'plug'    : 11.3,       # [mm] plug and shoulder above a post's last level
    'post_x'  : 92.4,       # [mm] posts at (+x, 0) inlet and (-x, 0) outlet, A + B + C
    'block_r' : 17.8,       # [mm] blocker radius, as on trefoil_l and whirl_l
    'centre'  : 110.0,      # [mm] bed centre, x and y
}


def best_angle(t, step=0.5):
    '''
    Angle about z (rad) that gives the smallest square plan bounding box.
    '''
    v = t.vertices[:, :2]
    rot = lambda a: v @ np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]])
    return min(np.radians(np.arange(0, 180, step)), key=lambda a: max(np.ptp(rot(a), axis=0)))


def place(t, ang, at):
    '''
    Turn t by ang about z, centre its plan box on at, put it on z = 0.

    Returns:
        tuple: placed mesh, 4x4 transform
    '''
    m = trimesh.transformations.rotation_matrix(ang, (0, 0, 1))
    r = t.copy().apply_transform(m)
    c = (r.bounds[0, :2] + r.bounds[1, :2]) / 2
    s = trimesh.transformations.translation_matrix((at - c[0], at - c[1], -r.bounds[0, 2]))
    return r.apply_transform(s), s @ m


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--name'   , required=True)                       # marble_clover, marble_butterfly
    ap.add_argument('--stl'    , default=None)                        # default <name>.stl here
    ap.add_argument('--levels' , type=int, required=True)             # tube levels of the inlet post
    ap.add_argument('--tall'   , type=int, default=None)              # tubes the inlet post itself is tall, when it starts in the air
    ap.add_argument('--out'    , default='slice')                     # slice folders go in <out>/<name>
    ap.add_argument('--presets', default='slice/presets')             # printer, process, filament json
    ap.add_argument('--angle'  , type=float, default=None)            # [deg] turn, default the smallest square
    ap.add_argument('--set'    , action='append', default=[])         # process key=value over the presets
    ap.add_argument('--creep'  , type=float, default=0.6)             # [mm] keel ridge enforcer threshold
    a = ap.parse_args()

    t   = trimesh.load(a.stl or a.name + '.stl')
    ang = np.radians(a.angle) if a.angle is not None else best_angle(t)
    p, tf = place(t, ang, par['centre'])
    d  = os.path.join(a.out, a.name)
    os.makedirs(os.path.join(d, 'stl'), exist_ok=True)
    p.export(os.path.join(d, 'stl', a.name + '_0.stl'))

    for f in ('printer.json', 'process.json', 'filament.json'):
        shutil.copy(os.path.join(a.presets, f), os.path.join(d, f))
    if a.set:
        pr = json.load(open(os.path.join(d, 'process.json')))
        for kv in a.set:
            k, v = kv.split('=', 1)
            assert k in pr, 'no %s in process.json' % k
            pr[k] = [v] if isinstance(pr[k], list) else v
        json.dump(pr, open(os.path.join(d, 'process.json'), 'w'), indent=4)
    ## model to bed transform, for mapping G-code back onto the track
    json.dump({'angle': float(np.degrees(ang)), 'tf': tf.tolist()}, open(os.path.join(d, 'place.json'), 'w'), indent=4)

    ## the outlet post stands on the bed; so does the inlet post, a.levels tall, unless it is its top a.tall levels only:
    ## then its blocker starts just above its bottom ring, so the tree under that ring is kept (as on the pretzel and the loop)
    z_in  = (a.levels - a.tall) * par['pitch'] + 0.3 if a.tall and a.tall < a.levels else 0.0
    posts = []
    for x, lv, z0 in ((par['post_x'], a.levels, z_in), (-par['post_x'], 1, 0.0)):
        q = tf @ np.array([x, 0.0, 0.0, 1.0])
        posts.append({'xy': [round(float(q[0]), 3), round(float(q[1]), 3)], 'z': [round(z0, 1), round(lv * par['pitch'] + par['plug'], 1)]})
    cfg = {
        '_note'  : 'code/slice_prep.py: %s turned %.1f deg, centred on the bed; blockers over both posts from the bed, '
                   'ridge enforcer as on whirl_l; presets from %s, process changes %s' % (a.name, np.degrees(ang), a.presets, a.set),
        'posts'  : posts,
        'r'      : par['block_r'],
        'ridge'  : {'creep': a.creep, 'grow': 0.8, 'post_r': 19.0, 'min_area': 0.1},
        'license': 'Apache-2.0',
    }
    json.dump(cfg, open(os.path.join(d, 'supports.json'), 'w'), indent=4)
    e = p.extents
    print('%s: turned %.1f deg, %.1f x %.1f x %.1f mm, bounds x %.1f..%.1f y %.1f..%.1f, posts %s'
          % (a.name, np.degrees(ang), e[0], e[1], e[2], p.bounds[0, 0], p.bounds[1, 0], p.bounds[0, 1], p.bounds[1, 1], posts))


if __name__ == '__main__':
    main()
