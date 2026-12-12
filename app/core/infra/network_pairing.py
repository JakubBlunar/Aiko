"""Network-listener pairing credential, shared by the web and debug servers."""
from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import os
import secrets
import tempfile
import time
from pathlib import Path


def is_loopback_bind(host: str) -> bool:
    if host.rstrip(".").lower() == "localhost":
        return True
    try:
        addr = ipaddress.ip_address(host.strip("[]"))
        return (getattr(addr, "ipv4_mapped", None) or addr).is_loopback
    except ValueError:
        return False


def pairing_path() -> Path:
    from app.core.infra.settings import USER_CONFIG_PATH

    return USER_CONFIG_PATH.with_name(".aiko-pairing-key")


def operator_key(path: Path | None = None) -> str:
    path = path or pairing_path()
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        # Publish only complete data even if both listeners start at once.
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as staged:
            name = Path(staged.name)
            try:
                staged.write(secrets.token_urlsafe(32).encode("ascii"))
                staged.flush()
                os.fsync(staged.fileno())
                staged.close()
                try:
                    os.link(name, path)
                except FileExistsError:
                    pass
            finally:
                name.unlink(missing_ok=True)
    key = path.read_text(encoding="ascii").strip()
    if len(key) != 43 or not all(c.isalnum() or c in "_-" for c in key):
        raise ValueError(f"Invalid pairing key in {path}. Restore it or generate a new key.")
    return key


SESSION_SECONDS = 30 * 24 * 60 * 60


def _signature(key: str, message: str) -> str:
    digest = hmac.new(key.encode("ascii"), message.encode("ascii"), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def issue_web_session(key: str) -> str:
    message = f"web.{int(time.time()) + SESSION_SECONDS}.{secrets.token_urlsafe(16)}"
    return f"{message}.{_signature(key, message)}"


def valid_web_session(token: str, key: str) -> bool:
    if not token.isascii() or len(token) > 160:
        return False
    parts = token.split(".")
    if len(parts) != 4 or parts[0] != "web" or not parts[1].isdigit():
        return False
    return (int(parts[1]) > time.time()
            and hmac.compare_digest(parts[3], _signature(key, ".".join(parts[:3]))))


if __name__ == "__main__":
    print(operator_key())
