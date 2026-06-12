import sqlite3

conn = sqlite3.connect('database.db')
c = conn.cursor()

# Add missing columns
try:
    c.execute("ALTER TABLE orders ADD COLUMN payment_method TEXT")
    print("payment_method added")
except:
    print("payment_method already exists")

try:
    c.execute("ALTER TABLE orders ADD COLUMN screenshot TEXT")
    print("screenshot added")
except:
    print("screenshot already exists")

try:
    c.execute("ALTER TABLE orders ADD COLUMN status TEXT DEFAULT 'pending'")
    print("status added")
except:
    print("status already exists")

try:
    c.execute("ALTER TABLE orders ADD COLUMN estimated_time TEXT")
    print("estimated_time added")
except:
    print("estimated_time already exists")

conn.commit()
conn.close()

print("Done ✅")