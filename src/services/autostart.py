from __future__ import annotations

import plistlib
import subprocess
import sys
from pathlib import Path

try:
    import winreg
except ImportError:  # pragma: no cover
    winreg = None


AUTOSTART_FILENAME = "zectrix-feishu-sync.desktop"
LAUNCH_AGENT_FILENAME = "com.zectrix.feishu-sync.plist"
WINDOWS_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
WINDOWS_RUN_NAME = "ZectrixFeishuSync"
LAUNCH_AGENT_LABEL = "com.zectrix.feishu-sync"


def build_launch_command() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable]
    return [sys.executable, "-m", "src.main"]


def _xdg_autostart_dir() -> Path:
    return Path.home() / ".config" / "autostart"


def _launch_agents_dir() -> Path:
    return Path.home() / "Library" / "LaunchAgents"


def _quote_exec_arg(arg: str) -> str:
    if not arg or any(ch.isspace() or ch == '"' for ch in arg):
        return '"' + arg.replace('"', '\\"') + '"'
    return arg


def _windows_run_value(command: list[str]) -> str:
    return " ".join(_quote_exec_arg(part) for part in command)


class _WindowsAutoStartProvider:
    def is_enabled(self) -> bool:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WINDOWS_RUN_KEY, 0, winreg.KEY_READ) as key:
                winreg.QueryValueEx(key, WINDOWS_RUN_NAME)
                return True
        except FileNotFoundError:
            return False

    def enable(self) -> None:
        value = _windows_run_value(build_launch_command())
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WINDOWS_RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, WINDOWS_RUN_NAME, 0, winreg.REG_SZ, value)

    def disable(self) -> None:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WINDOWS_RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, WINDOWS_RUN_NAME)
        except FileNotFoundError:
            return None


class _MacAutoStartProvider:
    def __init__(self):
        self._plist_file = _launch_agents_dir() / LAUNCH_AGENT_FILENAME

    def is_enabled(self) -> bool:
        return self._plist_file.exists()

    def enable(self) -> None:
        self._plist_file.parent.mkdir(parents=True, exist_ok=True)
        plist_data = {
            "Label": LAUNCH_AGENT_LABEL,
            "ProgramArguments": build_launch_command(),
            "RunAtLoad": True,
            "ProcessType": "Interactive",
        }
        with self._plist_file.open("wb") as fh:
            plistlib.dump(plist_data, fh)
        subprocess.run(["launchctl", "unload", str(self._plist_file)], check=False)
        subprocess.run(["launchctl", "load", str(self._plist_file)], check=False)

    def disable(self) -> None:
        subprocess.run(["launchctl", "unload", str(self._plist_file)], check=False)
        if self._plist_file.exists():
            self._plist_file.unlink()


class _LinuxAutoStartProvider:
    def __init__(self):
        self._desktop_file = _xdg_autostart_dir() / AUTOSTART_FILENAME

    def is_enabled(self) -> bool:
        return self._desktop_file.exists()

    def enable(self) -> None:
        self._desktop_file.parent.mkdir(parents=True, exist_ok=True)
        exec_line = " ".join(_quote_exec_arg(part) for part in build_launch_command())
        self._desktop_file.write_text(
            "\n".join(
                [
                    "[Desktop Entry]",
                    "Type=Application",
                    "Version=1.0",
                    "Name=极趣同步",
                    "Comment=登录后自动启动极趣同步",
                    f"Exec={exec_line}",
                    "Terminal=false",
                    "X-GNOME-Autostart-enabled=true",
                    "",
                ]
            ),
            encoding="utf-8",
        )

    def disable(self) -> None:
        if self._desktop_file.exists():
            self._desktop_file.unlink()


class _NoopAutoStartProvider:
    def is_enabled(self) -> bool:
        return False

    def enable(self) -> None:
        raise NotImplementedError("当前平台的开机自启动尚未实现")

    def disable(self) -> None:
        return None


class AutoStartManager:
    def __init__(self):
        if sys.platform == "win32":
            self._provider = _WindowsAutoStartProvider()
        elif sys.platform == "darwin":
            self._provider = _MacAutoStartProvider()
        elif sys.platform.startswith("linux"):
            self._provider = _LinuxAutoStartProvider()
        else:
            self._provider = _NoopAutoStartProvider()

    def is_supported(self) -> bool:
        return not isinstance(self._provider, _NoopAutoStartProvider)

    def is_enabled(self) -> bool:
        return self._provider.is_enabled()

    def enable(self) -> None:
        self._provider.enable()

    def disable(self) -> None:
        self._provider.disable()

    def sync(self, enabled: bool) -> None:
        if enabled:
            self.enable()
        else:
            self.disable()
