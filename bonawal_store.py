"""SQLite report storage; configure BONAWAL_DB on a persistent mounted volume."""
import sqlite3, json, os, time
def connect():
    db=sqlite3.connect(os.environ.get("BONAWAL_DB","/tmp/bonawal.sqlite3"),timeout=10)
    db.execute("CREATE TABLE IF NOT EXISTS reports (id INTEGER PRIMARY KEY, created REAL NOT NULL, payload TEXT NOT NULL)")
    return db
def save_report(report):
    with connect() as db:
        db.execute("INSERT INTO reports(created,payload) VALUES (?,?)",(time.time(),json.dumps(report,ensure_ascii=False)))
def latest_report():
    with connect() as db:
        row=db.execute("SELECT payload FROM reports ORDER BY id DESC LIMIT 1").fetchone()
    return json.loads(row[0]) if row else None

