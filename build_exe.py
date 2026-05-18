from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parent
OUTPUTS = [ROOT / "build", ROOT / "极趣同步.spec"]
DIST_EXE = ROOT / "dist" / "极趣同步.exe"
COMMAND = [
    "pyinstaller",
    "--onefile",
    "--windowed",
    "--name",
    "极趣同步",
    "--icon",
    "src/ui/favicon.ico",
    "--add-data",
    "src/ui/favicon.ico;src/ui",
    "src/main.py",
]


def clean():
    for path in OUTPUTS:
        if path.is_dir():
            shutil.rmtree(path)
        elif path.exists():
            path.unlink()

    if DIST_EXE.exists():
        DIST_EXE.unlink()


if __name__ == "__main__":
    clean()
    raise SystemExit(subprocess.run(COMMAND, cwd=ROOT).returncode)
