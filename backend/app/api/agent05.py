"""Authenticated API for the Agent 05 knowledge centre."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.agents.knowledge import store
from app.agents.knowledge.rules import simulate
from app.core.config import get_settings
from app.security.auth import require_user

router = APIRouter(prefix="/api/v1/agent05", tags=["Agente 05"])


class CaseRequest(BaseModel):
    text: str = Field(min_length=5, max_length=2000)
    exact_address: bool | None = None


class AnswerRequest(BaseModel):
    question_id: str
    selected: int


class ReviewRequest(BaseModel):
    remembered: bool


class RecordEdit(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=300)
    content: str | None = Field(default=None, max_length=15000)
    confusion: str | None = Field(default=None, max_length=15000)
    exclusion: str | None = Field(default=None, max_length=15000)
    status: Literal["pendiente", "validado", "requiere_actualizacion", "no_vigente"] | None = None


@router.get("/dashboard")
def dashboard(username: str = Depends(require_user)) -> dict:
    return store.dashboard(username)


@router.get("/records")
def records(kind: str = "", username: str = Depends(require_user)) -> list[dict]:
    if kind and kind not in {"dependency", "entity", "rule"}:
        raise HTTPException(422, "Tipo no válido")
    return store.records(kind, username)


@router.get("/search")
def search(q: str = "", kind: str = "", username: str = Depends(require_user)) -> list[dict]:
    if len(q) > 250 or (kind and kind not in {"dependency", "entity", "rule"}):
        raise HTTPException(422, "Consulta no válida")
    return store.search(q, kind, username)


@router.get("/documents")
def documents(username: str = Depends(require_user)) -> list[dict]:
    return store.documents()


@router.post("/documents/import")
async def import_document(file: Annotated[UploadFile, File()], username: str = Depends(require_user)) -> dict:
    store.require_admin(username)
    if not file.filename:
        raise HTTPException(422, "Falta el nombre del documento")
    data = await file.read(25 * 1024 * 1024 + 1)
    try:
        return store.import_document(file.filename, data)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/documents/{slug}/versions/{version_id}/file")
def source_document(slug: str, version_id: int, username: str = Depends(require_user)) -> Response:
    if get_settings().database_url:
        store.require_admin(username)
    if slug not in {"matrix.pdf", "entidad.pdf", "tips.pdf"}:
        raise HTTPException(404, "Documento no encontrado")
    return Response(store.source_pdf(slug, version_id), media_type="application/pdf", headers={
        "Content-Disposition": f'inline; filename="{slug}"', "Cache-Control": "private, no-store",
    })


@router.patch("/knowledge/{record_id}")
def edit_record(record_id: int, body: RecordEdit, username: str = Depends(require_user)) -> dict:
    store.require_admin(username)
    return store.edit_record(record_id, username, body.model_dump(exclude_none=True))


@router.get("/knowledge/{record_id}/history")
def record_history(record_id: int, username: str = Depends(require_user)) -> list[dict]:
    store.require_admin(username)
    return store.record_history(record_id)


@router.post("/knowledge/{record_id}/favorite")
def favorite(record_id: int, username: str = Depends(require_user)) -> dict[str, bool]:
    return {"favorite": store.toggle_favorite(record_id, username)}


@router.post("/simulate")
def simulate_case(body: CaseRequest, username: str = Depends(require_user)) -> dict:
    return simulate(body.text, body.exact_address)


@router.get("/academy")
def academy(username: str = Depends(require_user)) -> dict:
    return store.academy(username)


@router.post("/academy/answers")
def answer(body: AnswerRequest, username: str = Depends(require_user)) -> dict:
    return store.answer(username, body.question_id, body.selected)


@router.get("/learning")
def learning(username: str = Depends(require_user)) -> list[dict]:
    return store.learning_progress(username)


@router.post("/learning/{record_id}")
def review(record_id: int, body: ReviewRequest, username: str = Depends(require_user)) -> dict:
    return store.review_record(username, record_id, body.remembered)


@router.post("/guide")
def guide(body: CaseRequest, username: str = Depends(require_user)) -> dict:
    rule_result = simulate(body.text, body.exact_address)
    matches = store.search(body.text, username=username)[:4]
    return {
        "summary": body.text.strip()[:300],
        "need": "Determinar el servicio solicitado y confirmar ubicación, población y finalidad de la petición.",
        "alternatives": rule_result["alternatives"],
        "document_matches": [{"title": item["title"], "page": item["page"], "document": item["document"],
            "reason": item["content"][:400], "confusion": item["confusion"][:400],
            "exclusion": item["exclusion"][:400], "status": item["status"]} for item in matches],
        "questions": rule_result["questions"] + ["¿Cuál es la finalidad concreta de la solicitud y qué datos faltan para validarla?"],
        "human_validation_required": True, "action_executed": False,
    }
