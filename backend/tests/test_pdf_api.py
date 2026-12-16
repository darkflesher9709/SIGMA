from io import BytesIO
from zipfile import ZipFile

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image
from pypdf import PdfReader
from reportlab.pdfgen import canvas

from app.api.pdf_tools import pdf_status, process_pdf
from app.main import app
from app.security.auth import require_user
from app.services.pdf_tools import protect_pdf


class MemoryUpload:
    def __init__(self, name: str, data: bytes):
        self.filename = name
        self.data = data

    async def read(self, size: int) -> bytes:
        return self.data[:size]

    async def close(self) -> None:
        return None


def complete(coroutine):
    with pytest.raises(StopIteration) as finished:
        coroutine.send(None)
    return finished.value.value


def sample_pdf(pages: int = 1) -> bytes:
    output = BytesIO()
    pdf = canvas.Canvas(output)
    for index in range(pages):
        pdf.drawString(70, 700, f"Ejemplo sintetico {index + 1}")
        pdf.showPage()
    pdf.save()
    return output.getvalue()


def sample_image() -> bytes:
    output = BytesIO()
    Image.new("RGB", (120, 80), "blue").save(output, "PNG")
    return output.getvalue()


@pytest.mark.parametrize(
    ("operation", "filename"),
    [
        ("unir", "pdf-unido.pdf"),
        ("dividir", "paginas-separadas.zip"),
        ("extraer", "paginas-extraidas.pdf"),
        ("eliminar-paginas", "paginas-eliminadas.pdf"),
        ("ordenar-paginas", "paginas-ordenadas.pdf"),
        ("rotar", "pdf-rotado.pdf"),
        ("optimizar", "pdf-optimizado.pdf"),
        ("marca-de-agua", "pdf-con-marca.pdf"),
        ("firmar", "pdf-firmado-visualmente.pdf"),
        ("proteger", "pdf-protegido.pdf"),
        ("desbloquear", "pdf-desbloqueado.pdf"),
        ("imagenes-a-pdf", "imagenes.pdf"),
        ("pdf-a-imagenes", "paginas-png.zip"),
        ("pdf-a-jpg", "paginas-jpg.zip"),
        ("pdf-a-texto", "texto-extraido.txt"),
    ],
)
def test_every_pdf_button_has_a_working_api_operation(operation, filename):
    source = sample_pdf(2 if operation in ("eliminar-paginas", "ordenar-paginas") else 1)
    if operation == "imagenes-a-pdf":
        files = [MemoryUpload("imagen.png", sample_image())]
    elif operation == "desbloquear":
        files = [MemoryUpload("protegido.pdf", protect_pdf(source, "clave-segura-123"))]
    elif operation == "unir":
        files = [MemoryUpload("uno.pdf", source), MemoryUpload("dos.pdf", source)]
    else:
        files = [MemoryUpload("ejemplo.pdf", source)]
    selection = "2,1" if operation == "ordenar-paginas" else "1"
    signature = MemoryUpload("firma.png", sample_image()) if operation == "firmar" else None
    response = complete(process_pdf(operation, files, pages=selection, degrees=90, password="clave-segura-123", watermark="BORRADOR", signature=signature))
    assert filename in response.headers["content-disposition"]
    assert response.headers["cache-control"] == "no-store"
    if filename.endswith(".zip"):
        with ZipFile(BytesIO(response.body)) as archive:
            expected = ".jpg" if operation == "pdf-a-jpg" else ".pdf" if operation == "dividir" else ".png"
            assert archive.namelist() == [f"pagina-001{expected}"]
    elif filename.endswith(".txt"):
        assert "Ejemplo sintetico" in response.body.decode("utf-8-sig")
    else:
        assert len(PdfReader(BytesIO(response.body)).pages) >= 1 if operation != "proteger" else PdfReader(BytesIO(response.body)).is_encrypted
        if operation == "ordenar-paginas":
            assert "Ejemplo sintetico 2" in PdfReader(BytesIO(response.body)).pages[0].extract_text()
        if operation == "eliminar-paginas":
            assert "Ejemplo sintetico 2" in PdfReader(BytesIO(response.body)).pages[0].extract_text()
        if operation == "marca-de-agua":
            assert "BORRADOR" in PdfReader(BytesIO(response.body)).pages[0].extract_text()


def test_pdf_status_and_invalid_operation():
    assert len(complete(pdf_status())["operations"]) == 15
    assert "/api/v1/pdf/{operation}" in app.openapi()["paths"]
    with pytest.raises(HTTPException) as error:
        complete(process_pdf("inexistente", [MemoryUpload("ejemplo.pdf", sample_pdf())]))
    assert error.value.status_code == 404


def test_merge_http_endpoint_requires_session_and_returns_two_pages():
    document = sample_pdf()
    files = [("files", (name, document, "application/pdf")) for name in ("uno.pdf", "dos.pdf")]
    with TestClient(app) as client:
        assert client.post("/api/v1/pdf/unir", files=files).status_code == 401
        app.dependency_overrides[require_user] = lambda: "usuario-de-prueba"
        try:
            response = client.post("/api/v1/pdf/unir", files=files)
        finally:
            app.dependency_overrides.pop(require_user, None)
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert len(PdfReader(BytesIO(response.content)).pages) == 2
