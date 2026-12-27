# Set up your own print-failure watchers for a Klipper printer

Updated 2026-12-26 23:56 MST

This guide sets up the two watchers in this folder on your own hardware. It is written so that a
person can follow it, or an AI agent can carry it out with the printer's owner. Every step ends
with a **Check**. Don't go on until the check passes.

- **printwatch** (`telemetry/`) reads the printer's state from Moonraker every few seconds and
  sends you an email or a Pushover alert when something goes wrong. It catches Klipper errors and
  shutdowns, `!!` console lines, failed or cancelled jobs, heaters off target, a stalled file
  position, filament runout and the printer dropping off the network. It never touches the
  printer, and it cannot see the print.
- **Obico** (self-hosted, `obico/`) looks at the camera picture and pauses the print when it sees
  spaghetti. It runs on your own computer, costs nothing, and has no monthly cap on detection.

`README.md` lists what each one can and cannot catch, and how they did on a real failure.

## Rules for whoever does this, person or agent

1. **Never change the printer while it prints or is paused.** Before any change on the printer
   (config edit, service restart, linking, file deletion), check its state:
   ```
   curl -s "http://$PRINTER_IP:7125/printer/objects/query?print_stats=state"
   ```
   Go ahead only if the state is `standby`, `complete`, `cancelled` or `error`. Read-only
   requests (GET) are fine at any time.
2. **printwatch stays alert-only.** Don't add anything that pauses, cancels or sends G-code to
   it. Whether Obico may pause a print is the owner's choice: explain what it does (step 6) and
   ask.
3. **Secrets never go in git or in a chat.** Passwords and tokens live only in the `.env` files
   below, with mode 600. When an agent does this, the owner types the keys in themselves.
4. **Docker commands:** an agent asks the owner before running them, or hands them over to run.

## What you need

- A Klipper printer with Moonraker (Mainsail or Fluidd) on your home network, and a USB camera
  on it for Obico.
- An always-on Linux computer on the same network (the **server**): systemd, Python 3.9 or
  newer, Docker with the Compose plugin, and at least 4 GB of memory (Obico's minimum; it used about
  2 GB here). No GPU is needed.
- An email account that can send by SMTP. For Gmail, that means 2-Step Verification plus an
  App Password.
- Optional: Pushover for phone alerts (free 30-day trial, then a one-time $4.99 on the phone
  that receives them), and Tailscale for reaching Obico away from home.

Fill in these values first. The commands below use them as shell variables:

| variable | example | what it is |
|---|---|---|
| `PRINTER_IP` | `192.168.1.20` | printer's address; Moonraker answers on port 7125 |
| `PRINTER_SSH` | `sovol@192.168.1.20` | login on the printer's own computer |
| `SERVER_IP` | `192.168.1.10` | the server's address on your network |
| `TZ_NAME` | `America/Denver` | time zone for the logs |

```
export PRINTER_IP=... PRINTER_SSH=... SERVER_IP=... TZ_NAME=...
```

## Step 1. Check the printer, camera and server

On the server:
```
curl -s "http://$PRINTER_IP:7125/server/info" | grep -o '"klippy_state": *"[a-z]*"'
curl -s "http://$PRINTER_IP:7125/printer/objects/list" | tr ',' '\n' | grep -E 'extruder|heater_bed|filament'
curl -s -o /tmp/snap.jpg "http://$PRINTER_IP/webcam/?action=snapshot" && file /tmp/snap.jpg
```
**Check:** `"klippy_state": "ready"`. The object list gives your heater names (`extruder`,
`heater_bed`; ignore driver entries like `tmc2209 extruder`) and your filament sensor's full name
(for example `filament_switch_sensor filament_sensor`); note them for step 3.
The snapshot is a JPEG, and a look at it shows the bed. If your camera URL differs, use the one
Mainsail shows under Settings, Webcams.

Then give the printer and the server fixed addresses in your router (DHCP reservations).
**Check:** both addresses are still the same after a reboot. If either one ever changes, the
printer loses Obico and printwatch loses the printer.

