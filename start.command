#!/bin/sh
set -eu
CDPATH='' cd -P -- "$(dirname -- "$0")"
export PYTHONDONTWRITEBYTECODE=1
if ! command -v python3 >/dev/null 2>&1 || ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
    printf '%s\n' 'Нужен Python 3.11 или новее. Инструкция в docs/install.md.' >&2
    exit 1
fi
exec python3 -m mail_lens
