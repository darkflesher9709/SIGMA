"""Operaciones PDF locales, sin almacenamiento persistente ni proveedores externos."""

from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

import pikepdf
import pypdfium2 as pdfium
from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader, PdfWriter
from reportlab.lib.colors import Color
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

MAX_FILE_BYTES = 25 * 1024 * 1024
MAX_TOTAL_BYTES = 100 * 1024 * 1024
MAX_PAGES = 200


class PdfToolError(ValueError):
    pass


def open_pdf(data: bytes, password: str = "") -> PdfReader:
    if not data[:1024].lstrip().startswith(b"%PDF-"):
        raise PdfToolError("El archivo no tiene una firma PDF válida.")
    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted and reader.decrypt(password) == 0:
            raise PdfToolError("El PDF está protegido. Introduce la contraseña correcta.")
        if len(reader.pages) == 0 or len(reader.pages) > MAX_PAGES:
            raise PdfToolError(f"El PDF debe tener entre 1 y {MAX_PAGES} páginas.")
        return reader
    except PdfToolError:
        raise
    except Exception as exc:
        raise PdfToolError("No se pudo leer el PDF. Comprueba que no esté dañado.") from exc


def _write(writer: PdfWriter) -> bytes:
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def merge_pdfs(files: list[bytes]) -> bytes:
    if len(files) < 2:
        raise PdfToolError("Selecciona al menos dos archivos PDF.")
    writer = PdfWriter()
    total_pages = 0
    for data in files:
        reader = open_pdf(data)
        total_pages += len(reader.pages)
        if total_pages > MAX_PAGES:
            raise PdfToolError(f"El resultado no puede superar {MAX_PAGES} páginas.")
        for page in reader.pages:
            writer.add_page(page)
    return _write(writer)


def parse_page_selection(selection: str, count: int) -> list[int]:
    if not selection.strip():
        raise PdfToolError("Indica las páginas que quieres extraer, por ejemplo 1-3,5.")
    pages: list[int] = []
    for part in selection.split(","):
        bits = part.strip().split("-")
        if len(bits) not in (1, 2) or not all(bit.isdigit() for bit in bits):
            raise PdfToolError("Usa páginas separadas por comas o rangos como 1-3,5.")
        start = int(bits[0])
        end = int(bits[-1])
        if start < 1 or end > count or end < start:
            raise PdfToolError(f"Las páginas deben estar entre 1 y {count}.")
        pages.extend(range(start - 1, end))
    if len(pages) > MAX_PAGES or len(set(pages)) != len(pages):
        raise PdfToolError("La selección contiene páginas repetidas o excede el límite.")
    return pages


def extract_pages(data: bytes, selection: str) -> bytes:
    reader = open_pdf(data)
    writer = PdfWriter()
    for index in parse_page_selection(selection, len(reader.pages)):
        writer.add_page(reader.pages[index])
    return _write(writer)


def split_pdf(data: bytes) -> bytes:
    reader = open_pdf(data)
    output = BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for index, page in enumerate(reader.pages, 1):
            writer = PdfWriter()
            writer.add_page(page)
            archive.writestr(f"pagina-{index:03d}.pdf", _write(writer))
    return output.getvalue()


def remove_pages(data: bytes, selection: str) -> bytes:
    reader = open_pdf(data)
    excluded = set(parse_page_selection(selection, len(reader.pages)))
    if len(excluded) == len(reader.pages):
        raise PdfToolError("Debes conservar al menos una página.")
    writer = PdfWriter()
    for index, page in enumerate(reader.pages):
        if index not in excluded:
            writer.add_page(page)
    return _write(writer)


def reorder_pages(data: bytes, selection: str) -> bytes:
    reader = open_pdf(data)
    order = parse_page_selection(selection, len(reader.pages))
    if len(order) != len(reader.pages):
        raise PdfToolError("Indica todas las páginas una sola vez en el orden deseado.")
    writer = PdfWriter()
    for index in order:
        writer.add_page(reader.pages[index])
    return _write(writer)


def watermark_pdf(data: bytes, label: str) -> bytes:
    if not label.strip() or len(label) > 80:
        raise PdfToolError("Escribe un texto de marca de agua de 1 a 80 caracteres.")
    reader = open_pdf(data)
    writer = PdfWriter()
    for source in reader.pages:
        page = writer.add_page(source)
        width = float(page.mediabox.width)
        height = float(page.mediabox.height)
        overlay = BytesIO()
        drawing = canvas.Canvas(overlay, pagesize=(width, height))
        drawing.saveState()
        drawing.translate(width / 2, height / 2)
        drawing.rotate(35)
        drawing.setFillColor(Color(0.35, 0.45, 0.58, alpha=0.25))
        drawing.setFont("Helvetica-Bold", min(52, max(20, width / max(len(label) * 0.5, 1))))
        drawing.drawCentredString(0, 0, label)
        drawing.restoreState()
        drawing.save()
        overlay.seek(0)
        page.merge_page(PdfReader(overlay).pages[0])
    return _write(writer)


