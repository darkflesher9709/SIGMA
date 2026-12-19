"""Local PDF-backed knowledge when PostgreSQL is not configured."""

import hashlib
import sqlite3
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path

from fastapi import HTTPException

from app.agents.knowledge.ingest import extract_records

MATRIX_NAME = "DEPENDENCIAS Y ENTIDADES.pdf"
ROOT = Path(__file__).resolve().parents[4]
STATE_FILE = ROOT / "backend" / ".local-knowledge.sqlite3"


def matrix_path() -> Path:
    source = Path.home() / "Downloads" / MATRIX_NAME
    if not source.is_file():
        raise HTTPException(503, f"No se encontró {MATRIX_NAME} en Descargas para la consulta local")
    return source


def sources() -> list[tuple[str, Path]]:
    result = [("matrix.pdf", matrix_path())]
    for filename in ("entidad.pdf", "tips.pdf"):
        path = Path.home() / "Downloads" / filename
        if path.is_file():
            result.append((filename, path))
    return result


@lru_cache(maxsize=2)
def _extracted(slug: str, path: str, modified: int) -> tuple[list[dict], int, str]:
    data = Path(path).read_bytes()
    rows, pages = extract_records(MATRIX_NAME.lower() if slug == "matrix.pdf" else slug, data)
    items = [
        {"id": int(row.key[:15], 16), "kind": row.kind, "page": row.page,
         "title": row.title, "content": row.content, "confusion": row.confusion,
         "exclusion": row.exclusion, "status": row.status, "document": slug,
         "version_id": 0, "favorite": False}
        for row in rows
    ]
    return items, pages, hashlib.sha256(data).hexdigest()


def _connection() -> sqlite3.Connection:
    connection = sqlite3.connect(STATE_FILE)
    connection.execute("CREATE TABLE IF NOT EXISTS favorites (username TEXT, record_id INTEGER, PRIMARY KEY(username, record_id))")
    connection.execute("CREATE TABLE IF NOT EXISTS attempts (username TEXT, question_id TEXT, correct INTEGER, answered_at TEXT)")
    connection.execute("""CREATE TABLE IF NOT EXISTS learning (username TEXT, record_id INTEGER, level TEXT,
        reviewed_at TEXT, next_review_at TEXT, review_count INTEGER, PRIMARY KEY(username, record_id))""")
    return connection


def records(kind: str = "", username: str = "") -> list[dict]:
    items = [item for slug, path in sources() for item in _extracted(slug, str(path), path.stat().st_mtime_ns)[0]]
    with _connection() as db:
        favorites = {row[0] for row in db.execute("SELECT record_id FROM favorites WHERE username=?", (username,))}
    return [{**item, "favorite": item["id"] in favorites} for item in items if not kind or item["kind"] == kind]


def documents() -> list[dict]:
    result = []
    for slug, path in sources():
        items, pages, _ = _extracted(slug, str(path), path.stat().st_mtime_ns)
        result.append({"slug": slug, "filename": MATRIX_NAME if slug == "matrix.pdf" else slug,
                       "version_id": 0, "page_count": pages, "record_count": len(items),
                       "imported_at": datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat(),
                       "is_current": True})
    return result


def source_pdf(slug: str, version_id: int) -> bytes:
    if version_id == 0:
        for name, path in sources():
            if slug == name:
                return path.read_bytes()
    raise HTTPException(404, "Documento no encontrado")


def toggle_favorite(record_id: int, username: str) -> bool:
    if not any(item["id"] == record_id for item in records(username=username)):
        raise HTTPException(404, "Dependencia no encontrada")
    with _connection() as db:
        existing = db.execute("SELECT 1 FROM favorites WHERE username=? AND record_id=?", (username, record_id)).fetchone()
        if existing:
            db.execute("DELETE FROM favorites WHERE username=? AND record_id=?", (username, record_id))
            return False
        db.execute("INSERT INTO favorites VALUES (?,?)", (username, record_id))
        return True


def attempts(username: str) -> list[dict]:
    with _connection() as db:
        rows = db.execute("SELECT question_id,correct,answered_at FROM attempts WHERE username=? ORDER BY answered_at DESC LIMIT 100", (username,))
        return [{"question_id": row[0], "correct": bool(row[1]), "answered_at": row[2]} for row in rows]


def save_answer(username: str, question_id: str, correct: bool) -> None:
    with _connection() as db:
        db.execute("INSERT INTO attempts VALUES (?,?,?,?)", (username, question_id, int(correct), datetime.now(UTC).isoformat()))


def learning_progress(username: str) -> list[dict]:
    with _connection() as db:
        rows = db.execute("SELECT record_id,level,reviewed_at,next_review_at,review_count FROM learning WHERE username=?", (username,))
        return [dict(zip(("record_id", "level", "reviewed_at", "next_review_at", "review_count"), row)) for row in rows]


def review_record(username: str, record_id: int, remembered: bool) -> dict:
    if not any(item["id"] == record_id for item in records(username=username)):
        raise HTTPException(404, "Dependencia no encontrada")
    now = datetime.now(UTC)
    with _connection() as db:
        previous = db.execute("SELECT review_count FROM learning WHERE username=? AND record_id=?", (username, record_id)).fetchone()
        count = (previous[0] if previous else 0) + 1
        due = now + (timedelta(days=min(30, 2 ** min(count - 1, 4))) if remembered else timedelta(hours=1))
        level = "aprendido" if remembered else "repasar"
        db.execute("""INSERT INTO learning VALUES (?,?,?,?,?,?) ON CONFLICT(username,record_id) DO UPDATE SET
            level=excluded.level,reviewed_at=excluded.reviewed_at,next_review_at=excluded.next_review_at,review_count=excluded.review_count""",
            (username, record_id, level, now.isoformat(), due.isoformat(), count))
    return {"record_id": record_id, "level": level, "reviewed_at": now.isoformat(), "next_review_at": due.isoformat(), "review_count": count}
