import hashlib
import json
import os
import sqlite3
import time
from pathlib import Path


DEFAULT_CACHE_DB = Path(".cache") / "answer_cache.sqlite3"


def get_cache_db_path():
    return Path(os.getenv("ANSWER_CACHE_DB", str(DEFAULT_CACHE_DB)))


def normalize_payload(payload):
    return json.dumps(payload or {}, ensure_ascii=False, sort_keys=True, default=str)


def make_cache_key(payload):
    normalized = normalize_payload(payload)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def normalize_manual_title(title):
    return " ".join(str(title or "").strip().lower().split())


def make_manual_payload(work_title, season_number=None):
    payload = {"work_title": normalize_manual_title(work_title)}
    if season_number not in {"", None}:
        payload["season_number"] = str(season_number).strip()
    return payload


def connect_cache(db_path=None):
    path = Path(db_path) if db_path else get_cache_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS answer_cache (
            cache_type TEXT NOT NULL,
            cache_key TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            answer_text TEXT NOT NULL,
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL,
            hit_count INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (cache_type, cache_key)
        )
        """
    )
    return connection


def get_cached_answer(cache_type, payload, db_path=None):
    cache_key = make_cache_key(payload)
    connection = connect_cache(db_path)
    try:
        row = connection.execute(
            """
            SELECT answer_text
            FROM answer_cache
            WHERE cache_type = ? AND cache_key = ?
            """,
            (cache_type, cache_key),
        ).fetchone()
        if not row:
            return None
        connection.execute(
            """
            UPDATE answer_cache
            SET hit_count = hit_count + 1, updated_at = ?
            WHERE cache_type = ? AND cache_key = ?
            """,
            (int(time.time()), cache_type, cache_key),
        )
        connection.commit()
        return row[0]
    finally:
        connection.close()


def get_manual_answer(answer_type, work_title, season_number=None, db_path=None):
    cache_type = f"manual_{answer_type}"
    payload = make_manual_payload(work_title, season_number=season_number)
    return get_cached_answer(cache_type, payload, db_path=db_path)


def save_manual_answer(answer_type, work_title, answer_text, season_number=None, db_path=None):
    cache_type = f"manual_{answer_type}"
    payload = make_manual_payload(work_title, season_number=season_number)
    save_cached_answer(cache_type, payload, answer_text, db_path=db_path)


def save_cached_answer(cache_type, payload, answer_text, db_path=None):
    if not answer_text:
        return

    now = int(time.time())
    cache_key = make_cache_key(payload)
    payload_json = normalize_payload(payload)
    connection = connect_cache(db_path)
    try:
        connection.execute(
            """
            INSERT INTO answer_cache (
                cache_type,
                cache_key,
                payload_json,
                answer_text,
                created_at,
                updated_at,
                hit_count
            )
            VALUES (?, ?, ?, ?, ?, ?, 0)
            ON CONFLICT(cache_type, cache_key) DO UPDATE SET
                payload_json = excluded.payload_json,
                answer_text = excluded.answer_text,
                updated_at = excluded.updated_at
            """,
            (cache_type, cache_key, payload_json, answer_text, now, now),
        )
        connection.commit()
    finally:
        connection.close()
