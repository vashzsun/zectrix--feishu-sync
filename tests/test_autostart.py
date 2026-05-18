from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from src.services.autostart import AutoStartManager, build_launch_command


def test_build_launch_command_returns_module_command_when_not_frozen():
    with patch("src.services.autostart.getattr", return_value=False), patch("src.services.autostart.sys.executable", "C:/Python/python.exe"):
        assert build_launch_command() == ["C:/Python/python.exe", "-m", "src.main"]


def test_build_launch_command_returns_executable_when_frozen():
    with patch("src.services.autostart.getattr", return_value=True), patch("src.services.autostart.sys.executable", "C:/Program Files/Zectrix/app.exe"):
        assert build_launch_command() == ["C:/Program Files/Zectrix/app.exe"]


def test_windows_autostart_writes_run_registry_value():
    mock_winreg = MagicMock()
    key = MagicMock()
    mock_winreg.HKEY_CURRENT_USER = object()
    mock_winreg.KEY_SET_VALUE = 1
    mock_winreg.REG_SZ = 1
    mock_winreg.OpenKey.return_value.__enter__.return_value = key

    with patch("src.services.autostart.sys.platform", "win32"), patch("src.services.autostart.winreg", mock_winreg), patch(
        "src.services.autostart.build_launch_command", return_value=["C:/Program Files/Zectrix/app.exe"]
    ):
        manager = AutoStartManager()
        manager.enable()

    mock_winreg.SetValueEx.assert_called_once_with(key, "ZectrixFeishuSync", 0, mock_winreg.REG_SZ, '"C:/Program Files/Zectrix/app.exe"')



def test_windows_autostart_reports_enabled_when_registry_value_exists():
    mock_winreg = MagicMock()
    key = MagicMock()
    mock_winreg.HKEY_CURRENT_USER = object()
    mock_winreg.KEY_READ = 1
    mock_winreg.OpenKey.return_value.__enter__.return_value = key
    mock_winreg.QueryValueEx.return_value = ('"C:/Program Files/Zectrix/app.exe"', mock_winreg.REG_SZ)

    with patch("src.services.autostart.sys.platform", "win32"), patch("src.services.autostart.winreg", mock_winreg):
        manager = AutoStartManager()

        assert manager.is_enabled() is True



def test_macos_autostart_writes_launch_agent_file(tmp_path: Path):
    launch_agents_dir = tmp_path / "LaunchAgents"

    with patch("src.services.autostart.sys.platform", "darwin"), patch("src.services.autostart._launch_agents_dir", return_value=launch_agents_dir), patch(
        "src.services.autostart.build_launch_command", return_value=["/Applications/Zectrix Sync.app/Contents/MacOS/Zectrix Sync"]
    ), patch("src.services.autostart.subprocess.run") as mock_run:
        manager = AutoStartManager()
        manager.enable()

        plist_file = launch_agents_dir / "com.zectrix.feishu-sync.plist"
        assert plist_file.exists()
        content = plist_file.read_text(encoding="utf-8")
        assert "com.zectrix.feishu-sync" in content
        assert "/Applications/Zectrix Sync.app/Contents/MacOS/Zectrix Sync" in content
        mock_run.assert_called()



def test_macos_autostart_disable_removes_launch_agent_file(tmp_path: Path):
    launch_agents_dir = tmp_path / "LaunchAgents"
    launch_agents_dir.mkdir(parents=True)
    plist_file = launch_agents_dir / "com.zectrix.feishu-sync.plist"
    plist_file.write_text("plist", encoding="utf-8")

    with patch("src.services.autostart.sys.platform", "darwin"), patch("src.services.autostart._launch_agents_dir", return_value=launch_agents_dir), patch(
        "src.services.autostart.subprocess.run"
    ) as mock_run:
        manager = AutoStartManager()
        manager.disable()

        assert plist_file.exists() is False
        mock_run.assert_called()



def test_linux_autostart_uses_xdg_desktop_file(tmp_path: Path):


    autostart_dir = tmp_path / "autostart"

    with patch("src.services.autostart.sys.platform", "linux"), patch("src.services.autostart._xdg_autostart_dir", return_value=autostart_dir), patch(
        "src.services.autostart.build_launch_command", return_value=["/opt/zectrix-sync"]
    ):
        manager = AutoStartManager()
        manager.enable()

        desktop_file = autostart_dir / "zectrix-feishu-sync.desktop"
        assert desktop_file.exists()
        content = desktop_file.read_text(encoding="utf-8")
        assert "Exec=/opt/zectrix-sync" in content
        assert manager.is_enabled() is True


def test_linux_autostart_disable_removes_desktop_file(tmp_path: Path):
    autostart_dir = tmp_path / "autostart"
    autostart_dir.mkdir(parents=True)
    desktop_file = autostart_dir / "zectrix-feishu-sync.desktop"
    desktop_file.write_text("[Desktop Entry]\n", encoding="utf-8")

    with patch("src.services.autostart.sys.platform", "linux"), patch("src.services.autostart._xdg_autostart_dir", return_value=autostart_dir):
        manager = AutoStartManager()
        manager.disable()

        assert desktop_file.exists() is False
        assert manager.is_enabled() is False
