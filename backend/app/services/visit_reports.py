"""Fill a reviewed visit report from a Word template and linked attendance scans."""

from __future__ import annotations

import copy
import io
import re
from datetime import datetime
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION_START
from docx.shared import Inches
from pypdf import PdfReader

from app.services import evidence


def save_template(batch: dict, filename: str, data: bytes) -> dict:
    evidence._ensure_editable(batch)
    if Path(filename).suffix.lower() != ".docx":
        raise evidence.EvidenceError("Guarda el Word antiguo como .docx antes de subirlo")
    if not data.startswith(b"PK\x03\x04"):
        raise evidence.EvidenceError("El archivo Word no es válido")
    try:
        document = Document(io.BytesIO(data))
        labels = {row.cells[0].text.strip().casefold() for table in document.tables for row in table.rows if row.cells}
        if not {"lugar", "fecha", "asistentes"}.issubset(labels):
            raise evidence.EvidenceError("El formato Word debe contener Lugar, Fecha y Asistentes en una tabla")
    except evidence.EvidenceError:
        raise
    except Exception as exc:
        raise evidence.EvidenceError("No se pudo abrir el formato Word") from exc
    path = evidence._path(batch["id"])
    temporary = path / "report-template.tmp"
    temporary.write_bytes(data)
    temporary.replace(path / "report-template.docx")
    batch["report_template"] = {"name": Path(filename).name[:180], "bytes": len(data)}
    evidence._invalidate_output(batch)
    evidence._save(batch)
    return evidence.summary(batch)


def remove_template(batch: dict) -> dict:
    evidence._ensure_editable(batch)
    (evidence._path(batch["id"]) / "report-template.docx").unlink(missing_ok=True)
    batch.pop("report_template", None)
    evidence._invalidate_output(batch)
    evidence._save(batch)
    return evidence.summary(batch)


def suggestions(batch: dict, item: str) -> dict:
    rows = [row for row in evidence.summary(batch)["rows"] if row["item"] == item]
    if len(rows) != 1 or not rows[0]["attendance"]:
        raise evidence.EvidenceError("Selecciona un punto con planilla de asistencia asociada")
    names: list[str] = []
    date = ""
    warnings: list[str] = []
    for file in rows[0]["attendance"][:3]:
        path = evidence._path(batch["id"]) / file["id"]
        text = "\n".join(page.extract_text() or "" for page in PdfReader(path).pages[:2])
        if text.strip():
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            marker = next((i for i, line in enumerate(lines) if "nombres y apellidos" in line.casefold()), -1)
            if marker >= 0:
                names.extend(line for line in lines[marker + 1:marker + 31] if _possible_name(line))
        else:
            try:
                from rapidocr import RapidOCR

                engine = RapidOCR()
                image = evidence.render_pdf_page(path, 0, file["rotations"][0])
                for angle in (0, 90, 270):
                    candidate = image.rotate(angle, expand=True)
                    result = engine(candidate)
                    words = list(zip(result.txts if result.txts is not None else [], result.boxes if result.boxes is not None else [], strict=False))
                    header = next(((value, box) for value, box in words if "nombres y apellidos" in value.casefold()), None)
                    if not header:
                        continue
                    text = "\n".join(value for value, _ in words)
                    header_x = float(header[1][:, 0].mean())
                    header_y = float(header[1][:, 1].mean())
                    for value, box in words:
                        x, y = float(box[:, 0].mean()), float(box[:, 1].mean())
                        if header_y + 16 < y < candidate.height * 0.85 and abs(x - header_x) < candidate.width * 0.09 and _possible_name(value):
                            names.append(value.strip())
                    break
                image.close()
                warnings.append("La escritura manual se leyó por OCR; verifica cada nombre contra la planilla original.")
            except ImportError:
                warnings.append("El OCR local no está instalado; revisa la planilla e ingresa los asistentes manualmente.")
            except (OSError, RuntimeError, TypeError, ValueError):
                warnings.append("No se pudo leer esta planilla automáticamente; revisa e ingresa los asistentes manualmente.")
        if not date:
            date_line = next((line for line in text.splitlines() if "fecha y hora" in line.casefold()), "")
            match = re.search(r"\b(\d{1,2})[/-](\d{1,2})[/-](20\d{2})\b", date_line)
            if match:
                try:
                    date = datetime.strptime(match.group(), "%d/%m/%Y" if "/" in match.group() else "%d-%m-%Y").strftime("%Y-%m-%d")
                except ValueError:
                    pass
    unique = list(dict.fromkeys(names))[:30]
    if not unique:
        warnings.append("No se pudieron identificar asistentes con seguridad. Abre la planilla y escríbelos manualmente.")
    return {"place": f"Punto SIAC {rows[0]['point']}", "date": date, "attendees": [{"name": value, "uncertain": True} for value in unique], "warnings": warnings}


