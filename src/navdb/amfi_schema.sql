-- Complete AMFI store: every plan and option, NAV and TER, linked by scheme.
-- Numbers are integers scaled by 100,000,000 (NAV rupees, TER percentage points).
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS source_file(
 id INTEGER PRIMARY KEY, path TEXT NOT NULL, sha256 TEXT NOT NULL UNIQUE, url TEXT NOT NULL DEFAULT '',
 kind TEXT NOT NULL CHECK(kind IN('nav','ter','master')), retrieved_at TEXT NOT NULL, period TEXT NOT NULL DEFAULT '',
 rows_read INTEGER NOT NULL DEFAULT 0, rows_kept INTEGER NOT NULL DEFAULT 0, rows_rejected INTEGER NOT NULL DEFAULT 0,
 loaded_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS amc(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);

-- One underlying mutual fund scheme. Rebuilt from published names by the linker;
-- key is stable because it is derived from its lowest AMFI code.
CREATE TABLE IF NOT EXISTS scheme(
 id INTEGER PRIMARY KEY, amc_id INTEGER NOT NULL REFERENCES amc, name TEXT NOT NULL,
 structure TEXT NOT NULL, category TEXT NOT NULL, launch_date TEXT, first_nav TEXT, last_nav TEXT,
 active INTEGER NOT NULL, in_master INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS scheme_name(
 scheme_id INTEGER NOT NULL REFERENCES scheme ON DELETE CASCADE, norm TEXT NOT NULL, name TEXT NOT NULL,
 origin TEXT NOT NULL, PRIMARY KEY(scheme_id,norm)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS scheme_name_norm ON scheme_name(norm);

-- One AMFI code = one plan and option of a scheme.
CREATE TABLE IF NOT EXISTS series(
 amfi_code INTEGER PRIMARY KEY, scheme_id INTEGER REFERENCES scheme, name TEXT NOT NULL,
 plan TEXT NOT NULL CHECK(plan IN('DIRECT','REGULAR','SINGLE','OTHER')), plan_basis TEXT NOT NULL,
 option TEXT NOT NULL CHECK(option IN('GROWTH','IDCW','BONUS','OTHER')), option_label TEXT NOT NULL DEFAULT '',
 frequency TEXT NOT NULL DEFAULT '', segregated INTEGER NOT NULL DEFAULT 0,
 isin TEXT NOT NULL DEFAULT '', isin_reinvestment TEXT NOT NULL DEFAULT '',
 first_nav TEXT, last_nav TEXT, nav_count INTEGER NOT NULL DEFAULT 0,
 main INTEGER NOT NULL DEFAULT 0);  -- 1: the scheme's Growth code for this plan, the one to compare with other schemes
CREATE INDEX IF NOT EXISTS series_scheme ON series(scheme_id,plan,option);
CREATE INDEX IF NOT EXISTS series_isin ON series(isin);
-- Every label AMFI has published for a code, with the dates it was seen.
CREATE TABLE IF NOT EXISTS series_label(
 amfi_code INTEGER NOT NULL, name TEXT NOT NULL, plan TEXT NOT NULL, option TEXT NOT NULL, isin TEXT NOT NULL,
 isin_reinvestment TEXT NOT NULL, amc TEXT NOT NULL, category TEXT NOT NULL, first_seen TEXT NOT NULL, last_seen TEXT NOT NULL,
 PRIMARY KEY(amfi_code,name,plan,option,isin,isin_reinvestment,amc,category)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS master(
 amfi_code INTEGER PRIMARY KEY, amc TEXT NOT NULL, scheme_name TEXT NOT NULL, structure TEXT NOT NULL, category TEXT NOT NULL,
 nav_name TEXT NOT NULL, launch_date TEXT, closure_date TEXT, isin TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS nav(
 amfi_code INTEGER NOT NULL, day TEXT NOT NULL, value INTEGER NOT NULL, source_id INTEGER NOT NULL, source_row INTEGER NOT NULL,
 PRIMARY KEY(amfi_code,day)) WITHOUT ROWID;
-- Values AMFI later replaced, and rows that hold no usable NAV. Nothing is dropped silently.
CREATE TABLE IF NOT EXISTS nav_revision(
 amfi_code INTEGER NOT NULL, day TEXT NOT NULL, value INTEGER NOT NULL, source_id INTEGER NOT NULL, source_row INTEGER NOT NULL,
 PRIMARY KEY(amfi_code,day,value)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS nav_reject(
 source_id INTEGER NOT NULL, source_row INTEGER NOT NULL, reason TEXT NOT NULL, raw TEXT NOT NULL,
 PRIMARY KEY(source_id,source_row)) WITHOUT ROWID;

-- A scheme as identified in AMFI's TER files: scheme code (may be blank) plus published name.
CREATE TABLE IF NOT EXISTS ter_scheme(
 id INTEGER PRIMARY KEY, code TEXT NOT NULL, code_raw TEXT NOT NULL, name TEXT NOT NULL, norm TEXT NOT NULL,
 structure TEXT NOT NULL, category TEXT NOT NULL, first_day TEXT, last_day TEXT, days INTEGER NOT NULL DEFAULT 0,
 UNIQUE(code,name));
CREATE TABLE IF NOT EXISTS ter(
 ter_scheme_id INTEGER NOT NULL REFERENCES ter_scheme, day TEXT NOT NULL, plan TEXT NOT NULL CHECK(plan IN('DIRECT','REGULAR')),
 total INTEGER, base INTEGER, part2 INTEGER, part3 INTEGER, part4 INTEGER,
 layout INTEGER NOT NULL, source_id INTEGER NOT NULL, source_row INTEGER NOT NULL,
 PRIMARY KEY(ter_scheme_id,plan,day)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS ter_conflict(
 ter_scheme_id INTEGER NOT NULL, day TEXT NOT NULL, plan TEXT NOT NULL, total INTEGER, source_id INTEGER NOT NULL, source_row INTEGER NOT NULL,
 PRIMARY KEY(ter_scheme_id,day,plan,source_id,source_row)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS ter_reject(
 source_id INTEGER NOT NULL, source_row INTEGER NOT NULL, reason TEXT NOT NULL, raw TEXT NOT NULL,
 PRIMARY KEY(source_id,source_row,reason)) WITHOUT ROWID;
-- How each TER identity was joined to a scheme. status: exact | inferred | unlinked.
CREATE TABLE IF NOT EXISTS ter_link(
 ter_scheme_id INTEGER PRIMARY KEY REFERENCES ter_scheme, scheme_id INTEGER REFERENCES scheme,
 status TEXT NOT NULL CHECK(status IN('exact','inferred','unlinked')), method TEXT NOT NULL, evidence TEXT NOT NULL DEFAULT '');
CREATE INDEX IF NOT EXISTS ter_link_scheme ON ter_link(scheme_id);
-- Independent test of a link: the yearly return gap between Direct and Regular Growth NAVs should equal the
-- gap between their TERs. verdict: agrees | differs. Links without both plans or enough days have no row.
CREATE TABLE IF NOT EXISTS ter_check(
 ter_scheme_id INTEGER PRIMARY KEY REFERENCES ter_scheme, nav_gap REAL NOT NULL, ter_gap REAL NOT NULL,
 days INTEGER NOT NULL, verdict TEXT NOT NULL);
-- Rows passed over because another identity supplies the same scheme, plan and day.
CREATE TABLE IF NOT EXISTS ter_skip(
 ter_scheme_id INTEGER NOT NULL, plan TEXT NOT NULL, day TEXT NOT NULL, used_ter_scheme_id INTEGER NOT NULL,
 same_value INTEGER NOT NULL, PRIMARY KEY(ter_scheme_id,plan,day)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS build_info(key TEXT PRIMARY KEY, value TEXT NOT NULL);

-- One TER per scheme, plan and day (see ter_skip).
CREATE VIEW IF NOT EXISTS v_scheme_ter AS
 SELECT l.scheme_id,t.plan,t.day,t.total,t.base,t.part2,t.part3,t.part4,t.layout,l.status link_status,l.method link_method,
  t.ter_scheme_id,t.source_id,t.source_row
 FROM ter t JOIN ter_link l ON l.ter_scheme_id=t.ter_scheme_id WHERE l.scheme_id IS NOT NULL
  AND NOT EXISTS(SELECT 1 FROM ter_skip k WHERE k.ter_scheme_id=t.ter_scheme_id AND k.plan=t.plan AND k.day=t.day);
-- TER applying to a series: Growth and IDCW of one plan share the rate AMFI publishes for that plan.
CREATE VIEW IF NOT EXISTS v_series_ter AS
 SELECT s.amfi_code,s.scheme_id,s.plan,s.option,t.day,t.total/100000000.0 ter_pct,t.layout,t.link_status,t.link_method
 FROM series s JOIN v_scheme_ter t ON t.scheme_id=s.scheme_id
  AND t.plan=CASE s.plan WHEN 'SINGLE' THEN 'REGULAR' ELSE s.plan END
 WHERE s.plan!='OTHER' AND s.segregated=0 AND t.total>0;
CREATE VIEW IF NOT EXISTS v_series AS
 SELECT s.amfi_code,a.name amc,m.name scheme,m.category,m.structure,s.plan,s.option,s.option_label,s.frequency,s.isin,
  s.isin_reinvestment,m.launch_date,s.first_nav,s.last_nav,s.nav_count,s.main,m.active,s.scheme_id
 FROM series s JOIN scheme m ON m.id=s.scheme_id JOIN amc a ON a.id=m.amc_id;
PRAGMA user_version=1;
