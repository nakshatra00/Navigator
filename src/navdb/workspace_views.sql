-- The attached AMFI database under the table names the app's queries use. Direct plans only, as before.
CREATE TEMP VIEW amcs AS SELECT id,name FROM amfi.amc a WHERE EXISTS(SELECT 1 FROM amfi.scheme m JOIN amfi.series s ON s.scheme_id=m.id WHERE m.amc_id=a.id AND s.plan='DIRECT');
CREATE TEMP VIEW funds AS SELECT m.id,m.amc_id,m.name,'AMFI scheme' identity_basis,m.launch_date,
 CASE m.active WHEN 1 THEN 'active' ELSE 'ended' END status FROM amfi.scheme m
 WHERE EXISTS(SELECT 1 FROM amfi.series s WHERE s.scheme_id=m.id AND s.plan='DIRECT');
CREATE TEMP VIEW plans AS SELECT id,id fund_id,'DIRECT' plan_type FROM amfi.scheme;
CREATE TEMP VIEW nav_series AS SELECT s.amfi_code id,s.scheme_id plan_id,CAST(s.amfi_code AS TEXT) amfi_code,s.name source_name,
 CASE WHEN s.option_label='' THEN s.option ELSE s.option_label END option_name,
 CASE WHEN s.option IN('GROWTH','IDCW') THEN s.option ELSE 'OTHER' END option_type,
 CASE WHEN EXISTS(SELECT 1 FROM main.growth_choice g WHERE g.fund_id=s.scheme_id)
  THEN EXISTS(SELECT 1 FROM main.growth_choice g WHERE g.amfi_code=s.amfi_code) ELSE s.main END representative
 FROM amfi.series s WHERE s.plan='DIRECT';
CREATE TEMP VIEW nav_observations AS SELECT amfi_code series_id,day valuation_date,value nav_scaled,
 rtrim(rtrim(printf('%d.%08d',value/100000000,value%100000000),'0'),'.') raw_value,source_id,source_row FROM amfi.nav;
CREATE TEMP VIEW source_documents AS SELECT id,path,sha256,retrieved_at,kind,
 CASE WHEN url LIKE 'http%' THEN url WHEN kind='ter' AND period<>'' THEN 'https://www.amfiindia.com/api/populate-te-rdata-revised?MF_ID=All&Month='
  ||substr(period,6,2)||'-'||substr(period,1,4)||'&strCat=-1&strType=-1&excel=true' ELSE 'https://www.amfiindia.com' END url FROM amfi.source_file;
CREATE TEMP VIEW expense_disclosures AS SELECT t.ter_scheme_id*100000+CAST(julianday(t.day)-2400000 AS INTEGER) id,l.scheme_id plan_id,NULL series_id,
 'plan' scope,t.day observation_date,NULL effective_date,NULL reference_start,NULL reference_end,'daily_disclosure' frequency,
 CASE t.layout WHEN 1 THEN 'AMFI_LEGACY_TER' ELSE 'AMFI_BER_2026' END definition_version,t.total total_ter_scaled,
 rtrim(rtrim(printf('%d.%08d',t.total/100000000,t.total%100000000),'0'),'.') total_raw,t.source_id,t.source_row
 FROM amfi.ter_link l JOIN amfi.ter t ON t.ter_scheme_id=l.ter_scheme_id AND t.plan='DIRECT'
 WHERE l.scheme_id IS NOT NULL AND t.total IS NOT NULL
 AND NOT EXISTS(SELECT 1 FROM amfi.ter_skip k WHERE k.ter_scheme_id=t.ter_scheme_id AND k.plan='DIRECT' AND k.day=t.day);
CREATE TEMP VIEW identifiers AS SELECT amfi_code series_id,'ISIN' kind,isin value,'growth_or_payout' role FROM amfi.series WHERE isin<>''
 UNION ALL SELECT amfi_code,'ISIN',isin_reinvestment,'reinvestment' FROM amfi.series WHERE isin_reinvestment<>'';
CREATE TEMP VIEW v_latest_nav AS SELECT s.scheme_id fund_id,s.amfi_code series_id,n.valuation_date,n.nav_scaled,n.raw_value
 FROM amfi.series s JOIN nav_observations n ON n.series_id=s.amfi_code AND n.valuation_date=s.last_nav;
