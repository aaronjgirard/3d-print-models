#!/bin/bash
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
## slice the catapult plates (out/plate/<name>/*.stl, written by export.py) with
## the track_pla style, 4 walls and 25% infill. never uploads or prints.
## usage: slice_plates.sh [plate ...]   default: fit main wheels;  OPEN=0 skips the preview
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
plates="${*:-fit main wheels}"
for pl in $plates; do
    set -- "$here"/out/plate/"$pl"/*.stl
    first="$1"; shift
    "$here/../cli_slice/slice.sh" track_pla "$first" 0 "$here/out/gcode_$pl" \
        --arrange 0 --wall-loops 4 --sparse-infill-density 25% "$@"
done
