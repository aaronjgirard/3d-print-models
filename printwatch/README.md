# printwatch: two print-failure watchers for the SV06 ACE

Updated 2026-12-24 16:01 MST

To set up the same watchers for your own Klipper printer, follow [`SETUP.md`](SETUP.md). This
README describes the setup for my SV06 ACE.

Two watchers run on agirard-gpu, and nothing new is installed on the printer itself:

| | `telemetry/` (printwatch) | `obico/` (self-hosted Obico) |
|---|---|---|
| reads | Moonraker status, console and job history every 5 s (GET requests only) | a camera picture every few seconds while printing |
| does | emails you | pauses the print and emails you |
| runs as | systemd user service `printwatch` | docker compose in `~/obico-server` |
| cost | none | none (AGPL-3.0 server, CPU model, no detection-hour cap) |

## What each can and cannot catch

**printwatch catches:**
- a Klipper error or shutdown
- any `!!` console line
- a job ending `cancelled`, `error` or `klippy_shutdown`
- a heater more than 10 C (hotend) or 5 C (bed) off target for 60 s during a print, or not
  reaching target within 15 min
- a file position that stops moving for 10 min while printing
- the filament sensor reporting no filament
- the printer dropping off the network for 60 s mid-print

It also sends one line at print start and one at print end, and a loud "look now" with a link
to Obico's camera page when the nozzle passes a height listed for that file in the look file (see
below), so a risky spot such as a post standing on a tall support can be checked in time. Its test replays the
2026-12-22 22:43 to 22:47 MST calibration failure and produces the alert
"print cancelled after 3m34s: Z endstop trigger position calibration failed 5 times in a row".

**printwatch cannot:**
- see the print. Spaghetti, a layer shift, a part knocked off the bed, or a clog while the file
  keeps advancing all look normal to it. Replayed, the 2026-12-22 spaghetti job gives only
  "print completed".
- pause anything. It is alert-only by design.

**Obico catches** spaghetti and strings large enough for the camera to show. On the 587
timelapse frames of the 2026-12-22 maze tube (`obico/test/scores_20261223.csv`):
- the 256 clean layers scored 0, with no false alarms;
- it would have warned at layer 333 (00:01 MST) and paused at layer 346 (00:04 MST), about
  17 min after the strings began (layer 258, 23:47 MST) and 42 min before the print ended.

Sensitivity between 0.8 and 1.2 moves the pause only between layers 341 and 353.

**Obico cannot:**
- catch small or early failures in this camera's picture. The image is 640x480, dark at night,
  and has glare from the toolhead light: strings visible from layer 258 scored 0 until layer
  290, and its peak score was 1.6, against about 7.5 for a clear spaghetti photo.
- see Klipper errors, heater faults or runout (printwatch covers those);
- work while the camera is stalled (green or magenta picture: restart crowsnest when the printer
  is idle);
- see the far side of the part, under-extrusion, or printing in air from a clog.

It missed a real failure on 2026-12-24: on the loop_l print (01:09 to 05:06 MST, Silk Rainbow) the
inlet post, printed on a tree support 95 mm up, came away and its top printed in air as a tuft of
strings beside the nozzle. Obico scored all 1351 frames: 3 had a detection, the highest 0.12 (a pause
needs a smoothed score near 0.8), so it never warned. In the frames the strings are thin and pale,
high up, partly behind the slide and against a bright white wall. Failures like this, small and up
at the nozzle on a tall part, are below what this camera shows.

It can also pause a good print by mistake on fine strands (it did on the string tree's first
needles, 2026-12-05).

## printwatch (telemetry)

Files: `telemetry/printwatch.py`, settings in `telemetry/printwatch.json` (printer address,
thresholds, time zone, log folder), `telemetry/printwatch.service`, tests in `telemetry/tests/`.
Alerts go by email through the home-upkeep sender (`~/.config/home_upkeep/notify.env` on
agirard-gpu) and by Pushover (keys in `~/.config/printwatch/pushover.env`, set up 2026-12-23
22:44 MST).

On agirard-gpu:
```
systemctl --user status printwatch          # is it running
systemctl --user stop printwatch
systemctl --user start printwatch
systemctl --user restart printwatch         # after editing printwatch.json
tail -f ~/printwatch/telemetry/logs/printwatch_$(date +%F).log
journalctl --user -u printwatch -n 50       # crashes and tracebacks
```
Each log line reads `2026-12-23 08:36:44 MST  INFO   print completed: ...`, with one file per
day. `NOTE` lines are logged only, while `INFO` (start and end) and `ALERT` lines are also sent.

