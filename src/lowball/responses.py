"""Read seller replies from macOS Messages chat.db."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from lowball import db

CHAT_DB = Path.home() / "Library" / "Messages" / "chat.db"

FDA_ERROR = (
    "Cannot read Messages database. Grant Full Disk Access to your terminal:\n"
    "  System Settings → Privacy & Security → Full Disk Access → add Terminal/iTerm/etc.\n"
    "Then restart your terminal."
)


def get_responses() -> list[dict]:
    """Find seller replies that arrived after we sent our message."""
    if not CHAT_DB.exists():
        raise PermissionError(FDA_ERROR)

    # Get all phones we've messaged and their sent_at times
    our_messages = db.get_messages()
    if not our_messages:
        return []

    # Build phone → earliest sent_at map
    phone_sent: dict[str, str] = {}
    phone_listing: dict[str, dict] = {}
    for m in our_messages:
        phone = m["phone"]
        if phone not in phone_sent or m["sent_at"] < phone_sent[phone]:
            phone_sent[phone] = m["sent_at"]
            phone_listing[phone] = {
                "title": m["title"],
                "make": m["make"],
                "model": m["model"],
                "year": m["year"],
                "price": m["price"],
            }

    try:
        conn = sqlite3.connect(f"file:{CHAT_DB}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
    except sqlite3.OperationalError:
        raise PermissionError(FDA_ERROR)

    responses: list[dict] = []

    for phone, sent_at in phone_sent.items():
        # Normalize phone for chat.db matching — strip + prefix
        phone_variants = [phone, phone.lstrip("+")]

        for variant in phone_variants:
            try:
                # Try `text` column first (works on most macOS versions)
                rows = conn.execute("""
                    SELECT
                        m.text,
                        datetime(m.date/1000000000 + 978307200, 'unixepoch', 'localtime') as msg_date,
                        m.is_from_me,
                        h.id as handle_id
                    FROM message m
                    JOIN handle h ON m.handle_id = h.ROWID
                    WHERE h.id LIKE ?
                      AND m.is_from_me = 0
                      AND datetime(m.date/1000000000 + 978307200, 'unixepoch', 'localtime') > ?
                    ORDER BY m.date ASC
                """, (f"%{variant}%", sent_at)).fetchall()

                for row in rows:
                    text = row["text"]

                    # Ventura+ fallback: try attributedBody if text is None
                    if text is None:
                        text = _parse_attributed_body(conn, row)

                    if text:
                        responses.append({
                            "phone": phone,
                            "text": text,
                            "date": row["msg_date"],
                            "listing": phone_listing.get(phone, {}),
                        })

                if rows:
                    break  # Found with this variant, skip others

            except sqlite3.OperationalError:
                continue

    conn.close()

    # Mark listings as responded
    for resp in responses:
        phone = resp["phone"]
        msgs = [m for m in our_messages if m["phone"] == phone]
        for m in msgs:
            db.update_listing_status(m["listing_id"], "responded")

    return responses


def _parse_attributed_body(conn: sqlite3.Connection, row) -> str | None:
    """Try to extract text from attributedBody blob (Ventura+ compat)."""
    try:
        result = conn.execute("""
            SELECT attributedBody FROM message
            WHERE ROWID = (
                SELECT m.ROWID FROM message m
                JOIN handle h ON m.handle_id = h.ROWID
                WHERE h.id LIKE ? AND m.is_from_me = 0
                LIMIT 1
            )
        """, (f"%{row['handle_id']}%",)).fetchone()

        if result and result["attributedBody"]:
            blob = result["attributedBody"]
            if isinstance(blob, bytes):
                # The text is typically stored as a UTF-8 string within the plist blob
                # Try to extract readable text
                try:
                    text = blob.decode("utf-8", errors="ignore")
                    # Find the actual message text (usually between specific markers)
                    import re
                    match = re.search(r'NSString\x00+(.+?)(?:\x00|$)', text)
                    if match:
                        return match.group(1).strip()
                    # Fallback: get the longest printable substring
                    parts = re.findall(r'[\x20-\x7E\u0080-\uFFFF]{4,}', text)
                    if parts:
                        return max(parts, key=len)
                except Exception:
                    pass
    except Exception:
        pass
    return None
