"""Prepare DLL search paths before importing PySide6 in a frozen app."""

from __future__ import annotations

import os
import sys
from pathlib import Path


_DLL_DIRECTORY_HANDLES = []


def _register_frozen_dll_directories() -> None:
    if not sys.platform.startswith("win") or not getattr(sys, "frozen", False):
        return

    meipass = getattr(sys, "_MEIPASS", None)
    if not meipass:
        return

    root = Path(meipass)
    for directory in (root, root / "PySide6", root / "shiboken6"):
        if directory.is_dir():
            # Keep the returned handles alive; closing one removes its directory
            # from the process DLL search path.
            _DLL_DIRECTORY_HANDLES.append(os.add_dll_directory(str(directory)))


_register_frozen_dll_directories()
