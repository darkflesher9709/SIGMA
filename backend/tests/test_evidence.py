import io
import zipfile
from types import SimpleNamespace

import pytest
from docx import Document
from fastapi import FastAPI
from fastapi.testclient import TestClient
from openpyxl import Workbook
from PIL import Image
from pypdf import PdfReader
from reportlab.pdfgen import canvas

from app.api import evidence as evidence_api
from app.security.auth import require_user
from app.services import evidence, visit_reports


@pytest.fixture(autouse=True)
def private_storage(tmp_path, monkeypatch):
    monkeypatch.setattr(evidence, "ROOT", tmp_path)


def workbook(*rows):
    book = Workbook()
    sheet = book.active
    sheet.append(["No", "LISTADO EQUIPOS PUNTOS SIAC"])
    for row in rows:
        sheet.append(row)
    stream = io.BytesIO()
    book.save(stream)
    return stream.getvalue()


def image_bytes(color="blue"):
    stream = io.BytesIO()
    Image.new("RGB", (120, 70), color).save(stream, "JPEG")
    return stream.getvalue()


def pdf_bytes(pages=2, label="Planilla"):
    stream = io.BytesIO()
    pdf = canvas.Canvas(stream)
    for index in range(pages):
        pdf.drawString(20, 50, f"{label} {index + 1}")
        pdf.showPage()
    pdf.save()
    return stream.getvalue()


def report_template_bytes():
    document = Document()
    document.add_paragraph("Informe de visita · Punto SIAC ANTERIOR")
    table = document.add_table(rows=5, cols=6)
    table.cell(0, 0).text, table.cell(0, 1).text = "Lugar", "Punto SIAC ANTERIOR"
    table.cell(1, 0).text, table.cell(1, 1).text = "Fecha", "01/01/2020"
    table.cell(2, 0).text, table.cell(2, 1).text = "Asistentes", "Nombre"
    table.cell(3, 0).text, table.cell(3, 1).text = "Asistentes", "Persona antigua"
    table.cell(4, 0).text = "Compromisos"
    stream = io.BytesIO()
    document.save(stream)
    return stream.getvalue()


def test_visit_report_keeps_template_and_requires_reviewed_data():
    batch = evidence.create_batch("victoria")
    evidence.add_file(batch, "sheet", "maestro.xlsx", workbook((2, "2250588_USAQUEN")))
    evidence.add_file(batch, "attendance", "2. USAQUEN.pdf", pdf_bytes())
    with pytest.raises(evidence.EvidenceError, match="Word"):
        visit_reports.save_template(batch, "antiguo.doc", b"old")
    state = visit_reports.save_template(batch, "formato.docx", report_template_bytes())
    assert state["report_template"]["name"] == "formato.docx"
    result = Document(io.BytesIO(visit_reports.generate(batch, "2", "Punto SIAC USAQUEN", "09/12/2026", [{"name": "Persona de prueba", "role": "Enlace", "department": "Equipo"}])))
    assert "Punto SIAC USAQUEN" in result.paragraphs[0].text
    assert result.tables[0].cell(0, 1).text == "Punto SIAC USAQUEN"
    assert result.tables[0].cell(1, 1).text == "09/12/2026"
    assert result.tables[0].cell(3, 1).text == "Persona de prueba"
    assert result.tables[0].cell(3, 2).text == "Enlace"
    assert result.tables[0].cell(3, 4).text == "Equipo"
    assert len(result.inline_shapes) == 2
    hints = visit_reports.suggestions(batch, "2")
    assert hints["place"] == "Punto SIAC USAQUEN"


