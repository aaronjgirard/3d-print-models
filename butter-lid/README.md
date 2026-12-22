# Butter crock lid

Updated 2026-12-22 00:51 MST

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

## Fit tests

- 2026-12-21, wood PLA, round 81.5 mm inset with a 3 mm lip on a 100 mm ring: about 3.5 mm loose across, the outside a little small, the rim too shallow, and both sharp notch corners lifted. The sizes above come from it.
- 2026-12-22, wood PLA, the sizes above: a perfect fit on the crock, and the first layer (rings and straight-line knot core) held and came out nearly free of holes.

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
# knob, Cream White PLA (UJOY3D Hyper PLA+) on the steel nozzle (about 10 g, 30 min)
../cli_slice/slice.sh track_pla out/stl/butter_knob.stl 0 out/slice/butter_knob --wall-loops 5 --sparse-infill-density 50% --layer-height 0.16 --curr-bed-type "Textured PEI Plate" --textured-plate-temp-initial-layer 65 --textured-plate-temp 60 --nozzle-temperature-initial-layer 220 --nozzle-temperature 215 --filament-max-volumetric-speed 15 --skirt-loops 2
```

Glue the knob in with 5-minute two-part epoxy: the 0.35 mm gap round the peg suits it, and it takes hand washing. Snap the brim ears off the two notch corners and smooth the nubs on the bevel; do not sand the top, since the rings are only the first layer. For a finish, use one sold as food-safe (mineral oil and beeswax, or a cured water-based finish), mask the knob hole first, and try it on a fit ring. Wood PLA is porous, so wash it by hand in cool water and keep butter off it where possible.
