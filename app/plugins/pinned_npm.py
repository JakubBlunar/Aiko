"""Prepare an integrity-checked Node server before exposing its stdio transport."""
from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
from pathlib import Path


def prepare_server(bundle: Path, deps_root: Path, install, cancelled):
    """Use a fresh install and npm's integrity checks for the entire dependency tree."""
    manifest_bytes = (bundle / "npm/package.json").read_bytes()
    lock_bytes = (bundle / "npm/package-lock.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    pin = manifest["aikoServer"]
    if hashlib.sha256(lock_bytes).hexdigest() != pin["lockSha256"]:
        raise ValueError("The bundled package lock does not match its pin.")
    name = pin["package"]
    packages = json.loads(lock_bytes)["packages"]
    package = packages["node_modules/" + name]
    if (package["version"] != manifest["dependencies"][name]
            or package["integrity"] != pin["integrity"]
            or not pin["integrity"].startswith("sha512-")):
        raise ValueError("The server package version or integrity does not match its pin.")
    if any(not entry.get("integrity", "").startswith("sha512-")
           for key, entry in packages.items() if key):
        raise ValueError("A dependency is missing its integrity pin.")
    node = shutil.which("node")
    npm = shutil.which("npm")
    if not node or not npm:
        raise ValueError("Install Node.js and npm to enable this plugin.")
    # Invoke npm through Node where possible, so cancellation stops the installer
    # directly, including on Windows where npm.cmd would otherwise be its parent.
    launcher = Path(npm).resolve()
    cli = launcher.parent / "node_modules/npm/bin/npm-cli.js"
    command = [node, str(cli)] if cli.is_file() else [npm]
    deps_root.mkdir(parents=True, exist_ok=True)
    workspace = tempfile.TemporaryDirectory(prefix="npm-", dir=deps_root)
    try:
        root = Path(workspace.name)
        (root / "package.json").write_bytes(manifest_bytes)
        (root / "package-lock.json").write_bytes(lock_bytes)
        result = install(
            [*command, "ci", "--ignore-scripts", "--no-audit", "--no-fund", "--prefer-offline"],
            cancelled or (lambda: False), cwd=root,
        )
        if result.returncode:
            if "EINTEGRITY" in (result.stderr or "").upper():
                raise ValueError("Package bytes do not match the recorded integrity pin.")
            raise ValueError("Could not verify and install the pinned npm packages. "
                             "Check npm connectivity and the bundled package lock.")
        package_root = root / "node_modules" / name
        installed = json.loads((package_root / "package.json").read_bytes())
        executable = package_root / package["bin"][pin["bin"]]
        if (installed["name"] != name or installed["version"] != package["version"]
                or not executable.resolve().is_relative_to(package_root.resolve())
                or not executable.is_file()):
            raise ValueError("Installed server entry point does not match its pin.")
        return node, str(executable), workspace.cleanup
    except BaseException:
        workspace.cleanup()
        raise
