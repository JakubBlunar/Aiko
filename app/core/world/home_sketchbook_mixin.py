"""One-time provisions for quiet activities in the apartment."""
from __future__ import annotations

import json

from app.core.infra import timephrase
from app.core.world.home_sketches import new_sketchbook

SKETCH_SEED_KEY = "home_actions.sketch_seed.v1"
PRINT_SEED_KEY = "home_actions.print_seed.v1"
FRAME_SEED_KEY = "home_actions.frame_seed.v1"
MAT_SEED_KEY = "home_actions.mat_seed.v1"
WINDOW_SEED_KEY = "home_actions.window.v1"
MUSIC_SEED_KEY = "home_actions.music.v1"
MATERIAL_SEED_KEYS = (SKETCH_SEED_KEY, PRINT_SEED_KEY, FRAME_SEED_KEY, MAT_SEED_KEY,
                      WINDOW_SEED_KEY, MUSIC_SEED_KEY)


class HomeSketchbookMixin:
    def ensure_home_sketchbook(self):
        sketch = self._ensure_materials(SKETCH_SEED_KEY, "desk", (
            ("home_sketchbook", "sketchbook", "sketchbook",
             {"home_sketchbook": new_sketchbook()}),
            ("home_sketch_tools", "pencil and eraser set", "art_supply",
             {"home_drawing_tools": ["pencil", "eraser"]}),
        ), "Household drawing materials; no historical work is implied.")
        rack = self._ensure_materials(PRINT_SEED_KEY, "desk", (
            ("home_print_rack", "print drying rack", "gadget",
             {"home_print_rack": {"schema": 1, "prints": []}, "home_essential": True}),
        ), "A tabletop print kit with ink, paper, one drying clip, a signing pencil and a folio.")
        frame = self._ensure_materials(FRAME_SEED_KEY, "bookshelf", (
            ("folio_frame", "wall frame", "gadget",
             {"home_frame": True, "home_essential": True}),
        ), "A frame beside the bookshelf for one signed print.")
        window = self._ensure_materials(WINDOW_SEED_KEY, "window_seat", (
            ("home_window", "window", "gadget", {"home_essential": True}),
            ("home_curtains", "curtains", "gadget", {"home_essential": True}),
        ), "An adjustable fixture beside the window seat.")
        music = self._ensure_materials(MUSIC_SEED_KEY, "beanbag", (
            ("home_music", "music player", "gadget", {"home_essential": True}),
        ), "A simulated music player with a small instrumental selection.")
        return sketch or rack or frame or window or music

    def ensure_home_stretch_mat(self):
        return self._ensure_materials(MAT_SEED_KEY, "mirror_corner", (
            ("home_stretch_mat", "padded stretching mat", "other",
             {"home_stretch_mat": {"schema": 1}}),
        ), "A soft, rollable floor mat for stretching or taking a movement break.")

    def _ensure_materials(self, seed_key, location, kit, description):
        conn = self._get_conn()
        with self._home_action_lock:
            conn.execute("BEGIN IMMEDIATE")
            try:
                if conn.execute("SELECT 1 FROM kv_meta WHERE key=?", (seed_key,)).fetchone():
                    conn.rollback()
                    return False
                spot = conn.execute(
                    "SELECT l.id FROM world_locations l JOIN world_scenes s "
                    "ON s.id=l.scene_id WHERE s.origin='builtin' AND l.slug=?", (location,),
                ).fetchone()
                if spot is None:
                    conn.rollback()
                    return False
                at = timephrase.utcnow().isoformat()
                for slug, name, kind, state in kit:
                    if conn.execute("SELECT 1 FROM world_items WHERE slug=?", (slug,)).fetchone():
                        continue
                    conn.execute(
                        "INSERT INTO world_items (slug,name,description,kind,consumable,quantity,"
                        "location_id,home_location_id,state_json,given_by,created_at,updated_at) "
                        "VALUES (?,?,? ,?,0,1,?,?,?,'household',?,?)",
                        (slug, name, description,
                         kind, spot[0], spot[0], json.dumps(state), at, at),
                    )
                conn.execute("INSERT INTO kv_meta (key,value,updated_at) VALUES (?,'1',?)",
                             (seed_key, at))
                conn.commit()
            except BaseException:
                conn.rollback()
                raise
            self._reload_mirror()
        return True
