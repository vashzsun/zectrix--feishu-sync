from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parent
OUTPUTS = [ROOT / "build", ROOT / "极趣同步.spec"]
DIST_EXE = ROOT / "dist" / "极趣同步.exe"
SYSTEM_ICU = Path(os.environ.get("WINDIR", r"C:\Windows")) / "System32" / "icuuc.dll"
COMMAND = [
    "pyinstaller",
    "--onefile",
    "--windowed",
    "--name",
    "极趣同步",
    "--icon",
    "src/ui/favicon.ico",
    "--runtime-hook",
    "src/pyinstaller_runtime_hook.py",
    "--add-binary",
    f"{SYSTEM_ICU};PySide6",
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
    if not SYSTEM_ICU.is_file():
        raise SystemExit(f"Required Windows ICU DLL not found: {SYSTEM_ICU}")
    clean()
    raise SystemExit(subprocess.run(COMMAND, cwd=ROOT).returncode)
