"""Fill a reviewed visit report from a Word template and linked attendance scans."""

from __future__ import annotations

import copy
import io
import os
import re
import shutil
import subprocess
from datetime import datetime
from itertools import chain
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION_START
from docx.shared import Inches
from PIL import Image, ImageOps
from pypdf import PdfReader

from app.services import evidence


def save_template(batch: dict, filename: str, data: bytes) -> dict:
    evidence._ensure_editable(batch)
    suffix = Path(filename).suffix.lower()
    if suffix == ".doc":
        data = _convert_legacy_doc(batch, data)
    elif suffix != ".docx":
        raise evidence.EvidenceError("El formato Word debe ser .doc o .docx")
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
    batch["report_template"] = {"name": Path(filename).name[:180], "bytes": len(data), "institutional": _is_institutional(document)}
    evidence._invalidate_output(batch)
    evidence._save(batch)
    return evidence.summary(batch)


def _convert_legacy_doc(batch: dict, data: bytes) -> bytes:
    if not data.startswith(b"\xd0\xcf\x11\xe0"):
        raise evidence.EvidenceError("El archivo .doc no es un documento Word válido")
    folder = evidence._path(batch["id"])
    folder.mkdir(parents=True, exist_ok=True)
    source, target = folder / "template-conversion.doc", folder / "template-conversion.docx"
    source.write_bytes(data)
    try:
        office = shutil.which("soffice")
        if office:
            command = [office, "-env:UserInstallation=file:///tmp/siac-office-" + batch["id"], "--headless", "--convert-to", "docx", "--outdir", str(folder), str(source)]
        elif os.name == "nt" and shutil.which("powershell"):
            quoted_source = str(source).replace("'", "''")
            quoted_target = str(target).replace("'", "''")
            script = f"$ErrorActionPreference='Stop'; $word=New-Object -ComObject Word.Application; $word.Visible=$false; $word.DisplayAlerts=0; try {{ $doc=$word.Documents.Open('{quoted_source}',$false,$true); $doc.SaveAs2('{quoted_target}',16); $doc.Close($false) }} finally {{ $word.Quit() }}"
            command = ["powershell", "-NoProfile", "-NonInteractive", "-Command", script]
        else:
            raise evidence.EvidenceError("Este servidor no puede convertir archivos .doc antiguos. Abre el formato en Word o LibreOffice, guarda una copia .docx y sube esa copia. Instalar Word en tu computador no cambia el servidor.")
        result = subprocess.run(command, capture_output=True, timeout=60, check=False)
        if result.returncode or not target.is_file():
            raise evidence.EvidenceError("No se pudo convertir el .doc localmente. Guarda una copia .docx en Word y súbela")
        return target.read_bytes()
    except subprocess.TimeoutExpired as exc:
        raise evidence.EvidenceError("La conversión del Word tardó demasiado; prueba con una copia .docx") from exc
    finally:
        source.unlink(missing_ok=True)
        target.unlink(missing_ok=True)


def remove_template(batch: dict) -> dict:
    evidence._ensure_editable(batch)
    (evidence._path(batch["id"]) / "report-template.docx").unlink(missing_ok=True)
    batch.pop("report_template", None)
    evidence._invalidate_output(batch)
    evidence._save(batch)
    return evidence.summary(batch)


def save_review(batch: dict, item: str, review: dict) -> dict:
    evidence._ensure_editable(batch)
    if not batch.get("report_template", {}).get("institutional"):
        raise evidence.EvidenceError("Carga primero el formato institucional FOR-GD-040")
    matches = [row for row in evidence.summary(batch)["rows"] if row["item"] == item and row["attendance"]]
    if len(matches) != 1:
        raise evidence.EvidenceError("Selecciona un punto único con planilla de asistencia")
    batch.setdefault("report_reviews", {})[item] = review
    evidence._invalidate_output(batch, clear_reviews=False)
    evidence._save(batch)
    return evidence.summary(batch)