def test_equipment_format_fills_blank_photo_and_attendance_slots():
    template = Document()
    header = template.sections[0].header.add_table(rows=1, cols=1, width=template.sections[0].page_width)
    header.cell(0, 0).text = "Código: FOR-GD-040"
    table = template.add_table(rows=8, cols=6)
    for index, label in enumerate(("Lugar", "Fecha", "Tema", "Desarrollo", "Asistentes", "Asistentes", "", "Compromisos")):
        table.cell(index, 0).text = label
    table.cell(4, 1).text = "Nombre"
    table.cell(5, 1).text = "ASISTENCIA PDF"
    table.cell(6, 1).text = "ASISTENCIA PDF"
    development = table.cell(3, 1)
    for value in ("Objetivo:", "ANTIGUO", "Desarrollo:", "PLACA y LOCALIDAD", "Responsable anterior"):
        development.add_paragraph(value)
    template.add_paragraph("Registro fotográfico")
    template.add_paragraph()
    template.add_paragraph("Registro de asistencia.")
    template.add_paragraph()
    stream = io.BytesIO()
    template.save(stream)
    batch = evidence.create_batch("victoria")
    evidence.add_file(batch, "sheet", "maestro.xlsx", workbook((2, "2250588_USAQUEN")))
    evidence.add_file(batch, "photo", "2. USAQUEN.jpg", image_bytes())
    evidence.add_file(batch, "attendance", "2. USAQUEN.pdf", pdf_bytes(1))
    visit_reports.save_template(batch, "FORMATO DE EQUIPOS SIAC.docx", stream.getvalue())
    output = visit_reports.generate_automatic(batch, ["2"])
    result = Document(io.BytesIO(output))
    text = " ".join(paragraph.text for paragraph in result.tables[0].cell(3, 1).paragraphs)
    assert "2250588" in text and "USAQUEN" in text and "ANTIGUO" not in text
    assert len(result.inline_shapes) == 2
    assert all("ASISTENCIA PDF" not in result.tables[0].cell(index, 1).text for index in (5, 6))
    with zipfile.ZipFile(io.BytesIO(output)) as archive:
        assert b"ASISTENCIA PDF" not in archive.read("word/document.xml")


def test_visit_report_routes_require_owner_and_return_docx(monkeypatch):
    app = FastAPI()
    app.include_router(evidence_api.router)
    monkeypatch.setattr(evidence_api, "get_settings", lambda: SimpleNamespace(siac_evidence_enabled=True, siac_evidence_allowed_users="victoria", siac_knowledge_admin_username="admin", sigma_username="admin", siac_evidence_max_file_mb=25))
    app.dependency_overrides[require_user] = lambda: "victoria"
    with TestClient(app) as client:
        root = f"/api/v1/evidence/batches/{client.post('/api/v1/evidence/batches').json()['id']}"
        client.post(f"{root}/files", data={"kind": "sheet"}, files={"file": ("maestro.xlsx", workbook((2, "2250588_USAQUEN")))})
        client.post(f"{root}/files", data={"kind": "attendance"}, files={"file": ("2. USAQUEN.pdf", pdf_bytes())})
        assert client.post(f"{root}/report-template", files={"file": ("formato.docx", report_template_bytes())}).status_code == 200
        assert client.get(f"{root}/reports/2/suggestions").status_code == 200
        response = client.post(f"{root}/reports/2/docx", json={"place": "Punto SIAC USAQUEN", "date": "2026-12-09", "attendees": [{"name": "Persona de prueba"}]})
        assert response.status_code == 200
        assert Document(io.BytesIO(response.content)).tables[0].cell(3, 1).text == "Persona de prueba"
        app.dependency_overrides[require_user] = lambda: "intruso"
        assert client.get(f"{root}/reports/2/suggestions").status_code == 403
        assert client.post(f"{root}/reports/2/docx", json={"place": "Punto SIAC USAQUEN", "date": "2026-12-09", "attendees": [{"name": "Persona de prueba"}]}).status_code == 403


def test_exact_item_and_normalized_point():
    for filename in ["2. USAQUEN.jpg", "2_USAQUEN.png", "2-USAQUEN.pdf", "2. Usaquén (1).jpg"]:
        assert evidence.point_from_filename(filename) == ("2", "usaquen")
    assert evidence.point_from_filename("20. USAQUEN.pdf") != ("2", "usaquen")
    assert evidence.point_from_filename("2. USAQUEN_NORTE.jpg") == ("2", "usaquennorte")


