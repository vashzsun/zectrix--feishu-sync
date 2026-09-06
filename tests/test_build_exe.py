from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import runpy
import sys


ROOT = Path(__file__).resolve().parent.parent


def _load_build_module(tmp_path: Path):
    source = (ROOT / "build_exe.py").read_text(encoding="utf-8")
    copied = tmp_path / "build_exe.py"
    copied.write_text(source, encoding="utf-8")

    spec = importlib.util.spec_from_file_location("build_exe_test_module", copied)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_build_exe_script_exists():
    assert (ROOT / "build_exe.py").exists()


def test_build_exe_script_contains_expected_pyinstaller_command():
    content = (ROOT / "build_exe.py").read_text(encoding="utf-8")

    assert '"pyinstaller"' in content
    assert '"-m"' not in content
    assert '"PyInstaller"' not in content
    assert '"--onefile"' in content
    assert '"--windowed"' in content
    assert '"--name"' in content
    assert '"极趣同步"' in content
    assert '"--icon"' in content
    assert '"src/ui/favicon.ico"' in content
    assert '"--add-data"' in content
    assert '"src/ui/favicon.ico;src/ui"' in content
    assert '"src/main.py"' in content


def test_build_exe_registers_runtime_hook_for_frozen_qt_dll_search(tmp_path):
    module = _load_build_module(tmp_path)

    assert "--runtime-hook" in module.COMMAND
    hook_index = module.COMMAND.index("--runtime-hook")
    assert module.COMMAND[hook_index + 1] == "src/pyinstaller_runtime_hook.py"
    assert (ROOT / "src/pyinstaller_runtime_hook.py").exists()


def test_build_exe_bundles_system_icu_next_to_qt_core(tmp_path):
    module = _load_build_module(tmp_path)

    binary_index = module.COMMAND.index("--add-binary")
    binary_spec = module.COMMAND[binary_index + 1]

    assert binary_spec == f"{module.SYSTEM_ICU};PySide6"


def test_runtime_hook_registers_frozen_qt_dll_directories(tmp_path, monkeypatch):
    for relative in ("PySide6", "shiboken6"):
        (tmp_path / relative).mkdir()

    registered = []

    def fake_add_dll_directory(path):
        registered.append(path)
        return path

    monkeypatch.setattr(os, "add_dll_directory", fake_add_dll_directory)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)

    runpy.run_path(str(ROOT / "src/pyinstaller_runtime_hook.py"))

    assert registered == [str(tmp_path), str(tmp_path / "PySide6"), str(tmp_path / "shiboken6")]


def test_clean_removes_old_build_outputs(tmp_path):
    module = _load_build_module(tmp_path)
    (tmp_path / "build").mkdir()
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "极趣同步.exe").write_text("old exe", encoding="utf-8")
    (dist / "app.db").write_text("keep db", encoding="utf-8")
    (tmp_path / "极趣同步.spec").write_text("old", encoding="utf-8")

    module.clean()

    assert not (tmp_path / "build").exists()
    assert (tmp_path / "dist").exists()
    assert not (dist / "极趣同步.exe").exists()
    assert (dist / "app.db").exists()
    assert not (tmp_path / "极趣同步.spec").exists()
