"""Create an isolated copy of the real dataset for manual browser acceptance checks."""
import shutil
import sqlite3
from pathlib import Path

root = Path(__file__).resolve().parents[1]
target = root / 'reports/ui-test-data'
(target / 'data').mkdir(parents=True, exist_ok=True)
original = sqlite3.connect(root / 'data/nav.sqlite')
copy = sqlite3.connect(target / 'data/nav.sqlite')
try:
    original.backup(copy)
finally:
    copy.close()
    original.close()
shutil.copytree(root / 'frontend/dist', target / 'frontend/dist', dirs_exist_ok=True)
print(f'UI test database: {target}')
