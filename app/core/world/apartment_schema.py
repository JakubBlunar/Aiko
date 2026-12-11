"""Private item placement and delivery. Ordinary world readers use the exposed view."""

EXPOSED_VIEW = """
CREATE VIEW IF NOT EXISTS world_exposed_items AS
SELECT i.* FROM world_items i WHERE
    NOT EXISTS (SELECT 1 FROM world_box_contents c WHERE c.item_id=i.id)
    AND NOT EXISTS (SELECT 1 FROM world_packages p WHERE p.box_id=i.id AND p.delivered_at IS NULL)
    AND NOT EXISTS (SELECT 1 FROM world_item_loans l WHERE l.item_id=i.id AND l.holder='user');
"""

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
    cancelled_at TEXT,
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
CREATE TABLE IF NOT EXISTS world_item_loans (
    item_id INTEGER PRIMARY KEY REFERENCES world_items(id) ON DELETE CASCADE,
    owner TEXT NOT NULL CHECK(owner IN ('aiko','user')),
    holder TEXT NOT NULL CHECK(holder IN ('aiko','user')),
    proposed_by TEXT CHECK(proposed_by IN ('aiko','user')),
    version INTEGER NOT NULL,
    last_actor TEXT,
    last_action TEXT
);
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
""" + EXPOSED_VIEW


def install_apartment_schema(conn):
    conn.executescript(APARTMENT_SCHEMA)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        columns = {r[1] for r in conn.execute("PRAGMA table_info(world_packages)")}
        if "cancelled_at" not in columns:
            conn.execute("ALTER TABLE world_packages ADD COLUMN cancelled_at TEXT")
    current = conn.execute("SELECT sql FROM sqlite_master WHERE name='world_exposed_items'")
    if "world_item_loans" not in current.fetchone()[0]:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("DROP VIEW world_exposed_items")
            conn.execute(EXPOSED_VIEW)
