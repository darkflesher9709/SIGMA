"""Authenticated evidence batches for Victoria's delivery workflow."""

from __future__ import annotations

import io
from datetime import date

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
)
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.security.auth import require_user
from app.services import evidence, visit_reports

router = APIRouter(prefix="/api/v1/evidence", tags=["Evidencias de equipos"])


def authorized(user: str = Depends(require_user)) -> str:
    settings = get_settings()
    if not settings.siac_evidence_enabled:
        raise HTTPException(403, "Consolidador disponible solo en el entorno local autorizado")
    allowed = {value.strip() for value in settings.siac_evidence_allowed_users.split(",") if value.strip()}
    admin = settings.siac_knowledge_admin_username or settings.sigma_username
    if user not in allowed and user != admin:
        raise HTTPException(403, "No tienes acceso al consolidador de evidencias")
    return user


def batch_for(batch_id: str, user: str) -> dict:
    try:
        return evidence.load_batch(batch_id, user)
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc
    except evidence.EvidenceError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get("/access")
def access(user: str = Depends(require_user)) -> dict:
    settings = get_settings()
    allowed = {value.strip() for value in settings.siac_evidence_allowed_users.split(",") if value.strip()}
    admin = settings.siac_knowledge_admin_username or settings.sigma_username
    return {"allowed": settings.siac_evidence_enabled and (user in allowed or user == admin), "admin": user == admin}


@router.post("/batches")
def create_batch(user: str = Depends(authorized)) -> dict:
    return evidence.summary(evidence.create_batch(user))


@router.get("/batches/{batch_id}")
def get_batch(batch_id: str, user: str = Depends(authorized)) -> dict:
    return evidence.summary(batch_for(batch_id, user))


@router.delete("/batches/{batch_id}", status_code=204)
def delete_batch(batch_id: str, user: str = Depends(authorized)) -> Response:
    try:
        evidence.delete_batch(batch_id, user)
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc
    except evidence.EvidenceError as exc:
        raise HTTPException(409 if "unificación" in str(exc) else 404, str(exc)) from exc
    return Response(status_code=204)


@router.post("/batches/{batch_id}/files")
async def upload(batch_id: str, kind: str = Form(), file: UploadFile = File(), user: str = Depends(authorized)) -> dict:  # noqa: B008
    batch = batch_for(batch_id, user)
    data = await read_upload(file)
    try:
        return evidence.add_file(batch, kind, file.filename or "", data)
    except evidence.EvidenceError as exc:
        raise HTTPException(422, str(exc)) from exc


async def read_upload(file: UploadFile) -> bytes:
    settings = get_settings()
    limit = max(1, settings.siac_evidence_max_file_mb) * 1024 * 1024
    chunks: list[bytes] = []
    total = 0
    while chunk := await file.read(1024 * 1024):
        chunks.append(chunk)
        total += len(chunk)
        if total > limit:
            await file.close()
            raise HTTPException(413, "El archivo supera el límite configurado")
    await file.close()
    return b"".join(chunks)


@router.put("/batches/{batch_id}/files/{file_id}")
async def replace_file(batch_id: str, file_id: str, file: UploadFile = File(), user: str = Depends(authorized)) -> dict:  # noqa: B008
    batch = batch_for(batch_id, user)
    data = await read_upload(file)
    try:
        return evidence.replace_file(batch, file_id, file.filename or "", data)
    except evidence.EvidenceError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/batches/{batch_id}/report-template")
async def upload_report_template(batch_id: str, file: UploadFile = File(), user: str = Depends(authorized)) -> dict:  # noqa: B008
    batch = batch_for(batch_id, user)
    data = await read_upload(file)
    try:
        return visit_reports.save_template(batch, file.filename or "", data)
    except evidence.EvidenceError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.delete("/batches/{batch_id}/report-template")
def remove_report_template(batch_id: str, user: str = Depends(authorized)) -> dict:
    try:
        return visit_reports.remove_template(batch_for(batch_id, user))
    except evidence.EvidenceError as exc:
        raise HTTPException(422, str(exc)) from exc


