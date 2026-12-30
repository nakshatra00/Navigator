"""Download AMFI's whole NAV and TER history and build data/amfi.sqlite. Needs only Python 3.11 or newer and internet.

Run it from Command Prompt, in the NAVigator folder: python backend/download_database.py
If it stops, run it again: it continues from where it was.
"""
import sys
from pathlib import Path

if __name__ == '__main__':
    if sys.version_info < (3, 11): sys.exit('Python 3.11 or newer is needed. This is ' + sys.version.split()[0])
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from navdb.cli import main
    main(['amfi-build', '--download'])
    print('The database is ready.')
