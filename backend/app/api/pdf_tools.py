"""API de herramientas PDF; procesamiento en memoria y sesión obligatoria."""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from app.security.auth import require_user
from app.services.office_conversions import (
    OFFICE_INPUTS,
    capabilities,
    office_to_pdf,
    pdf_to_office,
)
from app.services.pdf_tools import (
    MAX_FILE_BYTES,
    MAX_TOTAL_BYTES,
    PdfToolError,
    compress_pdf,
    extract_pages,
    images_to_pdf,
    merge_pdfs,
    pdf_to_images,
    pdf_to_text,
    protect_pdf,
    remove_pages,
    reorder_pages,
    rotate_pages,
    sign_pdf_visually,
    split_pdf,
    unlock_pdf,
    watermark_pdf,
)

router = APIRouter(prefix="/api/v1/pdf", tags=["Herramientas PDF"], dependencies=[Depends(require_user)])


@router.get("/capabilities")
async def conversion_capabilities() -> dict:
    return capabilities()


@router.post("/word-to-pdf")
@router.post("/excel-to-pdf")
@router.post("/powerpoint-to-pdf")
@router.post("/pdf-to-word")
@router.post("/pdf-to-excel")
@router.post("/pdf-to-powerpoint")
async def convert_office(request: Request, files: Annotated[list[UploadFile], File()]) -> Response:
    operation = request.url.path.rsplit("/", 1)[-1]
    if not 1 <= len(files) <= 20:
        raise HTTPException(422, "Selecciona entre 1 y 20 archivos.")
    if operation not in OFFICE_INPUTS and len(files) != 1:
        raise HTTPException(422, "Selecciona un solo PDF.")
    uploads = []
    total = 0
    for file in files:
        data = await file.read(MAX_FILE_BYTES + 1)
        await file.close()
        total += len(data)
        if len(data) > MAX_FILE_BYTES or total > MAX_TOTAL_BYTES:
            raise HTTPException(413, "Los archivos superan el límite de carga.")
        uploads.append((file.filename or "", data))
    try:
        if operation in OFFICE_INPUTS:
            payload, filename = await run_in_threadpool(office_to_pdf, operation, uploads)
        else:
            if not uploads[0][0].lower().endswith(".pdf"):
                raise PdfToolError("Selecciona un archivo PDF.")
            payload, filename = await run_in_threadpool(pdf_to_office, operation, uploads[0][1])
        return _download(payload, filename)
    except PdfToolError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/status")
async def pdf_status() -> dict[str, object]:
    return {"status": "ok", "operations": ["unir", "dividir", "extraer", "eliminar-paginas", "ordenar-paginas", "rotar", "optimizar", "marca-de-agua", "firmar", "proteger", "desbloquear", "imagenes-a-pdf", "pdf-a-imagenes", "pdf-a-jpg", "pdf-a-texto"]}


async def _read_files(files: list[UploadFile], image_mode: bool = False) -> list[bytes]:
    if not files or len(files) > 200:
        raise HTTPException(422, "Selecciona entre 1 y 200 archivos.")
    result: list[bytes] = []
    total = 0
    for file in files:
        name = (file.filename or "").lower()
        allowed = (".png", ".jpg", ".jpeg", ".webp") if image_mode else (".pdf",)
        if not name.endswith(allowed):
            raise HTTPException(422, "Tipo de archivo no admitido.")
        data = await file.read(MAX_FILE_BYTES + 1)
        if len(data) > MAX_FILE_BYTES:
            raise HTTPException(413, "Cada archivo debe ser de 25 MB o menos.")
        total += len(data)
        if total > MAX_TOTAL_BYTES:
            raise HTTPException(413, "Los archivos no pueden superar 100 MB en total.")
        result.append(data)
        await file.close()
    return result


