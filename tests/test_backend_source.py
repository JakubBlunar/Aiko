import subprocess
import sys
from pathlib import Path
from textwrap import dedent

import pytest

from app.web import backend_source


def test_running_backend_and_restart_use_coherent_lazy_imports(tmp_path):
    package = tmp_path / "companion"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "caller.py").write_text(
        "def answer():\n    from .helper import claim\n    return claim('first')\n",
        encoding="utf-8",
    )
    (package / "helper.py").write_text("def claim(value): return value\n", encoding="utf-8")
    (package / "retired.py").write_text("available = True\n", encoding="utf-8")

    def run(script):
        setup = """
            import sys
            from pathlib import Path
            from importlib.machinery import PathFinder
            sys.path[:0] = sys.argv[1:3]
            from app.web.backend_source import BackendSource
            root = Path(sys.argv[2]) / "companion"
            sys.meta_path.insert(sys.meta_path.index(PathFinder), BackendSource(root))
            from companion.caller import answer
            assert "companion.helper" not in sys.modules
        """
        subprocess.run(
            [sys.executable, "-I", "-c", dedent(setup) + dedent(script),
             str(Path(backend_source.__file__).resolve().parents[2]), str(tmp_path)],
            check=True, timeout=30, cwd=tmp_path,
        )

    run(r"""
        (root / "helper.py").write_text("def claim(a, b): return a + b\n")
        (root / "caller.py").write_text(
            "def answer():\n    from .helper import claim\n    return claim('sec', 'ond')\n")
        (root / "retired.py").unlink()
        (root / "added.py").write_text("available = True")
        assert answer() == "first"
        from companion import helper, retired
        assert Path(helper.__file__) == root / "helper.py"
        assert retired.available
        try:
            import companion.added
        except ModuleNotFoundError as exc:
            assert exc.name == "companion.added"
        else:
            raise AssertionError("Running backend imported a module added after startup")
    """)
    run("""
        assert answer() == "second"
        from companion import added
        assert added.available
    """)


def test_backend_entry_point_pins_real_server_and_session_before_boot(tmp_path):
    script = """
        import sys
        sys.path.insert(0, sys.argv[1])
        from pathlib import Path
        from app.core.infra import companion_maintenance
        companion_maintenance.DATA_ROOT = Path.cwd()
        from app.web.__main__ import main
        from app.web.backend_source import BackendSource
        from app.core.infra import crash_logging
        assert "app.core.session.session_controller" not in sys.modules

        def verify_imports():
            finder, = (f for f in sys.meta_path if isinstance(f, BackendSource))
            for name in ("app.core.session.session_controller", "app.web.server"):
                module = sys.modules[name]
                loader = finder.find_spec(name).loader
                assert type(module.__loader__) is type(loader)
                assert module.__file__ == loader.path
            raise SystemExit(0)

        crash_logging.install_global_exception_hooks = verify_imports
        main()
        raise AssertionError("Startup skipped the verification point")
    """
    subprocess.run(
        [sys.executable, "-I", "-c", dedent(script),
         str(Path(backend_source.__file__).resolve().parents[2])],
        check=True, timeout=90, cwd=tmp_path,
    )


def test_unstable_source_is_retried_before_installation(tmp_path, monkeypatch):
    helper = tmp_path / "helper.py"
    helper.write_text("answer = 1")
    inventory = backend_source._inventory
    reads = 0

    def save_during_capture(root):
        nonlocal reads
        reads += 1
        if reads % 2 == 0:
            with helper.open("a") as source:
                source.write("\n")
        return inventory(root)

    monkeypatch.setattr(backend_source, "_inventory", save_during_capture)
    with pytest.raises(RuntimeError, match="changed during startup"):
        backend_source.BackendSource(tmp_path)
    assert reads == 6