def test_rows_leading_zero_missing_and_duplicates():
    rows, mapping = evidence.parse_sheet(workbook((2, "002250588_USAQUEN"), (None, None), (3, "123_OTRO"), (3, "123_OTRO"), (4, "SINPUNTO")))
    assert mapping["sheet"] == "Sheet"
    assert rows[0]["plate"] == "002250588"
    assert len(rows) == 4
    assert "Ítem duplicado" in rows[1]["issues"]
    assert "Ítem duplicado" in rows[2]["issues"]
    assert "Fila incompleta" in rows[3]["issues"]


def test_duplicate_and_blank_items_cannot_receive_ambiguous_links():
    batch = evidence.create_batch("victoria")
    evidence.add_file(batch, "sheet", "maestro.xlsx", workbook((9, "123_CIUDAD BOLIVAR 1"), (9, "456_CIUDAD BOLIVAR 2"), (None, "789_SEDE CENTRAL")))
    state = evidence.add_file(batch, "photo", "9. CIUDAD BOLIVAR.jpg", image_bytes())
    photo_id = next(file["id"] for file in state["files"] if file["kind"] == "photo")
    with pytest.raises(evidence.EvidenceError, match="Ítem repetido"):
        evidence.update_file(batch, photo_id, linked_item="9")
    evidence.update_file(batch, photo_id, linked_item="")
    state = evidence.summary(batch)
    assert len(state["unlinked"]) == 1
    assert all(not row["photos"] for row in state["rows"])


def test_invalid_files_and_statuses():
    batch = evidence.create_batch("victoria")
    with pytest.raises(evidence.EvidenceError):
        evidence.add_file(batch, "attendance", "2. TEST.pdf", b"invalid")
    with pytest.raises(evidence.EvidenceError):
        evidence.add_file(batch, "photo", "2. TEST.jpg", b"invalid")
    state = evidence.add_file(batch, "sheet", "listado.xlsx", workbook((2, "2250588_USAQUEN")))
    assert state["rows"][0]["status"] == "faltan ambos"
    state = evidence.add_file(batch, "photo", "2. USAQUEN.jpg", image_bytes())
    assert state["rows"][0]["status"] == "falta planilla"
    state = evidence.add_file(batch, "attendance", "20. USAQUEN.pdf", pdf_bytes())
    assert state["rows"][0]["status"] == "falta planilla"
    assert len(state["unlinked"]) == 1
    with pytest.raises(evidence.EvidenceError):
        evidence.export(batch, ["2"], "pdf")
    evidence.update_file(batch, state["unlinked"][0]["id"], linked_item="2")
    assert evidence.summary(batch)["rows"][0]["status"] == "completo"
    batch["files"][-1]["issue"] = "Revisar orientación"
    reviewed = evidence.summary(batch)["rows"][0]
    assert reviewed["status"] == "requiere revisión"
    assert any("Revisar orientación" in issue for issue in reviewed["issues"])


def test_multipage_rotation_and_exports():
    batch = evidence.create_batch("victoria")
    evidence.add_file(batch, "sheet", "listado.xlsx", workbook((2, "2250588_USAQUEN")))
    evidence.add_file(batch, "photo", "2. USAQUEN.jpg", image_bytes())
    state = evidence.add_file(batch, "attendance", "2-USAQUEN.pdf", pdf_bytes(2))
    attendance = next(file for file in state["files"] if file["kind"] == "attendance")
    evidence.update_file(batch, attendance["id"], rotation=90, page=0)
    assert evidence.summary(batch)["rows"][0]["attendance"][0]["rotations"] == [90, 0]
    progress = []
    pdf = evidence.export(batch, ["2"], "pdf", progress.append)
    assert len(PdfReader(io.BytesIO(pdf)).pages) == 3
    assert progress == sorted(progress) and progress[-1] == 1
    docx = Document(io.BytesIO(evidence.export(batch, ["2"], "docx")))
    assert "2250588" in " ".join(p.text for p in docx.paragraphs)
    assert len(docx.inline_shapes) == 3


