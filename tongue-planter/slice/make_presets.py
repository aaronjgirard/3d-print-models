## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
write the OrcaSlicer presets for the planter: the flat SV06 ACE presets of a
cli_slice style with the changes in changes.json on top.

usage: python slice/make_presets.py [--base ../cli_slice/track_pla] [--changes slice/changes.json] [--out slice]
'''
import argparse
import json
import os

here = os.path.dirname(os.path.abspath(__file__))


def apply(preset, changes):
    '''
    Set each changed key, keeping the form (list or plain string) the preset already uses for it.
    '''
    for key, val in changes.items():
        preset[key] = [val] if isinstance(preset.get(key), list) else val
    return preset


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument('--base', default=os.path.join(here, '..', '..', 'cli_slice', 'track_pla'), help='folder of flat presets')
    arg.add_argument('--changes', default=os.path.join(here, 'changes.json'), help='changes to apply')
    arg.add_argument('--out', default=here, help='output folder')
    arg = arg.parse_args()
    chg = json.load(open(arg.changes))

    process  = apply(json.load(open(os.path.join(arg.base, 'process.json'))), chg['process'])
    filament = apply(json.load(open(os.path.join(arg.base, 'filament.json'))), chg['filament'])
    machine  = apply(json.load(open(os.path.join(arg.base, 'printer.json'))), chg['machine'])
    process['curr_bed_type']         = chg['bed_type']
    process['name']                  = chg['names']['process']
    process['print_settings_id']     = chg['names']['process']
    filament['name']                 = chg['names']['filament']
    filament['filament_settings_id'] = [chg['names']['filament']]

    for name, preset in (('printer', machine), ('process', process), ('filament', filament)):
        json.dump(preset, open(os.path.join(arg.out, name + '.json'), 'w'), indent=1, sort_keys=True)
    print('wrote printer.json, process.json, filament.json to', arg.out)


if __name__ == '__main__':
    main()
