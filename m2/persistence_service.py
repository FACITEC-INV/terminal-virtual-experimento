import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from uuid import uuid4

KEYS = ('ph', 'con', 'od', 'tur', 'tsd', 'tem')


class Persistence:
    def __init__(self, path):
        self.path = path
        with self.connect() as db:
            db.executescript('''
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS measurements (
                    id TEXT PRIMARY KEY, run_id TEXT, device TEXT, timestamp TEXT,
                    ph REAL, con REAL, od REAL, tur REAL, tsd REAL, tem REAL,
                    batch TEXT, sent INTEGER DEFAULT 0, confirmed_at TEXT);
                CREATE TABLE IF NOT EXISTS batches (
                    id TEXT PRIMARY KEY, payload TEXT NOT NULL, attempts INTEGER DEFAULT 0,
                    sent INTEGER DEFAULT 0, rejection TEXT);
            ''')
            if 'rejection' not in {row['name'] for row in db.execute('PRAGMA table_info(batches)')}:
                db.execute('ALTER TABLE batches ADD COLUMN rejection TEXT')

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def insert(self, run, device, timestamp, values):
        identifier = str(uuid4())
        with self.connect() as db:
            db.execute('INSERT INTO measurements (id,run_id,device,timestamp,ph,con,od,tur,tsd,tem) VALUES (?,?,?,?,?,?,?,?,?,?)',
                       (identifier, run, device, timestamp, *(values[k] for k in KEYS)))
        return identifier

    def batch(self, device, limit):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            existing = db.execute('SELECT * FROM batches WHERE sent=0 AND rejection IS NULL ORDER BY rowid LIMIT 1').fetchone()
            if existing:
                return dict(existing), False
            rows = db.execute('SELECT * FROM measurements WHERE sent=0 AND batch IS NULL AND device=? ORDER BY timestamp,id LIMIT ?', (device, limit)).fetchall()
            if not rows:
                return None, False
            identifier = str(uuid4())
            payload = {'dispositivoId': device, 'loteId': identifier,
                       'lecturas': [{'fecha': server_timestamp(r['timestamp']), **{k: r[k] for k in KEYS}} for r in rows]}
            encoded = json.dumps(payload, ensure_ascii=False, separators=(',', ':'))
            db.execute('INSERT INTO batches(id,payload) VALUES (?,?)', (identifier, encoded))
            db.executemany('UPDATE measurements SET batch=? WHERE id=?', [(identifier, r['id']) for r in rows])
            return {'id': identifier, 'payload': encoded, 'attempts': 0}, True

    def attempt(self, identifier):
        with self.connect() as db:
            db.execute('UPDATE batches SET attempts=attempts+1 WHERE id=?', (identifier,))
            return db.execute('SELECT attempts FROM batches WHERE id=?', (identifier,)).fetchone()[0]

    def confirm(self, identifier, timestamp):
        with self.connect() as db:
            db.execute('UPDATE measurements SET sent=1,confirmed_at=? WHERE batch=?', (timestamp, identifier))
            db.execute('UPDATE batches SET sent=1 WHERE id=?', (identifier,))

    def reject_date_format(self, identifier):
        """Archive an explicitly unparseable batch, retaining its immutable payload."""
        with self.connect() as db:
            db.execute('UPDATE batches SET rejection=? WHERE id=? AND sent=0', ('LocalDateTime_parse_rejected', identifier))
            db.execute('UPDATE measurements SET batch=NULL WHERE batch=? AND sent=0', (identifier,))

    def rows(self, run=None):
        with self.connect() as db:
            return [dict(r) for r in db.execute('SELECT * FROM measurements' + (' WHERE run_id=?' if run else ''), (run,) if run else ())]


def server_timestamp(value):
    """M3 uses LocalDateTime, as does the original physical terminal."""
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is not None:
        stamp = stamp.astimezone().replace(tzinfo=None)
    return stamp.isoformat()
