PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS source_documents(
 id INTEGER PRIMARY KEY, path TEXT NOT NULL UNIQUE, url TEXT NOT NULL,
 sha256 TEXT NOT NULL, retrieved_at TEXT NOT NULL, kind TEXT NOT NULL,
 parameters_json TEXT NOT NULL DEFAULT '{}', parser_version TEXT NOT NULL DEFAULT '1');
CREATE TABLE IF NOT EXISTS ingestion_runs(
 id INTEGER PRIMARY KEY, started_at TEXT NOT NULL, finished_at TEXT,
 kind TEXT NOT NULL, status TEXT NOT NULL, summary_json TEXT);
CREATE TABLE IF NOT EXISTS amcs(
 id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, amfi_mf_id TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS funds(
 id INTEGER PRIMARY KEY, amc_id INTEGER NOT NULL REFERENCES amcs,
 identity_key TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
 identity_basis TEXT NOT NULL, launch_date TEXT,
 status TEXT NOT NULL DEFAULT 'unknown', source_id INTEGER NOT NULL REFERENCES source_documents);
CREATE TABLE IF NOT EXISTS plans(
 id INTEGER PRIMARY KEY, fund_id INTEGER NOT NULL REFERENCES funds,
 plan_type TEXT NOT NULL CHECK(plan_type='DIRECT'), UNIQUE(fund_id,plan_type));
CREATE TABLE IF NOT EXISTS nav_series(
 id INTEGER PRIMARY KEY, plan_id INTEGER NOT NULL REFERENCES plans,
 amfi_code TEXT NOT NULL UNIQUE, source_name TEXT NOT NULL,
 option_name TEXT NOT NULL, option_type TEXT NOT NULL CHECK(option_type IN('GROWTH','IDCW','OTHER')),
 scheme_type TEXT NOT NULL, classification_basis TEXT NOT NULL,
 source_id INTEGER NOT NULL REFERENCES source_documents,
 source_row INTEGER NOT NULL, representative INTEGER NOT NULL DEFAULT 0 CHECK(representative IN(0,1)));
CREATE UNIQUE INDEX IF NOT EXISTS representative_growth ON nav_series(plan_id) WHERE representative=1;
CREATE TABLE IF NOT EXISTS series_aliases(
 series_id INTEGER NOT NULL REFERENCES nav_series, name TEXT NOT NULL,
 source_id INTEGER NOT NULL REFERENCES source_documents, source_row INTEGER NOT NULL,
 first_seen TEXT NOT NULL, last_seen TEXT NOT NULL,
 PRIMARY KEY(series_id,name,source_id));
CREATE TABLE IF NOT EXISTS identifiers(
 id INTEGER PRIMARY KEY, fund_id INTEGER REFERENCES funds, series_id INTEGER REFERENCES nav_series,
 kind TEXT NOT NULL, value TEXT NOT NULL, role TEXT NOT NULL DEFAULT '',
 source_id INTEGER NOT NULL REFERENCES source_documents,
 CHECK((fund_id IS NULL)!=(series_id IS NULL)),
 UNIQUE(kind,value,role,series_id), UNIQUE(kind,value,role,fund_id));
CREATE TABLE IF NOT EXISTS categories(
 id INTEGER PRIMARY KEY, name TEXT NOT NULL,
 origin TEXT NOT NULL CHECK(origin IN('official','custom')), archived INTEGER NOT NULL DEFAULT 0,
 source_id INTEGER REFERENCES source_documents, UNIQUE(name,origin));
CREATE TABLE IF NOT EXISTS subcategories(
 id INTEGER PRIMARY KEY, category_id INTEGER NOT NULL REFERENCES categories,
 name TEXT NOT NULL, archived INTEGER NOT NULL DEFAULT 0,
 source_id INTEGER REFERENCES source_documents, UNIQUE(category_id,name));
CREATE TABLE IF NOT EXISTS fund_classifications(
 id INTEGER PRIMARY KEY, fund_id INTEGER NOT NULL REFERENCES funds,
 subcategory_id INTEGER NOT NULL REFERENCES subcategories, observed_date TEXT NOT NULL,
 effective_from TEXT, effective_to TEXT, source_id INTEGER REFERENCES source_documents,
 UNIQUE(fund_id,subcategory_id,observed_date));
CREATE TABLE IF NOT EXISTS peer_sets(
 id INTEGER PRIMARY KEY, subcategory_id INTEGER NOT NULL REFERENCES subcategories,
 name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '', archived INTEGER NOT NULL DEFAULT 0,
 UNIQUE(subcategory_id,name));
CREATE TABLE IF NOT EXISTS peer_set_memberships(
 id INTEGER PRIMARY KEY, peer_set_id INTEGER NOT NULL REFERENCES peer_sets,
 fund_id INTEGER NOT NULL REFERENCES funds,
 valid_from TEXT NOT NULL CHECK(valid_from GLOB '????-??-??'), valid_to TEXT,
 reason TEXT NOT NULL DEFAULT '', CHECK(valid_to IS NULL OR valid_to>valid_from));
CREATE TRIGGER IF NOT EXISTS membership_no_overlap_insert BEFORE INSERT ON peer_set_memberships
BEGIN
 SELECT RAISE(ABORT,'overlapping membership') WHERE EXISTS(
 SELECT 1 FROM peer_set_memberships m WHERE m.peer_set_id=NEW.peer_set_id AND m.fund_id=NEW.fund_id
 AND m.valid_from<COALESCE(NEW.valid_to,'9999-12-31')
 AND NEW.valid_from<COALESCE(m.valid_to,'9999-12-31'));
 SELECT RAISE(ABORT,'membership predates known launch') WHERE EXISTS(
 SELECT 1 FROM funds WHERE id=NEW.fund_id AND launch_date>NEW.valid_from);
END;
CREATE TRIGGER IF NOT EXISTS membership_no_overlap_update BEFORE UPDATE ON peer_set_memberships
BEGIN
 SELECT RAISE(ABORT,'overlapping membership') WHERE EXISTS(
 SELECT 1 FROM peer_set_memberships m WHERE m.id!=NEW.id AND m.peer_set_id=NEW.peer_set_id AND m.fund_id=NEW.fund_id
 AND m.valid_from<COALESCE(NEW.valid_to,'9999-12-31')
 AND NEW.valid_from<COALESCE(m.valid_to,'9999-12-31'));
 SELECT RAISE(ABORT,'membership predates known launch') WHERE EXISTS(
 SELECT 1 FROM funds WHERE id=NEW.fund_id AND launch_date>NEW.valid_from);
END;
CREATE TABLE IF NOT EXISTS nav_observations(
 series_id INTEGER NOT NULL REFERENCES nav_series, valuation_date TEXT NOT NULL,
 nav_scaled INTEGER NOT NULL CHECK(nav_scaled>=0), raw_value TEXT NOT NULL,
 source_id INTEGER NOT NULL REFERENCES source_documents, source_row INTEGER NOT NULL,
 PRIMARY KEY(series_id,valuation_date));
CREATE INDEX IF NOT EXISTS nav_date_idx ON nav_observations(valuation_date,series_id);
CREATE TABLE IF NOT EXISTS nav_conflicts(
 id INTEGER PRIMARY KEY, series_id INTEGER NOT NULL REFERENCES nav_series, valuation_date TEXT NOT NULL,
 existing_value INTEGER NOT NULL, candidate_value INTEGER NOT NULL, raw_value TEXT NOT NULL,
 source_id INTEGER NOT NULL REFERENCES source_documents, source_row INTEGER NOT NULL,
 UNIQUE(series_id,valuation_date,candidate_value,source_id));
CREATE TABLE IF NOT EXISTS expense_disclosures(
 id INTEGER PRIMARY KEY, plan_id INTEGER NOT NULL REFERENCES plans,
 series_id INTEGER REFERENCES nav_series, scope TEXT NOT NULL CHECK(scope IN('plan','series')),
 observation_date TEXT NOT NULL, effective_date TEXT,
 reference_start TEXT, reference_end TEXT, reference_basis TEXT NOT NULL,
 frequency TEXT NOT NULL, definition_version TEXT NOT NULL,
 total_ter_scaled INTEGER, total_raw TEXT,
 source_id INTEGER NOT NULL REFERENCES source_documents, source_row INTEGER NOT NULL,
 raw_json TEXT NOT NULL, fingerprint TEXT NOT NULL UNIQUE,
 CHECK((scope='plan' AND series_id IS NULL) OR (scope='series' AND series_id IS NOT NULL)));
CREATE INDEX IF NOT EXISTS expense_plan_date_idx ON expense_disclosures(plan_id,observation_date);
CREATE TABLE IF NOT EXISTS expense_components(
 disclosure_id INTEGER NOT NULL REFERENCES expense_disclosures,
 source_label TEXT NOT NULL, value_scaled INTEGER, raw_value TEXT,
 PRIMARY KEY(disclosure_id,source_label));
CREATE TABLE IF NOT EXISTS data_issues(
 id INTEGER PRIMARY KEY, issue_key TEXT NOT NULL UNIQUE, kind TEXT NOT NULL,
 entity TEXT NOT NULL, detail TEXT NOT NULL,
 source_id INTEGER REFERENCES source_documents, source_row INTEGER, status TEXT NOT NULL DEFAULT 'open');
CREATE INDEX IF NOT EXISTS issue_kind_entity_idx ON data_issues(kind,entity);
CREATE TABLE IF NOT EXISTS audit_events(
 id INTEGER PRIMARY KEY, recorded_at TEXT NOT NULL, action TEXT NOT NULL, details_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS comparison_snapshots(
 id INTEGER PRIMARY KEY, peer_set_id INTEGER NOT NULL REFERENCES peer_sets,
 created_at TEXT NOT NULL, end_date TEXT NOT NULL, calculation_version TEXT NOT NULL,
 request_json TEXT NOT NULL, result_json TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS comparison_peer_created ON comparison_snapshots(peer_set_id,created_at DESC);
CREATE TABLE IF NOT EXISTS comparison_results(
 snapshot_id INTEGER NOT NULL REFERENCES comparison_snapshots,
 fund_id INTEGER NOT NULL REFERENCES funds, series_id INTEGER REFERENCES nav_series,
 anchor_date TEXT NOT NULL, data_json TEXT NOT NULL,
 PRIMARY KEY(snapshot_id,fund_id,anchor_date));
CREATE TABLE IF NOT EXISTS anchor_dates(
 id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE,
 anchor_date TEXT NOT NULL, archived INTEGER NOT NULL DEFAULT 0 CHECK(archived IN(0,1)),
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE VIEW IF NOT EXISTS v_latest_nav AS
 SELECT f.id fund_id,f.name fund_name,a.name amc,s.amfi_code,s.id series_id,s.option_type,s.option_name,
 n.valuation_date,n.nav_scaled,n.raw_value,n.source_id,n.source_row
 FROM nav_observations n JOIN nav_series s ON s.id=n.series_id JOIN plans p ON p.id=s.plan_id
 JOIN funds f ON f.id=p.fund_id JOIN amcs a ON a.id=f.amc_id
 WHERE n.valuation_date=(SELECT MAX(n2.valuation_date) FROM nav_observations n2 WHERE n2.series_id=n.series_id);
CREATE VIEW IF NOT EXISTS v_fund_classifications AS
 SELECT f.id fund_id,f.name fund_name,c.name category,sc.name subcategory,c.origin,
 fc.observed_date,fc.effective_from,fc.effective_to,fc.source_id
 FROM fund_classifications fc JOIN funds f ON f.id=fc.fund_id
 JOIN subcategories sc ON sc.id=fc.subcategory_id JOIN categories c ON c.id=sc.category_id
 WHERE c.origin='custom' OR fc.observed_date=(SELECT MAX(fc2.observed_date) FROM fund_classifications fc2
 JOIN subcategories s2 ON s2.id=fc2.subcategory_id JOIN categories c2 ON c2.id=s2.category_id
 WHERE fc2.fund_id=fc.fund_id AND c2.origin=c.origin);
CREATE VIEW IF NOT EXISTS v_peer_set_members AS
 SELECT ps.id peer_set_id,ps.name peer_set,sc.name subcategory,c.name category,m.fund_id,
 f.name fund_name,m.valid_from,m.valid_to FROM peer_set_memberships m
 JOIN peer_sets ps ON ps.id=m.peer_set_id JOIN subcategories sc ON sc.id=ps.subcategory_id
 JOIN categories c ON c.id=sc.category_id JOIN funds f ON f.id=m.fund_id;
CREATE VIEW IF NOT EXISTS v_current_peer_set_members AS
 SELECT * FROM v_peer_set_members WHERE valid_from<=date('now','+5 hours','+30 minutes')
 AND (valid_to IS NULL OR valid_to>date('now','+5 hours','+30 minutes'));
CREATE VIEW IF NOT EXISTS v_latest_expenses AS
 SELECT e.*,p.fund_id,f.name fund_name FROM expense_disclosures e
 JOIN plans p ON p.id=e.plan_id JOIN funds f ON f.id=p.fund_id
 WHERE e.observation_date=(SELECT MAX(e2.observation_date) FROM expense_disclosures e2
 WHERE e2.plan_id=e.plan_id AND e2.scope=e.scope AND COALESCE(e2.series_id,-1)=COALESCE(e.series_id,-1)
 AND e2.definition_version=e.definition_version);
CREATE VIEW IF NOT EXISTS v_peer_growth_nav AS
 SELECT m.peer_set_id,m.peer_set,m.fund_id,m.fund_name,s.id series_id,s.amfi_code,
 n.valuation_date,n.nav_scaled,n.raw_value FROM v_peer_set_members m
 JOIN plans p ON p.fund_id=m.fund_id JOIN nav_series s ON s.plan_id=p.id
 JOIN nav_observations n ON n.series_id=s.id
 WHERE s.representative=1 AND s.option_type='GROWTH'
 AND n.valuation_date>=m.valid_from AND (m.valid_to IS NULL OR n.valuation_date<m.valid_to);
PRAGMA user_version=5;
