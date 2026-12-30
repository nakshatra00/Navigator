"""Create an isolated copy of the real dataset for manual browser acceptance checks. From the backend folder: python -m tests.prepare_ui_fixture"""
import sqlite3
from pathlib import Path

from navdb.core import DEFAULT_ROOT as root

target = root / 'reports/ui-test-data'
(target / 'data').mkdir(parents=True, exist_ok=True)
original = sqlite3.connect(root / 'data/nav.sqlite')
copy = sqlite3.connect(target / 'data/nav.sqlite')
try:
    original.backup(copy)
finally:
    copy.close()
    original.close()
print(f'UI test database: {target}')
