-- What people create in the app. AMFI data lives in amfi.sqlite, which can be rebuilt without touching this file.
-- fund_id is a scheme id and series ids are AMFI codes. amfi_code keeps a membership on its fund if schemes are regrouped.
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS categories(
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, origin TEXT NOT NULL CHECK(origin IN('official','custom')),
 archived INTEGER NOT NULL DEFAULT 0, source_id INTEGER, UNIQUE(name,origin));
CREATE TABLE IF NOT EXISTS subcategories(
 id INTEGER PRIMARY KEY, category_id INTEGER NOT NULL REFERENCES categories, name TEXT NOT NULL,
 archived INTEGER NOT NULL DEFAULT 0, source_id INTEGER, UNIQUE(category_id,name));
CREATE TABLE IF NOT EXISTS fund_classifications(
 id INTEGER PRIMARY KEY, fund_id INTEGER NOT NULL, subcategory_id INTEGER NOT NULL REFERENCES subcategories,
 observed_date TEXT NOT NULL, effective_from TEXT, effective_to TEXT, source_id INTEGER, amfi_code INTEGER,
 UNIQUE(fund_id,subcategory_id,observed_date));
CREATE INDEX IF NOT EXISTS classification_sub ON fund_classifications(subcategory_id,fund_id);
CREATE TABLE IF NOT EXISTS peer_sets(
 id INTEGER PRIMARY KEY, subcategory_id INTEGER NOT NULL REFERENCES subcategories, name TEXT NOT NULL,
 description TEXT NOT NULL DEFAULT '', archived INTEGER NOT NULL DEFAULT 0, UNIQUE(subcategory_id,name));
CREATE TABLE IF NOT EXISTS peer_set_memberships(
 id INTEGER PRIMARY KEY, peer_set_id INTEGER NOT NULL REFERENCES peer_sets, fund_id INTEGER NOT NULL,
 valid_from TEXT NOT NULL CHECK(valid_from GLOB '????-??-??'), valid_to TEXT, reason TEXT NOT NULL DEFAULT '',
 amfi_code INTEGER, CHECK(valid_to IS NULL OR valid_to>valid_from));
CREATE INDEX IF NOT EXISTS membership_fund ON peer_set_memberships(fund_id);
CREATE TRIGGER IF NOT EXISTS membership_no_overlap_insert BEFORE INSERT ON peer_set_memberships
BEGIN
 SELECT RAISE(ABORT,'overlapping membership') WHERE EXISTS(SELECT 1 FROM peer_set_memberships m
  WHERE m.peer_set_id=NEW.peer_set_id AND m.fund_id=NEW.fund_id AND m.valid_from<COALESCE(NEW.valid_to,'9999-12-31')
  AND NEW.valid_from<COALESCE(m.valid_to,'9999-12-31'));
END;
CREATE TRIGGER IF NOT EXISTS membership_no_overlap_update BEFORE UPDATE OF valid_from,valid_to ON peer_set_memberships
BEGIN
 SELECT RAISE(ABORT,'overlapping membership') WHERE EXISTS(SELECT 1 FROM peer_set_memberships m
  WHERE m.id!=NEW.id AND m.peer_set_id=NEW.peer_set_id AND m.fund_id=NEW.fund_id AND m.valid_from<COALESCE(NEW.valid_to,'9999-12-31')
  AND NEW.valid_from<COALESCE(m.valid_to,'9999-12-31'));
END;
-- A Growth code someone chose for a fund in place of the automatic one.
CREATE TABLE IF NOT EXISTS growth_choice(amfi_code INTEGER PRIMARY KEY, fund_id INTEGER NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS audit_events(id INTEGER PRIMARY KEY, recorded_at TEXT NOT NULL, action TEXT NOT NULL, details_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS comparison_snapshots(
 id INTEGER PRIMARY KEY, peer_set_id INTEGER NOT NULL REFERENCES peer_sets, created_at TEXT NOT NULL, end_date TEXT NOT NULL,
 calculation_version TEXT NOT NULL, request_json TEXT NOT NULL, result_json TEXT NOT NULL,
 legacy INTEGER NOT NULL DEFAULT 0);  -- 1: result_json holds fund ids of the earlier database, see legacy_fund
CREATE INDEX IF NOT EXISTS comparison_peer_created ON comparison_snapshots(peer_set_id,created_at DESC);
CREATE TABLE IF NOT EXISTS comparison_results(
 snapshot_id INTEGER NOT NULL REFERENCES comparison_snapshots, fund_id INTEGER NOT NULL, series_id INTEGER,
 anchor_date TEXT NOT NULL, data_json TEXT NOT NULL, PRIMARY KEY(snapshot_id,fund_id,anchor_date));
CREATE TABLE IF NOT EXISTS anchor_dates(
 id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE, anchor_date TEXT NOT NULL,
 archived INTEGER NOT NULL DEFAULT 0 CHECK(archived IN(0,1)), created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
-- Which fund here is which in the earlier data/nav.sqlite.
CREATE TABLE IF NOT EXISTS legacy_fund(old_id INTEGER PRIMARY KEY, fund_id INTEGER NOT NULL, amfi_code INTEGER NOT NULL);
-- Figures worked out once after each data update.
CREATE TABLE IF NOT EXISTS cache(key TEXT PRIMARY KEY, value TEXT NOT NULL);
PRAGMA user_version=100;
