"""Consistent online backup of the SQLite database (safe while the app is running).

Usage:  python scripts/backup_db.py [--keep 30]
Keeps the newest N backups (default 30) in ./backups
"""
import argparse
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sqlalchemy.engine import make_url  # noqa: E402

from app.config import Config  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--keep", type=int, default=30)
    args = parser.parse_args()

    url = make_url(Config.SQLALCHEMY_DATABASE_URI)
    if not url.drivername.startswith("sqlite"):
        print("This script backs up SQLite only. For PostgreSQL/MySQL use pg_dump / mysqldump.")
        return 2
    source = Path(url.database)
    if not source.exists():
        print(f"Database file not found: {source}")
        return 1

    target_dir = ROOT / "backups"
    target_dir.mkdir(exist_ok=True)
    target = target_dir / f"blood_bank_{datetime.now():%Y%m%d_%H%M%S}.db"
    src, dst = sqlite3.connect(source), sqlite3.connect(target)
    with dst:
        src.backup(dst)   # SQLite online-backup API: consistent even during writes
    src.close()
    dst.close()
    print(f"Backup written: {target}")

    for old in sorted(target_dir.glob("blood_bank_*.db"))[:-args.keep]:
        old.unlink()
    return 0


if __name__ == "__main__":
    sys.exit(main())