## Step 2. Alert channels

On the server, put the email settings in a file only you can read:
```
mkdir -p ~/.config/printwatch && chmod 700 ~/.config/printwatch
cat > ~/.config/printwatch/notify.env <<'EOF'
SMTP_SERVER=smtp.gmail.com
SMTP_PORT=587
MAIL_FROM=sender@gmail.com
MAIL_TO=you@example.com
SMTP_PASSWORD=your-app-password
EOF
chmod 600 ~/.config/printwatch/notify.env
```
Edit the values. `MAIL_FROM` is the account that sends; `MAIL_TO` is where alerts go.

For Pushover (optional):
1. Install Pushover on your phone and create an account.
2. Log in at https://pushover.net. Its front page shows **Your User Key**.
3. At https://pushover.net/apps/build, create an application (for example "3D printer"). It
   gives an **API Token**.
4. On the server, type them in (they don't go into your shell history):
   ```
   read -p "Pushover user key: " U; read -p "Pushover API token: " T
   printf 'PUSHOVER_USER=%s\nPUSHOVER_TOKEN=%s\n' "$U" "$T" > ~/.config/printwatch/pushover.env
   chmod 600 ~/.config/printwatch/pushover.env
   ```
   Stay in this shell: step 4 uses `$T` again.

**Check:** `ls -l ~/.config/printwatch` shows both files with `-rw-------`.

## Step 3. printwatch (telemetry watcher)

On the server:
```
git clone https://github.com/aaronjgirard/3d-print-models.git ~/3d-print-models
mkdir -p ~/printwatch && cp -r ~/3d-print-models/printwatch/telemetry ~/printwatch/
cd ~/printwatch/telemetry
python3 -m unittest discover -s tests
```
**Check:** `Ran 26 tests ... OK`. The tests replay a real calibration failure and one case per
alert, using their own settings (`tests/fixtures/printwatch_test.json`), so they pass before and
after you edit `printwatch.json`, and they never read your alert keys.

Now make your settings file and edit it. `printwatch.json` is git-ignored, so your own addresses
stay out of the repo:
```
cp printwatch.example.json printwatch.json
```

| key | set it to |
|---|---|
| `name` | short printer name; it starts every alert |
| `host` | `PRINTER_IP:7125` |
| `web_url` | `http://PRINTER_IP/` (Mainsail), added to every alert |
| `heaters` | your heater names from step 1, each with its tolerance in C |
| `sensor` | your filament sensor's full name from step 1, or `""` if there is none |
| `tz` | `TZ_NAME` |
| `mail_from_name` | sender name shown in the alert emails |
| `notify_env` | `["~/.config/printwatch/notify.env", "~/.config/printwatch/pushover.env"]` |
| `logdir` | `~/printwatch/telemetry/logs` |
| `look_file` | `~/.config/printwatch/looks.json` (optional, see below) |
| `look_url` | the camera page sent with a look ping, for example `http://SERVER_IP:3334/printers/1/control/` |

The other keys are timings in seconds (`interval` 5, `unreach_s` 60, `stall_s` 600,
`heat_grace_s` 60, `heatup_s` 900, `repeat_s` 1800) and limits on messages (`max_per_hour`,
`retries`, `retry_s`). The shipped values work for most printers.

```
python3 printwatch.py --once
python3 printwatch.py --test-message
```
**Check:** `--once` prints the printer's state, file position, temperatures and filament sensor.
`--test-message` prints `channels: email` (plus `pushover` if set up), and the message arrives.

Optional look points: for a print with a risky spot (a post standing on a tall support, a long
bridge), list the nozzle height in `~/.config/printwatch/looks.json`, in the format of
`looks.example.json`. When the nozzle passes it, printwatch sends a loud "look now" with the
camera link, so you can check the camera before a failure grows. The file is read at every print
start.

Run it as a service that starts at boot:
```
mkdir -p ~/.config/systemd/user
ln -s ~/printwatch/telemetry/printwatch.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now printwatch
sudo loginctl enable-linger "$USER"
```
**Check:** `systemctl --user is-active printwatch` says `active`, and
`tail ~/printwatch/telemetry/logs/printwatch_$(date +%F).log` shows `watcher start`.

## Step 4. Obico server

On the server:
```
git clone -b release https://github.com/TheSpaghettiDetective/obico-server.git ~/obico-server
cp ~/3d-print-models/printwatch/obico/server/docker-compose.override.yml ~/obico-server/
~/3d-print-models/printwatch/obico/server/make_env.sh ~/.config/printwatch/notify.env ~/obico-server
echo "PUSHOVER_APP_TOKEN=$T" >> ~/obico-server/.env      # only if you set up Pushover
```
- The override file runs the detection model on the CPU (no GPU needed) and caps each
  container at 2 CPUs and 2 GB of memory, so Obico leaves room for other work on the server.
  With an NVIDIA GPU you can follow Obico's GPU guide instead.
- `make_env.sh` writes `.env` (mode 600) with your email settings, the server's plain-http
  settings and sign-up turned off. It prints no secret.

```
cd ~/obico-server
docker compose config ml_api | grep -E 'image:|build:'
docker compose up -d
```
The first start downloads and builds images, which can take 10 to 30 minutes.
**Check:** the config shows `image: ghcr.io/thespaghettidetective/obico-ml-api-cpu:release`
and no `build:` line. After the start, `docker compose ps` shows `web`, `tasks`, `ml_api` and
`redis` running, `curl -s http://127.0.0.1:3334/hc/` prints `Okay`, and
`curl -s http://127.0.0.1:3333/hc/` prints `ok`.

Tell Obico which addresses it is reached at. It answers any other address with a server error
500:
```
docker compose exec web ./manage.py site --add $SERVER_IP:3334
docker compose exec web ./manage.py changepassword root@example.com
```
Obico builds every full link (timelapses and snapshots on its pages, links in emails and
Pushover messages) from the alphabetically first known address. Keep that `SERVER_IP:3334`,
so every link works on every computer at home. For Tailscale, do not add the Tailscale
address as a site (a `100.x` address sorts first and takes over the links). Share the
server's home address over Tailscale instead:
```
sudo tailscale set --advertise-routes=$SERVER_IP/32
```
and approve the route in the Tailscale admin page (Machines, the server, its Subnets
section). Phones and laptops on Tailscale then reach `http://SERVER_IP:3334` from anywhere.
**Check:** with Wi-Fi off and Tailscale on, a phone's browser opens `http://SERVER_IP:3334`.

Then, in a browser:
1. Go to `http://SERVER_IP:3334` and log in as `root@example.com` with the password you just
   set.
2. Go to `http://SERVER_IP:3334/accounts/email/` and add your own email address. Make it
   primary, then remove `root@example.com`. Obico emails only the addresses listed on this page,
   and the built-in account starts with none. From then on, you log in with your address.

**Check:** the confirmation email from that page arrives, which proves the server can send mail.

## Step 5. Point the printer at your server

Check that the printer is idle (rule 1). Then log in to it with `ssh $PRINTER_SSH`.

**If the printer has no Obico agent yet:**
```
cd ~ && git clone https://github.com/TheSpaghettiDetective/moonraker-obico.git
cd moonraker-obico && ./install.sh
```
When it asks for "The Obico Server", enter `http://SERVER_IP:3334`. Then continue with
"Link it" below.

**If the agent is already linked to app.obico.io** (some printers ship with it): keep a copy of
its config, then change the address and relink:
```
cd ~/printer_data/config
cp moonraker-obico.cfg moonraker-obico.cfg.app_obico_io
sed -i "s#^url = .*#url = http://$SERVER_IP:3334#" moonraker-obico.cfg
grep '^url' moonraker-obico.cfg
~/moonraker-obico/scripts/link.sh -c ~/printer_data/config/moonraker-obico.cfg
```
(`$SERVER_IP` must be set in this shell on the printer too.) The `grep` should print your
server. `link.sh` asks for the printer's sudo password, warns "already linked" (answer `y`),
then shows a passcode and waits. Don't press Enter there.

**Link it:** in the browser at `http://SERVER_IP:3334`, go to Printers, then Link New Printer,
then Klipper. Click **Link Now** next to your printer, or **Switch to Manual Linking** and type
the passcode from the terminal. If the script asks about crash reports, either answer is fine.

**Check:** the terminal says SUCCESS. The printer card in Obico shows a camera picture within a
minute. On the server,
`curl -s "http://$PRINTER_IP:7125/server/files/moonraker.log" | grep "Client Identified - Name: Obico" | tail -1`
shows a line from a moment ago.

To go back to app.obico.io: copy `moonraker-obico.cfg.app_obico_io` back over
`moonraker-obico.cfg`, then run `sudo systemctl restart moonraker-obico`.

Optional: the agent logs only errors by default. For a log that shows its normal activity, set
`level = INFO` under `[logging]` in `moonraker-obico.cfg` and run
`sudo systemctl restart moonraker-obico` (the agent rotates its own log at 10 MB).

Updating the agent: if Mainsail's Update Manager lists `moonraker-obico`, update it there.
Otherwise run `git status --short` in `~/moonraker-obico` first. If it lists changed files, the
printer maker modified the agent (the SV06 ACE ships upstream 2.0.3 with Sovol's edits to 10
files, reporting itself as 2.0.7), and an update would overwrite those edits: leave it. If it
prints nothing, update with
`git fetch --tags origin && git checkout <latest tag> && ./install.sh -U && sudo systemctl restart moonraker-obico`
(`install.sh -U` alone only reinstalls the agent's dependencies).

## Step 6. Choose what Obico does on a failure

Before choosing, the owner should know what a pause does. When the model's smoothed score
crosses its threshold, Obico pauses the print, turns the hotend heater off, leaves the bed on,
retracts 6.5 mm and lifts Z 2.5 mm, then notifies you. The print waits until you resume or cancel
it from Obico, Mainsail or the printer's screen. A false alarm (fine strands, odd lighting) costs
a paused print; a missed alarm costs filament and time. The other choice is to notify only.

In Obico: on the printer card, click the three-dot menu, then Configure (or go to
`http://SERVER_IP:3334/printers/1/`):
- "When potential failure is detected": **Pause the printer and notify me** or **Just notify
  me**.
- "When print is paused,": heater, bed, retract and lift settings.
- "AI failure detection sensitivity": the middle setting is a good start.

Under Preferences, then Notifications, check Email, and under Pushover paste your **User Key**.
If a page doesn't load right after a `docker compose up -d`, wait two minutes while the web
container starts.

**Check:** the settings stay saved after reloading the page.

The Obico phone app can use your server too. Log out, tap the wrench at the top left of the
login screen, enter `http://SERVER_IP:3334`, and log in.

## Step 7. Test both

On the server:
```
cd ~/printwatch/telemetry && python3 printwatch.py --test-message
curl -s -G http://127.0.0.1:3333/p/ --data-urlencode "img=http://$PRINTER_IP/webcam/?action=snapshot"
```
**Check:** the test message arrives, and the second command prints `"detections": []` for a
clean bed. Each detection box it lists has a confidence; Obico adds them up frame by frame to
decide when to warn and pause.

To see how Obico would have scored a failed print of your own, extract one frame per layer from
a timelapse and run `obico/test/score_frames.py` on them (see `--help`). It feeds each frame to
the model and replays Obico's warning and pause rule. One catch: on a server with ufw dropping
incoming traffic, the model's container can't fetch frames from a port on the server itself. Copy
the frames into the container and serve them from there, as `README.md` describes.

## Step 8 (optional). Delete old timelapses automatically

Timelapses fill a printer's small disk. `cleanup/timelapse_prune.py` deletes the ones older than
`keep_days` through Moonraker's file API, and reads the printer state before every deletion, so it
never deletes anything while a print is running or paused. On the server:
```
mkdir -p ~/printwatch && cp -r ~/3d-print-models/printwatch/cleanup ~/printwatch/
cd ~/printwatch/cleanup
python3 -m unittest discover -s tests
```
Copy `timelapse_prune.example.json` to `timelapse_prune.json` and edit it: `host` (`PRINTER_IP:7125`),
`keep_days`, `tz`, `logdir`. Then:
```
python3 timelapse_prune.py --dry
ln -s ~/printwatch/cleanup/timelapse_prune.service ~/printwatch/cleanup/timelapse_prune.timer ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now timelapse_prune.timer
```
**Check:** the tests print `Ran 6 tests ... OK`. `--dry` lists the files it would delete and
deletes nothing. `systemctl --user list-timers timelapse_prune.timer` shows the next run (03:15
and 15:15 by default, set in `timelapse_prune.timer`).

## Step 9 (optional). Keep a copy of the Obico agent's log

The agent's log stays on the printer, capped in size. `agentlog/agentlog.py` copies its new lines
to the server every 5 minutes, read-only, with the agent's token hidden. On the server:
```
cp -r ~/3d-print-models/printwatch/agentlog ~/printwatch/
cd ~/printwatch/agentlog
python3 -m unittest discover -s tests
```
Copy `agentlog.example.json` to `agentlog.json` and edit it: `host` (`PRINTER_IP:7125`), `tz`,
`archive`, `keep_days`. Then:
```
python3 agentlog.py
ln -s ~/printwatch/agentlog/agentlog.service ~/printwatch/agentlog/agentlog.timer ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now agentlog.timer
```
**Check:** the tests print `Ran 8 tests ... OK`. The first run prints `archived N bytes`, the
size of the agent's log, and a second run prints nothing. `grep -c "<redacted>"` on the archive
file counts the hidden tokens.

## Troubleshooting

| symptom | cause and fix |
|---|---|
| Obico page gives a server error 500 | that address isn't a known site: `docker compose exec web ./manage.py site --add <ip:port>` |
| page doesn't load just after a restart | the web container is still starting; wait about two minutes |
| no Obico emails | your address isn't listed at `/accounts/email/` |
| password reset link doesn't work | the link uses the first known address (next row); open it on a device that reaches that address, or set the password on the server: `docker compose exec web ./manage.py changepassword <email>` (this command needs the address in exactly the case it was saved, unlike the login page) |
| links in Obico's alert emails don't work, or a timelapse won't play on one computer | Obico builds every link from the alphabetically first known address (`site --add` list), which that computer can't reach. Make `SERVER_IP:3334` the first (Step 4), then rewrite the stored links with `obico/server/relink_media_host.py` (instructions in the file) and `docker compose restart web tasks` |
| the phone number won't save | Obico sends texts only through Twilio, which needs `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` and `TWILIO_FROM_NUMBER` in `.env`; use Pushover or email instead |
| no camera picture in Obico | the camera stalled (a green or magenta picture is the same thing): restart crowsnest while the printer is idle |
| printwatch says the printer is not reachable | the printer is off or changed address; the note becomes an alert only during a print |
| the agent's log is empty | it logs at `ERROR` by default; see the end of step 5 |
| a power cut or rotation lost agent log lines | keep a copy on the server (step 9) |

## Day to day

| | printwatch | Obico |
|---|---|---|
| status | `systemctl --user status printwatch` | `cd ~/obico-server && docker compose ps` |
| stop, start | `systemctl --user stop printwatch`, `start` | `docker compose stop`, `start` |
| after a settings change | `systemctl --user restart printwatch` | `docker compose up -d` |
| logs | `~/printwatch/telemetry/logs/printwatch_YYYY-MM-DD.log` | `docker compose logs --tail 50 web` (or `tasks`, `ml_api`) |
| update | `git pull` in `~/3d-print-models`, copy `telemetry/` again, restart | `git pull` in `~/obico-server`, then `docker compose up --build -d` |

Obico recommends agent (Obico for Klipper) 2.2.7 or later, but older ones keep working; see the
end of step 5 before updating one. Back up `~/obico-server/.env`,
`~/obico-server/backend/db.sqlite3` and `~/obico-server/backend/.django_secret_key`.