def test_unify_selected_points_without_requiring_other_rows():
    batch = evidence.create_batch("victoria")
    evidence.add_file(batch, "sheet", "maestro.xlsx", workbook((1, "2250654_TEUSAQUILLO"), (2, "2250588_USAQUEN"), (3, "100_PENDIENTE")))
    for item, point in [(1, "TEUSAQUILLO"), (2, "USAQUEN")]:
        evidence.add_file(batch, "photo", f"{item}. {point}.jpg", image_bytes("blue" if item == 1 else "green"))
        evidence.add_file(batch, "attendance", f"{item}. {point}.pdf", pdf_bytes(1, point))
    state = evidence.summary(batch)
    assert [row["status"] for row in state["rows"]] == ["completo", "completo", "faltan ambos"]
    assert [(f["kind"], f["name"]) for f in state["rows"][0]["photos"] + state["rows"][0]["attendance"]] == [("photo", "1. TEUSAQUILLO.jpg"), ("attendance", "1. TEUSAQUILLO.pdf")]
    evidence.start_unify(batch, ["1", "2"])
    evidence.run_unify(batch["id"], "victoria")
    result = evidence.load_batch(batch["id"], "victoria")
    assert result["job"]["state"] == "ready"
    pdf_pages = PdfReader(evidence.output_file(result, "pdf")).pages
    assert len(pdf_pages) == 4
    assert all(float(page.mediabox.width) > float(page.mediabox.height) for page in pdf_pages)
    assert all("Proceso 1" in pdf_pages[index].extract_text() and "2250654" in pdf_pages[index].extract_text() for index in (0, 1))
    assert all("Proceso 2" in pdf_pages[index].extract_text() and "2250588" in pdf_pages[index].extract_text() for index in (2, 3))
    headings = [p.text for p in Document(evidence.output_file(result, "docx")).paragraphs if p.style.name.startswith("Heading")]
    assert len(headings) == 4
    assert all("2250654" in heading and "TEUSAQUILLO" in heading for heading in headings[:2])
    assert all("2250588" in heading and "USAQUEN" in heading for heading in headings[2:])


def test_authorization_and_download_isolation(monkeypatch):
    app = FastAPI()
    app.include_router(evidence_api.router)
    monkeypatch.setattr(evidence_api, "get_settings", lambda: SimpleNamespace(siac_evidence_enabled=True, siac_evidence_allowed_users="victoria", siac_knowledge_admin_username="admin", sigma_username="admin", siac_evidence_max_file_mb=25))
    app.dependency_overrides[require_user] = lambda: "victoria"
    with TestClient(app) as client:
        batch_id = client.post("/api/v1/evidence/batches").json()["id"]
        assert client.get("/api/v1/evidence/access").json()["allowed"]
        assert client.post(f"/api/v1/evidence/batches/{batch_id}/export/pdf", json={"items": ["2"]}).status_code == 422
        app.dependency_overrides[require_user] = lambda: "intruso"
        assert client.get("/api/v1/evidence/access").json()["allowed"] is False
        assert client.get(f"/api/v1/evidence/batches/{batch_id}").status_code == 403
        assert client.post(f"/api/v1/evidence/batches/{batch_id}/export/pdf", json={"items": ["2"]}).status_code == 403
        assert client.get(f"/api/v1/evidence/batches/{batch_id}/download/pdf").status_code == 403
        app.dependency_overrides[require_user] = lambda: "admin"
        assert client.get("/api/v1/evidence/access").json()["admin"]
        assert client.get(f"/api/v1/evidence/batches/{batch_id}").status_code == 403