**Look points:** `~/.config/printwatch/looks.json` on agirard-gpu lists, per print file pattern,
the nozzle heights at which to send "look now" (Pushover priority 1, with the camera link
`look_url`). It is read again at every print start, so adding a point needs no restart, and it is
kept outside the code folder so a redeploy never overwrites it. `telemetry/looks.example.json`
shows the format:
```
{"loop_l*": [{"z": 95, "note": "inlet post starts on its support tree"}]}
```
Patterns match the file name without case (`*` and `?` as wildcards); keys starting with `_` are
comments. Heights are not counted before the slicer's first layer starts, so the bed probe at the
start cannot set one off. Added 2026-12-24 after the loop_l miss; a test ping reached email and
Pushover at 07:18 MST.

Checks, in `~/printwatch/telemetry` (or `telemetry/` here):
```
python3 printwatch.py --once                # read the printer once and print the snapshot
python3 printwatch.py --test-message        # send one test message on every channel
python3 -m unittest discover -s tests       # 26 tests, including the 2026-12-22 replay
python3 printwatch.py --replay tests/fixtures/2026-12-22_calibration_failed.jsonl --dry --logdir /tmp/pw
```

Deploy a change from the Mac, then restart:
```
rsync -a --exclude logs/ --exclude __pycache__/ ~/3d-print-models/printwatch/telemetry/ agirard-gpu:printwatch/telemetry/
ssh agirard-gpu systemctl --user restart printwatch
```
The unit file is linked as `~/.config/systemd/user/printwatch.service` and enabled, and
lingering is on, so it starts at boot without a login.

## Obico (self-hosted)

- Web page and phone app: http://192.168.86.87:3334, at home and, with Tailscale on, from
  anywhere: agirard-gpu shares that one address over Tailscale (route `192.168.86.87/32`,
  approved 2026-12-24). Log in with your email address.
- Server: `~/obico-server` on agirard-gpu, `release` branch. It uses the CPU model and no GPU,
  with limits in `docker-compose.override.yml` (from `obico/server/`): 2 CPUs and 2 GB each for
  `web`, `tasks` and `ml_api`, and 512 MB for `redis`. About 2 GB is in use.
- Email settings are in `~/obico-server/.env` (mode 600), written by `obico/server/make_env.sh`
  from the home-upkeep sender, plus `PUSHOVER_APP_TOKEN` for Obico's Pushover alerts.
- Printer settings, checked in the server's database at 2026-12-23 22:15 MST:
  - pause and notify on failure: hotend heater off, bed left on, retract 6.5 mm, lift Z 2.5 mm;
  - sensitivity 1.0, detection on;
  - email on failure, pause, print done and filament change.

  Change them on the printer card's three-dot menu, then Configure, or at
  http://192.168.86.87:3334/printers/1/.
- After a pause, resume or cancel from the Obico page, Mainsail or the printer's screen.

In `~/obico-server` on agirard-gpu:
```
docker compose ps                     # four containers: web, tasks, ml_api, redis
docker compose stop                   # stop Obico; the printer keeps printing unwatched
docker compose start
docker compose logs --tail 50 web     # or tasks, ml_api
docker compose down && docker compose up -d
```
The containers restart by themselves after a reboot (`restart: unless-stopped`).

The printer side (moonraker-obico agent, pointed at this server) was linked at
2026-12-23 22:14 MST with `obico/printer/APPLY_WHEN_IDLE.md`. Only the printer's
`moonraker-obico.cfg` changed; the earlier app.obico.io copy is
`moonraker-obico.cfg.app_obico_io_2026-12-23` next to it. The rollback steps are in that file.
The agent logs at `INFO` since 2026-12-23 23:23 MST. It reports version 2.0.7, but it is Sovol's
modified copy: upstream 2.0.3 (commit 3ceb085) with 40 lines added and 28 removed across 10 files.
It is not updated to 2.2.8, because an update would overwrite Sovol's changes, and it works.

The frame test is `obico/test/score_frames.py`. It feeds frames to the model's `/p/` endpoint
and replays Obico's warning and pause rule. Because ufw on agirard-gpu drops traffic from
containers to the host, the 2026-12-23 run served the frames from inside the `ml_api`
container (`docker compose cp` of the frames, then `python -m http.server` there), with
`--bind '' --seen 127.0.0.1 --port 8000`.

