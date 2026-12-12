"""Identify the backend loaded at startup, including source-checkout installations."""
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import subprocess


def _build_id() -> str:
    root = Path(__file__).resolve().parents[2]
    if (root / ".git").exists():
        try:
            return subprocess.check_output(
                ["git", "-C", str(root), "rev-parse", "--short", "HEAD"],
                stderr=subprocess.DEVNULL, text=True, timeout=1,
            ).strip()
        except (OSError, subprocess.SubprocessError):
            pass
    try:
        return version("english-speaking-assistant")
    except PackageNotFoundError:
        return "unversioned source"


BACKEND_BUILD = _build_id()