def test_upload_preview_edit_and_download(monkeypatch):
    app = FastAPI()
    app.include_router(evidence_api.router)
    monkeypatch.setattr(evidence_api, "get_settings", lambda: SimpleNamespace(siac_evidence_enabled=True, siac_evidence_allowed_users="victoria", siac_knowledge_admin_username="admin", sigma_username="admin", siac_evidence_max_file_mb=25))
    app.dependency_overrides[require_user] = lambda: "victoria"
    with TestClient(app) as client:
        batch_id = client.post("/api/v1/evidence/batches").json()["id"]
        root = f"/api/v1/evidence/batches/{batch_id}"
        for kind, filename, content in [
            ("sheet", "inventario.xlsx", workbook((2, "2250588_USAQUEN"))),
            ("photo", "2. USAQUEN.jpg", image_bytes()),
            ("attendance", "2-USAQUEN.pdf", pdf_bytes(2)),
        ]:
            response = client.post(f"{root}/files", data={"kind": kind}, files={"file": (filename, content)})
            assert response.status_code == 200, response.text
        state = client.get(root).json()
        assert state["rows"][0]["status"] == "completo"
        photo = next(file for file in state["files"] if file["kind"] == "photo")
        assert client.get(f"{root}/files/{photo['id']}/preview").headers["content-type"] == "image/jpeg"
        assert client.get(f"{root}/download/pdf").status_code == 422
        assert client.post(f"{root}/unify", json={"items": ["2"]}).status_code == 200
        unified = client.get(root).json()
        assert unified["job"]["state"] == "ready" and unified["job"]["progress"] == 100
        assert client.get(f"{root}/download/pdf").headers["content-type"] == "application/pdf"
        assert client.get(f"{root}/download/docx").status_code == 200
        assert client.patch(f"{root}/files/{photo['id']}", json={"rotation": 90, "order": -1}).status_code == 200
        assert client.get(f"{root}/download/pdf").status_code == 422
        assert client.post(f"{root}/export/pdf", json={"items": ["2"]}).headers["content-type"] == "application/pdf"
        assert client.post(f"{root}/export/docx", json={"items": ["2"]}).status_code == 200
        assert client.delete(f"{root}/files/{photo['id']}").status_code == 200
        assert client.get(root).json()["rows"][0]["status"] == "faltan fotos"
        assert client.delete(root).status_code == 204
        assert client.get(root).status_code == 404


def test_replace_upload_confirms_new_file_and_preserves_old_on_error(monkeypatch):
    app = FastAPI()
    app.include_router(evidence_api.router)
    monkeypatch.setattr(evidence_api, "get_settings", lambda: SimpleNamespace(siac_evidence_enabled=True, siac_evidence_allowed_users="victoria", siac_knowledge_admin_username="admin", sigma_username="admin", siac_evidence_max_file_mb=25))
    app.dependency_overrides[require_user] = lambda: "victoria"
    with TestClient(app) as client:
        batch_id = client.post("/api/v1/evidence/batches").json()["id"]
        root = f"/api/v1/evidence/batches/{batch_id}"
        first = client.post(f"{root}/files", data={"kind": "sheet"}, files={"file": ("original.xlsx", workbook((2, "2250588_USAQUEN")))}).json()
        old_id = first["files"][0]["id"]
        bad = client.put(f"{root}/files/{old_id}", files={"file": ("nuevo.xlsx", b"incorrecto")})
        assert bad.status_code == 422
        assert client.get(root).json()["files"][0]["name"] == "original.xlsx"
        replaced = client.put(f"{root}/files/{old_id}", files={"file": ("nuevo.xlsx", workbook((3, "123_OTRO")))})
        assert replaced.status_code == 200, replaced.text
        assert replaced.json()["files"][0]["name"] == "nuevo.xlsx"
        assert replaced.json()["rows"][0]["item"] == "3"
        assert not (evidence.ROOT / batch_id / old_id).exists()
        assert client.put(f"{root}/files/{old_id}", files={"file": ("otro.xlsx", workbook((4, "123_OTRO")))}).status_code == 422
        app.dependency_overrides[require_user] = lambda: "intruso"
        new_id = replaced.json()["files"][0]["id"]
        assert client.put(f"{root}/files/{new_id}", files={"file": ("otro.xlsx", workbook((4, "123_OTRO")))}).status_code == 403


