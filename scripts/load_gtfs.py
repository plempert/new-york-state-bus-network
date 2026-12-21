"""Load a GTFS feed (a .zip of CSV files) into a fresh SQLite database.

Usage:
    python3 scripts/load_gtfs.py data/raw/trailways/trailways_gtfs.zip data/trailways.sqlite

What it does:
1. Deletes the database file if it exists, so every run starts clean.
2. Creates the tables defined in scripts/schema.sql.
3. For each table, reads the CSV file of the same name from inside the zip
   (without extracting it) and inserts its rows.
4. Prints how many rows went into each table.

Only the Python standard library is used: zipfile, csv and sqlite3.
"""

import csv
import io
import sqlite3
import sys
import zipfile
from pathlib import Path

SCHEMA_FILE = Path(__file__).parent / "schema.sql"

# Tables to load, in this order. Order matters because of the foreign keys
# in schema.sql: a route must exist before a trip that refers to it, and so on.
TABLES = [
    "agency",
    "feed_info",
    "routes",
    "stops",
    "calendar",
    "calendar_dates",
    "trips",
    "stop_times",
    "shapes",       # road paths for the maps; by far the biggest file
]


def table_columns(db, table):
    """Return the column names of a table, as defined in schema.sql."""
    # PRAGMA table_info gives one row per column; the name is in position 1.
    return [row[1] for row in db.execute(f"PRAGMA table_info({table})")]


def load_table(db, feed, table):
    """Copy one GTFS file (e.g. routes.txt) into the table of the same name.

    Returns the number of rows inserted.
    """
    filename = f"{table}.txt"
    if filename not in feed.namelist():
        print(f"  {filename}: not in feed, skipped")
        return 0

    with feed.open(filename) as raw:
        # 'utf-8-sig' also strips the invisible byte-order mark that some
        # feeds put at the start of each file.
        reader = csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig"))

        # Only use columns that are both in the CSV and in our table.
        # Extra CSV columns are ignored; missing ones are left NULL.
        csv_columns = [name.strip() for name in reader.fieldnames]
        columns = [c for c in table_columns(db, table) if c in csv_columns]

        ignored = [c for c in csv_columns if c not in columns]
        if ignored:
            print(f"  {filename}: ignoring columns not in schema: {ignored}")

        placeholders = ", ".join("?" for _ in columns)
        sql = f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders})"

        count = 0
        for row in reader:
            # Strip spaces around keys and values; empty strings become NULL.
            row = {k.strip(): v.strip() for k, v in row.items()}
            values = [row[c] or None for c in columns]
            db.execute(sql, values)
            count += 1

    return count


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(1)

    feed_path = Path(sys.argv[1])
    db_path = Path(sys.argv[2])

    if db_path.exists():
        db_path.unlink()

    db = sqlite3.connect(db_path)
    # SQLite only checks foreign keys when asked to. Turning it on means a
    # trip pointing at a route that doesn't exist will stop the load with an
    # error, instead of silently giving us broken data.
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SCHEMA_FILE.read_text())

    print(f"Loading {feed_path} into {db_path}")
    with zipfile.ZipFile(feed_path) as feed:
        for table in TABLES:
            count = load_table(db, feed, table)
            print(f"  {table}: {count} rows")

    # Everything above happened in one transaction; commit saves it all.
    db.commit()
    db.close()
    print("Done.")


if __name__ == "__main__":
    main()
