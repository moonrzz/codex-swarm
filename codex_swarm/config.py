"""Configuration and Codex binary discovery for Windows."""

from __future__ import annotations

import glob
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path


def _is_runnable_binary(path: Path, *, verify_exec: bool = False) -> bool:
    """Return True if the binary exists, is readable, and (optionally) executes."""
    try:
        if not path.is_file():
            return False
        with path.open("rb") as fh:
            fh.read(4)
        if verify_exec:
            kwargs: dict = {"capture_output": True, "timeout": 5}
            if sys.platform == "win32":
                kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
            res = subprocess.run([str(path), "--version"], **kwargs)
            return res.returncode == 0
        return True
    except OSError:
        return False


def _active_appx_codex_binary() -> Path | None:
    """Resolve the active registered OpenAI.Codex MSIX package binary on Windows."""
    if sys.platform != "win32":
        return None
    try:
        res = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "(Get-AppxPackage -Name OpenAI.Codex | Select-Object -First 1).InstallLocation",
            ],
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        loc = res.stdout.strip()
        if loc:
            exe = Path(loc) / "app" / "resources" / "codex.exe"
            if _is_runnable_binary(exe, verify_exec=True):
                return exe
    except Exception:
        pass
    return None


def find_codex_binary() -> str:
    """Locate codex.exe from CODEX_CLI_PATH, PATH, active AppxPackage, or WindowsApps bundle."""
    env_path = os.environ.get("CODEX_CLI_PATH", "").strip()
    if env_path and _is_runnable_binary(Path(env_path)):
        return str(Path(env_path))

    which_path = shutil.which("codex") or shutil.which("codex.exe")
    if which_path and _is_runnable_binary(Path(which_path)):
        return str(Path(which_path))

    appx_exe = _active_appx_codex_binary()
    if appx_exe is not None:
        return str(appx_exe)

    patterns = [
        r"C:\Program Files\WindowsApps\OpenAI.Codex_*\app\resources\codex.exe",
        os.path.join(
            os.environ.get("LOCALAPPDATA", ""),
            "Microsoft",
            "WindowsApps",
            "codex.exe",
        ),
    ]
    candidates: list[str] = []
    for pattern in patterns:
        if pattern:
            candidates.extend(glob.glob(pattern))
    candidates.sort(reverse=True)
    for c in candidates:
        p = Path(c)
        if _is_runnable_binary(p, verify_exec=True):
            return str(p)

    raise FileNotFoundError(
        "Could not locate a runnable codex.exe. Set CODEX_CLI_PATH or ensure Codex Desktop App / CLI is installed."
    )


@dataclass
class SwarmConfig:
    """Runtime settings for the Codex Swarm Daemon."""

    host: str = "127.0.0.1"
    port: int = 8765
    data_dir: Path = field(
        default_factory=lambda: Path(__file__).resolve().parent.parent / "data"
    )
    codex_bin: str = field(default_factory=find_codex_binary)
    stall_interval_sec: int = 180
    default_wait_timeout_sec: int = 240
    default_approval_policy: str = "on-request"
    desktop_notifications: bool = True
    ephemeral_workers: bool = True

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        (self.data_dir / "boards").mkdir(parents=True, exist_ok=True)