def _possible_name(value: str) -> bool:
    value = value.strip()
    return 5 <= len(value) <= 100 and sum(char.isalpha() for char in value) >= 5 and not any(char.isdigit() for char in value) and not any(word in value.casefold() for word in ("nombre", "apellido", "dependencia", "firma", "fecha", "teléfono", "correo"))


def _set_cell(cell, value: str) -> None:
    paragraph = cell.paragraphs[0]
    if paragraph.runs:
        paragraph.runs[0].text = value
        for run in paragraph.runs[1:]:
            run.text = ""
    else:
        paragraph.add_run(value)
    for extra in cell.paragraphs[1:]:
        for run in extra.runs:
            run.text = ""


def _replace_text(document: Document, old: str, new: str) -> None:
    if not old or old == new:
        return
    paragraphs = list(document.paragraphs)
    seen = set()
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                if id(cell._tc) not in seen:
                    paragraphs.extend(cell.paragraphs)
                    seen.add(id(cell._tc))
    for paragraph in paragraphs:
        if old in paragraph.text:
            value = paragraph.text.replace(old, new)
            if paragraph.runs:
                paragraph.runs[0].text = value
                for run in paragraph.runs[1:]:
                    run.text = ""


def _fill_table(document: Document, place: str, date: str, attendees: list[dict]) -> None:
    table = next((table for table in document.tables if any(row.cells and row.cells[0].text.strip().casefold() == "asistentes" for row in table.rows)), None)
    if table is None:
        raise evidence.EvidenceError("El formato Word no contiene la tabla de asistentes")
    labels = [row.cells[0].text.strip().casefold() for row in table.rows]
    place_row = labels.index("lugar")
    date_row = labels.index("fecha")
    header_row = next((i for i, row in enumerate(table.rows) if labels[i] == "asistentes" and any("nombre" in cell.text.casefold() for cell in row.cells)), None)
    if header_row is None:
        raise evidence.EvidenceError("La tabla de asistentes necesita una fila con Nombre")
    end_row = next((i for i in range(header_row + 1, len(labels)) if labels[i] != "asistentes"), len(labels))
    if end_row == header_row + 1:
        raise evidence.EvidenceError("El formato Word no tiene filas para asistentes")
    source_place = table.rows[place_row].cells[1].text.strip()
    old_point = source_place.removeprefix("Punto SIAC ").strip()
    new_point = place.removeprefix("Punto SIAC ").strip()
    _replace_text(document, old_point, new_point)
    _set_cell(table.rows[place_row].cells[1], place)
    _set_cell(table.rows[date_row].cells[1], date)
    available = end_row - header_row - 1
    for _ in range(max(0, len(attendees) - available)):
        clone = copy.deepcopy(table.rows[end_row - 1]._tr)
        table.rows[end_row]._tr.addprevious(clone)
        end_row += 1
    for index in range(max(available, len(attendees))):
        row = table.rows[header_row + 1 + index]
        person = attendees[index] if index < len(attendees) else {"name": "", "role": "", "department": ""}
        _set_cell(row.cells[1], person["name"])
        _set_cell(row.cells[2], person["role"])
        _set_cell(row.cells[4], person["department"])


def generate(batch: dict, item: str, place: str, date: str, attendees: list[dict]) -> bytes:
    rows = [row for row in evidence.summary(batch)["rows"] if row["item"] == item]
    if len(rows) != 1 or not rows[0]["attendance"]:
        raise evidence.EvidenceError("Selecciona un punto con planilla de asistencia asociada")
    template_path = evidence._path(batch["id"]) / "report-template.docx"
    if not template_path.is_file():
        raise evidence.EvidenceError("Sube primero el formato Word .docx")
    document = Document(template_path)
    _fill_table(document, place, date, attendees)
    section = document.add_section(WD_SECTION_START.NEW_PAGE)
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width, section.page_height = Inches(11.69), Inches(8.27)
    section.top_margin = section.bottom_margin = section.left_margin = section.right_margin = Inches(0.4)
    first = True
    for file in rows[0]["attendance"]:
        for page, rotation in enumerate(file["rotations"]):
            if not first:
                document.add_page_break()
            first = False
            document.add_heading(f"Planilla de asistencia · Ítem {item} · {place}", 2)
            image = evidence.render_pdf_page(evidence._path(batch["id"]) / file["id"], page, rotation)
            width = min(10.7, 6.2 * image.width / image.height)
            stream = io.BytesIO()
            image.save(stream, format="PNG")
            image.close()
            stream.seek(0)
            document.add_picture(stream, width=Inches(width))
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


