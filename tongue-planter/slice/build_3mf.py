## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
build an OrcaSlicer project from STLs that share one position on the bed (the
parts of one object, such as the pot and its print-in-place legs), slice it
with the OrcaSlicer 2.5.0 command line, and check the G-code. never uploads
or starts a print.

usage: python slice/build_3mf.py --name tongue_planter_silk --stl out/stl/planter_pot.stl out/stl/planter_legs.stl
'''
import argparse
import json
import os
import shutil
import subprocess
import zipfile

here = os.path.dirname(os.path.abspath(__file__))


def run(cmd, cwd):
    res = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd)
    assert res.returncode == 0, res.stdout[-3000:] + res.stderr[-3000:]
    return res


def rename_parts(src, dst, title, labels):
    '''
    Copy a project 3MF, naming the object and its parts.
    '''
    zin  = zipfile.ZipFile(src)
    zout = zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED)
    for item in zin.infolist():
        data = zin.read(item.filename)
        if item.filename == 'Metadata/model_settings.config':
            text = data.decode().replace('<metadata key="name" value="Assembly"/>',
                                         f'<metadata key="name" value="{title}"/>')
            for stl, label in labels.items():
                text = text.replace(f'<metadata key="name" value="{stl}"/>', f'<metadata key="name" value="{label}"/>')
            data = text.encode()
        zout.writestr(item, data)
    zout.close()


def check_gcode(path):
    '''
    Print time, weight and layer count, and check how the G-code starts and ends.
    '''
    lines = open(path).read().splitlines()
    for key in ('; estimated printing time (normal mode)', '; total filament used [g]', '; total layers count'):
        print(next((ln for ln in lines if ln.startswith(key)), key + ' ?'))
    cmds = [ln.split(';')[0].strip() for ln in lines]
    cmds = [cmd for cmd in cmds if cmd and not cmd.startswith('M73')]
    home = sum(1 for cmd in cmds[-12:] if cmd.startswith('G28'))
    print('START_PRINT:', cmds.count('START_PRINT'), '| last command:', cmds[-1], '| G28 in the end G-code:', home)
    assert cmds.count('START_PRINT') == 1 and cmds[-1] == 'END_PRINT' and home == 0


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument('--name', required=True, help='name of the project and G-code files')
    arg.add_argument('--stl', nargs='+', required=True, help='STLs in print position')
    arg.add_argument('--label', nargs='*', default=[], help='part names shown in Orca, one per STL')
    arg.add_argument('--title', default='Tongue-out face planter', help='object name shown in Orca')
    arg.add_argument('--presets', default=here, help='folder with printer.json, process.json, filament.json')
    arg.add_argument('--changes', default=os.path.join(here, 'changes.json'), help='changes file (for the bed type)')
    arg.add_argument('--out', default=os.path.join(here, '..', 'out', 'package'), help='output folder')
    arg.add_argument('--orca', default='/Applications/OrcaSlicer.app/Contents/MacOS/OrcaSlicer', help='OrcaSlicer binary')
    arg = arg.parse_args()

    pre  = os.path.abspath(arg.presets)
    out  = os.path.abspath(arg.out)
    work = os.path.join(here, 'work', arg.name)
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    os.makedirs(out, exist_ok=True)
    stls = [os.path.abspath(path) for path in arg.stl]
    sets = ['--load-settings', f'{pre}/printer.json;{pre}/process.json', '--load-filaments', f'{pre}/filament.json',
            '--curr-bed-type', json.load(open(arg.changes))['bed_type']]

    ## one object holding every stl as a part, left where the stls put it
    run([arg.orca, '--assemble', '--arrange', '0', '--outputdir', work, '--export-3mf', 'assembled.3mf'] + sets + stls, work)
    labels = dict(zip([os.path.basename(path) for path in stls], arg.label))
    rename_parts(os.path.join(work, 'assembled.3mf'), os.path.join(work, 'unsliced.3mf'), arg.title, labels)

    ## slice; the project is saved with its G-code, so it opens in orca's preview
    run([arg.orca, '--debug', '3', '--slice', '0', '--outputdir', work, '--export-3mf', f'{arg.name}.3mf'] + sets +
        [os.path.join(work, 'unsliced.3mf')], work)
    shutil.copy(os.path.join(work, f'{arg.name}.3mf'), os.path.join(out, f'{arg.name}.3mf'))
    shutil.move(os.path.join(work, 'plate_1.gcode'), os.path.join(out, f'{arg.name}.gcode'))
    check_gcode(os.path.join(out, f'{arg.name}.gcode'))
    print('project:', os.path.join(out, f'{arg.name}.3mf'))
    print('g-code: ', os.path.join(out, f'{arg.name}.gcode'))


if __name__ == '__main__':
    main()
