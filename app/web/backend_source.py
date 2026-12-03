"""Keep deferred app imports on the same source revision as the running backend."""
from __future__ import annotations

import sys
from importlib.machinery import PathFinder, SourceFileLoader
from importlib.util import spec_from_file_location
from pathlib import Path


class _CapturedSource(SourceFileLoader):
    def __init__(self, name: str, path: Path, source: bytes):
        super().__init__(name, str(path))
        self.source = source

    def get_code(self, fullname):
        # A .pyc at this path can already belong to a newer checkout.
        return self.source_to_code(self.source, self.path)

    def get_data(self, path):
        if path == self.path:
            return self.source
        return super().get_data(path)


def _inventory(root: Path):
    files = {}
    for path in root.rglob("*.py"):
        stat = path.stat()
        files[path] = (stat.st_mtime_ns, stat.st_size)
    return files


class BackendSource:
    def __init__(self, root: Path):
        self.package = root.name
        # Detect saves/renames during the read before exposing any of the modules.
        for _ in range(3):
            try:
                before = _inventory(root)
                sources = {path: path.read_bytes() for path in before}
                if before == _inventory(root):
                    break
            except FileNotFoundError:
                continue
        else:
            raise RuntimeError("Backend source changed during startup. Restart after edits finish.")
        self.modules = {}
        for path, source in sources.items():
            relative = path.relative_to(root.parent).with_suffix("")
            if relative.name == "__init__":
                relative = relative.parent
            self.modules[".".join(relative.parts)] = (path, source)

    def find_spec(self, fullname, path=None, target=None):
        if not fullname.startswith(self.package + "."):
            return None
        entry = self.modules.get(fullname)
        if entry is None:
            # Falling through would allow a module added since startup into this process.
            raise ModuleNotFoundError(f"No module named {fullname!r} in running backend",
                                      name=fullname)
        filename, source = entry
        return spec_from_file_location(fullname, filename,
                                       loader=_CapturedSource(fullname, filename, source))


def pin_backend_source() -> None:
    """Install at backend startup, before importing the session, servers or workers."""
    finder = BackendSource(Path(__file__).resolve().parents[1])
    sys.meta_path.insert(sys.meta_path.index(PathFinder), finder)