def _fill_automatic(document: Document, row: dict, hints: dict) -> None:
    place = hints["place"]
    date = hints["date"] or "PENDIENTE DE CONFIRMAR"
    attendees = [
        {"name": f"{person['name']} (POR CONFIRMAR)", "role": "", "department": ""}
        for person in hints["attendees"]
    ] or [{"name": "PENDIENTE DE TRANSCRIPCIÓN", "role": "", "department": ""}]
    _fill_table(document, place, date, attendees)
    table = document.tables[0]
    for entry in table.rows:
        label = entry.cells[0].text.strip().casefold()
        if label == "tema":
            _set_cell(entry.cells[1], f"Registro de evidencias de equipos · Placa {row['plate']}")
        elif label == "desarrollo":
            _set_cell(entry.cells[1], f"Punto: {row['point']}. Ítem: {row['item']}. Placa: {row['plate']}. Se anexan {len(row['photos'])} fotografía(s) y {len(row['attendance'])} planilla(s) de asistencia. La descripción de la visita requiere revisión humana.")
        elif label == "compromisos" or "reuni" in label or label.startswith("elabor"):
            seen = set()
            for cell in entry.cells[1:]:
                if id(cell._tc) not in seen:
                    _set_cell(cell, "PENDIENTE DE REVISIÓN" if label == "compromisos" else "")
                    seen.add(id(cell._tc))
    document.add_paragraph("SIAC IA: los nombres y la fecha sugeridos automáticamente requieren verificación contra la planilla original.")


def _append_evidence(document: Document, batch: dict, row: dict) -> None:
    section = document.add_section(WD_SECTION_START.NEW_PAGE)
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width, section.page_height = Inches(11.69), Inches(8.27)
    section.top_margin = section.bottom_margin = section.left_margin = section.right_margin = Inches(0.4)
    root = evidence._path(batch["id"])
    def pages():
        for file in row["photos"]:
            yield f"Fotografía · Ítem {row['item']} · Placa {row['plate']}", evidence.render_photo(root / file["id"], file.get("rotation", 0))
        for file in row["attendance"]:
            for page, rotation in enumerate(file["rotations"]):
                yield f"Planilla de asistencia · Ítem {row['item']} · página {page + 1}", evidence.render_pdf_page(root / file["id"], page, rotation)

    for index, (title, image) in enumerate(pages()):
        if index:
            document.add_page_break()
        document.add_heading(title, 2)
        ratio = min(10.7 / image.width, 6.2 / image.height)
        stream = io.BytesIO()
        image.save(stream, format="PNG")
        image.close()
        stream.seek(0)
        document.add_picture(stream, width=Inches(image.width * ratio))


def generate_automatic(batch: dict, items: list[str]) -> bytes:
    rows = evidence._selected_rows(batch, items)
    template_path = evidence._path(batch["id"]) / "report-template.docx"
    if not template_path.is_file():
        raise evidence.EvidenceError("Sube primero el formato Word .docx")
    document = Document(template_path)
    original = Document(template_path)
    for index, row in enumerate(rows):
        hints = suggestions(batch, row["item"])
        if index:
            portrait = document.add_section(WD_SECTION_START.NEW_PAGE)
            portrait.orientation = original.sections[0].orientation
            portrait.page_width = original.sections[0].page_width
            portrait.page_height = original.sections[0].page_height
            portrait.top_margin = original.sections[0].top_margin
            portrait.bottom_margin = original.sections[0].bottom_margin
            portrait.left_margin = original.sections[0].left_margin
            portrait.right_margin = original.sections[0].right_margin
            point_document = Document(template_path)
            _fill_automatic(point_document, row, hints)
            for element in point_document.element.body:
                if not element.tag.endswith("sectPr"):
                    document.element.body.insert(-1, copy.deepcopy(element))
        else:
            _fill_automatic(document, row, hints)
        _append_evidence(document, batch, row)
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()
