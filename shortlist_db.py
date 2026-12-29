"""Save one sourced funding lead per company in a local SQLite database."""

import sqlite3
from contextlib import closing
from pathlib import Path

from competitor_search import normalize_text


DATABASE_PATH = Path(__file__).with_name("scout_shortlist.sqlite3")


def connect():
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS shortlist (
                company_key TEXT PRIMARY KEY,
                company TEXT NOT NULL,
                location TEXT NOT NULL,
                project_title TEXT NOT NULL,
                award_amount NUMERIC,
                award_date TEXT,
                source TEXT,
                note TEXT NOT NULL
            )
        """)
    except sqlite3.Error:
        connection.close()
        raise
    return connection


def company_record(company, location, award, note):
    """Prepare the fields shown in either kind of shortlist."""
    return {
        "company_key": normalize_text(company),
        "company": company,
        "location": location,
        "project_title": award["project_name"],
        "award_amount": award.get("award_amount"),
        "award_date": (award.get("award_date") or "").split("T", 1)[0] or None,
        "source": award.get("source"),
        "note": note.strip(),
    }


def save_company(company, location, award, note):
    """Create or update the company's saved award and research note."""
    with closing(connect()) as connection, connection:
        connection.execute("""
            INSERT INTO shortlist
                (company_key, company, location, project_title, award_amount, award_date, source, note)
            VALUES (:company_key, :company, :location, :project_title, :award_amount, :award_date, :source, :note)
            ON CONFLICT(company_key) DO UPDATE SET
                company = excluded.company,
                location = excluded.location,
                project_title = excluded.project_title,
                award_amount = excluded.award_amount,
                award_date = excluded.award_date,
                source = excluded.source,
                note = excluded.note
        """, company_record(company, location, award, note))


def list_companies():
    with closing(connect()) as connection:
        rows = connection.execute("SELECT * FROM shortlist ORDER BY award_date DESC, company").fetchall()
        return [dict(row) for row in rows]


def remove_company(company):
    with closing(connect()) as connection, connection:
        connection.execute("DELETE FROM shortlist WHERE company_key = ?", (normalize_text(company),))