def test_four_evidences_create_one_word_report_for_selected_points(monkeypatch):
    monkeypatch.setattr(visit_reports, "convert_report_pdf", lambda batch: False)
    template = Document()
    template.add_paragraph("Punto SIAC ANTERIOR")
    table = template.add_table(rows=5, cols=6)
    table.cell(0, 0).text, table.cell(0, 1).text = "Lugar", "Punto SIAC ANTERIOR"
    table.cell(1, 0).text, table.cell(1, 1).text = "Fecha", "01/01/2020"
    table.cell(2, 0).text, table.cell(2, 1).text = "Asistentes", "Nombre"
    table.cell(3, 0).text, table.cell(3, 1).text = "Asistentes", "Nombre anterior"
    table.cell(4, 0).text = "Compromisos"
    stream = io.BytesIO()
    template.save(stream)

    batch = evidence.create_batch("victoria")
    evidence.add_file(batch, "sheet", "maestro.xlsx", workbook((1, "111_TEUSAQUILLO"), (2, "222_USAQUEN")))
    for item, point in ((1, "TEUSAQUILLO"), (2, "USAQUEN")):
        evidence.add_file(batch, "photo", f"{item}. {point}.jpg", image_bytes("blue" if item == 1 else "green"))
        evidence.add_file(batch, "attendance", f"{item}. {point}.pdf", pdf_bytes(1, point))
    visit_reports.save_template(batch, "formato.docx", stream.getvalue())
    evidence.start_unify(batch, ["1", "2"])
    evidence.run_unify(batch["id"], "victoria")
    result = evidence.load_batch(batch["id"], "victoria")
    assert result["job"]["state"] == "partial"
    assert result["job"]["progress"] == 99
    assert result["job"]["report_ready"] is True
    report = Document(evidence.output_file(result, "report"))
    assert len(report.tables) == 2
    assert len(report.inline_shapes) == 4
    assert [table.cell(0, 1).text for table in report.tables] == ["Punto SIAC TEUSAQUILLO", "Punto SIAC USAQUEN"]
    assert all("PENDIENTE" in table.cell(1, 1).text for table in report.tables)
    assert all("Nombre anterior" not in table.cell(3, 1).text for table in report.tables)


def test_locality_sheet_matches_exact_names_and_keeps_duplicate_plates():
    book = Workbook()
    sheet = book.active
    sheet.append(["LOCALIDADES DE EQUIPOS", "PLACA DE EQUIPO "])
    sheet.append(["ENGATIVA", "2250637"])
    sheet.append(["SUPERCADE ENGATIVA", "2250510"])
    sheet.append(["TEUSAQUILLO", "2250654"])
    sheet.append(["RAFAEL URIBE URIBE", "2250654"])
    stream = io.BytesIO()
    book.save(stream)
    batch = evidence.create_batch("victoria")
    evidence.add_file(batch, "sheet", "entrega.xlsx", stream.getvalue())
    evidence.add_file(batch, "photo", "ENGATIVÁ(1).jpg", image_bytes())
    state = evidence.add_file(batch, "attendance", "EC ENGATIVÁ.pdf", pdf_bytes())
    engativa = next(row for row in state["rows"] if row["point"] == "ENGATIVA")
    supercade = next(row for row in state["rows"] if row["point"] == "SUPERCADE ENGATIVA")
    assert engativa["plate"] == "2250637" and engativa["status"] == "completo"
    assert not supercade["photos"] and not supercade["attendance"]
    assert len(state["rows"]) == 4
    assert all("Placa repetida" in row["warnings"][0] for row in state["rows"] if row["plate"] == "2250654")