def suggestions(batch: dict, item: str) -> dict:
    rows = [row for row in evidence.summary(batch)["rows"] if row["item"] == item]
    if len(rows) != 1 or not rows[0]["attendance"]:
        raise evidence.EvidenceError("Selecciona un punto con planilla de asistencia asociada")
    names: list[str] = []
    date = ""
    text = ""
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
                    header = next(((value, box) for value, box in words if "nombres y" in value.casefold() and "ap" in value.casefold()), None)
                    if not header:
                        continue
                    text = "\n".join(value for value, _ in words)
                    header_x = float(header[1][:, 0].mean())
                    header_y = float(header[1][:, 1].mean())
                    date_candidates = []
                    for value, box in words:
                        x, y = float(box[:, 0].mean()), float(box[:, 1].mean())
                        found_date = re.search(r"\b\d{1,2}\s*[/.-]\s*\d{1,2}\s*[/.-]\s*20\d{2}\b", value)
                        if found_date and candidate.height * 0.15 < y < candidate.height * 0.30:
                            date_candidates.append((y, found_date.group().replace(" ", "")))
                        if header_y + 16 < y < candidate.height * 0.85 and abs(x - header_x) < candidate.width * 0.09 and _possible_name(value):
                            names.append(value.strip())
                    if date_candidates:
                        suggested_date = max(date_candidates)[1].replace(".", "/").replace("-", "/")
                        try:
                            date = datetime.strptime(suggested_date, "%d/%m/%Y").strftime("%Y-%m-%d")
                            warnings.append("La fecha se sugirió por la posición en el escaneo; confírmala contra el campo Fecha y hora.")
                        except ValueError:
                            pass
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
    return {"place": f"Punto SIAC {rows[0]['point']}", "date": date, "topic": "", "responsible": "", "attendees": [{"name": value, "uncertain": True} for value in unique], "warnings": warnings}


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


def _set_paragraph(paragraph, value: str) -> None:
    if paragraph.runs:
        paragraph.runs[0].text = value
        paragraph.runs[0].font.highlight_color = None
        for run in paragraph.runs[1:]:
            run.text = ""
            run.font.highlight_color = None
    else:
        paragraph.add_run(value)


def _fill_development(cell, row: dict, responsible: str) -> None:
    paragraphs = cell.paragraphs
    objective = next((i for i, paragraph in enumerate(paragraphs) if evidence.normalize(paragraph.text) == "objetivo"), None)
    development = next((i for i, paragraph in enumerate(paragraphs) if evidence.normalize(paragraph.text) == "desarrollo"), None)
    if objective is None or development is None:
        raise evidence.EvidenceError("La plantilla no contiene Objetivo y Desarrollo en los lugares esperados")
    if objective + 1 >= len(paragraphs) or development + 2 >= len(paragraphs):
        raise evidence.EvidenceError("La plantilla no tiene espacio para el texto de entrega y responsable en Desarrollo")
    for index in range(objective + 1, len(paragraphs)):
        if index != development:
            _set_paragraph(paragraphs[index], "")
    _set_paragraph(paragraphs[objective + 1], f"Documentar la jornada de entrega de equipo de cómputo en el punto SIAC {row['point']}.")
    _set_paragraph(paragraphs[development + 1], f"En el marco de la entrega del equipo de cómputo con placa No. {row['plate']} en el punto SIAC {row['point']}, se anexan el registro fotográfico y la planilla de asistencia. La entrega y sus detalles requieren validación humana.")
    _set_paragraph(paragraphs[development + 2], f"Responsable de la jornada: {responsible or 'PENDIENTE DE VERIFICAR EN PLANILLA'}. Esta persona no se asigna como autora del acta.")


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
    if any("ASISTENCIA PDF" in cell.text for row in table.rows[header_row + 1:] for cell in row.cells):
        end_row = next((i for i in range(header_row + 1, len(labels)) if not any(cell.text.strip() for cell in table.rows[i].cells) or labels[i] not in {"", "asistentes"}), len(labels))
    if end_row == header_row + 1:
        raise evidence.EvidenceError("El formato Word no tiene filas para asistentes")
    source_place = table.rows[place_row].cells[1].text.strip()
    old_point = source_place.removeprefix("Punto SIAC ").strip()
    new_point = place.removeprefix("Punto SIAC ").strip()
    if not _is_institutional(document):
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
    for node in table._tbl.xpath('.//w:t'):
        if node.text and node.text.strip().casefold() == "asistencia pdf":
            node.text = ""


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


