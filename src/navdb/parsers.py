"""Read official text and XLSX reports without third-party dependencies."""
from __future__ import annotations

import csv
import gzip
import re
import unicodedata
import zipfile
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from xml.etree import ElementTree as ET

SCALE = 100_000_000


def scaled(value: str | None, *, positive: bool = False) -> int | None:
    if value is None or str(value).strip().lower() in {'', '-', '--', 'n.a.', 'na', 'n/a', 'null'}:
        return None
    try:
        number = Decimal(str(value).strip())
        exact = number * SCALE
        if not number.is_finite() or exact != exact.to_integral_value():
            raise ValueError('unsupported numeric precision')
        result = int(exact)
        if abs(result) > 9_223_372_036_854_775_807 or result < 0 or (positive and result == 0):
            raise ValueError('numeric value out of range')
        return result
    except InvalidOperation as exc:
        raise ValueError(f'invalid decimal: {value}') from exc


def normalize(value: str) -> str:
    value = unicodedata.normalize('NFKC', value).casefold().replace('&', ' and ')
    return re.sub(r'[^a-z0-9]+', '', value)


def plan_kind(plan: str, name: str, option: str = '') -> str:
    explicit = plan.strip().casefold()
    in_name_direct = bool(re.search(r'\bdirect\b', name, re.I))
    in_name_regular = bool(re.search(r'\bregular\b', name, re.I))
    in_option_direct = bool(re.search(r'\bdirect\b', option, re.I))
    in_option_regular = bool(re.search(r'\bregular\b', option, re.I))
    if 'direct' in explicit and 'regular' in explicit:
        return 'AMBIGUOUS'
    if 'direct' in explicit:
        return 'AMBIGUOUS' if in_name_regular or in_option_regular else 'DIRECT'
    if 'regular' in explicit:
        return 'AMBIGUOUS' if in_name_direct or in_option_direct else 'REGULAR'
    if in_name_direct and not in_name_regular:
        return 'DIRECT'
    if in_name_regular and not in_name_direct:
        return 'REGULAR'
    return 'AMBIGUOUS'


def option_kind(value: str) -> str:
    if re.search(r'idcw|dividend|income distribution', value, re.I):
        return 'IDCW'
    if re.search(r'growth', value, re.I):
        return 'GROWTH'
    return 'OTHER'


def parent_name(value: str) -> str:
    # Only remove a plan/option suffix. Never fuzzy-match different fund names.
    value = re.split(r'\s*[-–(]?\s*\bdirect\b', value, maxsplit=1, flags=re.I)[0]
    value = re.sub(r'\s*[-–]\s*(?:growth|idcw|dividend).*$', '', value, flags=re.I)
    return value.strip(' -–()')


