"""Persistent, versioned Agent 05 records in the existing PostgreSQL database."""

import hashlib
from dataclasses import asdict
from typing import Any

from fastapi import HTTPException
from psycopg.rows import dict_row

from app.agents.knowledge import local_store
from app.agents.knowledge.ingest import clean, extract_records, normalize
from app.core.config import get_settings
from app.repositories.accounts import connect

SCHEMA = """
CREATE TABLE IF NOT EXISTS knowledge_documents (
    id BIGSERIAL PRIMARY KEY, slug TEXT NOT NULL UNIQUE, filename TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS knowledge_versions (
    id BIGSERIAL PRIMARY KEY, document_id BIGINT NOT NULL REFERENCES knowledge_documents(id),
    sha256 CHAR(64) NOT NULL, page_count INTEGER NOT NULL, pdf_bytes BYTEA NOT NULL,
    is_current BOOLEAN NOT NULL DEFAULT TRUE, imported_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    original_filename TEXT,
    UNIQUE(document_id, sha256)
);
CREATE TABLE IF NOT EXISTS knowledge_records (
    id BIGSERIAL PRIMARY KEY, version_id BIGINT NOT NULL REFERENCES knowledge_versions(id),
    record_key TEXT NOT NULL, kind TEXT NOT NULL, page INTEGER NOT NULL, row_number INTEGER NOT NULL,
    title TEXT NOT NULL, content TEXT NOT NULL, confusion TEXT NOT NULL DEFAULT '',
    exclusion TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'pendiente',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(), UNIQUE(version_id, record_key)
);
CREATE TABLE IF NOT EXISTS knowledge_audit (
    id BIGSERIAL PRIMARY KEY, record_id BIGINT NOT NULL REFERENCES knowledge_records(id),
    actor TEXT NOT NULL, before_state JSONB NOT NULL, after_state JSONB NOT NULL,
    changed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS knowledge_favorites (
    username TEXT NOT NULL, record_id BIGINT NOT NULL REFERENCES knowledge_records(id),
    PRIMARY KEY(username, record_id)
);
CREATE TABLE IF NOT EXISTS knowledge_attempts (
    id BIGSERIAL PRIMARY KEY, username TEXT NOT NULL, question_id TEXT NOT NULL,
    selected INTEGER NOT NULL, correct BOOLEAN NOT NULL,
    answered_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS knowledge_learning_progress (
    username TEXT NOT NULL, record_id BIGINT NOT NULL REFERENCES knowledge_records(id),
    level TEXT NOT NULL DEFAULT 'nuevo', reviewed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    next_review_at TIMESTAMPTZ NOT NULL DEFAULT now(), review_count INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(username, record_id)
);
CREATE INDEX IF NOT EXISTS knowledge_records_kind_idx ON knowledge_records(kind);
ALTER TABLE knowledge_versions ADD COLUMN IF NOT EXISTS original_filename TEXT;
"""

QUESTIONS = [
    {"id": "sisben", "question": "¿Qué entidad aparece para novedades del Sisbén?", "options": ["Planeación", "Salud", "Movilidad"], "answer": 0, "source": "entidad.pdf · páginas 5-6"},
    {"id": "control", "question": "Una solicitud de auditoría y seguimiento al sistema de control interno corresponde inicialmente a:", "options": ["Control Interno", "Control Disciplinario Interno", "Comunicaciones"], "answer": 0, "source": "matrix.pdf · página 1"},
    {"id": "calle", "question": "Un reporte de habitabilidad en calle trae una dirección exacta. ¿Qué orientación indica la fuente?", "options": ["Subdirección Local", "Adultez", "Cierre automático"], "answer": 0, "source": "tips.pdf · página 1"},
    {"id": "jovenes", "question": "¿Qué dependencia se menciona para pagos de Jóvenes con Oportunidades?", "options": ["Juventud", "Discapacidad", "Nutrición"], "answer": 0, "source": "tips.pdf · página 1"},
    {"id": "vigencia_inspeccion", "question": "Verdadero o falso: Inspección y Vigilancia figura como vigente para uso operativo en la matriz.", "options": ["Verdadero", "Falso"], "answer": 1, "source": "DEPENDENCIAS Y ENTIDADES.pdf · página 2"},
    {"id": "control_bte", "question": "Antes de asignar una petición a Control Interno, la matriz indica consultar con la persona designada de BTE.", "options": ["Verdadero", "Falso"], "answer": 0, "source": "DEPENDENCIAS Y ENTIDADES.pdf · página 1"},
]

