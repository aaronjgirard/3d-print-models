# Tongue-out face planter

Updated 2026-12-28 21:39 MST

A cachepot with arms, print-in-place hinged legs and a zany face (🤪): the head leans to the viewer's left, with a
wide open grin, a row of upper teeth, the tongue hanging out at the right, and two flat round pads at
different heights for glued-on 20 mm googly eyes. The back is plain. It is sized from the flower planter that stands inside it
(the insert), which rests on ribs over a pool for drained water. Meant for silk PLA, with the mouth, teeth and
tongue painted. Everything is generated in `planter.py` from `config.json`.

![front](out/renders/front_quarter.png)
![dimensions](out/renders/specs.png)

## Design

All lengths in mm.

- **Sized from the insert.** `config.json` holds the insert: 72 across at the bottom, 82 at the top, 103 tall.
  The inside of the pot follows it with 1.0 of room all round (74.0 across at the seat, 84.0 at the rim), so
  the insert fits closely along its whole height. Change `insert_dia_bot`, `insert_dia_top`, `insert_hgt` or
  `insert_clear` and rebuild for another insert.
- **Pool.** The insert stands on 4 ribs, 12 above the floor. The space under it holds 46 mL.
- **Pot.** 117.25 tall, 91.2 across the rim outside, 79.8 at the base line, flat bottom 74.4 across. Wall 3.6
  (8 wall loops, no infill), floor 2.25 solid. Bottom edge: a 5 round whose lowest part is a 45 degree chamfer.
  No drainage hole.
- **Eyes.** Two flat round pads, 20 across, 15 to each side of the middle along the wall, the viewer's left
  one 89 above the bed and the right one 95 (`eye_u`, `eye_z`, `eye_dia`: one entry per eye, so a pad can be
  moved or made bigger for a bigger googly eye). Each pad is flat: it stands 0.6 proud on its vertical center
  line and 1.7 at its sides, where the round wall falls away.
- **Mouth and teeth.** An open grin 52 wide, 1.2 proud, turned 8 degrees counterclockwise as seen from the
  front, as if the head leans to the viewer's left (`face_tilt`). A band of upper teeth 5 tall follows its top edge, 1.9 proud. Both have flat tops for paint.
- **Tongue.** A sculpted relief, 18 wide, hanging out at the viewer's right (`tongue_side`: 1 right, -1 left).
  Its outline is narrower at the root and round at the tip. The body has rounded edges, comes up out of the
  mouth, is about 4.5 proud at its thickest and thins toward the tip, smooth, with a soft groove down the
  middle. `tongue_field` in `planter.py` holds the surface; `out/renders/tongue_closeup.png` shows it.
- **Undersides.** The undersides of the eyes, mouth and teeth slope back to the wall at 45 degrees, and the
  tongue's surface never grows out of the wall faster than 45 degrees going up, so nothing on the face needs
  support.
- **Arms.** Sphere-hull tubes 14.0 thick at the shoulder and 12.0 at the wrist, from shoulders 36 above the
  bed to hands flat on the bed (4.4 thick, thumbs pointing in toward the pot; `hand_scale` sizes them).
- **Legs.** Centered at x = +-16, 13 wide, 9 tall, three links on hinges 14 apart, feet 18 x 20 x 6. The hip
  axis is in front of the edge of the bottom face, so hanging legs clear a shelf edge.

## Leg hinges

Pin hinges, one axis, printed lying on the bed.

| quantity | value |
|---|---|
| joint | knuckle radius 4.5, 45 degree cone pins (2.2 base, 1.5 long) in cone sockets |
| gap as printed | 0.40 at the cones, 0.55 round the knuckles, 0.45 at their sides |
| swing down | 90 degrees, to a stop (a 90 degree V notch under each hinge) |
| swing up | about 60 degrees |
| captive | yes, by the cone pins |
| ceilings over the knuckles | 45 degree teardrop roofs |

`check.py` measures these on the meshes: clearance at rest 0.403 at minimum, 0.40 kept from 30 degrees up to
85 down, contact only at the 90 degree stop and at about 60 up.

