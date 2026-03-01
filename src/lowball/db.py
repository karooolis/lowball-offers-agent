"""SQLite database at ~/.lowball/lowball.db with WAL mode."""

from __future__ import annotations

import sqlite3
from pathlib import Path

DB_PATH = Path.home() / ".lowball" / "lowball.db"


def _ensure_dir() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)


def get_conn() -> sqlite3.Connection:
    _ensure_dir()
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db() -> None:
    conn = get_conn()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS searches (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            url TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS listings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            search_id INTEGER REFERENCES searches(id),
            platform TEXT NOT NULL DEFAULT 'autoplius',
            external_id TEXT NOT NULL,
            url TEXT,
            title TEXT,
            make TEXT,
            model TEXT,
            year INTEGER,
            mileage INTEGER,
            price INTEGER,
            currency TEXT DEFAULT 'EUR',
            seller_phone TEXT,
            seller_name TEXT,
            status TEXT NOT NULL DEFAULT 'pending',
            scraped_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(platform, external_id)
        );

        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            listing_id INTEGER NOT NULL REFERENCES listings(id),
            phone TEXT NOT NULL,
            body TEXT NOT NULL,
            offer_amount INTEGER,
            sent_at TEXT NOT NULL DEFAULT (datetime('now')),
            status TEXT NOT NULL DEFAULT 'sent'
        );
    """)
    conn.commit()
    conn.close()


# --- Search queries ---

def add_search(url: str) -> int:
    conn = get_conn()
    cur = conn.execute("INSERT INTO searches (url) VALUES (?)", (url,))
    conn.commit()
    row_id = cur.lastrowid
    conn.close()
    return row_id  # type: ignore[return-value]


def list_searches() -> list[sqlite3.Row]:
    conn = get_conn()
    rows = conn.execute("SELECT * FROM searches ORDER BY id").fetchall()
    conn.close()
    return rows


def remove_search(search_id: int) -> bool:
    conn = get_conn()
    cur = conn.execute("DELETE FROM searches WHERE id = ?", (search_id,))
    conn.commit()
    deleted = cur.rowcount > 0
    conn.close()
    return deleted


# --- Listing queries ---

def upsert_listing(data: dict) -> tuple[int, bool]:
    """Insert or ignore a listing. Returns (id, was_inserted)."""
    conn = get_conn()
    cur = conn.execute(
        """INSERT INTO listings
           (search_id, platform, external_id, url, title, make, model, year, mileage, price, currency, seller_phone, seller_name)
           VALUES (:search_id, :platform, :external_id, :url, :title, :make, :model, :year, :mileage, :price, :currency, :seller_phone, :seller_name)
           ON CONFLICT(platform, external_id) DO NOTHING""",
        data,
    )
    conn.commit()
    was_inserted = cur.rowcount > 0
    if was_inserted:
        row_id = cur.lastrowid
    else:
        row = conn.execute(
            "SELECT id FROM listings WHERE platform = :platform AND external_id = :external_id", data
        ).fetchone()
        row_id = row["id"]
    conn.close()
    return row_id, was_inserted  # type: ignore[return-value]


def get_listings(status: str | None = None) -> list[sqlite3.Row]:
    conn = get_conn()
    if status:
        rows = conn.execute("SELECT * FROM listings WHERE status = ? ORDER BY id", (status,)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM listings ORDER BY id").fetchall()
    conn.close()
    return rows


def update_listing_status(listing_id: int, status: str) -> None:
    conn = get_conn()
    conn.execute("UPDATE listings SET status = ? WHERE id = ?", (status, listing_id))
    conn.commit()
    conn.close()


# --- Message queries ---

def record_message(listing_id: int, phone: str, body: str, offer_amount: int) -> int:
    conn = get_conn()
    cur = conn.execute(
        "INSERT INTO messages (listing_id, phone, body, offer_amount) VALUES (?, ?, ?, ?)",
        (listing_id, phone, body, offer_amount),
    )
    conn.commit()
    row_id = cur.lastrowid
    conn.close()
    return row_id  # type: ignore[return-value]


def get_messages() -> list[sqlite3.Row]:
    conn = get_conn()
    rows = conn.execute(
        """SELECT m.*, l.title, l.make, l.model, l.year, l.price
           FROM messages m JOIN listings l ON m.listing_id = l.id
           ORDER BY m.sent_at DESC"""
    ).fetchall()
    conn.close()
    return rows


def get_messaged_phones() -> set[str]:
    conn = get_conn()
    rows = conn.execute("SELECT DISTINCT phone FROM messages").fetchall()
    conn.close()
    return {r["phone"] for r in rows}


def count_messages_today() -> int:
    conn = get_conn()
    row = conn.execute(
        "SELECT COUNT(*) as cnt FROM messages WHERE date(sent_at) = date('now')"
    ).fetchone()
    conn.close()
    return row["cnt"]  # type: ignore[index]