CREATE TEMP VIEW v_fund_classifications AS SELECT fc.fund_id,f.name fund_name,c.name category,sc.name subcategory,c.origin,fc.observed_date,
 fc.effective_from,fc.effective_to,fc.source_id FROM main.fund_classifications fc JOIN funds f ON f.id=fc.fund_id
 JOIN main.subcategories sc ON sc.id=fc.subcategory_id JOIN main.categories c ON c.id=sc.category_id
 WHERE c.origin='custom' OR fc.observed_date=(SELECT max(x.observed_date) FROM main.fund_classifications x
  JOIN main.subcategories s2 ON s2.id=x.subcategory_id JOIN main.categories c2 ON c2.id=s2.category_id WHERE x.fund_id=fc.fund_id AND c2.origin=c.origin);
CREATE TEMP VIEW v_peer_set_members AS SELECT ps.id peer_set_id,ps.name peer_set,sc.name subcategory,c.name category,m.fund_id,f.name fund_name,m.valid_from,m.valid_to
 FROM main.peer_set_memberships m JOIN main.peer_sets ps ON ps.id=m.peer_set_id JOIN main.subcategories sc ON sc.id=ps.subcategory_id
 JOIN main.categories c ON c.id=sc.category_id JOIN funds f ON f.id=m.fund_id;
-- The data-quality queue: what AMFI published that could not be used or needs care. Most useful kinds have the highest ids.
CREATE TEMP VIEW data_issues AS
 SELECT 9000000000+l.ter_scheme_id id,'ter_not_linked' kind,t.name entity,'TER from '||t.first_day||' to '||t.last_day||' ('||t.days||' days) is stored but not joined to a fund: '||l.method detail,
  NULL source_id,NULL source_row,'open' status FROM amfi.ter_link l JOIN amfi.ter_scheme t ON t.id=l.ter_scheme_id WHERE l.scheme_id IS NULL
 UNION ALL SELECT 8000000000+k.ter_scheme_id,'ter_and_nav_gap_differ',t.name,'Direct minus Regular return in NAVs is '||round(k.nav_gap,2)||' a year; the TER gap is '||round(k.ter_gap,2)||' over '||k.days||' days ('||t.first_day||' to '||t.last_day||')',
  NULL,NULL,'open' FROM amfi.ter_check k JOIN amfi.ter_scheme t ON t.id=k.ter_scheme_id WHERE k.verdict='differs'
 UNION ALL SELECT 7000000000+r.source_id*1000000+r.source_row,'nav_revised_by_amfi',coalesce((SELECT s.name FROM amfi.series s WHERE s.amfi_code=r.amfi_code)||' ('||r.amfi_code||')',CAST(r.amfi_code AS TEXT)),r.day||': earlier value '||(r.value/100000000.0)||' was later replaced',r.source_id,r.source_row,'open' FROM amfi.nav_revision r
 UNION ALL SELECT 6000000000+c.source_id*1000000+c.source_row,'ter_published_twice',t.name,c.day||' '||c.plan||': another value, '||(c.total/100000000.0)||', was also published',c.source_id,c.source_row,'open' FROM amfi.ter_conflict c JOIN amfi.ter_scheme t ON t.id=c.ter_scheme_id
 UNION ALL SELECT 5000000000+j.source_id*1000000+j.source_row,'ter_row_unusable',j.reason,j.raw,j.source_id,j.source_row,'open' FROM amfi.ter_reject j
 UNION ALL SELECT j.source_id*1000000+j.source_row,'nav_row_unusable',j.reason,j.raw,j.source_id,j.source_row,'open' FROM amfi.nav_reject j;
CREATE TEMP TRIGGER representative_set INSTEAD OF UPDATE OF representative ON nav_series BEGIN
 DELETE FROM main.growth_choice WHERE fund_id=NEW.plan_id AND (NEW.representative=0 OR amfi_code<>NEW.id);
 INSERT OR IGNORE INTO main.growth_choice(amfi_code,fund_id) SELECT NEW.id,NEW.plan_id WHERE NEW.representative=1;
END;
CREATE TEMP TRIGGER issue_status INSTEAD OF UPDATE OF status ON data_issues BEGIN SELECT 1; END;
CREATE TEMP TRIGGER membership_code AFTER INSERT ON main.peer_set_memberships WHEN NEW.amfi_code IS NULL BEGIN
 UPDATE peer_set_memberships SET amfi_code=(SELECT id FROM nav_series WHERE plan_id=NEW.fund_id ORDER BY representative DESC,id LIMIT 1) WHERE id=NEW.id;
END;
CREATE TEMP TRIGGER classification_code AFTER INSERT ON main.fund_classifications WHEN NEW.amfi_code IS NULL BEGIN
 UPDATE fund_classifications SET amfi_code=(SELECT id FROM nav_series WHERE plan_id=NEW.fund_id ORDER BY representative DESC,id LIMIT 1) WHERE id=NEW.id;
END;
