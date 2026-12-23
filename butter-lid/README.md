# Butter crock lid

Updated 2026-12-22 18:52 MST

Replacement lid for my mom's old French ceramic butter crock: a round lid with an oval inset that drops inside the crock, a notch for the knife at the front right, and a separate knob. "Beurre" faces the user. The top face is flat and carries tree rings in its toolpaths only, so the first layer reads like the end grain of a log.

## Files

| path | what |
|---|---|
| `butter.py` | generates the three parts and the tree-ring modifiers; sizes are at the top |
| `grain_project.py` | builds an OrcaSlicer project of the fit ring or the lid with its tree-ring and knot-core modifiers, and slices it |
| `knot_order.py` | reorders a sliced G-code so the knot prints last on layer 1 and straight lines over it print first on layer 2 (`grain_project.py --knot-order`) |
| `out/stl/`, `out/3mf/` | `fit_ring`, `grain_test` (the fit ring's flat ring alone, 3 layers), `grain_test_rings` (the same with rings in the knot core instead of straight lines), `butter_lid`, `butter_knob`, each already turned for printing; `*_grain` and `*_core` (modifiers); `*_project.3mf` (projects) |
| `step/`, `design/` | STEP files and the Partdown source of the claude.ai [3D design](https://claude.ai/artifact/Rcg9KnCikTQhcwcLkd3Mh7). Both still show the round 81.5 mm inset; `butter.py` is the current geometry |

## Sizes

- Crock: 96.1 to 97 mm outside. The mouth is oval: 84.9 mm across, 83.9 mm front to back ("Beurre" to "Beurre").
- Lid: 103 mm across (3 mm past the rim), 10 mm thick, 2.5 mm bevel on the top edge. Solid oval inset 84.1 by 83.1 mm (0.4 mm play per side) and 12 mm deep, with a 1.2 mm lead-in at the bottom.
- Knife notch: 18 mm wide, 50 degrees counterclockwise from front, corners rounded to 3 mm so they do not lift off the bed. We haven't measured the knife yet.
- Knob: 16.1 mm peg glued into a 16.8 mm blind hole, 7 mm deep.
- Tree rings: 3 to 4.6 mm apart in good years and 1.5 to 2 mm in bad ones, around a centre 5 mm off the middle, slightly out of round. The pattern is fixed by `GRAIN_SEED`. Every other band between rings is a modifier over the first two layers (0.45 mm). Both carry a knot at the left front (`KNOT_X`, `KNOT_Y`, `KNOT_R`), with the rings parting around it. Its core (`KNOT_CORE`) is a second modifier filled with straight lines along the knot, so the first layer has no tiny loops there to lift off the bed.

## Print log

Times are MST, from the printer's job history.

- 2026-12-21, wood PLA, round 81.5 mm inset with a 3 mm lip on a 100 mm ring: about 3.5 mm loose across, the outside a little small, the rim too shallow, and both sharp notch corners lifted. The sizes above come from it.
- 2026-12-21 22:52, `butter_fit_ring_v3`, wood PLA: Klipper shut down 10 min in. The cause is not recorded.
- 2026-12-22 (`butter_fit_ring_v4`), wood PLA, the sizes above: a perfect fit on the crock, and the first layer (rings and straight-line knot core) held and came out nearly free of holes.
- 2026-12-22 00:53, `butter_lid_wood`: cancelled at 06:01 after 5 h of its 5 h 40 min. The reason is not recorded.
- 2026-12-22 16:36, knob, first slice (`plate_1.gcode`), Cream White on the steel nozzle: knocked off the plate on layer 12 (2 mm up) and printed spaghetti until paused at 16:48. The timelapse shows it in its skirt in frame 12 and pushed out of it in frame 13.
- 2026-12-22 16:52, knob, the same slice (`butter_knob_cream_white.gcode`): cancelled after 5 min. The cause is not recorded.
- 2026-12-22 17:12, knob, slow slice (`butter_knob_slow.gcode`, the command under Slice): completed at 18:19 in 60 min. The camera showed it holding through layer 13 and the flange overhang.

Why the first knob slice failed: the knob stands on a 29 mm disc (its top face, printed down) and widens to 34 mm above the bevel, and the auto brim chose no brim. It was sliced with the stock fast `track_pla` profile, which after a three-layer ramp runs inner walls at 250 mm/s (8000 mm/s²), infill at 230 mm/s and travel at 600 mm/s (both 10000 mm/s²). With `reduce_infill_retraction = 1`, half the travels over 2 mm in layers 4 to 13 crossed the part at nozzle height without a lift, and one of them knocked it loose. The steel nozzle added to it: infill ran at the 15 mm³/s cap the whole time, which is a lot for steel with PLA at 215 C, so the lines came out rougher. The slow slice lifts on every travel (275 of 276), travels at 250 mm/s (3000 mm/s²), prints walls at 80 and 120 mm/s and gyroid infill at 150 mm/s (9.8 mm³/s), and adds a 5 mm brim.

## Rebuild

```bash
conda activate 3d-print-models
pip install manifold3d trimesh lxml networkx    # only if missing
python butter.py
```

## Slice

Print the fit ring first (about 12 g). Check that the oval rim drops in snugly, the outer edge covers the rim all round, the notch faces the right way, and how the rings and the knot look. Run these from this folder; each opens OrcaSlicer's preview and prints nothing.

```bash
# fit ring, wood PLA on the 0.4 hardened steel nozzle (the defaults); G-code in out/slice/fit_ring
python grain_project.py fit_ring
# the flat ring alone (3 layers), to see how the rings and the knot print and hold on the plate
python grain_project.py grain_test
# the same with rings in the knot: knot last on layer 1, straight lines over it first on layer 2
python grain_project.py grain_test_rings --knot-order
```

Layers 1 and 2 are concentric, with gap fill on the top and bottom surfaces for the spots the loops cannot reach. The modifier sets the solid infill angle 1 degree off (concentric fill ignores it), and OrcaSlicer fills regions with different settings apart, so each band between rings gets its own loops and the lines follow the uneven rings and bend round the knot. With wood, `grain_project.py` slices for the textured PEI plate (bed 75 C first layer, 65 C after, from the wood filament preset), with two skirt loops and the whole first layer at 15 mm/s and brim ears on the notch corners (detection length 3 mm, 0.1 mm gap); the wood preset also skips Z-hop on the first layer (lift only above 0.3 mm), since every loop restart there has to grab the plate. Lid and knob are two jobs:

```bash
# lid, wood PLA, solid for heft (about 175 g, 5 h 40 min)
python grain_project.py butter_lid --sparse-infill-density 100% --wall-loops 4
# knob, Cream White PLA (UJOY3D Hyper PLA+) on the steel nozzle (about 10.5 g, 1 h): slow walls and
# travel, a lift on every travel and a 5 mm brim, since it stands on a 29 mm disc (see Print log)
../cli_slice/slice.sh track_pla out/stl/butter_knob.stl 0 out/slice/butter_knob_slow --wall-loops 5 --sparse-infill-density 50% --layer-height 0.16 --curr-bed-type "Textured PEI Plate" --textured-plate-temp-initial-layer 65 --textured-plate-temp 60 --nozzle-temperature-initial-layer 220 --nozzle-temperature 215 --filament-max-volumetric-speed 15 --skirt-loops 2 --reduce-infill-retraction=0 --reduce-crossing-wall=1 --travel-speed 250 --travel-acceleration 3000 --default-acceleration 3000 --outer-wall-acceleration 3000 --inner-wall-acceleration 2000 --top-surface-acceleration 3000 --outer-wall-speed 80 --inner-wall-speed 120 --sparse-infill-speed 150 --internal-solid-infill-speed 150 --sparse-infill-pattern gyroid --brim-type outer_only --brim-width 5
```

Yes/no settings take `=` (`--reduce-infill-retraction=0`); a separate `0` is read as a file name. Snap the brim off the knob and scrape the small lip it leaves on the top edge.

Glue the knob in with 5-minute two-part epoxy: the 0.35 mm gap round the peg suits it, and it takes hand washing. Snap the brim ears off the two notch corners and smooth the nubs on the bevel; do not sand the top, since the rings are only the first layer. For a finish, use one sold as food-safe (mineral oil and beeswax, or a cured water-based finish), mask the knob hole first, and try it on a fit ring. Wood PLA is porous, so wash it by hand in cool water and keep butter off it where possible.