def _fill_automatic(document: Document, row: dict, hints: dict, review: dict | None = None) -> None:
    institutional = _is_institutional(document)
    review = review or {}
    place = review.get("place") or (f"PENDIENTE: validar lugar de {row['point']} en planilla" if institutional else hints["place"])
    confirmed_date = review.get("date", "")
    suggested_date = hints["date"]
    if confirmed_date:
        date = datetime.strptime(confirmed_date, "%Y-%m-%d").strftime("%d/%m/%Y")
    elif suggested_date and institutional:
        date = f"{datetime.strptime(suggested_date, '%Y-%m-%d').strftime('%d/%m/%Y')} (POR CONFIRMAR)"
    else:
        date = suggested_date or "PENDIENTE DE CONFIRMAR"
    attendees = review.get("attendees") or [
        {"name": f"{person['name']} (POR CONFIRMAR)", "role": "", "department": ""}
        for person in hints["attendees"]
    ] or [{"name": "PENDIENTE DE TRANSCRIPCIÓN", "role": "", "department": ""}]
    _fill_table(document, place, date, attendees)
    table = document.tables[0]
    for entry in table.rows:
        label = entry.cells[0].text.strip().casefold()
        if label == "tema":
            _set_cell(entry.cells[1], review.get("topic") or ("PENDIENTE: confirmar tema de la planilla" if institutional else f"Registro de evidencias de equipos · Placa {row['plate']}"))
        elif label == "desarrollo":
            if institutional:
                _fill_development(entry.cells[1], row, review.get("responsible", ""))
            else:
                _set_cell(entry.cells[1], f"Punto: {row['point']}. Ítem: {row['item']}. Placa: {row['plate']}. Se anexan {len(row['photos'])} fotografía(s) y {len(row['attendance'])} planilla(s) de asistencia. La descripción de la visita requiere revisión humana.")
        elif label == "compromisos" or "reuni" in label or label.startswith("elabor"):
            seen = set()
            for cell in entry.cells[1:]:
                if id(cell._tc) not in seen:
                    _set_cell(cell, "PENDIENTE DE REVISIÓN" if label == "compromisos" else "")
                    seen.add(id(cell._tc))
    draft_note = "BORRADOR SIAC IA: verifica lugar, fecha, tema, asistentes, responsable y placa; aprueba el texto institucional antes de usar el acta."
    if institutional:
        development = next((entry.cells[1] for entry in table.rows if entry.cells[0].text.strip().casefold() == "desarrollo"), None)
        if development is not None:
            paragraphs = development.paragraphs
            heading = next((index for index, paragraph in enumerate(paragraphs) if evidence.normalize(paragraph.text) == "desarrollo"), None)
            if heading is not None and heading + 3 < len(paragraphs):
                _set_paragraph(paragraphs[heading + 3], draft_note)
            else:
                document.add_paragraph(draft_note)
        else:
            document.add_paragraph(draft_note)
    else:
        document.add_paragraph(draft_note)
    if institutional:
        used_images = {node.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id") for node in document.element.body.xpath('.//*[local-name()="imagedata"]')}
        for rid, relationship in list(document.part.rels.items()):
            if relationship.reltype.endswith("/image") and rid not in used_images and not relationship.is_external:
                blank = io.BytesIO()
                Image.new("RGB", (300, 100), "white").save(blank, format="JPEG" if relationship.target_part.content_type == "image/jpeg" else "PNG")
                relationship.target_part._blob = blank.getvalue()


def _is_institutional(document: Document) -> bool:
    header = document.sections[0].header
    return any("forgd040" in evidence.normalize(cell.text) for table in header.tables for row in table.rows for cell in row.cells)


def _replace_institutional_images(document: Document, batch: dict, row: dict) -> None:
    root = evidence._path(batch["id"])
    if not row["photos"] or not row["attendance"]:
        raise evidence.EvidenceError("Faltan fotografía o planilla para completar los anexos")
    photo = evidence.render_photo(root / row["photos"][0]["id"], row["photos"][0].get("rotation", 0))
    attendance_file = row["attendance"][0]
    attendance = evidence.render_pdf_page(root / attendance_file["id"], 0, attendance_file["rotations"][0])
    images = {"registrofotografico": photo, "registrodeasistencia": attendance}
    section = ""
    replaced = set()
    relation = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
    try:
        if not document.element.body.xpath('.//*[local-name()="imagedata"]'):
            _insert_images_in_empty_slots(document, images)
            return
        for paragraph in document.paragraphs:
            normalized = evidence.normalize(paragraph.text)
            if "registrofotogr" in normalized:
                section = "registrofotografico"
            elif "registrodeasistencia" in normalized:
                section = "registrodeasistencia"
                paragraph.paragraph_format.page_break_before = True
                paragraph.paragraph_format.keep_with_next = True
            for node in paragraph._p.xpath('.//*[local-name()="imagedata"]'):
                if section not in images or section in replaced:
                    continue
                rid = node.get(relation)
                part = document.part.related_parts.get(rid)
                if part is None:
                    continue
                if section == "registrodeasistencia":
                    shape = node.getparent()
                    shape.set("style", re.sub(r"width:[^;]+;height:[^;]+", "width:510pt;height:396pt", shape.get("style", "")))
                target_size = (1200, 676) if section == "registrofotografico" else (1600, 1243)
                source = images[section].convert("RGB")
                fitted = ImageOps.contain(source, target_size)
                canvas = Image.new("RGB", target_size, "white")
                canvas.paste(fitted, ((target_size[0] - fitted.width) // 2, (target_size[1] - fitted.height) // 2))
                stream = io.BytesIO()
                canvas.save(stream, format="JPEG" if part.content_type == "image/jpeg" else "PNG", quality=92)
                part._blob = stream.getvalue()
                replaced.add(section)
        if replaced != set(images):
            raise evidence.EvidenceError("La plantilla no contiene los dos anexos de imagen esperados")
        for row_cells in document.tables[0].rows:
            if row_cells.cells[0].text.strip().casefold().startswith("elabor"):
                for cell in row_cells.cells[1:]:
                    for node in cell._tc.xpath('.//*[local-name()="imagedata"]'):
                        part = document.part.related_parts.get(node.get(relation))
                        if part and part.content_type == "image/jpeg":
                            blank = io.BytesIO()
                            Image.new("RGB", (300, 100), "white").save(blank, format="JPEG")
                            part._blob = blank.getvalue()
    finally:
        photo.close()
        attendance.close()


def _insert_images_in_empty_slots(document: Document, images: dict[str, Image.Image]) -> None:
    """Fill the blank annex spaces of the SIAC equipment format."""
    slots = {}
    for index, paragraph in enumerate(document.paragraphs):
        normalized = evidence.normalize(paragraph.text)
        key = "registrofotografico" if "registrofotogr" in normalized else "registrodeasistencia" if "registrodeasistencia" in normalized else None
        if key:
            slots[key] = next((candidate for candidate in document.paragraphs[index + 1:] if not candidate.text.strip()), None)
    if any(slots.get(key) is None for key in images):
        raise evidence.EvidenceError("El formato de equipos SIAC no tiene espacios para la foto y la planilla")
    for key, maximum in (("registrofotografico", (6.3, 4.2)), ("registrodeasistencia", (6.3, 7.2))):
        image = images[key]
        ratio = min(maximum[0] / image.width, maximum[1] / image.height)
        stream = io.BytesIO()
        image.save(stream, format="PNG")
        stream.seek(0)
        slot = slots[key]
        slot.add_run().add_picture(stream, width=Inches(image.width * ratio), height=Inches(image.height * ratio))
    while document.paragraphs and not document.paragraphs[-1].text.strip() and not document.paragraphs[-1]._p.xpath('.//w:drawing | .//w:pict'):
        trailing = document.paragraphs[-1]._p
        trailing.getparent().remove(trailing)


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


def _append_extra_institutional_evidence(document: Document, batch: dict, row: dict) -> None:
    """Keep the first photo and page in their template slots; add the rest without loss."""
    root = evidence._path(batch["id"])

    def extras():
        for index, file in enumerate(row["photos"][1:], start=2):
            yield f"Registro fotográfico (continuación · imagen {index})", evidence.render_photo(root / file["id"], file.get("rotation", 0))
        first = row["attendance"][0]
        for page in range(1, len(first["rotations"])):
            yield f"Registro de asistencia (continuación · página {page + 1})", evidence.render_pdf_page(root / first["id"], page, first["rotations"][page])
        for file in row["attendance"][1:]:
            for page, rotation in enumerate(file["rotations"]):
                yield f"Registro de asistencia (continuación · {file['name']} · página {page + 1})", evidence.render_pdf_page(root / file["id"], page, rotation)

    remaining = iter(extras())
    first = next(remaining, None)
    if first is None:
        return
    section = document.add_section(WD_SECTION_START.NEW_PAGE)
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width, section.page_height = Inches(11.69), Inches(8.27)
    section.top_margin = section.bottom_margin = section.left_margin = section.right_margin = Inches(0.4)
    for index, (title, image) in enumerate(chain((first,), remaining)):
        if index:
            document.add_page_break()
        document.add_heading(title, 2)
        ratio = min(10.5 / image.width, 6.3 / image.height)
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
    if _is_institutional(document) and len(rows) > 1:
        raise evidence.EvidenceError("El formato FOR-GD-040 se genera por un punto a la vez mientras se revisa cada acta")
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
            _fill_automatic(point_document, row, hints, batch.get("report_reviews", {}).get(row["item"]))
            for element in point_document.element.body:
                if not element.tag.endswith("sectPr"):
                    document.element.body.insert(-1, copy.deepcopy(element))
        else:
            _fill_automatic(document, row, hints, batch.get("report_reviews", {}).get(row["item"]))
        if _is_institutional(document):
            _replace_institutional_images(document, batch, row)
            _append_extra_institutional_evidence(document, batch, row)
        else:
            _append_evidence(document, batch, row)
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


def convert_report_pdf(batch: dict, source: Path | None = None, target: Path | None = None) -> bool:
    folder = evidence._path(batch["id"])
    source = source or folder / "report.docx"
    target = target or source.with_suffix(".pdf")
    if not source.is_file():
        return False
    target.unlink(missing_ok=True)
    office = shutil.which("soffice")
    if office:
        command = [office, "-env:UserInstallation=file:///tmp/siac-report-" + batch["id"], "--headless", "--convert-to", "pdf", "--outdir", str(source.parent), str(source)]
    elif os.name == "nt" and shutil.which("powershell"):
        quoted_source = str(source).replace("'", "''")
        quoted_target = str(target).replace("'", "''")
        script = f"$ErrorActionPreference='Stop'; $word=New-Object -ComObject Word.Application; $word.Visible=$false; $word.DisplayAlerts=0; try {{ $doc=$word.Documents.Open('{quoted_source}',$false,$true); $doc.SaveAs2('{quoted_target}',17); $doc.Close($false) }} finally {{ $word.Quit() }}"
        command = ["powershell", "-NoProfile", "-NonInteractive", "-Command", script]
    else:
        return False
    try:
        result = subprocess.run(command, capture_output=True, timeout=90, check=False)
    except subprocess.TimeoutExpired:
        return False
    if result.returncode or not target.is_file() or not target.read_bytes().startswith(b"%PDF-"):
        target.unlink(missing_ok=True)
        return False
    return bool(PdfReader(target).pages)
