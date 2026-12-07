from io import BytesIO

from docx import Document
from pptx import Presentation
from reportlab.pdfgen import canvas

from app.services.office_conversions import capabilities, pdf_to_office


def sample_pdf() -> bytes:
    output = BytesIO()
    pdf = canvas.Canvas(output)
    pdf.drawString(72, 720, "Documento de prueba")
    pdf.save()
    return output.getvalue()


def test_pdf_to_editable_word_and_visual_powerpoint():
    source = sample_pdf()
    word, name = pdf_to_office("pdf-to-word", source)
    assert name.endswith(".docx")
    assert "Documento de prueba" in " ".join(p.text for p in Document(BytesIO(word)).paragraphs)
    slides, name = pdf_to_office("pdf-to-powerpoint", source)
    assert name.endswith(".pptx")
    assert len(Presentation(BytesIO(slides)).slides) == 1
    assert len(Presentation(BytesIO(slides)).slides[0].shapes) == 1


def test_capabilities_reports_all_six_operations():
    result = capabilities()
    assert len(result["operations"]) == 6
