#!/bin/sh
set -eu
cd "$(dirname "$0")"
exec python3 -I -B - <<'PY'
from pathlib import Path
import os
exe = Path.cwd()/"run.sh"
exe.chmod(0o755)
text = Path("menu.desktop").read_text(encoding="utf8")
target = Path(os.environ.get("XDG_DATA_HOME") or Path.home()/".local" / "share")/"applications"
target.mkdir(parents=True,exist_ok=True)
if any(c in str(exe) for c in '\n\r"\\$`'):
    raise SystemExit("Choose an installation path without shell metacharacters")
out = target/"deposit-renewal-lab.desktop"
out.write_text(text.replace("@EXEC@",str(exe).replace("%","%%")),encoding="utf8")
out.chmod(0o755)
PY
