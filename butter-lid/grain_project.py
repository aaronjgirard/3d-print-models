#!/usr/bin/env python
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Build an OrcaSlicer project of one butter-lid part with its tree-ring and
knot-core modifiers (out/stl/<part>.stl, <part>_grain.stl and
<part>_core.stl from butter.py). The OrcaSlicer command line assembles them
as parts of one object, then the grain part is made a modifier that sets a
solid infill angle 1 degree off. Concentric fill ignores the angle, but
Orca fills regions with different settings apart, so each band between
rings gets its own loops and the rings show where the loops meet. The core
part is made a modifier with straight lines along the knot, so the knot
has no tiny loops to lift off the bed. The project is then sliced with
cli_slice/slice.sh, which checks the G-code and opens Orca's preview.
Nothing is sent to the printer.

Usage:
    python grain_project.py [part] [--style track_pla] [--fil filament_wood.json] [--knot-order]
        [--no-slice] [more OrcaSlicer flags]
'''
import argparse
import json
import os
import re
import shutil
import subprocess
import zipfile
from xml.sax.saxutils import quoteattr

import butter

ORCA = '/Applications/OrcaSlicer.app/Contents/MacOS/OrcaSlicer'
HERE = os.path.dirname(os.path.abspath(__file__))
CLI  = os.path.join(HERE, '..', 'cli_slice')

## both regions get these; the modifier also gets a solid infill angle 1 degree off, to keep its fill apart
FILL     = {'bottom_surface_pattern': 'concentric', 'internal_solid_infill_pattern': 'concentric'}
MODIFIER = dict(FILL, solid_infill_direction='46')
## gap fill on the top and bottom surfaces, for the spots the concentric loops cannot reach (off in the preset)
SURFACE  = {'gap_fill_target': 'topbottom'}
## the knot core: straight lines along the knot (direction added per part)
CORE     = {'bottom_surface_pattern': 'monotonic', 'internal_solid_infill_pattern': 'monotonic'}
## wood PLA on the textured PEI plate: a second skirt loop to prime the nozzle, a slower first layer, and brim
## ears on the notch corners (a 3 mm detection length finds the rounded corners; 0.1 mm gap to snap them off)
WOOD     = {'curr_bed_type': 'Textured PEI Plate', 'skirt_loops': '2', 'skirt_speed': '15',
            'initial_layer_speed': '15', 'initial_layer_infill_speed': '15',
            'brim_type': 'brim_ears', 'brim_ears_detection_length': '3', 'brim_object_gap': '0.1', 'brim_width': '5'}


def assemble(part, style, fil, work):
    '''
    Assemble the part and its modifiers into one object with the OrcaSlicer
    command line.

    Args:
        part  (str): part name in out/stl
        style (str): cli_slice style folder
        fil   (str): filament file in the style folder
        work  (str): scratch folder

    Returns:
        str: path of the assembled 3MF
    '''
    pre = os.path.join(CLI, style)
    cmd = [ORCA, '--assemble', '--arrange', '0', '--outputdir', work, '--export-3mf', 'assembled.3mf',
           '--load-settings', '%s/printer.json;%s/process.json' % (pre, pre),
           '--load-filaments', os.path.join(pre, fil),
           ] + [f for f in (os.path.join(HERE, 'out/stl/%s%s.stl' % (part, x)) for x in ('', '_grain', '_core'))
                if os.path.exists(f)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    return os.path.join(work, 'assembled.3mf')


def bed_centre(style):
    '''
    Centre of the printable area of the style's printer preset.

    Args:
        style (str): cli_slice style folder

    Returns:
        tuple: [mm] x and y of the bed centre
    '''
    pts = [[float(v) for v in p.split('x')] for p in json.load(open(os.path.join(CLI, style, 'printer.json')))['printable_area']]
    xs, ys = zip(*pts)
    return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2


def make_modifier(src, dst, part, centre):
    '''
    Copy the assembled 3MF, turning the grain and core parts into modifier
    parts with the MODIFIER and CORE settings, naming the object after the
    part, and moving it to the bed centre (the assembly is left at the bed
    origin).

    Args:
        src    (str)  : assembled 3MF
        dst    (str)  : project 3MF to write
        part   (str)  : part name
        centre (tuple): [mm] bed centre x, y
    '''
    core = dict(CORE, solid_infill_direction='%.0f' % butter.knot_axis(flipped=part == 'butter_lid'))
    mods = [('_grain', 'tree rings', MODIFIER)]
    if os.path.exists(os.path.join(HERE, 'out/stl/%s_core.stl' % part)):
        mods.append(('_core', 'knot core', core))
    zin, zout = zipfile.ZipFile(src), zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED)
    for item in zin.infolist():
        data = zin.read(item.filename)
        if item.filename == '3D/3dmodel.model':
            s = data.decode()
            old = 'transform="1 0 0 0 1 0 0 0 1 0 0 0" printable="1"'
            assert s.count(old) == 1, 'build item not found in 3dmodel.model'
            data = s.replace(old, 'transform="1 0 0 0 1 0 0 0 1 %g %g 0" printable="1"' % centre).encode()
        if item.filename == 'Metadata/model_settings.config':
            s = data.decode()
            s = s.replace('<metadata key="name" value="Assembly"/>', '<metadata key="name" value=%s/>' % quoteattr(part))
            for suffix, label, sets in mods:
                pat = r'<part id="(\d+)" subtype="normal_part">(\s*)<metadata key="name" value="%s%s.stl"/>' % (part, suffix)
                m = re.search(pat, s)
                assert m, '%s part not found in model_settings.config' % suffix
                ind = m.group(2)
                extra = ''.join('%s<metadata key="%s" value="%s"/>' % (ind, k, v) for k, v in sets.items())
                s = s.replace(m.group(0), '<part id="%s" subtype="modifier_part">%s<metadata key="name" value="%s"/>%s'
                              % (m.group(1), ind, label, extra), 1)
            data = s.encode()
        zout.writestr(item, data)
    zout.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('part', nargs='?', default='fit_ring', help='fit_ring, grain_test, grain_test_rings or butter_lid')
    ap.add_argument('--knot-order', action='store_true',
                    help='after slicing, print the knot last on layer 1 and lines over it first on layer 2 (knot_order.py)')
    ap.add_argument('--style', default='track_pla', help='cli_slice style folder')
    ap.add_argument('--fil', default='filament_wood.json', help='filament file in the style folder')
    ap.add_argument('--no-slice', action='store_true', help='build the project only')
    a, extra = ap.parse_known_args()     # unknown flags go to the slicer

    work = os.path.join(HERE, 'out', 'work')
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    proj = os.path.join(HERE, 'out', '3mf', '%s_project.3mf' % a.part)
    make_modifier(assemble(a.part, a.style, a.fil, work), proj, a.part, bed_centre(a.style))
    shutil.rmtree(work)
    print('wrote', proj)
    if a.no_slice:
        return
    sets  = dict(FILL, **SURFACE, **(WOOD if 'wood' in a.fil else {}))
    flags = sum([['--' + k.replace('_', '-'), v] for k, v in sets.items()], [])
    env = dict(os.environ, FIL=a.fil, OPEN='0' if a.knot_order else os.environ.get('OPEN', '1'))
    odir = os.path.join(HERE, 'out', 'slice', a.part)
    subprocess.run([os.path.join(CLI, 'slice.sh'), a.style, proj, '0', odir] + flags + extra, check=True, env=env)
    if a.knot_order:
        gcode = os.path.join(odir, 'plate_1.gcode')
        cmd = ['python', os.path.join(HERE, 'knot_order.py'), gcode, '--centre'] + ['%g' % c for c in bed_centre(a.style)]
        subprocess.run(cmd + (['--flipped'] if a.part == 'butter_lid' else []), check=True)
        if os.environ.get('OPEN', '1') == '1':
            subprocess.run(['open', '-a', 'OrcaSlicer', gcode], check=True)


if __name__ == '__main__':
    main()
