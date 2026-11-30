"""SQLite ledger of every published card. It is the feed's memory: no subject repeats."""

import json
import sqlite3
from datetime import datetime, timedelta, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS cards (
  qid TEXT PRIMARY KEY,
  published_at TEXT NOT NULL,
  domain TEXT NOT NULL,
  century INTEGER,
  region TEXT NOT NULL,
  creator_qid TEXT,
  sitelinks INTEGER,
  pageviews INTEGER,
  residual REAL,
  title TEXT NOT NULL,
  card_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS cards_by_date ON cards(published_at);
"""


class Ledger:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def has(self, qid):
        return self.db.execute("SELECT 1 FROM cards WHERE qid=?", (qid,)).fetchone() is not None

    def published_qids(self):
        return {r[0] for r in self.db.execute("SELECT qid FROM cards")}

    def recent(self, n):
        rows = self.db.execute("SELECT card_json FROM cards ORDER BY published_at DESC, rowid DESC LIMIT ?", (n,))
        return [json.loads(r[0]) for r in rows][::-1]

    def since(self, days, now=None):
        now = now or datetime.now(timezone.utc)
        cutoff = (now - timedelta(days=days)).isoformat()
        rows = self.db.execute("SELECT card_json FROM cards WHERE published_at >= ?", (cutoff,))
        return [json.loads(r[0]) for r in rows]

    def add(self, card):
        self.db.execute(
            "INSERT INTO cards VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (card["qid"], card["published_at"], card["domain"], card["century"], card["region"],
             card.get("creator_qid"), card["sitelinks"], card["pageviews"], card["residual"],
             card["title"], json.dumps(card, ensure_ascii=False)))
        self.db.commit()

    def all_cards(self):
        rows = self.db.execute("SELECT card_json FROM cards ORDER BY published_at DESC, rowid DESC")
        return [json.loads(r[0]) for r in rows]
