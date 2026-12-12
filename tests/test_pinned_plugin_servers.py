import base64
import hashlib
import io
import json
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest

from app.plugins import runtime
from app.plugins.loader import discover_plugins


def make_bundle(tmp_path):
    root = tmp_path / "plugins" / "fixture"
    npm = root / "npm"
    npm.mkdir(parents=True)
    (root / "plugin.json").write_text(json.dumps({
        "id": "fixture", "name": "Fixture", "enabled": True, "plugin_api_version": 1,
    }))
    (root / "entry.py").write_text(
        "def define_plugin(api):\n"
        "    api.register_mcp_server(pinned_npm=True, args=['example'])\n"
    )
    name = "fixture-server"
    package = {"name": name, "version": "1.0.0", "bin": {name: "index.js"}}
    archive = tmp_path / "fixture.tgz"
    with tarfile.open(archive, "w:gz") as tar:
        for path, data in [("package.json", json.dumps(package).encode()),
                           ("index.js", b"console.log(process.argv[2])")]:
            entry = tarfile.TarInfo("package/" + path)
            entry.size = len(data)
            tar.addfile(entry, io.BytesIO(data))
    integrity = "sha512-" + base64.b64encode(hashlib.sha512(archive.read_bytes()).digest()).decode()
    manifest = {"name": "fixture-launcher", "version": "1.0.0", "dependencies": {name: "1.0.0"}}
    lock = {
        "name": manifest["name"], "version": "1.0.0", "lockfileVersion": 3,
        "packages": {"": manifest, "node_modules/" + name: {
            **package, "resolved": archive.as_uri(), "integrity": integrity,
        }},
    }
    data = json.dumps(lock).encode()
    (npm / "package-lock.json").write_bytes(data)
    manifest["aikoServer"] = {"package": name, "integrity": integrity, "bin": name,
                              "lockSha256": hashlib.sha256(data).hexdigest()}
    (npm / "package.json").write_text(json.dumps(manifest))
    return discover_plugins([root.parent])[0], npm, archive


@pytest.mark.skipif(not shutil.which("npm"), reason="integration needs npm")
def test_normal_activation_verifies_bytes_before_launch(tmp_path, monkeypatch):
    monkeypatch.setenv("npm_config_cache", str(tmp_path / "npm-cache"))
    monkeypatch.setenv("npm_config_offline", "true")
    monkeypatch.setenv("npm_config_fetch_retries", "0")
    stub, npm, archive = make_bundle(tmp_path)
    deps = tmp_path / "deps"
    result = runtime.activate_plugin(stub, deps_root=deps)
    assert result.status == "active", result.reason
    try:
        assert subprocess.check_output(
            [result.server.command, *result.server.args], text=True, timeout=10,
        ).strip() == "example"
    finally:
        for cleanup in result.cleanups:
            cleanup()
    assert not list((deps / stub.id).iterdir())
    # A fresh npm cache forces verification of the changed archive.
    monkeypatch.setenv("npm_config_cache", str(tmp_path / "fresh-cache"))
    with tarfile.open(archive, "w:gz") as tar:
        alternate = b'{"name":"fixture-server","version":"1.0.0"}'
        entry = tarfile.TarInfo("package/package.json")
        entry.size = len(alternate)
        tar.addfile(entry, io.BytesIO(alternate))
    result = runtime.activate_plugin(stub, deps_root=deps)
    assert result.status == "invalid" and result.server is None
    assert "integrity pin" in result.reason
    assert not list((deps / stub.id).iterdir())
    lock = npm / "package-lock.json"
    lock.write_bytes(lock.read_bytes() + b" ")
    result = runtime.activate_plugin(stub, deps_root=deps)
    assert "lock does not match" in result.reason and result.server is None


@pytest.mark.parametrize("plugin", ["browser", "filesystem"])
def test_bundled_identity_and_pre_activation_disclosure(plugin):
    root = Path(__file__).resolve().parents[1] / "plugins" / plugin
    manifest = json.loads((root / "npm/package.json").read_bytes())
    pin = manifest["aikoServer"]
    data = (root / "npm/package-lock.json").read_bytes()
    assert hashlib.sha256(data).hexdigest() == pin["lockSha256"]
    package = json.loads(data)["packages"]["node_modules/" + pin["package"]]
    description = json.loads((root / "config/ui.json").read_bytes())["description"]
    assert pin["package"] in description and package["version"] in description
    assert package["integrity"] == pin["integrity"]
    assert "operating-system user" in description
    if plugin == "browser":
        assert "signed-in" in description