## Timelapse cleanup

`cleanup/timelapse_prune.py` runs on agirard-gpu from a systemd timer at 03:15 and 15:15. It
deletes the printer's timelapse videos and preview images older than `keep_days` (21, in
`cleanup/timelapse_prune.json`) through Moonraker's file API, the same way Mainsail's Timelapse
page deletes them. It reads `print_stats.state` before every deletion and deletes nothing while
a print is running or paused, so a run during a long print is skipped and the next one catches
up. Each run adds to `~/printwatch/cleanup/logs/timelapse_prune_YYYY-MM-DD.log`.

On agirard-gpu:
```
systemctl --user enable --now timelapse_prune.timer    # switch it on
systemctl --user disable --now timelapse_prune.timer   # switch it off
systemctl --user list-timers timelapse_prune.timer     # next run
python3 ~/printwatch/cleanup/timelapse_prune.py --dry  # list what would go, delete nothing
python3 ~/printwatch/cleanup/timelapse_prune.py --days 0   # delete every timelapse now
cd ~/printwatch/cleanup && python3 -m unittest discover -s tests   # 6 tests
```

## Obico agent log copy

The printer's Obico agent logs at `INFO` to `~/printer_data/logs/moonraker-obico.log` on the
printer only, where it caps the log at 30 MB and a power cut can lose the last lines.
`agentlog/agentlog.py` keeps a safe copy on agirard-gpu: a systemd timer runs it every 5 minutes,
and each run reads only the bytes added since the last one through Moonraker's read-only log root
(HTTP range requests), hides the printer's Obico token, and appends the complete lines to
`~/printwatch/agentlog/archive/moonraker-obico_YYYY-MM-DD.log` (named by the day they were
copied; files older than 365 days are deleted). It follows the agent's own rotation and changes
nothing on the printer. The agent writes its times in UTC, and right after a boot, until the
printer's clock syncs, its lines carry a 2023 date.

The first run, 2026-12-23 23:56 MST, copied the agent's whole log, which begins 2026-01-08 (14047 lines, 278 of them dated 2023 from boots before the clock synced),
into `moonraker-obico_2026-12-23.log`, identical to the printer's apart from the hidden token.

On agirard-gpu:
```
systemctl --user list-timers agentlog.timer            # next run
systemctl --user disable --now agentlog.timer          # stop copying
systemctl --user enable --now agentlog.timer           # start again
tail -f ~/printwatch/agentlog/archive/moonraker-obico_$(date +%F).log
cd ~/printwatch/agentlog && python3 -m unittest discover -s tests   # 8 tests
```

## Notes

- The Obico page answers only to the addresses it knows (`192.168.86.87:3334`,
  `agirard-gpu.tailde5491.ts.net:3334` and `localhost:3334`). Any other address, the Tailscale
  IP 100.82.83.80 included, gives a server error 500. Add one with
  `docker compose exec web ./manage.py site --add <ip:port>`, but see the next note first.
- Obico builds every full link (timelapses and snapshots on its pages, links in emails and
  Pushover messages) from the alphabetically first known address, and stores the media links
  with that address in them. Until 2026-12-24 that was `100.82.83.80:3334`, which the Mac
  doesn't reach (it isn't on Tailscale), so timelapses wouldn't play there. The Tailscale site
  was renamed to its Tailscale name, which sorts after `192.168.86.87:3334`, and the 25 stored
  links were rewritten with `obico/server/relink_media_host.py` (instructions in the file; it
  reports only, until run with `APPLY=1`; then restart `web` and `tasks`). Any address added
  later must sort after `192.168.86.87:3334`, or it takes over every link.
- Obico mails only the addresses listed at http://192.168.86.87:3334/accounts/email/.
- Texts to a phone number need a Twilio account set in `.env`. Without one, the phone number
  field doesn't save.
- The printer reaches the server at 192.168.86.87, agirard-gpu's Wi-Fi address. Both it and the
  printer's 192.168.86.229 are reserved in the Google Nest Wifi (Google Home app, DHCP IP
  reservations, 2026-12-23 23:25 MST), so they shouldn't change. If one ever does, the printer's
  `url` line or `host` in `printwatch.json` must change with it.
