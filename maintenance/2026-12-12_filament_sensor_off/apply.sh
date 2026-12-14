#!/usr/bin/env bash
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
##############################################################################
## apply.sh: start the SV06 ACE with the filament runout sensor off, until the
## replacement sensor arrives. Run from this folder on the Mac, only when the
## printer is idle (it refuses during a print). Updated 2026-12-12 07:40 MST.
##
## Steps:
##   1. copy filament_sensor_off.cfg into printer_data/config
##   2. back up printer.cfg to printer.cfg.before-sensor-off and add
##      [include filament_sensor_off.cfg] after [include light.cfg]
##   3. FIRMWARE_RESTART and check the sensor reports enabled = false
##
## Undo (new sensor fitted): delete the include line from printer.cfg (or copy
## printer.cfg.before-sensor-off back) and FIRMWARE_RESTART.
##############################################################################
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
ssh_host=${SV06_SSH:-printer}
api="http://$(tr -d '[:space:]' < "$here/../../sv06_host.txt")"

die() { echo "STOP: $*" >&2; exit 1; }
say() { echo "==> $*"; }

state=$(curl -sS -m 10 "$api/printer/objects/query?print_stats=state" \
    | python3 -c 'import json, sys; print(json.load(sys.stdin)["result"]["status"]["print_stats"]["state"])') \
    || die "printer not reachable at $api"
[[ $state == printing || $state == paused ]] && die "print state is '$state'; run this after the print"
say "print state: $state"

scp -q "$here/filament_sensor_off.cfg" "$ssh_host:printer_data/config/filament_sensor_off.cfg"
say "copied filament_sensor_off.cfg"

ssh "$ssh_host" 'bash -s' <<'REMOTE'
set -euo pipefail
cfg=~/printer_data/config/printer.cfg
say() { echo "==> $*"; }

if grep -qx '\[include filament_sensor_off.cfg\]' "$cfg"; then
    say "printer.cfg already includes it"
else
    grep -qx '\[include light.cfg\]' "$cfg" || { echo "STOP: no [include light.cfg] line to anchor on"; exit 1; }
    [ -e "$cfg.before-sensor-off" ] || cp -p "$cfg" "$cfg.before-sensor-off"
    sed -i 's/^\[include light\.cfg\]$/&\n[include filament_sensor_off.cfg]/' "$cfg"
    say "added the include (old printer.cfg: printer.cfg.before-sensor-off)"
fi

curl -s -X POST http://127.0.0.1:7125/printer/firmware_restart > /dev/null || true
for i in $(seq 40); do
    sleep 3
    st=$(curl -s http://127.0.0.1:7125/printer/info | python3 -c 'import json, sys; print(json.load(sys.stdin)["result"]["state"])' 2>/dev/null || echo down)
    [ "$st" = ready ] && break
    [ "$st" = error ] && { echo "STOP: Klipper error, check Mainsail"; exit 1; }
done
[ "$st" = ready ] || { echo "STOP: Klipper not ready after 2 min"; exit 1; }
say "Klipper ready"
sleep 3
en=$(curl -s "http://127.0.0.1:7125/printer/objects/query?filament_switch_sensor%20filament_sensor" \
    | python3 -c 'import json, sys; print(json.load(sys.stdin)["result"]["status"]["filament_switch_sensor filament_sensor"]["enabled"])')
[ "$en" = False ] && say "filament sensor enabled = False" || { echo "STOP: sensor enabled = $en"; exit 1; }
REMOTE
say "done"
