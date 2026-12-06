# Scarf joint seam test

Updated 2026-12-05 21:50 MST

Two identical round cylinders, 30 mm across and 25 mm tall, printed side by side on one plate, to see whether
OrcaSlicer's scarf joint seam hides the vertical seam line on round walls (Aaron asked for it 2026-12-02, after the
seam stacked into a line on a print). The raised letter on top says which is which:

| piece | seam |
|---|---|
| **A** (left on the bed) | the usual: `Quality > Seam > Seam position = Aligned`, scarf off |
| **S** (right on the bed) | the same, plus `Quality > Seam > Scarf joint placement = Contour` (`seam_slope_type = external`), set on that object only |

Everything else is the `drain_funnel_l` presets (Hyper PLA+ blue, 0.2 mm, 3 walls, 10% adaptive cubic), with no
supports and no brim. About 23 min, `seam_test_hyperblue_PLA_0.20mm_23m.gcode` (local, git-ignored).

What the G-code shows (`seams_in_gcode.png`, read from the sliced file): on both pieces every layer's seam is in the
same place, a line down the side facing +x on the bed, which is the right-hand side when you read the letter from the
front (A about 5 deg, S about 15 deg round from +x). On A each loop of the outer wall runs at full height and stops
where it started. On S each loop starts 0.19 mm low, climbs to full height over 20 mm, and its end runs on over that
ramp, so the two ends overlap instead of meeting in a bump.

What to look at on the print: the right-hand side of each cylinder (letter facing you). Run a fingernail down the
seam line and look at it at a low angle under a light. Scarf wins if its line is fainter and smoother; check also for
a slightly thin or rough patch where the ramp starts, which is how a scarf seam goes wrong.

## Result

Not printed yet.

## Rebuild

```bash
conda activate 3d-print-models
python seam_test.py                 # STLs, seam_test.3mf (S with the scarf), slice, seams_in_gcode.png
open -a OrcaSlicer out/plate_1.gcode
```