def _download(data: bytes, filename: str) -> Response:
    media = "application/zip" if filename.endswith(".zip") else "text/plain; charset=utf-8" if filename.endswith(".txt") else "application/vnd.openxmlformats-officedocument.wordprocessingml.document" if filename.endswith(".docx") else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if filename.endswith(".xlsx") else "application/vnd.openxmlformats-officedocument.presentationml.presentation" if filename.endswith(".pptx") else "application/pdf"
    return Response(content=data, media_type=media, headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@router.post("/{operation}", responses={400: {"description": "Archivo o parámetros inválidos"}})
async def process_pdf(
    operation: str,
    files: Annotated[list[UploadFile], File()],
    pages: Annotated[str, Form()] = "",
    degrees: Annotated[int, Form()] = 90,
    password: Annotated[str, Form()] = "",
    watermark: Annotated[str, Form()] = "",
    signature: Annotated[UploadFile | None, File()] = None,
    page_number: Annotated[int, Form()] = 1,
    position: Annotated[str, Form()] = "abajo-derecha",
    signature_width: Annotated[int, Form()] = 55,
) -> Response:
    operations = {"unir", "dividir", "extraer", "eliminar-paginas", "ordenar-paginas", "rotar", "optimizar", "marca-de-agua", "firmar", "proteger", "desbloquear", "imagenes-a-pdf", "pdf-a-imagenes", "pdf-a-jpg", "pdf-a-texto"}
    if operation not in operations:
        raise HTTPException(404, "Herramienta PDF no disponible.")
    data = await _read_files(files, image_mode=operation == "imagenes-a-pdf")
    if operation not in ("unir", "imagenes-a-pdf") and len(data) != 1:
        raise HTTPException(422, "Selecciona un solo PDF para esta operación.")
    try:
        if operation == "unir":
            return _download(merge_pdfs(data), "pdf-unido.pdf")
        if operation == "dividir":
            return _download(split_pdf(data[0]), "paginas-separadas.zip")
        if operation == "extraer":
            return _download(extract_pages(data[0], pages), "paginas-extraidas.pdf")
        if operation == "eliminar-paginas":
            return _download(remove_pages(data[0], pages), "paginas-eliminadas.pdf")
        if operation == "ordenar-paginas":
            return _download(reorder_pages(data[0], pages), "paginas-ordenadas.pdf")
        if operation == "rotar":
            return _download(rotate_pages(data[0], degrees), "pdf-rotado.pdf")
        if operation == "optimizar":
            return _download(compress_pdf(data[0]), "pdf-optimizado.pdf")
        if operation == "marca-de-agua":
            return _download(watermark_pdf(data[0], watermark), "pdf-con-marca.pdf")
        if operation == "firmar":
            if signature is None:
                raise PdfToolError("Dibuja una firma o carga una imagen antes de continuar.")
            if not (signature.filename or "").lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                raise PdfToolError("La firma debe ser una imagen PNG, JPG o WebP.")
            signature_data = await signature.read(5 * 1024 * 1024 + 1)
            await signature.close()
            if len(signature_data) > 5 * 1024 * 1024:
                raise PdfToolError("La imagen de firma debe ser de 5 MB o menos.")
            return _download(sign_pdf_visually(data[0], signature_data, page_number, position, signature_width), "pdf-firmado-visualmente.pdf")
        if operation == "proteger":
            return _download(protect_pdf(data[0], password), "pdf-protegido.pdf")
        if operation == "desbloquear":
            return _download(unlock_pdf(data[0], password), "pdf-desbloqueado.pdf")
        if operation == "imagenes-a-pdf":
            return _download(images_to_pdf(data), "imagenes.pdf")
        if operation == "pdf-a-jpg":
            return _download(pdf_to_images(data[0], "JPEG"), "paginas-jpg.zip")
        if operation == "pdf-a-texto":
            return _download(pdf_to_text(data[0]), "texto-extraido.txt")
        return _download(pdf_to_images(data[0]), "paginas-png.zip")
    except PdfToolError as exc:
        raise HTTPException(400, str(exc)) from exc
