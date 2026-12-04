from contextlib import closing
from datetime import datetime, timedelta, timezone

from app.core.infra.chat_database import ChatDatabase
from scripts.telemetry_retention_trial import TABLES, trial


def test_trial_preserves_source_and_distinguishes_pending_at_cutoff(tmp_path):
    source = tmp_path / "fiction.db"
    anchor = datetime(2026, 12, 4, tzinfo=timezone.utc)
    cutoff = anchor - timedelta(days=90)
    old = cutoff - timedelta(seconds=1)
    recent = anchor - timedelta(days=1)
    times = (old, old, cutoff, recent, recent, recent)
    with closing(ChatDatabase(source)._get_conn()) as conn:
        conn.execute(
            "INSERT INTO concepts (id,label,status,created_at,updated_at) "
            "VALUES (1,'likes puzzles','active',?,?)", (old.isoformat(), old.isoformat()),
        )
        for turn, when in enumerate(times, 1):
            stamp = when.isoformat()
            pending = turn == 1
            conn.execute(
                "INSERT INTO surfacing_outcomes (assistant_message_id,item_kind,item_id,"
                "echoed,echo_kind,echo_score,engagement_label,created_at,settled_at) "
                "VALUES (?,'concept',1,?,'semantic',0.71,'engaged',?,?)",
                (turn, None if pending else 1, stamp, None if pending else stamp),
            )
            conn.execute(
                "INSERT INTO turn_prompt_blocks (assistant_message_id,block,created_at) "
                "VALUES (?,'concept',?)", (turn, stamp),
            )
            conn.execute(
                "INSERT INTO cue_decisions (assistant_message_id,cue,outcome,created_at) "
                "VALUES (?,'curiosity','declined',?)", (turn, stamp),
            )
        conn.commit()
        # Leave the source open in WAL mode to exercise the online backup path.
        result = trial(source, anchor)
        longer = trial(source, anchor, keep_days=180)
        assert conn.execute("SELECT COUNT(*) FROM surfacing_outcomes").fetchone()[0] == 6
        assert conn.execute("SELECT id FROM surfacing_outcomes WHERE settled_at IS NULL").fetchall()
        assert conn.execute("SELECT COUNT(*) FROM turn_prompt_blocks").fetchone()[0] == 6
        assert conn.execute("SELECT COUNT(*) FROM cue_decisions").fetchone()[0] == 6

    assert result["before"] == dict.fromkeys(TABLES, 6)
    assert longer["oldest_entry"] == dict.fromkeys(TABLES, old.isoformat())
    assert longer["eligible"] == dict.fromkeys(TABLES, 0)
    for policy in ("age_only", "keep_pending"):
        assert longer[policy]["removed"] == dict.fromkeys(TABLES, 0)
        assert longer[policy]["changed_reports"]["lifetime"] == []
        assert longer[policy]["saved_compacted_bytes"] == 0
    assert result["eligible"] == dict.fromkeys(TABLES, 2)
    assert result["standing"]["standing_warmed"] == 1
    assert result["old_pending"] == result["pending"] == 1
    assert result["age_only"]["pending_lost"] == 1
    assert result["keep_pending"]["pending_lost"] == 0
    for policy in ("age_only", "keep_pending"):
        outcome = result[policy]
        assert outcome["standing_equal"]
        assert outcome["changed_reports"]["7"] == outcome["changed_reports"]["90"] == []
        assert "cue_declines" in outcome["changed_reports"]["lifetime"]
        assert outcome["lifetime_block_turns"] == 4
        assert outcome["removed"]["surfacing_outcomes"] == (2 if policy == "age_only" else 1)
