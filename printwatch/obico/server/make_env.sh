#!/usr/bin/env bash
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
##
## Write the Obico server's .env from home-upkeep's notify.env, so Obico's own
## alert emails go out through the same Gmail sender. Prints no secret.
## Usage: make_env.sh [notify.env] [obico-server dir]
set -euo pipefail

src=${1:-$HOME/.config/home_upkeep/notify.env}
dst=${2:-$HOME/obico-server}/.env

[[ -r $src ]] || { echo "no $src" >&2; exit 1; }
[[ -e $dst ]] && { echo "$dst exists; move it away first" >&2; exit 1; }

## obico's .env must not quote its values
val() { sed -n "s/^$1=//p" "$src" | tail -1 | sed -E 's/^["'\'']//; s/["'\'']$//'; }

umask 077
cat > "$dst" <<EOF
EMAIL_HOST=$(val SMTP_SERVER)
EMAIL_PORT=$(val SMTP_PORT)
EMAIL_HOST_USER=$(val MAIL_FROM)
EMAIL_HOST_PASSWORD=$(val SMTP_PASSWORD)
EMAIL_USE_TLS=True
DEFAULT_FROM_EMAIL=$(val MAIL_FROM)
SITE_USES_HTTPS=False
SITE_IS_PUBLIC=False
ACCOUNT_ALLOW_SIGN_UP=False
EOF
echo "wrote $dst (mode 600), keys: $(cut -d= -f1 "$dst" | tr '\n' ' ')"