class ReportAttendee(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    role: str = Field(default="", max_length=150)
    department: str = Field(default="", max_length=150)


class ReportRequest(BaseModel):
    place: str = Field(min_length=3, max_length=180)
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    attendees: list[ReportAttendee] = Field(min_length=1, max_length=30)


class ReportReview(BaseModel):
    place: str = Field(default="", max_length=180)
    date: str = Field(default="", pattern=r"^$|^\d{4}-\d{2}-\d{2}$")
    topic: str = Field(default="", max_length=300)
    responsible: str = Field(default="", max_length=180)
    attendees: list[ReportAttendee] = Field(default_factory=list, max_length=30)


@router.put("/batches/{batch_id}/reports/{item}/review")
def save_report_review(batch_id: str, item: str, body: ReportReview, user: str = Depends(authorized)) -> dict:
    try:
        if body.date:
            date.fromisoformat(body.date)
        return visit_reports.save_review(batch_for(batch_id, user), item, body.model_dump())
    except (evidence.EvidenceError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/batches/{batch_id}/reports/{item}/suggestions")
def report_suggestions(batch_id: str, item: str, user: str = Depends(authorized)) -> dict:
    try:
        return visit_reports.suggestions(batch_for(batch_id, user), item)
    except evidence.EvidenceError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/batches/{batch_id}/reports/{item}/docx")
def download_report(batch_id: str, item: str, body: ReportRequest, user: str = Depends(authorized)) -> Response:
    try:
        year, month, day = body.date.split("-")
        formatted_date = date(int(year), int(month), int(day)).strftime("%d/%m/%Y")
        data = visit_reports.generate(batch_for(batch_id, user), item, body.place.strip(), formatted_date, [person.model_dump() for person in body.attendees])
    except (evidence.EvidenceError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document", headers={"Content-Disposition": f'attachment; filename="visita-siac-item-{item}.docx"', "Cache-Control": "no-store"})


class Mapping(BaseModel):
    sheet: str
    header_row: int = Field(ge=1)
    item_col: int = Field(ge=0)
    combined_col: int = Field(default=0, ge=0)
    plate_col: int = Field(default=0, ge=0)
    point_col: int = Field(default=0, ge=0)


@router.post("/batches/{batch_id}/mapping")
def mapping(batch_id: str, body: Mapping, user: str = Depends(authorized)) -> dict:
    batch = batch_for(batch_id, user)
    try:
        return evidence.remap_sheet(batch, body.model_dump())
    except (evidence.EvidenceError, KeyError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.delete("/batches/{batch_id}/files/{file_id}")
def remove_file(batch_id: str, file_id: str, user: str = Depends(authorized)) -> dict:
    try:
        return evidence.remove_file(batch_for(batch_id, user), file_id)
    except evidence.EvidenceError as exc:
        raise HTTPException(404, str(exc)) from exc


class FileChange(BaseModel):
    linked_item: str | None = None
    rotation: int | None = None
    page: int | None = None
    order: int | None = None


@router.patch("/batches/{batch_id}/files/{file_id}")
def update_file(batch_id: str, file_id: str, body: FileChange, user: str = Depends(authorized)) -> dict:
    try:
        return evidence.update_file(batch_for(batch_id, user), file_id, **body.model_dump(exclude_unset=True))
    except evidence.EvidenceError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/batches/{batch_id}/files/{file_id}/preview")
def preview(batch_id: str, file_id: str, page: int = 0, user: str = Depends(authorized)) -> Response:
    batch = batch_for(batch_id, user)
    entry = next((f for f in batch["files"] if f["id"] == file_id), None)
    if not entry or entry["kind"] == "sheet":
        raise HTTPException(404, "Vista previa no disponible")
    path = evidence.ROOT / batch_id / file_id
    try:
        if entry["kind"] == "photo":
            image = evidence.render_photo(path, entry.get("rotation", 0))
        else:
            if not 0 <= page < entry["pages"]:
                raise HTTPException(422, "Página inválida")
            image = evidence.render_pdf_page(path, page, entry["rotations"][page])
        image.thumbnail((1200, 1200))
        stream = io.BytesIO()
        image.save(stream, format="JPEG", quality=82)
        image.close()
        return Response(stream.getvalue(), media_type="image/jpeg", headers={"Cache-Control": "no-store"})
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(422, "No se pudo generar la vista previa") from exc


class ExportRequest(BaseModel):
    items: list[str] = Field(min_length=1)


@router.post("/batches/{batch_id}/unify")
def unify(batch_id: str, body: ExportRequest, background_tasks: BackgroundTasks, user: str = Depends(authorized)) -> dict:
    try:
        state = evidence.start_unify(batch_for(batch_id, user), body.items)
    except evidence.EvidenceError as exc:
        raise HTTPException(422, str(exc)) from exc
    background_tasks.add_task(evidence.run_unify, batch_id, user)
    return state


@router.get("/batches/{batch_id}/download/{kind}")
def download(batch_id: str, kind: str, user: str = Depends(authorized)) -> FileResponse:
    try:
        path = evidence.output_file(batch_for(batch_id, user), kind)
    except evidence.EvidenceError as exc:
        raise HTTPException(422, str(exc)) from exc
    media_type = "application/zip" if kind == "report-zip" else "application/pdf" if kind in {"pdf", "report-pdf"} else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    filename = "borradores-siac-por-punto.zip" if kind == "report-zip" else "borrador-visita-siac.pdf" if kind == "report-pdf" else "borrador-visita-siac.docx" if kind == "report" else f"evidencias-siac.{kind}"
    return FileResponse(path, filename=filename, media_type=media_type, headers={"Cache-Control": "no-store"})


@router.post("/batches/{batch_id}/export/{kind}")
def export(batch_id: str, kind: str, body: ExportRequest, user: str = Depends(authorized)) -> Response:
    if kind not in {"pdf", "docx"}:
        raise HTTPException(404, "Formato no disponible")
    try:
        data = evidence.export(batch_for(batch_id, user), body.items, kind)
    except evidence.EvidenceError as exc:
        raise HTTPException(422, str(exc)) from exc
    media_type = "application/pdf" if kind == "pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return Response(data, media_type=media_type, headers={"Content-Disposition": f'attachment; filename="evidencias-siac.{kind}"', "Cache-Control": "no-store"})
