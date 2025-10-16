import sqlite3

DB_PATH = "violations.db"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS violations (
            user_id INTEGER PRIMARY KEY UNIQUE,
            count INTEGER DEFAULT 0,
            last_violation DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()

def add_violation_db(user_id: int):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT count FROM violations WHERE user_id = ?", (user_id,))
    row = c.fetchone()
    if row:
        c.execute("UPDATE violations SET count = count + 1, last_violation = CURRENT_TIMESTAMP WHERE user_id = ?", (user_id,))
    else:
        c.execute("INSERT INTO violations (user_id, count, last_violation) VALUES (?, 1, CURRENT_TIMESTAMP)", (user_id,))
    conn.commit()
    conn.close()

def get_violations_db(user_id: int):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT count, last_violation FROM violations WHERE user_id = ?", (user_id,))
    row = c.fetchone()
    conn.close()
    if row:
        return row[0], row[1] 
    else:
        return 0, None

def clear_violations_db(user_id: int):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM violations WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()

def create_group_table(group_id: int):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    table_name = f"violations_{group_id}"
    c.execute(f"""
        CREATE TABLE IF NOT EXISTS {table_name} (
            user_id INTEGER PRIMARY KEY UNIQUE,
            count INTEGER DEFAULT 0,
            last_violation DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()