## Print

Sliced with the OrcaSlicer 2.5.0 command line: 586 layers, about 173 g and 9 h 40 min in silk PLA. No supports,
no brim (a brim would bridge the hinge gaps). The seam is on the back: `gcode_check.py` reads the G-code and
reports where the seams of the outside and inside walls are (`out/renders/gcode_seam.png`).

Print the leg fit test first when the filament is new to the printer (`leg_test_silk`, 9 g, about 45 min): one
leg on a block, with the same hinges and settings.

The presets are the flat SV06 ACE presets in `../cli_slice/track_pla` with the changes in `slice/changes.json`:

- Filament, silk PLA: nozzle 225 first layer and 220 after, bed 60, max volumetric speed 7 mm3/s, fan 80 to
  100 %, retraction 1.0, "Don't slow down outer walls" on.
- Process: Wall loops 8, Top shell layers 5, Bottom shell layers 6, Bottom surface pattern Archimedean Chords,
  Seam position Back, sparse infill Gyroid 15 % (feet and hands only), speeds 50 / 80 / 100 / 80 / 50 for
  outer wall, inner wall, sparse, internal solid and top, accelerations 5000 / 3000 / 5000 / 3000, travel 250
  at 3000 with retraction and lift on travels over infill too, Brim No-brim, Skirt loops 1, Elephant foot compensation 0.15.
- Plate: High Temp Plate.

After printing, bend each leg joint up and down a few times to free it.

## Paint

![paint by number](out/renders/paint_by_number.png)

Acrylics in red, green, white and a little orange cover the face. Scuff the mouth, teeth and tongue lightly
(400 to 600 grit) so the paint holds on the silk, and give the tongue a white undercoat so the pink stays
bright.

| number | area | mix |
|---|---|---|
| 1 | mouth | red + green, about 4 : 1 (dark brown) |
| 2 | teeth | white, two thin coats |
| 3 | tongue | white + red, about 3 or 4 : 1, with a touch of orange |
| 4 | groove in the tongue | the tongue mix with a little more red, fine brush |
| 5 | eye pads | no paint: glue a 20 mm googly eye on each |
| 0 | everything else | no paint: leave the silk |

White first (2, and the undercoat of 3), then 1, 3 and 4, each dry before the next; glue the eyes last.

## Rebuild

```
conda activate 3d-print-models      # manifold3d, trimesh, scipy, pyvista, matplotlib
python planter.py && python check.py && python export.py && python render.py
python slice/make_presets.py
python slice/build_3mf.py --name tongue_planter_silk --stl out/stl/planter_pot.stl out/stl/planter_legs.stl \
    --label "pot" "legs (print in place)"
python slice/build_3mf.py --name leg_test_silk --title "Leg fit test" --stl out/stl/leg_test_block.stl \
    out/stl/leg_test_links.stl --label "block" "links (print in place)"
python gcode_check.py
```

`build_3mf.py` loads the STLs as parts of one object, slices it, checks that the G-code starts with
`START_PRINT` and ends with `END_PRINT`, and writes the sliced project and G-code to `out/package/`. It never
uploads or starts a print.

## Files

- `config.json` (every dimension), `planter.py` (all geometry), `check.py`, `export.py` (STLs on the bed),
  `render.py` (pictures, the dimensioned drawing and the paint guide), `gcode_check.py` (seams, lifts, toolpath plots).
- `slice/`: `changes.json`, `make_presets.py`, `build_3mf.py`.
- `out/stl/`: `planter_pot.stl`, `planter_legs.stl`, `leg_test_block.stl`, `leg_test_links.stl`.
- `out/renders/`: views, the cut, the tongue close-ups, the dimensioned drawing, the paint-by-number guide
  and the G-code plots.

Not in the repository (`.gitignore`): the sliced projects and G-code in `out/package/`, the preset files
`slice/printer.json`, `process.json` and `filament.json`, and `slice/work/`.