def test_institutional_review_is_private_and_invalidates_previous_output(monkeypatch):
    template = Document()
    table = template.add_table(rows=4, cols=2)
    for index, label in enumerate(("Lugar", "Fecha", "Asistentes", "Asistentes")):
        table.cell(index, 0).text = label
    table.cell(2, 1).text = "Nombre"
    stream = io.BytesIO()
    template.save(stream)
    monkeypatch.setattr(visit_reports, "_is_institutional", lambda document: True)
    batch = evidence.create_batch("victoria")
    evidence.add_file(batch, "sheet", "maestro.xlsx", workbook((2, "2250588_USAQUEN")))
    evidence.add_file(batch, "photo", "2. USAQUEN.jpg", image_bytes())
    evidence.add_file(batch, "attendance", "2. USAQUEN.pdf", pdf_bytes(1))
    visit_reports.save_template(batch, "formato.docx", stream.getvalue())
    evidence.start_unify(batch, ["2"])
    evidence.run_unify(batch["id"], "victoria")
    batch = evidence.load_batch(batch["id"], "victoria")
    assert batch["job"]["state"] in {"ready", "partial"}
    review = {"place": "Sede confirmada", "date": "2026-12-10", "topic": "Entrega", "responsible": "Persona confirmada", "attendees": []}
    saved = visit_reports.save_review(batch, "2", review)
    assert saved["job"]["state"] == "idle"
    assert saved["report_reviews"]["2"]["responsible"] == "Persona confirmada"
    with pytest.raises(evidence.EvidenceError):
        evidence.output_file(batch, "report")
    with pytest.raises(PermissionError):
        evidence.load_batch(batch["id"], "otro usuario")


def test_institutional_batch_exports_separate_reports_in_zip(monkeypatch):
    template = Document()
    table = template.add_table(rows=4, cols=2)
    for index, label in enumerate(("Lugar", "Fecha", "Asistentes", "Asistentes")):
        table.cell(index, 0).text = label
    table.cell(2, 1).text = "Nombre"
    stream = io.BytesIO()
    template.save(stream)
    monkeypatch.setattr(visit_reports, "_is_institutional", lambda document: True)

    def separate_report(batch, items):
        document = Document()
        document.add_paragraph(f"Punto {items[0]}")
        output = io.BytesIO()
        document.save(output)
        return output.getvalue()

    def convert(batch, source, target):
        target.write_bytes(pdf_bytes(1, source.stem))
        return True

    monkeypatch.setattr(visit_reports, "generate_automatic", separate_report)
    monkeypatch.setattr(visit_reports, "convert_report_pdf", convert)
    batch = evidence.create_batch("victoria")
    evidence.add_file(batch, "sheet", "maestro.xlsx", workbook((1, "111_TEUSAQUILLO"), (2, "222_USAQUEN")))
    for item, point in ((1, "TEUSAQUILLO"), (2, "USAQUEN")):
        evidence.add_file(batch, "photo", f"{item}. {point}.jpg", image_bytes("blue" if item == 1 else "green"))
        evidence.add_file(batch, "attendance", f"{item}. {point}.pdf", pdf_bytes(1, point))
    visit_reports.save_template(batch, "formato.docx", stream.getvalue())
    evidence.start_unify(batch, ["1", "2"])
    evidence.run_unify(batch["id"], "victoria")
    result = evidence.load_batch(batch["id"], "victoria")
    assert result["job"]["state"] == "ready" and result["job"]["report_zip_ready"]
    with zipfile.ZipFile(evidence.output_file(result, "report-zip")) as archive:
        names = archive.namelist()
        assert len(names) == 4
        assert sum(name.endswith(".docx") for name in names) == 2
        assert sum(name.endswith(".pdf") for name in names) == 2
        assert {Document(io.BytesIO(archive.read(name))).paragraphs[0].text for name in names if name.endswith(".docx")} == {"Punto 1", "Punto 2"}
