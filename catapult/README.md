# Candy cane catapult

Updated 2026-12-15 10:21 MST

A rolling catapult for Vlad that throws mini candy canes, after the cart-catapult in his Christmas
book: a box cart on four wheels, two towers, and a throwing arm with an oval spoon. A rubber band on
the arm's tail powers it. Everything is generated from `config.json` by `catapult.py`.

![cocked, with a mini candy cane in the spoon](out/renders/cocked_three_quarter.png)
![the name side](out/renders/cocked_name_side.png)

## Status

- 2026-12-11: designed, checked in code and sliced; not printed yet.
- Aaron's picks: mini candy canes (about 65 mm, 5 g), rubber band power, rolling wheels.
- 2026-12-11 12:29 MST: raised "VLAD" on the right-hand side wall (seen from behind), at Aaron's request; the `main`
  plate needs re-slicing for it (the fit coupon is unchanged).
- 2026-12-11 12:47 MST: fit coupon printed. The rod turned best in the 2-notch hole (0.35, the design value, kept)
  and pressed best into the 4-notch collar, so `press_clr` went from 0.08 to 0.24. Rebuilt, checked
  and re-sliced: `main` 3 h 45 min, 112 g; `wheels` 1 h 07 min, 21 g.
- 2026-12-11 12:49 MST: `main` plate started printing; it finished about 16:30 MST.
- 2026-12-11 16:33 MST: `wheels` plate started printing.
- 2026-12-11 17:42 MST: `wheels` plate finished (printer job history, read 2026-12-15).
- Next: assemble, fit the band.

## How it works

- Load a cane in the spoon, pull the spoon down until it rests on the back wall (-11.8 degrees), and
  let go. The band pulls the tail down, the arm swings up 57 degrees and hits the stop bar at 45
  degrees, and the cane leaves at about 45 degrees.
- **Band**: loop a rubber band around the low anchor bar between the towers (push a loop under the
  bar and pull the band through itself), then hook the other end over the tail into one of the three
  notches. The front notch is gentlest, the end notch strongest. From notch to anchor is 40 to 42 mm
  at rest and 57 to 66 mm cocked, so a #16 band (2.5 in) doubled, or a small hair elastic, is about
  right: it should be snug when the arm is up.

  ![where the band goes (cutaway): under the anchor bar front to back, both ends over one tail notch](out/renders/band_side.png)
- The arm can only touch the base at the back wall and the stop bar, so fingers stay clear of the
  pivot as long as he holds the spoon end.

## Parts and printing

| plate | parts | time, filament (track_pla, 4 walls, 25% gyroid) |
|---|---|---|
| `fit` | block with 4 loose holes, 4 press collars, 40 mm test rod | 23 min, 7.7 g |
| `main` | base (cart, towers, stop and anchor bars), arm, 2 axles, pivot rod, 2 caps | 3 h 45 min, 112 g |
| `wheels` | 4 wheels (black, to match the book) | 1 h 07 min, 21 g |

PLA on the High Temp Plate. Everything prints without supports: the horizontal holes are teardrops
pointing up, the stop bar is a diamond that bridges between the towers, the spoon has 45 degree
flanks, and the rods have a flat at 45 degrees so they print lying down.

## Fit coupon (print this first)

Bores printed 0.3 to 0.6 mm small on the marble-run fit test, so the pin fits are set from a coupon.
The notches count the step (1 notch = first value):

- **Block holes** (towers, base, arm: the rod must turn freely): radial clearance 0.25 / 0.35 / 0.45 /
  0.55 mm. Set `hole_clr` to the smallest one the rod turns in freely. Design value 0.35; the print chose 0.35.
- **Collars** (wheels and caps: must press on and stay): 0.00 / 0.08 / 0.16 / 0.24 mm. Set
  `press_clr` to the one that presses on by hand and does not pull off. Design value 0.08; the print chose 0.24. If the
  wheels end up loose, a drop of CA glue on the axle end holds them.

## Assembly

1. Push one axle through the base's front holes (it also runs through the tower feet) and press a
   wheel on each end, hub recess outward. Same at the back.
2. Set the arm between the towers, push the pivot rod through towers and hub, and press a cap on
   each end.
3. Fit the band (above).

## Design (mm, degrees; the values are in `config.json`)

- Cart 140 x 70, deck 4, walls 5 thick and 20 tall (front 16). Wheels 36 across, 8 wide, 24 tread
  grooves, on 6 mm axles 8 above the deck bottom; 10 mm ground clearance; track 90.
- Pivot 48 above the deck bottom and 30 forward of the middle; towers 7 thick with a 16 gap.
- Arm 12 x 12; spoon 100 from the pivot, 72 x 32 outside, bowl 66 x 26 x 10 deep; tail 38 long with
  notches at 22, 28 and 34. Stop bar touches the arm 32 from the pivot.
- Name: "VLAD" in Courier Prime Bold (from `../mom-planter/fonts`, SIL Open Font License 1.1), capital
  height 11, raised 1.0 on the outside of the right-hand wall between the wheels; `name_*` in
  `config.json` (empty `name_text` leaves it off). Needs `uharfbuzz` and `fonttools`.
- Rods: 6 across with a flat at 2.12 below the axis. Loose holes 6.7 (teardrop), press holes 6.48.

## Checks (`check.py`)

Every part is one closed solid; no parts overlap at rest, 0, 20 and 45 degrees; the arm sweeps
from rest to the stop without touching the base and cannot go 1 degree past the stop; the band clears
the hub (closest 11.9 mm from the pivot, hub radius 9).

## Rebuild

```bash
conda activate 3d-print-models
cd catapult
python check.py          # geometry checks
python export.py         # out/stl (one per part) and out/plate/{main,wheels,fit}
python render.py         # out/renders
./slice_plates.sh fit    # slice and open in Orca's preview (main, wheels, or all three by default)
```
Use `PAD=0` for the fit plate: the progress padding blows its G-code up to 99 MB.