CURRENT_MATRIX_SHA256 = "865a0307a21d3a337217f4cfed06471535df8d18f569c5c92edf70ddf8d7b099"


def is_admin(username: str) -> bool:
    settings = get_settings()
    allowed = settings.siac_knowledge_admin_username or settings.sigma_username
    return bool(allowed and username == allowed)


def require_admin(username: str) -> None:
    if not is_admin(username):
        raise HTTPException(403, "Solo el administrador del Agente 05 puede hacer esta operación")


def migrate() -> None:
    if not get_settings().database_url:
        return
    with connect() as connection:
        for statement in SCHEMA.strip().split(";"):
            if statement.strip():
                connection.execute(statement)


def _database():
    if not get_settings().database_url:
        raise HTTPException(503, "El Agente 05 requiere PostgreSQL")
    return connect()


def import_document(filename: str, data: bytes) -> dict[str, Any]:
    filename = filename.lower()
    records, page_count = extract_records(filename, data)
    slug = "matrix.pdf" if filename == "dependencias y entidades.pdf" else filename
    digest = hashlib.sha256(data).hexdigest()
    with _database() as connection:  # noqa: SIM117
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute("INSERT INTO knowledge_documents(slug, filename) VALUES (%s, %s) ON CONFLICT(slug) DO UPDATE SET filename=EXCLUDED.filename RETURNING id", (slug, filename))
            document_id = cursor.fetchone()["id"]
            cursor.execute("SELECT id FROM knowledge_versions WHERE document_id=%s AND sha256=%s", (document_id, digest))
            existing = cursor.fetchone()
            if existing:
                return {"version_id": existing["id"], "records": len(records), "pages": page_count, "duplicate": True}
            cursor.execute("UPDATE knowledge_versions SET is_current=FALSE WHERE document_id=%s", (document_id,))
            cursor.execute("INSERT INTO knowledge_versions(document_id,sha256,page_count,pdf_bytes,original_filename) VALUES (%s,%s,%s,%s,%s) RETURNING id", (document_id, digest, page_count, data, filename))
            version_id = cursor.fetchone()["id"]
            for record in records:
                item = asdict(record)
                cursor.execute(
                    """INSERT INTO knowledge_records(version_id,record_key,kind,page,row_number,title,content,confusion,exclusion,status)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (version_id, item["key"], item["kind"], item["page"], item["row"], item["title"], item["content"], item["confusion"], item["exclusion"], item["status"]),
                )
    return {"version_id": version_id, "records": len(records), "pages": page_count, "duplicate": False}


BASE_RECORDS = """SELECT r.id,r.kind,r.page,r.row_number,r.title,r.content,r.confusion,r.exclusion,r.status,
    d.slug AS document,v.id AS version_id,v.imported_at
    FROM knowledge_records r JOIN knowledge_versions v ON v.id=r.version_id
    JOIN knowledge_documents d ON d.id=v.document_id WHERE v.is_current=TRUE"""


def records(kind: str = "", username: str = "") -> list[dict[str, Any]]:
    if not get_settings().database_url:
        return local_store.records(kind, username)
    with _database() as connection:  # noqa: SIM117
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(BASE_RECORDS + (" AND r.kind=%s" if kind else "") + " ORDER BY r.kind,r.title,r.page", (kind,) if kind else ())
            items = [dict(row) for row in cursor.fetchall()]
            cursor.execute("SELECT record_id FROM knowledge_favorites WHERE username=%s", (username,))
            favorites = {row["record_id"] for row in cursor.fetchall()}
    for item in items:
        item["favorite"] = item["id"] in favorites
    return items


def search(query: str, kind: str = "", username: str = "") -> list[dict[str, Any]]:
    terms = [term for term in normalize(query).split() if len(term) > 1]
    if not terms:
        return records(kind, username)[:100]
    aliases = {"sisben": ["planeacion"], "control disciplinario": ["disciplinario"], "img": ["transferencias"]}
    enriched = terms + [term for key, values in aliases.items() if key in normalize(query) for term in values]
    scored = []
    for item in records(kind, username):
        title = normalize(item["title"])
        body = normalize(" ".join(str(item[field]) for field in ("content", "confusion", "exclusion")))
        score = sum(5 if term in title else 1 if term in body else 0 for term in enriched)
        if score:
            scored.append((score, item))
    return [item for _, item in sorted(scored, key=lambda pair: -pair[0])[:100]]


def documents() -> list[dict[str, Any]]:
    if not get_settings().database_url:
        return local_store.documents()
    with _database() as connection:  # noqa: SIM117
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute("""SELECT d.slug,COALESCE(v.original_filename, d.slug) AS filename,v.id AS version_id,v.page_count,v.imported_at,v.is_current,
                (SELECT count(*) FROM knowledge_records r WHERE r.version_id=v.id) AS record_count
                FROM knowledge_documents d JOIN knowledge_versions v ON v.document_id=d.id
                ORDER BY d.slug,v.imported_at DESC""")
            return [dict(row) for row in cursor.fetchall()]


def current_matrix_imported() -> bool:
    if not get_settings().database_url:
        return hashlib.sha256(local_store.matrix_path().read_bytes()).hexdigest() == CURRENT_MATRIX_SHA256
    with _database() as connection:
        row = connection.execute("""SELECT 1 FROM knowledge_versions v
            JOIN knowledge_documents d ON d.id=v.document_id
            WHERE d.slug='matrix.pdf' AND v.is_current=TRUE AND v.sha256=%s""", (CURRENT_MATRIX_SHA256,)).fetchone()
    return bool(row)


def source_pdf(slug: str, version_id: int) -> bytes:
    if not get_settings().database_url:
        return local_store.source_pdf(slug, version_id)
    with _database() as connection:
        row = connection.execute("""SELECT v.pdf_bytes FROM knowledge_versions v JOIN knowledge_documents d ON d.id=v.document_id
            WHERE d.slug=%s AND v.id=%s""", (slug, version_id)).fetchone()
    if not row:
        raise HTTPException(404, "Versión no encontrada")
    return bytes(row[0])


def edit_record(record_id: int, actor: str, changes: dict[str, str]) -> dict[str, Any]:
    allowed = {"title", "content", "confusion", "exclusion", "status"}
    if not changes or set(changes) - allowed:
        raise HTTPException(422, "Campos no permitidos")
    if changes.get("status") and changes["status"] not in {"pendiente", "validado", "requiere_actualizacion", "no_vigente"}:
        raise HTTPException(422, "Estado no válido")
    with _database() as connection:  # noqa: SIM117
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute("SELECT id,title,content,confusion,exclusion,status FROM knowledge_records WHERE id=%s FOR UPDATE", (record_id,))
            before = cursor.fetchone()
            if not before:
                raise HTTPException(404, "Registro no encontrado")
            after = dict(before)
            after.update({key: clean(value) for key, value in changes.items()})
            cursor.execute("""UPDATE knowledge_records SET title=%s,content=%s,confusion=%s,exclusion=%s,status=%s,updated_at=now()
                WHERE id=%s""", (after["title"], after["content"], after["confusion"], after["exclusion"], after["status"], record_id))
            from psycopg.types.json import Jsonb

            cursor.execute("INSERT INTO knowledge_audit(record_id,actor,before_state,after_state) VALUES (%s,%s,%s,%s)", (record_id, actor, Jsonb(dict(before)), Jsonb(after)))
    return after


def record_history(record_id: int) -> list[dict[str, Any]]:
    with _database() as connection:  # noqa: SIM117
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute("SELECT actor,before_state,after_state,changed_at FROM knowledge_audit WHERE record_id=%s ORDER BY changed_at DESC", (record_id,))
            return [dict(row) for row in cursor.fetchall()]


def toggle_favorite(record_id: int, username: str) -> bool:
    if not get_settings().database_url:
        return local_store.toggle_favorite(record_id, username)
    with _database() as connection:  # noqa: SIM117
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute("DELETE FROM knowledge_favorites WHERE username=%s AND record_id=%s RETURNING record_id", (username, record_id))
            if cursor.fetchone():
                return False
            cursor.execute("INSERT INTO knowledge_favorites(username,record_id) VALUES (%s,%s)", (username, record_id))
            return True


def dashboard(username: str) -> dict[str, Any]:
    items = records(username=username)
    return {"counts": {
        "dependencies": sum(item["kind"] == "dependency" for item in items),
        "entities": sum(item["kind"] == "entity" for item in items),
        "rules": sum(item["kind"] == "rule" for item in items),
        "pending": sum(item["status"] == "pendiente" for item in items),
        "no_vigente": sum(item["status"] == "no_vigente" for item in items),
        "favorites": sum(item["favorite"] for item in items),
    }, "admin": is_admin(username) and bool(get_settings().database_url),
       "source_access": is_admin(username) or not get_settings().database_url}


def academy(username: str) -> dict[str, Any]:
    if not get_settings().database_url:
        return {"questions": [{key: value for key, value in question.items() if key != "answer"} for question in QUESTIONS],
                "attempts": local_store.attempts(username)}
    with _database() as connection:  # noqa: SIM117
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute("SELECT question_id,correct,answered_at FROM knowledge_attempts WHERE username=%s ORDER BY answered_at DESC LIMIT 100", (username,))
            attempts = [dict(row) for row in cursor.fetchall()]
    return {"questions": [{key: value for key, value in question.items() if key != "answer"} for question in QUESTIONS], "attempts": attempts}


def answer(username: str, question_id: str, selected: int) -> dict[str, Any]:
    question = next((item for item in QUESTIONS if item["id"] == question_id), None)
    if not question or selected not in range(len(question["options"])):
        raise HTTPException(422, "Respuesta inválida")
    correct = selected == question["answer"]
    if not get_settings().database_url:
        local_store.save_answer(username, question_id, correct)
    else:
        with _database() as connection:
            connection.execute("INSERT INTO knowledge_attempts(username,question_id,selected,correct) VALUES (%s,%s,%s,%s)", (username, question_id, selected, correct))
    return {"correct": correct, "answer": question["answer"], "source": question["source"], "explanation": "Esta es la orientación que figura en la fuente; confirma su vigencia antes de aplicarla."}


def learning_progress(username: str) -> list[dict[str, Any]]:
    if not get_settings().database_url:
        return local_store.learning_progress(username)
    with _database() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute("""SELECT p.record_id,p.level,p.reviewed_at,p.next_review_at,p.review_count
                FROM knowledge_learning_progress p JOIN knowledge_records r ON r.id=p.record_id
                JOIN knowledge_versions v ON v.id=r.version_id
                WHERE p.username=%s AND v.is_current=TRUE ORDER BY p.reviewed_at DESC""", (username,))
            return [dict(row) for row in cursor.fetchall()]


def review_record(username: str, record_id: int, remembered: bool) -> dict[str, Any]:
    if not get_settings().database_url:
        return local_store.review_record(username, record_id, remembered)
    with _database() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute("""SELECT r.id FROM knowledge_records r JOIN knowledge_versions v ON v.id=r.version_id
                WHERE r.id=%s AND r.kind='dependency' AND v.is_current=TRUE""", (record_id,))
            if not cursor.fetchone():
                raise HTTPException(404, "Dependencia no encontrada en la matriz vigente")
            cursor.execute("""INSERT INTO knowledge_learning_progress(username,record_id,level,review_count,next_review_at)
                VALUES (%s,%s,%s,1,now() + CASE WHEN %s THEN interval '1 day' ELSE interval '1 hour' END)
                ON CONFLICT(username,record_id) DO UPDATE SET
                level=CASE WHEN %s THEN 'repasar' ELSE 'aprendido' END,
                reviewed_at=now(),review_count=knowledge_learning_progress.review_count+1,
                next_review_at=now() + CASE WHEN %s THEN interval '1 day' * LEAST(30, power(2,LEAST(knowledge_learning_progress.review_count,4))::int) ELSE interval '1 hour' END
                RETURNING record_id,level,reviewed_at,next_review_at,review_count""",
                (username, record_id, "aprendido" if remembered else "repasar", remembered, not remembered, remembered))
            return dict(cursor.fetchone())
