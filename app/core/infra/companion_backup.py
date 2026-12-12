"""Versioned offline companion snapshots. Run python -m app.core.infra.companion_backup --help."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import stat
import tempfile
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from app.core.infra import companion_maintenance
from app.core.infra.companion_maintenance import exclusive_data
from app.core.infra.settings import USER_CONFIG_PATH

DATABASE = "chat_sessions.db"
FOLDERS = ("attachments", "documents", "persona", "personas", "tuning")
TABLES = ("memories", "messages", "documents")
MANAGED = (
    DATABASE + "-wal", DATABASE + "-shm", DATABASE + "-journal", DATABASE, *FOLDERS, "lancedb",
)
PENDING = ".companion-restore"


def _safe_settings(value):
    if isinstance(value, list):
        return [_safe_settings(item) for item in value]
    if not isinstance(value, dict):
        return value
    clean = {}
    for key, item in value.items():
        name = key.lower()
        if (name in {"api_key", "extra_headers", "headers", "env", "args", "mcp_clients",
                     "authorization", "password", "token", "secret"}
                or name.endswith(("_api_key", "_password", "_secret", "_token"))):
            continue
        if isinstance(item, str) and name.endswith("url") and item:
            parsed = urlsplit(item)
            if parsed.username or parsed.password or parsed.query or parsed.fragment:
                host = parsed.netloc.rsplit("@", 1)[-1]
                item = urlunsplit((parsed.scheme, host, parsed.path, "", ""))
        clean[key] = _safe_settings(item)
    return clean


def _linked(path):
    if path.is_symlink():
        return True
    return bool(path.exists() and getattr(path.lstat(), "st_file_attributes", 0)
                & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _files(root):
    if _linked(root):
        raise ValueError(f"Linked snapshot directory: {root.name}")
    for path in root.iterdir():
        if _linked(path):
            raise ValueError(f"Linked snapshot entries are unsupported: {path.name}")
        if path.is_dir():
            yield from _files(path)
        elif path.is_file():
            yield path
        else:
            raise ValueError(f"Unsupported snapshot entry: {path.name}")


def _digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def _logical_index(source, out):
    if not source.exists():
        return {}
    if _linked(source):
        raise ValueError("Expected a local recall index.")
    import lancedb
    import pyarrow as pa

    meta = json.loads((source / "meta.json").read_text(encoding="utf-8"))
    if not isinstance(meta.get("embedding_model"), str) or not meta.get("vector_dim"):
        raise ValueError("Missing recall model metadata.")
    db = lancedb.connect(str(source))
    tables = set(db.list_tables().tables)
    if tables != set(TABLES):
        raise ValueError("The live recall index does not contain its three expected tables.")
    out.mkdir()
    counts = {}
    for name in TABLES:
        table = db.open_table(name)
        if table.schema.field("vector").type.list_size != meta["vector_dim"]:
            raise ValueError(f"Recall metadata and {name} vector dimensions disagree.")
        # Keep the actual stored vectors, including document chunks. Restore can
        # recreate Lance even when no embedding model or provider is available.
        count = 0
        with pa.OSFile(str(out / (name + ".arrow")), "wb") as target:
            with pa.ipc.new_stream(target, table.schema) as writer:
                for batch in table.search().select(table.schema.names).limit(None).to_batches():
                    writer.write_batch(batch)
                    count += batch.num_rows
        if count != table.count_rows():
            raise ValueError(f"Could not snapshot every {name} row.")
        counts[name] = count
    _write(out / "meta.json", meta)
    return counts


def _rebuild_index(source, target, counts):
    import lancedb
    import pyarrow as pa

    if set(counts) != set(TABLES):
        raise ValueError("Incomplete recall index manifest.")
    db = lancedb.connect(str(target))
    for name in TABLES:
        with pa.memory_map(str(source / (name + ".arrow")), "r") as stream:
            reader = pa.ipc.open_stream(stream)
            table = db.create_table(name, schema=reader.schema)
            for batch in reader:
                table.add(batch)
            if table.count_rows() != counts[name]:
                raise ValueError(f"Restored {name} row count does not match the manifest.")
    shutil.copyfile(source / "meta.json", target / "meta.json")


def _sqlite_snapshot(source, destination):
    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as src:
        with closing(sqlite3.connect(destination)) as dst:
            src.backup(dst)
            if dst.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise ValueError("SQLite integrity check failed.")
            return dst.execute("PRAGMA user_version").fetchone()[0]


def create(root: Path, config: Path, bundle: Path):
    root, bundle = root.resolve(), bundle.resolve()
    if bundle.exists() or bundle.is_relative_to(root) or root.is_relative_to(bundle):
        raise ValueError("Choose a new backup directory outside Aiko's data.")
    with exclusive_data(root):
        if (root / PENDING).exists():
            raise ValueError("Finish the interrupted restore before creating a backup.")
        bundle.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=bundle.parent) as tmp:
            out = Path(tmp, "bundle")
            out.mkdir(mode=0o700)
            schema = _sqlite_snapshot(root / DATABASE, out / DATABASE)
            for name in FOLDERS:
                source = root / name
                if _linked(source) or (source.exists() and not source.is_dir()):
                    raise ValueError(f"Expected a local directory for {name}.")
                if source.exists():
                    for path in _files(source):
                        dest = out / path.relative_to(root)
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(path, dest)
            settings = json.loads(config.read_text(encoding="utf-8")) if config.exists() else {}
            _write(out / "settings.json", _safe_settings(settings))
            counts = _logical_index(root / "lancedb", out / "index")
            hashes = {p.relative_to(out).as_posix(): _digest(p) for p in _files(out)}
            _write(out / "manifest.json", {"format": 1, "sqlite_schema": schema,
                                          "index_rows": counts, "files": hashes})
            out.rename(bundle)


def _prepare(bundle, stage):
    manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("format") != 1:
        raise ValueError("Unsupported companion backup format.")
    files = {f.relative_to(bundle).as_posix(): f for f in _files(bundle)}
    files.pop("manifest.json")
    hashes = manifest["files"]
    if set(files) != set(hashes) or not {DATABASE, "settings.json"} <= set(files):
        raise ValueError("Backup file inventory is incomplete or unexpected.")
    for name, source in files.items():
        top = name.split("/", 1)[0]
        if name not in {DATABASE, "settings.json"} and top not in (*FOLDERS, "index"):
            raise ValueError(f"Unexpected backup entry: {name}")
        target = stage / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        if _digest(target) != hashes[name]:
            raise ValueError(f"Backup checksum mismatch for {name}")
    with closing(sqlite3.connect(stage / DATABASE)) as db:
        if (db.execute("PRAGMA quick_check").fetchone() != ("ok",)
                or db.execute("PRAGMA user_version").fetchone()[0] != manifest["sqlite_schema"]):
            raise ValueError("Snapshot database failed validation.")
    settings = json.loads((stage / "settings.json").read_text(encoding="utf-8"))
    if not isinstance(settings, dict) or settings != _safe_settings(settings):
        raise ValueError("Unexpected configuration in snapshot.")
    if (stage / "index").exists() or manifest["index_rows"]:
        _rebuild_index(stage / "index", stage / "lancedb", manifest["index_rows"])


def finish_restore(root, config):
    """Called under the writer lock. Resume prepared replacements after interruption."""
    pending = root / PENDING
    if not pending.exists():
        return
    if (pending / "config-target").read_text(encoding="utf-8") != str(config.resolve()):
        raise RuntimeError("Resume restore with the same AIKO_USER_CONFIG path.")
    stage, previous = pending / "new", pending / "previous"
    for name in MANAGED:
        target = root / name
        old = previous / name
        # Once the previous entry is moved (or marked absent), retry only the
        # install step. A crash after install must never retire the new entry.
        absent = previous / (name + ".absent")
        if not old.exists() and not absent.exists():
            if target.exists():
                target.rename(old)
            else:
                absent.touch()
        if (stage / name).exists():
            (stage / name).rename(target)
    config.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=config.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write((stage / "settings.json").read_bytes())
            handle.flush()
            os.fsync(handle.fileno())
            handle.close()
            os.replace(temp, config)
        finally:
            temp.unlink(missing_ok=True)
    # Detach the finished journal before deleting it so a crash during cleanup
    # cannot be mistaken for an interrupted installation.
    with tempfile.TemporaryDirectory(dir=root, prefix=".companion-stage-") as tmp:
        pending.rename(Path(tmp, "completed"))


def restore(root: Path, config: Path, bundle: Path):
    root, bundle = root.resolve(), bundle.resolve()
    if bundle.is_relative_to(root) or root.is_relative_to(bundle):
        raise ValueError("Keep the backup outside the data directory.")
    with exclusive_data(root):
        finish_restore(root, config)
        with tempfile.TemporaryDirectory(dir=root, prefix=".companion-stage-") as tmp:
            prepared = Path(tmp, "prepared")
            stage = prepared / "new"
            stage.mkdir(parents=True)
            (prepared / "previous").mkdir()
            _prepare(bundle, stage)
            (prepared / "config-target").write_text(str(config.resolve()), encoding="utf-8")
            prepared.rename(root / PENDING)
        finish_restore(root, config)


def main(argv=None):
    cli = argparse.ArgumentParser(description="Create or restore a complete offline Aiko backup.")
    cli.add_argument("operation", choices=("create", "restore"))
    cli.add_argument("bundle", type=Path, help="Backup directory outside the data directory")
    cli.add_argument("--data", type=Path, default=companion_maintenance.DATA_ROOT)
    cli.add_argument("--config", type=Path, default=USER_CONFIG_PATH)
    args = cli.parse_args(argv)
    action = create if args.operation == "create" else restore
    try:
        action(args.data, args.config, args.bundle)
    except (OSError, RuntimeError, ValueError, KeyError, sqlite3.Error) as exc:
        cli.exit(1, f"Companion {args.operation} failed: {exc}\n")
    print(f"Companion {args.operation} complete.")


if __name__ == "__main__":
    main()
