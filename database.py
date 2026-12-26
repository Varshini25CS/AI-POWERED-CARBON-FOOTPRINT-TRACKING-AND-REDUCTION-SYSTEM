
"""
database.py

SQLite database storage for Carbon Footprint Tracker.
Database file: carbon_tracker.db

Features:
- Initialize database
- Reset all previous records
- Save new electricity readings
- Retrieve all records
- Calculate total electricity and carbon emissions
"""

import sqlite3
from datetime import datetime

DB_PATH = "carbon_tracker.db"


# --------------------------------------------------
# DATABASE CONNECTION
# --------------------------------------------------

def get_connection(db_path: str = DB_PATH):
    """Create and return a database connection."""
    return sqlite3.connect(db_path)


# --------------------------------------------------
# INITIALIZE DATABASE
# --------------------------------------------------

def init_db(db_path: str = DB_PATH) -> None:
    """Create ActivityData table if it does not exist."""

    conn = get_connection(db_path)
    cursor = conn.cursor()

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS ActivityData (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_name TEXT NOT NULL,
            electricity_units REAL NOT NULL,
            carbon_emission REAL NOT NULL,
            eco_score INTEGER NOT NULL,
            recommendation TEXT,
            created_at TEXT NOT NULL
        )
        """
    )

    conn.commit()
    conn.close()


# --------------------------------------------------
# RESET DATABASE
# --------------------------------------------------

def reset_db(db_path: str = DB_PATH) -> None:
    """
    Delete all previous electricity records.
    Reset the auto-increment ID.
    """

    init_db(db_path)

    conn = get_connection(db_path)
    cursor = conn.cursor()

    # Delete all old records
    cursor.execute("DELETE FROM ActivityData")

    # Reset auto-increment counter
    cursor.execute(
        "DELETE FROM sqlite_sequence WHERE name = 'ActivityData'"
    )

    conn.commit()
    conn.close()


# --------------------------------------------------
# SAVE NEW RECORD
# --------------------------------------------------

def save_record(
    user_name: str,
    electricity_units: float,
    carbon_emission_kg: float,
    eco_score: int,
    recommendation: str,
    db_path: str = DB_PATH,
) -> int:
    """
    Save a new electricity reading.
    Returns the newly created record ID.
    """

    if electricity_units < 0:
        raise ValueError("Electricity units cannot be negative.")

    if carbon_emission_kg < 0:
        raise ValueError("Carbon emissions cannot be negative.")

    if not 0 <= eco_score <= 100:
        raise ValueError("Eco-score must be between 0 and 100.")

    init_db(db_path)

    conn = get_connection(db_path)
    cursor = conn.cursor()

    cursor.execute(
        """
        INSERT INTO ActivityData (
            user_name,
            electricity_units,
            carbon_emission,
            eco_score,
            recommendation,
            created_at
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            user_name,
            electricity_units,
            carbon_emission_kg,
            eco_score,
            recommendation,
            datetime.now().isoformat(timespec="seconds"),
        ),
    )

    conn.commit()

    new_id = cursor.lastrowid

    conn.close()

    return new_id


# --------------------------------------------------
# GET ALL RECORDS
# --------------------------------------------------

def get_all_records(db_path: str = DB_PATH):
    """Return all records, newest first."""

    init_db(db_path)

    conn = get_connection(db_path)
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT
            id,
            user_name,
            electricity_units,
            carbon_emission,
            eco_score,
            recommendation,
            created_at
        FROM ActivityData
        ORDER BY created_at DESC, id DESC
        """
    )

    records = cursor.fetchall()

    conn.close()

    return records


# --------------------------------------------------
# GET TOTAL ELECTRICITY
# --------------------------------------------------

def get_total_electricity(db_path: str = DB_PATH) -> float:
    """Calculate total electricity consumption."""

    init_db(db_path)

    conn = get_connection(db_path)
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT COALESCE(SUM(electricity_units), 0)
        FROM ActivityData
        """
    )

    total = cursor.fetchone()[0]

    conn.close()

    return round(total, 2)


# --------------------------------------------------
# GET TOTAL CARBON EMISSION
# --------------------------------------------------

def get_total_emission(db_path: str = DB_PATH) -> float:
    """Calculate total carbon emissions."""

    init_db(db_path)

    conn = get_connection(db_path)
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT COALESCE(SUM(carbon_emission), 0)
        FROM ActivityData
        """
    )

    total = cursor.fetchone()[0]

    conn.close()

    return round(total, 2)


# --------------------------------------------------
# GET AVERAGE ECO SCORE
# --------------------------------------------------

def get_average_eco_score(db_path: str = DB_PATH) -> int:
    """Calculate average eco-score."""

    init_db(db_path)

    conn = get_connection(db_path)
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT AVG(eco_score)
        FROM ActivityData
        """
    )

    result = cursor.fetchone()[0]

    conn.close()

    if result is None:
        return 0

    return round(result)


# --------------------------------------------------
# GET TOTAL DAYS TRACKED
# --------------------------------------------------

def get_days_tracked(db_path: str = DB_PATH) -> int:
    """Count unique days with saved readings."""

    init_db(db_path)

    conn = get_connection(db_path)
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT COUNT(DISTINCT DATE(created_at))
        FROM ActivityData
        """
    )

    days = cursor.fetchone()[0]

    conn.close()

    return days


# --------------------------------------------------
# MANUAL TEST
# --------------------------------------------------

if __name__ == "__main__":

    init_db()

    print("Database initialized successfully.")

    print("Total Electricity:", get_total_electricity(), "kWh")

    print("Total CO2 Emission:", get_total_emission(), "kg")

    print("Average Eco-Score:", get_average_eco_score())

    print("Days Tracked:", get_days_tracked())

    print("History:", get_all_records())
