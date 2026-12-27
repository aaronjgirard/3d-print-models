## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Lay pieces out on the bed for one OrcaSlicer plate ("plates" in config/project.json).

Each item is a piece's STL turned rot deg about z and moved so the middle of its plan
bounding box sits at "at" on the bed. The placed STLs are written with the layout baked in, then
OrcaSlicer turns them into a project (3MF) without moving them, and each item's "settings" are set on
its object there (per-object settings, such as its own brim width). Checks: every footprint plus its
brim, and every keep circle (a support tree, its own brim included), stays margin inside the bed and
gap from the others. Slice the project with cli_slice/slice.sh and --arrange 0.

A plate with a "base" starts from that Orca project (a piece with its support blockers and enforcers,
from src/post_supports.py), unmoved and with the presets in its folder; the items are added as objects
of their own. The base is not in the footprint checks: check the sliced G-code with src/plate_gcode.py.

Usage:
    python src/plate.py --plate plinko_2tube_tubes [--out DIR] [--presets DIR] [--orca PATH] [--stl-only]
'''
import argparse
import os
import re
import shutil
import subprocess
import sys
import zipfile

import numpy as np
import trimesh
from trimesh.path.polygons import projected
from shapely.geometry import MultiPoint, Point, box as sbox
from shapely.ops import unary_union

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from project import load_cfg, stl_path, root


def place(t, rot, at):
    '''
    Turn a mesh rot deg about z and move the middle of its plan bounding box to at.

    Returns:
        tuple: placed mesh, 4x4 transform
    '''
    m = trimesh.transformations.rotation_matrix(np.radians(rot), (0, 0, 1))
    r = t.copy().apply_transform(m)
    c = (r.bounds[0, :2] + r.bounds[1, :2]) / 2
    s = trimesh.transformations.translation_matrix((at[0] - c[0], at[1] - c[1], -r.bounds[0, 2]))
    return r.apply_transform(s), s @ m


def footprint(t, keep, tf, br):
    '''
    Plan outline of a placed mesh grown by the brim, plus its keep circles.
    '''
    try:
        fp = [projected(t, normal=[0, 0, 1]).buffer(br)]
    except Exception:
        ## a plan outline that will not union (a track that passes over itself): its hull is on the safe side
        fp = [MultiPoint(t.vertices[:, :2]).convex_hull.buffer(br)]
    for x, y, r in keep:
        p = tf @ np.array([x, y, 0.0, 1.0])
        fp.append(Point(p[0], p[1]).buffer(r))
    return unary_union(fp)


def orca_project(orca, presets, stls, settings, dst, lic):
    '''
    Orca project of the placed STLs, with per-object settings and the project licence added.

    Args:
        orca     (str): OrcaSlicer binary
        presets  (str): folder with printer.json, process.json and filament.json
        stls     (list): placed STL paths, in plate order
        settings (dict): STL base name -> {key: value} set on that object
        dst      (str): project to write
        lic      (str): project License field
    '''
    work = dst + '.work'
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    cmd = [orca, '--arrange', '0', '--outputdir', work,
           '--load-settings', f'{presets}/printer.json;{presets}/process.json',
           '--load-filaments', f'{presets}/filament.json', '--export-3mf', 'plate.3mf'] + stls
    r = subprocess.run(cmd, capture_output=True, text=True)
    assert r.returncode == 0, (r.stdout + r.stderr)[-2000:]
    with zipfile.ZipFile(os.path.join(work, 'plate.3mf')) as zin, zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED) as zout:
        for it in zin.infolist():
            data = zin.read(it.filename)
            if it.filename == 'Metadata/model_settings.config':
                s = data.decode()
                for nm, kv in settings.items():
                    m = re.search(r'<object id="\d+"[^>]*>\n(\s*)<metadata key="name" value="' + re.escape(nm) +
                                  r'\.stl"/>\n\s*<metadata key="extruder" value="\d+"/>\n', s)
                    assert m, f'object {nm} not in the project'
                    s = s[:m.end()] + ''.join(f'{m.group(1)}<metadata key="{k}" value="{v}"/>\n' for k, v in kv.items()) + s[m.end():]
                data = s.encode()
            if it.filename == '3D/3dmodel.model':
                data = data.replace(b'<metadata name="License"></metadata>', f'<metadata name="License">{lic}</metadata>'.encode(), 1)
            zout.writestr(it, data)
    shutil.rmtree(work)


def main():
    cfg  = load_cfg()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--plate', default='plinko_2tube_tubes')
    ap.add_argument('--out'     , default=None)                    # placed STLs, default the stl folder in the plate's dir
    ap.add_argument('--presets' , default=None)                    # default the plate's dir in the config
    ap.add_argument('--orca'    , default='/Applications/OrcaSlicer.app/Contents/MacOS/OrcaSlicer')
    ap.add_argument('--stl-only', action='store_true')             # no Orca project
    ap.add_argument('--license' , default='Apache-2.0')            # project License field
    a = ap.parse_args()
    pl   = cfg['plates'][a.plate]
    pdir = os.path.join(root, pl['dir'])
    out  = a.out or os.path.join(pdir, 'stl')
    os.makedirs(out, exist_ok=True)

    bed, mg, gap, br = pl['bed'], pl['margin'], pl['gap'], pl['brim']
    inside = sbox(mg, mg, bed[0] - mg, bed[1] - mg)
    fps, ok, stls, sets = [], True, [], {}
    for i, it in enumerate(pl['items']):
        t, tf = place(trimesh.load(stl_path(it['stl'], cfg)), it['rot'], it['at'])
        bw = float(it.get('settings', {}).get('brim_width', br))
        fp = footprint(t, it.get('keep', []), tf, bw)
        nm = f"{it['stl']}_{i}"
        fn = os.path.join(out, nm + '.stl')
        t.export(fn)
        stls.append(fn)
        if it.get('settings'):
            sets[nm] = it['settings']
        b  = fp.bounds
        print(f'{nm:24s} plan {b[0]:6.1f} {b[1]:6.1f} to {b[2]:6.1f} {b[3]:6.1f} with a {bw:g} mm brim, height {t.bounds[1][2]:.1f}')
        if not inside.contains(fp):
            print(f'  OUTSIDE the bed less {mg} mm'); ok = False
        for nj, fj in fps:
            d = fp.distance(fj)
            if d < gap:
                print(f'  {d:.1f} mm from {nj} with brims, want {gap}'); ok = False
        fps.append((nm, fp))
    near = min((fp.distance(fj) for k, (n, fp) in enumerate(fps) for n2, fj in fps[k + 1:]), default=float('inf'))
    print(f"wrote {len(fps)} STLs to {out}; closest pair {near:.1f} mm apart with brims; {'checks passed' if ok else 'CHECKS FAILED'}")
    if not ok:
        sys.exit(1)
    if not a.stl_only:
        dst  = os.path.join(pdir, a.plate + '.3mf')
        ## a base project goes in first, as it is, and its folder holds the presets
        base = [os.path.join(root, pl['base'])] if pl.get('base') else []
        orca_project(a.orca, a.presets or (os.path.dirname(base[0]) if base else pdir), base + stls, sets, dst, a.license)
        print('wrote', dst, ''.join(f'; {n}: {kv}' for n, kv in sets.items()))


if __name__ == '__main__':
    main()
