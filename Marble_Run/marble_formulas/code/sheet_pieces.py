#!/usr/bin/env python
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Two contact sheets of the marble run: the pieces that were printed (the "printed"
list in the repo config) and the ones that were not (the config's pieces not in that
list). One tile per piece, each in its own colour,
all at one scale so sizes compare.

    PYTHONPATH=code python code/sheet_pieces.py
'''
import argparse
import colorsys
import json
import os
import sys

import numpy as np
import trimesh
from PIL import Image, ImageDraw, ImageFont

par = {
    'tile'  : 420,        # [px] tile width
    'label' : 76,         # [px] room for the three label lines
    'ncol'  : 6,          # tiles per row
    'az'    : -60.0,      # [deg] view azimuth
    'el'    : 28.0,       # [deg] view elevation
    'fit'   : 0.92,       # largest piece fills this much of a tile
}

def colours(n):
    '''
    n distinct colours: hues evenly round the wheel, alternate rows darker.
    '''
    return [colorsys.hsv_to_rgb(i / n, 0.62, 0.86 if i % 2 else 0.66) for i in range(n)]


def basis(az, el):
    a, e = np.radians(az), np.radians(el)
    fwd = np.array((np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)))
    rt  = np.array((-np.sin(a), np.cos(a), 0.0))
    return np.stack([rt, np.cross(fwd, rt), fwd])


def shot(r, m, col, B, k, W, H, ss=2):
    '''
    One mesh shaded in col, centred, at k px per mm (render.shot with a fixed scale).
    '''
    import ctypes as C
    w, h = W * ss, H * ss
    p   = m.triangles.reshape(-1, 3) @ B.T
    lo, hi = p.min(0), p.max(0); mid = (lo + hi) / 2
    sx  = (p[:, 0] - mid[0]) * k * ss + w / 2; sy = h / 2 - (p[:, 1] - mid[1]) * k * ss
    V   = np.ascontiguousarray(np.c_[sx, sy, p[:, 2]].reshape(-1, 9))
    L   = np.array((0.35, 0.45, 0.82)); L /= np.linalg.norm(L)
    n   = m.face_normals @ B.T
    sh  = 0.34 + 0.66 * np.clip(n @ L, 0, 1)
    hh  = L + (0, 0, 1); hh /= np.linalg.norm(hh)
    sp  = 0.18 * np.clip(n @ hh, 0, 1) ** 30
    Cc  = np.ascontiguousarray(np.clip(np.outer(sh, col) + sp[:, None], 0, 1), dtype=np.float32)
    img = np.full((h, w, 3), 255, np.uint8); zb = np.full((h, w), -1e18, np.float32)
    r.lib.ras(V.ctypes.data_as(C.c_void_p), Cc.ctypes.data_as(C.c_void_p), len(V), w, h,
              img.ctypes.data_as(C.c_void_p), zb.ctypes.data_as(C.c_void_p))
    return Image.fromarray(img).resize((W, H), Image.LANCZOS)


def sheet(r, items, title, out):
    '''
    items: (path, title, note) per piece. Writes the sheet to out.
    '''
    B = basis(par['az'], par['el'])
    ms = [trimesh.load(p) for p, _, _ in items]
    span = max(np.ptp(m.vertices @ B[:2].T, axis=0).max() for m in ms)
    k  = par['fit'] * par['tile'] / span
    nc = min(par['ncol'], len(items)); nr = int(np.ceil(len(items) / nc))
    T, Lh = par['tile'], par['label']
    img = Image.new('RGB', (nc * T, 70 + nr * (T + Lh)), 'white')
    d   = ImageDraw.Draw(img)
    f1  = ImageFont.truetype('/System/Library/Fonts/Helvetica.ttc', 30)
    f2  = ImageFont.truetype('/System/Library/Fonts/Helvetica.ttc', 15)
    d.text((20, 18), title, fill='black', font=f1)
    for i, ((p, ttl, note), m, col) in enumerate(zip(items, ms, colours(len(items)))):
        x, y = (i % nc) * T, 70 + (i // nc) * (T + Lh)
        img.paste(shot(r, m, col, B, k, T, T), (x, y))
        e = m.extents
        ## a swatch in the piece's colour, the title in black, file and size, the print date
        d.rectangle((x + 8, y + T + 4, x + 22, y + T + 18), fill=tuple(int(255 * c) for c in col))
        d.text((x + 28, y + T + 2), ttl[:46], fill=(0, 0, 0), font=f2)
        d.text((x + 8, y + T + 22), ('%s  %.0f x %.0f x %.0f mm' % (os.path.basename(p), *e))[:50], fill=(80, 80, 80), font=f2)
        d.text((x + 8, y + T + 42), note, fill=(80, 80, 80), font=f2)
    img.save(out)
    print(out, len(items), 'pieces')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--repo', default='..')                           # Marble_Run folder of the repo
    ap.add_argument('--out' , default='pictures')
    a = ap.parse_args()
    sys.path.insert(0, os.path.join(a.repo, 'src'))
    from project import load_cfg, stl_path
    import render as r
    cfg = load_cfg()
    ttl = cfg.get('titles', {})
    pr  = {k: v for k, v in cfg['printed'].items() if k != '_note'}
    def path(k):
        if '/' in k:
            return os.path.join(a.repo, k)
        q = stl_path(k)
        if os.path.exists(q):
            return q
        ## as the catalog does: look for <name>.stl in the piece folders, not in slice output
        for dp, dn, fn in os.walk(a.repo):
            dn[:] = [x for x in dn if x not in ('slice', 'marble_formulas', '.venv', 'preview')]
            if k + '.stl' in fn:
                return os.path.join(dp, k + '.stl')
        raise FileNotFoundError(k)
    name = lambda k: os.path.splitext(os.path.basename(k))[0]
    done = [(path(k), ttl.get(name(k), name(k)), 'printed ' + v) for k, v in sorted(pr.items(), key=lambda q: q[1])]
    todo = [(path(k), ttl.get(k, k), '') for k in cfg['pieces'] if k != '_note' and k not in pr]
    sheet(r, done, 'Marble run: printed pieces (%d), last print dated' % len(done), os.path.join(a.out, 'pieces_printed.png'))
    sheet(r, todo, 'Marble run: pieces not printed yet (%d)' % len(todo), os.path.join(a.out, 'pieces_not_printed.png'))


if __name__ == '__main__':
    main()
