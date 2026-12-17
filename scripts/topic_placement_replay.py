"""Paired persisted placements with real local embeddings and a deliberate misplacement."""
from contextlib import closing

from app.core.conversation.topic_cluster_store import ClusterRow, TopicClusterStore
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from scripts.overnight_replay import run
from scripts.review_topic_health import placements


def replay(path, embed):
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        groups = (
            ("Mira tuned a cello.", "Mira rehearsed a cello duet.",
             "Mira learned a cello piece.", "Mira replaced her cello strings."),
            ("Mira planted carrots.", "Mira grew garden carrots.",
             "Mira harvested the carrots.", "Mira dug a vegetable patch."),
        )
        assignments = {}
        for cid, lines in enumerate(groups, 1):
            for line in lines:
                row = store.add(line, "event", embed(line), skip_dedupe=True)
                assignments[row.id] = cid
        news = "Mira practised the cello."
        point = store.add(news, "event", embed(news), skip_dedupe=True)
        graph = TopicClusterStore(db)
        for actual in (1, 2):
            assignments[point.id] = actual
            graph.replace_all([ClusterRow(cid, size=list(assignments.values()).count(cid))
                               for cid in (1, 2)], assignments)
            before = db._get_conn().total_changes
            result = placements(db._get_conn(), limit=1)[0]
            print(result)
            assert result["memory_id"] == point.id and result["majority"] == 1
            assert result["disagreement"] == (actual == 2)
            assert (result["centroid"] > result["rival_score"]) == (actual == 1)
            assert db._get_conn().total_changes == before


def trial(root, client, args, embedder):
    replay(root / "placements.db", embedder.embed)


if __name__ == "__main__":
    run(trial, embedding=True)
