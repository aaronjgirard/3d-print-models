#!/usr/bin/env python
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Build an Orca project of the tree, its star and negative volumes that clear
the lowest needles over the legs and around the hip hinges, so no needle
crosses or droops onto a hinge. The arms are left alone: their sleeve climbs
through the needles to the pot, and a cut there frees the hands. The wedges
are given in the 1x frame of the long-leg tree (extend_legs.py on
InfinaPrint's model, rebuilt in memory) and scaled with the model.

    python slice/build_3mf.py --model tree-with-legs-long-x1.5.stl --scale 1.5
'''
import argparse
import os
import re
import subprocess
import sys
import zipfile
import numpy as np
import manifold3d as mf
import trimesh
from shapely.affinity import translate
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from extend_legs import extend_legs  # noqa: E402

ORCA = '/Applications/OrcaSlicer.app/Contents/MacOS/OrcaSlicer'

## wedges around the pot centre over each leg, 1x frame of the long-leg tree:
## [a0, a1] [deg], rmax, ymin, ymax, zmin, zmax [mm]. The needles point out from
## the trunk, so a wedge takes each one whole from the pot out and leaves no
## loose tips (a box with straight sides cut needles in two). ymax stops at the
## pot front. zmin is the lowest needle (4.93); the leg links (top 5.54) are
## kept out of the cut by their own outline, so only needles and the top 0.6 mm
## of the pot-side hip knuckle are removed.
CENTER = (34.64, 76.15)         # [mm] pot centre
WEDGES = {
    'legs_left' : [-128.0, -95.5, 45.0, 40.0, 59.0, 4.9, 7.6],
    'legs_right': [ -84.5, -52.0, 45.0, 40.0, 59.0, 4.9, 7.6],
}
LINK_FACES = [2972, 1691]       # lowest free link of each leg
FOOT_FACES = [5135, 6223]       # feet
FOOT_YMAX  = 8.4                # [mm] slivers below this y move with the feet
PITCH      = 7.87               # [mm] hinge pitch along y
LINK_TOP   = 5.54               # [mm] top of the leg links
SEC_Z      = 5.2                # [mm] height of the link outline


def link_keep(model, link_faces, pitch, sec_z, zlo, ztop):
    '''
    Prisms of the two upper links of each leg (the free link and its copy
    one pitch up, which matches the link fused to the tree), to be kept out
    of the cut.

    Args:
        model      (Trimesh): 1x tree with the extended legs
        link_faces (list) : face counts of the free links
        pitch      (float): [mm] hinge pitch along y
        sec_z      (float): [mm] height of the outline section
        zlo, ztop  (float): [mm] prism bottom and top

    Returns:
        Manifold: the keep prisms.
    '''
    bodies = model.split(only_watertight=False)
    polys  = []
    for b in bodies:
        if len(b.faces) not in link_faces:
            continue
        sec = b.section(plane_origin=[0, 0, sec_z], plane_normal=[0, 0, 1])
        pl, to3 = sec.to_2D(to_2D=np.eye(4))
        for pg in pl.polygons_full:
            polys += [pg, translate(pg, 0, pitch)]
    keep = orient(unary_union(polys).buffer(0), 1.0)
    keep = [keep] if keep.geom_type == 'Polygon' else list(keep.geoms)
    rings = [np.asarray(orient(g, 1.0).exterior.coords)[:-1] for g in keep]
    return mf.CrossSection(rings).extrude(ztop - zlo).translate([0, 0, zlo])


def cut_mesh(wedges, center, keep, scale):
    '''
    Keep-out wedges minus the keep prisms, scaled about the origin.

    Args:
        wedges (dict)    : name -> [a0, a1, rmax, ymin, ymax, zmin, zmax]
        center (tuple)   : [mm] x, y of the wedge apex
        keep   (Manifold): solids to leave in place
        scale  (float)   : uniform scale of the model

    Returns:
        Trimesh: the cut.
    '''
    cut = None
    for a0, a1, rmax, ymin, ymax, zmin, zmax in wedges.values():
        ang  = np.radians(np.linspace(a0, a1, 33))
        pie  = Polygon([center] + [(center[0] + rmax * np.cos(t), center[1] + rmax * np.sin(t)) for t in ang])
        band = Polygon([(-1e3, ymin), (1e3, ymin), (1e3, ymax), (-1e3, ymax)])
        sec  = orient(pie.intersection(band), 1.0)
        w    = mf.CrossSection([np.asarray(sec.exterior.coords)[:-1]]).extrude(zmax - zmin).translate([0, 0, zmin])
        cut  = w if cut is None else cut + w
    cut = (cut - keep).scale([scale] * 3)
    m   = cut.to_mesh()
    return trimesh.Trimesh(m.vert_properties[:, :3], m.tri_verts)


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]


def assemble(orca, model, cut, star, settings, work, name, center):
    '''
    Let Orca assemble model, cut and star as parts of one object, mark the
    cut as a negative volume, name the star part and move the object to the
    bed center.

    Returns:
        str: path of the project 3MF.
    '''
    os.makedirs(work, exist_ok=True)
    run([orca, '--assemble', '--arrange', '0', '--outputdir', work,
         '--export-3mf', 'assembled.3mf'] + settings + [model, cut, star])
    src = os.path.join(work, 'assembled.3mf')
    dst = os.path.join(work, f'{name}.3mf')
    cname = os.path.basename(cut)
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == 'Metadata/model_settings.config':
                s   = data.decode()
                pat = rf'<part id="(\d+)" subtype="normal_part">(\s*)<metadata key="name" value="{re.escape(cname)}"/>'
                assert re.search(pat, s), 'cut part not found'
                s   = re.sub(pat, r'<part id="\1" subtype="negative_part">\2<metadata key="name" value="needle clearance"/>', s)
                s   = s.replace(f'value="{os.path.basename(star)}"/>', 'value="star"/>')
                data = s.encode()
            if item.filename == '3D/3dmodel.model':
                s    = data.decode()
                mid  = trimesh.load(model).bounds.mean(axis=0)
                dx   = center[0] - mid[0]
                dy   = center[1] - mid[1]
                pat  = r'(<item objectid="\d+"[^>]*transform="1 0 0 0 1 0 0 0 1) 0 0 0"'
                assert re.search(pat, s), 'build item not found'
                s    = re.sub(pat, rf'\1 {dx:.4f} {dy:.4f} 0"', s)
                data = s.encode()
            zout.writestr(item, data)
    return dst


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model', default='tree-with-legs-long-x1.5.stl')
    p.add_argument('--orig',  default='tree-with-legs.stl', help='InfinaPrint model, for the link outlines')
    p.add_argument('--nadd',  type=int, default=4, help='links added per leg, as in extend_legs.py')
    p.add_argument('--star',  default='star_x1.5.stl', help='made by make_star.py')
    p.add_argument('--scale', type=float, default=1.5)
    p.add_argument('--name',  default='tree-with-legs-long-x1.5_cleared')
    p.add_argument('--work',  default=os.path.join(here, 'work'))
    p.add_argument('--orca',  default=ORCA)
    p.add_argument('--center', type=float, nargs=2, default=[110.0, 110.0], help='[mm] bed center')
    a = p.parse_args()
    settings = ['--load-settings', f'{here}/printer.json;{here}/process.json',
                '--load-filaments', f'{here}/filament.json']
    os.makedirs(a.work, exist_ok=True)
    cut  = os.path.join(a.work, 'needle_clearance.stl')
    long = extend_legs(trimesh.load(a.orig), a.nadd, PITCH, LINK_FACES, FOOT_FACES, FOOT_YMAX)
    keep = link_keep(long, LINK_FACES, PITCH, SEC_Z, WEDGES['legs_left'][5] - 0.05, LINK_TOP)
    cut_mesh(WEDGES, CENTER, keep, a.scale).export(cut)
    proj = assemble(a.orca, os.path.abspath(a.model), cut, os.path.abspath(a.star), settings, a.work, a.name, a.center)
    print(proj)


if __name__ == '__main__':
    main()
