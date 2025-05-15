################
# This script takes the first 10,000 rows and copies then into sample.db
# from fulldatasql.db.
################

import sqlite3
import os


source_db = "../JBG030-GROUP32/fulldatasql.db"
dest_db = "../JBG030-GROUP32/sample.db"

# Delete destination if it exists
if os.path.exists(dest_db):
    os.remove(dest_db)

# Connect to both
src_conn = sqlite3.connect(source_db)
src_cursor = src_conn.cursor()

dst_conn = sqlite3.connect(dest_db)
dst_cursor = dst_conn.cursor()

# Get list of tables
src_cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
tables = [row[0] for row in src_cursor.fetchall()]

for table in tables:
    print(f"Copying table: {table}")

    # Get table schema
    src_cursor.execute(f"SELECT sql FROM sqlite_master WHERE type='table' AND name='{table}';")
    create_stmt = src_cursor.fetchone()[0]
    dst_cursor.execute(create_stmt)

    # Copy rows
    src_cursor.execute(f"SELECT * FROM {table} LIMIT 10000;")
    rows = src_cursor.fetchall()

    if rows:
        # Build insert statement
        placeholders = ", ".join(["?"] * len(rows[0]))
        insert_stmt = f"INSERT INTO {table} VALUES ({placeholders})"
        dst_cursor.executemany(insert_stmt, rows)
        print(f"  Inserted {len(rows)} rows.")

# Commit and close
dst_conn.commit()
src_conn.close()
dst_conn.close()

print("\n✅ Copy completed!")
