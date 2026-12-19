"""100% local SQLite transcript history and dictation analytics store for Orate."""

from __future__ import annotations

import datetime as dt
import json
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .config import APPDATA_DIR

HISTORY_DB_PATH = APPDATA_DIR / "history.sqlite"


@dataclass
class TranscriptEntry:
    id: int
    created_at: float
    text: str
    word_count: int
    duration_s: float
    latency_ms: float
    model_id: str
    app_name: str
    starred: bool


@dataclass
class UsageStats:
    total_dictations: int
    total_words: int
    avg_wpm: int
    time_saved_min: float
    avg_latency_ms: int
    streak_days: int


class HistoryStore:
    """Thread-safe local SQLite storage for dictation history (never leaves the PC)."""

    def __init__(self, db_path: Path = HISTORY_DB_PATH) -> None:
        self._path = db_path
        self._lock = threading.Lock()
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._path), timeout=5.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._lock:
            with self._connect() as conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS transcripts (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        created_at REAL NOT NULL,
                        text TEXT NOT NULL,
                        word_count INTEGER NOT NULL DEFAULT 0,
                        duration_s REAL NOT NULL DEFAULT 0.0,
                        latency_ms REAL NOT NULL DEFAULT 0.0,
                        model_id TEXT NOT NULL DEFAULT '',
                        app_name TEXT NOT NULL DEFAULT '',
                        starred INTEGER NOT NULL DEFAULT 0
                    )
                    """
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_transcripts_created ON transcripts(created_at DESC)"
                )

    def add(
        self,
        text: str,
        duration_s: float,
        latency_ms: float,
        model_id: str,
        app_name: str = "",
    ) -> TranscriptEntry:
        now = time.time()
        words = len(text.split())
        with self._lock:
            with self._connect() as conn:
                cur = conn.execute(
                    """
                    INSERT INTO transcripts
                        (created_at, text, word_count, duration_s, latency_ms, model_id, app_name, starred)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 0)
                    """,
                    (now, text, words, float(duration_s), float(latency_ms), model_id, app_name),
                )
                row_id = int(cur.lastrowid)
        return TranscriptEntry(
            id=row_id,
            created_at=now,
            text=text,
            word_count=words,
            duration_s=duration_s,
            latency_ms=latency_ms,
            model_id=model_id,
            app_name=app_name,
            starred=False,
        )

    def list_entries(
        self,
        query: str = "",
        starred_only: bool = False,
        limit: int = 250,
    ) -> list[TranscriptEntry]:
        clauses = []
        params: list[object] = []
        if starred_only:
            clauses.append("starred = 1")
        if query.strip():
            clauses.append("(text LIKE ? OR app_name LIKE ?)")
            like = f"%{query.strip()}%"
            params.extend([like, like])
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        sql = f"SELECT * FROM transcripts {where} ORDER BY created_at DESC LIMIT ?"
        params.append(limit)
        with self._lock:
            with self._connect() as conn:
                rows = conn.execute(sql, params).fetchall()
        return [
            TranscriptEntry(
                id=int(r["id"]),
                created_at=float(r["created_at"]),
                text=str(r["text"]),
                word_count=int(r["word_count"]),
                duration_s=float(r["duration_s"]),
                latency_ms=float(r["latency_ms"]),
                model_id=str(r["model_id"]),
                app_name=str(r["app_name"]),
                starred=bool(r["starred"]),
            )
            for r in rows
        ]

    def toggle_star(self, entry_id: int) -> bool:
        with self._lock:
            with self._connect() as conn:
                row = conn.execute("SELECT starred FROM transcripts WHERE id = ?", (entry_id,)).fetchone()
                if not row:
                    return False
                new_val = 0 if row["starred"] else 1
                conn.execute("UPDATE transcripts SET starred = ? WHERE id = ?", (new_val, entry_id))
                return bool(new_val)

    def delete(self, entry_id: int) -> None:
        with self._lock:
            with self._connect() as conn:
                conn.execute("DELETE FROM transcripts WHERE id = ?", (entry_id,))

    def clear_all(self) -> None:
        with self._lock:
            with self._connect() as conn:
                conn.execute("DELETE FROM transcripts")

    def get_stats(self) -> UsageStats:
        with self._lock:
            with self._connect() as conn:
                agg = conn.execute(
                    """
                    SELECT
                        COUNT(*) AS cnt,
                        COALESCE(SUM(word_count), 0) AS words,
                        COALESCE(SUM(duration_s), 0.0) AS dur,
                        COALESCE(AVG(latency_ms), 0.0) AS avg_lat
                    FROM transcripts
                    """
                ).fetchone()
                ts_rows = conn.execute("SELECT created_at FROM transcripts ORDER BY created_at DESC").fetchall()

        cnt = int(agg["cnt"]) if agg else 0
        words = int(agg["words"]) if agg else 0
        dur = float(agg["dur"]) if agg else 0.0
        avg_lat = int(round(float(agg["avg_lat"]))) if agg and cnt > 0 else 0

        # Effective speaking WPM (clamped to realistic range)
        if dur >= 1.0 and words > 0:
            avg_wpm = int(round(words / (dur / 60.0)))
            avg_wpm = max(40, min(260, avg_wpm))
        else:
            avg_wpm = 0

        # Time saved compared to 42 WPM average keyboard typing
        typing_min = words / 42.0
        speaking_min = dur / 60.0
        time_saved_min = max(0.0, typing_min - speaking_min)

        # Consecutive active day streak
        days = sorted(
            {dt.datetime.fromtimestamp(float(r["created_at"])).date() for r in ts_rows},
            reverse=True,
        )
        streak = 0
        if days:
            today = dt.date.today()
            cursor = today if days[0] == today else (today - dt.timedelta(days=1) if days[0] == today - dt.timedelta(days=1) else None)
            if cursor is not None:
                day_set = set(days)
                while cursor in day_set:
                    streak += 1
                    cursor -= dt.timedelta(days=1)

        return UsageStats(
            total_dictations=cnt,
            total_words=words,
            avg_wpm=avg_wpm,
            time_saved_min=time_saved_min,
            avg_latency_ms=avg_lat,
            streak_days=streak,
        )

    def export_json(self, out_path: Path) -> int:
        entries = self.list_entries(limit=10000)
        payload = [
            {
                "timestamp": dt.datetime.fromtimestamp(e.created_at).isoformat(),
                "text": e.text,
                "word_count": e.word_count,
                "duration_s": round(e.duration_s, 2),
                "latency_ms": round(e.latency_ms, 1),
                "model": e.model_id,
                "app": e.app_name,
                "starred": e.starred,
            }
            for e in entries
        ]
        out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        return len(entries)

    def export_txt(self, out_path: Path) -> int:
        entries = self.list_entries(limit=10000)
        lines = []
        for e in entries:
            stamp = dt.datetime.fromtimestamp(e.created_at).strftime("%Y-%m-%d %H:%M")
            meta = f"[{stamp}]" + (f" ({e.app_name})" if e.app_name else "")
            lines.append(f"{meta}\n{e.text}\n")
        out_path.write_text("\n".join(lines), encoding="utf-8")
        return len(entries)
