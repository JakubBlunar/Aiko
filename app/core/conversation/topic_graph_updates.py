"""Incremental edit handling without retaining stale topic vectors."""
import logging
import hashlib

import numpy as np

from app.core.conversation.topic_memory_policy import topic_member_eligible


class TopicGraphUpdatesMixin:
    @staticmethod
    def _vector_key(memory):
        vector = getattr(memory, "embedding", None)
        if vector is None:
            return b""
        return hashlib.blake2b(np.asarray(vector, dtype=np.float32).ravel().tobytes(),
                               digest_size=16).digest()

    def on_memory_updated(self, memory):
        if not self.persistent:
            self.invalidate()
            return
        with self._lock:
            warm = self._warm
            self._coact_cache = {}
        if not warm:
            return  # Warm-start reads the current memory mirror.
        if not topic_member_eligible(memory):
            self.on_memory_deleted(int(memory.id))
            return
        key = self._vector_key(memory)
        with self._lock:
            previous = self._member_vectors.get(int(memory.id))
            if previous == key:
                cluster = self._live.get(self._assignment.get(int(memory.id)))
                if cluster is not None and cluster.label_source_id == int(memory.id):
                    cluster.use_member_title([memory])
        if previous == key:
            # Source roles/labels are read from current rows. Metadata, use,
            # confidence or salience changes must not move the same point or
            # delete a singleton topic's identity.
            return
        self.on_memory_deleted(int(memory.id))
        self.on_memory_added(memory)

    def _refresh_centroid(self, cluster_id):
        with self._lock:
            cluster = self._live.get(cluster_id)
            member_ids = set(cluster.member_ids) if cluster else set()
        members = [self._memory_store.get(mid) for mid in member_ids]
        members = [m for m in members if topic_member_eligible(m)
                   and getattr(m, "embedding", None) is not None]
        if not members:
            return
        centroid = self._compute_centroid(members)
        from app.core.conversation.topic_graph import _LiveClusterToRow

        with self._lock:
            cluster = self._live.get(cluster_id)
            if cluster is None or set(cluster.member_ids) != member_ids:
                return
            cluster.centroid = centroid
            if cluster.label_source_id is not None and cluster.label_source_id not in member_ids:
                cluster.use_member_title(members)
            row = _LiveClusterToRow(cluster)
        try:
            self._cluster_store.upsert_cluster(row)
        except Exception:
            logging.getLogger("app.topic_graph").debug("centroid persist failed", exc_info=True)
