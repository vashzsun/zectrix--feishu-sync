from __future__ import annotations

import importlib.util
from pathlib import Path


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
