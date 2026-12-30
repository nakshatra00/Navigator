"""The backend. Start it from the NAVigator folder: python -m uvicorn backend.main:app --port 9000

From this folder instead: python -m uvicorn main:app --port 9000
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from navdb.api import create_app
from navdb.core import DEFAULT_ROOT

if not any((DEFAULT_ROOT / 'data' / name).exists() for name in ('amfi.sqlite', 'nav.sqlite')):
    sys.exit(f'There is no data in {DEFAULT_ROOT / "data"} yet. Copy amfi.sqlite there from another PC, or run download_database.py in the backend folder.')

app = create_app(DEFAULT_ROOT)
