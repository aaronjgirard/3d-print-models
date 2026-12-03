# SV06 ACE filament sensor: false runout pauses, evidence for Sovol

Updated 2026-12-03 03:37 MST

Built from the printer's own Klipper logs (read through Moonraker, nothing changed on the printer). The printer logs in UTC; times below are MST, converted from the log rollover lines (`Log rollover at ... 00:00:00` = 17:00 MST the day before).

## What the logs show

Ten `Filament Sensor filament_sensor: runout event detected` lines between 2026-11-25 and 2026-11-28, all during prints, on three different PLA spools (`runout_events.csv`, excerpts in `runout_excerpts.txt`).

| Time (MST) | Print | Filament | After the trip |
|---|---|---|---|
| 2026-11-25 18:01, 18:05 | epitrochoid_keel_v4 | matte PLA | already paused while a partial clog was being cleared; may be genuine, left out of the count |
| 2026-11-25 18:22, 18:35, 19:00, 19:28, 19:57 | epitrochoid_keel_v4 | matte PLA | paused, resumed at the same file position |
| 2026-11-26 02:02, 06:07 | epitrochoid_3tube | Hyper PLA red | paused overnight, resumed at the same file position |
| 2026-11-28 18:11 | plinko_2out_v2_2tube | Hyper PLA blue | paused, resumed at the same file position |

For the eight clean trips the log reads: runout event, `Pause Print!`, `Print resumming!`, `Starting SD card print` at the position where it stopped, with no unload or load in between. Sovol's own `RESUME` macro (Macro.cfg line 299) refuses to resume while the sensor reads no filament, so at every resume the sensor read filament present again with the same filament loaded: the switch opened briefly while filament was in it.

2026-12-02 22:09 to 22:29 and 23:38 to 2026-12-03 03:34 (two ABS prints, about 4 h 15 min logged, the second to completion): a read-only logger subscribed to the sensor state saw `filament_detected` stay true the whole time, summary `0 not-detected events` (`sensor_2026-12-02_2209.log`, `sensor_2026-12-02_2340.log`). The sensor was switched off for those prints (`enabled=0`), which stops the pause but not the reading.

## Sovol macro note

Macro.cfg checks `printer['filament_switch_sensor filament_sensor'].enable` in three places (lines 132, 275, 299, `printer_info.txt`). Klipper reports that field as `enabled`, so `enable` is undefined:
- line 132 (`END_PRINT`) never retracts at the end of a print;
- line 275 (`RESUME` after a filament change) never checks the sensor;
- line 299 (`RESUME`, normal) blocks on an empty reading even when the sensor is switched off.

## Files

- `runout_events.csv`: one row per trip (time, Klipper time, log file and line, print, filament, pause and resume positions)
- `runout_excerpts.txt`: the log lines around each trip
- `printer_info.txt`: the sensor section of printer.cfg, Klipper and MCU versions, the three macro lines
- `sensor_2026-12-02_2209.log`, `sensor_2026-12-02_2340.log`: the read-only logger during the 2026-12-02 prints
- `email_to_sovol.md`: draft message (kept local, not in the repo)
