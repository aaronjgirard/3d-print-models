# Point the printer's Obico agent at the self-hosted server

Updated 2026-12-23 23:25 MST

Run these yourself, on the printer, only while it is idle. Nothing here was run by Claude.

`moonraker-obico.cfg.selfhosted` (next to this file) is the printer's current
`moonraker-obico.cfg` with two changes: `url` points at the server on agirard-gpu, and the
`auth_token` line is gone (the new server issues its own when the printer links). A copy of the
current file, with its app.obico.io token, is on the Mac at
`~/.config/printwatch/moonraker-obico.cfg.app_obico_io_2026-12-23` (mode 600, never in git), and
step 2 keeps a second copy on the printer.

## Before you start

- The server is up: http://192.168.86.87:3334 shows the login page, and you can log in.
- Your account has an email address for alerts. Obico mails only the addresses listed at
  http://192.168.86.87:3334/accounts/email/, and the built-in root@example.com account starts
  with none. Add yours there; the confirmation email it sends also tests the server's mail.
- The printer is idle: `3dstatus` says `standby`, `complete` or `cancelled`, never `printing` or
  `paused`.

## Steps

1. Log in to the printer's shell (the `sovol` user):
   ```
   ssh sovol@192.168.86.229
   ```
2. Keep a copy of the current config, then point it at the new server:
   ```
   cd ~/printer_data/config
   cp moonraker-obico.cfg moonraker-obico.cfg.app_obico_io_2026-12-23
   sed -i 's#^url = https://app.obico.io#url = http://192.168.86.87:3334#' moonraker-obico.cfg
   grep '^url' moonraker-obico.cfg
   ```
   The last line must print `url = http://192.168.86.87:3334`.
3. Link the printer. The script stops the agent, removes the old token, links, and starts the
   agent again:
   ```
   ~/moonraker-obico/scripts/link.sh -c ~/printer_data/config/moonraker-obico.cfg
   ```
   - It warns "Moonraker-obico already linked!": answer `y`.
   - In the browser, logged in to http://192.168.86.87:3334, choose to add a printer, pick
     Klipper, and either click the printer it finds on the network or type the 6-digit code the
     script shows. Keep the terminal open until it says SUCCESS.
4. Check the link: the printer shows as online with a webcam picture in the web page, and
   `grep "Client Identified - Name: Obico" ~/printer_data/logs/moonraker.log | tail -1` shows a
   line from a moment ago.
5. In the web page, printer menu (three dots) > Configure:
   - "When potential failure is detected": **Pause the printer and notify me** (the server's
     default for a new printer; check it).
   - "When print is paused": the defaults are turn off the hotend heater, leave the bed on,
     retract 6.5 mm, lift Z 2.5 mm.
   - AI failure detection is on, for the printer and for each print.

## If the link fails

The printer's agent is version 2.0.7; the current one is 2.2.8. This printer's Moonraker has no
update manager, so update the agent by hand (`install.sh -U` alone only reinstalls its
dependencies), then repeat step 3:
```
cd ~/moonraker-obico
git status --short
git fetch --tags origin && git checkout v2.2.8 && ./install.sh -U
sudo systemctl restart moonraker-obico
```
`git status --short` must print nothing; if it lists files, stop. On this SV06 ACE it lists 10
files (checked 2026-12-23 at about 23:20 MST): Sovol modified the agent, so it stays as shipped. On a
printer whose folder was clean, this undoes an update:
`git checkout v2.0.7 && ./install.sh -U && sudo systemctl restart moonraker-obico`.

## To go back to app.obico.io

```
cd ~/printer_data/config
cp moonraker-obico.cfg.app_obico_io_2026-12-23 moonraker-obico.cfg
sudo systemctl restart moonraker-obico
```
The old token in that copy links it to the cloud printer again, as long as that printer still
exists in the Obico app.
