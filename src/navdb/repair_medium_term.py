"""Reconcile two verified Direct-plan identities in the existing AMFI archive."""
from contextlib import closing
from .core import DEFAULT_ROOT, audit, connect
from .manual_update import update_lock


def repair(conn):
    def verified(code, isin, option):
        row = conn.execute("""SELECT s.id, s.plan_id, p.fund_id, f.amc_id, f.name,
                    f.identity_key, s.representative, s.source_name
            FROM nav_series s JOIN plans p ON p.id=s.plan_id JOIN funds f ON f.id=p.fund_id
            JOIN identifiers i ON i.series_id=s.id
            WHERE s.amfi_code=? AND i.kind='ISIN' AND i.role='growth_or_payout' AND i.value=?
            AND s.option_type=? AND p.plan_type='DIRECT'""", (code, isin, option)).fetchone()
        if not row:
            raise ValueError(f'Cannot confirm AMFI series {code} with ISIN {isin}.')
        return row

    # The archived 17-Sep-2021 report names the payout option and base Growth
    # series separately. Keep both series and their observations intact.
    kotak = verified('128006', 'INF174K01VQ5', 'GROWTH')
    payout = verified('128008', 'INF174K01VR3', 'IDCW')
    nippon = verified('130050', 'INF204KA1QF1', 'GROWTH')
    if kotak['name'] != 'Kotak Medium Term Fund' or not kotak['representative']:
        raise ValueError('Unexpected Kotak parent or Growth selection.')
    if not nippon['name'].startswith('Nippon India Medium Term Fund') or 'segregated' in nippon['source_name'].lower():
        raise ValueError('Unexpected Nippon Growth series.')
    if payout['plan_id'] != kotak['plan_id']:
        old = payout['fund_id']
        if (payout['identity_key'] != 'provisional_amfi:128008' or
                payout['amc_id'] != kotak['amc_id'] or payout['name'] != kotak['name']):
            raise ValueError('Unexpected Kotak provisional identity.')
        classifications = [dict(r) for r in conn.execute('SELECT * FROM fund_classifications WHERE fund_id=?', (old,))]
        for item in classifications:
            if not conn.execute("""SELECT 1 FROM fund_classifications WHERE fund_id=? AND subcategory_id=?
                    AND observed_date=? AND effective_from IS ? AND effective_to IS ?""",
                    (kotak['fund_id'], item['subcategory_id'], item['observed_date'],
                     item['effective_from'], item['effective_to'])).fetchone():
                raise ValueError('Provisional fund has a distinct classification.')
        audit(conn, 'consolidate_provisional_fund', {
            'fund': dict(conn.execute('SELECT * FROM funds WHERE id=?', (old,)).fetchone()),
            'prior_plan_id': payout['plan_id'], 'target_plan_id': kotak['plan_id'],
            'series_id': payout['id'], 'classifications': classifications})
        conn.execute('UPDATE nav_series SET plan_id=? WHERE id=?', (kotak['plan_id'], payout['id']))
        # Foreign keys protect any other series, memberships, expenses or saved comparisons.
        conn.execute('DELETE FROM fund_classifications WHERE fund_id=?', (old,))
        conn.execute('DELETE FROM plans WHERE id=?', (payout['plan_id'],))
        conn.execute('DELETE FROM funds WHERE id=?', (old,))
        conn.execute("UPDATE data_issues SET status='resolved' WHERE entity=? AND kind='provisional_fund_identity'", (str(old),))
    if not nippon['representative']:
        if conn.execute('SELECT 1 FROM nav_series WHERE plan_id=? AND representative=1', (nippon['plan_id'],)).fetchone():
            raise ValueError('A different Nippon series was manually selected.')
        conn.execute('UPDATE nav_series SET representative=1 WHERE id=?', (nippon['id'],))
        conn.execute("UPDATE data_issues SET status='resolved' WHERE entity=? AND kind='multiple_growth_variants'",
                     (str(nippon['fund_id']),))
        audit(conn, 'representative', {'series_id': nippon['id'], 'reason': 'Direct Growth 130050, excluding segregated portfolios'})


if __name__ == '__main__':
    if not (DEFAULT_ROOT / 'data/nav.sqlite').is_file():
        raise SystemExit('Missing database.')
    with update_lock(DEFAULT_ROOT, 'medium-term-repair'), closing(connect()) as conn, conn:
        conn.execute('BEGIN IMMEDIATE')
        repair(conn)
