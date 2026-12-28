"""The backend. Start it from this folder: python -m uvicorn main:app --port 9000"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'src'))
if not any((ROOT / 'data' / name).exists() for name in ('amfi.sqlite', 'nav.sqlite')):
    sys.exit('There is no data in this folder yet. Copy data\\amfi.sqlite from another PC, or run: python download_database.py')

from navdb.api import create_app

app = create_app(ROOT)
