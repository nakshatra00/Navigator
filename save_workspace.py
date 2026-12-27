"""Copy this PC's peer sets, snapshots and anchor dates to saved-work/workspace.sqlite, so that they can be put on GitHub.

Run it from Command Prompt: python save_workspace.py
"""
import sys
from pathlib import Path

if __name__ == '__main__':
    root = Path(__file__).resolve().parent
    sys.path.insert(0, str(root / 'src'))
    from navdb.workspace import save_shared
    print('Saved', save_shared(root))
