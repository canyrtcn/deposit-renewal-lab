#!/bin/sh
set -eu
dir=$(CDPATH= cd -P "$(dirname "$0")" && pwd)
if [ -f "$dir/../Resources/start.py" ]; then dir="$dir/../Resources"; fi
case "$#:$*" in 0:|1:--self-test) ;; *) exit 2 ;; esac
for interpreter in python3.12 /opt/homebrew/bin/python3.12 /usr/local/bin/python3.12 python3; do
  if command -v "$interpreter" >/dev/null 2>&1 && "$interpreter" -I -c 'import sys; sys.exit(sys.version_info < (3,12))'; then
    exec "$interpreter" -I -B -X utf8 "$dir/start.py" "$@"
  fi
done
exit 1
