"""Configuration and Codex binary discovery for Windows."""

from __future__ import annotations

import glob
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path


def find_codex_binary() -> str:
    """Locate codex.exe from CODEX_CLI_PATH, PATH, or WindowsApps bundle."""
    env_path = os.environ.get("CODEX_CLI_PATH", "").strip()
    if env_path and Path(env_path).is_file():
        return str(Path(env_path))

    which_path = shutil.which("codex") or shutil.which("codex.exe")
    if which_path and Path(which_path).is_file():
        return str(Path(which_path))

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
    candidates = [c for c in candidates if Path(c).is_file()]
    if candidates:
        candidates.sort(reverse=True)
        return candidates[0]

    raise FileNotFoundError(
        "Could not locate codex.exe. Set CODEX_CLI_PATH or ensure Codex Desktop App / CLI is installed."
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
