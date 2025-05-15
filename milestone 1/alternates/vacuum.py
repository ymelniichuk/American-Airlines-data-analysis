import sqlite3
conn = sqlite3.connect("fulldatasql.db")
cursor = conn.cursor()

# Run the VACUUM command                              
cursor.execute("VACUUM")
conn.commit()
conn.close()

print("Database has been vacuumed successfully.")