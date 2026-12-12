import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import pytest

from app.core.infra import companion_backup as backup
from app.core.infra.companion_maintenance import exclusive_data
from app.core.rag.rag_store import RagStore


def cli(action, root, config, bundle):
    return subprocess.run(
        [sys.executable, "-m", "app.core.infra.companion_backup", action, str(bundle),
         "--data", str(root), "--config", str(config)],
        capture_output=True, text=True, timeout=90,
    )


@pytest.fixture
def home(tmp_path):
    root, config, bundle = tmp_path / "data", tmp_path / "outside" / "user.json", tmp_path / "copy"
    root.mkdir()
    with closing(sqlite3.connect(root / backup.DATABASE)) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA user_version=9")
        db.execute("CREATE TABLE sample(body TEXT)")
        db.execute("INSERT INTO sample VALUES ('Fictional story')")
        db.commit()
    for folder in backup.FOLDERS:
        file = root / folder / "example.txt"
        file.parent.mkdir()
        file.write_text("fixture " + folder)
    config.parent.mkdir()
    config.write_text(json.dumps({
        "assistant": {"user_display_name": "Example"},
        "llm": {"providers": [{"id": "test", "api_key": "fixture-secret",
                               "extra_headers": {"X-Token": "fixture-secret"},
                               "base_url": "https://guest:fixture-secret@provider.example/api"}]},
        "mcp_clients": {"servers": [{"args": ["fixture-secret"]}]},
    }))
    (root / ".aiko-pairing-key").write_text("fixture-secret")
    return root, config, bundle


def test_product_command_restores_recall_blobs_and_configuration(home):
    root, config, bundle = home
    rag = RagStore(root / "lancedb", embedding_model="fixture", vector_dim=2)
    rag.add_message(session_id="test", message_id=1, role="user", content="Fictional story",
                    embedding=[1.0, 0.0])
    rag.add_memory(record_id="m1", content="A made-up keepsake", kind="fact", embedding=[0, 1])
    rag.store_document("doc1", "Fixture map", [(0, "Road north", [1, 0])])
    del rag
    result = cli("create", root, config, bundle)
    assert result.returncode == 0, result.stderr
    assert b"fixture-secret" not in (bundle / "settings.json").read_bytes()
    assert not (bundle / ".aiko-pairing-key").exists()
    assert json.loads((bundle / "manifest.json").read_text())["index_rows"]["messages"] == 1
    # Change canonical state and damage the destination's derived index.
    with closing(sqlite3.connect(root / backup.DATABASE)) as db:
        db.execute("DELETE FROM sample")
        db.commit()
    (root / "attachments" / "example.txt").unlink()
    (root / "lancedb" / "meta.json").write_text("broken")
    result = cli("restore", root, config, bundle)
    assert result.returncode == 0, result.stderr
    with closing(sqlite3.connect(root / backup.DATABASE)) as db:
        assert db.execute("SELECT body FROM sample").fetchone() == ("Fictional story",)
    recovered = RagStore(root / "lancedb", embedding_model="fixture", vector_dim=2)
    assert recovered.has_message("test", 1)
    assert recovered.search_memories([0, 1])[0].record.content == "A made-up keepsake"
    assert recovered.list_documents()[0]["title"] == "Fixture map"
    assert (root / "attachments" / "example.txt").read_text() == "fixture attachments"
    assert json.loads(config.read_text())["assistant"]["user_display_name"] == "Example"
    assert (root / ".aiko-pairing-key").read_text() == "fixture-secret"


def test_rejects_busy_data_for_both_commands(home):
    root, config, bundle = home
    with exclusive_data(root):
        for action in ("create", "restore"):
            result = cli(action, root, config, bundle)
            assert result.returncode != 0 and "using this data" in result.stderr
    assert not bundle.exists()


def test_committed_wal_pages_are_in_the_snapshot(home):
    root, config, bundle = home
    with closing(sqlite3.connect(root / backup.DATABASE)) as db:
        db.execute("PRAGMA wal_autocheckpoint=0")
        db.execute("INSERT INTO sample VALUES ('only in WAL')")
        db.commit()
        assert (root / (backup.DATABASE + "-wal")).stat().st_size > 0
        backup.create(root, config, bundle)
    with closing(sqlite3.connect(bundle / backup.DATABASE)) as snapshot:
        assert snapshot.execute("SELECT COUNT(*) FROM sample").fetchone() == (2,)


def test_damage_detected_before_replacing_any_state(home):
    root, config, bundle = home
    backup.create(root, config, bundle)
    (bundle / "attachments" / "example.txt").write_text("Corrupt")
    marker = root / "persona" / "example.txt"
    marker.write_text("New local work")
    before = config.read_bytes()
    with pytest.raises(ValueError, match="checksum"):
        backup.restore(root, config, bundle)
    assert marker.read_text() == "New local work"
    assert config.read_bytes() == before and not (root / backup.PENDING).exists()


def test_interrupted_install_resumes_under_startup_lock(home):
    root, config, bundle = home
    backup.create(root, config, bundle)
    (root / "documents" / "example.txt").write_text("Newer")
    rename = Path.rename

    def interrupt(path, target):
        if path.name == "documents" and path.parent.name == "new":
            raise OSError("interrupted")
        return rename(path, target)

    with patch.object(Path, "rename", interrupt), pytest.raises(OSError, match="interrupted"):
        backup.restore(root, config, bundle)
    with exclusive_data(root):
        backup.finish_restore(root, config)
    assert (root / "documents" / "example.txt").read_text() == "fixture documents"
    assert not (root / backup.PENDING).exists()
