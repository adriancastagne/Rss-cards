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
        cols = {r[1] for r in self.db.execute("PRAGMA table_info(cards)")}
        if "status" not in cols:  # staged -> published | rejected
            self.db.execute("ALTER TABLE cards ADD COLUMN status TEXT NOT NULL DEFAULT 'published'")
            self.db.commit()

    def has(self, qid):
        return self.db.execute("SELECT 1 FROM cards WHERE qid=?", (qid,)).fetchone() is not None

    def published_qids(self):
        return {r[0] for r in self.db.execute("SELECT qid FROM cards")}

    def recent(self, n):
        rows = self.db.execute("SELECT card_json FROM cards WHERE status != 'rejected' "
                               "ORDER BY published_at DESC, rowid DESC LIMIT ?", (n,))
        return [json.loads(r[0]) for r in rows][::-1]

    def since(self, days, now=None):
        now = now or datetime.now(timezone.utc)
        cutoff = (now - timedelta(days=days)).isoformat()
        rows = self.db.execute("SELECT card_json FROM cards WHERE status != 'rejected' AND published_at >= ?", (cutoff,))
        return [json.loads(r[0]) for r in rows]

    def add(self, card, status="published"):
        self.db.execute(
            "INSERT INTO cards (qid,published_at,domain,century,region,creator_qid,sitelinks,pageviews,"
            "residual,title,card_json,status) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (card["qid"], card["published_at"], card["domain"], card["century"], card["region"],
             card.get("creator_qid"), card["sitelinks"], card["pageviews"], card["residual"],
             card["title"], json.dumps(card, ensure_ascii=False), status))
        self.db.commit()

    def cards_with_status(self, status):
        rows = self.db.execute("SELECT card_json FROM cards WHERE status=? "
                               "ORDER BY published_at DESC, rowid DESC", (status,))
        return [json.loads(r[0]) for r in rows]

    def all_cards(self):
        """Published cards only: this is what the feed shows."""
        return self.cards_with_status("published")

    def staged_cards(self):
        return self.cards_with_status("staged")[::-1]

    def set_status(self, qid, status, published_at=None):
        row = self.db.execute("SELECT card_json FROM cards WHERE qid=?", (qid,)).fetchone()
        if not row:
            return False
        card = json.loads(row[0])
        if published_at:
            card["published_at"] = published_at
        self.db.execute("UPDATE cards SET status=?, published_at=?, card_json=? WHERE qid=?",
                        (status, card["published_at"], json.dumps(card, ensure_ascii=False), qid))
        self.db.commit()
        return True
