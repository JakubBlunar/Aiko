"""Private item placement and delivery. Ordinary world readers use the exposed view."""

APARTMENT_SCHEMA = """
CREATE TABLE IF NOT EXISTS world_box_contents (
    item_id INTEGER PRIMARY KEY REFERENCES world_items(id) ON DELETE CASCADE,
    box_id INTEGER NOT NULL REFERENCES world_items(id) ON DELETE CASCADE,
    CHECK(item_id <> box_id)
);
CREATE INDEX IF NOT EXISTS idx_box_contents_parent ON world_box_contents(box_id);
CREATE TABLE IF NOT EXISTS world_packages (
    box_id INTEGER PRIMARY KEY REFERENCES world_items(id) ON DELETE CASCADE,
    request_key TEXT NOT NULL UNIQUE,
    due_on TEXT NOT NULL,
    delivered_at TEXT,
    first_opened_at TEXT,
    request_digest TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS world_card_text (
    item_id INTEGER PRIMARY KEY REFERENCES world_items(id) ON DELETE CASCADE,
    body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS world_season_members (
    piece TEXT PRIMARY KEY,
    item_id INTEGER UNIQUE NOT NULL REFERENCES world_items(id) ON DELETE CASCADE
);
CREATE VIEW IF NOT EXISTS world_exposed_items AS
SELECT i.* FROM world_items i WHERE
    NOT EXISTS (SELECT 1 FROM world_box_contents c WHERE c.item_id=i.id)
    AND NOT EXISTS (SELECT 1 FROM world_packages p WHERE p.box_id=i.id AND p.delivered_at IS NULL);
CREATE TRIGGER IF NOT EXISTS world_delete_box_contents BEFORE DELETE ON world_items BEGIN
    DELETE FROM world_items WHERE id IN
        (SELECT item_id FROM world_box_contents WHERE box_id=OLD.id);
END;
CREATE TRIGGER IF NOT EXISTS world_move_display_support AFTER UPDATE OF location_id ON world_items
WHEN NEW.location_id IS NOT OLD.location_id
AND EXISTS (SELECT 1 FROM world_season_members WHERE item_id=OLD.id AND piece='tree') BEGIN
    UPDATE world_items SET state_json=json_remove(state_json,'$.display'),updated_at=NEW.updated_at
    WHERE json_valid(state_json) AND json_extract(state_json,'$.display.anchor_id')=OLD.id;
END;
CREATE TRIGGER IF NOT EXISTS world_remove_display_support BEFORE DELETE ON world_items
WHEN EXISTS (SELECT 1 FROM world_season_members WHERE item_id=OLD.id AND piece='tree') BEGIN
    UPDATE world_items SET state_json=json_remove(state_json,'$.display')
    WHERE json_valid(state_json) AND json_extract(state_json,'$.display.anchor_id')=OLD.id;
END;
"""
