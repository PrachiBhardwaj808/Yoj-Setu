# app/dao/otp_dao.py
#
# Raw SQL functions for the `otp_verifications` table (PostgreSQL / Supabase).

from datetime import datetime, timezone
from app.db import get_connection


def insert_otp(
    phone: str,
    otp_hash: str,
    purpose: str,
    expires_at: datetime | str,
    created_at: datetime | str | None = None,
    user_id: int | None = None,
) -> int:
    """
    Inserts a new OTP record into otp_verifications with explicit UTC timestamp.
    """
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        if created_at is None:
            created_at = datetime.now(timezone.utc)

        sql = """
            INSERT INTO otp_verifications (phone, otp_hash, purpose, expires_at, attempts, verified, created_at, user_id)
            VALUES (%s, %s, %s, %s, 0, FALSE, %s, %s)
            RETURNING id
        """
        cursor.execute(sql, (phone, otp_hash, purpose, expires_at, created_at, user_id))
        row = cursor.fetchone()
        conn.commit()
        return row["id"]


def get_latest_otp(phone: str, purpose: str) -> dict | None:
    """Returns the most recently created OTP record for this phone & purpose."""
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        sql = """
            SELECT id, phone, otp_hash, purpose, expires_at, attempts, verified, created_at
            FROM otp_verifications
            WHERE phone = %s AND purpose = %s
            ORDER BY created_at DESC, id DESC
            LIMIT 1
        """
        cursor.execute(sql, (phone, purpose))
        return cursor.fetchone()


def increment_attempts(otp_id: int) -> None:
    """Increments the attempt counter for an OTP row."""
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        sql = "UPDATE otp_verifications SET attempts = attempts + 1 WHERE id = %s"
        cursor.execute(sql, (otp_id,))
        conn.commit()


def mark_verified(otp_id: int) -> None:
    """Sets verified = TRUE for the given OTP row."""
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        sql = "UPDATE otp_verifications SET verified = TRUE WHERE id = %s"
        cursor.execute(sql, (otp_id,))
        conn.commit()
