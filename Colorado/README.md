# Colorado relief (125 mm, VE 10x, four colours)

Updated 2026-12-17 20:49 MST (190 mm files removed; 20:48 square-root heights tried and rejected, linear 10x kept; 20:47 square-root option added to make_colorado.py; 20:40 colours now olive, almond from 2000 m, brown from 3000 m, white; 20:36 brown and olive swapped, then put back; 20:34 made 125 mm wide, base raised to 6 mm for more wall around the name; 19:47 first version at 190 mm)

A relief of the whole state, 125 mm across the south line, with vertical exaggeration 10x, "COLORADO" recessed into the south wall, and four colours from filament swaps at set elevations: olive for the plains and the low western valleys, almond for the foothills, parks and mesas, brown for the high country, and white for the summits. Built by `make_colorado.py` from `config.json`; every number below comes from that config.

![oblique view from the south](colorado_125mm_10x_oblique.png)

## Geometry
- Outline: the state lines, 37 to 41 N and 102 02' 48" to 109 02' 48" W, in a Lambert conformal conic projection (standard parallels 37.5 and 40.5 N, central meridian 105.5467 W, NAD83). The north and south lines are parallels, so they curve as on a map (about 1.2 mm across the print) and the north line is 118.2 mm long, 5.5% shorter than the south line.
- Scale: 125 mm = 623 km along the south line, 1 mm = 4985 m (1:4,984,737). Footprint 125.0 x 90.2 mm.
- Surface: $z = 6 + 10 \cdot (h - 1000) / 4984.7 = 6 + 0.002006\,(h - 1000)$ mm for elevation $h$ in metres, over a flat bottom at $z = 0$. Nodes every 0.25 mm (1246 m on the ground), each a bilinear sample of the DEM smoothed to about that spacing. Elevations at the nodes inside the state run from 1024 m (the Arkansas River at the Kansas line) to 4120 m (the Mosquito Range by Mount Lincoln, 4356 m); the smoothing takes the summits down by a few hundred metres (Mount Elbert is 4401 m). The top of the print is 12.26 mm and the plains wall is 6.05 mm at its lowest.
- Name: "COLORADO", Arial Bold, 5 mm cap height (as on the 127 mm Rainier), 38.8 mm wide, recessed 0.8 mm into the south wall at z 1.7 to 6.7 mm, centred on the central meridian and bent to follow the wall's curve so the depth is the same along it. The text spans 106.63 to 104.46 W; the wall top along it is at least 8.40 mm (2199 m, west of Raton Pass), 1.70 mm above the letters.
- `colorado_125mm_10x.stl`: 361,434 triangles, one closed solid (genus 0), 88.7 cm3.

## Colours
Each band starts at the layer boundary nearest its elevation (0.25 mm first layer, then 0.20 mm, so one layer is about 100 m of elevation), and a `PAUSE` before that layer is the filament swap. Shares are of the map area; grams are the extrusion in each band before purging.

| band | from | z cut | first layer | share of map | filament |
|---|---|---|---|---|---|
| olive | base | 0 mm | 1 | 50.0% | 36.3 g |
| almond | 2000 m | 8.05 mm | 41 | 37.8% | 7.0 g |
| brown | 3000 m | 10.05 mm | 51 | 10.5% | 0.9 g |
| white | 3600 m | 11.25 mm | 57 | 1.7% | 0.03 g |

The snow line is at 3600 m (about 11,800 ft, just above treeline), so the white covers the crest of every main range. At 3800 m it covered only 0.4% of the map at 190 mm and showed as specks, because the nodes average the summits down. The almond tongue reaching east onto the plains is the Palmer Divide (Black Forest, above 2000 m), and the almond dot near the southeast corner is Mesa de Maya; both are real. The text lies wholly in the olive base band.

## Print
- `colorado_125mm_10x_4color_PLAplus_0.20mm_2h49m.gcode` (local only, G-code is not committed): sliced 2026-12-17 with `../cli_slice` (style `relief`: 0.20 mm layers, 15% adaptive cubic, 5 mm brim, PLA+ 2.0 preset at 220/210 C first/other layers), then the three pauses added with `add_color_pauses.py`. 61 layers, 12.25 mm, 44.2 g. Klipper estimate 2h49m with margin, plus the time at the three swaps.
- At each pause the screen shows "Load almond", "Load brown" or "Load white". Start the print with olive loaded. Unload, load that colour, extrude until it runs clean, pull the strand off the nozzle, then Resume in Mainsail. A `PAUSE` rather than a colour change (`M600`), as on the advent calendar fronts: `PAUSE` is the ACE preset's own pause command, the one Klipper runs on a filament runout.
- The white band is only the top 5 layers of the highest ridges (0.03 g), so nearly all the white at that swap goes to the purge.

## 190 mm version (superseded)
The first build, 190.0 x 137.1 mm (1:3,279,432), base 6 mm, 7 mm text at z 1.5 to 8.5 mm, top 15.69 mm, 233.6 cm3; bands start at layers 46, 61 and 70; 106.2 g and 6h50m. Its files were removed on 2026-12-17 (the names stay git-ignored); `python make_colorado.py --config config_190mm.json --render` rebuilds the STL and renders.

## Data
SRTM15+ V2.7 at 15 arc-seconds (SRTM on land), read through the GMT remote data server with pygmt (`igpp` 15s) and cached in `dem/` (git-ignored):
- Tozer, B., D. T. Sandwell, W. H. F. Smith, C. Olson, J. R. Beale, and P. Wessel (2019). Global bathymetry and topography at 15 arc sec: SRTM15+. *Earth and Space Science*, 6, 1847-1864. https://doi.org/10.1029/2019EA000658

## Rebuild
```bash
conda activate 3d-print-models
python make_colorado.py --render                              # STL, band table, colour preview PNGs
python make_colorado.py --config config_190mm.json --render   # the 190 mm version
python make_colorado.py --vexag 15 --name colorado_125mm_15x  # another exaggeration
python make_colorado.py --zmode sqrt --sqrt-zero 1000 --name colorado_125mm_sqrt1000   # square-root heights (tried, not used)
cd ../cli_slice && OPEN=0 ./slice.sh relief ../Colorado/colorado_125mm_10x.stl 0 ../Colorado/slice
cd ../Colorado && python add_color_pauses.py slice/plate_1.gcode    # same --config and --vexag as the build
```
Square-root heights (`z_mode sqrt`, as on Anson Liu's USA of Plastic maps) were tried on 2026-12-17, with the root taken from sea level and from 1000 m and the top matched to 10x: they stretch the plains and flatten the mountains, the opposite of what this map is for, so it stays linear.

The colour bands, base, text and scale are all in `config.json`. `add_color_pauses.py` reads the band heights from the config and finds each band's first layer in the G-code by its height, so rebuild and re-slice before re-adding the pauses after changing a band, the base or the exaggeration.
