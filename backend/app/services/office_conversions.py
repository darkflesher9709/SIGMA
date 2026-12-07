"""Local, bounded Office/PDF conversions. Uploaded files never leave this machine."""

import os
import shutil
import subprocess
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

import pdfplumber
import pypdfium2 as pdfium
from docx import Document
from openpyxl import Workbook
from pptx import Presentation
from pptx.util import Inches

from app.services.pdf_tools import PdfToolError, open_pdf

OFFICE_INPUTS = {
    "word-to-pdf": (".doc", ".docx"),
    "excel-to-pdf": (".xls", ".xlsx"),
    "powerpoint-to-pdf": (".ppt", ".pptx"),
}
FILTERS = {"word-to-pdf": "writer_pdf_Export", "excel-to-pdf": "calc_pdf_Export", "powerpoint-to-pdf": "impress_pdf_Export"}


def libreoffice_path() -> Path | None:
    candidates = [os.getenv("LIBREOFFICE_PATH", ""), r"C:\Program Files\LibreOffice\program\soffice.exe", r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"]
    found = shutil.which("soffice")
    if found:
        candidates.append(found)
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    return None


def capabilities() -> dict:
    engine = libreoffice_path()
    return {"libreoffice": bool(engine), "libreoffice_path": str(engine) if engine else None,
            "operations": {name: bool(engine) for name in OFFICE_INPUTS} | {"pdf-to-word": True, "pdf-to-excel": True, "pdf-to-powerpoint": True},
            "limitations": ["PDF a Word: texto editable básico; sin OCR.", "PDF a Excel: requiere tablas detectables; sin OCR.", "PDF a PowerPoint: una imagen por página, sin elementos editables."]}


def _check_office(filename: str, data: bytes, operation: str) -> None:
    suffix = Path(filename).suffix.lower()
    if suffix not in OFFICE_INPUTS[operation]:
        raise PdfToolError("Formato Office no admitido para esta conversión.")
    if suffix in (".docx", ".xlsx", ".pptx"):
        if not data.startswith(b"PK"):
            raise PdfToolError("El archivo Office no tiene una estructura válida.")
        try:
            with ZipFile(BytesIO(data)) as archive:
                items = archive.infolist()
                if len(items) > 10000 or sum(item.file_size for item in items) > 250 * 1024 * 1024:
                    raise PdfToolError("El archivo Office excede los límites de seguridad.")
                expected = {".docx": "word/document.xml", ".xlsx": "xl/workbook.xml", ".pptx": "ppt/presentation.xml"}[suffix]
                if expected not in archive.namelist() or any(".." in Path(item.filename).parts for item in items):
                    raise PdfToolError("La estructura del archivo Office no es válida.")
        except (BadZipFile, ValueError, OSError) as exc:
            raise PdfToolError("El archivo Office está dañado.") from exc
    elif not data.startswith((b"\xd0\xcf\x11\xe0", b"PK")):
        raise PdfToolError("El archivo Office no tiene una firma válida.")


def office_to_pdf(operation: str, files: list[tuple[str, bytes]]) -> tuple[bytes, str]:
    engine = libreoffice_path()
    if not engine:
        raise PdfToolError("LibreOffice no está disponible. Configura LIBREOFFICE_PATH con la ruta local de soffice.exe.")
    if not 1 <= len(files) <= 20:
        raise PdfToolError("Selecciona entre 1 y 20 archivos.")
    results = []
    for index, (filename, data) in enumerate(files, 1):
        _check_office(filename, data, operation)
        with TemporaryDirectory(prefix="sigma-office-") as folder:
            root = Path(folder)
            source = root / f"entrada-{index}{Path(filename).suffix.lower()}"
            source.write_bytes(data)
            output = root / "salida"
            output.mkdir()
            profile = (root / "perfil").as_uri()
            try:
                subprocess.run([str(engine), f"-env:UserInstallation={profile}", "--headless", "--convert-to", f"pdf:{FILTERS[operation]}", "--outdir", str(output), str(source)], shell=False, check=True, timeout=int(os.getenv("OFFICE_CONVERSION_TIMEOUT_SECONDS", "120")), capture_output=True)
            except (subprocess.SubprocessError, OSError) as exc:
                raise PdfToolError("LibreOffice no pudo convertir este documento.") from exc
            result = output / f"{source.stem}.pdf"
            if not result.is_file() or result.stat().st_size == 0:
                raise PdfToolError("LibreOffice no generó un PDF válido.")
            pdf = result.read_bytes()
            open_pdf(pdf)
            results.append((f"convertido-{index}.pdf", pdf))
    if len(results) == 1:
        return results[0][1], results[0][0]
    stream = BytesIO()
    with ZipFile(stream, "w") as archive:
        for name, data in results:
            archive.writestr(name, data)
    return stream.getvalue(), "pdf-convertidos.zip"


def pdf_to_office(operation: str, data: bytes) -> tuple[bytes, str]:
    reader = open_pdf(data)
    output = BytesIO()
    if operation == "pdf-to-word":
        document = Document()
        count = 0
        for index, page in enumerate(reader.pages):
            if index:
                document.add_page_break()
            for line in (page.extract_text() or "").splitlines():
                if line.strip():
                    document.add_paragraph(line.strip())
                    count += 1
        if not count:
            raise PdfToolError("El PDF no contiene texto seleccionable. Se necesita OCR para documentos escaneados.")
        document.save(output)
        return output.getvalue(), "documento-editable.docx"
    if operation == "pdf-to-excel":
        workbook = Workbook()
        workbook.remove(workbook.active)
        found = 0
        with pdfplumber.open(BytesIO(data)) as pdf:
            for page_index, page in enumerate(pdf.pages, 1):
                for table_index, table in enumerate(page.extract_tables(), 1):
                    sheet = workbook.create_sheet(f"P{page_index} T{table_index}"[:31])
                    for row in table:
                        sheet.append([("'" + value if value and value[0] in "=+-@" else value) for value in row])
                    found += 1
        if not found:
            raise PdfToolError("No se detectaron tablas editables en este PDF.")
        workbook.save(output)
        return output.getvalue(), "tablas-extraidas.xlsx"
    presentation = Presentation()
    with pdfium.PdfDocument(data) as pdf:
        if len(pdf) > 40:
            raise PdfToolError("PDF a PowerPoint admite hasta 40 páginas por conversión.")
        for page in pdf:
            image = page.render(scale=1.5).to_pil()
            picture = BytesIO()
            image.save(picture, format="PNG")
            picture.seek(0)
            slide = presentation.slides.add_slide(presentation.slide_layouts[6])
            ratio = image.width / image.height
            width = min(Inches(10), int(Inches(7.5) * ratio))
            height = int(width / ratio)
            slide.shapes.add_picture(picture, int((Inches(10) - width) / 2), int((Inches(7.5) - height) / 2), width=width, height=height)
    presentation.save(output)
    return output.getvalue(), "paginas-visuales.pptx"
