# Marble run: formula pieces

Updated 2026-12-27 09:06 MST

Marble run pieces whose track is a plane curve written as one formula, a sum of turning wheels (epicycles), swept
as a round channel from an inlet post down to an outlet post. They fit the Marbleworks-compatible set of the
`Marble_Run` project this folder lives in: the same connector, tube pitch (47.3 mm), post spacing (184.8 mm) and
channel. Units are mm, z up.

## Pieces

| piece | curve, $0 \le t \le 3\pi$ | track | slope | tightest turn | size on the bed | height | volume |
|---|---|---|---|---|---|---|---|
| Butterfly (`marble_butterfly.stl`) | $46.4e^{it}+60e^{-7it/3}-14e^{-11it/3}$ | 1371 mm | 4.49 deg | 22.4 mm | 214.4 x 214.1 mm, turned 1 deg | 152.9 mm | 216 cm3 |
| Clover (`marble_clover.stl`) | $76.4e^{it}+14e^{-5it/3}+2e^{11it/3}$ | 720 mm | 4.78 deg | 25.7 mm | 191.2 x 191.2 mm, turned 45 deg | 105.6 mm | 126 cm3 |

- Butterfly: the inlet is at the third level. Its inlet post is one tube tall and goes on a stack of two tubes; the
  outlet post stands on the ground. Where one run passes close over another (four places) the lower run goes through a
  round-topped tunnel, so every upper floor is whole.
- Clover: two tubes tall, both posts on the ground.
- `stl/` holds three concepts that are not made ready to print: a cardioid, $r = 60(1-\cos\theta)$, a Fermat
  spiral, $r = \pm 46\sqrt{\theta}$, and an Archimedes splitter, $r = \pm 92.4\,\theta/2\pi$
  (`code/formula_trio.py`).
- All five are on the marble run's picture sheet, `../ref/catalog.png`.

## How they are made

- Channel: round, inside radius 10.4, wall 2.0, open 60 deg either side of straight up, for a 14.5 mm marble, at one
  slope from the inlet sill to the outlet sill.
- Entry: the track leaves the inlet post's axis straight for 16 mm, through the wall, and one arc brings it onto the
  formula's curve 40 mm along it, so the inlet floor, the opening and the track are one line. It comes into the outlet
  post the same way. The build reports the way out of the inlet post from its axis (`entry_side`, `entry_hits_mm3`,
  both 0).
- Inlet floor: a trough of the channel's own section that rises 10 mm to the back, 17.1 mm under the post's top, so a
  marble that drops in is thrown forward. Under it the socket ends in a 45 deg cone, so nothing bridges inside the post.
- Posts: over the channel each post is open all the way up, through wall, shoulder and plug, and the plug's gap faces
  the track. The two ends of each C are rounded to 0.9 mm.
- Keel: a 45 deg keel under the track whose underside is a row of flat steps, at most 20 mm long. Each step prints as
  a bridge from the ramp at its low end to one tree tip at its high end.

## Build

The scripts need Python 3.13 with the packages in `requirements.txt`, and they use the marble run's scripts in
`../src` (set `MARBLE_SRC` to use another copy). Run from this folder:

```bash
export PYTHONPATH=code
python code/formula_butterfly.py                       # marble_butterfly.stl and its landings, about 5 min
python code/formula_clover.py                          # marble_clover.stl and its landings, about 10 s
python code/crossing_check.py --piece butterfly        # floors whole at the crossings, room in the tunnels, about 4 min
python code/test_piece.py --name marble_clover --top 32    # a short test piece: the Clover cut at 32 mm
```

Each build prints its checks: one watertight body, the size on the bed, a ball rolled along the whole floor touching
nothing, the way out of the inlet post, and what is still sharp at the two slots (0.03 mm3 or less).

`code/search/` holds the curve searches the two formulas came from. They are exploratory, slow, and need
`PYTHONPATH=code:code/search`.

## Print

Sliced with OrcaSlicer from the command line for a Sovol SV06 ACE (220 x 220 mm bed, 0.4 mm nozzle). To print a
piece as it is, open its project, `slice/<piece>/<piece>.3mf`, and not the STL: the project carries the presets, the
support blockers and the enforcers. The commands below make the projects again:

```bash
## place the piece, write its slice folder, then blockers, tip enforcers, the project and the slice
python code/slice_prep.py --name marble_butterfly --levels 3 --tall 1 --angle 1.0 --presets slice/presets_silk_candy
python code/slice_stairs.py --dir slice/marble_butterfly --name marble_butterfly --landings marble_butterfly_landings.json
python code/slice_prep.py --name marble_clover --levels 2 --angle 45
python code/slice_stairs.py --dir slice/marble_clover --name marble_clover --landings marble_clover_landings.json
python3 -I ../../cli_slice/klipper_time.py slice/marble_clover/out/plate_1.gcode --write --pad 0.5
python code/support_map.py --piece clover --dir slice/marble_clover     # where the supports are, as a picture
```

- Presets: `slice/presets` (PLA+, 220 C, 18 mm3/s), `slice/presets_matte_purple` (matte PLA, 15 mm3/s) and
  `slice/presets_silk_candy` (silk PLA, 225 then 220 C, 7 mm3/s). The process is the same in all three: 0.2 mm
  layers, 3 walls, 10% infill, a 5 mm brim, organic trees from the bed only at threshold 25, the nozzle lifting on
  every travel, travel 250 mm/s at 3000.
- Supports: a blocker over each post keeps supports out of the bores, a blocker under each keel step and an enforcer
  at its high end give every step exactly one tree tip. Nothing stands in the channel or in a tunnel.
- Butterfly: about 288 g, of it about 90 g of trees; about 16 h 30 min in matte PLA and about 19 h in silk. It fills
  the bed: the outlet post stands 2.8 mm from the bed's edge, outside the probed area, and the inlet post starts in
  the air, on a tree that is joined to the tips under the run beside it.
- Clover: about 157 g, about 8 h 40 min in PLA+. Its test piece: about 33 g, about 1 h 50 min.
- `plates.json` is a plate for `../src/plate.py`: the Clover test with two tubes at the bed's edges, where the
  Butterfly's posts stand, to try the edges of the bed on a short print. Run `python src/plate.py --plate
  clover_test_edge_tubes` from `..` with `MARBLE_RUN_PLATES=marble_formulas/plates.json` set.

## Put together

Plug the Butterfly's inlet post onto a stack of two tubes and stand its outlet post on the ground or in a catch
piece; the Clover stands on the ground with its inlet two tubes up. Tubes or other pieces of the set go on top of
the inlet post to feed it.

## License

The source files carry `Copyright 2026 Aaron Girard` and `SPDX-License-Identifier: Apache-2.0`.
