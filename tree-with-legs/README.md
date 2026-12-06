# Christmas tree with articulated legs: long legs, 1.5x, star

Updated 2026-12-05 18:22 MST

[Christmas tree with Articulated legs](https://www.printables.com/model/1443668-christmas-tree-with-articulated-legs) by InfinaPrint (CC BY 4.0), itself a remix of two MakerWorld trees ([800476](https://makerworld.com/models/800476-christmas-tree), [756284](https://makerworld.com/models/756284-christmas-tree)), remixed here: 4 more links per leg, scaled 1.5x, a star on top, and the lowest needles cleared away from the hip hinges.

| file | what |
|---|---|
| `tree-with-legs.stl`, `tree-with-legs.3mf` | InfinaPrint's files as downloaded, unchanged |
| `tree-with-legs-long-x1.5.stl` | 6 links per leg instead of 2, scaled 1.5x: 104 x 162 x 112.5 mm |
| `star_x1.5.stl` | five-point star for the tip, its own part so it can be coloured yellow |
| `extend_legs.py` | adds the links and scales |
| `make_star.py` | builds the star on the tree tip |
| `slice/` | presets, Orca project builder, island check (below) |

Sitting on its pot the tree is 112.5 mm (4.4 in) tall, 126.5 mm (5.0 in) with the star. The legs do not add height sitting.

## How it was built
**Legs.** The model prints lying with its print-in-place legs flat on the bed: tree knuckle, two links, foot. The links hinge at a pitch of 7.87 mm (fitted by matching the lower link against the upper one). `extend_legs.py` copies the lower link of each leg 4 times down the chain and moves the foot to the end, then scales the whole model. Section checks every 0.3 mm show no overlap between parts.

**Scale.** 1.5x because the needles are one-layer plates on a 0.2 mm grid; at 1.5x the grid is 0.3 mm, so it prints at 0.3 mm layers with a 0.3 mm first layer and every needle is one layer.

**Needles.** The tree is a "string" tree: thousands of one-layer needles stick out of the trunk and print as strands into air (no supports; they droop a little, which is the look). In the original, the lowest needles lie at the height of the top leg link (4.93 vs 5.54 mm) and run across the hip hinge seam, which would weld the hip shut. `slice/build_3mf.py` adds a negative volume over each leg: a wedge around the pot centre (so each needle goes whole from the pot out, no loose tips), from the lowest needle to 2 mm above the links, minus the outline of the two upper links so they keep their full height. The pot-side hip knuckle loses its top 0.6 mm (0.9 mm at 1.5x); its pin is well below. The arms are not cut: their sleeve climbs through the needles to the pot, and cutting it frees the hands.

**Star.** Point up, 10 mm outer radius, 4 mm thick (at final size). The inner radius is 0.51 of the outer, which makes the undersides of the side points 45 deg; the notch between the lower points is filled with a 45 deg spike that ends on a 2.3 mm radius post pushed 6 mm into the trunk tip. No downward face is flatter than 45 deg except the buried post bottom.

## Slicing
Presets: printer and process from `cli_slice/track_pla` (`0.20mm Standard @Sovol SV06 ACE`), filament `HyperPLA+ Christmas Green` from `cli_slice/relief`, with `slice/overrides.json`: 0.3 mm layers and first layer, 2 walls, 15% lightning infill, no brim, no supports, slowest overhangs 10 mm/s, part fan 100%. Lightning was picked over crosshatch (99.6 g, 3 h 42 min) and adaptive cubic (93.6 g, 3 h 30 min): the needles hang off the walls, so infill only has to hold the tops.

Last slice (2026-12-05): 89.9 g, about 3 h 30 min with the Klipper estimate and 5% margin, 0 floating islands, both hip links free on every layer.

`slice/check_islands.py` lists any piece of a layer that rests on nothing in the layer below; run it on every new slice.

## Rebuild
```bash
conda activate 3d-print-models
python extend_legs.py                          # tree-with-legs-long-x1.5.stl (--nadd 4 --scale 1.5)
python make_star.py                            # star_x1.5.stl
python slice/make_presets.py                   # slice/printer.json, process.json, filament.json
python slice/build_3mf.py                      # slice/work/tree-with-legs-long-x1.5_cleared.3mf
../cli_slice/slice.sh ../tree-with-legs/slice slice/work/tree-with-legs-long-x1.5_cleared.3mf 0 slice/out
python slice/check_islands.py slice/out/plate_1.gcode --zmax 130
```

## License
The tree and the STL/3MF files are InfinaPrint's work under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); `tree-with-legs-long-x1.5.stl` is a remix under the same license, credit InfinaPrint. `star_x1.5.stl` and the scripts are Apache-2.0.