def sign_pdf_visually(data: bytes, signature_data: bytes, page_number: int, position: str, width_mm: int) -> bytes:
    """Add a visible signature image, without claiming certificate-based signing."""
    reader = open_pdf(data)
    if not 1 <= page_number <= len(reader.pages):
        raise PdfToolError(f"Elige una página entre 1 y {len(reader.pages)}.")
    if position not in {"abajo-derecha", "abajo-izquierda", "arriba-derecha", "arriba-izquierda"}:
        raise PdfToolError("Posición de firma no admitida.")
    if not 25 <= width_mm <= 100:
        raise PdfToolError("El ancho de la firma debe estar entre 25 y 100 mm.")
    fields = reader.get_fields() or {}
    if any(field.get("/FT") == "/Sig" for field in fields.values()):
        raise PdfToolError("El documento ya contiene una firma digital; modificarlo podría invalidarla.")
    try:
        signature = Image.open(BytesIO(signature_data))
        signature.load()
        if signature.width * signature.height > 10_000_000:
            raise PdfToolError("La imagen de firma supera 10 megapíxeles.")
        if signature.getbbox() is None:
            raise PdfToolError("La imagen de firma está vacía.")
        signature = signature.convert("RGBA")
        if signature.getchannel("A").getbbox() is None:
            raise PdfToolError("Dibuja o carga una firma visible.")
        writer = PdfWriter()
        for index, source in enumerate(reader.pages, 1):
            page = writer.add_page(source)
            if index != page_number:
                continue
            page_width = float(page.mediabox.width)
            page_height = float(page.mediabox.height)
            margin = 24.0
            draw_width = min(width_mm * 72 / 25.4, page_width - 2 * margin)
            draw_height = min(draw_width * signature.height / signature.width, page_height / 3)
            x = margin if position.endswith("izquierda") else page_width - margin - draw_width
            y = margin if position.startswith("abajo") else page_height - margin - draw_height
            overlay = BytesIO()
            drawing = canvas.Canvas(overlay, pagesize=(page_width, page_height))
            drawing.drawImage(ImageReader(signature), x, y, width=draw_width, height=draw_height, mask="auto", preserveAspectRatio=True)
            drawing.save()
            overlay.seek(0)
            page.merge_page(PdfReader(overlay).pages[0])
        return _write(writer)
    except PdfToolError:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise PdfToolError("No se pudo leer la imagen de firma.") from exc


def rotate_pages(data: bytes, degrees: int) -> bytes:
    if degrees not in (90, 180, 270):
        raise PdfToolError("La rotación debe ser de 90, 180 o 270 grados.")
    reader = open_pdf(data)
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page.rotate(degrees))
    return _write(writer)


def compress_pdf(data: bytes) -> bytes:
    open_pdf(data)
    output = BytesIO()
    try:
        with pikepdf.Pdf.open(BytesIO(data)) as pdf:
            pdf.save(output, compress_streams=True, object_stream_mode=pikepdf.ObjectStreamMode.generate)
    except Exception as exc:
        raise PdfToolError("No se pudo optimizar este PDF.") from exc
    result = output.getvalue()
    return result if len(result) < len(data) else data


def protect_pdf(data: bytes, password: str) -> bytes:
    if len(password) < 8:
        raise PdfToolError("La contraseña nueva debe tener al menos ocho caracteres.")
    reader = open_pdf(data)
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    writer.encrypt(password, algorithm="AES-256")
    return _write(writer)


def unlock_pdf(data: bytes, password: str) -> bytes:
    if not password:
        raise PdfToolError("Introduce la contraseña del PDF.")
    reader = open_pdf(data, password)
    if not reader.is_encrypted:
        raise PdfToolError("El PDF no está protegido con contraseña.")
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    return _write(writer)


def images_to_pdf(images: list[bytes]) -> bytes:
    if not images or len(images) > MAX_PAGES:
        raise PdfToolError(f"Selecciona entre 1 y {MAX_PAGES} imágenes.")
    converted: list[Image.Image] = []
    try:
        for data in images:
            image = Image.open(BytesIO(data))
            image.load()
            if image.width * image.height > 40_000_000:
                raise PdfToolError("Una imagen supera el límite de 40 megapíxeles.")
            converted.append(image.convert("RGB"))
        output = BytesIO()
        converted[0].save(output, format="PDF", save_all=True, append_images=converted[1:])
        return output.getvalue()
    except (UnidentifiedImageError, OSError) as exc:
        raise PdfToolError("Una de las imágenes no se pudo leer.") from exc
    finally:
        for image in converted:
            image.close()


def pdf_to_images(data: bytes, image_format: str = "PNG") -> bytes:
    if image_format not in ("PNG", "JPEG"):
        raise PdfToolError("Formato de imagen no admitido.")
    reader = open_pdf(data)
    if len(reader.pages) > 40:
        raise PdfToolError("La conversión a imágenes admite hasta 40 páginas por operación.")
    output = BytesIO()
    try:
        document = pdfium.PdfDocument(data)
        with ZipFile(output, "w", ZIP_DEFLATED) as archive:
            for index in range(len(document)):
                page = document[index]
                image = page.render(scale=1.5).to_pil()
                image_stream = BytesIO()
                image.save(image_stream, format=image_format, quality=85 if image_format == "JPEG" else None)
                extension = "jpg" if image_format == "JPEG" else "png"
                archive.writestr(f"pagina-{index + 1:03d}.{extension}", image_stream.getvalue())
                image.close()
                page.close()
        document.close()
    except Exception as exc:
        raise PdfToolError("No se pudieron renderizar las páginas.") from exc
    return output.getvalue()


def pdf_to_text(data: bytes) -> bytes:
    reader = open_pdf(data)
    content = []
    for index, page in enumerate(reader.pages, 1):
        content.append(f"--- Página {index} ---\n{page.extract_text() or ''}")
    return "\n\n".join(content).encode("utf-8-sig")
