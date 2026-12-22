"""Local, per-user staging and consolidation of equipment-delivery evidence."""

from __future__ import annotations

import copy
import hashlib
import io
import json
import re
import shutil
import time
import unicodedata
import uuid
import zipfile
from collections.abc import Callable
from pathlib import Path

import pypdfium2 as pdfium
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.shared import Inches
from openpyxl import load_workbook
from PIL import Image, ImageOps, UnidentifiedImageError
from pypdf import PdfReader
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from app.core.config import get_settings

_storage_dir = get_settings().siac_evidence_storage_dir
ROOT = Path(_storage_dir).expanduser() if _storage_dir else Path(__file__).resolve().parents[2] / "private" / "evidence_batches"
PHOTO_EXT = {".jpg", ".jpeg", ".png", ".webp"}
PDF_EXT = {".pdf"}
XLSX_EXT = {".xlsx"}
ALLOWED = {"sheet": XLSX_EXT, "photo": PHOTO_EXT, "attendance": PDF_EXT}


class EvidenceError(ValueError):
    pass


def normalize(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    return "".join(char for char in text.casefold() if char.isalnum() and not unicodedata.combining(char))


def point_from_filename(filename: str) -> tuple[str, str] | None:
    stem = Path(filename).stem
    stem = re.sub(r"\s*\(\d+\)$", "", stem).strip()
    match = re.fullmatch(r"(\d+)[.\s_\-]+(.+)", stem)
    if not match:
        return None
    return str(int(match.group(1))), normalize(match.group(2))


def locality_from_filename(filename: str, kind: str, strip_copy: bool = False) -> str:
    stem = Path(filename).stem.strip()
    if kind == "attendance":
        stem = re.sub(r"^EC[\s._-]+", "", stem, flags=re.IGNORECASE)
    if strip_copy and kind == "photo":
        stem = re.sub(r"\s*\(\d+\)$", "", stem).strip()
    return normalize(stem)


def split_plate_point(value: object) -> tuple[str, str]:
    text = str(value or "").strip()
    if "_" not in text:
        return text, ""
    plate, point = text.split("_", 1)
    return plate.strip(), point.strip()


def _scan_rotation(image: Image.Image) -> tuple[int, bool]:
    """Use long horizontal form rules and content position; flag uncertain scans."""
    image = image.convert("L")
    image.thumbnail((440, 440))
    def measures(candidate: Image.Image) -> tuple[float, int]:
        binary = candidate.point(lambda value: 1 if value < 165 else 0)
        pixels = list(binary.getdata())
        rows = [sum(pixels[y * binary.width:(y + 1) * binary.width]) for y in range(binary.height)]
        strong = sum(sorted(rows, reverse=True)[:max(5, binary.height // 25)]) / max(5, binary.height // 25) / binary.width
        half = sum(rows[:binary.height // 2]) - sum(rows[binary.height // 2:])
        return strong, half
    upright, _ = measures(image)
    sideways, _ = measures(image.rotate(90, expand=True))
    if max(upright, sideways) < 0.12 or min(upright, sideways) * 1.35 > max(upright, sideways):
        return 0, True
    if sideways > upright:
        _, top90 = measures(image.rotate(90, expand=True))
        return (90 if top90 >= 0 else 270), abs(top90) < image.width * image.height * 0.005
    _, top0 = measures(image)
    return 0, top0 < image.width * image.height * 0.005


def _path(batch_id: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}", batch_id):
        raise EvidenceError("Lote inválido")
    return ROOT / batch_id


def _save(batch: dict) -> None:
    path = _path(batch["id"])
    path.mkdir(parents=True, exist_ok=True)
    temp = path / "metadata.tmp"
    temp.write_text(json.dumps(batch, ensure_ascii=False), encoding="utf-8")
    temp.replace(path / "metadata.json")


def cleanup() -> None:
    if not ROOT.exists():
        return
    max_age = max(1, get_settings().siac_evidence_ttl_hours) * 3600
    for path in ROOT.iterdir():
        if path.is_dir() and time.time() - path.stat().st_mtime > max_age:
            shutil.rmtree(path, ignore_errors=True)


def create_batch(owner: str) -> dict:
    cleanup()
    batch = {"id": uuid.uuid4().hex, "owner": owner, "created": time.time(), "files": [], "rows": [], "sheet_mapping": None}
    _save(batch)
    return batch


def load_batch(batch_id: str, owner: str) -> dict:
    path = _path(batch_id)
    try:
        batch = json.loads((path / "metadata.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise EvidenceError("El lote no existe o venció") from exc
    if batch.get("owner") != owner:
        raise PermissionError("No tienes acceso a este lote")
    if time.time() - batch.get("created", 0) > max(1, get_settings().siac_evidence_ttl_hours) * 3600:
        shutil.rmtree(path, ignore_errors=True)
        raise EvidenceError("El lote venció")
    job = batch.get("job", {})
    if job.get("state") == "processing" and time.time() - job.get("started", 0) > 3600:
        batch["job"] = {"state": "error", "progress": 0, "message": "La unificación se interrumpió; vuelve a intentarlo.", "items": []}
        _save(batch)
    return batch


def delete_batch(batch_id: str, owner: str) -> None:
    batch = load_batch(batch_id, owner)
    _ensure_editable(batch)
    shutil.rmtree(_path(batch_id))


def _ensure_editable(batch: dict) -> None:
    if batch.get("job", {}).get("state") == "processing":
        raise EvidenceError("Espera a que termine la unificación")


def _invalidate_output(batch: dict, *, clear_reviews: bool = True) -> None:
    _ensure_editable(batch)
    for kind in ("pdf", "docx"):
        (_path(batch["id"]) / f"unified.{kind}").unlink(missing_ok=True)
    (_path(batch["id"]) / "report.docx").unlink(missing_ok=True)
    (_path(batch["id"]) / "report.pdf").unlink(missing_ok=True)
    (_path(batch["id"]) / "report-archive.zip").unlink(missing_ok=True)
    shutil.rmtree(_path(batch["id"]) / "reports", ignore_errors=True)
    if clear_reviews:
        batch.pop("report_reviews", None)
    batch["job"] = {"state": "idle", "progress": 0, "message": "", "items": []}


def _validate(kind: str, filename: str, data: bytes) -> dict:
    ext = Path(filename).suffix.lower()
    if kind not in ALLOWED or ext not in ALLOWED[kind]:
        raise EvidenceError("Formato no admitido para esta zona")
    if kind == "sheet":
        if not data.startswith(b"PK\x03\x04"):
            raise EvidenceError("El Excel no es válido")
        try:
            workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            sheets = workbook.sheetnames
            workbook.close()
        except Exception as exc:
            raise EvidenceError("No se pudo abrir el Excel") from exc
        return {"sheets": sheets}
    if kind == "attendance":
        if not data.startswith(b"%PDF-"):
            raise EvidenceError("El PDF no es válido")
        try:
            reader = PdfReader(io.BytesIO(data), strict=True)
            if reader.is_encrypted or not reader.pages:
                raise EvidenceError("PDF protegido o vacío")
            count = len(reader.pages)
            text_pages = [bool(page.extract_text().strip()) for page in reader.pages]
        except EvidenceError:
            raise
        except Exception as exc:
            raise EvidenceError("No se pudo abrir el PDF") from exc
        rotations, review_pages = [], []
        if any(not has_text for has_text in text_pages):
            pdf = pdfium.PdfDocument(data)
            try:
                for index, has_text in enumerate(text_pages):
                    if has_text:
                        rotations.append(0)
                        continue
                    angle, uncertain = _scan_rotation(pdf[index].render(scale=0.7).to_pil())
                    rotations.append(angle)
                    if uncertain:
                        review_pages.append(index)
            finally:
                pdf.close()
        else:
            rotations = [0] * count
        return {"pages": count, "rotations": rotations, "review_pages": review_pages}
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.verify()
        with Image.open(io.BytesIO(data)) as image:
            width, height = image.size
            if width * height > 60_000_000:
                raise EvidenceError("Imagen demasiado grande")
    except EvidenceError:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise EvidenceError("No se pudo abrir la imagen") from exc
    return {"width": width, "height": height, "rotation": 0}


def parse_sheet(data: bytes, mapping: dict | None = None) -> tuple[list[dict], dict]:
    workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    try:
        if mapping:
            sheet = workbook[mapping["sheet"]]
            header_row = int(mapping["header_row"])
            item_col = int(mapping["item_col"])
            combined_col = int(mapping.get("combined_col") or 0)
            plate_col = int(mapping.get("plate_col") or 0)
            point_col = int(mapping.get("point_col") or 0)
        else:
            found = None
            for candidate in workbook:
                for row in candidate.iter_rows(min_row=1, max_row=min(candidate.max_row, 30), values_only=False):
                    labels = [normalize(cell.value) for cell in row]
                    item = next((i + 1 for i, label in enumerate(labels) if label in {"no", "numero", "item", "n"}), 0)
                    combined = next((i + 1 for i, label in enumerate(labels) if "listadoequipos" in label or ("placa" in label and "punto" in label)), 0)
                    plate = next((i + 1 for i, label in enumerate(labels) if label == "placa" or label.startswith("placadeequipo")), 0)
                    point = next((i + 1 for i, label in enumerate(labels) if label in {"punto", "puntosiac"} or label.startswith("localidadesdeequipos")), 0)
                    if (item and (combined or (plate and point))) or (plate and point):
                        found = (candidate, row[0].row, item, combined, plate, point)
                        break
                if found:
                    break
            if not found:
                raise EvidenceError("No se detectaron columnas. Selecciona hoja y columnas manualmente.")
            sheet, header_row, item_col, combined_col, plate_col, point_col = found
        effective = {"sheet": sheet.title, "header_row": header_row, "item_col": item_col, "combined_col": combined_col, "plate_col": plate_col, "point_col": point_col}
        rows: list[dict] = []
        seen: set[str] = set()
        for source_row, cells in enumerate(sheet.iter_rows(min_row=header_row + 1, values_only=False), start=header_row + 1):
            values = tuple(cell.value for cell in cells)
            if all(value is None or str(value).strip() == "" for value in values):
                continue
            def cell(column: int, row_values: tuple = values) -> object:
                return row_values[column - 1] if 0 < column <= len(row_values) else ""
            raw_item = str(cell(item_col) or "").strip() if item_col else ""
            if not item_col:
                item = str(source_row)
            elif re.fullmatch(r"\d+(?:\.0)?", raw_item):
                item = str(int(float(raw_item)))
            else:
                item = raw_item
            if combined_col:
                plate, point = split_plate_point(cell(combined_col))
            else:
                plate, point = str(cell(plate_col) or "").strip(), str(cell(point_col) or "").strip()
                if 0 < plate_col <= len(cells) and isinstance(cells[plate_col - 1].value, (int, float)):
                    number_format = cells[plate_col - 1].number_format
                    if re.fullmatch(r"0+", number_format):
                        plate = plate.zfill(len(number_format))
            issues = []
            if not item or not item.isdigit() or not plate or not point:
                issues.append("Fila incompleta")
            if item and item in seen:
                issues.append("Ítem duplicado")
            seen.add(item)
            rows.append({"item": item, "plate": plate, "point": point, "issues": issues, "source_row": source_row})
        counts: dict[str, int] = {}
        for row in rows:
            counts[row["item"]] = counts.get(row["item"], 0) + 1
        for row in rows:
            if row["item"] and counts[row["item"]] > 1 and "Ítem duplicado" not in row["issues"]:
                row["issues"].append("Ítem duplicado")
        point_counts: dict[str, int] = {}
        plate_counts: dict[str, int] = {}
        for row in rows:
            point_counts[normalize(row["point"])] = point_counts.get(normalize(row["point"]), 0) + 1
            plate_counts[row["plate"]] = plate_counts.get(row["plate"], 0) + 1
        for row in rows:
            if point_counts[normalize(row["point"])] > 1:
                row["issues"].append("Localidad repetida: requiere asociación manual")
            row["warnings"] = ["Placa repetida en distintas localidades"] if plate_counts[row["plate"]] > 1 else []
        return rows, effective
    finally:
        workbook.close()


def add_file(batch: dict, kind: str, filename: str, data: bytes) -> dict:
    _ensure_editable(batch)
    settings = get_settings()
    limit = max(1, settings.siac_evidence_max_file_mb) * 1024 * 1024
    total_limit = max(1, settings.siac_evidence_max_batch_mb) * 1024 * 1024
    if len(data) > limit or sum(f["bytes"] for f in batch["files"]) + len(data) > total_limit:
        raise EvidenceError("Se superó el límite de tamaño del archivo o lote")
    detail = _validate(kind, filename, data)
    if kind == "sheet" and any(f["kind"] == "sheet" for f in batch["files"]):
        raise EvidenceError("Retira o reemplaza primero el Excel actual")
    file_id = uuid.uuid4().hex
    digest = hashlib.sha256(data).hexdigest()
    duplicate = any(f.get("sha256") == digest and f["kind"] == kind for f in batch["files"])
    issue = "Archivo duplicado" if duplicate else "Revisar orientación" if detail.get("review_pages") else None
    entry = {"id": file_id, "kind": kind, "name": Path(filename).name[:180], "bytes": len(data), "sha256": digest, "linked_item": None, "issue": issue, **detail}
    path = _path(batch["id"])
    path.mkdir(parents=True, exist_ok=True)
    (path / file_id).write_bytes(data)
    if kind == "sheet":
        try:
            batch["rows"], batch["sheet_mapping"] = parse_sheet(data)
        except EvidenceError as exc:
            entry["issue"] = str(exc)
    batch["files"].append(entry)
    _invalidate_output(batch)
    _save(batch)
    return summary(batch)


def replace_file(batch: dict, file_id: str, filename: str, data: bytes) -> dict:
    """Replace one file only after the new content is valid and safely stored."""
    _ensure_editable(batch)
    index = next((i for i, file in enumerate(batch["files"]) if file["id"] == file_id), None)
    if index is None:
        raise EvidenceError("Archivo no encontrado")
    old = batch["files"][index]
    kind = old["kind"]
    settings = get_settings()
    limit = max(1, settings.siac_evidence_max_file_mb) * 1024 * 1024
    total_limit = max(1, settings.siac_evidence_max_batch_mb) * 1024 * 1024
    if len(data) > limit or sum(file["bytes"] for file in batch["files"]) - old["bytes"] + len(data) > total_limit:
        raise EvidenceError("Se superó el límite de tamaño del archivo o lote")
    detail = _validate(kind, filename, data)
    rows, mapping = None, None
    if kind == "sheet":
        try:
            rows, mapping = parse_sheet(data)
        except EvidenceError as exc:
            raise EvidenceError(f"El Excel nuevo no se pudo analizar: {exc}") from exc
    digest = hashlib.sha256(data).hexdigest()
    duplicate = any(file["id"] != file_id and file["kind"] == kind and file.get("sha256") == digest for file in batch["files"])
    entry = {
        "id": uuid.uuid4().hex, "kind": kind, "name": Path(filename).name[:180],
        "bytes": len(data), "sha256": digest,
        "linked_item": old.get("linked_item") if point_from_filename(filename) == point_from_filename(old["name"]) else None,
        "issue": "Archivo duplicado" if duplicate else "Revisar orientación" if detail.get("review_pages") else None,
        **detail,
    }
    if "order" in old:
        entry["order"] = old["order"]
    path = _path(batch["id"])
    (path / entry["id"]).write_bytes(data)
    previous = copy.deepcopy(batch)
    try:
        batch["files"][index] = entry
        if kind == "sheet":
            batch["rows"], batch["sheet_mapping"] = rows, mapping
        _invalidate_output(batch)
        _save(batch)
    except Exception:
        batch.clear()
        batch.update(previous)
        (path / entry["id"]).unlink(missing_ok=True)
        raise
    (path / file_id).unlink(missing_ok=True)
    return summary(batch)


def remap_sheet(batch: dict, mapping: dict) -> dict:
    _ensure_editable(batch)
    sheet = next((f for f in batch["files"] if f["kind"] == "sheet"), None)
    if not sheet:
        raise EvidenceError("Carga primero el Excel")
    batch["rows"], batch["sheet_mapping"] = parse_sheet((_path(batch["id"]) / sheet["id"]).read_bytes(), mapping)
    sheet["issue"] = None
    _invalidate_output(batch)
    _save(batch)
    return summary(batch)


def remove_file(batch: dict, file_id: str) -> dict:
    _ensure_editable(batch)
    entry = next((f for f in batch["files"] if f["id"] == file_id), None)
    if not entry:
        raise EvidenceError("Archivo no encontrado")
    (_path(batch["id"]) / file_id).unlink(missing_ok=True)
    batch["files"].remove(entry)
    for remaining in batch["files"]:
        if remaining.get("issue") == "Archivo duplicado" and sum(
            other.get("sha256") == remaining.get("sha256") and other["kind"] == remaining["kind"] for other in batch["files"]
        ) == 1:
            remaining["issue"] = None
    if entry["kind"] == "sheet":
        batch["rows"] = []
        batch["sheet_mapping"] = None
    _invalidate_output(batch)
    _save(batch)
    return summary(batch)


def update_file(batch: dict, file_id: str, linked_item: str | None = None, rotation: int | None = None, page: int | None = None, order: int | None = None) -> dict:
    _ensure_editable(batch)
    entry = next((f for f in batch["files"] if f["id"] == file_id), None)
    if not entry or entry["kind"] == "sheet":
        raise EvidenceError("Archivo no encontrado")
    if linked_item is not None:
        matches = [row for row in batch["rows"] if row["item"] == linked_item] if linked_item else []
        if linked_item and not matches:
            raise EvidenceError("Ítem no encontrado")
        if len(matches) > 1:
            raise EvidenceError("Ítem repetido en el inventario. Corrige el Excel antes de asociar este archivo")
        entry["linked_item"] = linked_item
    if rotation is not None:
        if rotation not in {0, 90, 180, 270}:
            raise EvidenceError("Giro inválido")
        if entry["kind"] == "attendance":
            if page is None or not 0 <= page < entry["pages"]:
                raise EvidenceError("Página inválida")
            entry["rotations"][page] = rotation
            entry["review_pages"] = [value for value in entry.get("review_pages", []) if value != page]
            if not entry["review_pages"] and entry.get("issue") == "Revisar orientación":
                entry["issue"] = None
        else:
            entry["rotation"] = rotation
    if order is not None:
        entry["order"] = order
    _invalidate_output(batch)
    _save(batch)
    return summary(batch)


def summary(batch: dict) -> dict:
    rows = []
    files = batch["files"]
    point_counts: dict[str, int] = {}
    for candidate in batch["rows"]:
        key = normalize(candidate["point"])
        point_counts[key] = point_counts.get(key, 0) + 1
    for row in batch["rows"]:
        photos, attendance, issues = [], [], list(row["issues"])
        for entry in files:
            if entry["kind"] == "sheet":
                continue
            parsed = point_from_filename(entry["name"])
            inferred = parsed and parsed == (row["item"], normalize(row["point"]))
            if not inferred and point_counts[normalize(row["point"])] == 1:
                full_name = locality_from_filename(entry["name"], entry["kind"])
                inferred = full_name == normalize(row["point"])
                if not inferred and entry["kind"] == "photo":
                    inferred = locality_from_filename(entry["name"], entry["kind"], strip_copy=True) == normalize(row["point"])
            if (row["item"] and entry["linked_item"] == row["item"]) or (entry["linked_item"] is None and inferred):
                (photos if entry["kind"] == "photo" else attendance).append(entry)
                if entry.get("issue"):
                    issues.append(f"{entry['name']}: {entry['issue']}")
        if photos and attendance and all(file.get("linked_item") == row["item"] for file in photos + attendance):
            issues = [issue for issue in issues if not issue.startswith("Localidad repetida")]
        if issues:
            status = "requiere revisión"
        elif photos and attendance:
            status = "completo"
        elif not photos and not attendance:
            status = "faltan ambos"
        elif not photos:
            status = "faltan fotos"
        else:
            status = "falta planilla"
        if not photos:
            issues.append("Faltan fotografías")
        if not attendance:
            issues.append("Falta planilla PDF")
        rows.append({**row, "issues": issues, "photos": sorted(photos, key=lambda f: (f.get("order", 0), files.index(f))), "attendance": sorted(attendance, key=lambda f: (f.get("order", 0), files.index(f))), "status": status})
    linked = {f["id"] for row in rows for f in row["photos"] + row["attendance"]}
    unlinked = [f for f in files if f["kind"] != "sheet" and f["id"] not in linked]
    return {"id": batch["id"], "files": files, "rows": rows, "unlinked": unlinked, "sheet_mapping": batch["sheet_mapping"], "report_template": batch.get("report_template"), "report_reviews": batch.get("report_reviews", {}), "job": batch.get("job", {"state": "idle", "progress": 0, "message": "", "items": []})}


def render_photo(path: Path, rotation: int = 0) -> Image.Image:
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
    return image.rotate(rotation, expand=True) if rotation else image


def render_pdf_page(path: Path, page: int, rotation: int = 0) -> Image.Image:
    pdf = pdfium.PdfDocument(str(path))
    try:
        image = pdf[page].render(scale=2).to_pil().convert("RGB")
    finally:
        pdf.close()
    return image.rotate(rotation, expand=True) if rotation else image


def _selected_rows(batch: dict, items: list[str]) -> list[dict]:
    state = summary(batch)
    rows = [row for row in state["rows"] if row["item"] in items]
    if not rows or len(rows) != len(set(items)):
        raise EvidenceError("Selecciona registros válidos")
    if any(row["status"] != "completo" for row in rows):
        raise EvidenceError("La selección tiene faltantes o conflictos; revisa antes de exportar")
    if any((parsed := point_from_filename(file["name"])) and parsed[0] in items for file in state["unlinked"]):
        raise EvidenceError("Hay archivos de la selección sin asociar; revisa las coincidencias")
    return rows


def start_unify(batch: dict, items: list[str]) -> dict:
    _ensure_editable(batch)
    _selected_rows(batch, items)
    batch["job"] = {"state": "processing", "progress": 2, "message": "Preparando evidencias…", "items": items, "started": time.time()}
    _save(batch)
    return summary(batch)


def run_unify(batch_id: str, owner: str) -> None:
    try:
        batch = load_batch(batch_id, owner)
        items = batch["job"]["items"]
        path = _path(batch_id)
        def progress(value: int, message: str) -> None:
            if batch["job"]["progress"] == value and batch["job"]["message"] == message:
                return
            batch["job"]["progress"] = value
            batch["job"]["message"] = message
            _save(batch)
        pdf = export(batch, items, "pdf", lambda fraction: progress(5 + int(43 * fraction), "Creando PDF…"))
        temp_pdf = path / "unified.pdf.tmp"
        temp_pdf.write_bytes(pdf)
        temp_pdf.replace(path / "unified.pdf")
        progress(50, "Creando Word…")
        docx = export(batch, items, "docx", lambda fraction: progress(50 + int(45 * fraction), "Creando Word…"))
        temp_docx = path / "unified.docx.tmp"
        temp_docx.write_bytes(docx)
        temp_docx.replace(path / "unified.docx")
        report_ready = False
        report_pdf_ready = False
        report_zip_ready = False
        report_error = ""
        if batch.get("report_template"):
            try:
                from app.services import visit_reports

                if batch["report_template"].get("institutional") and len(items) > 1:
                    reports_dir = path / "reports"
                    reports_dir.mkdir(exist_ok=True)
                    all_pdf = True
                    archive_entries: list[tuple[Path, str]] = []
                    for index, row in enumerate(_selected_rows(batch, items), start=1):
                        progress(96 + int(2 * (index - 1) / len(items)), f"Completando borrador {index} de {len(items)}…")
                        safe_point = normalize(row["point"]).upper()[:50]
                        safe_plate = re.sub(r"[^A-Za-z0-9_-]", "_", row["plate"])[:50]
                        name = f"AYUDA_MEMORIA_{safe_point}_{safe_plate}_{row['source_row']}"
                        docx_path = reports_dir / f"{index}.docx"
                        docx_path.write_bytes(visit_reports.generate_automatic(batch, [row["item"]]))
                        archive_entries.append((docx_path, f"{name}.docx"))
                        pdf_path = reports_dir / f"{index}.pdf"
                        if not visit_reports.convert_report_pdf(batch, docx_path, pdf_path):
                            all_pdf = False
                        else:
                            archive_entries.append((pdf_path, f"{name}.pdf"))
                    progress(99, "Empaquetando borradores por punto…")
                    archive = path / "report-archive.zip"
                    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as output:
                        for report_path, filename in archive_entries:
                            output.write(report_path, filename)
                    report_ready = report_zip_ready = True
                    report_pdf_ready = all_pdf
                    if not all_pdf:
                        report_error = "El ZIP contiene los borradores Word, pero faltan PDF. Comprueba Word o LibreOffice en el servidor."
                else:
                    progress(96, "Completando formato Word con las cuatro evidencias…")
                    report = visit_reports.generate_automatic(batch, items)
                    temporary = path / "report.docx.tmp"
                    temporary.write_bytes(report)
                    temporary.replace(path / "report.docx")
                    report_ready = True
                    progress(98, "Convirtiendo borrador Word a PDF…")
                    report_pdf_ready = visit_reports.convert_report_pdf(batch)
                    if not report_pdf_ready:
                        report_error = "El borrador Word está listo, pero no se pudo crear el PDF. Comprueba que Word o LibreOffice esté disponible en el servidor."
            except Exception as exc:  # noqa: BLE001 - keep the existing exports available if OCR or the template fails
                report_error = f"No se pudo completar el formato Word ({type(exc).__name__}). Los archivos de evidencias siguen disponibles."
        complete = not report_error
        batch["job"] = {"state": "ready" if complete else "partial", "progress": 100 if complete else 99, "message": "Unificación terminada" if complete else "Los documentos disponibles están listos; revisa el problema del borrador", "items": items, "report_ready": report_ready, "report_pdf_ready": report_pdf_ready, "report_zip_ready": report_zip_ready, "report_error": report_error}
        _save(batch)
    except Exception:  # noqa: BLE001 - a background conversion must always leave a visible error state
        try:
            path = _path(batch_id)
            for kind in ("pdf", "docx"):
                (path / f"unified.{kind}").unlink(missing_ok=True)
                (path / f"unified.{kind}.tmp").unlink(missing_ok=True)
            (path / "report.docx").unlink(missing_ok=True)
            (path / "report.docx.tmp").unlink(missing_ok=True)
            (path / "report.pdf").unlink(missing_ok=True)
            (path / "report-archive.zip").unlink(missing_ok=True)
            batch = load_batch(batch_id, owner)
            batch["job"] = {"state": "error", "progress": 0, "message": "No se pudo unificar. Revisa los archivos e inténtalo de nuevo.", "items": []}
            _save(batch)
        except (EvidenceError, PermissionError, OSError):
            pass


def output_file(batch: dict, kind: str) -> Path:
    if kind not in {"pdf", "docx", "report", "report-pdf", "report-zip"}:
        raise EvidenceError("Formato de descarga inválido")
    path = _path(batch["id"]) / ("report.docx" if kind == "report" else "report.pdf" if kind == "report-pdf" else "report-archive.zip" if kind == "report-zip" else f"unified.{kind}")
    if batch.get("job", {}).get("state") not in {"ready", "partial"} or not path.is_file():
        raise EvidenceError("Pulsa Unificar antes de descargar")
    return path


def export(batch: dict, items: list[str], kind: str, on_progress: Callable[[float], None] | None = None) -> bytes:
    rows = _selected_rows(batch, items)
    root = _path(batch["id"])
    total_pages = sum(len(row["photos"]) + sum(file["pages"] for file in row["attendance"]) for row in rows)
    completed_pages = 0
    if kind == "pdf":
        output = io.BytesIO()
        width, height = 842, 595
        doc = canvas.Canvas(output, pagesize=(width, height))
        for row in rows:
            images = [(render_photo(root / f["id"], f.get("rotation", 0)), "Fotografía", f["name"]) for f in row["photos"]]
            for f in row["attendance"]:
                images.extend((render_pdf_page(root / f["id"], index, rotation), "Planilla", f"{f['name']} · página {index + 1}") for index, rotation in enumerate(f["rotations"]))
            for index, (image, label, filename) in enumerate(images):
                margin = 30
                doc.setFont("Helvetica-Bold", 13)
                doc.drawString(margin, height - margin, f"Proceso {row['item']}  |  Placa {row['plate']}")
                doc.setFont("Helvetica", 11)
                doc.drawString(margin, height - margin - 18, f"Punto: {row['point']}"[:120])
                doc.setFont("Helvetica", 9)
                doc.drawString(margin, height - margin - 34, f"{label} {index + 1} de {len(images)}: {filename}"[:145])
                top = height - margin - 50
                fit = min((width - margin * 2) / image.width, (top - margin) / image.height)
                draw_width, draw_height = image.width * fit, image.height * fit
                doc.drawImage(ImageReader(image), (width - draw_width) / 2, margin + (top - margin - draw_height) / 2, draw_width, draw_height)
                doc.showPage()
                image.close()
                completed_pages += 1
                if on_progress:
                    on_progress(completed_pages / total_pages)
        doc.save()
        return output.getvalue()
    if kind != "docx":
        raise EvidenceError("Formato de exportación inválido")
    document = Document()
    section = document.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width, section.page_height = Inches(11.69), Inches(8.27)
    section.top_margin = section.bottom_margin = section.left_margin = section.right_margin = Inches(0.4)
    first_page = True
    for row in rows:
        pages = [(render_photo(root / f["id"], f.get("rotation", 0)), "Fotografía", f["name"]) for f in row["photos"]]
        for f in row["attendance"]:
            for index, rotation in enumerate(f["rotations"]):
                pages.append((render_pdf_page(root / f["id"], index, rotation), "Planilla", f"{f['name']} · página {index + 1}"))
        for index, (image, label, filename) in enumerate(pages):
            if not first_page:
                document.add_page_break()
            first_page = False
            document.add_heading(f"Ítem {row['item']} · Placa {row['plate']} · {row['point']}", 1)
            document.add_paragraph(f"{label} {index + 1} de {len(pages)}: {filename}")
            stream = io.BytesIO()
            picture_width = min(10.7, 6.0 * image.width / image.height)
            image.save(stream, format="PNG")
            image.close()
            stream.seek(0)
            document.add_picture(stream, width=Inches(picture_width))
            completed_pages += 1
            if on_progress:
                on_progress(completed_pages / total_pages)
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()
