# Command-line slicing (SV06 ACE, OrcaSlicer 2.5.0)

Updated 2026-12-26 22:40 MST

One folder per print style, each holding flat OrcaSlicer 2.5.0 presets (`printer.json`, `process.json`, `filament.json`) and the `overrides.json` applied when they are rebuilt. The files have to be flat because the 2.5.0 CLI cannot follow `inherits` into Orca's packed system presets.

```bash
./slice.sh relief    model.stl                 # slice, check, open the Orca preview
./slice.sh tall_thin project.3mf 3 out         # plate 3 of a 3MF, output to ./out
./slice.sh relief    model.stl 0 out --brim-width 8   # extra Orca flags beat the presets
OPEN=0 ./slice.sh relief model.stl             # skip the preview
PAD=0 ./slice.sh relief model.stl              # no progress padding (smaller file)
FIL=filament_brown.json ./slice.sh relief model.stl   # another filament file in the style folder
```
`slice.sh` checks the G-code for `START_PRINT`, `SET_VELOCITY_LIMIT`, `EXCLUDE_OBJECT`, a final `END_PRINT` and no `G28` at the end, prints the estimated time, and opens the file in OrcaSlicer's preview. It never uploads or starts a print. Output is `OUTDIR/plate_N.gcode` (N = 1 for an STL); rename it next to the model.

## Print time (`klipper_time.py`)
Orca's estimate runs 1.0 to 1.1x low on small prints and 1.3 to 1.4x low on big gyroid-filled ones, because it does not model Klipper's `minimum_cruise_ratio` or its cornering (`square_corner_velocity` 5, extruder corner velocity 1). `klipper_time.py` replays the G-code through Klipper's lookahead planner with the limits in `klipper_limits.json`; it matches the real time of finished prints to within 1% (four compared). `slice.sh` runs it with `--write`, which replaces the `; estimated printing time` line (Orca's value is kept on the next line) and every `M73` line with the planner time plus the `margin` (5%), so Moonraker, the phone app and the printer screen count down from it. Name the renamed G-code with that time.
```bash
python3 klipper_time.py file.gcode --types            # estimate, with time per feature type
python3 klipper_time.py file.gcode --mcr 0.5          # what-if for another printer setting
```
Keep `klipper_limits.json` in step with printer.cfg (`mcr` is `minimum_cruise_ratio`).

## Progress padding (`--pad`)
Obico shows Klipper's file-position progress (`virtual_sdcard.progress`): moonraker-obico sends it as `progress.completion`, and the Obico server, web page and notifications display it unchanged, with no option to switch. The printer screen and Mainsail use the M73 lines, which are time based. On a relief the file runs far behind time, because the base is a few long infill moves and the dotted top is most of the bytes: Obico can show 8% at 28% of the print time. `slice.sh` runs `klipper_time.py --write --pad 0.5`, which inserts `;PAD ...` comment lines (250 bytes each, ignored by Klipper) after the move that ends each time step, so the file fraction stays within 0.5 percentage points of the elapsed time. Cost: a bigger file and a longer upload (a 26 MB relief grows to 38 MB, a 14 min block from 2 to 7 MB). Rerunning replaces the pad lines, `--pad 0` (or `PAD=0 ./slice.sh`) removes them, and the file minus the pad lines is byte-identical to the unpadded one.
```bash
python3 klipper_time.py file.gcode --write --pad 0.5  # pad an already sliced file
```

## Styles

**relief**: presets rebuilt from the config block of the CSM GP logo's G-code (`../CSM_GP_logos/`): `Sovol SV06 ACE 0.4 nozzle`, `0.20mm Stepped relief @Sovol SV06 ACE`, `PLA+ 2.0 Olive Green @Sovol SV06 ACE`, High Temp Plate, 5 mm outer brim. `relief/overrides.json` changes on top of that:
- sparse infill adaptive cubic at 15%: against gyroid at the same 15% it cuts a large relief from about 12.3 h to 7.2 h of real print time and from 208 g to 186 g
- `filament_brown.json`: the same PLA+ 2.0 preset named Brown with a brown colour; print settings identical
- gap fill `everywhere` (with `nowhere` the centers of narrow raised shapes, such as the logo's arrows, stay hollow) and `min_width_top_surface` 500%
- end G-code that lifts 20 mm, parks at X0 and the back of the bed, then calls `END_PRINT`
- layer change G-code with `SET_PRINT_STATS_INFO TOTAL_LAYER` and `CURRENT_LAYER`, so Mainsail and `3dstatus` show the layer

**tall_thin**: Generic PLA on the High Temp plate with 0.15 mm layers, Avoid crossing walls on, travel 250 mm/s at 3000 mm/s², walls 80/120 and sparse infill 150 mm/s, accelerations 3000 (default, outer wall, top surface) and 2000 (inner wall), fan 80 to 100%, Z hop 0.6 mm, 15% gyroid, 3 Arachne walls, 10 mm outer brim, no supports, and the same lift-and-park end G-code (no `G28`).

**track_pla**: presets rebuilt from a G-code sliced with the stock presets (`Sovol SV06 ACE 0.4 nozzle`, `0.20mm Standard @Sovol SV06 ACE`, `Generic PLA @Sovol SV06 ACE`), with `track_pla/overrides.json` set to the Orca settings in `../train-rails/README.md` (3 classic walls, 4 top / 3 bottom shells, monotonic top, elephant foot 0.15, stock outer wall speed 200, top flow 1, nozzle 220 / 210, 18 mm3/s, fan 80 to 100%, one-loop skirt) plus the same lift-and-park end G-code and layer-count G-code as relief. `track_pla/filament_wood.json`: Creality Wood PLA (real wood flour) for a 0.4 mm hardened steel nozzle, the `track_pla` filament with 215 / 210 C (Creality lists 190 to 210; 5 to 10 C up for steel) and 8 mm3/s (Creality lists 40 to 90 mm/s, about 8 mm3/s on 0.2 layers). Use it with `FIL=filament_wood.json`.

**abs**: presets rebuilt from a G-code sliced in the Orca GUI for a phone holder: `Sovol SV06 ACE 0.4 nozzle`, `0.20mm Standard @Sovol SV06 ACE`, `Generic ABS @Sovol SV06 ACE`. Carried from that slice: 4 classic walls, 5 top / 5 bottom shells, 20% gyroid, Archimedean top and octagram spiral bottom, outer / inner wall 120 / 200, aligned back seam, 8 mm outer brim, tree (auto) supports on the build plate only at 45 deg, draft shield at skirt speed 150, nozzle 255 / 250, 12 mm3/s, fan off for 3 layers then 10 to 30% (overhangs 50%), Z hop 0.8, stock `END_PRINT` end G-code. `abs/overrides.json` changes: draft shield of 2 loops at 3 mm skirt distance (a single loop 11 mm out peels off and is dragged into the print), Textured PEI Plate at 100 / 100 C, top surface flow 1 (stock 0.8). Turn supports off for a part without overhangs with `--enable-support 0`.

## Rebuilding presets
```bash
python3 presets_from_gcode.py good_print.gcode --style relief   # from a G-code that printed well
python3 build_presets.py project.3mf --style tall_thin          # from a saved Orca project
```
Both write `STYLE/printer.json`, `process.json` and `filament.json` and apply `STYLE/overrides.json`. A new style name makes a new folder. `presets_from_gcode.py` takes key ownership and value types from the `tall_thin` presets (`--templates`); `build_presets.py` uses `keysets.json`, the key-to-preset map read from Orca's `Preset.cpp`. To confirm a slice matches its source print, diff the two G-code config blocks (only the override keys and host metadata should differ).
