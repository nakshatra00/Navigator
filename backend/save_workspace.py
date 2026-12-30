"""Copy this PC's peer sets, snapshots and anchor dates to backend/saved-work/workspace.sqlite, so that they can be put on GitHub.

Run it from Command Prompt, in the NAVigator folder: python backend/save_workspace.py
"""
import sys
from pathlib import Path

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from navdb.core import DEFAULT_ROOT
    from navdb.workspace import save_shared
    print('Saved', save_shared(DEFAULT_ROOT))
