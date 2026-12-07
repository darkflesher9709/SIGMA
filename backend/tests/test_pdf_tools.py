from io import BytesIO
from zipfile import ZipFile

import pypdfium2 as pdfium
import pytest
from PIL import Image, ImageChops
from pypdf import PdfReader
from reportlab.pdfgen import canvas

from app.services.pdf_tools import (
    PdfToolError,
    compress_pdf,
    extract_pages,
    images_to_pdf,
    merge_pdfs,
    pdf_to_images,
    protect_pdf,
    rotate_pages,
    sign_pdf_visually,
    unlock_pdf,
)


def sample_pdf(label: str) -> bytes:
    output = BytesIO()
    document = canvas.Canvas(output)
    document.drawString(72, 720, label)
    document.showPage()
    document.save()
    return output.getvalue()


def test_merge_extract_and_rotate():
    joined = merge_pdfs([sample_pdf("Primera"), sample_pdf("Segunda")])
    assert len(PdfReader(BytesIO(joined)).pages) == 2
    extracted = extract_pages(joined, "2")
    assert "Segunda" in PdfReader(BytesIO(extracted)).pages[0].extract_text()
    rotated = rotate_pages(extracted, 90)
    assert PdfReader(BytesIO(rotated)).pages[0].rotation == 90
    with pytest.raises(PdfToolError):
        extract_pages(joined, "3")


def test_protect_and_unlock():
    source = sample_pdf("Confidencial")
    protected = protect_pdf(source, "clave-segura-123")
    assert PdfReader(BytesIO(protected)).is_encrypted
    with pytest.raises(PdfToolError):
        unlock_pdf(protected, "incorrecta")
    unlocked = unlock_pdf(protected, "clave-segura-123")
    assert not PdfReader(BytesIO(unlocked)).is_encrypted
    assert "Confidencial" in PdfReader(BytesIO(unlocked)).pages[0].extract_text()


def test_optimization_and_image_conversion():
    source = sample_pdf("Página de prueba")
    optimized = compress_pdf(source)
    assert len(PdfReader(BytesIO(optimized)).pages) == 1
    images_zip = pdf_to_images(source)
    with ZipFile(BytesIO(images_zip)) as archive:
        assert archive.namelist() == ["pagina-001.png"]
        png = archive.read("pagina-001.png")
    image = Image.open(BytesIO(png))
    assert image.width > 0 and image.height > 0
    reconstructed = images_to_pdf([png])
    assert len(PdfReader(BytesIO(reconstructed)).pages) == 1


def test_visible_signature_changes_rendered_page_and_validates_location():
    source = sample_pdf("Documento de prueba")
    image_stream = BytesIO()
    Image.new("RGBA", (240, 80), (185, 45, 70, 255)).save(image_stream, "PNG")
    signed = sign_pdf_visually(source, image_stream.getvalue(), 1, "abajo-derecha", 55)
    assert not PdfReader(BytesIO(signed)).is_encrypted
    before = pdfium.PdfDocument(source)[0].render(scale=1).to_pil().convert("RGB")
    after = pdfium.PdfDocument(signed)[0].render(scale=1).to_pil().convert("RGB")
    assert ImageChops.difference(before, after).getbbox() is not None
    with pytest.raises(PdfToolError):
        sign_pdf_visually(source, image_stream.getvalue(), 2, "abajo-derecha", 55)