def nav_rows(path: Path, *, only_code=None):
    category = amc = header = None
    opener = gzip.open if str(path).endswith('.gz') else open
    with opener(path, 'rt', encoding='utf-8-sig', errors='strict', newline='') as stream:
        for line_no, line in enumerate(stream, 1):
            line = line.strip()
            if not line:
                continue
            if only_code and line[0].isdigit() and not line.startswith(only_code + ';'):
                continue
            if line.lower().startswith('scheme code;'):
                header = [re.sub(r'[^a-z]', '', x.lower()) for x in line.split(';')]
                continue
            if re.match(r'^(Open Ended|Close Ended|Closed Ended|Interval Fund)', line, re.I):
                # AMFI sometimes starts a new category inside the same AMC block
                # without repeating its name (e.g. UTI interval in current NAVAll).
                category = line
                continue
            if ';' not in line:
                amc = line
                continue
            cells = next(csv.reader([line], delimiter=';'))
            if not cells[0].strip().isdigit():
                continue
            if not header or len(cells) != len(header):
                yield {'row': line_no, 'error': 'unexpected NAV header/column count', 'raw': line}
                continue
            fields = dict(zip(header, (s.strip() for s in cells)))
            try:
                day = datetime.strptime(fields['date'], '%d-%b-%Y').date().isoformat()
            except (ValueError, KeyError):
                yield {'row': line_no, 'error': 'invalid NAV date', 'raw': line}
                continue
            record = {
                'row': line_no, 'amc': amc, 'category': category,
                'code': fields['schemecode'], 'name': fields.get('schemename', fields.get('navname', '')),
                'plan': fields.get('plan', ''), 'option': fields.get('option', ''),
                'isin': fields.get('isindivpayoutisingrowth', ''),
                'reinvest_isin': fields.get('isindivreinvestment', ''),
                'nav': fields.get('netassetvalue', ''), 'date': day,
            }
            # HSBC scheme summary, p.76, and archived AMFI rows identify the
            # Direct Growth option even when AMFI omits both classification fields.
            # https://www.bseindia.com/downloads1/HSBC.pdf#page=76
            if (record['code'] == '151067' and record['isin'] == 'INF917K01IQ4'
                    and amc == 'HSBC Mutual Fund' and not record['plan'] and not record['option']
                    and record['name'] in ('HSBC Short Term Fund', 'HSBC Short Term Fund - Direct Growth',
                                           'HSBC Short Duration Fund - Direct Growth')):
                record.update(plan='Direct Plan', option='Growth', verified_pair=True)
            yield record


def taxonomy(label: str) -> tuple[str, str]:
    inside = label[label.find('(') + 1:label.rfind(')')].strip() if '(' in label else label.strip()
    parts = re.split(r'\s+-\s+', inside, maxsplit=1)
    return (parts[0].strip(), parts[1].strip()) if len(parts) == 2 else ('Other / source classification', inside)


def xlsx_rows(path: Path):
    """Read AMFI's first worksheet, preserving sparse cell positions and raw decimals."""
    ns = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
    with zipfile.ZipFile(path) as archive:
        shared = []
        if 'xl/sharedStrings.xml' in archive.namelist():
            shared = [''.join(x.itertext()) for x in ET.fromstring(archive.read('xl/sharedStrings.xml')).findall(ns + 'si')]
        with archive.open('xl/worksheets/sheet1.xml') as sheet:
            for _, element in ET.iterparse(sheet, events=('end',)):
                if element.tag != ns + 'row':
                    continue
                cells = {}
                for cell in element.findall(ns + 'c'):
                    letters = re.match(r'[A-Z]+', cell.attrib['r'])[0]
                    index = 0
                    for char in letters:
                        index = index * 26 + ord(char) - 64
                    if not 1 <= index <= 16384:
                        raise ValueError('Invalid Excel column.')
                    raw = cell.find(ns + 'v')
                    value = raw.text if raw is not None else ''
                    if cell.get('t') == 's':
                        value = shared[int(value)]
                    elif cell.get('t') == 'inlineStr':
                        value = ''.join(t.text or '' for t in cell.findall('.//' + ns + 't'))
                    cells[index - 1] = value or ''
                if cells:
                    yield int(element.get('r', '0')), [cells.get(i, '') for i in range(max(cells) + 1)]
                element.clear()


def expense_rows(path: Path):
    header = None
    for row_no, cells in xlsx_rows(path):
        if 'NSDL Scheme Code' in cells and ('TER Date' in cells or 'Date' in cells):
            header = cells
            continue
        if not header:
            continue
        date_index = header.index('TER Date') if 'TER Date' in header else header.index('Date')
        if len(cells) <= date_index or not re.fullmatch(r'\d+(?:\.\d+)?', cells[date_index]):
            continue  # Title, blank rows and disclaimer/footer text are not disclosures.
        record = dict(zip(header, cells + [''] * max(0, len(header) - len(cells))))
        day = (date(1899, 12, 30) + timedelta(days=int(Decimal(cells[date_index])))).isoformat()
        yield row_no, day, record
